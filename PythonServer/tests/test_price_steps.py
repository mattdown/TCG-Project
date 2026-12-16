import random

import numpy as np
import pytest

from src.cards.cost_model import CostModel, games_of
from src.cards.generate import generate_card_set
from src.cards.price_steps import StepConfig, ensemble_surplus, fine_tune, shrink, step_prices
from src.deck_search.map_elites import deck_of
from src.deck_search.matchup_data import MatchupData
from src.game.decks import random_deck
from src.model.card_value import CardValueNet


@pytest.fixture(scope="module")
def cards():
    return generate_card_set(300, seed=1, classes=True, prefix="T")


class NoisyRule(CostModel):
    """A stat point is worth 1 and a mana 2, plus a per-card reading of its own: members that
    agree on most cards and disagree, by `doubt`, on the cards in `unsure`."""

    def __init__(self, seed: int, unsure: set[str], doubt: float = 3.0):
        self.rng_seed, self.unsure, self.doubt = seed, unsure, doubt

    def values(self, cards, graphs=None):
        out = []
        for c in cards:
            noise = random.Random(f"{self.rng_seed}:{c.id}").gauss(0, 1) if c.id in self.unsure else 0.0
            out.append(0.1 * (c.power + c.health - 2 * c.cost + self.doubt * noise))
        return np.array(out)


def test_a_move_shrinks_by_the_members_spread_and_never_changes_sign():
    moved = shrink(np.array([3.0, -3.0, 0.5, -0.5, 2.0]), np.array([1.0, 1.0, 1.0, 1.0, 0.0]), z=1.0)
    assert moved.tolist() == [2.0, -2.0, 0.0, 0.0, 2.0]


def test_a_step_moves_each_card_at_most_one_mana_or_two_stat_points(cards):
    members = [NoisyRule(i, set()) for i in range(3)]
    stepped, changes, _ = step_prices(members, cards, StepConfig(max_mana=1, max_points=2), "T_s1", tax=0)
    assert changes
    by_id = {c.id: c for c in cards.cards}
    for c in stepped.cards:
        old = by_id[c.id]
        assert c.abilities == old.abilities and c.type == old.type
        if c.type == "action":
            assert abs(c.cost - old.cost) <= 1
        elif c.cost == old.cost:
            assert abs((c.power + c.health) - (old.power + old.health)) <= 2


def test_cards_the_members_disagree_on_move_less_than_cards_they_agree_on(cards):
    unsure = {c.id for c in cards.cards[::2]}
    members = [NoisyRule(i, unsure) for i in range(4)]
    mean, spread, _ = ensemble_surplus(members, cards, tax=0)
    is_unsure = np.array([c.id in unsure for c in cards.cards])
    assert spread[is_unsure].mean() > 1.0 and spread[~is_unsure].mean() < 0.2 * spread[is_unsure].mean()
    _, changes, _ = step_prices(members, cards, StepConfig(z=1.0), "T_s1", tax=0)
    moved = {c.card for c in changes}
    share = lambda ids: len(moved & ids) / len(ids)
    sure = {c.id for c in cards.cards} - unsure
    assert share(unsure) < share(sure)


def test_members_fine_tuned_on_different_resamples_disagree(cards):
    rng = random.Random(0)
    decks = [deck_of(random_deck(cards, rng)) for _ in range(80)]
    pairs = [(a, b, rng.random()) for a, b in (rng.sample(range(80), 2) for _ in range(400))]
    g = games_of(MatchupData("unused", "synthetic", 8, decks, pairs), card_set=cards)
    base = CostModel(CardValueNet(hidden=16, num_layers=1))
    members = fine_tune([base] * 2, [g], StepConfig(epochs=2, lr=3e-3), seed=1)
    a, b = (m.values(cards.cards) for m in members)
    assert not np.allclose(a, b) and np.allclose(base.values(cards.cards), base.values(cards.cards))


def test_damping_moves_fewer_cards_at_once(cards):
    members = [NoisyRule(i, set()) for i in range(3)]
    _, full, _ = step_prices(members, cards, StepConfig(), "T_s1", tax=0)
    _, damped, _ = step_prices(members, cards, StepConfig(damping=0.5), "T_s1", tax=0)
    assert {c.card for c in damped} < {c.card for c in full}
