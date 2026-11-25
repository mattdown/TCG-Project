"""The pricing explainer's data: every number it shows comes from the code, the loop's rounds or its logs."""
import math

import pytest

from pricing_explainer import FINAL, pricing_data
from src.cards.schema import load_card_set


@pytest.fixture(scope="module")
def data():
    return pricing_data()


def test_the_worked_cards_reproduce_their_real_cost_and_stats(data):
    action, unit = data["worked"]
    assert action["card"]["type"] == "action" and action["cost"] == action["card"]["cost"]
    assert unit["card"]["type"] == "unit" and unit["stats"] == unit["card"]["power"] + unit["card"]["health"]
    assert unit["budget"] == 2 * unit["card"]["cost"] + 1
    for w in data["worked"]:
        assert w["steps"][-1]["running"] == pytest.approx(w["price"], abs=0.01)


def test_the_price_step_shown_is_the_loops_own(data):
    s, cfg = data["scatter"], data["config"]
    assert s["corr"] == pytest.approx(s["stored"], abs=1e-3)  # recomputed from the round's decks and table
    assert abs(s["corr"]) >= cfg["dead_band"]
    assert s["new"] == pytest.approx(s["old"] * math.exp(s["change"]), rel=1e-3)
    g = data["guard"]
    assert g["corr"] == pytest.approx(g["stored"], abs=1e-3)
    assert g["corr"] >= cfg["dead_band"] and g["usage"] < cfg["min_usage"] and g["new"] is None  # kept from rising


def test_the_scale_trajectories_end_at_the_final_sets_prices(data):
    final = load_card_set(FINAL).notes["group_scale"]
    for group, values in data["trajectory"].items():
        assert len(values) == len(data["best"]) + 1
        assert values[-1] == pytest.approx(final.get(group, 1.0))


def test_the_fixes_are_the_final_sets_and_each_was_a_top_carrier(data):
    counts = {}
    for f in data["fixes"]:
        counts[f["card"]] = counts.get(f["card"], 0) + 1
        top = data["carriers"][f["round"] - 1]["top"]
        assert f["card"] in [t["id"] for t in top[:2]]
    assert counts == load_card_set(FINAL).notes["card_fixes"]
    assert [b["best"] for b in data["best"]][0] == pytest.approx(data["carriers"][0]["value"], abs=1e-3)
