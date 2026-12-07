"""Games played in lockstep with batched network decisions (`play_many`) are the games played one
at a time: same actions, same results, in the match runner, MAP-Elites and the matchup tables."""
import random
import time
from pathlib import Path

import pytest
import torch

from src.agents.base import Agent
from src.agents.heuristic_agent import HeuristicAgent
from src.agents.match import play_game, play_many
from src.agents.neural_agent import NeuralAgent
from src.agents.random_agent import RandomAgent
from src.cards.schema import load_card_set
from src.deck_search import metagame
from src.deck_search.map_elites import Tally, field_decks, play
from src.game.decks import random_deck
from src.game.engine import Game
from src.model.registry import create_model

CARDS = Path(__file__).resolve().parents[1] / "cardsets" / "set_200.json"


class OneAtATime(Agent):
    """The neural agent without `choose_many`: play_many then asks it one game at a time."""

    def __init__(self, agent: NeuralAgent):
        self.agent = agent

    def choose(self, game):
        return self.agent.choose(game)


@pytest.fixture(scope="module")
def cards():
    return load_card_set(CARDS)


@pytest.fixture(scope="module")
def neural():
    torch.manual_seed(0)
    return NeuralAgent(create_model("gnn", hidden=32, num_layers=2).eval())


def deals(cards, n, seed=0):
    rng = random.Random(seed)
    return [(random_deck(cards, rng), random_deck(cards, rng), rng.randrange(2**31)) for _ in range(n)]


def fingerprint(game: Game):
    return (game.state.winner, game.state.turn, [p.health for p in game.state.players],
            sorted((c.uid, c.zone, c.played_turn) for c in game.state.cards))


def test_batched_choices_are_the_single_choices(cards, neural):
    games = [Game(a, b, seed=s, first_player=0) for a, b, s in deals(cards, 6)]
    checked = 0
    for _ in range(40):
        live = [g for g in games if not g.is_over]
        if not live:
            break
        batched = neural.choose_many(live)
        assert batched == [neural.choose(g) for g in live]
        checked += len(live)
        for g, a in zip(live, batched):
            g.step(a, validate=False)
    assert checked > 100


def test_play_many_plays_the_same_games(cards, neural):
    heuristic = HeuristicAgent()
    specs = deals(cards, 10, seed=1)

    def seats():  # random agents get their own streams, so the interleaving doesn't matter
        return [(neural, neural), (neural, heuristic), (heuristic, neural), (heuristic, heuristic)] * 2 \
            + [(neural, RandomAgent(0)), (RandomAgent(1), neural)]

    one = [play_game(s, Game(a, b, seed=seed, first_player=0)) for s, (a, b, seed) in zip(seats(), specs)]
    many = play_many([Game(a, b, seed=seed, first_player=0) for a, b, seed in specs], seats())
    assert [fingerprint(g) for g in one] == [fingerprint(g) for g in many]


def test_play_many_records_every_step(cards, neural):
    (a, b, seed), = deals(cards, 1, seed=3)
    steps = []
    game, = play_many([Game(a, b, seed=seed, first_player=0)], [(neural, neural)],
                      lambda i, g, result, before: steps.append(result))
    reference = Game(a, b, seed=seed, first_player=0)
    count = 0
    while not reference.is_over:
        reference.step(neural.choose(reference), validate=False)
        count += 1
    assert len(steps) == count and all(r is not None for r in steps)


def test_map_elites_play_is_the_same_batched(cards, neural):
    field = [random_deck(cards, random.Random(n)) for n in range(2)]
    deck = random_deck(cards, random.Random(99))
    slow = OneAtATime(neural)
    start = time.perf_counter()
    unbatched = play(deck, field, (slow, slow), seed=5)
    middle = time.perf_counter()
    batched = play(deck, field, (neural, neural), seed=5)
    end = time.perf_counter()
    assert batched == unbatched
    print(f"\nmap_elites.play, {2 * len(field)} games: {middle - start:.2f} s one at a time, "
          f"{end - middle:.2f} s batched")


def test_tally_sees_the_same_steps_batched(cards, neural):
    field = [random_deck(cards, random.Random(7))]
    deck = random_deck(cards, random.Random(8))
    fitness, measures, vs = play(deck, field, (neural, neural), seed=1)
    tallies = []
    for seat in (0, 1):  # the loop play() ran before batching
        game = Game(*((deck, field[0]) if seat == 0 else (field[0], deck)), seed=1, first_player=0)
        tally = Tally(seat)
        while not game.is_over:
            before = game.state.active_player
            tally.step(game, game.step(neural.choose(game), validate=False, record=True), before)
        tallies.append(tally)
    ends = sum(t.ends for t in tallies)
    assert measures["aggro"] == round(sum(t.hero for t in tallies) / ends, 3)
    assert measures["fortress"] == round(sum(t.held for t in tallies) / ends, 3)


def test_matchup_pairs_are_the_same_batched(cards, neural, monkeypatch):
    by_id = {c.id: c for c in cards.cards}
    decks = field_decks(cards, 3, seed=4)
    jobs = [(decks[0], decks[1], 4, 0), (decks[1], decks[2], 4, 0, (decks[2], decks[1])), (decks[0], decks[2], 2, 1)]
    slow = OneAtATime(neural)
    monkeypatch.setattr(metagame, "_worker", {"by_id": by_id, "agents": (slow, slow)})
    one = [metagame._pairs([j])[0] for j in jobs]
    monkeypatch.setattr(metagame, "_worker", {"by_id": by_id, "agents": (neural, neural)})
    assert metagame._pairs(jobs) == one
