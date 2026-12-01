"""The four-spaces diagram: the generator's weights in 3D, the set's cards, two decks and the ring."""
import pytest

from card_lab import bake, describe
from playstyles_explainer import ARCHIVE
from spaces_diagram import LOOP, SUMMARY, TEMPLATE, diagram_data

pytestmark = pytest.mark.skipif(not (LOOP / "final.json").exists() or not ARCHIVE.exists(),
                                reason="needs the search and price loop's data (data/ is gitignored)")


@pytest.fixture(scope="module")
def data():
    return diagram_data()


def test_generation_space_has_every_class_and_the_neutrals(data):
    assert data["dims"] > data["moved"] > 0
    classes = [p["c"] for p in data["points"]]
    assert all(classes.count(c) == 3 for c in range(6)) and classes.count(-1) == 7  # 6 styles and plain
    assert max(abs(v) for p in data["points"] for v in p["xyz"]) == pytest.approx(1)


def test_cards_and_decks_come_from_the_set(data):
    assert len(data["cards"]) == 1000 and set(data["cards"]) <= set(range(-1, 6))
    assert len(data["decks"]) == 2 and data["decks"][0]["class"] != data["decks"][1]["class"]
    for d in data["decks"]:  # a deck's cards are its class's and neutrals
        assert {data["cards"][k] for k in d["cards"]} <= {d["class"], -1} and d["size"] == 30


def test_the_page_bakes(data):
    html = describe(bake(TEMPLATE, data, set()), "Five spaces", SUMMARY)
    assert "<!--LAB_DATA-->" not in html and "<noscript>" in html
    P = data["pricing"]
    assert len(P["groups"]) > 10 and all(g["start"] > 0 and g["final"] > 0 for g in P["groups"])
    assert len(P["fixed"]) == P["fixes"] and all(0 <= k < len(data["cards"]) for k in P["fixed"])
