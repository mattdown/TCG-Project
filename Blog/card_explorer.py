"""Card explorer: every card of a generated set, drawn like the client's, with filters by class.

    uv run --project PythonServer python Blog/card_explorer.py                  # set_1000_c → Blog/build/card_explorer.html
    uv run --project PythonServer python Blog/card_explorer.py --cards PythonServer/data/price_loop/set_1000_c_v7c_best/set_1000_c.json \
        --before PythonServer/cardsets/set_1000_c.json                          # a repriced set, with what changed
    uv run --project PythonServer python Blog/card_explorer.py --cards PythonServer/data/price_loop/set_1000_cr_v8/set_1000_cr.json \
        --decks PythonServer/data/price_loop/set_1000_cr_v8/final.json     # and the metagame's decks
    uv run --project PythonServer python Blog/card_explorer.py --cards PythonServer/data/price_loop/set_1000_cb_v8_loop/set_1000.json \
        --before PythonServer/cardsets/set_1000_cb.json --decks PythonServer/data/price_loop/set_1000_cb_v8_loop/final.json

Run from the repository root. The page is one self-contained file (cards and any painted art baked in). Filters:
class (each with its two play styles on the ring; class cards in their class's frame), card type, cost, ability kind, price group, job and keyword,
and a text search; tap a card for its details and ability tree. With --before, each card also shows its cost and
stats in that set, and a filter keeps only the cards that changed. With --decks (a price loop's final.json or a
metagame table from scripts.metagame), each class's best deck (the one its equilibrium plays most, as the server
offers) and every other deck of the table, with its win rate against the table and share of the mix; tap one to
see only its cards and its cost curve.

The card lab (card_lab.py) shows how cards are generated; this shows what a finished set holds.
"""
import argparse
import json
import webbrowser
from collections import Counter
from pathlib import Path

import numpy as np

from card_lab import bake, describe  # card_lab puts PythonServer on sys.path
from src.cards.abilities import render  # noqa: E402
from src.cards.art import art_key  # noqa: E402
from src.cards.classes import CLASSES  # noqa: E402
from src.cards.costing import price_group  # noqa: E402
from src.cards.schema import Card, CardSet, load_card_set  # noqa: E402
from src.deck_search.metagame import qre  # noqa: E402
from src.game.decks import deck_class  # noqa: E402
from src.game.terms import ASPECT_NAMES, ASPECTS, keyword_text  # noqa: E402

ROOT = Path(__file__).parents[1]
PAGE = Path(__file__).with_name("card_explorer.html")
DEFAULT_CARDS = ROOT / "PythonServer" / "cardsets" / "set_1000_c.json"
OUT = Path(__file__).parent / "build" / "card_explorer.html"


def kind_of(card: Card) -> str:
    if card.abilities:
        return card.abilities[0]["kind"]
    return "keywords" if card.keywords else "vanilla"


def card_json(card: Card, before: Card | None = None) -> dict:
    ability = card.abilities[0] if card.abilities else None
    aspect = card.aspects[0] if card.aspects else None
    out = {"id": card.id, "name": card.name, "subtitle": card.subtitle, "type": card.type, "cost": card.cost,
           "power": card.power, "health": card.health, "aspect": aspect,
           "traits": list(card.traits), "keywords": [keyword_text(k, v) for k, v in card.keywords],
           "keyword_names": [k for k, _ in card.keywords], "kind": kind_of(card),
           "text": render(ability, card.type) if ability else "",
           "group": price_group(ability, card.type) if ability else f"{card.type}, {kind_of(card)}",
           "tree": ability, "art": art_key(card.name, card.subtitle, card.aspects)}
    if before is not None and (before.cost, before.power, before.health) != (card.cost, card.power, card.health):
        out["before"] = {"cost": before.cost, "power": before.power, "health": before.health}
    return out


def label(path: Path) -> str:
    path = path.resolve()
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name


def decks_data(card_set: CardSet, table: dict) -> list[dict]:
    """The metagame's decks, strongest first within each class: cards with copies, win rate against the
    table, share of the mix (the saved one, else the smoothed equilibrium's), and whether it's the class's
    best deck (the one the mix plays most)."""
    ids = {c.id for c in card_set.cards}
    decks = [list(d) for d in table["decks"]]
    if missing := sorted({i for d in decks for i in d} - ids):
        raise ValueError(f"the decks hold cards that aren't in {card_set.name}: {missing[:5]}")
    wins = np.array(table["table"]).mean(1)
    mix = np.array(table["mix"]) if "mix" in table else qre(np.array(table["table"]))
    classes = [deck_class([card_set[i] for i in d]) for d in decks]
    best = {}
    for k, a in enumerate(classes):
        if a and (a not in best or mix[k] > mix[best[a]]):
            best[a] = k
    out = [{"class": a, "cards": dict(Counter(d)), "size": len(d), "win": round(float(wins[k]), 4),
            "share": round(float(mix[k]), 4), "best": best.get(a) == k,
            "neutral": round(sum(not card_set[i].aspects for i in d) / len(d), 3)}
           for k, (d, a) in enumerate(zip(decks, classes))]
    return sorted(out, key=lambda d: (d["class"] or "", not d["best"], -d["win"]))


def explorer_data(card_set: CardSet, before: CardSet | None = None, source: str | None = None,
                  before_source: str | None = None, decks: dict | None = None, decks_source: str | None = None) -> dict:
    old = {c.id: c for c in before.cards} if before else {}
    cards = [card_json(c, old.get(c.id)) for c in card_set.cards]
    classes = [{"aspect": a, "name": ASPECT_NAMES[a], "styles": list(CLASSES.get(a, ()))} for a in ASPECTS]
    return {"name": card_set.name, "source": source or card_set.name,
            "before": (before_source or before.name) if before else None, "cards": cards, "classes": classes,
            "jobs": sorted({t for c in cards for t in c["traits"]}),
            "groups": [g for g, _ in Counter(c["group"] for c in cards).most_common()],
            "decks": decks_data(card_set, decks) if decks else [], "decks_source": decks_source}


def summary(data: dict) -> tuple[str, str]:
    n = len(data["cards"])
    return f"Card Explorer: {data['name']}", (
        f"All {n} cards of {data['name']}, a generated set for an original trading card game: mushrooms with jobs, "
        "in six classes (habitats) and neutral cards. Filter by class, type, cost, ability kind, job and keyword.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cards", type=Path, default=DEFAULT_CARDS)
    parser.add_argument("--before", type=Path, help="the same set at other prices, to show what changed")
    parser.add_argument("--decks", type=Path, help="a price loop's final.json or a metagame table of this set")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    card_set = load_card_set(args.cards)
    data = explorer_data(card_set, load_card_set(args.before) if args.before else None, label(args.cards),
                         label(args.before) if args.before else None,
                         json.loads(args.decks.read_text()) if args.decks else None, label(args.decks) if args.decks else None)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(describe(bake(PAGE, data, {c["art"] for c in data["cards"]}, frames=True), *summary(data)))
    print(f"Wrote {args.out} ({len(data['cards'])} cards" + (f", {len(data['decks'])} decks)" if data["decks"] else ")"))
    if not args.no_browser:
        webbrowser.open(args.out.resolve().as_uri())


if __name__ == "__main__":
    main()
