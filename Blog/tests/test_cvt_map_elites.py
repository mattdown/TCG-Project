"""MAP-Elites on six measures: a replay of a real per-class CVT search against a loop's final mix, and its page."""
import numpy as np
import pytest

from cvt_map_elites import ARCHIVE, SUMMARY, TEMPLATE, run
from card_lab import bake, describe

pytestmark = pytest.mark.skipif(not ARCHIVE.with_suffix(".history.json").exists(),
                                reason="needs the search's history (data/ is gitignored)")


@pytest.fixture(scope="module")
def data():
    return run()  # raises if the replayed archive isn't the saved one


def test_the_pages_archive_is_the_searchs(data):
    """Rebuilding the archive as the page does, from each deck's cell under the last fit, gives the run's elites."""
    best = {}
    for j, (e, cell) in enumerate(zip(data["evals"], data["cells"][-1])):
        key = (e["c"], cell)
        if e["c"] >= 0 and (key not in best or e["f"] > data["evals"][best[key]]["f"]):
            best[key] = j
    assert len(best) == data["stats"]["elites"]
    assert [sum(k[0] == c for k in best) for c in range(6)] == [p["elites"] for p in data["per_class"]]
    assert {j for j in best.values()} == {j for j, e in enumerate(data["evals"]) if e["e"]}


def test_the_regions_slide(data):
    """A fit at the start and every `slide_every` decks after; the centroids move between fits."""
    fits, cfg = data["fits"], data["config"]
    assert fits[0]["at"] == cfg["initial"] and all(b["at"] - a["at"] >= cfg["slide_every"] for a, b in zip(fits, fits[1:]))
    assert all(len(f["p"]) == cfg["cells"] for f in fits) and len(data["cells"]) == len(fits)
    assert not np.allclose(fits[0]["p"], fits[-1]["p"])


def test_the_views(data):
    """Both flat views keep part of the six measures' variance, the principal components at least as much."""
    c = data["config"]
    assert 0 < c["share_ring"] <= c["share_pca"] + 1e-6 < 1 and 1 < c["dims"] < 6
    a, b = (data["evals"][i] for i in data["alike"])
    assert a["c"] == b["c"] == c["featured"]
    assert np.hypot(*np.subtract(a["q"], b["q"])) < 0.2 < np.linalg.norm(np.subtract(a["z"], b["z"]))


def test_best_responses(data):
    """Each class sends its best new deck and others within the margin, up to the cap."""
    c = data["config"]
    for p in data["per_class"]:
        mine = [i for i in data["responses"] if data["evals"][i]["c"] == data["per_class"].index(p)]
        assert len(mine) == p["picked"] <= c["responses"]
        assert all(data["evals"][mine[0]]["f"] - data["evals"][i]["f"] <= c["margin"] for i in mine)


def test_page_bakes(data):
    html = describe(bake(TEMPLATE, data, set()), "MAP-Elites on six measures", SUMMARY)
    assert "<!--LAB_DATA-->" not in html and "<noscript>" in html
