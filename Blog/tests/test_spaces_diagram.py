"""The four-spaces diagram: a class's weights, its cards, the deck funnel and the ring."""
import pytest

from card_lab import bake, describe
from playstyles_explainer import ARCHIVE
from spaces_diagram import CLASS, LOOP, SUMMARY, TEMPLATE, diagram_data, weights

pytestmark = pytest.mark.skipif(not (LOOP / "final.json").exists() or not ARCHIVE.exists(),
                                reason="needs the search and price loop's data (data/ is gitignored)")


def test_a_class_weights_its_own_styles_and_never_its_opposites():
    kinds = [w["kind"] for w in weights(CLASS)]
    assert sorted(kinds) == ["near", "near", "never", "never", "own", "own"]
    assert all(w["weight"] == 0 for w in weights(CLASS) if w["kind"] == "never")


def test_the_funnel_narrows_and_the_page_bakes():
    data = diagram_data()
    f = data["funnel"]
    assert f["played"] > f["elites"] > f["table"] > f["equilibrium"] > 0
    assert len(data["cards"]) == 3 and len(data["fits"]) == 6
    html = describe(bake(TEMPLATE, data, set()), "Four spaces", SUMMARY)
    assert "<!--LAB_DATA-->" not in html and "<noscript>" in html
