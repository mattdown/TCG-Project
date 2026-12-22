import numpy as np
import pytest

import class_styles as cs
from src.cards import classes as cls
from src.deck_search.map_elites import STYLE_MEASURES
from src.game.terms import ASPECTS


def test_the_axes_are_the_measures_in_the_rings_order():
    assert list(cls.STYLES) == list(STYLE_MEASURES)


def test_profiles_are_centred_on_the_whole_metagame():
    rng = np.random.default_rng(0)
    classes = [ASPECTS[i % 5] for i in range(20)]  # the last class has no deck
    measures = [dict(zip(STYLE_MEASURES, rng.normal(3, 2, 6))) for _ in classes]
    profiles = cs.class_profiles(classes, measures)
    z = np.concatenate(list(profiles.values()))
    assert [len(profiles[a]) for a in ASPECTS] == [4, 4, 4, 4, 4, 0]
    assert z.mean(0) == pytest.approx(np.zeros(6), abs=1e-9) and z.std(0) == pytest.approx(np.ones(6))
    assert cs.draw(profiles).count('stroke-width="1.5" opacity=".45"') == 20


def test_an_average_deck_lies_on_the_dashed_ring_and_extremes_stay_inside():
    assert cs.outline(0, 0, [0] * 6).split()[0] == f"0.0,{-cs.RADIUS / 2:.1f}"
    assert cs.outline(0, 0, [9] * 6) == cs.outline(0, 0, [cs.LIMIT] * 6)
