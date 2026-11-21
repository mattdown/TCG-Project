"""Matchup data for the deck surrogate (src/deck_search/surrogate.py): pairs of decks and how often
the first beat the second.

Pairs are drawn from a MAP-Elites search's decks (its `--history`, or its elites when there's no
history, plus random decks if asked), so they cover the decks a search actually visits: mostly
mutations near the elites. Each pair is played like a metagame table's (metagame.Matchups: every
deal in both seats), only with fewer games, since a surrogate learns from many noisy pairs
better than from a few exact ones. Decks can be held out (the top elites a metagame table uses),
so the surrogate can be judged on that table.
"""
import json
import random
import time
from dataclasses import dataclass
from pathlib import Path

from src.cards.schema import CardSet
from src.deck_search.map_elites import Deck, deck_of
from src.deck_search.metagame import Matchups, top_elites
from src.game.decks import random_deck


@dataclass
class MatchupData:
    cards: str  # the card set's path, relative to PythonServer
    agent: str
    games: int  # games a pair
    decks: list[Deck]
    pairs: list[tuple[int, int, float]]  # (deck a, deck b, a's win rate)

    def to_json(self) -> dict:
        return {"cards": self.cards, "agent": self.agent, "games": self.games,
                "decks": [list(d) for d in self.decks], "pairs": [list(p) for p in self.pairs]}

    @classmethod
    def from_json(cls, d: dict) -> "MatchupData":
        return cls(d["cards"], d["agent"], d["games"], [tuple(x) for x in d["decks"]],
                   [(int(a), int(b), float(w)) for a, b, w in d["pairs"]])

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_json()))

    @classmethod
    def load(cls, path: Path) -> "MatchupData":
        return cls.from_json(json.loads(Path(path).read_text()))


def from_table(saved: dict) -> MatchupData:
    """A saved metagame table (scripts.metagame) as matchup data: every pair once."""
    decks = [tuple(d) for d in saved["decks"]]
    pairs = [(i, j, float(saved["table"][i][j])) for i in range(len(decks)) for j in range(i + 1, len(decks))
             if decks[i] != decks[j]]
    return MatchupData(saved["cards"], saved["agent"], saved["games"], decks, pairs)


def deck_pool(archive: dict, history: list[dict] | None, card_set: CardSet, random_decks: int = 0,
              hold_out: int = 0, seed: int = 0) -> tuple[list[Deck], list[Deck]]:
    """The decks to draw pairs from (every distinct deck of the history, or the archive's elites,
    plus `random_decks` random ones) and the held-out decks: the `hold_out` fittest elites of each
    class, the decks a metagame table plays."""
    held = {tuple(e["deck"]) for e in top_elites(archive, hold_out)} if hold_out else set()
    source = [tuple(e["deck"]) for e in (history if history is not None else archive["elites"])]
    rng = random.Random(seed)
    source += [deck_of(random_deck(card_set, rng)) for _ in range(random_decks)]
    pool = sorted({d for d in source if d not in held})
    return pool, sorted(held)


def sample_pairs(pool: list[Deck], count: int, seed: int = 0) -> list[tuple[Deck, Deck]]:
    """`count` distinct unordered pairs of different decks, uniformly."""
    rng = random.Random(seed)
    seen, out = set(), []
    limit = len(pool) * (len(pool) - 1) // 2
    while len(out) < min(count, limit):
        i, j = sorted(rng.sample(range(len(pool)), 2))
        if (i, j) not in seen:
            seen.add((i, j))
            out.append((pool[i], pool[j]))
    return out


def play_pairs(card_set: CardSet, cards: str, pairs: list[tuple[Deck, Deck]], agent: str = "heuristic",
               games: int = 8, workers: int = 8, seed: int = 0, chunk: int = 2000, log=print) -> MatchupData:
    """Plays every pair `games` times (each deal in both seats) with `agent` on both sides."""
    decks = sorted({d for p in pairs for d in p})
    index = {d: i for i, d in enumerate(decks)}
    out = MatchupData(cards, agent, games, decks, [])
    start = time.time()
    with Matchups(card_set, agent, games, workers, seed) as m:
        for k in range(0, len(pairs), chunk):
            part = pairs[k:k + chunk]
            out.pairs += [(index[a], index[b], r) for (a, b), r in zip(part, m._play(part))]
            if log:
                done = k + len(part)
                log(f"  {done:,} pairs, {done * games:,} games in {time.time() - start:.0f} s")
    return out
