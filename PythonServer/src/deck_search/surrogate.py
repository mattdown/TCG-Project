"""The deck surrogate (docs/stage-2-research-plan.md, section 4D): a network that predicts what
playing decks would show, so deck search and metagame tables can try many decks for each one
played for real.

It learns from matchups (src/deck_search/matchup_data.py: deck A's win rate against B over a few
games) and, optionally, from a search's history (each deck's fitness against the search's field
and its style measures). Matchup targets are noisy win rates, so the loss is binary cross-entropy
against them, weighted by games; judged on held-out pairs by the Brier score, against a constant
50% and against the noise floor (the error a perfect predictor would still make from the games'
own luck), and on a held-out metagame table: can it rebuild the table's class means and
equilibrium without having seen those decks?
"""
import json
import math
import random
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from src.cards.schema import CardSet, load_card_set
from src.deck_search.matchup_data import MatchupData
from src.deck_search.metagame import class_table, qre
from src.graph.abilities import FEATURES
from src.graph.deck_graph import DeckEncoder, collate_decks
from src.model.deck_gnn import PROFILE, DeckSurrogateNet
from src.model.registry import _by_name
from src.paths import ROOT


# Surrogates saved before ability feature names were stored had every feature but the second grammar
# batch's (2026-12-03): its four triggers' events and the six features appended after them.
SECOND_BATCH = ("event:card_drawn", "event:attack_survived", "event:ally_buffed", "event:end_of_each_turn",
                "op:weaken", "op:decay", "filter:drawn", "filter:defeated", "filter:buffed", "amount_stat_of")
LEGACY_FEATURES = [f for f in FEATURES if f not in SECOND_BATCH]


@dataclass
class Pair:
    encoder: DeckEncoder
    a: tuple
    b: tuple
    win: float  # a's win rate
    games: int


@dataclass
class Profile:
    encoder: DeckEncoder
    deck: tuple
    target: np.ndarray  # raw PROFILE values


_encoders: dict[str, DeckEncoder] = {}


def encoder_for(cards: str | Path) -> DeckEncoder:
    """One encoder per card set path (relative to PythonServer or absolute)."""
    key = str(cards)
    if key not in _encoders:
        _encoders[key] = DeckEncoder(load_card_set(ROOT / cards))
    return _encoders[key]


def pairs_of(data: MatchupData, exclude: set | None = None) -> list[Pair]:
    """The data's pairs, leaving out any that involve an `exclude` deck."""
    enc = encoder_for(data.cards)
    exclude = exclude or set()
    return [Pair(enc, data.decks[a], data.decks[b], w, data.games) for a, b, w in data.pairs
            if data.decks[a] not in exclude and data.decks[b] not in exclude]


def profiles_of(history: list[dict], cards: str, exclude: set | None = None) -> list[Profile]:
    enc = encoder_for(cards)
    exclude = exclude or set()
    return [Profile(enc, tuple(r["deck"]), np.array([r["fitness"], *(r["measures"][m] for m in PROFILE[1:])]))
            for r in history if tuple(r["deck"]) not in exclude]


class Surrogate:
    """The network and the profile's standardisation, saved together."""

    def __init__(self, net: DeckSurrogateNet, profile_mean=None, profile_std=None):
        self.net = net
        self.profile_mean = np.zeros(len(PROFILE)) if profile_mean is None else np.asarray(profile_mean)
        self.profile_std = np.ones(len(PROFILE)) if profile_std is None else np.asarray(profile_std)

    @torch.no_grad()
    def matchups(self, encoder: DeckEncoder, pairs: list[tuple], batch: int = 512) -> np.ndarray:
        """Deck a's predicted win probability against deck b, for each (a, b)."""
        self.net.eval()
        out = [torch.sigmoid(self.net.matchups(collate_decks([encoder.encode(a, b) for a, b in pairs[k:k + batch]])))
               for k in range(0, len(pairs), batch)]
        return torch.cat(out).numpy() if out else np.zeros(0)

    def table(self, encoder: DeckEncoder, decks: list[tuple]) -> np.ndarray:
        """A predicted metagame table: [i, j] is deck i's win probability against deck j."""
        n = len(decks)
        idx = [(i, j) for i in range(n) for j in range(i + 1, n)]
        p = self.matchups(encoder, [(decks[i], decks[j]) for i, j in idx])
        table = np.full((n, n), 0.5)
        for (i, j), v in zip(idx, p):
            table[i, j], table[j, i] = v, 1 - v
        return table

    @torch.no_grad()
    def profiles(self, encoder: DeckEncoder, decks: list[tuple], batch: int = 512) -> np.ndarray:
        """Predicted PROFILE values (fitness, then the style measures), one row per deck."""
        self.net.eval()
        out = [self.net.profiles(collate_decks([encoder.encode(d) for d in decks[k:k + batch]]))
               for k in range(0, len(decks), batch)]
        z = torch.cat(out).numpy() if out else np.zeros((0, len(PROFILE)))
        return z * self.profile_std + self.profile_mean

    def save(self, path: Path, extra: dict | None = None):
        torch.save({"hparams": self.net.hparams, "state_dict": self.net.state_dict(),
                    "profile_mean": self.profile_mean.tolist(), "profile_std": self.profile_std.tolist(),
                    "ability_features": list(FEATURES), **(extra or {})}, path)

    @classmethod
    def load(cls, path: Path) -> "Surrogate":
        checkpoint = torch.load(path, map_location="cpu")
        net = DeckSurrogateNet(**checkpoint["hparams"])
        state = checkpoint["state_dict"]
        # New ability features get zero weights, as in registry.load_model: an older surrogate ignores them.
        state["ability_in.0.weight"] = _by_name(
            state["ability_in.0.weight"], checkpoint.get("ability_features", LEGACY_FEATURES),
            torch.zeros_like(net.ability_in[0].weight.detach()), list(FEATURES), 1)
        net.load_state_dict(state)
        net.eval()
        return cls(net, checkpoint["profile_mean"], checkpoint["profile_std"])


# ---------------------------------------------------------------------- training

@dataclass
class TrainConfig:
    epochs: int = 20
    batch: int = 256
    lr: float = 1e-3
    weight_decay: float = 1e-4
    profile_weight: float = 0.5  # the profile loss's weight against the matchup loss
    val_share: float = 0.1
    patience: int = 4  # epochs without a better validation Brier score before stopping
    seed: int = 0


def split(items: list, share: float, rng: random.Random) -> tuple[list, list]:
    items = list(items)
    rng.shuffle(items)
    k = int(len(items) * share)
    return items[k:], items[:k]


def matchup_loss(surrogate: Surrogate, pairs: list[Pair]) -> torch.Tensor:
    logits = surrogate.net.matchups(collate_decks([p.encoder.encode(p.a, p.b) for p in pairs]))
    target = torch.tensor([p.win for p in pairs], dtype=torch.float32)
    weight = torch.tensor([p.games for p in pairs], dtype=torch.float32)
    return (F.binary_cross_entropy_with_logits(logits, target, reduction="none") * weight).sum() / weight.sum()


def profile_loss(surrogate: Surrogate, profiles: list[Profile]) -> torch.Tensor:
    pred = surrogate.net.profiles(collate_decks([p.encoder.encode(p.deck) for p in profiles]))
    target = (np.stack([p.target for p in profiles]) - surrogate.profile_mean) / surrogate.profile_std
    return F.mse_loss(pred, torch.tensor(target, dtype=torch.float32))


def pair_metrics(surrogate: Surrogate, pairs: list[Pair]) -> dict:
    """Brier score against the observed win rates; the same for always 50%; the noise floor (the
    expected Brier score of the true win rates, from the games' luck alone); and how much of the
    room between 50% and the floor the surrogate closes."""
    if not pairs:
        return {}
    p = np.concatenate([surrogate.matchups(enc, [(x.a, x.b) for x in group])
                        for enc, group in _by_encoder(pairs)])
    pairs = [x for _, group in _by_encoder(pairs) for x in group]
    w = np.array([x.win for x in pairs])
    n = np.array([x.games for x in pairs])
    brier = float(np.mean((p - w) ** 2))
    constant = float(np.mean((0.5 - w) ** 2))
    floor = float(np.mean(w * (1 - w) / np.maximum(n - 1, 1)))  # unbiased variance of each observed rate
    return {"pairs": len(pairs), "brier": round(brier, 4), "brier_50": round(constant, 4),
            "noise_floor": round(floor, 4), "explained": round((constant - brier) / max(1e-9, constant - floor), 3),
            "correlation": round(float(np.corrcoef(p, w)[0, 1]), 3)}


def _by_encoder(pairs: list[Pair]):
    groups: dict[int, tuple[DeckEncoder, list[Pair]]] = {}
    for x in pairs:
        groups.setdefault(id(x.encoder), (x.encoder, []))[1].append(x)
    return list(groups.values())


def train(surrogate: Surrogate, pairs: list[Pair], profiles: list[Profile], cfg: TrainConfig,
          log=print) -> dict:
    """Trains on pairs (and profiles, if any), keeping the epoch with the best validation Brier score."""
    rng = random.Random(cfg.seed)
    torch.manual_seed(cfg.seed)
    train_pairs, val_pairs = split(pairs, cfg.val_share, rng)
    train_profiles, val_profiles = split(profiles, cfg.val_share, rng)
    if train_profiles and not np.any(surrogate.profile_mean):
        targets = np.stack([p.target for p in train_profiles])
        surrogate.profile_mean, surrogate.profile_std = targets.mean(0), targets.std(0) + 1e-6
    net = surrogate.net
    opt = torch.optim.AdamW(net.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    steps = math.ceil(len(train_pairs) / cfg.batch)
    profile_batch = math.ceil(len(train_profiles) / steps) if train_profiles else 0
    best, best_state, stale, history = float("inf"), None, 0, []
    for epoch in range(1, cfg.epochs + 1):
        start = time.time()
        net.train()
        rng.shuffle(train_pairs)
        rng.shuffle(train_profiles)
        totals = [0.0, 0.0]
        for s in range(steps):
            loss = matchup_loss(surrogate, train_pairs[s * cfg.batch:(s + 1) * cfg.batch])
            totals[0] += loss.item()
            part = train_profiles[s * profile_batch:(s + 1) * profile_batch]
            if part:
                p_loss = profile_loss(surrogate, part)
                totals[1] += p_loss.item()
                loss = loss + cfg.profile_weight * p_loss
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
        val = pair_metrics(surrogate, val_pairs)
        if val_profiles:
            with torch.no_grad():
                net.eval()
                val["profile_mse"] = round(float(np.mean([profile_loss(surrogate, val_profiles[k:k + 1024]).item()
                                                          for k in range(0, len(val_profiles), 1024)])), 4)
        history.append({"epoch": epoch, "loss": round(totals[0] / steps, 4),
                        "profile_loss": round(totals[1] / steps, 4) if train_profiles else None, **val})
        if log:
            log(f"  epoch {epoch:2} | loss {totals[0] / steps:.4f}"
                + (f" profile {totals[1] / steps:.3f}" if train_profiles else "")
                + f" | val Brier {val['brier']:.4f} (50%: {val['brier_50']:.4f}, floor {val['noise_floor']:.4f}),"
                  f" explained {val['explained']:.0%}, r {val['correlation']:.2f}"
                + (f", profile MSE {val['profile_mse']:.3f}" if "profile_mse" in val else "")
                + f" | {time.time() - start:.0f} s")
        if val["brier"] < best:
            best, stale = val["brier"], 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            stale += 1
            if stale >= cfg.patience:
                break
    if best_state is not None:
        net.load_state_dict(best_state)
    return {"history": history, "best_val_brier": best}


def fine_tune_profiles(surrogate: Surrogate, profiles: list[Profile], epochs: int = 3, lr: float = 3e-4,
                       batch: int = 256, seed: int = 0) -> float:
    """A few epochs on the profile head's loss alone (a search's own results, against its field);
    keeps the surrogate's standardisation, or sets it if it has none yet. Returns the last epoch's mean loss."""
    rng = random.Random(seed)
    profiles = list(profiles)
    if not np.any(surrogate.profile_mean):
        targets = np.stack([p.target for p in profiles])
        surrogate.profile_mean, surrogate.profile_std = targets.mean(0), targets.std(0) + 1e-6
    opt = torch.optim.AdamW(surrogate.net.parameters(), lr=lr, weight_decay=1e-4)
    total = 0.0
    for _ in range(epochs):
        surrogate.net.train()
        rng.shuffle(profiles)
        total = 0.0
        for k in range(0, len(profiles), batch):
            loss = profile_loss(surrogate, profiles[k:k + batch])
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(surrogate.net.parameters(), 1.0)
            opt.step()
            total += loss.item() * len(profiles[k:k + batch])
    surrogate.net.eval()
    return total / max(1, len(profiles))


# ---------------------------------------------------------------------- judging on a metagame table

def table_report(surrogate: Surrogate, saved: dict, temperature: float = 0.02) -> dict:
    """The surrogate's version of a saved metagame table (scripts.metagame) against the real one:
    entry-by-entry error and correlation, each deck's mean, each class's mean and the smoothed
    equilibrium's classes."""
    enc = encoder_for(saved["cards"])
    decks = [tuple(d) for d in saved["decks"]]
    real = np.array(saved["table"])
    pred = surrogate.table(enc, decks)
    upper = np.triu_indices(len(decks), 1)
    games = saved["games"]
    floor = float(np.mean(real[upper] * (1 - real[upper]) / max(games - 1, 1)))
    names, real_ct = class_table(real, saved["classes"])
    _, pred_ct = class_table(pred, saved["classes"])

    def classes_of(table):
        mix = qre(table, temperature)
        out: dict = {}
        for w, c in zip(mix, saved["classes"]):
            out[c] = out.get(c, 0) + float(w)
        return {c: round(v, 3) for c, v in sorted(out.items(), key=lambda kv: -kv[1]) if v >= 0.005}

    rank = lambda x: np.argsort(np.argsort(x))
    return {"decks": len(decks), "games": games,
            "brier": round(float(np.mean((pred[upper] - real[upper]) ** 2)), 4),
            "brier_50": round(float(np.mean((0.5 - real[upper]) ** 2)), 4), "noise_floor": round(floor, 4),
            "correlation": round(float(np.corrcoef(pred[upper], real[upper])[0, 1]), 3),
            "deck_mean_rank_correlation": round(float(np.corrcoef(rank(pred.mean(1)), rank(real.mean(1)))[0, 1]), 3),
            "class_means": {str(c): [round(float(r.mean()), 3), round(float(p.mean()), 3)]
                            for c, r, p in zip(names, real_ct, pred_ct)},
            "mix": {"real": classes_of(real), "predicted": classes_of(pred)}}


def load_table(path: Path) -> dict:
    return json.loads(Path(path).read_text())
