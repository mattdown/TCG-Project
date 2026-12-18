"""Pricing a set with the cost model in small steps, with fresh games between them: a trust region.

A cost model trained on games at one set of prices can't be trusted far from them. `set_2000_p3m`
was priced in one go by a model that had seen its actions only at 1 to 3 mana, and moved some up
to 7 on no evidence at that price (Murk Whim, results.md 2026-12-14). So, as PPO bounds a policy
update by what the last rollouts can vouch for:

1. an ensemble of cost models, each fine-tuned on a resampled copy of every game so far, reads
   each card's surplus (in mana for actions, stat points for units);
2. each card moves by the members' mean surplus less `z` times their spread, so a card the games
   say little about (rarely played, or far from its prices so far) moves little or not at all,
   and by at most `max_mana` or `max_points` a step (`damping` under 1 scales the move first, so
   fewer cards move at once: the games lag the prices by a step, and when many cards move the
   same way together a bounded step still overshoots);
3. fresh games are played at the new prices, the members are judged on them before training (how
   well did they predict play at prices they hadn't seen?) and fine-tuned on them; repeat.

All games are kept: the network reads a card's cost and stats, so games at different prices are
one dataset, and their spread is what pins down what a mana is worth.
"""
import copy
from dataclasses import dataclass, replace

import numpy as np
import torch

from src.cards.cost_model import (CostModel, Games, TrainConfig, changes_between, metrics, move_card,
                                  point_value, stat_values, train)
from src.cards.schema import CardSet
from src.cards.vanilla import vanilla_floor, vanilla_floors


@dataclass
class StepConfig:
    members: int = 4  # cost models in the ensemble
    z: float = 1.0  # a move shrinks by z × the members' spread
    max_mana: int = 1  # most an action's cost moves in a step
    max_points: int = 2  # most a unit's stats move in a step
    damping: float = 1.0  # the agreed move is scaled by this before rounding: under 1, only clear cases move
    epochs: int = 12
    lr: float = 3e-4
    patience: int = 3
    curve: bool = False  # members also value each deck's mana curve (cost_model.CostModel)


def resample(g: Games, rng: np.random.Generator) -> Games:
    """A bootstrap copy: as many pairs, drawn with replacement."""
    return g.subset(rng.integers(0, len(g), len(g)))


def fine_tune(members: list[CostModel], data: list[Games], cfg: StepConfig, seed: int, log=None) -> list[CostModel]:
    """Each member trained further on its own bootstrap copy of `data` (different copies and seeds
    are what make the members disagree where the games are thin)."""
    out = []
    for i, m in enumerate(members):
        rng = np.random.default_rng(seed * 1000 + i)
        model = copy.deepcopy(m)
        train(model, [resample(g, rng) for g in data],
              TrainConfig(epochs=cfg.epochs, lr=cfg.lr, patience=cfg.patience, seed=seed * 1000 + i), log=log)
        out.append(model)
    return out


def pretrain(count: int, data: list[Games], seed: int, log=None, curve: bool = False) -> list[CostModel]:
    """`count` members trained from scratch, each from its own random start on its own bootstrap
    copy of `data`: members that share a start disagree too little to show where evidence is thin."""
    out = []
    for i in range(count):
        rng = np.random.default_rng(seed * 1000 + i)
        torch.manual_seed(seed * 1000 + i)
        model = CostModel(curve=curve)
        train(model, [resample(g, rng) for g in data], TrainConfig(seed=seed * 1000 + i), log=log)
        out.append(model)
    return out


def ensemble_surplus(members: list[CostModel], card_set: CardSet, tax: int) -> tuple[np.ndarray, np.ndarray, float]:
    """Each card's surplus by every member, in its own unit (mana for actions, stat points for
    units): the members' mean, their spread, and the stat points a mana is worth (their mean)."""
    cards = list(card_set.cards)
    is_action = np.array([c.type == "action" for c in cards])
    taxes = np.array([tax if not c.aspects else 0 for c in cards])
    rows, manas = [], []
    for m in members:
        stats = stat_values(m, card_set)
        point = point_value(stats)
        mana = max(0.5, -stats["cost"] / point)
        v = m.values(cards)
        points = (v - v.mean()) / point + taxes
        rows.append(np.where(is_action, points / mana, points))
        manas.append(mana)
    rows = np.array(rows)
    return rows.mean(0), rows.std(0), float(np.mean(manas))


def shrink(mean: np.ndarray, spread: np.ndarray, z: float) -> np.ndarray:
    """The mean less z × the spread, towards zero (never past it): the move the members agree on."""
    return np.sign(mean) * np.maximum(0.0, np.abs(mean) - z * spread)


def step_prices(members: list[CostModel], card_set: CardSet, cfg: StepConfig, name: str,
                tax: int | None = None) -> tuple[CardSet, list, dict]:
    """One step: the set with each card moved by the surplus its members agree on, the changes, and
    a summary (mean and spread of the surplus before the move)."""
    from src.cards.classes import NEUTRAL_TAX
    tax = NEUTRAL_TAX if tax is None else tax
    mean, spread, mana = ensemble_surplus(members, card_set, tax)
    moves = cfg.damping * shrink(mean, spread, cfg.z)
    cards = vanilla_floors([move_card(c, s, mana, cfg.max_points, cfg.max_mana) for c, s in zip(card_set.cards, moves)], tax,
                          card_set.notes.get("card_fixes", {}))
    changes = changes_between({c.id: c for c in card_set.cards}, cards)
    is_action = np.array([c.type == "action" for c in card_set.cards])
    summary = {"mana_in_points": round(mana, 3), "changed": len(changes),
               "actions": {"mean_abs_surplus": round(float(np.abs(mean[is_action]).mean()), 3),
                           "mean_spread": round(float(spread[is_action].mean()), 3)},
               "units": {"mean_abs_surplus": round(float(np.abs(mean[~is_action]).mean()), 3),
                         "mean_spread": round(float(spread[~is_action].mean()), 3)},
               "surplus": {c.id: [round(float(m), 2), round(float(s), 2)] for c, m, s in zip(card_set.cards, mean, spread)}}
    notes = card_set.notes | {"priced_by": "cost model in steps", "priced_from": card_set.name}
    return CardSet(name, cards, notes), changes, summary


def ensemble_metrics(members: list[CostModel], g: Games) -> dict:
    """How well the members, before seeing `g`, predicted it: their mean explained share and Brier."""
    ms = [metrics(m, g) for m in members]
    return {"brier": round(float(np.mean([m["brier"] for m in ms])), 4),
            "explained": round(float(np.mean([m["explained"] for m in ms])), 3)}


def strip_abilities(members: list[CostModel], card_set: CardSet, ids: set[str], name: str,
                    tax: int | None = None) -> tuple[CardSet, list]:
    """The set with these units' abilities removed and each priced as the plain unit it now is: at
    its own cost, the stat total (in its shape, with its keywords) whose surplus the members put
    nearest zero. No trust region: the members have seen hundreds of plain units, so a plain body
    is what they price best, and a capped step would leave a card stripped of a pricey ability far
    below the line. The cost stays, so a stripped 1-drop becomes a plain 1-drop, which gives the
    games plain bodies at every cost. Returns the set and the changes (cost and stats)."""
    from src.cards.classes import NEUTRAL_TAX
    from src.cards.reprice import fit
    from src.cards.vanilla import MAX_STATS, MIN_STATS_VALUE

    tax = NEUTRAL_TAX if tax is None else tax
    cards = [replace(c, abilities=()) if c.id in ids else c for c in card_set.cards]
    current = CardSet(name, cards, card_set.notes)
    totals = list(range(MIN_STATS_VALUE, sum(MAX_STATS.values()) + 1))
    scales = []
    for m in members:
        point = point_value(stat_values(m, current))
        scales.append((m, float(m.values(cards).mean()), point))
    out = []
    for c in cards:
        if c.id not in ids:
            out.append(c)
            continue
        options = []
        for t in totals:
            cost, power, health = fit(c, c.cost, t)
            if cost == c.cost and power <= MAX_STATS["power"] and health <= MAX_STATS["health"]:
                options.append(replace(c, power=power, health=health))
        surplus = np.mean([(m.values(options) - mean) / point for m, mean, point in scales], axis=0)
        surplus += 0 if c.aspects else tax
        out.append(options[int(np.argmin(np.abs(surplus)))])
    out = [vanilla_floor(c, tax) if c.id in ids else c for c in out]
    changes = changes_between({c.id: c for c in card_set.cards}, out)
    notes = card_set.notes | {"stripped": sorted(set(card_set.notes.get("stripped", [])) | ids),
                              "stripped_from": card_set.name}
    return CardSet(name, out, notes), changes
