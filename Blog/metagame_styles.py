"""How the metagame plays: the final matchup table's decks on the ring of play styles, measured against the
equilibrium mix, as one panel for the blog (part 2's result).

    uv run --project PythonServer python Blog/metagame_styles.py            # Blog/build/metagame_styles.html, opened
    uv run --project PythonServer python Blog/metagame_styles.py --replay   # play the games again (~2 minutes)

Run from the repository root. The play styles explainer places decks by their games against random decks; the decks
that matter are the ones a good player brings. So each of the 36 decks of the price loop's final table (LOOP) plays
a field of 16 decks drawn from the table's equilibrium mix (price_loop.mix_field), in both seats, with the v8 agent:
32 games a deck, on the loop's final prices. The games are saved next to the loop's table (CACHE) and replayed only
with --replay.

The ring is centred on the metagame: each measure in standard deviations from the 36 decks' own mean, not the
random decks' the search used. Against the mix every deck's measures shift the same way (strong opponents give more
damage to absorb and more units to remove: the table's mean Fortress measure is about twice the random decks'), so
on the search's reference the whole metagame would sit in one corner. Centred, a deck's place is how it plays
compared with the other decks a good player meets.

Each class's centre is its table decks' mean place weighted by their share of the mix; a class the mix hardly
plays (under 5% in all) is shown unweighted and marked as such.
"""
import argparse
import json
import random
import webbrowser
from pathlib import Path

import numpy as np

from card_generation_visualiser import OUT  # next to this file; it puts PythonServer on the path
from card_lab import bake, describe
from playstyles_explainer import ARCHIVE, own_arc
from src.cards import classes as cls  # noqa: E402
from src.cards.schema import load_card_set  # noqa: E402
from src.deck_search.map_elites import STYLE_MEASURES, Evaluator, ring_point  # noqa: E402
from src.deck_search.price_loop import mix_field  # noqa: E402
from src.game.decks import deck_class  # noqa: E402
from src.game.terms import ASPECT_NAMES, ASPECTS  # noqa: E402

SERVER = Path(__file__).parents[1] / "PythonServer"
TEMPLATE = Path(__file__).with_name("metagame_styles.html")
LOOP = SERVER / "data" / "price_loop" / "set_1000_cr_v8"
CACHE = SERVER / "data" / "metagame" / "set_1000_cr_v8.styles.json"
AGENT = SERVER / "models" / "tcgnet_v8.pt"
OPPONENTS, SEED, WORKERS = 16, 0, 8
IN_MIX = 0.05  # a class with less of the mix than this is barely played: shown unweighted, and not counted
NAMES = {"aggro": "Aggro", "swarm": "Swarm", "growth": "Growth", "fortress": "Fortress", "control": "Control",
         "spells": "Spells"}
SUMMARY = ("How the metagame of an AI-playtested trading card game plays: the 36 decks of the final matchup table, "
           "each played against a field drawn from the table's Nash (smoothed) equilibrium, placed on a ring of six "
           "play styles and sized by how often the equilibrium brings them, with each class's centre.")


def play(final: dict, card_set) -> list[dict]:
    """Each table deck's fitness and style measures against a field drawn from the mix."""
    decks = [tuple(d) for d in final["decks"]]
    field = mix_field(decks, np.array(final["mix"]), OPPONENTS, random.Random(SEED))
    with Evaluator(card_set, field, str(AGENT), WORKERS, SEED) as evaluate:
        results = evaluate(decks)
    return [{"fitness": f, "measures": m} for f, m, *_ in results]


def styles_data(replay: bool = False) -> dict:
    final = json.loads((LOOP / "final.json").read_text())
    card_set = load_card_set(LOOP / "set_1000_cr.json")
    if replay or not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps({"agent": AGENT.stem, "opponents": OPPONENTS, "seed": SEED,
                                     "decks": play(final, card_set)}))
    played = json.loads(CACHE.read_text())["decks"]
    random_ref = json.loads(ARCHIVE.read_text())["reference"]  # the search's random decks, for the shift
    values = np.array([[r["measures"][m] for m in STYLE_MEASURES] for r in played])
    reference = {m: (float(values[:, k].mean()), float(values[:, k].std()) or 1.0) for k, m in enumerate(STYLE_MEASURES)}
    mix = np.array(final["mix"])
    decks = []
    for d, w, r in zip(final["decks"], mix, played):
        angle, length = ring_point(r["measures"], reference)
        decks.append({"c": ASPECTS.index(deck_class([card_set[i] for i in d])), "a": angle, "r": round(length, 3),
                      "w": round(float(w), 4), "f": r["fitness"]})
    classes = []
    for k, a in enumerate(ASPECTS):
        mine = [d for d in decks if d["c"] == k]
        share = sum(d["w"] for d in mine)
        weights = np.array([d["w"] for d in mine]) if share >= IN_MIX else np.ones(len(mine))
        xy = np.array([[d["r"] * np.cos(np.radians(d["a"])), d["r"] * np.sin(np.radians(d["a"]))] for d in mine])
        cx, cy = weights @ xy / weights.sum()
        angle = float(np.degrees(np.arctan2(cy, cx)) % 360)
        classes.append({"aspect": a, "name": ASPECT_NAMES[a], "styles": [NAMES[s] for s in cls.CLASSES[a]],
                        "share": round(share, 4), "in_mix": share >= IN_MIX, "angle": round(angle, 1),
                        "length": round(float(np.hypot(cx, cy)), 3), "own": own_arc(angle, cls.CLASSES[a])})
    radii = [d["r"] for d in decks]
    return {"decks": decks, "classes": classes, "styles": [NAMES[s] for s in cls.STYLES],
            "config": {"decks": len(decks), "opponents": OPPONENTS, "games": 2 * OPPONENTS, "agent": AGENT.stem,
                       "in_mix_decks": int((mix >= 0.01).sum()), "r_max": round(float(max(radii)) * 1.05, 2)},
            "shift": {m: [round(reference[m][0], 2), round(float(random_ref[m][0]), 2)] for m in STYLE_MEASURES}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--replay", action="store_true", help="play the table's decks against the mix again")
    parser.add_argument("--out", type=Path, default=OUT / "metagame_styles.html")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    data = styles_data(args.replay)
    for c in data["classes"]:
        print(f"{c['name']:7} {c['share']:5.1%} of the mix, centre {c['angle']:5.1f} degrees, length {c['length']:.2f}"
              f"{', own arc' if c['own'] else ''}{'' if c['in_mix'] else ' (unweighted: not in the mix)'}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(describe(bake(TEMPLATE, data, set()), "How the metagame plays", SUMMARY))
    print(f"Wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")
    if not args.no_browser:
        webbrowser.open(args.out.resolve().as_uri())


if __name__ == "__main__":
    main()
