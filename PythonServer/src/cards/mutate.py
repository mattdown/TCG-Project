"""Changing what a card does, through the grammar: its derivation replayed with some decisions freed
(docs/stage-2-research-plan.md, I). The price loop uses these to rework cards a price can't fix.

- **Re-cost:** a unit's starting cost is set and every number decision is drawn again, so the
  ability keeps its shape but fits its new cost. The body comes first: the numbers start at the new
  cost's size (abilities.size_for_cost) and shrink until the unit keeps at least `min_body` stat
  points, so a re-cost doesn't trade stats for ability price (results.md, 2026-12-05).
- **Rewrite:** everything but the card's class, styles, kind, species and job is drawn again, under
  the class's tilt: a new ability for the same card.

A move draws from its own generator, seeded by the set's seed, the card and the round, so moving one
card never changes another. The result passes every stage a generated card does, keeps the card's
id and name, and is priced at the loop's current group scales (reprice.reprice_card).
"""
import json
import random
from dataclasses import dataclass, replace
from pathlib import Path

from src.cards.abilities import size_for_cost
from src.cards.costing import GROUP_SCALE
from src.cards.generate import generator_for
from src.cards.quality import skeleton
from src.cards.reprice import MAX_COST, reprice_card, scales_of
from src.cards.schema import Card, CardSet

# The decisions that only set a number, which the cost's size scales (abilities.size_for_cost).
NUMBERS = frozenset({"Amount", "By", "Token stats (power + health)", "Token power", "Up to", "Keyword value"})
# What a rewrite keeps: the card's identity. Its class, styles and kind aren't decisions (the
# generator records them), so the replay keeps them anyway.
IDENTITY = frozenset({"Job", "Species"})
REWRITE_TRIES = 60


@dataclass
class Move:
    card: str  # card id
    move: str  # "recost" or "rewrite" (or "buff", from the loop: card_mutations.py)
    reason: str
    old: dict  # the card before (Card.to_dict)
    new: dict


def traces_path(cards_path: Path) -> Path:
    """Where a set's derivation traces are saved: beside it, `<set>.traces.json`."""
    cards_path = Path(cards_path)
    return cards_path.with_name(cards_path.stem + ".traces.json")


def save_traces(traces: dict, path: Path):
    Path(path).write_text(json.dumps(traces, separators=(",", ":")))


def load_traces(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def _move(card_set: CardSet, card: Card, trace: dict, seed: str, free, force=None,
          keep_subtitle: bool = True, tries: int = 8, size_down: int = 0) -> tuple[Card, dict] | None:
    generator = generator_for(card_set, random.Random(f"{card_set.notes.get('seed', 0)}:{card.id}:{seed}"))
    generator.size_down = size_down
    attempt = generator.redraw(card, trace, free, force, tries)
    if attempt is None:
        return None
    new = replace(attempt.card, id=card.id, name=card.name, **({"subtitle": card.subtitle} if keep_subtitle else {}))
    return reprice_card(new, GROUP_SCALE, scales_of(card_set)), attempt.trace


def recost(card_set: CardSet, card: Card, trace: dict, cost: int, seed: str,
           min_body: int = 0) -> tuple[Card, dict] | None:
    """The unit with its numbers drawn again for a starting cost of `cost`, keeping its ability's
    shape and at least `min_body` stat points (2 more for each mana it ends dearer, if its ability
    doesn't fit); None for actions and plain units, or if no draw manages both."""
    if card.type != "unit" or not card.abilities or not 1 <= cost <= MAX_COST:
        return None
    shape = skeleton(card.abilities[0])
    for down in range(size_for_cost(cost) + 1):
        for k in range(3):
            out = _move(card_set, card, trace, f"{seed}:recost:{down}:{k}", lambda label: label in NUMBERS,
                        {"Starting cost": cost}, size_down=down)
            if (out and skeleton(out[0].abilities[0]) == shape
                    and out[0].power + out[0].health >= min_body + 2 * (out[0].cost - cost)):
                return out
    return None


def rewrite(card_set: CardSet, card: Card, trace: dict, seed: str) -> tuple[Card, dict] | None:
    """The card with a new ability drawn under its class's tilt, at its cost (a unit's starting cost
    is kept); None for plain units or if every draw fails."""
    if not card.abilities:
        return None
    keep = IDENTITY | {"Starting cost"}
    # About 1 draw in 17 passes every stage (set_1000_cc), so a free draw needs many tries.
    return _move(card_set, card, trace, f"{seed}:rewrite", lambda label: label not in keep, keep_subtitle=False,
                 tries=REWRITE_TRIES)
