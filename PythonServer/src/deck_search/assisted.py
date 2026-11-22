"""Surrogate-assisted MAP-Elites (after Zhang et al. 2022, DSA-ME; docs/stage-2-research-plan.md 4D).

Before each batch of real games, a short MAP-Elites runs on the deck surrogate alone: it starts
from the real archive's elites, mutates them for a few generations and keeps an inner archive by
the surrogate's predicted fitness and style measures (its profile head). The batch then plays the
inner archive's new decks that the surrogate rates furthest above the real elite of their cell
(an empty cell first), plus a share of plain mutations, which keep exploring where the surrogate
is wrong and measure its error on unbiased samples. Only real games decide the archive, so a
deck that fools the surrogate costs one evaluation and no more. The surrogate is fine-tuned on
the run's own results after the initial decks and then every `retrain_every` real evaluations,
so it learns this field.

The profile head, not the matchup head, does the screening: one graph per deck instead of one
per field deck, about 40× faster (1,800 decks a second for the GNN against 31 real evaluations
a second for the heuristic agent on 8 workers).
"""
import math
import random
import time
from dataclasses import dataclass

import numpy as np

from src.deck_search.map_elites import STYLE_MEASURES, Deck, Evaluation
from src.deck_search.surrogate import Profile, Surrogate, fine_tune_profiles
from src.graph.deck_graph import DeckEncoder


@dataclass
class AssistConfig:
    generations: int = 10  # inner generations on the surrogate before each real batch
    children: int = 256  # inner children per generation
    explore: float = 0.25  # share of each real batch that's plain mutations of real elites
    retrain_every: int = 1000  # real evaluations between fine-tunes (0: never)
    epochs: int = 3
    lr: float = 3e-4


@dataclass
class _Entry:
    e: Evaluation  # predicted fitness and measures
    root: int  # the real elite it descends from (history index)
    swaps: int  # cards swapped since that elite


class SurrogateProposer:
    """Picks each batch's decks for map_elites(proposer=...)."""

    def __init__(self, surrogate: Surrogate, encoder: DeckEncoder, cfg: AssistConfig = AssistConfig()):
        self.surrogate, self.encoder, self.cfg = surrogate, encoder, cfg
        self.cache: dict[Deck, Evaluation] = {}
        self.seen: set[Deck] = set()  # decks already played (never proposed again)
        self.synced = 0
        self.trained_at = 0
        self.recent: list[tuple[Evaluation, bool]] = []  # since the last report: (evaluation, the surrogate's pick)
        self.seconds = {"screen": 0.0, "train": 0.0}

    def predict(self, decks: list[Deck]) -> list[Evaluation]:
        todo = list({d for d in decks if d not in self.cache})
        if todo:
            rows = self.surrogate.profiles(self.encoder, todo)
            for d, r in zip(todo, rows):
                self.cache[d] = Evaluation(d, float(r[0]), dict(zip(STYLE_MEASURES, map(float, r[1:]))),
                                           predicted=float(r[0]))
        return [self.cache[d] for d in decks]

    def propose(self, archive: dict, history: list[Evaluation], key, n: int, mutate, rng: random.Random):
        """n (deck, parent, swaps, predicted fitness) to play for real."""
        if self.cfg.retrain_every and not self.trained_at:  # first learn this field from the initial decks
            self.fine_tune(history)
        start = time.perf_counter()
        self.seen.update(e.deck for e in history[self.synced:])
        self.synced = len(history)
        inner: dict[tuple, _Entry] = {}

        def insert(entry: _Entry):
            c = key(entry.e)
            if c not in inner or entry.e.fitness > inner[c].e.fitness:
                inner[c] = entry

        roots = sorted(archive.values())
        for i, e in zip(roots, self.predict([history[i].deck for i in roots])):
            insert(_Entry(e, i, 0))
        for _ in range(self.cfg.generations):
            entries = list(inner.values())
            parents = [rng.choice(entries) for _ in range(self.cfg.children)]
            kids = [mutate(p.e.deck) for p in parents]
            for p, (d, k), e in zip(parents, kids, self.predict([d for d, _ in kids])):
                if d not in self.seen:
                    insert(_Entry(e, p.root, p.swaps + k))

        def gain(entry: _Entry) -> float:
            c = key(entry.e)
            return entry.e.fitness - history[archive[c]].fitness if c in archive else math.inf

        candidates = sorted((x for x in inner.values() if x.e.deck not in self.seen), key=gain, reverse=True)
        picked = candidates[:n - round(n * self.cfg.explore)]
        out = [(x.e.deck, x.root, x.swaps, round(x.e.fitness, 3)) for x in picked]
        explore, chosen = [], {x[0] for x in out}
        for _ in range(100 * n):
            if len(out) + len(explore) >= n:
                break
            p = rng.choice(roots)
            d, k = mutate(history[p].deck)
            if d not in self.seen and d not in chosen:
                explore.append((d, p, k))
                chosen.add(d)
        out += [(d, p, k, round(e.fitness, 3)) for (d, p, k), e in zip(explore, self.predict([d for d, _, _ in explore]))]
        self.n_picked = len(picked)
        self.seconds["screen"] += time.perf_counter() - start
        return out

    def observe(self, history: list[Evaluation], before: int):
        """Told each batch's real results: remembers them, and fine-tunes every retrain_every."""
        new = history[before:]
        self.seen.update(e.deck for e in new)
        self.recent += [(e, i < self.n_picked) for i, e in enumerate(new)]
        if self.cfg.retrain_every and len(history) - self.trained_at >= self.cfg.retrain_every:
            self.fine_tune(history)

    def fine_tune(self, history: list[Evaluation]):
        """On every real evaluation so far (this search's field)."""
        start = time.perf_counter()
        profiles = [Profile(self.encoder, e.deck, np.array([e.fitness, *(e.measures[m] for m in STYLE_MEASURES)]))
                    for e in history]
        fine_tune_profiles(self.surrogate, profiles, self.cfg.epochs, self.cfg.lr, seed=len(history))
        self.cache.clear()
        self.trained_at = len(history)
        self.seconds["train"] += time.perf_counter() - start

    def report(self) -> str:
        """How well the surrogate predicted the real fitness since the last report, for its picks
        and for the plain mutations, and the time it took."""
        parts = []
        for name, group in (("picked", [e for e, pick in self.recent if pick]),
                            ("plain", [e for e, pick in self.recent if not pick])):
            if len(group) > 2:
                y, f = np.array([e.predicted for e in group]), np.array([e.fitness for e in group])
                parts.append(f"{name} real {f.mean():+.2f} (predicted {y.mean():+.2f}, r {np.corrcoef(y, f)[0, 1]:.2f})")
        self.recent = []
        return ", ".join(parts) + f" | screen {self.seconds['screen']:.0f} s, train {self.seconds['train']:.0f} s"
