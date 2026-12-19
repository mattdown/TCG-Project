"""Prices from the metagame: repricing and double-oracle deck building as one loop
(docs/roadmap.md, step 3; docs/stage-2-research-plan.md, F2 and 3B).

Without starting decks the loop begins with round 0: random decks are the metagame before there is
one, so a per-class search against a field of random decks gives the first table its decks (each
class's best of `round0_decks` regions). That's the search against random decks, as the loop's
first round rather than a stage of its own (results.md, 2026-12-02).

Each round:
1. play the matchup table between the population of decks on the current prices (Matchups);
2. find the best responses to the population's smoothed equilibrium: a per-class MAP-Elites run
   whose field is drawn from the mix, started from the population's decks (double oracle), on a
   map of the six style measures (`axes`, "cvt") centred on those decks against the mix; add each
   class's best new deck and its best new decks of other regions within `response_margin` of it
   (up to `responses`), and play only their new pairs. The map is saved each round: how close each
   region's best deck comes to its class's best, against this metagame (`viability`);
3. read each deck's value: its win rate against the mix. Across the population, a price group
   whose card count goes with a higher value gives decks an edge, so it's underpriced; one that
   goes with a lower value is overpriced;
4. move each group's log scale by `step` times that correlation (capped per round, with a dead
   band for noise; a group the mix hardly plays isn't raised), and reprice the set in place
   (src/cards/reprice.py). The step and cap can shrink each round (`decay`) and the dead band
   follow the number of decks (`dead_band_z`), and the final prices can be the average of the last
   rounds' (`average`): the decks adapt to each round's prices, so the prices orbit;
5. if a deck still wins more than `fix_target` against the population, nerf the cards that carry
   it most (per-card fixes, src/deck_search/card_fixes.py); keep the decks the mix uses most, with
   a few of every class.
The loop is balanced when no group's count goes with winning. Groups belong mostly to classes,
so the signal also lifts weak classes and holds back strong ones. (Usage in the mix against the
set's supply was tried first and fails: a group only some classes can play looks unused when
those classes are out of the mix, and a class out of the mix never gets a signal at all.)
The agent stays fixed (the heuristic by default): it's the cheap inner loop, and the agent is
retrained in the outer one. A model can play the table (it sets the prices) while the heuristic
searches the best responses; with a deck surrogate (`surrogate`, src/deck_search/assisted.py) the
model can search them too, since the surrogate picks which decks are worth its games. The one
surrogate carries over between rounds and is fine-tuned on each round's search. Groups without an
ability (vanilla and keyword units) and small groups keep their prices.
"""
import json
import math
import random
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np

from src.cards.reprice import reprice, scales_of
from src.cards.schema import CardSet, save_card_set
from src.cards.mutate import load_traces, save_traces
from src.deck_search.card_fixes import FixConfig, fix_cards
from src.deck_search.card_mutations import MutateConfig, Mutator
from src.deck_search.map_elites import Config, Deck, Evaluation, Evaluator, Result, field_decks, map_elites
from src.deck_search.metagame import Matchups, balance, card_group, card_shares, class_table, qre
from src.game.decks import deck_class


@dataclass
class LoopConfig:
    rounds: int = 8
    agent: str = "heuristic"  # plays the table, so it sets the prices
    search_agent: str = ""  # plays the best-response search (default: the agent; the heuristic is ~120x faster)
    games: int = 40  # per pair in the table
    temperature: float = 0.02  # the smoothed equilibrium's
    step: float = 0.5  # a group's log scale moves by step × the correlation of its count with value
    dead_band: float = 0.15  # smaller correlations are noise (about one standard error with 70 decks)
    max_change: float = 0.2  # largest change of a group's log scale in one round (about ×1.22)
    # Dampers for a loop that orbits instead of settling (results.md, 2026-12-18): the decks adapt to
    # each round's prices, so a group's correlation flips sign round to round.
    decay: float = 1.0  # each round's step and cap are this times the last round's (1: off)
    dead_band_z: float = 0.0  # the dead band is at least this many standard errors of a correlation
    # between unrelated counts over the round's decks, 1/sqrt(n - 3) (0: off)
    average: int = 0  # the final prices are the geometric mean of the last this many rounds' (0: the last)
    cap_growth: float = 1.0  # a group that hit the cap last round, the same way, may move this much further … (off: 1)
    max_streak: int = 2  # … for each such round in a row, up to this many (×4: about ×2.2 a round)
    # Off by default (results.md, 2026-12-07: a damper for a prior that starts far off, not the fix;
    # 2.0 when a run that starts from fair prices still collapses):
    dominance: float = 0.0  # log-scale step per point of win rate a deck in the mix has over fix_target (0: off),
    # within the room the group's cap (`cap`) leaves after the correlation's step
    min_cards: int = 10  # smaller groups keep their price
    population: int = 72  # decks kept between rounds
    keep_per_class: int = 3  # every class keeps at least its best this many
    search_budget: int = 3000  # MAP-Elites evaluations for each best response
    round0_budget: int = 0  # round 0's search against random decks (0: search_budget)
    round0_decks: int = 6  # round 0: decks per class for the first table, the best of different regions
    axes: str = "cvt"  # the search's map: "cvt" (the six style measures) or "ring"
    cells: int = 200  # cvt centroids per class
    responses: int = 3  # new decks per class a round: its best, then the best of other regions
    response_margin: float = 2.0  # … within this much fitness (hero health) of the class's best new deck
    surrogate: str = ""  # a deck surrogate to screen the search with (a checkpoint, or "gnn"/"sets": a new one)
    retrain_every: int = 250  # the surrogate's fine-tunes, in real evaluations
    opponents: int = 16  # field decks drawn from the mix
    workers: int = 8
    seed: int = 0
    min_usage: float = 0.5  # a group is raised only if the mix's decks hold this many of its cards
    fix_target: float = 0.6  # per-card fixes for decks winning more than this against the population (0: off)
    fix_decks: int = 1  # dominant decks looked at per round
    fix_field_per_class: int = 2
    fix_games: int = 32  # per pair, for each card's nerf
    fix_max: int = 2  # cards nerfed per deck per round
    fix_min_effect: float = 0.015
    mutate: int = 0  # card mutations: moves per class per round, after repricing (0: off; card_mutations.py)
    traces: str = ""  # the set's derivation traces, for mutations (default: beside the set)


def group_counts(card_set: CardSet, decks: list[Deck], presence: bool = False) -> dict[str, np.ndarray]:
    """Each price group's cards in each deck, a card counted in every group it pays into by that
    group's share of its price (metagame.card_shares): a two-effect card answers for both. With
    `presence`, each such card counts 1 in each: how many of a group's cards a deck holds."""
    scales = scales_of(card_set)
    shares = {c.id: card_shares(c, scales) for c in card_set.cards}
    groups = {g: np.zeros(len(decks)) for sh in shares.values() for g in sh}
    for k, deck in enumerate(decks):
        for i in deck:
            for g, share in shares[i].items():
                groups[g][k] += 1.0 if presence else share
    return groups


def group_sizes(card_set: CardSet) -> dict[str, int]:
    """How many cards pay into each group (a cheap second effect counts: its price is the one
    that may be wrong)."""
    scales = scales_of(card_set)
    return dict(Counter(g for c in card_set.cards for g in card_shares(c, scales)))


def cap(g: str, direction: float, cfg: LoopConfig, streaks: dict[str, int] | None) -> float:
    """The most a group's log scale may move this round: more for a group that kept hitting the cap
    the same way (`streaks`: its capped rounds in a row, signed by direction), so a price that is far
    off catches up in a few rounds instead of trailing the decks that exploit it."""
    streak = (streaks or {}).get(g, 0)
    if streak * direction <= 0:
        return cfg.max_change
    return cfg.max_change * cfg.cap_growth ** min(abs(streak), cfg.max_streak)


def next_streaks(changed: dict[str, float], scales: dict[str, float], cfg: LoopConfig,
                 streaks: dict[str, int] | None) -> dict[str, int]:
    """Each group's capped rounds in a row after this round's changes (signed: + for raises)."""
    out = {}
    for g, new in changed.items():
        moved = math.log(new / scales.get(g, 1.0))
        if abs(moved) >= cap(g, moved, cfg, streaks) - 1e-3:
            before = (streaks or {}).get(g, 0)
            out[g] = (before if before * moved > 0 else 0) + (1 if moved > 0 else -1)
    return out


def price_step(counts: dict[str, np.ndarray], value: np.ndarray, scales: dict[str, float], sizes: dict[str, int],
               cfg: LoopConfig, mix: np.ndarray | None = None, streaks: dict[str, int] | None = None,
               held: dict[str, np.ndarray] | None = None) -> tuple[dict[str, float], dict[str, float]]:
    """New scales for the ability groups whose count goes with a deck's value (win rate against the
    mix), and every group's correlation. With the `mix`, a group whose cards the mix's decks hardly
    hold (fewer than `min_usage` a deck) isn't raised: the correlation blames it for decks that
    don't win with it (results.md, 2026-11-22: discard rose every round and never entered the mix).
    `streaks` widen the cap for groups that kept hitting it (`cap`); `held` (group_counts with
    presence) is what the mix's decks hold, if `counts` are price shares."""
    out, corr = {}, {}
    for g, n in counts.items():
        if n.std() == 0 or value.std() == 0:
            continue
        corr[g] = round(float(np.corrcoef(n, value)[0, 1]), 3)
        if sizes.get(g, 0) < cfg.min_cards or g in ("unit, vanilla", "unit, keywords") or abs(corr[g]) < cfg.dead_band:
            continue
        limit = cap(g, corr[g], cfg, streaks)
        change = max(-limit, min(limit, cfg.step * corr[g]))
        if change > 0 and mix is not None and float((held or counts)[g] @ mix) < cfg.min_usage:
            continue
        out[g] = round(scales.get(g, 1.0) * math.exp(change), 4)
    return out, corr


def dominance_step(counts: dict[str, np.ndarray], table: np.ndarray, mix: np.ndarray, scales: dict[str, float],
                   sizes: dict[str, int], cfg: LoopConfig,
                   room: dict[str, float] | None = None) -> tuple[dict[str, float], dict[str, float]]:
    """Dearer groups for the decks that beat the population: the group step's correlation hardly
    sees one deck (results.md, 2026-12-07: a burn deck 98% of the mix, 1 of 47 decks, scoring 0.5
    against itself), and per-card fixes are too small when its strength is spread over many cheap
    cards. Each deck in the mix winning more than `fix_target` against the population raises the
    groups it holds more of than the population's average deck: the one it leans on most by
    `dominance` × its margin, the others in proportion (mix shares weigh several such decks). A
    group moves at most its `room` this round (default: `max_change`): what its cap leaves after the
    correlation's step, so the two never add up to more than the cap. Returns the new scales and
    each group's log change."""
    if not cfg.dominance or not cfg.fix_target:
        return {}, {}
    names = [g for g in counts if sizes.get(g, 0) >= cfg.min_cards and g not in ("unit, vanilla", "unit, keywords")]
    if not names:
        return {}, {}
    held = np.array([counts[g] for g in names])  # groups × decks
    wins = table.mean(1)
    strong = [d for d in range(len(mix)) if wins[d] > cfg.fix_target and mix[d] >= 0.01]
    if not strong:
        return {}, {}
    weight = np.array([mix[d] for d in strong]) / sum(mix[d] for d in strong)
    change = np.zeros(len(names))
    for w, d in zip(weight, strong):
        excess = np.maximum(held[:, d] - held.mean(1), 0)
        if excess.max() > 0:
            change += w * cfg.dominance * (wins[d] - cfg.fix_target) * excess / excess.max()
    change = np.minimum(change, [(room or {}).get(g, cfg.max_change) for g in names])
    moved = {g: round(float(c), 4) for g, c in zip(names, change) if c > 1e-3}
    return {g: round(scales.get(g, 1.0) * math.exp(c), 4) for g, c in moved.items()}, moved


def mix_field(decks: list[Deck], mix: np.ndarray, n: int, rng: random.Random) -> list[Deck]:
    """`n` field decks drawn from the mix (with replacement)."""
    return rng.choices(decks, weights=list(mix), k=n)


def prune(decks: list[Deck], mix: np.ndarray, classes: list, cap: int, keep: int) -> list[int]:
    """Indexes of the decks to keep: each class's `keep` most used, then the most used overall."""
    order = list(np.argsort(-mix))
    kept = []
    for c in set(classes):
        kept += [k for k in order if classes[k] == c][:keep]
    for k in order:
        if len(kept) >= cap:
            break
        if k not in kept:
            kept.append(k)
    return sorted(kept)


def load_surrogate(spec: str):
    """A checkpoint, or "gnn" / "sets" for a new, untrained one."""
    from src.deck_search.surrogate import Surrogate
    from src.model.deck_gnn import DeckSurrogateNet
    return Surrogate(DeckSurrogateNet(spec)) if spec in ("gnn", "sets") else Surrogate.load(Path(spec))


def class_search(card_set: CardSet, field_: list[Deck], start: list[Deck], cfg: LoopConfig, rng: random.Random,
                 log, surrogate=None, budget: int = 0) -> Result:
    """A per-class MAP-Elites run against `field_`, started from `start` (screened by `surrogate`, if
    given). With start decks, the style measures are centred on them against this field."""
    search = Config(budget=budget or cfg.search_budget, initial=max(200, len(start)), opponents=len(field_),
                    per_class=True, axes=(cfg.axes,), cells=cfg.cells, rings=4, seed=rng.randrange(2**31))
    proposer = None
    if surrogate is not None:
        from src.deck_search.assisted import AssistConfig, SurrogateProposer
        from src.graph.deck_graph import DeckEncoder
        proposer = SurrogateProposer(surrogate, DeckEncoder(card_set), AssistConfig(retrain_every=cfg.retrain_every))
    with Evaluator(card_set, field_, cfg.search_agent or cfg.agent, cfg.workers) as evaluate:
        result = map_elites(card_set, evaluate, search, log=None, start=list(start), proposer=proposer)
    if proposer:
        log(f"    surrogate: {proposer.report()}")
    return result


def by_class(card_set: CardSet, result: Result) -> dict[str, list[Evaluation]]:
    """Each class's elites, fittest first."""
    out = defaultdict(list)
    for _, e in result.elites():
        out[deck_class([card_set[i] for i in e.deck])].append(e)
    return {c: sorted(es, key=lambda e: -e.fitness) for c, es in sorted(out.items(), key=lambda kv: str(kv[0]))}


def region_elites(card_set: CardSet, result: Result, exclude: set, per_class: int,
                  margin: float = math.inf) -> list[Evaluation]:
    """Each class's fittest new deck, then its fittest new decks of other regions (cells) within
    `margin` of it, up to `per_class`."""
    out = []
    for es in by_class(card_set, result).values():
        new = [e for e in es if e.deck not in exclude]
        out += [e for e in new[:per_class] if new[0].fitness - e.fitness <= margin]
    return out


def viability(card_set: CardSet, result: Result, margins: tuple[float, ...] = (2.0, 5.0)) -> dict:
    """Per class: its best fitness, how many regions it holds, and how many of them have a deck
    within each margin of its best: how many play styles are viable for it against this field."""
    return {str(c): {"best": round(es[0].fitness, 2), "regions": len(es),
                     **{f"within_{m:g}": sum(es[0].fitness - e.fitness <= m for e in es) for m in margins}}
            for c, es in by_class(card_set, result).items()}


def save_map(card_set: CardSet, result: Result, path: Path):
    out = result.to_json()
    for e in out["elites"]:
        e["class"] = deck_class([card_set[i] for i in e["deck"]])
    out["cards"] = card_set.name
    path.write_text(json.dumps(out))


def best_responses(card_set: CardSet, decks: list[Deck], mix: np.ndarray, cfg: LoopConfig, rng: random.Random,
                   log, surrogate=None) -> tuple[list[Deck], Result]:
    """Each class's best decks against a field drawn from the mix (region_elites), searched from the
    population, and the search's map."""
    result = class_search(card_set, mix_field(decks, mix, cfg.opponents, rng), decks, cfg, rng, log, surrogate)
    picked, seen = region_elites(card_set, result, set(decks), cfg.responses, cfg.response_margin), set()
    for e in picked:
        c = deck_class([card_set[i] for i in e.deck])
        log(f"    {'best response' if c not in seen else '  and another region of'} {c}: {e.fitness:+.1f} against the mix")
        seen.add(c)
    return [e.deck for e in picked], result


def round_zero(card_set: CardSet, cfg: LoopConfig, rng: random.Random, log, out_dir: Path,
               surrogate=None) -> list[Deck]:
    """The first table's decks: each class's best of `round0_decks` regions against random decks
    (the metagame before there is one)."""
    field_ = field_decks(card_set, cfg.opponents, rng.randrange(2**31))
    result = class_search(card_set, field_, [], cfg, rng, log, surrogate, cfg.round0_budget)
    save_map(card_set, result, out_dir / "round_00.map.json")
    via = viability(card_set, result)
    log("round 0, against random decks: " + ", ".join(f"{c} best {v['best']:+.1f} ({v['within_2']} regions within 2)"
                                                       for c, v in via.items()))
    return [e.deck for e in region_elites(card_set, result, set(), cfg.round0_decks)]


def round_config(cfg: LoopConfig, r: int, n_decks: int) -> LoopConfig:
    """Round `r`'s step, cap and dead band: shrunk by `decay` each round, and the band widened to
    `dead_band_z` standard errors of a chance correlation over `n_decks`."""
    f = cfg.decay ** r
    band = max(cfg.dead_band, cfg.dead_band_z / math.sqrt(max(n_decks - 3, 1))) if cfg.dead_band_z else cfg.dead_band
    return replace(cfg, step=cfg.step * f, max_change=cfg.max_change * f, dead_band=band)


def averaged_scales(history: list[dict[str, float]], k: int) -> dict[str, float]:
    """Each group's geometric mean scale over the last `k` rounds: when the prices orbit, the
    average of the iterates is nearer the fixed point than any one of them."""
    last = history[-k:]
    groups = {g for h in last for g in h}
    return {g: round(math.exp(sum(math.log(h.get(g, 1.0)) for h in last) / len(last)), 4) for g in groups}


def summary(card_set: CardSet, decks: list[Deck], table: np.ndarray, mix: np.ndarray) -> dict:
    b = balance(table, mix, decks, card_set)
    classes = [deck_class([card_set[i] for i in d]) for d in decks]
    names, ct = class_table(table, classes)
    return {"balance": b.to_json(), "class_means": {str(n): round(float(r.mean()), 4) for n, r in zip(names, ct)}}


def run(card_set: CardSet, decks: list[Deck] | None, cfg: LoopConfig, out_dir: Path, log=print) -> CardSet:
    """Runs the loop from `decks` (e.g. the top elites per class), or from round 0 without them;
    writes each round to `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(cfg.seed)
    sizes = group_sizes(card_set)
    streaks: dict[str, int] = {}
    surrogate = load_surrogate(cfg.surrogate) if cfg.surrogate else None
    history: list[dict[str, float]] = []
    mutator = Mutator(load_traces(cfg.traces), MutateConfig(per_class=cfg.mutate, seed=cfg.seed)) if cfg.mutate else None
    if not decks:
        decks = round_zero(card_set, cfg, rng, log, out_dir, surrogate)
    decks = list(dict.fromkeys(decks))
    for r in range(cfg.rounds):
        with Matchups(card_set, cfg.agent, cfg.games, cfg.workers, cfg.seed) as m:
            table = m.table(decks)
            mix = qre(table, cfg.temperature)
            before = summary(card_set, decks, table, mix)
            new, search = best_responses(card_set, decks, mix, cfg, rng, log, surrogate)
            table = m.extend(decks, table, new)
        save_map(card_set, search, out_dir / f"round_{r + 1:02d}.map.json")
        via = viability(card_set, search)
        log("  viable regions against the mix (within 2 of the class's best): "
            + ", ".join(f"{c} {v['within_2']}" for c, v in via.items()))
        decks = decks + new
        mix = qre(table, cfg.temperature)
        after = summary(card_set, decks, table, mix)
        scales = scales_of(card_set)
        rcfg = round_config(cfg, r, len(decks))
        changed, corr = price_step(group_counts(card_set, decks), table @ mix, scales, sizes, rcfg, mix, streaks,
                                   group_counts(card_set, decks, presence=True))
        room = {g: max(0.0, cap(g, 1, rcfg, streaks) - math.log(changed.get(g, scales.get(g, 1.0)) / scales.get(g, 1.0)))
                for g in sizes}
        raised, dominance = dominance_step(group_counts(card_set, decks), table, mix, scales | changed, sizes, rcfg, room)
        streaks = next_streaks(changed, scales, rcfg, streaks)
        changed |= raised
        b = after["balance"]
        log(f"round {r + 1}: {b['decks']:.1f} effective decks, {b['effective_classes']:.1f} effective classes, "
            f"top class {b['top_class']:.0%}, best deck {b['best_vs_field']:.1%} against the field, "
            f"cards used {b['cards_used']:.0%}")
        log("  classes in the mix: " + ", ".join(f"{c} {s:.0%}" for c, s in b["classes"].items() if s >= 0.005))
        log("  class means: " + ", ".join(f"{c} {v:.1%}" for c, v in
                                         sorted(after["class_means"].items(), key=lambda kv: -kv[1])))
        if rcfg != cfg:
            log(f"  step {rcfg.step:.3g}, cap {rcfg.max_change:.3g}, dead band {rcfg.dead_band:.3g}")
        log("  prices: " + ", ".join(f"{g} {scales.get(g, 1.0):g}→{s:g}" for g, s in sorted(changed.items())))
        if dominance:
            log("  dominance: " + ", ".join(f"{g} ×{math.exp(c):.2f}" for g, c in sorted(dominance.items(), key=lambda kv: -kv[1])))
        classes = [deck_class([card_set[i] for i in d]) for d in decks]
        fixes = []
        if cfg.fix_target:
            fixed, fixes = fix_cards(card_set, decks, table, mix, classes, cfg.agent, FixConfig(
                cfg.fix_target, cfg.fix_decks, cfg.fix_field_per_class, cfg.fix_games, cfg.fix_max,
                cfg.fix_min_effect, cfg.workers, cfg.seed), log)
            for f in fixes:
                log(f"  nerfed {f.card} {card_set[f.card].name}: {f.old} → {f.new} (carried {f.effect:+.1%})")
            card_set = fixed
        record = {"round": r + 1, "config": asdict(cfg), "round_config": asdict(rcfg), "scales": scales, "changed": changed, "correlation": corr,
                  "streaks": streaks, "dominance": dominance,
                  "fixes": [asdict(f) for f in fixes],
                  "reference": search.space.reference, "viability": via,
                  "before": before,
                  "after": after, "decks": [list(d) for d in decks], "classes": classes,
                  "table": np.round(table, 4).tolist(), "mix": np.round(mix, 5).tolist()}
        card_set, changes = reprice(card_set, changed)
        history.append(scales_of(card_set))
        log(f"  repriced {len(changes)} cards")
        if mutator is not None:
            elites = [e.deck for es in by_class(card_set, search).values() for e in es[:mutator.cfg.elites_per_class]]
            card_set, record["mutations"] = mutator.step(card_set, decks, mix, table @ mix, elites, r + 1, log)
            log(f"  moved {len(record['mutations'])} cards")
            save_traces(mutator.traces, out_dir / f"{card_set.name}.traces.json")
        (out_dir / f"round_{r + 1:02d}.json").write_text(json.dumps(record))
        keep = prune(decks, mix, classes, cfg.population, cfg.keep_per_class)
        decks = [decks[k] for k in keep]
        if surrogate is not None:
            surrogate.save(out_dir / "surrogate.pt")
    averaged = {}
    if cfg.average > 1 and len(history) > 1:
        averaged = averaged_scales(history, cfg.average)
        card_set, changes = reprice(card_set, averaged)
        log(f"averaged the last {min(cfg.average, len(history))} rounds' prices: repriced {len(changes)} cards")
    with Matchups(card_set, cfg.agent, cfg.games, cfg.workers, cfg.seed) as m:
        table = m.table(decks)
    mix = qre(table, cfg.temperature)
    final = summary(card_set, decks, table, mix)
    b = final["balance"]
    log(f"final prices: {b['decks']:.1f} effective decks, {b['effective_classes']:.1f} effective classes, "
        f"top class {b['top_class']:.0%}, best deck {b['best_vs_field']:.1%} against the field")
    (out_dir / "final.json").write_text(json.dumps({"cards": card_set.name, "scales": scales_of(card_set),
                                                    "after": final, "averaged": averaged, "history": history,
                                                    "decks": [list(d) for d in decks],
                                                    "table": np.round(table, 4).tolist(),
                                                    "mix": np.round(mix, 5).tolist()}))
    save_card_set(card_set, out_dir / f"{card_set.name}.json")
    return card_set
