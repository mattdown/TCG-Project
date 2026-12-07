import random
from collections import Counter

import numpy as np
import pytest

from src.agents.random_agent import RandomAgent
from src.cards.vanilla import generate_vanilla_set
from src.deck_search.map_elites import (NEUTRAL_PICK, STYLE_MEASURES, Config, Evaluation, Evaluator, Tally, build_archive,
                                        cell_of, deck_of, field_decks, map_elites, mutate, percentile_cuts, play,
                                        ring_point, sector)
from src.game.actions import Action, ActionType
from src.game.state import Zone
from tests.helpers import action, give_mana, put_in_hand, put_in_play, started_game, unit
from src.game.decks import DECK_SIZE, MAX_COPIES, random_deck


def test_mutation_swaps_cards_and_keeps_the_deck_legal():
    cards = generate_vanilla_set(seed=1)
    ids = [c.id for c in cards.cards]
    rng = random.Random(0)
    deck = deck_of(random_deck(cards, rng))
    for _ in range(200):
        child, k = mutate(deck, [ids], rng)
        assert len(child) == DECK_SIZE and child == tuple(sorted(child))
        assert max(Counter(child).values()) <= MAX_COPIES
        assert 1 <= k and sum((Counter(deck) - Counter(child)).values()) <= k
        deck = child


def test_sliding_cuts_spread_points_over_the_grid():
    points = np.random.default_rng(0).exponential(size=(1000, 2))  # bunched up, as decks are
    cuts = percentile_cuts(points, 4)
    cells = Counter(cell_of(p, cuts) for p in points)
    assert len(cells) >= 14  # an even grid over the range would leave most of 16 empty
    assert all(len(c) == 3 for c in cuts)


def test_the_archive_keeps_the_best_deck_per_cell():
    history = [Evaluation(("a",), 1.0, {"x": 0.1}), Evaluation(("b",), 3.0, {"x": 0.2}),
               Evaluation(("c",), 2.0, {"x": 0.9})]
    archive = build_archive(history, lambda e: cell_of([e.measures["x"]], [[0.5]]))
    assert archive == {(0,): 1, (1,): 2}


def test_a_small_search_runs_and_improves_on_random_decks():
    cards = generate_vanilla_set(seed=1)
    cfg = Config(budget=120, initial=40, opponents=2, axes=("cost", "hero_share"), grid=3, slide_every=40, batch=20)
    field = field_decks(cards, cfg.opponents, cfg.seed)
    with Evaluator(cards, field) as evaluate:
        result = map_elites(cards, evaluate, cfg, log=None)
    assert len(result.history) == 120
    stats = result.stats()
    assert 1 <= stats["elites"] <= 9
    first = max(e.fitness for e in result.history[:cfg.initial])
    assert stats["best"] >= first
    assert set(result.history[0].measures) == {"cost", "hero_share", "turns", "action_share", *STYLE_MEASURES}
    assert all(e.parent is not None for e in result.history[cfg.initial:])
    assert result.to_json()["elites"][0]["deck"]


def test_workers_give_the_same_scores():
    cards = generate_vanilla_set(seed=1)
    field = field_decks(cards, 2, 0)
    decks = [deck_of(random_deck(cards, random.Random(s))) for s in range(4)]
    with Evaluator(cards, field) as here, Evaluator(cards, field, workers=2) as there:
        assert here(decks) == there(decks)


def test_a_class_deck_keeps_to_its_class():
    from src.cards.generate import generate_card_set
    from src.game.decks import deck_class
    cards = generate_card_set(300, seed=1, classes=True, prefix="T")
    cfg = Config(budget=60, initial=20, opponents=1, rings=2, slide_every=20, batch=20, per_class=True)
    with Evaluator(cards, field_decks(cards, 1, 0)) as evaluate:
        result = map_elites(cards, evaluate, cfg, log=None)
    by_id = {c.id: c for c in cards.cards}
    for e in result.history:
        deck = [by_id[i] for i in e.deck]
        aspect = deck_class(deck)
        assert all(c.aspects in ((), (aspect,)) for c in deck)
    assert len({cell[0] for cell in result.archive}) > 1  # each class keeps its own archive


def test_the_ring_points_each_style_its_own_way():
    reference = {m: (0.0, 1.0) for m in STYLE_MEASURES}
    for i, m in enumerate(STYLE_MEASURES):
        angle, radius = ring_point({**{k: 0.0 for k in STYLE_MEASURES}, m: 2.0}, reference)
        assert round(angle) % 360 == 60 * i and round(radius, 6) == 2
        assert sector(angle, 12) == 2 * i
    bridge = ring_point({**{k: 0.0 for k in STYLE_MEASURES}, "aggro": 1.0, "swarm": 1.0}, reference)
    assert sector(bridge[0], 12) == 1  # between aggro and swarm


def test_a_ring_search_fills_sectors_and_rings():
    from src.cards.generate import generate_card_set
    cards = generate_card_set(300, seed=1, classes=True, prefix="T")
    cfg = Config(budget=100, initial=40, opponents=1, rings=3, slide_every=40, batch=20)
    with Evaluator(cards, field_decks(cards, 1, 0)) as evaluate:
        result = map_elites(cards, evaluate, cfg, log=None)
    out = result.to_json()
    assert len({tuple(e["cell"]) for e in out["elites"]}) == len(out["elites"]) > 3
    assert all(0 <= e["cell"][0] < 12 and 0 <= e["cell"][1] < 3 for e in out["elites"])
    assert set(out["reference"]) == set(STYLE_MEASURES) and "angle" in out["elites"][0]


def test_mutation_draws_from_each_pool_evenly():
    rng = random.Random(0)
    small, big = [f"s{i}" for i in range(10)], [f"b{i}" for i in range(90)]
    added = Counter()
    for _ in range(400):
        deck = tuple(sorted((rng.sample(small, 1) + rng.sample(big, 14)) * 2))
        child, _ = mutate(deck, [small, big], rng)
        added.update(c[0] for c in (Counter(child) - Counter(deck)).elements())
    assert 0.4 < added["s"] / sum(added.values()) < 0.6  # not 10%, as one pool of 100 would give


def test_a_class_deck_never_mutates_into_an_all_neutral_one():
    rng = random.Random(0)
    own, neutral = [f"c{i}" for i in range(20)], [f"n{i}" for i in range(80)]
    deck = tuple(sorted(["c0", *rng.sample(neutral, 29)]))
    for _ in range(500):
        deck, _ = mutate(deck, [own, neutral], rng)
        assert any(c.startswith("c") for c in deck)


def test_without_selection_a_class_deck_drifts_to_the_neutral_pick_not_to_half():
    rng = random.Random(0)
    own, neutral = [f"c{i}" for i in range(100)], [f"n{i}" for i in range(250)]
    deck, shares = tuple(sorted(own[:30])), []
    for step in range(3000):
        deck, _ = mutate(deck, [own, neutral], rng, [1 - NEUTRAL_PICK, NEUTRAL_PICK])
        if step >= 1000:
            shares.append(sum(c.startswith("n") for c in deck) / len(deck))
    assert abs(np.mean(shares) - NEUTRAL_PICK) < 0.05


def test_kmeans_finds_separate_clusters_and_warm_starts_in_place():
    from src.deck_search.map_elites import kmeans, nearest
    rng = np.random.default_rng(0)
    centres = np.array([[0.0] * 6, [5.0] * 6, [-5.0] * 6])
    points = np.concatenate([c + rng.normal(scale=0.3, size=(100, 6)) for c in centres])
    found = kmeans(points, 3, seed=0)
    assert sorted(np.round(found[:, 0]).astype(int)) == [-5, 0, 5]
    labels = nearest(points, found)
    assert len(set(labels[:100])) == len(set(labels[100:200])) == 1 and len(set(labels)) == 3
    again = kmeans(points, 3, init=found)
    assert np.allclose(again, found)  # already settled: warm-starting moves nothing


def test_a_cvt_search_places_decks_in_six_dimensions():
    from src.cards.generate import generate_card_set
    cards = generate_card_set(300, seed=1, classes=True, prefix="T")
    cfg = Config(budget=100, initial=40, opponents=1, axes=("cvt",), cells=8, slide_every=40, batch=20, per_class=True)
    with Evaluator(cards, field_decks(cards, 1, 0)) as evaluate:
        result = map_elites(cards, evaluate, cfg, log=None)
    out = result.to_json()
    assert len(out["centroids"]) == 8 and all(len(c) == 6 for c in out["centroids"])
    assert all(len(e["point"]) == 6 and 0 <= e["cell"][0] < 8 and "angle" in e for e in out["elites"])
    keys = [(result.history[i].deck, cell) for cell, i in result.archive.items()]
    assert len({cell for _, cell in keys}) == len(keys) > 6  # one elite per class and cell


def test_start_decks_set_the_reference_and_a_fixed_one_wins():
    from src.cards.generate import generate_card_set
    cards = generate_card_set(300, seed=1, classes=True, prefix="T")
    rng = random.Random(3)
    start = [deck_of(random_deck(cards, rng)) for _ in range(5)]
    cfg = Config(budget=30, initial=30, opponents=1, axes=("cvt",), cells=4, batch=10)
    with Evaluator(cards, field_decks(cards, 1, 0)) as evaluate:
        result = map_elites(cards, evaluate, cfg, log=None, start=start)
        values = np.array([result.history[i].measures["swarm"] for i in range(len(start))])
        assert result.space.reference["swarm"][0] == pytest.approx(values.mean())  # the start decks', not all 30
        fixed = {m: (1.0, 2.0) for m in STYLE_MEASURES}
        again = map_elites(cards, evaluate, Config(**{**cfg.__dict__, "reference": fixed}), log=None, start=start)
    assert again.space.reference == fixed


# --- the style measures (Tally), from recorded steps

def _tallied(game, *actions):
    """Steps player 0's actions through a Tally for seat 0."""
    tally = Tally(0)
    for a in actions:
        before = game.state.active_player
        tally.step(game, game.step(a, record=True), before)
    return tally


def test_swarm_counts_units_played_and_tokens_summoned():
    game = started_game()
    sprout = {"name": "Sprout", "power": 1, "health": 1, "keywords": {}, "trait": "Baker"}
    body = put_in_hand(game, 0, unit())
    sprouts = put_in_hand(game, 0, action({"effect": "summon", "amount": 2, "target": "you", "token": sprout}))
    give_mana(game, 0, 2)
    tally = _tallied(game, Action(ActionType.PLAY, body), Action(ActionType.PLAY, sprouts))
    assert tally.entered == 3


def test_growth_counts_lasting_bonuses_and_crystals_each_turn_end():
    game = started_game()
    mine = put_in_play(game, 0, unit(power=2, health=2))
    feast = put_in_hand(game, 0, action({"effect": "buff", "power": 1, "health": 1, "target": {"all": {"owner": "you"}}},
                                        {"effect": "gain_crystal", "target": "you"}))
    give_mana(game, 0, 1)
    tally = _tallied(game, Action(ActionType.PLAY, feast), Action(ActionType.END_TURN))
    assert game.stat(mine, "power") == 3 and tally.ends == 1
    assert tally.grown == 2 + 2  # +1/+1, and a crystal is a mana: 2 stat points


def test_fortress_counts_what_armor_stopped():
    game = started_game()
    attacker = put_in_play(game, 0, unit(power=3, health=5))
    put_in_play(game, 1, unit(power=1, health=9, armor=2))
    them = Tally(1)  # the defender's side
    before = game.state.active_player
    them.step(game, game.step(Action(ActionType.ATTACK, attacker, game.state.players[1].play[0]), record=True), before)
    assert them.held == 2


def test_control_counts_stat_points_taken_not_events():
    game = started_game()
    big = put_in_play(game, 1, unit(power=5, health=4, name="Big"))
    small = put_in_play(game, 1, unit(power=1, health=6, name="Small"))
    bounce = put_in_hand(game, 0, action({"effect": "return_to_hand", "target": {"all": {"owner": "opponent"}}}, name="Bounce"))
    burn = put_in_hand(game, 0, action({"effect": "deal_damage", "amount": 2, "target": {"all": {"owner": "opponent"}}},
                                       name="Burn"))
    give_mana(game, 0, 2)
    tally = _tallied(game, Action(ActionType.PLAY, burn))
    assert tally.taken == 4  # 2 damage on each survivor
    tally2 = _tallied(game, Action(ActionType.PLAY, bounce))
    assert tally2.taken == 5 + 4 + 1 + 6  # their printed stats
    assert game.card(big).zone == Zone.HAND and game.card(small).zone == Zone.HAND


def test_the_style_measures_are_rates_per_turn():
    card_set = generate_vanilla_set(60, seed=1)
    deck = random_deck(card_set, random.Random(0))
    field_ = [random_deck(card_set, random.Random(1))]
    _, measures, _ = play(deck, field_, (RandomAgent(seed=0), RandomAgent(seed=1)), seed=0)
    assert set(STYLE_MEASURES) <= set(measures)
    assert 0 < measures["swarm"] <= 2 and measures["aggro"] < 15  # a vanilla deck: a unit or two a turn


def test_growth_counts_mana_a_discount_saved():
    game = started_game()
    discount = {"kind": "static", "condition": None, "modifiers": [{"cost_reduction": 1, "filter": {"owner": "you"}}]}
    put_in_play(game, 0, unit(abilities=(discount,)))
    card = put_in_hand(game, 0, unit(cost=3))
    give_mana(game, 0, 2)
    tally = _tallied(game, Action(ActionType.PLAY, card))
    assert tally.saved == 1 and tally.entered == 1
