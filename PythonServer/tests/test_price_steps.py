import random

import numpy as np
import pytest

from src.cards.cost_model import CostModel, games_of
from src.cards.generate import generate_card_set
from src.cards.price_steps import StepConfig, ensemble_surplus, fine_tune, shrink, step_prices, strip_abilities
from src.cards.schema import Card
from src.cards.vanilla import floor_line, stat_budget, vanilla_floor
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


def test_a_stripped_unit_keeps_its_cost_and_is_priced_as_the_plain_unit_it_now_is(cards):
    members = [NoisyRule(i, set()) for i in range(3)]
    units = [c for c in cards.cards if c.type == "unit" and c.abilities][:20]
    ids = {c.id for c in units}
    stripped, changes = strip_abilities(members, cards, ids, "T_strip", tax=0)
    mean = float(np.mean(members[0].values(stripped.cards)))
    by_id = {c.id: c for c in cards.cards}
    for c in stripped.cards:
        old = by_id[c.id]
        if c.id not in ids:
            assert c == old
            continue
        assert not c.abilities and c.cost == old.cost and c.keywords == old.keywords
        # a stat point is worth 0.1 here, so the plain unit lands within a point of the average card
        assert (c.power + c.health == 2 or abs(members[0].values([c])[0] - mean) <= 0.1 + 1e-9
                or (not c.keywords and c.power + c.health == floor_line(c.cost)))
    assert set(stripped.notes["stripped"]) == ids


def _plain(cid: str, cost: int, aspect: str | None, power: int = 1, health: int = 1, **kw) -> Card:
    return Card(id=cid, name="Plain", type="unit", aspects=(aspect,) if aspect else (), cost=cost,
                power=power, health=health, **kw)


def test_cheap_vanillas_get_the_hand_line_shaped_by_their_class():
    aggro = [vanilla_floor(_plain(f"A{i}", 1, "aspect_5")) for i in range(60)]  # aggro and swarm
    fortress = [vanilla_floor(_plain(f"F{i}", 1, "aspect_6")) for i in range(60)]  # fortress and control
    assert all(c.power + c.health == stat_budget(1) for c in aggro + fortress)
    assert sum(c.power == 2 for c in aggro) > 40 and sum(c.health == 2 for c in fortress) > 40
    assert {(c.power, c.health) for c in aggro} == {(2, 1), (1, 2)}  # a mix, not one shape
    assert vanilla_floor(_plain("N", 1, None)) == _plain("N", 1, None)  # a neutral pays the tax: 1/1
    assert vanilla_floor(_plain("N2", 2, None)).power + vanilla_floor(_plain("N2", 2, None)).health == 4
    assert vanilla_floor(_plain("C2", 2, "aspect_1")).power + vanilla_floor(_plain("C2", 2, "aspect_1")).health == 5
    assert vanilla_floor(_plain("A0", 1, "aspect_5")) == aggro[0]  # seeded by the id


def test_every_mana_buys_a_vanilla_more_stats_and_a_raised_card_keeps_its_shape():
    lines = [floor_line(c) for c in range(1, 11)]
    assert lines[:3] == [3, 5, 6] and all(b > a for a, b in zip(lines, lines[1:]))
    raised = vanilla_floor(_plain("T3", 3, "aspect_1", power=3, health=1))  # 4 points, floor 6
    assert raised.power + raised.health == 6 and raised.power >= 3 and raised.health >= 1


def test_the_floor_leaves_other_cards_alone():
    for card in (_plain("K", 1, "aspect_1", keywords=(("guard", 1),)),  # a keyword
                 _plain("B", 1, "aspect_1", abilities=({"kind": "static", "modifiers": []},)),
                 _plain("S", 2, "aspect_1", power=4, health=3)):  # already above the line
        assert vanilla_floor(card) == card


class HatesCheapBodies(CostModel):
    """Rates a cheap plain body far above the line, as the real members do: every pass pushes it down."""

    def values(self, cards, graphs=None):
        return np.array([0.1 * (c.power + c.health - 2 * c.cost) + (1.0 if c.cost <= 2 else 0.0) for c in cards])


def test_a_cost_model_step_cant_push_a_cheap_vanilla_below_the_floor():
    cards = [_plain(f"V{i}", 1, "aspect_1", power=2, health=1) for i in range(5)]
    cards += [_plain(f"U{i}", 5, "aspect_1", power=5, health=6) for i in range(20)]
    from src.cards.schema import CardSet
    moved, _, _ = step_prices([HatesCheapBodies()] * 2, CardSet("T", cards, {}), StepConfig(), "T")
    assert all(c.power + c.health == 3 for c in moved.cards if c.cost == 1)
    nerfed = CardSet("T", cards, {"card_fixes": {"V0": 1}})  # a card the loop nerfed stays nerfed
    moved, _, _ = step_prices([HatesCheapBodies()] * 2, nerfed, StepConfig(), "T")
    v0 = next(c for c in moved.cards if c.id == "V0")
    assert v0.power + v0.health < floor_line(v0.cost)
