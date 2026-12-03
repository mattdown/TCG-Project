"""Play styles explainer: the six play styles on the ring, what the card generator makes for each, and how each
is measured in games, animated for the blog (part 2).

    uv run --project PythonServer python Blog/playstyles_explainer.py              # Blog/build/playstyles_explainer.html, opened
    uv run --project PythonServer --with playwright python Blog/playstyles_explainer.py --render   # also the .mp4

Run from the repository root; it uses PythonServer's environment and takes a second. Everything on the page is
read from the code or a real run and baked in:

- the ring, the classes and what each style leans to come from src/cards/classes.py (STYLES, CLASSES, OFFSETS,
  ACTION_SHARE, zeros, NEIGHBOUR, BRIDGE, home_jobs), translated into words by READABLE below;
- the measures are the ones MAP-Elites records for every deck it plays (src/deck_search/map_elites.py: play,
  Tally), and a deck's place on the ring is ring_point: each measure in standard deviations from the first
  random decks' mean, summed as six vectors 60 degrees apart;
- the decks are the elites of a real per-class search with the v8 agent on set_1000_cr (ARCHIVE): 2,500 decks
  played, about 85 elites a class.
"""
import argparse
import json
import webbrowser
from pathlib import Path

import numpy as np

from card_generation_visualiser import OUT, render  # next to this file; it puts PythonServer on the path
from card_lab import bake, describe
from src.cards import classes as cls  # noqa: E402
from src.cards.schema import load_card_set  # noqa: E402
from src.deck_search.map_elites import STYLE_MEASURES, ring_point  # noqa: E402
from src.game.terms import ASPECT_NAMES, ASPECTS, TERMS, keyword_text  # noqa: E402

ROOT = Path(__file__).parents[1]
TEMPLATE = Path(__file__).with_name("playstyles_explainer.html")
ARCHIVE = ROOT / "PythonServer" / "data" / "elites" / "set_1000_cr.tcgnet_v8.json"
SUMMARY = ("The six play styles of an AI-playtested trading card game (aggro, swarm, growth, fortress, control and "
           "spells) on a ring, where each class takes two neighbouring styles: what the card generator makes more of "
           "for each style and never makes for a class's opposite styles, how each style is measured in self-play "
           "games, how six measures place a deck on the ring, and where real elite decks from a MAP-Elites search land.")
TOP = 0.1  # a class's strongest decks: its top tenth by fitness

HERO = TERMS["hero"]
IDEAS = {
    "aggro": f"End it fast: hit the enemy {HERO}, not the board.",
    "swarm": "Go wide: many small bodies, and payoffs for having them.",
    "growth": "Build up: bigger units and more mana as the game goes on.",
    "fortress": f"Outlast: protect your {HERO} and soak up the hits.",
    "control": "Answer everything: remove, freeze and bounce what they play.",
    "spells": "Card advantage: draw, and chain actions together.",
}
# What each style's measure counts (map_elites.play and Tally), in words and as a formula.
MEASURES = {
    "aggro": (f"share of its damage that hits the enemy {HERO}",
              f"\\frac{{\\text{{damage to the enemy {HERO}}}}}{{\\text{{all damage it deals}}}}"),
    "swarm": ("units it has in play at the end of its turns",
              "\\text{mean units in play at the end of your turns}"),
    "growth": ("stat bonuses on its units, plus mana crystals gained",
               "\\text{mean stat bonuses at turn end} + \\frac{\\text{crystals gained}}{\\text{games}}"),
    "fortress": ("healing, plus damage its Guard units absorb",
                 "\\frac{\\text{healing} + \\text{damage taken by your Guard units}}{\\text{games}}"),
    "control": ("enemy units removed outside combat",
                "\\frac{\\text{enemy units defeated by abilities, bounced or frozen}}{\\text{games}}"),
    "spells": ("actions played, plus extra cards drawn",
               "\\frac{\\text{actions played} + \\text{cards drawn by abilities}}{\\text{games}}"),
}
# The sampler's options (classes.OFFSETS), as a reader would say them.
READABLE = {
    ("Effect", "damage_hero"): f"damage to the enemy {HERO}", ("Effect", "modify_stat"): "power for a turn",
    ("Effect", "summon"): "summoning tokens", ("Effect", "buff"): "lasting buffs",
    ("Effect", "gain_crystal"): "gaining mana crystals", ("Effect", "heal_hero"): f"healing your {HERO}",
    ("Effect", "remove_damage"): "removing damage", ("Effect", "grant_keyword"): "granting keywords",
    ("Effect", "deal_damage"): "damage to units", ("Effect", "defeat"): "defeating units",
    ("Effect", "freeze"): "freezing", ("Effect", "return_to_hand"): "returning units to hand",
    ("Effect", "discard"): "making the opponent discard", ("Effect", "draw"): "drawing cards",
    ("Trigger", "on_attack_hero"): f"“when this attacks the {HERO}”", ("Trigger", "on_attack"): "“when this attacks”",
    ("Trigger", "token_summoned"): "“when you summon a token”", ("Trigger", "another_played"): "“when you play another card”",
    ("Trigger", "ally_defeated"): "“when an ally is defeated”", ("Trigger", "end_of_turn"): "end-of-turn triggers",
    ("Trigger", "damaged"): "“when this survives damage”", ("Trigger", "start_of_turn"): "start-of-turn triggers",
    ("Trigger", "opposing_defeated"): "“when an enemy unit is defeated”", ("Trigger", "on_defeated"): "“when this is defeated”",
    ("Trigger", "action_played"): "“when you play an action”",
    ("Archetype", "attacker"): "attacker-shaped units (more power)", ("Archetype", "defender"): "defender-shaped units (more health)",
    ("Cost to pay", "damage_hero"): f"costs paid in your own {HERO}'s health",
    ("Count what", "job"): "“for each unit of a job”", ("Count what", "played"): "“for each card played this turn”",
    ("Count what", "hand"): "“for each card in your hand”",
    ("Condition", "count"): "“if you have N or more…”", ("Condition", "behind_on_health"): "“if you're behind on health”",
    ("Condition", "played"): "“if you've played 2 or more cards”",
    ("Target", "all"): "hitting every unit that matches", ("Target", "random"): "random targets", ("Target", "split"): "damage split at random",
    ("Static kind", "lord"): "lords (buff your others)", ("Static kind", "discount"): "cost discounts",
    ("Static kind", "debuff"): "enemy debuffs", ("Static kind", "self_situational"): "situational self-buffs",
    ("Static kind", "self_keyword"): "keywords on itself", ("Ability kind", "static"): "static abilities in general",
    ("Step pattern", "choose_one"): "“choose one”",
    ("Starting cost", 1): "cheap cards", ("Starting cost", 2): "cheap cards",
    ("Starting cost", 4): "4–5 mana cards", ("Starting cost", 5): "4–5 mana cards",
    # The second grammar batch (2026-12-03).
    ("Effect", "weaken"): "lasting losses on enemy units", ("Trigger", "card_drawn"): "“when you draw a card”",
    ("Trigger", "attack_survived"): "“after this attacks and survives”",
    ("Trigger", "ally_buffed"): "“when another unit of yours grows”", ("Trigger", "end_of_each_turn"): "“at the end of each turn”",
    ("Count what", "buffed"): "“for each grown unit”", ("Count what", "defeated"): "“for each unit defeated this turn”",
    ("Count what", "drawn"): "“for each card you drew this turn”", ("Condition", "buffed"): "“if you have N grown units”",
    ("Condition", "defeated"): "“if a unit was defeated this turn”", ("Target", "this"): "units that grow themselves",
    ("Equal to this unit's stat?", "yes"): "“equal to this unit's power”", ("Stat", "both"): "lords of both stats",
    ("Lord of", "all your units"): "lords of all your units", ("Step pattern", "decay"): "big units that fade",
    ("How many", "one for each"): "“summon one for each…”", ("How many", "two"): "summoning pairs",
}


def readable(label: str, option) -> str:
    if label == "Keyword":
        return keyword_text(option, 1).replace(" +1", "")
    return READABLE[(label, option)]


def leans(style: str) -> tuple[list[str], list[str]]:
    """A style's signatures (weight x SIGNATURE) and leans (x LEAN), in words, without repeats."""
    sig, lean = [], []
    for label, options in cls.OFFSETS[style].items():
        for option, factor in options.items():
            if factor < 1:  # a lean away from an option ("when played" for growth) isn't something the style makes
                continue
            text = readable(label, option)
            target = sig if factor >= cls.SIGNATURE else lean
            if text not in sig and text not in lean:
                target.append(text)
    return sig, lean


def own_arc(angle: float, styles: tuple[str, str]) -> bool:
    """Inside the class's own 90 degrees: its two styles' sectors and the one between them."""
    start = cls.STYLES.index(styles[0]) * 60 - 15
    return (angle - start) % 360 <= 90


def styles_data() -> list[dict]:
    out = []
    for i, s in enumerate(cls.STYLES):
        sig, lean = leans(s)
        words, formula = MEASURES[s]
        out.append({"key": s, "name": s.capitalize(), "angle": 60 * i, "idea": IDEAS[s], "signatures": sig, "leans": lean,
                    "action_share": cls.ACTION_SHARE[s], "measure": words, "tex": formula})
    return out


def classes_data(jobs: dict[str, list[str]]) -> list[dict]:
    out = []
    for a in ASPECTS:
        styles = cls.CLASSES[a]
        never = sorted({readable(label, o) for label, opts in cls.zeros(a).items() for o in opts})
        halved = [s for s in cls.neighbours(a)]
        out.append({"aspect": a, "name": ASPECT_NAMES[a], "styles": list(styles), "opposite": list(cls.opposite(a)),
                    "neighbours": halved, "never": never, "home_jobs": jobs.get(a, [])})
    return out


def elites_data(archive: dict) -> tuple[list[dict], list[dict]]:
    """Every elite (class, ring position, fitness, in its class's top tenth?) and each class's summary."""
    elites = archive["elites"]
    elites = elites if isinstance(elites, list) else list(elites.values())
    points, per_class = [], []
    for a in ASPECTS:
        mine = sorted((e for e in elites if e["class"] == a), key=lambda e: -e["fitness"])
        top = mine[:max(1, round(TOP * len(mine)))]
        styles = cls.CLASSES[a]
        for e in mine:
            points.append({"c": ASPECTS.index(a), "a": e["angle"], "r": e["radius"], "f": e["fitness"], "top": e in top})
        best = mine[0]
        per_class.append({"aspect": a, "n": len(mine), "top": len(top),
                          "own_all": round(float(np.mean([own_arc(e["angle"], styles) for e in mine])), 3),
                          "own_top": round(float(np.mean([own_arc(e["angle"], styles) for e in top])), 3),
                          "best": {"a": best["angle"], "r": best["radius"], "f": best["fitness"]}})
    return points, per_class


def fits(archive: dict) -> list[dict]:
    """A 2D Gaussian over each class's strongest tenth on the ring (x, y = length along 0 and 90 degrees): its mean,
    covariance, and where the mean points (angle, length, inside the class's own arc or not)."""
    elites = archive["elites"]
    elites = elites if isinstance(elites, list) else list(elites.values())
    out = []
    for a in ASPECTS:
        mine = sorted((e for e in elites if e["class"] == a), key=lambda e: -e["fitness"])
        top = mine[:max(3, round(TOP * len(mine)))]
        xy = np.array([[e["radius"] * np.cos(np.radians(e["angle"])), e["radius"] * np.sin(np.radians(e["angle"]))] for e in top])
        mean, cov = xy.mean(0), np.cov(xy.T)
        angle = float(np.degrees(np.arctan2(mean[1], mean[0])) % 360)
        out.append({"aspect": a, "n": len(top), "mean": np.round(mean, 4).tolist(), "cov": np.round(cov, 4).tolist(),
                    "angle": round(angle, 1), "length": round(float(np.hypot(*mean)), 3),
                    "own": own_arc(angle, cls.CLASSES[a])})
    return out


def example_deck(archive: dict, aspect: str = "aspect_5") -> dict:
    """One strong elite, for building a ring point step by step: its six measures and their z-scores."""
    ref, elites = archive["reference"], archive["elites"]
    elites = elites if isinstance(elites, list) else list(elites.values())
    e = max((x for x in elites if x["class"] == aspect), key=lambda x: x["fitness"])
    angle, radius = ring_point(e["measures"], ref)
    return {"class": ASPECTS.index(aspect), "fitness": e["fitness"], "angle": angle, "radius": radius,
            "measures": [round(e["measures"][m], 3) for m in STYLE_MEASURES],
            "mean": [round(ref[m][0], 3) for m in STYLE_MEASURES], "sd": [round(ref[m][1], 3) for m in STYLE_MEASURES],
            "z": [round((e["measures"][m] - ref[m][0]) / ref[m][1], 3) for m in STYLE_MEASURES]}


def run(archive_path: Path = ARCHIVE) -> dict:
    archive = json.loads(archive_path.read_text())
    card_set = load_card_set(ROOT / "PythonServer" / archive["cards"])
    points, per_class = elites_data(archive)
    radii = np.array([p["r"] for p in points])
    cfg = archive["config"]
    return {
        "config": {"signature": cls.SIGNATURE, "lean": cls.LEAN, "neighbour": cls.NEIGHBOUR, "bridge": cls.BRIDGE,
                   "home_job": cls.HOME_JOB, "neutral_share": cls.NEUTRAL_SHARE, "sectors": cfg["sectors"],
                   "budget": cfg["budget"], "initial": cfg["initial"], "opponents": cfg["opponents"],
                   "set": card_set.name, "agent": Path(archive.get("agent") or "tcgnet_v8").stem, "top": TOP,
                   "r_max": round(float(np.quantile(radii, 0.97)), 2)},
        "terms": {"hero": HERO, "unit": TERMS["unit"]},
        "styles": styles_data(), "classes": classes_data(card_set.notes.get("home_jobs", {})),
        "elites": points, "per_class": per_class, "fits": fits(archive), "example": example_deck(archive),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--archive", type=Path, default=ARCHIVE, help="a per-class ring archive of a class set")
    parser.add_argument("--out", type=Path, default=OUT / "playstyles_explainer.html")
    parser.add_argument("--render", action="store_true", help="also render the video next to the page (needs playwright)")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    data = run(args.archive)
    for k in data["per_class"]:
        print(f"{ASPECT_NAMES[k['aspect']]:7} {k['n']} elites: {k['own_all']:.0%} in its own arc, "
              f"its top {k['top']}: {k['own_top']:.0%}")
    for f in data["fits"]:
        print(f"{ASPECT_NAMES[f['aspect']]:7} best decks centre at {f['angle']:.0f} degrees, length {f['length']:.2f}"
              f"{', in its own arc' if f['own'] else ''}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(describe(bake(TEMPLATE, data, set()), "Play styles", SUMMARY))
    print(f"Wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")
    if args.render:
        render(args.out, args.out.with_suffix(".mp4"), args.fps)
    elif not args.no_browser:
        webbrowser.open(args.out.resolve().as_uri())


if __name__ == "__main__":
    main()
