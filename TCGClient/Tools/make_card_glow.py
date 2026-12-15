"""Bake the card glow from the card's own outline: the frames' shared shape and the stat badges.

The glow behind a playable, selected or targeted card follows the card's silhouette (the cost gem,
the badges poking out at the bottom corners, the job banner) rather than a rounded rectangle.
Writes Assets/Art/Generated/card_glow_unit.png (with the badges) and card_glow_action.png (without),
both white, for CardView.GlowHalo to tint. Run from TCGClient/ after the frame or part art changes,
then rebuild the client assets:

    uv run --no-project --with pillow python Tools/make_card_glow.py

The placements below are ClientAssetBuilder's (FrameOrigin, FrameScale, PartBox): keep them in step.
"""
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SPRITES = ROOT / "Assets" / "Art" / "Sprites"
OUT = ROOT / "Assets" / "Art" / "Generated"

CARD = (150, 210)    # card units
PAD = 16             # units of glow room around the card: the builder insets the halo by this
K = 4                # texture px per unit
FRAME_ORIGIN, FRAME_SCALE = (-0.6, -10.9), 0.1127
ART_WINDOW = (264, 214.7, 856, 705.3)  # frame-art px, as the builder's ArtWindow (stretched frame)
# (file, width in units, focus point in card units, focus as a fraction of the sprite, y down)
BADGES = [("card_attack.png", 39.43, (12.71, 203.91), (0.510, 0.632)),
          ("card_defence.png", 30.07, (137.97, 202.19), (0.5, 0.47))]
BANNER = ("card_job_banner.png", 88, (77.12, 202.57), (0.5, 0.54))
SPREAD = 2.5         # units the outline grows before blurring, so the glow starts at the edge
BLUR = 3.0           # gaussian sigma in units: about 8 units of visible falloff
GAIN = 1.8           # brightens the falloff so the rim reads at card size


def paste_alpha(mask: Image.Image, file: str, x: float, y: float, w: float, h: float) -> None:
    """Adds the sprite's alpha, placed at (x, y) card units and sized w x h, to the mask."""
    alpha = Image.open(SPRITES / file).convert("RGBA").getchannel("A")
    alpha = alpha.resize((max(1, round(w * K)), max(1, round(h * K))), Image.LANCZOS)
    layer = Image.new("L", mask.size, 0)
    layer.paste(alpha, (round((x + PAD) * K), round((y + PAD) * K)))
    mask.paste(ImageChops.lighter(mask, layer))


def part(mask: Image.Image, file: str, width: float, at: tuple, focus: tuple) -> None:
    w0, h0 = Image.open(SPRITES / file).size
    height = width * h0 / w0
    paste_alpha(mask, file, at[0] - focus[0] * width, at[1] - focus[1] * height, width, height)


def glow(with_badges: bool) -> Image.Image:
    size = ((CARD[0] + 2 * PAD) * K, (CARD[1] + 2 * PAD) * K)
    mask = Image.new("L", size, 0)
    # Where every frame is (neutral and each class's): their shared outline, without any one
    # class's decorations, which then sit over the glow.
    frames = None
    for f in sorted(SPRITES.glob("card_frame_*.png")):
        one = Image.new("L", size, 0)
        w, h = Image.open(f).size
        paste_alpha(one, f.name, FRAME_ORIGIN[0], FRAME_ORIGIN[1], w * FRAME_SCALE, h * FRAME_SCALE)
        frames = one if frames is None else ImageChops.darker(frames, one)
    mask.paste(frames)
    # The art window is a hole in the frame, filled by the card art: solid here.
    x, y, w, h = ART_WINDOW
    paste_rect = [round((FRAME_ORIGIN[0] + x * FRAME_SCALE + PAD) * K), round((FRAME_ORIGIN[1] + y * FRAME_SCALE + PAD) * K)]
    paste_rect += [paste_rect[0] + round(w * FRAME_SCALE * K), paste_rect[1] + round(h * FRAME_SCALE * K)]
    mask.paste(255, paste_rect)
    part(mask, *BANNER)
    if with_badges:
        for b in BADGES:
            part(mask, *b)
    mask = mask.point(lambda v: 255 if v > 96 else 0)
    spread = round(SPREAD * K) * 2 + 1
    mask = mask.filter(ImageFilter.MaxFilter(spread))
    mask = mask.filter(ImageFilter.GaussianBlur(BLUR * K))
    mask = mask.point(lambda v: min(255, round(v * GAIN)))
    out = Image.new("RGBA", size, (255, 255, 255, 0))
    out.putalpha(mask)
    return out


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    glow(True).save(OUT / "card_glow_unit.png")
    glow(False).save(OUT / "card_glow_action.png")
    print(f"wrote card_glow_unit.png and card_glow_action.png to {OUT}")
