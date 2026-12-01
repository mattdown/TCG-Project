"""The metagame's play styles: the final table's decks, measured against the mix (from the saved games)."""
import numpy as np
import pytest

from card_lab import bake, describe
from metagame_styles import CACHE, LOOP, SUMMARY, TEMPLATE, styles_data

pytestmark = pytest.mark.skipif(not CACHE.exists() or not (LOOP / "final.json").exists(),
                                reason="needs the price loop's data and the saved games (data/ is gitignored)")


@pytest.fixture(scope="module")
def data():
    return styles_data()  # never replays: the cache exists


def test_the_ring_is_centred_on_the_metagame(data):
    """Centred on the table's own decks, their mean point is the ring's middle."""
    xy = np.array([[d["r"] * np.cos(np.radians(d["a"])), d["r"] * np.sin(np.radians(d["a"]))] for d in data["decks"]])
    assert len(xy) == data["config"]["decks"] and np.hypot(*xy.mean(0)) < 0.05
    assert sum(d["w"] for d in data["decks"]) == pytest.approx(1, abs=1e-3)


def test_each_class_has_a_centre_and_the_page_bakes(data):
    assert len(data["classes"]) == 6 and all(0 <= c["angle"] < 360 for c in data["classes"])
    assert sum(c["share"] for c in data["classes"]) == pytest.approx(1, abs=1e-3)
    html = describe(bake(TEMPLATE, data, set()), "How the metagame plays", SUMMARY)
    assert "<!--LAB_DATA-->" not in html and "<noscript>" in html
