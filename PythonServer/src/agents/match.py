import random

from src.agents.base import Agent
from src.cards.schema import Card, CardSet
from src.game.decks import random_deck
from src.game.engine import Game


def play_game(agents: tuple[Agent, Agent], game: Game) -> Game:
    while not game.is_over:
        game.step(agents[game.state.decision_player].choose(game), validate=False)
    return game


def play_many(games: list[Game], agents: list[tuple[Agent, Agent]], on_step=None) -> list[Game]:
    """Plays many games to the end in lockstep: `agents[i]` are game i's seats. Each tick every
    unfinished game makes one decision; the decisions that belong to agents with a `choose_many`
    (the neural agent) are batched, one call per agent, so the network runs one forward pass for
    all of them instead of one per game. Other agents choose one game at a time. Every game is
    played exactly as `play_game` would play it (given agents that don't share a random stream).
    `on_step(i, game, result, active_before)` is called after each step of game i, with the step's
    record (`Game.step(record=True)`)."""
    record = on_step is not None
    live = [i for i, g in enumerate(games) if not g.is_over]
    while live:
        groups: dict[int, tuple[Agent, list[int]]] = {}
        picks: dict[int, object] = {}
        for i in live:
            agent = agents[i][games[i].state.decision_player]
            if hasattr(agent, "choose_many"):
                groups.setdefault(id(agent), (agent, []))[1].append(i)
            else:
                picks[i] = agent.choose(games[i])
        for agent, members in groups.values():
            picks.update(zip(members, agent.choose_many([games[i] for i in members])))
        for i in live:
            game = games[i]
            before = game.state.active_player
            result = game.step(picks[i], validate=False, record=record)
            if record:
                on_step(i, game, result, before)
        live = [i for i in live if not games[i].is_over]
    return games


def play_match(agent_a: Agent, agent_b: Agent, card_set: CardSet, num_games: int, seed: int = 0,
               mirror: bool = False, decks: list[list[Card]] | None = None, vs_random: bool = False) -> dict:
    """agent_a vs agent_b on random decks. Each deck pair is played twice with the seats swapped, so
    who goes first and which deck is stronger cancel out. With `mirror` both players get the same
    deck, so the result says how they play, not what they drew (each still shuffles its own copy).
    `decks` deals from a fixed pool instead (MAP-Elites elites, say): both decks from it, or with
    `vs_random` one from it and one random, so each agent plays the tuned deck once."""
    rng = random.Random(seed)

    def deal():
        return list(rng.choice(decks)) if decks else random_deck(card_set, rng)

    wins = [0, 0]
    draws = turns = 0
    for i in range(num_games):
        if i % 2 == 0:
            deck = deal()
            pair = (deck, list(deck) if mirror else random_deck(card_set, rng) if vs_random else deal())
            game_seed = rng.randrange(2**31)
        seats = (agent_a, agent_b) if i % 2 == 0 else (agent_b, agent_a)
        game = play_game(seats, Game(*pair, seed=game_seed, first_player=0))
        turns += game.state.turn
        if game.state.winner is None:
            draws += 1
        else:
            wins[(game.state.winner + i) % 2] += 1
    return {"win_rate": (wins[0] + 0.5 * draws) / num_games, "wins": wins, "draws": draws,
            "avg_turns": turns / num_games}
