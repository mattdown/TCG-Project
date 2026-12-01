"""Thumbnail for blog part 2: Ember's MAP-Elites map on the ring of play styles, simplified, as a 1200x630 JPEG.

    uv run --project PythonServer --with playwright python Blog/thumbnail_2.py     # Blog/build/tcg_part2_thumbnail.jpg

Run from the repository root. Abstract, but from the real search: Ember's decks from the per-class ring search on
set_1000_cr (map_elites_visualiser.run), re-binned into a coarser map (SECTORS sectors centred on the styles, BANDS
bands at quantiles of the decks' lengths), each cell coloured by its best deck's fitness, with every class's arc round
the ring and Ember's lit. No text. The page (thumbnail_2.html) is baked like the other Blog pages, then Chrome takes a
screenshot of it; the posts list crops the middle 4:3, so the map sits in the middle.
"""
import argparse
from pathlib import Path

import numpy as np

from card_generation_visualiser import OUT  # next to this file; it puts PythonServer on the path
from card_lab import bake
from map_elites_visualiser import run as search_run

TEMPLATE = Path(__file__).with_name("thumbnail_2.html")
WIDTH, HEIGHT = 1200, 630


SECTORS, BANDS = 6, 4


def map_data() -> dict:
    """Ember's decks re-binned into SECTORS x BANDS cells (best fitness in each), the band cuts and every class."""
    d = search_run()
    c, evals = d["config"]["featured"], d["evals"]
    mine = [e for e in evals if e["c"] == c]
    width = 360 / SECTORS
    cuts = [float(x) for x in np.quantile([e["r"] for e in mine], np.arange(1, BANDS) / BANDS)]
    best = {}
    for e in mine:
        key = (int(((e["a"] + width / 2) % 360) // width), sum(e["r"] >= x for x in cuts))
        best[key] = max(best.get(key, -30), e["f"])
    return {"cells": [[s, b, f] for (s, b), f in best.items()], "cuts": cuts, "sectors": SECTORS,
            "r_max": max(e["r"] for e in mine), "best": max(best.values()), "low": min(best.values()),
            "styles": [s["name"] for s in d["styles"]], "featured": c, "classes": d["classes"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=OUT / "tcg_part2_thumbnail.jpg")
    args = parser.parse_args()

    from playwright.sync_api import sync_playwright  # only needed here

    data = {"map": map_data()}
    page = args.out.with_suffix(".html")
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(bake(TEMPLATE, data, set()))
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        tab = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        tab.goto(page.resolve().as_uri())
        tab.wait_for_function("window.ready === true")
        tab.screenshot(path=str(args.out), type="jpeg", quality=88)
        browser.close()
    print(f"Wrote {args.out} ({args.out.stat().st_size / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
