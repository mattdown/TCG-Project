"""MAP-Elites visualiser: how the deck search finds the best deck of each play style for each class, animated for
the blog (part 2a).

    uv run --project PythonServer python Blog/map_elites_visualiser.py              # Blog/build/map_elites_visualiser.html, opened
    uv run --project PythonServer --with playwright python Blog/map_elites_visualiser.py --render   # also the .mp4

Run from the repository root; it uses PythonServer's environment and takes a few seconds. No games are played here:
the page replays a real search, the per-class run with the v8 agent on set_1000_cr that the price loop started from
(ARCHIVE, and its --history file), and everything on it is that run's:

- a deck's fitness is its mean hero-health difference over 32 games against 16 field decks, both seats;
- its place is on the ring of play styles (map_elites.ring_point: six style measures in standard deviations from the
  first random decks, summed as vectors 60 degrees apart): the angle is its style, the length how strongly;
- each class has its own map, 12 sectors of 30 degrees by 8 radius bands; the bands slide (percentiles of the
  lengths seen so far, every 100 evaluations), the sectors don't;
- after 200 random decks, each batch of 64 is proposed by the deck surrogate: it breeds children of the elites for a
  few generations on its own predictions, and the best 48 are played for real, with 16 plain mutations.

replay() rebuilds the run's archive from its history with the search's own code (Space, build_archive) and checks it
against the saved elites. At any point the archive is the fittest deck per cell under the latest band cuts, which is
how the page redraws it frame by frame.
"""
import argparse
import json
import webbrowser
from collections import Counter
from pathlib import Path

import numpy as np

from card_generation_visualiser import OUT, render  # next to this file; it puts PythonServer on the path
from card_lab import bake, describe
from src.cards import classes as cls  # noqa: E402
from src.cards.abilities import render as card_text  # noqa: E402
from src.cards.schema import Card, load_card_set  # noqa: E402
from src.deck_search.assisted import AssistConfig  # noqa: E402
from src.deck_search.map_elites import NEUTRAL_PICK, Config, Evaluation, Space, build_archive, ring_point  # noqa: E402
from src.game.decks import deck_class  # noqa: E402
from src.game.terms import ASPECT_NAMES, ASPECTS, TERMS  # noqa: E402

ROOT = Path(__file__).parents[1]
SERVER = ROOT / "PythonServer"
TEMPLATE = Path(__file__).with_name("map_elites_visualiser.html")
ARCHIVE = SERVER / "data" / "elites" / "set_1000_cr.tcgnet_v8.json"
SUMMARY = ("How MAP-Elites (Quality-Diversity search) finds the best deck of each play style for each class of an "
           "AI-playtested trading card game, replaying a real run: 2,500 decks played by a self-play agent, placed on "
           "a ring of six play styles, one map per class of 12 style sectors by 8 sliding radius bands, the loop of "
           "picking an elite, mutating it, playing it and keeping it if it is better, a deck surrogate (a graph neural "
           "network) choosing which decks to play, and the illuminated maps with their coverage and stepping stones.")
FEATURED = "aspect_1"  # the class whose map the page follows (Ember)
STYLE_NAMES = {"aggro": "Aggro", "swarm": "Swarm", "growth": "Growth", "fortress": "Fortress", "control": "Control",
               "spells": "Spells"}


def config_of(archive: dict) -> Config:
    return Config(**{k: tuple(v) if k == "axes" else v for k, v in archive["config"].items()})


def replay(archive: dict, history: list[dict], card_set) -> dict:
    """The run, step by step: every deck's class, place and outcome when it was played, and the band cuts after each
    recalibration. Raises if the rebuilt archive isn't the saved one."""
    cfg = config_of(archive)
    by_id = {c.id: c for c in card_set.cards}
    evals = [Evaluation(tuple(h["deck"]), h["fitness"], h["measures"], h["parent"], h["swaps"], h["vs"], h["predicted"])
             for h in history]
    group = [deck_class([by_id[i] for i in e.deck]) or "" for e in evals]
    space = Space(cfg)
    space.calibrate(evals[:cfg.initial], first=True)
    calibrations = [{"at": cfg.initial, "cuts": [round(c, 4) for c in space.cuts[1]]}]
    starts = list(range(cfg.initial, len(evals), cfg.batch))  # each real batch's first index
    outcomes, best, slid = ["start"] * cfg.initial, {}, cfg.initial
    key = lambda i: (group[i], *space.cell(evals[i]))
    for i in range(cfg.initial):
        k = key(i)
        if k not in best or evals[i].fitness > evals[best[k]].fitness:
            best[k] = i
    for s in starts:
        end = min(s + cfg.batch, len(evals))
        for i in range(s, end):
            k = key(i)
            outcomes.append("new" if k not in best else "better" if evals[i].fitness > evals[best[k]].fitness else "worse")
            if outcomes[-1] != "worse":
                best[k] = i
        if end - slid >= cfg.slide_every:
            space.calibrate(evals[:end])
            calibrations.append({"at": end, "cuts": [round(c, 4) for c in space.cuts[1]]})
            best = build_archive(evals[:end], lambda e, g=dict(zip(map(id, evals), group)): (g[id(e)], *space.cell(e)))
            slid = end
    final = build_archive(evals, lambda e, g=dict(zip(map(id, evals), group)): (g[id(e)], *space.cell(e)))
    saved = {(e["class"], *e["cell"]): e["fitness"] for e in archive["elites"]}
    rebuilt = {k: evals[i].fitness for k, i in final.items()}
    if saved != rebuilt:
        raise ValueError(f"the replay doesn't match the saved archive ({len(rebuilt)} cells against {len(saved)})")
    points = [ring_point(e.measures, space.reference) for e in evals]
    explore = round(cfg.batch * AssistConfig.explore)
    picked = [i >= cfg.initial and (i - cfg.initial) % cfg.batch < cfg.batch - explore for i in range(len(evals))]
    return {"cfg": cfg, "evals": evals, "group": group, "points": points, "outcomes": outcomes,
            "calibrations": calibrations, "final": final, "space": space, "picked": picked}


def card_json(card: Card) -> dict:
    ability = card.abilities[0] if card.abilities else None
    return {"name": card.name, "type": card.type, "cost": card.cost, "power": card.power, "health": card.health,
            "class": card.aspects[0] if card.aspects else None,
            "text": card_text(ability, card.type) if ability else ""}


def swap(parent: tuple, child: tuple) -> tuple[list[str], list[str]]:
    """The cards taken out of the parent and put in, as card ids (copies counted)."""
    a, b = Counter(parent), Counter(child)
    return sorted((a - b).elements()), sorted((b - a).elements())


def showcase(r: dict, aspect: str) -> list[int]:
    """Worked examples from the featured class's first batches: a deck that finds an empty cell, one that loses to
    the elite there, and one that beats it; the fewest swaps of each."""
    early = [i for i in range(r["cfg"].initial, r["cfg"].initial + 4 * r["cfg"].batch) if r["group"][i] == aspect]
    out = []
    for kind in ("new", "worse", "better"):
        options = [i for i in early if r["outcomes"][i] == kind]
        if options:
            out.append(min(options, key=lambda i: (r["evals"][i].swaps, i)))
    return sorted(out)


def stepping_stone(r: dict, aspect: str) -> list[int]:
    """A lineage that ends at one of the class's best elites and passes through a mediocre deck in another cell (by
    the final cuts): the chain from that ancestor to the elite, by history index. Big jumps in few steps first."""
    evals, space = r["evals"], r["space"]
    mine = {k: i for k, i in r["final"].items() if k[0] == aspect}
    fits = sorted(evals[i].fitness for i in mine.values())
    median, top = fits[len(fits) // 2], fits[int(len(fits) * 0.85)]
    best = None
    for i in mine.values():
        child = evals[i]
        if child.fitness < top:
            continue
        chain, a = [i], child.parent
        while a is not None:
            chain.append(a)
            h = evals[a]
            if space.cell(h) != space.cell(child) and h.fitness < median:
                score = (child.fitness - h.fitness) / len(chain)
                if best is None or score > best[0]:
                    best = (score, chain[::-1])
            a = h.parent
    return best[1] if best else []


def run(archive_path: Path = ARCHIVE, aspect: str = FEATURED) -> dict:
    archive = json.loads(archive_path.read_text())
    history = json.loads(archive_path.with_suffix(".history.json").read_text())
    card_set = load_card_set(SERVER / archive["cards"])
    r = replay(archive, history, card_set)
    cfg, evals = r["cfg"], r["evals"]
    by_id = {c.id: c for c in card_set.cards}
    shown = showcase(r, aspect)
    lineage = stepping_stone(r, aspect)
    examples = []
    for i in shown:
        out, put = swap(evals[evals[i].parent].deck, evals[i].deck)
        examples.append({"i": i, "parent": evals[i].parent, "out": out, "in": put})
    show_cards = sorted({c for x in examples for c in x["out"] + x["in"]})
    radii = np.array([p[1] for p in r["points"]])
    picked = [i for i, p in enumerate(r["picked"]) if p]
    plain = [i for i in range(cfg.initial, len(evals)) if not r["picked"][i]]
    y, f = np.array([evals[i].predicted for i in picked]), np.array([evals[i].fitness for i in picked])
    per_class = []
    for a in ASPECTS:
        cells = [i for k, i in r["final"].items() if k[0] == a]
        per_class.append({"aspect": a, "elites": len(cells), "coverage": round(len(cells) / (cfg.sectors * cfg.rings), 3),
                          "best": max(evals[i].fitness for i in cells),
                          "mean": round(float(np.mean([evals[i].fitness for i in cells])), 2)})
    final = [evals[i].fitness for i in r["final"].values()]
    initial = [e.fitness for e in evals[:cfg.initial]]
    return {
        "config": {"budget": cfg.budget, "initial": cfg.initial, "batch": cfg.batch, "opponents": cfg.opponents,
                   "games": 2 * cfg.opponents, "sectors": cfg.sectors, "rings": cfg.rings, "slide_every": cfg.slide_every,
                   "explore": round(cfg.batch * AssistConfig.explore), "generations": AssistConfig.generations,
                   "children": AssistConfig.children, "neutral_pick": round(NEUTRAL_PICK, 2),
                   "set": card_set.name, "set_size": len(card_set.cards), "agent": Path(archive["agent"]).stem,
                   "featured": ASPECTS.index(aspect), "r_max": round(float(np.quantile(radii, 0.97)), 2),
                   "seconds": archive["seconds"], "deck_size": len(evals[0].deck)},
        "styles": [{"key": s, "name": STYLE_NAMES[s], "angle": 60 * k} for k, s in enumerate(cls.STYLES)],
        "classes": [{"aspect": a, "name": ASPECT_NAMES[a], "styles": list(cls.CLASSES[a])} for a in ASPECTS],
        "terms": {"hero": TERMS["hero"], "unit": TERMS["unit"]},
        "evals": [{"c": ASPECTS.index(r["group"][i]) if r["group"][i] else -1, "a": p[0], "r": round(p[1], 3),
                   "f": e.fitness, "p": e.parent, "k": e.swaps, "y": e.predicted, "o": r["outcomes"][i][0],
                   "s": int(r["picked"][i])} for i, (e, p) in enumerate(zip(evals, r["points"]))],
        "calibrations": r["calibrations"],
        "showcase": examples, "lineage": lineage,
        "cards": {c: card_json(by_id[c]) for c in show_cards},
        "per_class": per_class,
        "stats": {"games": len(evals) * 2 * cfg.opponents, "elites": len(final),
                  "coverage": round(len(final) / (len(ASPECTS) * cfg.sectors * cfg.rings), 3),
                  "qd_score": round(sum(x + 30 for x in final), 1), "best": max(final),
                  "mean_elite": round(float(np.mean(final)), 2), "mean_initial": round(float(np.mean(initial)), 2),
                  "surrogate_r": round(float(np.corrcoef(y, f)[0, 1]), 2),
                  "picked_mean": round(float(f.mean()), 2),
                  "plain_mean": round(float(np.mean([evals[i].fitness for i in plain])), 2)},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--archive", type=Path, default=ARCHIVE, help="a per-class ring search saved with --history")
    parser.add_argument("--out", type=Path, default=OUT / "map_elites_visualiser.html")
    parser.add_argument("--render", action="store_true", help="also render the video next to the page (needs playwright)")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    data = run(args.archive)
    s = data["stats"]
    print(f"{len(data['evals'])} decks, {s['games']:,} games: {s['elites']} elites, coverage {s['coverage']:.0%}, "
          f"best {s['best']:+.1f}, mean elite {s['mean_elite']:+.1f} (random {s['mean_initial']:+.1f}); "
          f"surrogate r {s['surrogate_r']}, its picks {s['picked_mean']:+.1f} against plain {s['plain_mean']:+.1f}; "
          f"showcase {[x['i'] for x in data['showcase']]}, lineage {data['lineage']}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(describe(bake(TEMPLATE, data, set()), "MAP-Elites visualiser", SUMMARY))
    print(f"Wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")
    if args.render:
        render(args.out, args.out.with_suffix(".mp4"), args.fps)
    elif not args.no_browser:
        webbrowser.open(args.out.resolve().as_uri())


if __name__ == "__main__":
    main()
