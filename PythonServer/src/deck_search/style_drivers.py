"""Which generator choices move a deck's play style: a map from play-style space back to the
generator (docs/stage-2-research-plan.md, I).

Every elite of a deck search has its play-style measures, and every card in it its derivation
trace. A deck's features are the share of its cards that made each generator choice (an effect, a
trigger, a keyword, ...) plus its mean cost and stats; a ridge regression from them to each style
measure says which choices push a deck towards that style. That is three things at once:
- a test of the measures: one the cards' choices barely explain (low cross-validated R² beyond the
  class alone) is measuring the agent or the luck of the deals, not the cards;
- a check of the hand-written style tilt (classes.OFFSETS): its signatures should drive their style;
- directions for the generator: a class whose own style is weak can be tilted towards the choices
  that drive it.
It's a correlation over decks the search picked to win, not an experiment: read it as a lead.
"""
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from src.cards import classes as cls
from src.cards.schema import CardSet
from src.cards.trace import flatten
from src.deck_search.map_elites import Evaluator, field_decks
from src.game.decks import deck_class

# The choices that say what a card does (not its numbers, name or job).
LABELS = ("Card type", "Ability kind", "Effect", "Target", "Trigger", "Keyword", "Static kind", "While",
          "Step pattern", "Scale with a count instead?", "Add a condition?", "Condition", "Count what",
          "Buff", "Restriction", "Lord of", "Stat", "Archetype", "How many", "Cost to pay",
          "Equal to this unit's stat?")
NUMERIC = ("mean cost", "mean power", "mean health")
MIN_DECKS = 20  # a choice in fewer decks than this is left out: too few to read


@dataclass
class Elite:
    deck: tuple[str, ...]
    measures: dict[str, float]
    fitness: float
    aspect: str | None


def load_elites(paths: list[Path], card_set: CardSet) -> list[Elite]:
    """The elites of saved searches (`round_NN.map.json`), one per distinct deck (the fittest)."""
    best: dict[tuple, Elite] = {}
    for path in paths:
        for e in json.loads(Path(path).read_text())["elites"]:
            deck = tuple(sorted(e["deck"]))
            if deck in best and best[deck].fitness >= e["fitness"]:
                continue
            best[deck] = Elite(deck, e["measures"], e["fitness"], deck_class([card_set[i] for i in deck]))
    return list(best.values())


def card_choices(traces: dict) -> dict[str, set[str]]:
    """Each card's choices, as "label=value"."""
    return {cid: {f"{label}={chosen}" for label, chosen in flatten(t) if label in LABELS}
            for cid, t in traces.items()}


def features(elites: list[Elite], card_set: CardSet, choices: dict[str, set[str]]) -> tuple[np.ndarray, list[str]]:
    """Each deck's share of cards with each choice, then its mean cost and stats."""
    counts = [Counter(c for i in e.deck for c in choices.get(i, ())) for e in elites]
    seen = Counter(k for c in counts for k in c)
    names = sorted(k for k, n in seen.items() if n >= MIN_DECKS)
    x = np.array([[c[k] / len(e.deck) for k in names] for c, e in zip(counts, elites)])
    units = lambda e: [card_set[i] for i in e.deck if card_set[i].type == "unit"] or [card_set[e.deck[0]]]
    numeric = np.array([[np.mean([card_set[i].cost for i in e.deck]), np.mean([c.power for c in units(e)]),
                         np.mean([c.health for c in units(e)])] for e in elites])
    return np.hstack([x, numeric]), names + list(NUMERIC)


def class_columns(elites: list[Elite]) -> np.ndarray:
    return np.array([[e.aspect == a for a in sorted(cls.CLASSES)] for e in elites], dtype=float)


def ridge(x: np.ndarray, y: np.ndarray, alpha: float) -> np.ndarray:
    """Weights (bias last) on standardised columns."""
    xb = np.hstack([x, np.ones((len(x), 1))])
    reg = alpha * np.eye(xb.shape[1])
    reg[-1, -1] = 0
    return np.linalg.solve(xb.T @ xb + reg, xb.T @ y)


def cv_r2(x: np.ndarray, y: np.ndarray, alpha: float, folds: int = 5, seed: int = 0) -> float:
    """Cross-validated R²: how much of the measure held-out decks' features explain."""
    order = np.random.default_rng(seed).permutation(len(y))
    pred = np.empty_like(y)
    for k in range(folds):
        test = order[k::folds]
        train = np.setdiff1d(order, test)
        mu, sd = x[train].mean(0), x[train].std(0) + 1e-9
        w = ridge((x[train] - mu) / sd, y[train], alpha)
        pred[test] = np.hstack([(x[test] - mu) / sd, np.ones((len(test), 1))]) @ w
    return float(1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum())


def drivers(elites: list[Elite], card_set: CardSet, traces: dict, alpha: float = 30.0) -> dict:
    """For each style measure: R² from the class alone and with the cards' choices, and each
    choice's standardised weight (a standard deviation more of it, in the measure's standard
    deviations, other things equal)."""
    x, names = features(elites, card_set, card_choices(traces))
    c = class_columns(elites)
    full = np.hstack([x, c])
    mu, sd = full.mean(0), full.std(0) + 1e-9
    out = {}
    for style in cls.STYLES:
        y = np.array([e.measures[style] for e in elites], dtype=float)
        y = (y - y.mean()) / (y.std() + 1e-9)
        w = ridge((full - mu) / sd, y, alpha)[:len(names)]
        out[style] = {"r2_class": cv_r2(c, y, alpha), "r2_cards": cv_r2(full, y, alpha),
                      "weights": dict(sorted(zip(names, w.round(4).tolist()), key=lambda kv: -kv[1]))}
    return out


def offsets_check(result: dict) -> dict:
    """For each style, the weight on its measure of each signature choice of classes.OFFSETS (None:
    too rare in the decks to read)."""
    out = {}
    for style in cls.STYLES:
        weights = result[style]["weights"]
        out[style] = {f"{label}={option}": weights.get(f"{label}={option}")
                      for label, options in cls.OFFSETS[style].items() if label != "Starting cost"
                      for option, factor in options.items() if factor >= cls.SIGNATURE}
    return out


def style_strength(elites: list[Elite], top: float = 1.0) -> dict:
    """For each class and style: its elites strongly in that style (measure at least `top` standard
    deviations above the mean over all elites), how many, and the best one's fitness, beside the
    class's best overall. A class's own style with no strong deck is a gap to steer towards."""
    stats = {s: (np.mean([e.measures[s] for e in elites]), np.std([e.measures[s] for e in elites]) + 1e-9)
             for s in cls.STYLES}
    out = {}
    for aspect, own in sorted(cls.CLASSES.items()):
        mine = [e for e in elites if e.aspect == aspect]
        if not mine:
            continue
        row = {"best": max(e.fitness for e in mine), "own": list(own)}
        for s in cls.STYLES:
            strong = [e for e in mine if (e.measures[s] - stats[s][0]) / stats[s][1] >= top]
            row[s] = {"decks": len(strong), "best": max((e.fitness for e in strong), default=None)}
        out[aspect] = row
    return out


def replay(elites: list[Elite], card_set: CardSet, agent: str, workers: int, opponents: int = 10,
           seed: int = 0) -> list[Elite]:
    """The same decks played again against a field of random decks, with today's measures (a map's
    saved measures are those of its MEASURES_VERSION)."""
    with Evaluator(card_set, field_decks(card_set, opponents, seed), agent, workers, seed) as evaluate:
        out = evaluate([e.deck for e in elites])
    return [Elite(e.deck, m, f, e.aspect) for e, (f, m, _) in zip(elites, out)]


def correlations(elites: list[Elite]) -> dict[str, dict[str, float]]:
    """Each pair of style measures' correlation over the decks: neighbours on the ring may go
    together, opposite styles shouldn't."""
    m = np.corrcoef(np.array([[e.measures[s] for s in cls.STYLES] for e in elites]).T)
    return {a: {b: round(float(m[i, j]), 3) for j, b in enumerate(cls.STYLES)} for i, a in enumerate(cls.STYLES)}
