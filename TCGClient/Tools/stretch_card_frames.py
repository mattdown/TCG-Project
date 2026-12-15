"""Trade art-window height for text-box height on the card frames, without new art.

The frames are paintings whose layout the client reads in pixels (ClientAssetBuilder.FrameBox), so
rather than asking Gemini to repaint seven frames to a new layout, the rows are remapped: the oval
window is squashed by SHIFT pixels, the name banner and subtitle tab move up by as much, and the
plain middle of the text box stretches to fill. The cost gem is pasted back unsquashed, and the
outline is unchanged, so the card back and the glow still fit.

cut_card_frames.py applies this to every frame as it writes it; this file only holds the mapping.
If SHIFT or the knots change, move the builder's FrameBox placements (ArtWindow, Name, Subtitle,
Text) and make_card_glow.py's ART_WINDOW with them: `frame_y` gives the new rows.
"""
import numpy as np
from PIL import Image

SHIFT = 160  # pixels of window height given to the text box
# Rows of the source frame and where they land: the top (gem, window top) stays, the window
# squashes, the banner and tab move up, the text box's middle stretches, the bottom edge stays.
SOURCE_ROWS = [0, 200, 1060, 1380, 1720, 2000]
TARGET_ROWS = [0, 200, 1060 - SHIFT, 1380 - SHIFT, 1720, 2000]
GEM_CENTRE, GEM_RADIUS, GEM_FEATHER = (225, 275), 205, 25  # the gem and its stone setting


def frame_y(y: float) -> float:
    """Where a row of the unstretched frame lands."""
    return float(np.interp(y, SOURCE_ROWS, TARGET_ROWS))


def stretch(image: Image.Image) -> Image.Image:
    a = np.asarray(image.convert("RGBA")).astype(np.float32)
    height = a.shape[0]
    assert height == SOURCE_ROWS[-1], f"frames are {SOURCE_ROWS[-1]} px tall, not {height}"
    ys = np.interp(np.arange(height), TARGET_ROWS, SOURCE_ROWS)
    y0 = np.floor(ys).astype(int).clip(0, height - 1)
    y1 = (y0 + 1).clip(0, height - 1)
    t = (ys - y0)[:, None, None]
    out = a[y0] * (1 - t) + a[y1] * t

    cx, cy = GEM_CENTRE
    r = GEM_RADIUS + GEM_FEATHER
    box = (slice(max(0, cy - r), cy + r), slice(max(0, cx - r), cx + r))
    yy, xx = np.mgrid[box]
    weight = np.clip((GEM_RADIUS + GEM_FEATHER - np.hypot(xx - cx, yy - cy)) / GEM_FEATHER, 0, 1)
    gem = a[box]
    alpha = (gem[..., 3:4] / 255) * weight[..., None]
    out[box] = gem * alpha + out[box] * (1 - alpha)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")
