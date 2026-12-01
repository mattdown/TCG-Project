"""Five spaces: how generator weights and prices make the cards, and the cards decks and a place on the ring of play styles, as one
looping panel for the blog (part 2a), in the style of the design loop.

    uv run --project PythonServer python Blog/spaces_diagram.py          # Blog/build/spaces_diagram.html, opened

Run from the repository root. It's abstract, but drawn from the real thing:
- generation space: every option weight the card generator consults (counted by generating a set with a recording
  tracer), and each class's multipliers on them (src/cards/classes.tilt: its two styles and its bridge cards), plus
  the neutral cards' (one style each, or none), as log2 vectors projected to 3D with PCA;
- pricing space: what a card pays for its ability, a hand-written value per effect times its price group's scale;
  each group's scale before and after the price loop (src/cards/costing.py, the loop's set notes);
- card space: the 1,000 cards of the loop's final set, one rectangle each, coloured by class (grey: neutral);
- deck space: two decks of the final equilibrium, its two most played, their cards pulled out of the set;
- play-style space: each class's strongest decks on the ring (playstyles_explainer.fits). The page plays on a loop with no controls, and holds still for readers who
prefer reduced motion.
"""
import argparse
import json
import random
import webbrowser
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from card_generation_visualiser import OUT  # next to this file; it puts PythonServer on the path
from card_lab import bake, describe
from playstyles_explainer import ARCHIVE, fits, own_arc
from src.cards import classes as cls  # noqa: E402
from src.cards import trace  # noqa: E402
from src.cards.costing import EFFECT_VALUE  # noqa: E402
from src.cards.generate import JOBS, generate_card_set  # noqa: E402
from src.cards.schema import load_card_set  # noqa: E402
from src.deck_search.price_loop import card_group  # noqa: E402
from src.game.decks import deck_class  # noqa: E402
from src.game.terms import ASPECT_NAMES, ASPECTS  # noqa: E402

SERVER = Path(__file__).parents[1] / "PythonServer"
TEMPLATE = Path(__file__).with_name("spaces_diagram.html")
LOOP = SERVER / "data" / "price_loop" / "set_1000_cr_v8"
DECKS = 2  # decks shown in deck space: the most played deck of each of the equilibrium's two most played classes
FLOOR = 1 / 8  # a weight of 0 (never made) is drawn as 1/8, so its log stays finite
SUMMARY = ("Five spaces in an AI-playtested trading card game: generation space (a class is a set of weights on "
           "the card generator) and pricing space (what each ability costs) make card space (the cards), deck space "
           "(every deck of a class's cards, narrowed by a deck search and a Nash equilibrium to the decks a good "
           "player would bring) and play-style space (where a deck lands on a ring of six play styles once played), "
           "with the metagame feeding back into the cards, the prices and, later, the weights.")
NAMES = {"aggro": "Aggro", "swarm": "Swarm", "growth": "Growth", "fortress": "Fortress", "control": "Control",
         "spells": "Spells"}


def generator_options(cards: int = 1000, seed: int = 0) -> list[tuple[str, object]]:
    """Every (decision, option) weight the generator consults while making a class set: the axes of generation
    space. Recorded by wrapping the tracer's weighting, which every choice goes through."""
    seen: dict[str, set] = defaultdict(set)
    tilted = trace.Tracer._tilted

    def record(self, label, options):
        seen[label].update(options)
        return tilted(self, label, options)
    trace.Tracer._tilted = record
    try:
        generate_card_set(cards, seed=seed, classes=True, prefix="G")
    finally:
        trace.Tracer._tilted = tilted
    return [(label, option) for label in sorted(seen) for option in sorted(seen[label], key=repr)]


def generation_points(axes: list[tuple[str, object]]) -> list[dict]:
    """Each class's three kinds of card (one style, the other, both) and the neutrals' (one style each, or plain)
    as log2 multiplier vectors over the axes, projected to 3D with PCA."""
    variants = []
    for k, a in enumerate(ASPECTS):
        s1, s2 = cls.CLASSES[a]
        for styles in ((s1,), (s2,), (s1, s2)):
            variants.append((k, cls.tilt(styles, a, JOBS)))
    variants += [(-1, cls.tilt((s,))) for s in cls.STYLES] + [(-1, {})]
    x = np.array([[np.log2(max(t.get(label, {}).get(option, 1.0), FLOOR)) for label, option in axes] for _, t in variants])
    x -= x.mean(0)
    _, _, vt = np.linalg.svd(x, full_matrices=False)
    xyz = x @ vt[:3].T
    xyz /= np.abs(xyz).max()
    return [{"c": k, "xyz": np.round(p, 4).tolist()} for (k, _), p in zip(variants, xyz)]


def diagram_data() -> dict:
    archive = json.loads(ARCHIVE.read_text())
    final = json.loads((LOOP / "final.json").read_text())
    card_set = load_card_set(LOOP / "set_1000_cr.json")
    mix = np.array(final["mix"])
    axes = generator_options()
    moved = {(label, option) for s in cls.STYLES for label, options in cls.OFFSETS[s].items() for option in options}
    ids = [c.id for c in card_set.cards]
    order = list(range(len(ids)))
    random.Random(0).shuffle(order)  # the cards' places in the panel: a mixed pool, not sorted by class
    index = {ids[i]: k for k, i in enumerate(order)}
    decks, classes = [], set()
    for d in np.argsort(-mix):  # the most played deck of each of the most played classes
        deck = final["decks"][d]
        c = ASPECTS.index(deck_class([card_set[i] for i in deck]))
        if c in classes:
            continue
        classes.add(c)
        decks.append({"class": c, "share": round(float(mix[d]), 4), "cards": sorted({index[i] for i in deck}),
                      "size": len(deck)})
        if len(decks) == DECKS:
            break
    start = load_card_set(SERVER / "cardsets" / "set_1000_cr.json").notes["group_scale"]
    sizes = Counter(card_group(c) for c in card_set.cards if c.abilities)
    scales = card_set.notes["group_scale"]
    pricing = {"effects": len(EFFECT_VALUE), "fixes": len(card_set.notes.get("card_fixes", [])),
               "groups": [{"group": g, "cards": k, "start": start.get(g, 1.0), "final": scales.get(g, 1.0)}
                          for g, k in sizes.most_common()]}
    pricing["fixed"] = sorted(index[i] for i in card_set.notes.get("card_fixes", {}))
    return {
        "pricing": pricing,
        "dims": len(axes), "moved": len(moved & set(axes)),
        "points": generation_points(axes),
        "cards": [ASPECTS.index(card_set.cards[i].aspects[0]) if card_set.cards[i].aspects else -1 for i in order],
        "decks": decks,
        "funnel": {"equilibrium": int((mix >= 0.01).sum()), "table": len(final["decks"])},
        "styles": [NAMES[s] for s in cls.STYLES],
        "fits": [{"aspect": f["aspect"], "name": ASPECT_NAMES[f["aspect"]], "angle": f["angle"], "length": f["length"],
                  "own": own_arc(f["angle"], cls.CLASSES[f["aspect"]])} for f in fits(archive)],
        "classes": [{"aspect": a, "name": ASPECT_NAMES[a]} for a in ASPECTS],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=OUT / "spaces_diagram.html")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    data = diagram_data()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(describe(bake(TEMPLATE, data, set()), "Five spaces", SUMMARY))
    print(f"Wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")
    if not args.no_browser:
        webbrowser.open(args.out.resolve().as_uri())


if __name__ == "__main__":
    main()
