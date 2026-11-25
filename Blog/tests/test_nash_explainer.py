"""The Nash explainer's data: the real table, its equilibria and the loop's rounds."""
import json

import numpy as np
import pytest

from nash_explainer import CARDS, DATA, LOOPS, TEMPERATURE, run

pytestmark = pytest.mark.skipif(not CARDS.exists(), reason="needs the price loop's data (data/ is gitignored)")


@pytest.fixture(scope="module")
def data():
    return run()


def test_the_table_is_zero_sum_and_its_mixes_are_equilibria(data):
    t = np.array(data["table"]["cells"])
    assert t.shape == (36, 36) and np.allclose(t + t.T, 1, atol=1e-3)
    nash, smooth = np.array(data["table"]["nash"]), np.array(data["table"]["smooth"])
    assert nash.sum() == pytest.approx(1, abs=1e-3) and smooth.sum() == pytest.approx(1, abs=1e-3)
    assert (t @ nash).max() < 0.5 + 0.005  # no deck beats the Nash mix
    u = t @ smooth / TEMPERATURE  # the smoothed mix is its own softmax response
    assert np.allclose(np.exp(u - u.max()) / np.exp(u - u.max()).sum(), smooth, atol=1e-3)
    assert data["table"]["smooth_stats"]["decks"] > data["table"]["nash_stats"]["decks"]


def test_the_toy_is_rock_paper_scissors(data):
    assert data["toy"]["field"] == [0.5, 0.5, 0.5] and data["toy"]["nash"] == pytest.approx([1 / 3] * 3, abs=0.01)


def test_the_rounds_match_the_loops_records(data):
    rounds = data["rounds"]
    files = [f for name, _ in LOOPS for f in sorted((DATA / "price_loop" / name).glob("round_*.json"))]
    assert len(rounds) == len(files)
    for r, f in zip(rounds, files):
        record = json.loads(f.read_text())
        assert r["after"]["best_vs_field"] == pytest.approx(record["after"]["balance"]["best_vs_field"], abs=1e-3)
        assert r["after"]["effective_classes"] == pytest.approx(record["after"]["balance"]["effective_classes"], abs=0.01)
        assert r["population"] + r["added"] == len(record["decks"]) and len(r["responses"]) == r["added"]
    final = json.loads((DATA / "price_loop" / LOOPS[-1][0] / "final.json").read_text())["after"]["balance"]
    assert rounds[-1]["final"]["best_vs_field"] == pytest.approx(final["best_vs_field"], abs=1e-3)
