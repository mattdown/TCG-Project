"""The play styles explainer's data: the ring and classes from the generator's code, real decks on the ring."""
import numpy as np
import pytest

from playstyles_explainer import ARCHIVE, TEMPLATE, own_arc, run


@pytest.fixture(scope="module")
def data():
    if not ARCHIVE.exists():
        pytest.skip(f"needs the elite archive {ARCHIVE.name} (data/ is gitignored)")
    return run()


def test_every_class_is_two_neighbouring_styles_and_opposites_share_none(data):
    order = [s["key"] for s in data["styles"]]
    assert [s["angle"] for s in data["styles"]] == [0, 60, 120, 180, 240, 300]
    for c in data["classes"]:
        a, b = (order.index(s) for s in c["styles"])
        assert (b - a) % 6 == 1  # neighbours, in the ring's order
        assert not set(c["styles"]) & set(c["opposite"]) and c["never"]
    shared = [set(a["styles"]) & set(b["styles"]) for a in data["classes"] for b in data["classes"] if a is not b]
    assert sum(len(s) == 1 for s in shared) == 12 and all(len(s) <= 1 for s in shared)


def test_each_style_has_readable_leans_and_a_measure(data):
    for s in data["styles"]:
        assert s["signatures"] and s["idea"] and s["measure"] and s["tex"]
        assert 0 < s["action_share"] < 1
        assert all(isinstance(x, str) and "_" not in x for x in s["signatures"] + s["leans"])  # words, not option names


def test_real_decks_sit_on_the_ring_with_shares_that_add_up(data):
    assert len(data["elites"]) > 100 and all(0 <= e["a"] < 360 and e["r"] >= 0 for e in data["elites"])
    for k in data["per_class"]:
        assert 0 <= k["own_all"] <= 1 and 0 <= k["own_top"] <= 1 and k["top"] <= k["n"]
    for f in data["fits"]:  # a 2D Gaussian per class: a symmetric, positive covariance; the mean's angle and length
        (a, b), (c, d) = f["cov"]
        assert b == c and a > 0 and d > 0 and a * d - b * c > 0
        assert np.hypot(*f["mean"]) == pytest.approx(f["length"], abs=1e-3)
    ex = data["example"]
    shown = [(m - mu) / sd for m, mu, sd in zip(ex["measures"], ex["mean"], ex["sd"])]  # from the rounded numbers on the page
    assert ex["z"] == pytest.approx(shown, rel=0.02, abs=0.02)


def test_own_arc_is_the_classs_two_style_sectors_and_the_one_between():
    styles = ("aggro", "swarm")  # spokes at 0 and 60 degrees
    assert own_arc(0, styles) and own_arc(30, styles) and own_arc(74, styles) and own_arc(346, styles)
    assert not own_arc(76, styles) and not own_arc(344, styles) and not own_arc(180, styles)


def test_the_page_bakes_in():
    from card_lab import bake
    html = bake(TEMPLATE, {"styles": []}, set())
    assert "window.LAB_DATA" in html and "<!--" + "CARD_KIT-->" not in html
