"""Card generation visualiser: one card's path through the grammar, animated for the blog.

    uv run --project PythonServer python Blog/card_generation_visualiser.py                  # Blog/build/card_generation_visualiser.html, opened
    uv run --project PythonServer python Blog/card_generation_visualiser.py --card 94        # start on another card of the set
    uv run --project PythonServer --with playwright python Blog/card_generation_visualiser.py --render   # also the .mp4
    uv run --project PythonServer --with pillow python Blog/card_generation_visualiser.py --refresh-art  # re-shrink the art first

Run from the repository root. The cards come from the generator in PythonServer (via card_lab.py),
so this uses PythonServer's environment.

The cards are the first --count (200) of cardsets/set_200.json, each with its derivation
(src/cards/trace.py): every decision the sampler made, its options and the one it took. They come from
a snapshot of the draws that made the set (card_lab.SNAPSHOT), since the grammar has grown since. Those are the cards with painted art. The page plays a
timeline (2 s per decision) with a scrubber for checking the timing; it starts on --card and its
"New card" button picks from the rest, so the page needs no server.

The card is drawn like the Unity client's (ClientAssetBuilder.BuildCardPrefab): the plain painted frame,
the sword and shield badges, the job banner and the card's own art. Web-sized copies of the client's
images are kept in Blog/art (frame and parts) and Blog/art/cards (one per art key, 320x400) and baked
into the page; --refresh-art makes them again from TCGClient. --render steps the timeline frame by
frame in Chrome and joins the frames with ffmpeg, so the video is smooth and the same every time.
"""
import argparse
import shutil
import subprocess
import webbrowser
from pathlib import Path

from card_lab import ART, bake, describe, snapshot  # next to this file; it puts PythonServer on the path
from src.cards.abilities import Renderer, render as card_text  # noqa: E402

TEMPLATE = Path(__file__).with_name("card_generation_visualiser.html")
SUMMARY = ("One card of an original trading card game, generated step by step: each decision that grows its ability "
           "tree from a small grammar (the trigger, targets and effects), the options at each step and the chance "
           "of the one taken, then the finished card with its text, stats and cost. New card picks another.")
OUT = Path(__file__).parent / "build"
CLIENT = Path(__file__).parents[1] / "TCGClient"
SET_SIZE = 200  # cardsets/set_200.json, the set the card art was painted for
WIDTH, HEIGHT = 1920, 1080

# Blog/art name → (client image, width on the web): about twice the size they are shown at.
PARTS = {"card_frame": ("Assets/Art/Sprites/card_frame_action.png", 840),
         "card_attack": ("Assets/Art/Sprites/card_attack.png", 240),
         "card_defence": ("Assets/Art/Sprites/card_defence.png", 180),
         "card_job_banner": ("Assets/Art/Sprites/card_job_banner.png", 540),
         "background": ("Assets/Art/Sprites/game_background.jpeg", 1920),
         "hero_you": ("Assets/Art/Sprites/hero_you.png", 460),
         "hero_opponent": ("Assets/Art/Sprites/hero_opponent.png", 460)}
# Each class's frame (CardView.Frames), in Blog/art/frames: only pages that ask for them bake them in.
CLASS_FRAMES = {f"card_frame_aspect_{a}": (f"Assets/Art/Sprites/card_frame_aspect_{a}.png", 840) for a in range(1, 7)}
CARD_ART_SIZE = (320, 400)  # the client's CardArt is 640x800; the art window is about 270 px wide on the page


def set_cards(count: int) -> list[dict]:
    """The first `count` cards of the set, each with its trace, from the snapshot of their draws
    (card_lab.SNAPSHOT): the grammar has grown since, so generating seed 0 again gives other cards."""
    snap = snapshot()
    attempts = {a["index"]: a for a in snap["attempts"]}
    return [attempts[i] | snap["traces"][str(i)] for i in snap["kept"][:count]]


def card_data(number: int, kept: dict) -> dict:
    return {"number": number, "art": kept["card"]["art"], "kept": kept,
            "text_stages": text_stages(kept)}


def pool_data(count: int = SET_SIZE) -> dict:
    """Every card the page can show, numbered as in the set (S1-001 is 1)."""
    return {"cards": [card_data(n, a) for n, a in enumerate(set_cards(count), 1)]}


def text_stages(kept: dict) -> list[dict]:
    """The card text as the tree unfolds: each stage is shown once the decisions in its section
    (`after`, a path of trace sections) are made. Rendered from parts of the finished ability, so a
    stage only appears once that part can't change; "…" marks what is still to come."""
    a, card_type = kept["tree"], kept["card_type"]
    if not a:
        return []
    full = card_text(a, card_type)

    def lead(ability: dict) -> str:  # "Whenever …, if …": the text before the steps
        text = card_text(ability, card_type)
        return text[:len(text) - len(Renderer(card_type).steps(ability["steps"])) - 2]

    stages = []
    if a["kind"] == "triggered":
        stages.append({"after": ["ability", "trigger"], "text": lead({**a, "condition": None}) + ", …"})
        if a.get("condition"):
            stages.append({"after": ["ability", "condition"], "text": lead(a) + ", …"})
    steps = a.get("steps", [])
    if len(steps) == 1 and "choose_one" in steps[0]:  # each option as it's decided
        options = steps[0]["choose_one"]
        for k in range(1, len(options)):
            partial = card_text({**a, "steps": [{**steps[0], "choose_one": options[:k]}]}, card_type)
            stages.append({"after": ["ability", "steps", f"option {k}"], "text": partial + " …"})
    stages.append({"after": ["ability"], "text": full})
    return stages


def refresh_art(keys: set[str]):
    """Shrink the client's frame, parts and each card's art into Blog/art (needs Pillow)."""
    from PIL import Image

    (ART / "cards").mkdir(parents=True, exist_ok=True)
    (ART / "frames").mkdir(parents=True, exist_ok=True)
    for name, (source, width) in [*PARTS.items(), *CLASS_FRAMES.items()]:
        image = Image.open(CLIENT / source)
        image.thumbnail((width, width * 4), Image.LANCZOS)
        folder = ART / "frames" if name in CLASS_FRAMES else ART
        image.save(folder / f"{name}.webp", quality=82 if image.mode == "RGBA" else 70, method=6)
    missing = []
    for key in sorted(keys):
        source = CLIENT / "Assets" / "Resources" / "CardArt" / f"{key}.jpg"
        if not source.exists():
            missing.append(key)
            continue
        image = Image.open(source).convert("RGB")
        image.thumbnail(CARD_ART_SIZE, Image.LANCZOS)
        image.save(ART / "cards" / f"{key}.webp", quality=72, method=6)
    print(f"Wrote {len(PARTS)} parts, {len(CLASS_FRAMES)} class frames and {len(keys) - len(missing)} card images to {ART}"
          + (f"; no art yet for {len(missing)}: {', '.join(missing)}" if missing else ""))


def render(html: Path, video: Path, fps: int):
    """Steps the page's timeline with window.seek(t) and pipes a screenshot of each frame to ffmpeg."""
    from playwright.sync_api import sync_playwright  # only needed for --render

    if not shutil.which("ffmpeg"):
        raise SystemExit("--render needs ffmpeg on the PATH")
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        tab = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        tab.goto(f"{html.resolve().as_uri()}?render=1")
        tab.wait_for_function("window.ready === true")
        duration = tab.evaluate("window.DURATION")
        frames = round(duration * fps)
        ffmpeg = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-i", "-",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(video)], stdin=subprocess.PIPE)
        for i in range(frames + 1):
            tab.evaluate(f"window.seek({i / fps})")
            ffmpeg.stdin.write(tab.screenshot(type="png"))
            if i % fps == 0:
                print(f"\r{i / fps:4.1f} / {duration:.1f} s", end="", flush=True)
        ffmpeg.stdin.close()
        ffmpeg.wait()
        browser.close()
    print(f"\nWrote {video}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--card", type=int, default=2, help="the first card, by its number in the set (1 is S1-001)")
    parser.add_argument("--count", type=int, default=SET_SIZE, help="cards the New card button picks from: the set's first N")
    parser.add_argument("--out", type=Path, default=OUT / "card_generation_visualiser.html")
    parser.add_argument("--refresh-art", action="store_true", help="shrink the client's art into Blog/art first (needs pillow)")
    parser.add_argument("--render", action="store_true", help="also render the video next to the page (needs playwright)")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    data = pool_data(args.count)
    data["first"] = max(1, min(args.card, args.count))
    keys = {c["art"] for c in data["cards"]}
    if args.refresh_art:
        refresh_art(keys)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(describe(bake(TEMPLATE, data, keys), "Card generation visualiser", SUMMARY))
    print(f"Wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB, {len(data['cards'])} cards)")
    if args.render:
        render(args.out, args.out.with_suffix(".mp4"), args.fps)
    elif not args.no_browser:
        webbrowser.open(args.out.resolve().as_uri())


if __name__ == "__main__":
    main()
