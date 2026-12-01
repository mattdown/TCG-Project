"""Four spaces: how a class goes from generator weights to cards, decks and a place on the ring of play styles, as one
looping panel for the blog (part 2a), in the style of the design loop.

    uv run --project PythonServer python Blog/spaces_diagram.py          # Blog/build/spaces_diagram.html, opened

Run from the repository root. Everything on it is real: Ember's weights from src/cards/classes.py, three of its
cards from the final metagame's decks, the deck counts of the v8 search and price loop on set_1000_cr (decks played,
elites, the final matchup table, the decks its equilibrium plays at 1% or more), and each class's strongest decks on
the ring (playstyles_explainer.fits). The page plays on a loop with no controls, and holds still for readers who
prefer reduced motion.
"""
import argparse
import json
import webbrowser
from pathlib import Path

import numpy as np

from card_generation_visualiser import OUT  # next to this file; it puts PythonServer on the path
from card_lab import bake, describe
from playstyles_explainer import ARCHIVE, fits, own_arc
from src.cards import classes as cls  # noqa: E402
from src.cards.abilities import render as card_text  # noqa: E402
from src.cards.schema import load_card_set  # noqa: E402
from src.game.terms import ASPECT_NAMES, ASPECTS, TERMS  # noqa: E402

SERVER = Path(__file__).parents[1] / "PythonServer"
TEMPLATE = Path(__file__).with_name("spaces_diagram.html")
LOOP = SERVER / "data" / "price_loop" / "set_1000_cr_v8"
CLASS = "aspect_1"  # Ember
CARDS = ("S5-240", "S5-030", "S5-302")  # Chanterelle Scholar, Smoulder Insight, Morel Postman: in Ember's metagame decks
SUMMARY = ("Four spaces in an AI-playtested trading card game, each made from the one before: generation space (a "
           "class is a set of weights on the card generator), card space (the cards those weights make), deck space "
           "(every deck of a class's cards, narrowed by a deck search and a Nash equilibrium to the decks a good "
           "player would bring) and play-style space (where a deck lands on a ring of six play styles once played), "
           "with the check back from play style to the generator's weights.")
NAMES = {"aggro": "Aggro", "swarm": "Swarm", "growth": "Growth", "fortress": "Fortress", "control": "Control",
         "spells": "Spells"}


def weights(aspect: str) -> list[dict]:
    """What the generator does with each style for this class: its own two get signatures and leans multiplied,
    the neighbours half of that, the two across the ring never have their signatures made."""
    own, near, far = cls.CLASSES[aspect], cls.neighbours(aspect), cls.opposite(aspect)
    out = []
    for s in cls.STYLES:
        kind = "own" if s in own else "near" if s in near else "never" if s in far else "other"
        out.append({"style": NAMES[s], "kind": kind,
                    "weight": {"own": 1.0, "near": cls.NEIGHBOUR, "never": 0.0}.get(kind, 0.25)})
    return out


def diagram_data() -> dict:
    archive = json.loads(ARCHIVE.read_text())
    history = json.loads(ARCHIVE.with_suffix(".history.json").read_text())
    final = json.loads((LOOP / "final.json").read_text())
    card_set = load_card_set(LOOP / "set_1000_cr.json")
    mix = np.array(final["mix"])
    cards = []
    for i in CARDS:
        c = card_set[i]
        cards.append({"name": c.name, "type": c.type, "cost": c.cost, "power": c.power, "health": c.health,
                      "text": card_text(c.abilities[0], c.type) if c.abilities else ""})
    return {
        "class": {"aspect": CLASS, "name": ASPECT_NAMES[CLASS], "styles": [NAMES[s] for s in cls.CLASSES[CLASS]]},
        "signature": cls.SIGNATURE, "lean": cls.LEAN, "neighbour": cls.NEIGHBOUR,
        "weights": weights(CLASS),
        "cards": cards,
        "funnel": {"played": len(history), "elites": len(archive["elites"]), "table": len(final["decks"]),
                   "equilibrium": int((mix >= 0.01).sum())},
        "styles": [NAMES[s] for s in cls.STYLES],
        "fits": [{"aspect": f["aspect"], "name": ASPECT_NAMES[f["aspect"]], "angle": f["angle"], "length": f["length"],
                  "own": own_arc(f["angle"], cls.CLASSES[f["aspect"]])} for f in fits(archive)],
        "aspects": list(ASPECTS),
        "terms": {"unit": TERMS["unit"]},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=OUT / "spaces_diagram.html")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    data = diagram_data()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(describe(bake(TEMPLATE, data, set()), "Four spaces", SUMMARY))
    print(f"Wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")
    if not args.no_browser:
        webbrowser.open(args.out.resolve().as_uri())


if __name__ == "__main__":
    main()
