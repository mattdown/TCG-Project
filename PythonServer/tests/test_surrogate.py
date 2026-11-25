import random

import numpy as np
import pytest
import torch

from src.agents.heuristic_agent import HeuristicAgent
from src.cards.generate import generate_card_set
from src.deck_search.map_elites import deck_of, field_decks, play
from src.deck_search.matchup_data import MatchupData, from_table, sample_pairs
from src.deck_search.surrogate import Pair, Profile, Surrogate, TrainConfig, train
from src.game.decks import random_deck
from src.graph.abilities import card_ability_graph
from src.graph.deck_graph import DeckEncoder, collate_decks
from src.model.deck_gnn import PROFILE, DeckSurrogateNet


@pytest.fixture(scope="module")
def cards():
    return generate_card_set(300, seed=1, classes=True, prefix="T")


@pytest.fixture(scope="module")
def encoder(cards):
    return DeckEncoder(cards)


def decks(cards, n, seed=0):
    rng = random.Random(seed)
    return [deck_of(random_deck(cards, rng)) for _ in range(n)]


def test_job_filters_link_to_that_jobs_units_in_the_right_deck(cards, encoder):
    job_filter = lambda f: set(f) <= {"trait", "owner"} and "trait" in f and f.get("owner") == "you"
    # a card whose only filters are one job's, so every link from it is that filter's
    card, f = next((c, fs[0]) for c in cards.cards if (fs := [f for _, f in card_ability_graph(c).filters])
                   and all(job_filter(f) and f["trait"] == fs[0]["trait"] for f in fs))
    job = f["trait"]
    units = [c for c in cards.cards if c.type == "unit" and c is not card]
    with_job = [c.id for c in units if job in c.traits][:4]
    without = [c.id for c in units if job not in c.traits][:4]
    deck = (card.id, *with_job, *without)
    g = encoder.encode(deck, deck)
    own, enemy = g.edges["matches_own"], g.edges["matches_enemy"]
    node_card = g.edges["part_of"][1]
    ids = [cards.cards[encoder.index[i]].id for i in [*sorted(set(deck), key=encoder.index.get)] * 2]
    payoff_nodes = [n for n in range(len(node_card)) if ids[node_card[n]] == card.id and node_card[n] < len(g.card_x) // 2]
    targets = {ids[t] for s, t in own.T if s in payoff_nodes}
    assert set(with_job) <= targets and not targets & set(without)
    # an owner "you" filter never reaches the other deck
    assert not any(s in payoff_nodes for s in enemy[0])


def test_graph_sides_are_consistent(cards, encoder):
    a, b = decks(cards, 2)
    ab, ba, single = encoder.encode(a, b), encoder.encode(b, a), encoder.encode(a)
    for name in ab.edges:
        assert ab.edges[name].shape == ba.edges[name].shape
    assert single.edges["matches_enemy"].shape[1] == 0 and single.edges["opposes"].shape[1] == 0
    assert np.all(single.edges["matches_own"][1] < len(single.card_x))
    for name in ("matches_own", "matches_enemy"):
        src_deck = ab.card_deck[ab.edges["part_of"][1][ab.edges[name][0]]]
        dst_deck = ab.card_deck[ab.edges[name][1]]
        assert np.all((src_deck == dst_deck) == (name == "matches_own"))
    assert ab.copies.sum() == 2 * len(a)


@pytest.mark.parametrize("arch", ["gnn", "sets"])
def test_matchups_are_antisymmetric(cards, encoder, arch):
    torch.manual_seed(0)
    s = Surrogate(DeckSurrogateNet(arch, hidden=16, num_layers=2))
    ds = decks(cards, 4)
    p = s.matchups(encoder, [(ds[0], ds[1]), (ds[1], ds[0]), (ds[2], ds[2]), (ds[2], ds[3])])
    assert p[0] + p[1] == pytest.approx(1, abs=1e-5)
    assert p[2] == pytest.approx(0.5, abs=1e-5)
    assert s.profiles(encoder, ds[:3]).shape == (3, len(PROFILE))
    assert s.table(encoder, ds).shape == (4, 4)


def test_training_learns_a_simple_rule(cards, encoder):
    """A deck with more total stats wins: both networks should pick that up quickly."""
    ds = decks(cards, 40)
    stats = {d: sum(cards[i].power + cards[i].health for i in d) for d in ds}
    pairs = [Pair(encoder, a, b, float(stats[a] > stats[b]), 8) for a, b in sample_pairs(ds, 300)]
    profiles = [Profile(encoder, d, np.full(len(PROFILE), stats[d], dtype=float)) for d in ds]
    s = Surrogate(DeckSurrogateNet("sets", hidden=32, num_layers=2))
    result = train(s, pairs, profiles, TrainConfig(epochs=8, batch=32, lr=3e-3, val_share=0.2, patience=8), log=None)
    first, last = result["history"][0], min(h["brier"] for h in result["history"])
    assert last < first["brier"] and last < 0.2


def test_collate_keeps_matchups_in_pairs(cards, encoder):
    a, b, c = decks(cards, 3)
    batch = collate_decks([encoder.encode(a, b), encoder.encode(b, c)])
    assert batch["deck"].num_nodes == 4
    assert set(batch["card"].deck.tolist()) == {0, 1, 2, 3}


def test_matchup_data_pairs_and_tables(cards):
    ds = decks(cards, 10)
    pairs = sample_pairs(ds, 30)
    assert len(pairs) == len(set(pairs)) == 30 and all(a != b for a, b in pairs)
    saved = {"cards": "x", "agent": "heuristic", "games": 40, "decks": [list(d) for d in ds[:4]],
             "table": [[0.5, 0.6, 0.7, 0.2], [0.4, 0.5, 0.5, 0.5], [0.3, 0.5, 0.5, 0.5], [0.8, 0.5, 0.5, 0.5]]}
    data = from_table(saved)
    assert len(data.pairs) == 6 and data.pairs[0] == (0, 1, 0.6)
    assert MatchupData.from_json(data.to_json()) == data


def test_the_search_records_each_field_decks_result(cards):
    field = [[cards[i] for i in d] for d in field_decks(cards, 3, seed=0)]
    deck = random_deck(cards, random.Random(5))
    fitness, measures, vs = play(deck, field, (HeuristicAgent(), HeuristicAgent()), seed=1)
    assert len(vs) == 3 and np.mean(vs) == pytest.approx(fitness, abs=0.01)


def test_the_surrogate_proposes_new_decks_and_only_real_games_make_elites(cards, encoder):
    from src.deck_search.assisted import AssistConfig, SurrogateProposer
    from src.deck_search.map_elites import STYLE_MEASURES, Config, map_elites

    by_id = {c.id: c for c in cards.cards}

    def evaluate(decks, seeds=None):  # a stand-in for games: fast and deterministic
        out = []
        for d in decks:
            units = [by_id[i] for i in d if by_id[i].type == "unit"]
            fitness = sum(c.power + c.health - 2 * c.cost for c in units) / 10
            measures = {m: float(sum(hash((m, i)) % 7 for i in d)) for m in STYLE_MEASURES}
            out.append((fitness, {"cost": 0.0, "hero_share": 0.0, "turns": 0.0, "action_share": 0.0, **measures}))
        return out

    torch.manual_seed(0)
    proposer = SurrogateProposer(Surrogate(DeckSurrogateNet("sets", hidden=16, num_layers=2)), encoder,
                                 AssistConfig(generations=2, children=32, retrain_every=96, epochs=1))
    cfg = Config(budget=160, initial=32, batch=16, slide_every=64, per_class=True, seed=0)
    result = map_elites(cards, evaluate, cfg, log=None, proposer=proposer)
    later = result.history[cfg.initial:]
    assert len(result.history) == cfg.budget and all(e.predicted is not None for e in later)
    assert len({e.deck for e in later}) == len(later)  # never plays a deck twice
    assert not {e.deck for e in later} & {e.deck for e in result.history[:cfg.initial]}
    real = {e.deck: e.fitness for e in result.history}
    assert all(real[e.deck] == e.fitness for _, e in result.elites())
    assert proposer.trained_at > 0
