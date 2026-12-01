"""The MAP-Elites visualiser: a replay of a real per-class ring search, and the page it bakes."""
from collections import Counter

import pytest

from map_elites_visualiser import ARCHIVE, SUMMARY, TEMPLATE, run, swap
from card_lab import bake, describe

pytestmark = pytest.mark.skipif(not ARCHIVE.with_suffix(".history.json").exists(),
                                reason="needs the search's history (data/ is gitignored)")


@pytest.fixture(scope="module")
def data():
    return run()  # raises if the replayed archive isn't the saved one


def best_per_cell(data, upto: int, cuts: list[float]) -> dict:
    """The page's archive(): the fittest deck per (class, sector, band) among the first `upto` decks."""
    sector = lambda a: int(((a + 15) % 360) // 30)
    band = lambda r: sum(r >= c for c in cuts)
    best = {}
    for j, e in enumerate(data["evals"][:upto]):
        key = (e["c"], sector(e["a"]), band(e["r"]))
        if e["c"] >= 0 and (key not in best or e["f"] > data["evals"][best[key]]["f"]):
            best[key] = j
    return best


def test_the_pages_archive_is_the_searchs(data):
    """Rebuilding the archive as the page does, from the decks and the last cuts, gives the run's elites."""
    final = best_per_cell(data, len(data["evals"]), data["calibrations"][-1]["cuts"])
    assert len(final) == data["stats"]["elites"]
    assert [len([k for k in final if k[0] == c]) for c in range(6)] == [p["elites"] for p in data["per_class"]]


def test_outcomes_follow_the_rules(data):
    """Random decks first; after them, a deck is new, better or worse against the archive when it was played,
    and its parent was played before it."""
    evals, cfg = data["evals"], data["config"]
    assert all(e["o"] == "s" and e["p"] is None for e in evals[:cfg["initial"]])
    assert all(e["o"] in "nbw" and e["p"] is not None and e["p"] < i for i, e in enumerate(evals) if i >= cfg["initial"])
    assert Counter(e["s"] for e in evals[cfg["initial"]:])[1] == pytest.approx((1 - 16 / 64) * (len(evals) - cfg["initial"]), abs=64)


def test_the_bands_are_percentiles_and_slide(data):
    cal = data["calibrations"]
    assert cal[0]["at"] == data["config"]["initial"] and all(len(c["cuts"]) == data["config"]["rings"] - 1 for c in cal)
    assert all(c["cuts"] == sorted(c["cuts"]) for c in cal) and cal[0]["cuts"] != cal[-1]["cuts"]
    first = sorted(e["r"] for e in data["evals"][:data["config"]["initial"]])
    assert cal[0]["cuts"][3] == pytest.approx(first[len(first) // 2], rel=0.05)  # the middle cut is the median


def test_examples_and_lineage(data):
    ex = data["showcase"]
    assert {data["evals"][x["i"]]["o"] for x in ex} == {"n", "w", "b"}
    assert all(data["evals"][x["i"]]["c"] == data["config"]["featured"] for x in ex)
    line = data["lineage"]
    assert len(line) >= 3 and all(data["evals"][b]["p"] == a for a, b in zip(line, line[1:]))


def test_swap_counts_copies():
    assert swap(("a", "a", "b"), ("a", "b", "c")) == (["a"], ["c"])


def test_page_bakes(data):
    html = describe(bake(TEMPLATE, data, set()), "MAP-Elites visualiser", SUMMARY)
    assert "<!--LAB_DATA-->" not in html and "<title>MAP-Elites visualiser</title>" in html and "<noscript>" in html
