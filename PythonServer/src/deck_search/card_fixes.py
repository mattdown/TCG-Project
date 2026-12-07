"""Per-card fixes: worst-case pricing for the decks group prices can't reach (docs/roadmap.md,
step 5; docs/stage-2-research-plan.md, 4C).

A group price moves every card in its group, so it can't single out the deck that keeps taking
the mix (results.md, 2026-11-22: one Bog deck of keyword units and removal). This step looks at
that deck itself. For each of its cards it plays the deck against a field of the population's
strong decks twice on the same deals: as it is, and with that one card a mana weaker (`nerf`), in
every deck that holds it, as a real price change would be. The drop in the deck's win rate is how
much the card carries it. The cards that carry it most are nerfed, greedily, until the deck's
expected win rate is down to the target (section 2's "no dominant deck": 60% against the field).
The loop then searches new best responses on the new prices, so a fix that only moves the
dominance to the deck's next-best version gets caught next round.

A nerf is one mana's worth, the generator's unit of price: an action costs 1 more; a unit loses 2
stat points, keeping its shape (or costs 1 more if it can't lose them). Fixes are recorded per
card in `notes["card_fixes"]`; repricing a group later moves a fixed card by the change in its
group price, so the fix stays.
"""
from collections import Counter
from dataclasses import dataclass, replace

import numpy as np

from src.cards.reprice import MAX_COST, MIN_ACTION_COST, fit
from src.cards.schema import Card, CardSet
from src.cards.vanilla import MAX_STATS, MIN_STATS_VALUE
from src.deck_search.map_elites import Deck
from src.deck_search.metagame import Matchups

VARIANT = "~nerf"  # id suffix of a card's nerfed copy while its effect is measured


@dataclass
class FixConfig:
    target: float = 0.6  # a deck may win at most this much against the population
    decks: int = 1  # dominant decks looked at per round, the strongest first
    field_per_class: int = 2  # the field: each class's decks the mix uses most
    games: int = 32  # per pair, for the deck as it is and for each nerf
    max_fixes: int = 2  # per deck per round
    min_effect: float = 0.015  # smaller drops in win rate are noise
    workers: int = 8
    seed: int = 0


@dataclass
class Fix:
    card: str
    deck: int  # the deck's index in the population
    value: float  # the deck's win rate against the population before the fix
    effect: float  # its drop in win rate against the field with the card nerfed
    old: tuple[int, int, int]  # cost, power, health
    new: tuple[int, int, int]


def nerf(card: Card) -> Card:
    """The card one mana's worth weaker (the same card if it can't get weaker)."""
    if card.type == "action":
        return replace(card, cost=min(card.cost + 1, MAX_COST))
    cost, total = card.cost, card.power + card.health - 2
    if total < MIN_STATS_VALUE:
        cost, total = min(cost + 1, MAX_COST), total + 2
    cost, power, health = fit(card, cost, max(total, MIN_STATS_VALUE))
    return replace(card, cost=cost, power=power, health=health)


def buff(card: Card) -> Card:
    """The card one mana's worth stronger, the mirror of `nerf` (the same card if it can't get
    stronger). The loop uses it on mutated cards no deck plays (card_mutations.py)."""
    if card.type == "action":
        return replace(card, cost=max(card.cost - 1, MIN_ACTION_COST))
    cost, total = card.cost, card.power + card.health + 2
    if total > sum(MAX_STATS.values()):
        cost, total = cost - 1, total - 2
        if cost < 0:
            return card
    cost, power, health = fit(card, cost, total)
    return replace(card, cost=cost, power=power, health=health)


def nerfable(card: Card) -> bool:
    return nerf(card) != card


def _swap(deck: Deck, card: str) -> Deck:
    return tuple(sorted(i + VARIANT if i == card else i for i in deck))


def nerf_effects(card_set: CardSet, deck: Deck, field: list[Deck], agent: str, cfg: FixConfig,
                 cards: list[str] | None = None) -> tuple[float, dict[str, float]]:
    """The deck's win rate against `field` and, for each of `cards` (default: all of its cards that
    can be nerfed), how much it drops with that card nerfed in every deck, on the same deals."""
    cards = cards if cards is not None else sorted(i for i in set(deck) if nerfable(card_set[i]))
    variants = CardSet(card_set.name, list(card_set.cards) + [replace(nerf(card_set[i]), id=i + VARIANT) for i in cards],
                       card_set.notes)
    pairs = [(deck, f) for f in field]
    keys = list(pairs)
    for c in cards:
        pairs += [(_swap(deck, c), _swap(f, c)) for f in field]
        keys += [(deck, f) for f in field]
    with Matchups(variants, agent, cfg.games, cfg.workers, cfg.seed) as m:
        rates = np.array(m.play(pairs, keys)).reshape(len(cards) + 1, len(field))
    base = float(rates[0].mean())
    return base, {c: round(base - float(r.mean()), 4) for c, r in zip(cards, rates[1:])}


def pick(effects: dict[str, float], value: float, cfg: FixConfig) -> list[str]:
    """The cards that carry the deck most, until its expected win rate is down to the target."""
    out = []
    for card, effect in sorted(effects.items(), key=lambda kv: -kv[1]):
        if value <= cfg.target or len(out) >= cfg.max_fixes or effect < cfg.min_effect:
            break
        out.append(card)
        value -= effect
    return out


def field_of(decks: list[Deck], mix: np.ndarray, classes: list, per_class: int, without: Deck) -> list[Deck]:
    """Each class's `per_class` decks the mix uses most (not `without` or its copies)."""
    order = np.argsort(-mix)
    out = []
    for c in sorted(set(classes), key=str):
        out += [decks[k] for k in order if classes[k] == c and decks[k] != without][:per_class]
    return out


def apply(card_set: CardSet, cards: list[str]) -> CardSet:
    fixes = Counter(card_set.notes.get("card_fixes", {}))
    fixes.update(cards)
    nerfed = set(cards)
    return CardSet(card_set.name, [nerf(c) if c.id in nerfed else c for c in card_set.cards],
                   card_set.notes | {"card_fixes": dict(sorted(fixes.items()))})


def fix_cards(card_set: CardSet, decks: list[Deck], table: np.ndarray, mix: np.ndarray, classes: list,
              agent: str, cfg: FixConfig, log=print) -> tuple[CardSet, list[Fix]]:
    """The set with the cards that carry the dominant decks nerfed, and the fixes."""
    value = table.mean(1)
    dominant = [k for k in np.argsort(-value) if value[k] > cfg.target][:cfg.decks]
    chosen: list[Fix] = []
    for k in dominant:
        field = field_of(decks, mix, classes, cfg.field_per_class, decks[k])
        base, effects = nerf_effects(card_set, decks[k], field, agent, cfg)
        top = sorted(effects.items(), key=lambda kv: -kv[1])[:5]
        log(f"  per-card: deck {k} ({classes[k]}) {value[k]:.1%} against the population, {base:.1%} against "
            f"its field of {len(field)}; most carried by " + ", ".join(f"{c} {card_set[c].name} {e:+.1%}" for c, e in top))
        for c in pick(effects, float(value[k]), cfg):
            if any(f.card == c for f in chosen):
                continue
            old, new = card_set[c], nerf(card_set[c])
            chosen.append(Fix(c, int(k), round(float(value[k]), 4), effects[c], (old.cost, old.power, old.health),
                              (new.cost, new.power, new.health)))
    return apply(card_set, [f.card for f in chosen]), chosen
