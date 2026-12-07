"""Card mutations in the price loop: rework the cards no deck plays (docs/stage-2-research-plan.md, I).

A price can't revive a card whose ability does too little, or give a class a top end it was never
generated with. After each round's repricing, each class's dead ability cards (in no deck the mix
plays and no top elite of the round's search, for `dead_rounds` rounds in a row) are reworked through
the grammar (src/cards/mutate.py):
- re-cost into a cost its class is short of (all its cards against the plain units' COST_WEIGHTS;
  picked in proportion to how short), if the card is a unit with numbers to scale;
- otherwise rewritten: a new ability under the class's tilt.

Each class gets `per_class` moves a round and the weakest class (lowest mean against the mix) twice
that; a moved card waits `cooldown` rounds before it can move again, so the next rounds' searches can
judge it. Moves aren't measured on their own: the next best-response search plays the card or it
stays dead. A move keeps the card's class and styles, so a class's identity holds by construction.

A re-cost keeps a full body: at least the median stats of the set's class units with abilities at
its new cost. A moved card that stays dead is buffed (card_fixes.buff, a mana's worth) up to
`max_buffs` times before it can move again: nothing else reprices a single card upwards, and in the
first mutation run a moved card's price was its final one (results.md, 2026-12-05).
"""
import random
from collections import Counter
from dataclasses import asdict, dataclass

import numpy as np

from src.cards.abilities import render
from src.cards.mutate import NUMBERS, Move, recost, rewrite
from src.cards.schema import Card, CardSet
from src.cards.trace import flatten
from src.cards.vanilla import COST_WEIGHTS, stat_budget
from src.deck_search.card_fixes import buff
from src.deck_search.map_elites import Deck
from src.game.decks import deck_class


@dataclass
class MutateConfig:
    per_class: int = 4  # moves per class per round (the weakest class gets twice as many)
    dead_rounds: int = 2  # rounds a card must go unplayed before it moves
    cooldown: int = 2  # rounds before a moved card can move again
    elites_per_class: int = 10  # the search's top elites per class count as played
    min_share: float = 0.005  # decks the mix plays at least this much count as played
    min_gap: float = 1.0  # a re-cost needs the class this many units short at the new cost
    max_buffs: int = 2  # a moved card that stays dead is buffed this many times before it moves again
    seed: int = 0


def played(card_set: CardSet, decks: list[Deck], mix: np.ndarray, elites: list[Deck], min_share: float) -> set[str]:
    """Every card in a deck the mix plays or in one of the search's top elites."""
    out = set()
    for d, m in zip(decks, mix):
        if m >= min_share:
            out.update(d)
    for d in elites:
        out.update(d)
    return out


def curve_gaps(cards: list[Card]) -> dict[int, float]:
    """How many cards a class is short of at each cost, against COST_WEIGHTS. All its cards count:
    its actions sit at 1–3 mana, so its units fill the top of the curve."""
    total = sum(COST_WEIGHTS.values())
    have = Counter(c.cost for c in cards)
    return {cost: len(cards) * w / total - have[cost] for cost, w in COST_WEIGHTS.items()}


def bodies(card_set: CardSet) -> dict[int, list[int]]:
    """Each cost's stat totals of the set's class units with abilities: what a re-cost should keep."""
    out: dict[int, list[int]] = {}
    for c in card_set.cards:
        if c.type == "unit" and c.aspects and c.abilities:
            out.setdefault(c.cost, []).append(c.power + c.health)
    return out


def min_body(card: Card, cost: int, peers: dict[int, list[int]]) -> int:
    """The stats a re-cost to `cost` keeps: its peers' median there, else the card's own share of its
    stat budget."""
    if len(peers.get(cost, [])) >= 3:
        return int(np.median(peers[cost]))
    return round((card.power + card.health) * stat_budget(cost) / stat_budget(card.cost))


def scalable(trace: dict) -> bool:
    """A card has numbers a re-cost could scale."""
    return any(label in NUMBERS for label, _ in flatten(trace))


def _text(card: Card) -> str:
    return render(card.abilities[0], card.type) if card.abilities else ""


class Mutator:
    """Keeps each card's derivation trace and how long it has gone unplayed, across rounds."""

    def __init__(self, traces: dict, cfg: MutateConfig):
        self.traces = traces
        self.cfg = cfg
        self.unplayed: Counter = Counter()
        self.moved: dict[str, int] = {}  # card id → round it last moved or was buffed
        self.buffs: Counter = Counter()  # card id → buffs since its last move

    def step(self, card_set: CardSet, decks: list[Deck], mix: np.ndarray, value: np.ndarray, elites: list[Deck],
             round_: int, log=print) -> tuple[CardSet, list[dict]]:
        """The set with this round's moves applied, and the moves."""
        cfg = self.cfg
        used = played(card_set, decks, mix, elites, cfg.min_share)
        for c in card_set.cards:
            self.unplayed[c.id] = 0 if c.id in used else self.unplayed[c.id] + 1
        classes = [deck_class([card_set[i] for i in d]) for d in decks]
        means = {c: float(np.mean([v for v, k in zip(value, classes) if k == c])) for c in set(classes)}
        weakest = min(means, key=means.get) if means else None
        rng = random.Random(f"{cfg.seed}:{round_}")
        by_id = {c.id: c for c in card_set.cards}
        moves: list[dict] = []
        peers = bodies(card_set)
        for aspect in sorted({c.aspects for c in card_set.cards if c.aspects}):
            pool = [c for c in card_set.cards if c.aspects == aspect]
            dead = [c for c in pool if c.abilities and c.id in self.traces
                    and self.unplayed[c.id] >= cfg.dead_rounds
                    and round_ - self.moved.get(c.id, -cfg.cooldown) >= cfg.cooldown]
            for card in [c for c in dead if c.id in self.moved and self.buffs[c.id] < cfg.max_buffs]:
                new = buff(card)
                if new == card:
                    continue
                self.buffs[card.id] += 1
                reason = f"moved, then unplayed {self.unplayed[card.id]} rounds; buff {self.buffs[card.id]} of {cfg.max_buffs}"
                by_id[card.id] = new
                self.moved[card.id] = round_
                self.unplayed[card.id] = 0
                moves.append(asdict(Move(card.id, "buff", reason, _summary(card), _summary(new))) | {"round": round_})
                log(f"  buff {card.id} {card.name}: {card.cost}m {card.power}/{card.health} → {new.cost}m {new.power}/{new.health}")
            buffed = {m["card"] for m in moves}
            dead = [c for c in dead if c.id not in buffed]
            rng.shuffle(dead)
            dead.sort(key=lambda c: -self.unplayed[c.id])
            budget = cfg.per_class * (2 if aspect[0] == weakest else 1)
            gaps = curve_gaps(pool)
            for card in dead[:budget]:
                trace = self.traces[card.id]
                # A cost the class is short of, in proportion to how short (the biggest gap alone would
                # send every move to the same cost), at least 2 mana from the card's own.
                short = {k: g for k, g in gaps.items() if g >= cfg.min_gap and abs(k - card.cost) >= 2}
                cost = rng.choices(list(short), list(short.values()))[0] if short else None
                out, move, reason = None, "", ""
                if card.type == "unit" and scalable(trace) and cost is not None:
                    out = recost(card_set, card, trace, cost, f"{cfg.seed}:{round_}", min_body(card, cost, peers))
                    move, reason = "recost", f"unplayed {self.unplayed[card.id]} rounds; class {gaps[cost]:.1f} units short at {cost} mana"
                if out is None:
                    out = rewrite(card_set, card, trace, f"{cfg.seed}:{round_}")
                    move, reason = "rewrite", f"unplayed {self.unplayed[card.id]} rounds"
                if out is None:
                    continue
                new, new_trace = out
                if move == "recost":
                    gaps[card.cost] += 1
                    gaps[new.cost] = gaps.get(new.cost, 0) - 1
                by_id[card.id] = new
                self.traces[card.id] = new_trace
                self.moved[card.id] = round_
                self.buffs[card.id] = 0
                self.unplayed[card.id] = 0
                moves.append(asdict(Move(card.id, move, reason, _summary(card), _summary(new))) | {"round": round_})
                log(f"  {move} {card.id} {card.name}: {card.cost}m {card.power}/{card.health} {_text(card)[:70]}"
                    f" → {new.cost}m {new.power}/{new.health} {_text(new)[:70]}")
        if not moves:
            return card_set, []
        moved = {m["card"] for m in moves if m["move"] != "buff"}
        fixes = {k: v for k, v in card_set.notes.get("card_fixes", {}).items() if k not in moved}  # a new card starts unfixed
        notes = card_set.notes | {"card_fixes": fixes, "mutations": card_set.notes.get("mutations", []) + moves}
        return CardSet(card_set.name, [by_id[c.id] for c in card_set.cards], notes), moves


def _summary(card: Card) -> dict:
    return {"cost": card.cost, "power": card.power, "health": card.health, "text": _text(card),
            "subtitle": card.subtitle, "ability": card.abilities[0] if card.abilities else None}
