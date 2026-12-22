"""How each class plays on the six style measures, as one still image for blog part 3.

    uv run --project PythonServer --with playwright python Blog/class_styles.py            # Blog/build/class_styles.png
    uv run --project PythonServer --with playwright python Blog/class_styles.py --replay   # play the games again (~30 s)

Run from the repository root. A six-axis chart per class, the axes in the ring's order: a thin outline for each of the
class's decks in the final matchup table, a bold one for their mean. As in metagame_styles.py, each deck plays a field
of 16 drawn from the table's mix (32 games), and each measure is in standard deviations from the table's decks' mean
(the dashed ring), so a class's shape is how it plays compared with the rest of the metagame. The games are saved in
CACHE and replayed only with --replay.
"""
import argparse
import json
import math
import random
from pathlib import Path

import numpy as np

from card_generation_visualiser import OUT  # next to this file; it puts PythonServer on the path
from src.cards import classes as cls  # noqa: E402
from src.cards.schema import load_card_set  # noqa: E402
from src.deck_search.map_elites import STYLE_MEASURES, Evaluator  # noqa: E402
from src.deck_search.price_loop import mix_field  # noqa: E402
from src.game.decks import deck_class  # noqa: E402
from src.game.terms import ASPECT_NAMES, ASPECTS  # noqa: E402

SERVER = Path(__file__).parents[1] / "PythonServer"
CARDS = SERVER / "cardsets" / "set_2000_p3wd.json"
FINAL = SERVER / "data" / "elites" / "set_2000_p3wd_final.json"
CACHE = SERVER / "data" / "metagame" / "set_2000_p3wd.styles.json"
AGENT = SERVER / "models" / "tcgnet_v11.pt"
OPPONENTS, SEED, WORKERS = 16, 0, 8
COLOURS = dict(zip(ASPECTS, ("#F0533A", "#2F86E8", "#43B04F", "#F5B52E", "#9152E0", "#22BCC9")))
WIDTH, HEIGHT = 1200, 900
RADIUS, LIMIT = 118, 3.0  # a chart's radius, and the standard deviations at its centre (−) and rim (+)


def play(final: dict, card_set) -> list[dict]:
    """Each table deck's fitness and style measures against a field drawn from the mix."""
    decks = [tuple(d) for d in final["decks"]]
    field = mix_field(decks, np.array(final["mix"]), OPPONENTS, random.Random(SEED))
    with Evaluator(card_set, field, str(AGENT), WORKERS, SEED) as evaluate:
        return [{"fitness": f, "measures": m} for f, m, *_ in evaluate(decks)]


def class_profiles(classes: list[str], measures: list[dict]) -> dict[str, np.ndarray]:
    """Each class's decks on the six measures (decks x 6), standardised over all the decks."""
    values = np.array([[m[k] for k in STYLE_MEASURES] for m in measures])
    sd = values.std(0)
    z = (values - values.mean(0)) / np.where(sd == 0, 1.0, sd)
    return {a: z[[c == a for c in classes]] for a in ASPECTS}


def load_profiles(replay: bool = False) -> dict[str, np.ndarray]:
    """class_profiles of the final table's decks, from the saved games (played first if there are none)."""
    final, card_set = json.loads(FINAL.read_text()), load_card_set(CARDS)
    if replay or not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps({"agent": AGENT.stem, "opponents": OPPONENTS, "seed": SEED, "decks": play(final, card_set)}))
    played = json.loads(CACHE.read_text())["decks"]
    classes = [deck_class([card_set[i] for i in d]) for d in final["decks"]]
    return class_profiles(classes, [r["measures"] for r in played])


def point(cx: float, cy: float, k: int, r: float) -> str:
    """Axis `k` (0 aggro, at the top, counter-clockwise as on the ring) at radius `r`."""
    a = math.radians(90 + 60 * k)
    return f"{cx + r * math.cos(a):.1f},{cy - r * math.sin(a):.1f}"


def outline(cx: float, cy: float, z) -> str:
    return " ".join(point(cx, cy, k, RADIUS * (min(max(v, -LIMIT), LIMIT) + LIMIT) / (2 * LIMIT)) for k, v in enumerate(z))


def draw(profiles: dict[str, np.ndarray]) -> str:
    out = []
    for i, (a, z) in enumerate(profiles.items()):
        cx, cy, hue = 200 + 400 * (i % 3), 245 + 415 * (i // 3), COLOURS[a]
        out.append(f'<circle cx="{cx - 50}" cy="{cy - 190}" r="8" fill="{hue}"/>'
                   f'<text class="name" x="{cx - 34}" y="{cy - 181}">{ASPECT_NAMES[a]}</text>')
        out.append(f'<polygon class="rim" points="{outline(cx, cy, [LIMIT] * 6)}"/>')
        out += [f'<line class="axis" x1="{cx}" y1="{cy}" x2="{p[0]}" y2="{p[1]}"/>'
                for p in (point(cx, cy, k, RADIUS).split(",") for k in range(6))]
        out.append(f'<polygon class="mean" points="{outline(cx, cy, [0] * 6)}"/>')
        out += [f'<polygon points="{outline(cx, cy, d)}" fill="none" stroke="{hue}" stroke-width="1.5" opacity=".45"/>' for d in z]
        if len(z):
            out.append(f'<polygon points="{outline(cx, cy, z.mean(0))}" fill="{hue}" fill-opacity=".22" stroke="{hue}" '
                       'stroke-width="4" stroke-linejoin="round"/>')
        for k, s in enumerate(cls.STYLES):
            x, y = point(cx, cy, k, RADIUS + 14).split(",")
            anchor = "middle" if k in (0, 3) else "end" if k in (1, 2) else "start"
            y = float(y) + {0: -2, 3: 16}.get(k, 6)
            own = " own" if s in cls.CLASSES[a] else ""
            out.append(f'<text class="style{own}" x="{x}" y="{y:.1f}" text-anchor="{anchor}">{s.capitalize()}</text>')
    key = HEIGHT - 32
    out.append(f'<g class="key"><line x1="118" y1="{key}" x2="152" y2="{key}" stroke="#E6FBF4" stroke-width="1.5" opacity=".6"/>'
               f'<text x="162" y="{key + 6}">one deck</text>'
               f'<line x1="282" y1="{key}" x2="316" y2="{key}" stroke="#E6FBF4" stroke-width="4"/>'
               f'<text x="326" y="{key + 6}">the class’s average</text>'
               f'<line class="mean" x1="526" y1="{key}" x2="560" y2="{key}"/>'
               f'<text x="570" y="{key + 6}">the metagame’s average</text>'
               f'<text x="804" y="{key + 6}"><tspan class="own">Bold</tspan>: the styles it was built for</text></g>')
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
html, body {{ margin: 0; background: #0B1612; }}
text {{ font-family: Outfit, "Avenir Next", "Helvetica Neue", sans-serif; fill: #A9C4BB; font-size: 18px; }}
.name {{ font-size: 28px; font-weight: 600; fill: #E6FBF4; }}
.own {{ font-weight: 700; fill: #E6FBF4; }}
.rim {{ fill: #0F1F1A; stroke: #2B4940; stroke-width: 1.5; }}
.axis {{ stroke: #21392F; stroke-width: 1; }}
.mean {{ fill: none; stroke: #A9C4BB; stroke-width: 1.5; stroke-dasharray: 5 5; }}
</style></head><body><svg width="{WIDTH}" height="{HEIGHT}" xmlns="http://www.w3.org/2000/svg">{''.join(out)}</svg></body></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--replay", action="store_true", help="play the table's decks against the mix again")
    parser.add_argument("--out", type=Path, default=OUT / "class_styles.png")
    args = parser.parse_args()

    from playwright.sync_api import sync_playwright  # only needed here

    profiles = load_profiles(args.replay)
    for a, z in profiles.items():
        print(f"{ASPECT_NAMES[a]:7} {len(z)} decks  " + "  ".join(
            f"{s} {v:+.1f}{'*' if s in cls.CLASSES[a] else ''}" for s, v in zip(cls.STYLES, z.mean(0))))
    print(f"outside the chart: {sum(int((abs(z) > LIMIT).sum()) for z in profiles.values())} values")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        tab = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=2)
        tab.set_content(draw(profiles))
        tab.screenshot(path=str(args.out))
        browser.close()
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
