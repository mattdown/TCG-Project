"""The learned cost model (docs/roadmap.md step 4, technical-plan section 10): what each card is
worth, learned from games, so new sets can start near balance.

Each card gets a value v from its own stats and ability graph (src/model/card_value.py), and a
matchup is the sum of its cards: deck A beats deck B with probability σ(Σ_A v − Σ_B v), a
Bradley–Terry model whose players are cards. It learns from the deck surrogate's matchup data
(src/deck_search/matchup_data.py), so the values are those of cards in the decks a search visits,
under the agent that played them. The network never sees a card ID, so it prices cards it has
never seen, and the same card costs the same in every class (stage-2 plan, 4G): what a class's
pool adds to a card is deck context, the price loop's job.

Values are logits, identified up to a constant (both decks have the same number of cards). They
are read through the cards themselves: the value of +1 power or +1 health comes from the card
with one more point, and a card's **surplus** is how far it sits above the set's average card, in
stat points. Fair means every card is as good a pick as any other, so the average card is the
zero. The check that this means something: for vanilla units, the stats at which a card of each
cost is worth the average card should come out near the generator's rule, 2 × cost + 1, without
the model being told it.

With `curve=True` a deck also gets a value for its mana curve (card_value.CurveNet), added to its
cards' sum: one or two dear finishers can win while many lose, which no sum of card values can
say (results.md, 2026-12-14). A card's price then includes what its cost does to a deck's curve:
the curve term's change when a card of that cost replaces an average card, averaged over the
decks in the games it learned from (`marginal`). `values` is that priced value; `card_values` the
card's own.
"""
import math
import random
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from src.cards.abilities import harmless
from src.cards.costing import price_group
from src.cards.schema import Card, CardSet, load_card_set
from src.deck_search.matchup_data import MatchupData
from src.graph.abilities import card_ability_graph
from src.model.card_value import CURVE_BINS, CardValueNet, CurveNet, card_batch, deck_curve
from src.paths import ROOT


class CostModel:
    """The network, with helpers to value cards."""

    def __init__(self, net: CardValueNet | None = None, curve: CurveNet | bool | None = None):
        self.net = net or CardValueNet()
        self.curve = CurveNet() if curve is True else (curve or None)
        self.marginal = np.zeros(CURVE_BINS, dtype=np.float32)  # what a card of each cost adds to a deck's curve

    def parameters(self):
        return [*self.net.parameters(), *(self.curve.parameters() if self.curve else [])]

    def card_values(self, cards: list[Card], graphs=None) -> np.ndarray:
        self.net.eval()
        with torch.no_grad():
            return self.net(card_batch(cards, graphs)).numpy()

    def values(self, cards: list[Card], graphs=None) -> np.ndarray:
        """Each card's value with what its cost adds to a deck's curve: what pricing reads. A unit
        whose ability can only help (abilities.harmless) is worth at least the same unit without
        it: games can make such an ability look like a loss (cards seen only in losing decks, or a
        plain body the model has never seen at that cost), but it can't be one."""
        v = self.card_values(cards, graphs)
        floor = [i for i, c in enumerate(cards) if c.type == "unit" and c.abilities and all(map(harmless, c.abilities))]
        if floor:
            bare = self.card_values([replace(cards[i], abilities=()) for i in floor])
            v[floor] = np.maximum(v[floor], bare)
        return v + self.marginal[np.clip([c.cost for c in cards], 0, CURVE_BINS - 1)] if self.curve else v

    def curve_values(self, curves: torch.Tensor) -> torch.Tensor:
        if self.curve is None:
            return torch.zeros(curves.shape[:-1])
        self.curve.eval()
        with torch.no_grad():
            return self.curve(curves)

    def set_marginal(self, data: list["Games"]):
        """The curve term's change when one card of each cost replaces an average card, averaged
        over every deck in `data` (as often as it played)."""
        if self.curve is None:
            return
        ref = torch.cat([g.curve.reshape(-1, CURVE_BINS) for g in data if g.curve is not None])
        if not len(ref):
            return
        base = self.curve_values(ref)
        swaps = ref[:, None, :] * (1 - 1 / 30) + torch.eye(CURVE_BINS)[None] / 30  # [decks, cost, bins]
        self.marginal = (self.curve_values(swaps) - base[:, None]).mean(0).numpy()

    def save(self, path: Path, extra: dict | None = None):
        path.parent.mkdir(parents=True, exist_ok=True)
        curve = {"curve_hparams": self.curve.hparams, "curve_state": self.curve.state_dict(),
                 "marginal": self.marginal.tolist()} if self.curve else {}
        torch.save({"hparams": self.net.hparams, "state": self.net.state_dict(), **curve, **(extra or {})}, path)

    @classmethod
    def load(cls, path: Path) -> "CostModel":
        saved = torch.load(path, weights_only=False)
        net = CardValueNet(**saved["hparams"])
        net.load_state_dict(saved["state"])
        model = cls(net)
        if "curve_state" in saved:
            model.curve = CurveNet(**saved["curve_hparams"])
            model.curve.load_state_dict(saved["curve_state"])
            model.marginal = np.array(saved["marginal"], dtype=np.float32)
        return model


@dataclass
class Games:
    """Matchup data as card counts: each pair's cards (indices into `cards`) and how many copies
    deck A has minus deck B, so a pair's logit is coef · v[idx]."""
    name: str
    cards: list[Card]
    idx: torch.Tensor  # [pairs, K] card indices, padded with 0
    coef: torch.Tensor  # [pairs, K] copies in A − copies in B (0 for padding)
    win: torch.Tensor  # [pairs] A's win rate
    games: torch.Tensor  # [pairs]
    curve: torch.Tensor | None = None  # [pairs, 2, CURVE_BINS] deck A's and B's mana curves

    def __len__(self):
        return len(self.win)

    def subset(self, rows) -> "Games":
        rows = torch.as_tensor(rows, dtype=torch.long)
        return Games(self.name, self.cards, self.idx[rows], self.coef[rows], self.win[rows], self.games[rows],
                     None if self.curve is None else self.curve[rows])


def games_of(data: MatchupData, name: str = "", card_set: CardSet | None = None) -> Games:
    card_set = card_set or load_card_set(ROOT / data.cards)
    index = {c.id: i for i, c in enumerate(card_set.cards)}
    rows = []
    for a, b, _ in data.pairs:
        diff = Counter(index[i] for i in data.decks[a])
        diff.subtract(Counter(index[i] for i in data.decks[b]))
        rows.append([(i, n) for i, n in diff.items() if n])
    k = max(1, max(map(len, rows)))
    idx, coef = np.zeros((len(rows), k), dtype=np.int64), np.zeros((len(rows), k), dtype=np.float32)
    for r, row in enumerate(rows):
        if row:
            idx[r, :len(row)], coef[r, :len(row)] = zip(*row)
    cost = {c.id: c.cost for c in card_set.cards}
    curves = np.stack([deck_curve([cost[i] for i in d]) for d in data.decks])
    pair_curves = np.stack([curves[[a, b]] for a, b, _ in data.pairs]) if data.pairs else np.zeros((0, 2, CURVE_BINS))
    return Games(name or Path(data.cards).stem, list(card_set.cards), torch.from_numpy(idx), torch.from_numpy(coef),
                 torch.tensor([w for _, _, w in data.pairs], dtype=torch.float32),
                 torch.full((len(rows),), float(data.games)), torch.from_numpy(pair_curves.astype(np.float32)))


def logits(values: torch.Tensor, g: Games, curve_values: torch.Tensor | None = None) -> torch.Tensor:
    """A's logit of beating B: its cards' values less B's, plus (with `curve_values`, [pairs, 2])
    its curve's value less B's."""
    out = (g.coef * values[g.idx]).sum(-1)
    return out if curve_values is None else out + curve_values[:, 0] - curve_values[:, 1]


def metrics(model: CostModel, g: Games) -> dict:
    """As the deck surrogate's (surrogate.pair_metrics): Brier score, always-50%, the noise floor
    and the share of the room between them the model closes."""
    curve = model.curve_values(g.curve) if model.curve is not None and g.curve is not None else None
    p = torch.sigmoid(logits(torch.from_numpy(model.card_values(g.cards)), g, curve)).numpy()
    w, n = g.win.numpy(), g.games.numpy()
    brier, constant = float(np.mean((p - w) ** 2)), float(np.mean((0.5 - w) ** 2))
    floor = float(np.mean(w * (1 - w) / np.maximum(n - 1, 1)))
    return {"pairs": len(g), "brier": round(brier, 4), "brier_50": round(constant, 4), "noise_floor": round(floor, 4),
            "explained": round((constant - brier) / max(1e-9, constant - floor), 3),
            "correlation": round(float(np.corrcoef(p, w)[0, 1]), 3)}


@dataclass
class TrainConfig:
    epochs: int = 40
    batch: int = 4096
    lr: float = 1e-3
    weight_decay: float = 1e-4
    val_share: float = 0.1
    patience: int = 5
    seed: int = 0


def split(g: Games, share: float, seed: int) -> tuple[Games, Games]:
    rows = list(range(len(g)))
    random.Random(seed).shuffle(rows)
    k = int(len(rows) * share)
    return g.subset(rows[k:]), g.subset(rows[:k])


def train(model: CostModel, data: list[Games], cfg: TrainConfig = TrainConfig(), log=print) -> dict:
    """Trains on every dataset (one card set's batch of cards per step), keeping the epoch with the
    best validation Brier score over all of them."""
    torch.manual_seed(cfg.seed)
    parts = [split(g, cfg.val_share, cfg.seed) for g in data]
    batches = {id(g.cards): card_batch(g.cards) for g in data}
    net, curve_net = model.net, model.curve
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    rng = random.Random(cfg.seed)
    best, best_state, stale, history = math.inf, None, 0, []
    for epoch in range(1, cfg.epochs + 1):
        start = time.time()
        net.train()
        if curve_net is not None:
            curve_net.train()
        steps = [(t, rows) for t, (tr, _) in enumerate(parts)
                 for rows in torch.randperm(len(tr)).split(cfg.batch)]
        rng.shuffle(steps)
        total = 0.0
        for t, rows in steps:
            g = parts[t][0].subset(rows)
            values = net(batches[id(g.cards)])
            curve = curve_net(g.curve) if curve_net is not None and g.curve is not None else None
            loss = (F.binary_cross_entropy_with_logits(logits(values, g, curve), g.win, reduction="none") * g.games).sum() / g.games.sum()
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            total += loss.item()
        val = {tr.name: metrics(model, va) for tr, va in parts if len(va)}
        brier = float(np.mean([m["brier"] for m in val.values()]))
        history.append({"epoch": epoch, "loss": round(total / len(steps), 4), "val": val})
        if log:
            log(f"  epoch {epoch:2} | loss {total / len(steps):.4f} | "
                + ", ".join(f"{k}: Brier {m['brier']:.4f} (50%: {m['brier_50']:.4f}, floor {m['noise_floor']:.4f}), "
                            f"explained {m['explained']:.0%}" for k, m in val.items())
                + f" | {time.time() - start:.0f} s")
        if brier < best:
            best, stale = brier, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
            best_curve = {k: v.clone() for k, v in curve_net.state_dict().items()} if curve_net is not None else None
        else:
            stale += 1
            if stale >= cfg.patience:
                break
    if best_state is not None:
        net.load_state_dict(best_state)
        if curve_net is not None:
            curve_net.load_state_dict(best_curve)
    model.set_marginal(data)
    return {"history": history, "best_val_brier": best}


# --- Jittered sets ----------------------------------------------------------------------------

def jitter(card_set: CardSet, seed: int, share: float = 0.5, name: str | None = None) -> CardSet:
    """A copy of the set with `share` of its cards nudged at random: a unit's stats by ±1 or ±2
    points (keeping at least 1/1), or a card's cost by ±1. In one set a card's stats and ability
    always come together; the same decks played on jittered copies tell the model what the stats
    and the mana are worth apart from the abilities. The nudges are recorded in the notes
    (`jitter`: id → [cost, power, health] change), never read by the model."""
    rng = random.Random(seed)
    cards, changes = [], {}
    for c in card_set.cards:
        cost, power, health = c.cost, c.power, c.health
        if rng.random() < share:
            if c.type == "unit" and rng.random() < 0.7:
                for _ in range(abs(d := rng.choice((-2, -1, 1, 2)))):
                    stat = rng.choice(("power", "health"))
                    floor = {"power": 0, "health": 1}
                    value = {"power": power, "health": health}
                    if d < 0 and value[stat] <= floor[stat]:
                        stat = "health" if stat == "power" else "power"
                    if d < 0 and value[stat] <= floor[stat]:
                        break
                    if stat == "power":
                        power += 1 if d > 0 else -1
                    else:
                        health += 1 if d > 0 else -1
            else:
                cost = min(10, max(1 if c.type == "action" else 0, c.cost + rng.choice((-1, 1))))
        try:
            new = replace(c, cost=cost, power=power, health=health)
        except ValueError:  # the nudge broke one of the card's own rules (a "when damaged" unit at 1 health)
            new = c
        if new != c:
            changes[c.id] = [new.cost - c.cost, new.power - c.power, new.health - c.health]
        cards.append(new)
    notes = {**card_set.notes, "jitter": changes, "jittered_from": card_set.name, "jitter_seed": seed}
    return CardSet(name or f"{card_set.name}_j{seed}", cards, notes)


# --- Reading the values -----------------------------------------------------------------------

def probe(cost: int, power: int, health: int) -> Card:
    """A vanilla neutral unit, for asking what stats are worth."""
    return Card(id="probe", name="Probe", type="unit", aspects=(), cost=cost, power=power, health=health)


def stat_values(model: CostModel, card_set: CardSet) -> dict:
    """What +1 power, +1 health and +1 cost change, in logits, on the set's own units (the mean
    over units, and by cost)."""
    units = [c for c in card_set.cards if c.type == "unit"]
    graphs = [card_ability_graph(c) for c in units]
    base = model.values(units, graphs)
    out, by_cost = {}, defaultdict(dict)
    for stat in ("power", "health", "cost"):
        moved = [replace(c, **{stat: getattr(c, stat) + 1}) for c in units]
        delta = model.values(moved, graphs) - base
        out[stat] = float(delta.mean())
        for cost in sorted({c.cost for c in units}):
            mask = np.array([c.cost == cost for c in units])
            by_cost[cost][stat] = float(delta[mask].mean())
    out["by_cost"] = dict(by_cost)
    return out


def point_value(stats: dict) -> float:
    """One stat point in logits: the mean of +1 power and +1 health."""
    return (stats["power"] + stats["health"]) / 2


def fair_line(model: CostModel, card_set: CardSet, max_stats: int = 24) -> dict:
    """For vanilla units of each cost, the stat total (split evenly) at which the card is worth the
    set's average card; and the least-squares line through them, to set against 2 × cost + 1."""
    mean = float(model.values(card_set.cards).mean())
    fair = {}
    for cost in range(1, 11):
        totals = list(range(2, max_stats + 1))
        v = model.values([probe(cost, s // 2, s - s // 2) for s in totals])
        above = np.flatnonzero(v >= mean)
        if not len(above) or above[0] == 0:
            continue
        k = above[0]  # interpolate between the last total below the mean and the first above
        fair[cost] = totals[k - 1] + (mean - v[k - 1]) / max(1e-9, v[k] - v[k - 1])
    costs = np.array(sorted(fair))
    slope, intercept = np.polyfit(costs, [fair[c] for c in costs], 1) if len(costs) > 1 else (math.nan, math.nan)
    return {"mean_value": mean, "fair_stats": {int(c): round(float(fair[c]), 2) for c in costs},
            "slope": round(float(slope), 2), "intercept": round(float(intercept), 2)}


def surpluses(model: CostModel, card_set: CardSet, stats: dict | None = None) -> list[dict]:
    """Every card's value above the set's average card, in stat points, most over-powered first."""
    stats = stats or stat_values(model, card_set)
    v = model.values(card_set.cards)
    points = (v - v.mean()) / point_value(stats)
    rows = [{"id": c.id, "name": c.name, "type": c.type, "cost": c.cost, "power": c.power, "health": c.health,
             "group": price_group(c.abilities[0], c.type) if c.abilities else f"{c.type}, vanilla",
             "surplus": round(float(p), 2)} for c, p in zip(card_set.cards, points)]
    return sorted(rows, key=lambda r: -r["surplus"])


def group_surplus(rows: list[dict]) -> dict[str, tuple[float, int]]:
    """Mean surplus per price group, and how many cards it has."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["group"]].append(r["surplus"])
    return {g: (round(float(np.mean(s)), 2), len(s)) for g, s in sorted(groups.items(), key=lambda x: -np.mean(x[1]))}


def price_set(model: CostModel, card_set: CardSet, passes: int = 3, max_points: int = 4, max_mana: int = 2,
              tax: int | None = None, name: str | None = None, only: set[str] | None = None) -> tuple[CardSet, list]:
    """The set with each card's stats (units) or cost (actions) moved towards zero surplus: every
    card as good a pick as the average one, by the model's values (roadmap, part 3: how near balance
    does a set priced this way start?). A unit moves by its surplus in stat points (keeping its shape,
    a mana more or less when the stats would leave their range), an action by its surplus in mana (the
    model's own mana value). Neutral cards aim `tax` points below zero (classes.NEUTRAL_TAX: a class
    card is a little better than a neutral one). Values move as the set does (the average card,
    what a mana is worth), so it takes a few passes; each moves a card at most `max_points` or
    `max_mana`, so one odd reading can't throw a card far. With `only`, just those card ids move (new
    cards in a priced set). Returns the set and every changed card."""
    from src.cards.classes import NEUTRAL_TAX

    tax = NEUTRAL_TAX if tax is None else tax
    start = {c.id: c for c in card_set.cards}
    cards = list(card_set.cards)
    for _ in range(passes):
        current = CardSet(card_set.name, cards, card_set.notes)
        stats = stat_values(model, current)
        point = point_value(stats)
        mana = max(0.5, -stats["cost"] / point)  # stat points a mana is worth
        v = model.values(cards)
        surplus = (v - v.mean()) / point + np.array([tax if not c.aspects else 0 for c in cards])
        moved = [c if only is not None and c.id not in only else
                 move_card(c, s / mana if c.type == "action" else s, mana, max_points, max_mana)
                 for c, s in zip(cards, surplus)]
        if moved == cards:
            break
        cards = moved
    from src.cards.vanilla import vanilla_floors
    fixed = card_set.notes.get("card_fixes", {})
    cards = vanilla_floors(cards, tax, fixed) if only is None else [vanilla_floors([c], tax, fixed)[0] if c.id in only else c for c in cards]
    changes = changes_between(start, cards)
    notes = card_set.notes | {"priced_by": "cost model", "priced_from": card_set.name}
    return CardSet(name or card_set.name, cards, notes), changes


def move_card(card: Card, surplus: float, mana: float, max_points: int, max_mana: int) -> Card:
    """The card moved towards zero surplus: an action's cost by `surplus` (in mana here), a unit's
    stats by `surplus` stat points, keeping its shape, a mana more or less when the stats would leave
    their range (`mana`: stat points a mana is worth). Each move is rounded and capped."""
    from src.cards.reprice import MAX_COST, MIN_ACTION_COST, fit
    from src.cards.vanilla import MAX_STATS, MIN_STATS_VALUE

    if card.type == "action":
        step = max(-max_mana, min(max_mana, round(surplus)))
        return replace(card, cost=min(max(card.cost + step, MIN_ACTION_COST), MAX_COST)) if step else card
    step = max(-max_points, min(max_points, round(surplus)))
    if not step:
        return card
    cost, total = card.cost, card.power + card.health - step
    while total < MIN_STATS_VALUE and cost < MAX_COST:
        cost, total = cost + 1, total + round(mana)
    while total > sum(MAX_STATS.values()) and cost > 1:
        cost, total = cost - 1, total - round(mana)
    cost, power, health = fit(card, cost, min(max(total, MIN_STATS_VALUE), sum(MAX_STATS.values())))
    return replace(card, cost=cost, power=power, health=health)


def changes_between(start: dict[str, Card], cards: list[Card]) -> list:
    """A reprice.Change for every card whose cost or stats differ from `start`'s."""
    from src.cards.reprice import Change
    key = lambda c: (c.cost, c.power, c.health)
    return [Change(c.id, price_group(c.abilities[0], c.type) if c.abilities else f"{c.type}, plain",
                   key(start[c.id]), key(c)) for c in cards if key(c) != key(start[c.id])]
