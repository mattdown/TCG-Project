"""Thumbnail for blog part 3: how each class plays on the six style measures, simplified, as a 1200x630 JPEG.

    uv run --project PythonServer --with playwright python Blog/thumbnail_3.py     # Blog/build/tcg_part3_thumbnail.jpg

Run from the repository root. The class styles image (class_styles.py) without its text or single decks: a honeycomb
of six hexagons, each with one class's average shape in the final metagame. The page (thumbnail_3.html) is baked like
the other Blog pages, then Chrome takes a screenshot of it; the posts list crops the middle 4:3, so the honeycomb
sits in the middle.
"""
import argparse
from pathlib import Path

from card_generation_visualiser import OUT  # next to this file; it puts PythonServer on the path
from card_lab import bake
from class_styles import COLOURS, load_profiles

TEMPLATE = Path(__file__).with_name("thumbnail_3.html")
WIDTH, HEIGHT = 1200, 630


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=OUT / "tcg_part3_thumbnail.jpg")
    args = parser.parse_args()

    from playwright.sync_api import sync_playwright  # only needed here

    data = {"classes": [{"colour": COLOURS[a], "mean": [round(float(v), 3) for v in z.mean(0)]}
                        for a, z in load_profiles().items()]}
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
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
