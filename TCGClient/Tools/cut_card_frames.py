"""Key the class card frames off their green screens (ArtSource/ui/frame_<habitat>.jpeg).

Writes transparent PNGs to Assets/Art/Sprites/card_frame_<aspect id>.png (card_frame_aspect_1.png
for Ember, …), the size of the neutral frame (ArtSource/ui/frame_neutral.png), since the client
places the cost, name and text in that frame's pixels. Every frame, the neutral one too
(card_frame_action.png), is then given a shorter art window and a taller text box by
stretch_card_frames.py, so running this again starts from the sources and never stretches twice. The frames come from the prompts in
Tools/card_art/class_frames.md. Run from TCGClient/:

    uv run --no-project --with pillow --with numpy --with scipy python Tools/cut_card_frames.py

The key and the despill are cut_card_parts.py's. Unlike a part, a frame keeps its holes (the art
window), and stray specks off the frame (a firefly's glow) are dropped.
"""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from cut_card_parts import bleed, despill, key
from stretch_card_frames import stretch

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "ArtSource" / "ui"
OUT = ROOT / "Assets" / "Art" / "Sprites"
NEUTRAL = SOURCE / "frame_neutral.png"  # the woodland frame, before stretching

HABITATS = {  # docs/theme.md
    "aspect_1": "ember",
    "aspect_2": "bog",
    "aspect_3": "moss",
    "aspect_4": "meadow",
    "aspect_5": "glow",
    "aspect_6": "frost",
}
MIN_SPECK = 400  # opaque shapes smaller than this (pixels) that aren't the frame are dropped


def frame_shape(alpha: np.ndarray) -> np.ndarray:
    """The frame and anything big standing on it, as a mask, with the window left open."""
    labels, count = ndimage.label(alpha > 0.5)
    if count == 0:
        return np.zeros_like(alpha, dtype=bool)
    sizes = ndimage.sum(np.ones_like(alpha), labels, index=range(1, count + 1))
    keep = np.isin(labels, [i + 1 for i, s in enumerate(sizes) if s >= MIN_SPECK])
    return ndimage.binary_dilation(keep, iterations=3)


def cut(path: Path, size: tuple[int, int]) -> Image.Image:
    image = Image.open(path).convert("RGB")
    if image.size != size:
        image = image.resize(size, Image.LANCZOS)
    rgb = np.asarray(image).astype(np.float32)
    alpha = key(rgb)
    alpha = np.where(frame_shape(alpha), alpha, 0.0)
    rgb = bleed(despill(rgb, alpha), alpha)
    rgba = np.dstack([rgb, alpha * 255.0])
    return Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), "RGBA")


def main():
    neutral = Image.open(NEUTRAL)
    size = neutral.size
    stretch(neutral).save(OUT / "card_frame_action.png")
    print(f"card_frame_action.png  (neutral)  {size[0]}x{size[1]}")
    for aspect, habitat in HABITATS.items():
        source = next(SOURCE.glob(f"frame_{habitat}.*"))
        frame = stretch(cut(source, size))
        frame.save(OUT / f"card_frame_{aspect}.png")
        print(f"card_frame_{aspect}.png  ({habitat})  {frame.width}x{frame.height}")


if __name__ == "__main__":
    main()
