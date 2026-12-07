import random

import numpy as np

from src.cards import classes as cls
from src.cards.generate import generate_card_set
from src.deck_search.style_drivers import Elite, card_choices, drivers, offsets_check, style_strength
from src.game.decks import deck_class


def test_a_measure_made_of_one_choice_is_found_and_explained():
    traces = {}
    card_set = generate_card_set(200, seed=3, classes=True, prefix="T", traces=traces)
    choices = card_choices(traces)
    rng = random.Random(0)
    ids = [c.id for c in card_set.cards]
    elites = []
    for _ in range(300):
        deck = tuple(sorted(rng.choices(ids, k=30)))
        draw = sum("Effect=draw" in choices[i] for i in deck) / 30
        measures = {s: rng.random() for s in cls.STYLES} | {"spells": draw + 0.01 * rng.random()}
        elites.append(Elite(deck, measures, rng.random(), deck_class([card_set[i] for i in deck])))
    result = drivers(elites, card_set, traces)
    assert result["spells"]["r2_cards"] > 0.8
    assert next(iter(result["spells"]["weights"])) == "Effect=draw"
    assert result["aggro"]["r2_cards"] < 0.2  # noise isn't explained
    assert offsets_check(result)["spells"]["Effect=draw"] > 0.5
    strength = style_strength(elites)
    assert set(strength) <= set(cls.CLASSES) and all(np.isfinite(r["best"]) for r in strength.values())
