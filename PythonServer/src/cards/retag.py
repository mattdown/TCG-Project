"""Re-tagging a class set in place so each class's units have only its two home jobs.

The generator leans class units to their class's home jobs (`classes.home_jobs`) but lets every job
through, so about a third of a class's units had one of the other four (2026-12-09: a class read as
four jobs, not two). Re-tagging moves those units onto a home job without a new draw, so a priced
and balanced set keeps its prices:
- the unit gets whichever of its class's home jobs the class has fewer of so far, keeping the two even;
- its name follows (species + job), with the species changed only if the name is taken;
- an ability reference to its old job becomes the new one. A reference to the unit's own job is
  always the sampler's "own job" pick (the other pick leaves it out), so the card keeps its design:
  a Sailor that rewarded Sailors becomes a Tailor that rewards Tailors;
- then any class card (unit or action) whose ability is about a job outside its class has that job
  moved onto a home job, since it would count only neutral units: a unit's goes to its other home
  job (the sampler's pick of another job leaves out its own), an action's to the home job its
  class's abilities name less often.
Either way a job that would repeat an ability its decks can already have (its class's or a
neutral's, the generator's duplicate rule) gives way to the other home job, if that one doesn't.
Stats, costs, keywords and subtitles stay. Abilities that count a job now find more or fewer units,
so the set needs a few rounds of the price loop afterwards.
"""
import itertools
import json
from collections import Counter
from dataclasses import replace

from src.cards.classes import home_jobs
from src.cards.names import full_name
from src.cards.schema import CardSet
from src.cards.theme import SPECIES


def _swap_job(node, old: str, new: str):
    if isinstance(node, dict):
        return {k: (new if k == "trait" and v == old else _swap_job(v, old, new)) for k, v in node.items()}
    if isinstance(node, list):
        return [_swap_job(v, old, new) for v in node]
    return node


def _named_jobs(node) -> list[str]:
    if isinstance(node, dict):
        return [v for k, v in node.items() if k == "trait"] + [j for v in node.values() for j in _named_jobs(v)]
    if isinstance(node, list):
        return [j for v in node for j in _named_jobs(v)]
    return []


def _key(abilities) -> str:
    return json.dumps(abilities, sort_keys=True)


def _swapped(abilities, swaps: dict[str, str]) -> tuple:
    for old, new in swaps.items():
        abilities = tuple(_swap_job(a, old, new) for a in abilities)
    return abilities


def retag_home_jobs(card_set: CardSet, name: str | None = None) -> tuple[CardSet, dict[str, tuple[str, str]],
                                                                        dict[str, dict[str, str]]]:
    """The set with every class unit on one of its class's home jobs and every class ability about
    home jobs only, {unit id: (old name, new name)} and {card id: {old job: new job}} for the abilities."""
    jobs = tuple(card_set.notes.get("jobs", ()))
    if not jobs:
        raise ValueError(f"{card_set.name} records no jobs: not a class set")
    counts = Counter((c.aspects[0], c.traits[0]) for c in card_set.cards
                     if c.type == "unit" and c.aspects and c.traits)
    used = {full_name(c) for c in card_set.cards}
    pools = Counter((c.aspects[0] if c.aspects else None, _key(c.abilities)) for c in card_set.cards if c.abilities)

    def repeats(aspect, abilities) -> bool:
        return bool(abilities) and (pools[(aspect, _key(abilities))] > 0 or pools[(None, _key(abilities))] > 0)

    def move(aspect, before, after):
        if before:
            pools[(aspect, _key(before))] -= 1
        if after:
            pools[(aspect, _key(after))] += 1

    cards, moved = [], {}
    for card in card_set.cards:
        if card.type != "unit" or not card.aspects or not card.traits:
            cards.append(card)
            continue
        aspect, old = card.aspects[0], card.traits[0]
        home = home_jobs(aspect, jobs)
        if old in home:
            cards.append(card)
            continue
        options = sorted(home, key=lambda j: counts[(aspect, j)])
        move(aspect, card.abilities, ())
        new = next((j for j in options if not repeats(aspect, _swapped(card.abilities, {old: j}))), options[0])
        species = card.name.removesuffix(f" {old}")
        names = [f"{s} {new}" for s in (species, *SPECIES) if s]
        title = next(n for n in names if full_name(replace(card, name=n)) not in used)
        retagged = replace(card, name=title, traits=(new,), abilities=_swapped(card.abilities, {old: new}))
        move(aspect, (), retagged.abilities)
        counts[(aspect, old)] -= 1
        counts[(aspect, new)] += 1
        used.discard(full_name(card))
        used.add(full_name(retagged))
        cards.append(retagged)
        moved[card.id] = (full_name(card), full_name(retagged))
    named = Counter((c.aspects[0], j) for c in cards if c.aspects for a in c.abilities for j in _named_jobs(a))
    refs: dict[str, dict[str, str]] = {}
    for k, card in enumerate(cards):
        if not card.aspects:
            continue
        aspect = card.aspects[0]
        home = home_jobs(aspect, jobs)
        outside = sorted({j for a in card.abilities for j in _named_jobs(a)} - set(home))
        if not outside:
            continue
        if card.type == "unit" and card.traits and card.traits[0] in home:
            first = next(j for j in home if j != card.traits[0])
        else:
            first = min(home, key=lambda j: named[(aspect, j)])
        order = (first, next(j for j in home if j != first))
        move(aspect, card.abilities, ())
        choices = [dict(zip(outside, pick)) for pick in itertools.product(order, repeat=len(outside))]
        swaps = next((c for c in choices if not repeats(aspect, _swapped(card.abilities, c))), choices[0])
        named.update((aspect, j) for j in swaps.values())
        cards[k] = replace(card, abilities=_swapped(card.abilities, swaps))
        move(aspect, (), cards[k].abilities)
        refs[card.id] = swaps
    notes = card_set.notes | {"home_jobs_only": True, "retagged_from": card_set.name}
    return CardSet(name or card_set.name, cards, notes), moved, refs


def repeats_in(card_set: CardSet) -> list[str]:
    """Ids of cards whose ability their decks can already have (the generator's duplicate rule):
    a class card repeating its class or a neutral, a neutral repeating a neutral. The first of each
    stays."""
    neutral = {_key(c.abilities) for c in card_set.cards if c.abilities and not c.aspects}
    seen: set[tuple] = set()
    out = []
    for c in card_set.cards:
        if not c.abilities:
            continue
        aspect, key = (c.aspects[0] if c.aspects else None), _key(c.abilities)
        if (aspect, key) in seen or (aspect is not None and key in neutral):
            out.append(c.id)
        seen.add((aspect, key))
    return out


def retag_trace(node: dict, swaps: dict[str, str]) -> dict:
    """A trace with each swapped job renamed in its decisions' labels and chosen options, so a
    replay (a recost in the loop) keeps the card's new jobs."""
    def swap(text: str) -> str:
        for old, new in swaps.items():
            text = new if text == old else text.replace(f"({old})", f"({new})")
        return text
    if "decision" in node:
        return node | {"decision": swap(node["decision"]), "chosen": swap(str(node["chosen"]))
                       if isinstance(node["chosen"], str) else node["chosen"]}
    return node | {"children": [retag_trace(c, swaps) for c in node.get("children", [])]}


def redraw_repeats(card_set: CardSet, traces: dict, seeds: int = 20) -> tuple[CardSet, dict[str, tuple]]:
    """The set with each repeat (repeats_in) given a new ability under its class's tilt
    (mutate.rewrite's draw, its job forced to the re-tagged one), drawn until it names only its
    class's home jobs and repeats nothing; and {card id: (old card, new card, new trace)}. Priced by the hand
    prices at the set's scales: price the new cards with the set's cost model afterwards."""
    from src.cards.mutate import IDENTITY, REWRITE_TRIES, _move

    jobs = tuple(card_set.notes["jobs"])
    cards = {c.id: c for c in card_set.cards}
    pools = Counter((c.aspects[0] if c.aspects else None, _key(c.abilities)) for c in card_set.cards if c.abilities)
    used = {full_name(c) for c in card_set.cards}
    keep = IDENTITY | {"Starting cost"}
    redrawn = {}
    for cid in repeats_in(card_set):
        card = cards[cid]
        aspect = card.aspects[0] if card.aspects else None
        home = set(home_jobs(aspect, jobs)) if aspect else set(jobs)
        force = {"Job": card.traits[0]} if card.type == "unit" and card.traits else None
        for k in range(seeds):
            out = _move(card_set, card, traces[cid], f"home-jobs:{k}", lambda label: label not in keep, force,
                        keep_subtitle=False, tries=REWRITE_TRIES)
            if out is None:
                continue
            new = out[0]
            key = _key(new.abilities)
            if (set(j for a in new.abilities for j in _named_jobs(a)) <= home and new.traits == card.traits
                    and pools[(aspect, key)] == 0 and pools[(None, key)] == 0 and full_name(new) not in used):
                pools[(aspect, _key(card.abilities))] -= 1
                pools[(aspect, key)] += 1
                used.discard(full_name(card))
                used.add(full_name(new))
                cards[cid] = new
                redrawn[cid] = (card, new, out[1])
                break
    return CardSet(card_set.name, [cards[c.id] for c in card_set.cards], card_set.notes), redrawn
