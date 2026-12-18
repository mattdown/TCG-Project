"""MAP-Elites on six measures: how part 3's deck search maps play styles, animated for the blog (part 3).

    uv run --project PythonServer python Blog/cvt_map_elites.py              # Blog/build/cvt_map_elites.html, opened
    uv run --project PythonServer --with playwright python Blog/cvt_map_elites.py --render   # also the .mp4

Run from the repository root; it uses PythonServer's environment. No games are played here: the page replays a real
search, one price-loop round's best-response search on the p3t loop's final table (ARCHIVE, from scripts.map_elites
--per-class --axes cvt --against LOOP/final.json --from-table --history), and everything on it is that run's:

- the search starts from the table's decks, played against 16 field decks drawn from the table's equilibrium mix;
  the six style measures are put in standard deviations from those decks (Space.reference);
- a deck's place is its six measures (Space.z); the map is a centroidal Voronoi tessellation: 200 centroids found
  by k-means over the decks seen, warm-started and re-fit every 100 decks; each deck belongs to its nearest
  centroid in six dimensions, the classes share the centroids, and each class keeps its fittest deck per region;
- the page draws six dimensions in two: the ring (part 2's picture) and the plane of the first two principal
  components of every deck's measures (each standardised over the run, as results.md's 2026-12-02 check did), the
  best 2-D linear view; cells are always the six-dimensional ones;
- each class's best responses are its fittest new deck and the fittest new decks of other regions within
  RESPONSE_MARGIN of it, up to RESPONSES (price_loop.region_elites).

replay() rebuilds the archive from the history with the search's own code (Space, build_archive) and checks it
against the saved elites.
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
from src.deck_search.map_elites import STYLE_MEASURES, Config, Evaluation, Space, build_archive, ring_point  # noqa: E402
from src.deck_search.price_loop import LoopConfig  # noqa: E402
from src.game.decks import deck_class  # noqa: E402
from src.game.terms import ASPECT_NAMES, ASPECTS, TERMS  # noqa: E402

ROOT = Path(__file__).parents[1]
SERVER = ROOT / "PythonServer"
TEMPLATE = Path(__file__).with_name("cvt_map_elites.html")
ARCHIVE = SERVER / "data" / "elites" / "set_2000_p3t_cvt_demo.json"
FEATURED = "aspect_1"  # the class whose decks the page follows (Ember)
RESPONSES, RESPONSE_MARGIN = LoopConfig.responses, LoopConfig.response_margin
STYLE_NAMES = {"aggro": "Aggro", "swarm": "Swarm", "growth": "Growth", "fortress": "Fortress", "control": "Control",
               "spells": "Spells"}
SUMMARY = ("How part 3's deck search maps play styles in six dimensions, replaying a real run of an AI-playtested "
           "trading card game: one round's best-response search against the metagame, started from the metagame's "
           "own decks; why the ring of play styles is only a picture (it keeps part of the six measures' variance); "
           "a centroidal Voronoi tessellation of 200 regions found by k-means and re-fit as the search goes; MAP-"
           "Elites keeping each class's best deck in each region; and each class's best responses, its best deck "
           "and the best decks of other regions close to it.")


def config_of(archive: dict) -> Config:
    return Config(**{k: tuple(v) if k == "axes" else v for k, v in archive["config"].items()})


def replay(archive: dict, history: list[dict], card_set, start: int) -> dict:
    """Every deck's class and six-dimensional place, the centroids after each re-fit, and each deck's cell under
    each set of centroids. Raises if the rebuilt archive isn't the saved one."""
    cfg = config_of(archive)
    by_id = {c.id: c for c in card_set.cards}
    evals = [Evaluation(tuple(h["deck"]), h["fitness"], h["measures"], h["parent"], h["swaps"], h["vs"], h["predicted"])
             for h in history]
    group = [deck_class([by_id[i] for i in e.deck]) or "" for e in evals]
    space = Space(cfg)
    first = cfg.initial
    space.calibrate(evals[:first], first=True, reference=evals[:start] if start > 1 else None)
    fits = [{"at": first, "centroids": space.centroids.copy()}]
    slid = first
    for end in range(first + cfg.batch, len(evals) + cfg.batch, cfg.batch):
        end = min(end, len(evals))
        if end - slid >= cfg.slide_every:
            space.calibrate(evals[:end])
            fits.append({"at": end, "centroids": space.centroids.copy()})
            slid = end
    g = dict(zip(map(id, evals), group))
    final = build_archive(evals, lambda e: (g[id(e)], *space.cell(e)))
    saved = {(e["class"], *e["cell"]): e["fitness"] for e in archive["elites"]}
    rebuilt = {k: evals[i].fitness for k, i in final.items()}
    if saved != rebuilt:
        raise ValueError(f"the replay doesn't match the saved archive ({len(rebuilt)} cells against {len(saved)})")
    z = np.array([space.z(e.measures) for e in evals])
    cells = []
    for f in fits:
        d = ((z[:, None, :] - f["centroids"][None, :, :]) ** 2).sum(-1)
        cells.append(d.argmin(1).tolist())
    return {"cfg": cfg, "evals": evals, "group": group, "z": z, "fits": fits, "cells": cells, "final": final,
            "space": space}


def two_alike(r: dict, aspect: str) -> tuple[int, int]:
    """Two of the class's decks at almost the same place on the ring but far apart in six dimensions."""
    idx = [i for i, g in enumerate(r["group"]) if g == aspect]
    rp = np.array([ring_xy(r["evals"][i], r["space"]) for i in idx])
    z = r["z"][idx]
    best, pair = -1.0, (idx[0], idx[1])
    for a in range(len(idx)):
        near = np.where(np.hypot(*(rp - rp[a]).T) < 0.12)[0]
        for b in near:
            if b <= a:
                continue
            d = float(np.linalg.norm(z[a] - z[b]))
            if d > best:
                best, pair = d, (idx[a], idx[b])
    return pair


def ring_xy(e: Evaluation, space: Space) -> tuple[float, float]:
    angle, radius = ring_point(e.measures, space.reference)
    a = np.radians(angle)
    return radius * np.cos(a), radius * np.sin(a)


def kept_by(view: np.ndarray, z: np.ndarray) -> float:
    """The share of the six measures' variance a 2-D linear view keeps (R² of the best linear reconstruction)."""
    X = np.c_[view, np.ones(len(view))]
    coef, *_ = np.linalg.lstsq(X, z, rcond=None)
    resid = z - X @ coef
    return float(1 - resid.var(0).sum() / z.var(0).sum())


def run(archive_path: Path = ARCHIVE, aspect: str = FEATURED) -> dict:
    archive = json.loads(archive_path.read_text())
    history = json.loads(archive_path.with_suffix(".history.json").read_text())
    card_set = load_card_set(SERVER / archive["cards"])
    table = json.loads((SERVER / archive["against"]).read_text())
    start = len(table["decks"])
    r = replay(archive, history, card_set, start)
    cfg, evals, z, space = r["cfg"], r["evals"], r["z"], r["space"]

    # The best 2-D linear view: the first two principal components of every deck's measures, each standardised.
    mean, sd = z.mean(0), z.std(0)
    zs = (z - mean) / sd
    _, sv, vt = np.linalg.svd(zs, full_matrices=False)
    axes = vt[:2]
    if axes[0][0] < 0:  # aggro to the right
        axes[0] = -axes[0]
    pc = zs @ axes.T
    ring = np.array([ring_xy(e, space) for e in evals])
    share_pca = float((sv[:2] ** 2).sum() / (sv ** 2).sum())
    share_ring = kept_by(ring, zs)
    eig = np.linalg.eigvalsh(np.corrcoef(zs.T))
    dims = float(eig.sum() ** 2 / (eig ** 2).sum())
    scale_pc = float(np.quantile(np.hypot(*pc.T), 0.97))
    scale_ring = float(np.quantile(np.hypot(*ring.T), 0.97))

    # Each class's best responses (price_loop.region_elites): new decks only, fittest first.
    table_decks = {tuple(sorted(d)) for d in table["decks"]}
    per_class, responses = [], []
    for a in ASPECTS:
        mine = sorted((i for k, i in r["final"].items() if k[0] == a), key=lambda i: -evals[i].fitness)
        new = [i for i in mine if tuple(sorted(evals[i].deck)) not in table_decks]
        picked = [i for i in new[:RESPONSES] if evals[new[0]].fitness - evals[i].fitness <= RESPONSE_MARGIN] if new else []
        responses += picked
        within = sum(evals[mine[0]].fitness - evals[i].fitness <= RESPONSE_MARGIN for i in mine) if mine else 0
        per_class.append({"aspect": a, "elites": len(mine), "coverage": round(len(mine) / cfg.cells, 3),
                          "best": round(evals[mine[0]].fitness, 2) if mine else None, "within": within,
                          "picked": len(picked)})
    final_cells = {i for i in r["final"].values()}
    a, b = two_alike(r, aspect)
    table_best = max((evals[i].fitness for i in range(start)), default=0)
    return {
        "config": {"budget": len(evals), "initial": cfg.initial, "start": start, "batch": cfg.batch,
                   "opponents": cfg.opponents, "games": 2 * cfg.opponents, "cells": cfg.cells,
                   "slide_every": cfg.slide_every, "set": card_set.name, "set_size": len(card_set.cards),
                   "agent": Path(archive["agent"]).stem, "featured": ASPECTS.index(aspect),
                   "seconds": archive["seconds"], "responses": RESPONSES, "margin": RESPONSE_MARGIN,
                   "share_ring": round(share_ring, 3), "share_pca": round(share_pca, 3), "dims": round(dims, 1)},
        "styles": [{"key": s, "name": STYLE_NAMES[s], "angle": 60 * k} for k, s in enumerate(cls.STYLES)],
        "measures": [STYLE_NAMES[m] for m in STYLE_MEASURES],
        "arrows": [[round(float(axes[0][k]), 3), round(float(axes[1][k]), 3)] for k in range(6)],
        "classes": [{"aspect": x, "name": ASPECT_NAMES[x], "styles": list(cls.CLASSES[x])} for x in ASPECTS],
        "terms": {"hero": TERMS["hero"]},
        "evals": [{"c": ASPECTS.index(r["group"][i]) if r["group"][i] else -1, "f": round(e.fitness, 2),
                   "z": [round(float(v), 2) for v in z[i]],
                   "p": [round(float(pc[i, 0] / scale_pc), 3), round(float(pc[i, 1] / scale_pc), 3)],
                   "q": [round(float(ring[i, 0] / scale_ring), 3), round(float(ring[i, 1] / scale_ring), 3)],
                   "e": int(i in final_cells)} for i, e in enumerate(evals)],
        "fits": [{"at": f["at"], "p": [[round(float(v), 3) for v in (((c - mean) / sd) @ axes.T) / scale_pc]
                                        for c in f["centroids"]]} for f in r["fits"]],
        "cells": r["cells"],
        "alike": [a, b],
        "responses": responses,
        "per_class": per_class,
        "stats": {"games": len(evals) * 2 * cfg.opponents, "elites": len(r["final"]),
                  "coverage": round(len(r["final"]) / (len(ASPECTS) * cfg.cells), 3),
                  "best": round(max(e.fitness for e in evals), 2), "table_best": round(table_best, 2)},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--archive", type=Path, default=ARCHIVE, help="a per-class cvt search saved with --history")
    parser.add_argument("--out", type=Path, default=OUT / "cvt_map_elites.html")
    parser.add_argument("--render", action="store_true", help="also render the video next to the page (needs playwright)")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    data = run(args.archive)
    s, c = data["stats"], data["config"]
    print(f"{len(data['evals'])} decks ({c['start']} from the table), {s['games']:,} games: {s['elites']} elites, "
          f"coverage {s['coverage']:.0%}, best {s['best']:+.1f} (table's best {s['table_best']:+.1f}); "
          f"{len(data['fits'])} fits; {c['dims']} dimensions, the ring keeps {c['share_ring']:.0%}, the best 2-D view {c['share_pca']:.0%}; "
          f"alike {data['alike']}; responses {len(data['responses'])}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(describe(bake(TEMPLATE, data, set()), "MAP-Elites on six measures", SUMMARY))
    print(f"Wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")
    if args.render:
        render(args.out, args.out.with_suffix(".mp4"), args.fps)
    elif not args.no_browser:
        webbrowser.open(args.out.resolve().as_uri())


if __name__ == "__main__":
    main()
