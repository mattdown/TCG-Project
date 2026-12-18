import random
from collections import Counter
from dataclasses import replace

import numpy as np
import pytest
import torch

from src.cards.cost_model import (CostModel, TrainConfig, games_of, jitter, logits, metrics, price_set, stat_values,
                                  surpluses, train)
from src.cards.generate import generate_card_set
from src.cards.vanilla import generate_vanilla_set
from src.deck_search.map_elites import deck_of
from src.deck_search.matchup_data import MatchupData
from src.game.decks import random_deck
from src.model.card_value import CardValueNet


@pytest.fixture(scope="module")
def cards():
    return generate_card_set(300, seed=1, classes=True, prefix="T")


def test_a_cards_value_comes_from_what_it_is_not_its_id_or_class(cards):
    model = CostModel(CardValueNet(hidden=16, num_layers=2))
    card = next(c for c in cards.cards if c.abilities and c.aspects and c.type == "unit")
    twin = replace(card, id="X-999", name="Someone Else", aspects=("aspect_6",) if card.aspects != ("aspect_6",) else ("aspect_1",))
    a, b = model.values([card, twin])
    assert a == pytest.approx(b, rel=1e-4)  # float32 sums in a different order
    assert model.values([card, replace(card, power=card.power + 3)])[1] != pytest.approx(a)


def test_a_matchups_logit_is_the_first_decks_cards_minus_the_seconds(cards):
    rng = random.Random(0)
    decks = [deck_of(random_deck(cards, rng)) for _ in range(4)]
    data = MatchupData("unused", "heuristic", 8, decks, [(0, 1, 0.5), (2, 3, 0.25), (1, 0, 0.5)])
    g = games_of(data, card_set=cards)
    v = torch.randn(len(cards.cards))
    index = {c.id: i for i, c in enumerate(cards.cards)}
    total = lambda d: sum(v[index[i]] for i in d)
    expected = torch.stack([total(decks[0]) - total(decks[1]), total(decks[2]) - total(decks[3]),
                            total(decks[1]) - total(decks[0])])
    assert torch.allclose(logits(v, g), expected, atol=1e-4)


def test_it_learns_that_stats_win_when_they_do():
    """Matchups decided by the decks' total stats: the model should value power and health, and
    rank a set's cards by their stats."""
    card_set = generate_vanilla_set(60, seed=3)
    rng = random.Random(1)
    decks = [deck_of(random_deck(card_set, rng)) for _ in range(300)]
    stats = {c.id: c.power + c.health - 2 * c.cost for c in card_set.cards}
    pairs = []
    for _ in range(3000):
        a, b = rng.sample(range(len(decks)), 2)
        diff = sum(stats[i] for i in decks[a]) - sum(stats[i] for i in decks[b])
        pairs.append((a, b, float(1 / (1 + np.exp(-0.1 * diff)))))
    data = MatchupData("unused", "synthetic", 8, decks, pairs)
    model = CostModel(CardValueNet(hidden=32, num_layers=1))
    train(model, [games_of(data, card_set=card_set)], TrainConfig(epochs=40, batch=512, lr=3e-3), log=None)
    s = stat_values(model, card_set)
    assert s["power"] > 0 and s["health"] > 0 and s["cost"] < 0
    rows = {r["id"]: r["surplus"] for r in surpluses(model, card_set, s)}
    ids = list(rows)
    assert np.corrcoef([rows[i] for i in ids], [stats[i] for i in ids])[0, 1] > 0.8


def test_the_curve_term_learns_what_no_sum_of_cards_can(tmp_path):
    """Matchups decided by how many dear cards a deck has, best at two: one more helps a deck with
    none and hurts one with four, so only the curve term can fit it; its marginal is read off the
    decks the games came from, and saving keeps it."""
    card_set = generate_vanilla_set(80, seed=4)
    rng = random.Random(2)
    decks = [deck_of(random_deck(card_set, rng)) for _ in range(400)]
    cost = {c.id: c.cost for c in card_set.cards}
    score = lambda d: -1.0 * (sum(cost[i] >= 7 for i in d) - 2) ** 2
    pairs = []
    for _ in range(4000):
        a, b = rng.sample(range(len(decks)), 2)
        pairs.append((a, b, float(1 / (1 + np.exp(score(decks[b]) - score(decks[a]))))))
    g = games_of(MatchupData("unused", "synthetic", 8, decks, pairs), card_set=card_set)
    assert g.curve.shape == (len(pairs), 2, 11) and torch.allclose(g.curve.sum(-1), torch.ones(len(pairs), 2))
    cfg = TrainConfig(epochs=30, batch=512, lr=3e-3)
    torch.manual_seed(0)
    flat, curved = CostModel(CardValueNet(hidden=16, num_layers=1)), CostModel(CardValueNet(hidden=16, num_layers=1), curve=True)
    train(flat, [g], cfg, log=None)
    train(curved, [g], cfg, log=None)
    assert metrics(curved, g)["explained"] > metrics(flat, g)["explained"] + 0.04
    assert curved.marginal.any()
    curved.save(tmp_path / "m.pt")
    loaded = CostModel.load(tmp_path / "m.pt")
    assert np.allclose(loaded.values(card_set.cards), curved.values(card_set.cards), atol=1e-5)


def test_jittered_sets_nudge_cards_within_their_rules_and_record_it(cards):
    a, b = jitter(cards, seed=1), jitter(cards, seed=1)
    assert [c.id for c in a.cards] == [c.id for c in cards.cards]
    assert a.notes["jitter"] == b.notes["jitter"] and 0.3 < len(a.notes["jitter"]) / len(cards.cards) < 0.6
    by_id = {c.id: c for c in cards.cards}
    for c in a.cards:
        old = by_id[c.id]
        change = [c.cost - old.cost, c.power - old.power, c.health - old.health]
        assert change == a.notes["jitter"].get(c.id, [0, 0, 0])
        assert c.abilities == old.abilities and c.keywords == old.keywords
        assert abs(change[0]) <= 1 and abs(change[1]) + abs(change[2]) <= 2
    assert Counter(c.type for c in a.cards) == Counter(c.type for c in cards.cards)


class RuleModel(CostModel):
    """A stand-in whose values are known: a stat point is worth 1, a mana 2, abilities nothing."""

    def __init__(self):
        pass

    def values(self, cards, graphs=None):
        return np.array([0.1 * (c.power + c.health - 2 * c.cost) for c in cards])


def test_pricing_a_set_moves_cards_towards_the_average_card(cards):
    priced, changes = price_set(RuleModel(), cards, tax=0, passes=6)
    model = RuleModel()
    before = model.values(cards.cards)
    after = model.values(priced.cards)
    assert after.std() < before.std() / 2 and changes
    by_id = {c.id: c for c in cards.cards}
    for c in priced.cards:
        old = by_id[c.id]
        assert c.type == old.type and c.abilities == old.abilities and c.keywords == old.keywords
        if c.type == "action":
            assert c.power == old.power == 0 and 1 <= c.cost <= 10
        else:
            assert 2 <= c.power + c.health <= 24


def test_neutral_cards_are_priced_a_tax_below_class_cards(cards):
    priced, _ = price_set(RuleModel(), cards, tax=1, passes=6)
    model = RuleModel()
    v = model.values(priced.cards) / 0.1
    units = [c.type == "unit" for c in priced.cards]
    neutral = np.array([not c.aspects for c in priced.cards]) & np.array(units)
    classy = ~np.array([not c.aspects for c in priced.cards]) & np.array(units)
    assert v[neutral].mean() < v[classy].mean() - 0.5


def test_the_generator_prices_a_set_with_a_cost_model_and_keeps_the_hand_prices():
    hand = generate_card_set(200, seed=2, classes=True, prefix="T")
    priced = generate_card_set(200, seed=2, classes=True, prefix="T", cost_model=RuleModel())
    moved = priced.notes["hand_prices"]
    assert moved and priced.notes["cost_model"] == "RuleModel"
    for old, new in zip(hand.cards, priced.cards):
        assert (old.id, old.abilities, old.keywords) == (new.id, new.abilities, new.keywords)
        assert moved.get(new.id, [new.cost, new.power, new.health]) == [old.cost, old.power, old.health]
    assert RuleModel().values(priced.cards).std() < RuleModel().values(hand.cards).std()


def test_a_unit_whose_ability_can_only_help_is_never_valued_below_the_same_unit_without_it():
    from src.cards.abilities import harmless
    torch.manual_seed(0)
    model = CostModel()
    cards = [c for c in generate_card_set(300, seed=2, classes=True, prefix="F").cards
             if c.type == "unit" and c.abilities]
    bare = model.card_values([replace(c, abilities=()) for c in cards])
    floored = model.values(cards)
    raw = model.card_values(cards)
    helps = np.array([harmless(c.abilities[0]) for c in cards])
    assert (floored[helps] >= bare[helps] - 1e-6).all()
    assert np.allclose(floored[~helps], raw[~helps])
    assert (raw[helps] < bare[helps]).any()  # an untrained net reads some below: the floor did something
