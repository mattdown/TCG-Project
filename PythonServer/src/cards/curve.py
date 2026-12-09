"""Moving a priced set towards a mana curve by replacing its least used cards with cheap ones.

The learned cost model only ever raises a unit's cost, and it spreads actions up the curve, so the
part-3 set ended with 3% of its cards at 1 mana and 13% at 2, while the decks the loop found play
them at 9% and 28% (results.md, 2026-12-09). Until the generator draws to a curve, this fixes a set
in place:
- each pool (a class's cards, or the neutrals) is compared with `TARGET_CURVE`; its 1- and 2-mana
  shortfall is filled from the dearer costs it has too many of, in proportion to the excess;
- the cards taken out are the least used in a search's elites (each class's fittest quarter, from
  the price loop's maps), so the cards decks actually play stay;
- each is drawn again as a new card of its class, styles and kind (unit or action), keeping its job
  and species: a unit at the new starting cost; an action, given the cost model, set to the new cost
  and kept from several draws as the one the model finds fairest there (the hand price of an action
  says little about the model's: 2026-12-09, two thirds of hand-priced cheap actions landed at 3+);
- the new cards are priced by the set's cost model, and any that lands at another cost is drawn
  again, up to `rounds` times.
Plain units (no ability) aren't replaced: the generator can't redraw them from a trace. The set
needs a few price loop rounds afterwards.
"""
import json
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path

from src.cards.classes import home_jobs
from src.cards.names import full_name
from src.cards.retag import _key, _named_jobs
from src.cards.schema import Card, CardSet

# Shares of the set at each cost: between the generator's COST_WEIGHTS and the deck curve of the
# part-3 loop's final mix (1: 9%, 2: 28%, 3: 20%, 4: 12%, 5: 14%, 6: 8%, 7: 3%, 8: 5%, 9: 1%).
TARGET_CURVE = {1: 0.10, 2: 0.20, 3: 0.18, 4: 0.15, 5: 0.12, 6: 0.09, 7: 0.07, 8: 0.04, 9: 0.03, 10: 0.02}


def pool_of(card: Card):
    return card.aspects[0] if card.aspects else None


def usage(maps: list[Path], top: float = 0.25) -> Counter:
    """How many of each class's fittest `top` elites, over the maps, hold each card."""
    out = Counter()
    for path in maps:
        groups = defaultdict(list)
        for e in json.loads(Path(path).read_text())["elites"]:
            groups[e.get("class")].append(e)
        for es in groups.values():
            es.sort(key=lambda e: -e["fitness"])
            for e in es[:max(1, round(len(es) * top))]:
                out.update(set(e["deck"]))
    return out


def plan(card_set: CardSet, used: Counter, target: dict[int, float] = TARGET_CURVE,
         fill: tuple[int, ...] = (1, 2)) -> dict[str, int]:
    """{card id: new cost}: in each pool, the `fill` costs brought up to target from the least used
    replaceable cards of the dearer costs above target, each giving in proportion to its excess.
    Only the cheap end is filled, so a class's lean (a cheap style's many 3s, a control style's 8s)
    stays."""
    pools = defaultdict(list)
    for c in card_set.cards:
        pools[pool_of(c)].append(c)
    out = {}
    for cards in pools.values():
        n, have = len(cards), Counter(c.cost for c in cards)
        want = {k: round(target.get(k, 0) * n) for k in range(1, 11)}
        short = {k: want[k] - have[k] for k in fill if want[k] > have[k]}
        excess = {k: have[k] - want[k] for k in have if k > max(fill) and have[k] > want[k]}
        need, total = sum(short.values()), sum(excess.values())
        if not need or not total:
            continue
        give = {k: min(e, round(need * e / total)) for k, e in excess.items()}
        candidates = []
        for k, g in give.items():
            pool = sorted((c for c in cards if c.cost == k and c.abilities), key=lambda c: (used[c.id], c.id))
            candidates += pool[:g]
        candidates.sort(key=lambda c: (used[c.id], c.id))
        costs = [k for k in sorted(short) for _ in range(short[k])]
        for c, k in zip(candidates, costs):
            out[c.id] = k
    return out


def _action_judge(model, card_set: CardSet):
    """A function giving an action's surplus in mana by the cost model, against `card_set` (how
    price_set would move it: positive is too strong for its cost)."""
    import numpy as np

    from src.cards.classes import NEUTRAL_TAX
    from src.cards.cost_model import point_value, stat_values
    point = point_value(stat_values(model, card_set))
    mana = max(0.5, -stat_values(model, card_set)["cost"] / point)
    mean = float(np.mean(model.values(list(card_set.cards))))
    return lambda card: ((float(model.values([card])[0]) - mean) / point + (0 if card.aspects else NEUTRAL_TAX)) / mana


def replace_to_curve(card_set: CardSet, traces: dict, planned: dict[str, int], cost_model=None,
                     rounds: int = 6, seeds: int = 12) -> tuple[CardSet, dict[str, tuple]]:
    """The set with each planned card drawn again at its new cost (see the module docstring), and
    {card id: (old card, new card, new trace)}. A card that never lands at its cost keeps its
    last draw."""
    from src.cards.mutate import IDENTITY, REWRITE_TRIES, _move

    jobs = tuple(card_set.notes["jobs"])
    cards = {c.id: c for c in card_set.cards}
    start = dict(cards)
    pools = Counter((pool_of(c), _key(c.abilities)) for c in card_set.cards if c.abilities)
    names = {full_name(c) for c in card_set.cards}
    out, todo = {}, dict(planned)
    for r in range(rounds):
        judge = _action_judge(cost_model, CardSet(card_set.name, list(cards.values()), card_set.notes)) \
            if cost_model is not None else None
        for cid, cost in todo.items():
            old = start[cid]
            aspect = pool_of(old)
            home = set(home_jobs(aspect, jobs)) if aspect else set(jobs)
            force = {"Job": old.traits[0]} if old.type == "unit" and old.traits else {}
            if old.type == "unit":
                force["Starting cost"] = cost
            # a unit takes its first good draw (its cost is forced); an action, with a cost model, the
            # draw the model finds fairest at this cost, since its hand price says little about the model's
            wanted = seeds if old.type == "action" and judge else 1
            found = []
            for k in range(seeds * 4):
                if len(found) >= wanted:
                    break
                got = _move(card_set, old, traces[cid], f"curve:{r}:{k}", lambda label: label not in IDENTITY,
                            force or None, keep_subtitle=False, tries=REWRITE_TRIES)
                if got is None:
                    continue
                new, trace = got
                if old.type == "action" and judge:
                    new = replace(new, cost=cost)
                key = _key(new.abilities)
                if (new.cost != cost or not set(j for a in new.abilities for j in _named_jobs(a)) <= home
                        or new.traits != old.traits or pools[(aspect, key)] or pools[(None, key)]
                        or (full_name(new) in names and full_name(new) != full_name(cards[cid]))
                        or any(_key(f[0].abilities) == key for f in found)):
                    continue
                found.append((new, trace))
            if not found:
                continue
            new, trace = min(found, key=lambda f: abs(judge(f[0]))) if wanted > 1 else found[0]
            pools[(aspect, _key(cards[cid].abilities))] -= 1
            pools[(aspect, _key(new.abilities))] += 1
            names.discard(full_name(cards[cid]))
            names.add(full_name(new))
            cards[cid] = new
            out[cid] = (old, new, trace)
        current = CardSet(card_set.name, [cards[c.id] for c in card_set.cards], card_set.notes)
        if cost_model is None:
            return current, out
        from src.cards.cost_model import price_set
        priced, _ = price_set(cost_model, current, passes=6, only=set(todo) & set(out))
        cards = {c.id: c for c in priced.cards}
        out = {cid: (first, cards[cid], trace) for cid, (first, _, trace) in out.items()}
        todo = {cid: cost for cid, cost in planned.items() if cards[cid].cost != cost}
        if not todo:
            break
    return CardSet(card_set.name, [cards[c.id] for c in card_set.cards], card_set.notes), out
