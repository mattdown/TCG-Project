"""MAP-Elites over decks (Fontaine et al. 2019; docs/stage-2-research-plan.md section 4A).

The archive keeps the best deck in each cell of a grid over behaviour descriptors, so the search
maps the space of *different* strong decks instead of converging on one. A deck is a sorted tuple
of card IDs. Its fitness is the average hero-health difference at the end of its games against a
fixed field (random decks, or decks drawn from a metagame's mix), played in both seats; its
descriptors are measured from the same games (`MEASURES`).

The map (Space) works on the six style measures, one per play style, each in standard deviations
from a reference: the start decks' mean when there are any (in the price loop, the metagame
table's decks against the mix), else the first random decks', or a fixed one (`Config.reference`).
Three maps:
  ring  the default: the six summed as vectors 60 degrees apart in the ring's order
        (src/cards/classes.py); the angle is the deck's play style and the radius how strongly it
        leans to it; cells are 30-degree sectors times radius bands. A 2-D picture: it keeps 30-46%
        of the six measures' variance (results.md, 2026-12-02);
  cvt   the six measures themselves: cells are the nearest of `cells` centroids in 6-D (a centroidal
        Voronoi tessellation, Vassiliades et al. 2017), found by k-means over the decks seen;
  grid  a grid over chosen measures.
Boundaries slide: every `slide_every` evaluations the radius bands, the centroids (warm-started)
or the grid's cuts are set from every deck evaluated so far, and the archive is rebuilt from the
whole history, because decks bunch up and even cells waste most of the map. Evaluations run in
batches across worker processes; a batch's parents are picked from the archive as it was when the
batch started.
"""
import math
import multiprocessing as mp
import random
from collections import Counter
from dataclasses import asdict, dataclass, field

import numpy as np

from src.agents.match import play_many
from src.cards.schema import Card, CardSet
from src.game.decks import CLASS_SHARE, MAX_COPIES, deck_class, has_classes, random_deck
from src.game.terms import ASPECTS
from src.game.engine import Game
from src.game.state import Zone

Deck = tuple[str, ...]

# What a deck's games measure, each usable as a behaviour axis. STYLE_MEASURES are one per play
# style, in the ring's order (src/cards/classes.py): the "ring" axes project them onto it.
STYLE_MEASURES = ("aggro", "swarm", "growth", "fortress", "control", "spells")
MEASURES = ("cost", "hero_share", "turns", "action_share", *STYLE_MEASURES)
# 2 (2026-12-07): every style a rate per turn of yours, in stat points where it adds different things
# (stage-2-research-plan.md, I2). Maps record it; measures of different versions don't compare.
MEASURES_VERSION = 2
MANA = 2  # stat points a mana is worth, as the prices count it


@dataclass
class Config:
    budget: int = 10_000  # evaluations in all
    initial: int = 200  # random decks first
    opponents: int = 16  # field decks, each played in both seats (8 overfit the field more)
    axes: tuple[str, ...] = ("ring",)  # ("ring",) or ("cvt",): the style measures (Space); else measures for a grid
    cells: int = 200  # cvt: centroids (per class, with per_class)
    reference: dict | None = None  # ring / cvt: fixed (mean, sd) per style measure instead of calibrating one
    grid: int = 10  # cells per axis (grid axes)
    sectors: int = 12  # ring: 30-degree sectors, one centred on each style and one between each neighbouring pair
    rings: int = 8  # ring: radius bands, sliding like the grid's boundaries
    per_class: bool = False  # class sets: an archive per class instead of one shared map
    slide_every: int = 100
    batch: int = 64  # evaluations per batch (parents come from the archive as it was before it)
    fixed_seeds: bool = False  # the same game seeds for every deck (less noise, but the search can fit the deals)
    seed: int = 0


@dataclass
class Evaluation:
    deck: Deck
    fitness: float
    measures: dict[str, float]
    parent: int | None = None
    swaps: int = 0
    vs: list[float] | None = None  # the hero-health difference against each field deck (the fitness is their mean)
    predicted: float | None = None  # the surrogate's fitness for it, when a surrogate proposed it


@dataclass
class Result:
    config: Config
    cuts: list[list[float]]
    archive: dict[tuple, int]  # cell (with the deck's class first in a class set) -> index of its elite in history
    history: list[Evaluation] = field(default_factory=list)
    classes: bool = False  # one archive per class: cells are (class, *cell)
    space: "Space | None" = None

    def elites(self) -> list[tuple[tuple[int, ...], Evaluation]]:
        return sorted((cell, self.history[i]) for cell, i in self.archive.items())

    def stats(self) -> dict:
        fit = [e.fitness for _, e in self.elites()]
        groups = len({cell[0] for cell in self.archive}) if self.classes else 1
        return {"evaluations": len(self.history), "elites": len(fit),
                "coverage": round(len(fit) / (groups * self.space.size()), 3) if self.space else None,
                "qd_score": round(sum(f + 30 for f in fit), 1),  # fitness shifted to be positive (hero health 30)
                "best": max(fit), "mean_elite": round(sum(fit) / len(fit), 2)}

    def to_json(self) -> dict:
        styled = self.space is not None and self.space.styled
        cvt = styled and self.space.kind == "cvt"

        def place(e: Evaluation) -> dict:
            if not styled:
                return {}
            ring = dict(zip(("angle", "radius"), ring_point(e.measures, self.space.reference)))
            return {**ring, "point": [round(v, 4) for v in self.space.point(e)]} if cvt else ring

        return {"config": asdict(self.config), "measures_version": MEASURES_VERSION, "cuts": self.cuts, "stats": self.stats(),
                "reference": self.space.reference if styled else None,
                **({"centroids": np.round(self.space.centroids, 4).tolist()} if cvt else {}),
                "elites": [{"cell": list(cell[1:] if self.classes else cell), "fitness": e.fitness,
                            "measures": e.measures, "deck": list(e.deck), **place(e)}
                           for cell, e in self.elites()]}


# ---------------------------------------------------------------------- decks
NEUTRAL_PICK = 1 - CLASS_SHARE  # a class deck's mutations: share of new cards from the neutrals


def deck_of(cards: list[Card]) -> Deck:
    return tuple(sorted(c.id for c in cards))


def mutate(deck: Deck, pools: list[list[str]], rng: random.Random,
           weights: list[float] | None = None) -> tuple[Deck, int]:
    """Swaps k cards for k others, k geometric (1 half the time), keeping MAX_COPIES. Each new card
    comes from one of `pools` picked by `weights` (evenly by default), not by pool size, so the
    search isn't pushed towards whichever group is bigger. With two pools (a class's, then the
    neutrals) the child keeps at least one class card, so a class deck never turns into an
    all-neutral one. Without selection a deck's share of each pool drifts to its weight, so class
    decks pick the neutrals with NEUTRAL_PICK, the share random class decks start with (results.md,
    2026-11-23: at even odds decks drifted from 37% neutral to 50% while neutrals didn't win more)."""
    k = 1
    while rng.random() < 0.5 and k < len(deck):
        k += 1
    while True:
        cards = list(deck)
        out = {cards.pop(rng.randrange(len(cards))) for _ in range(k)}
        copies = Counter(cards)
        while len(cards) < len(deck):
            c = rng.choice(rng.choices(pools, weights)[0] if weights else rng.choice(pools))
            if copies[c] < MAX_COPIES and c not in out:
                cards.append(c)
                copies[c] += 1
        if len(pools) < 2 or not set(cards).isdisjoint(pools[0]):
            return tuple(sorted(cards)), k


def field_decks(card_set: CardSet, opponents: int, seed: int) -> list[Deck]:
    """The fixed field: random decks drawn as self-play draws them."""
    return [deck_of(random_deck(card_set, random.Random(seed * 1000 + n))) for n in range(opponents)]


# ---------------------------------------------------------------------- evaluation

class Tally:
    """One player's style measures over a game, from the rules' own step records. Each style is a
    total over the game that `play` turns into a rate per turn of this player's (stage-2 plan, I2)."""

    def __init__(self, seat: int):
        self.seat = seat
        self.hero = self.units = 0  # damage dealt to the enemy hero / enemy units (plain hero_share)
        self.entered = 0  # swarm: your units that entered play, played or summoned
        self.grown = 0  # growth: stat bonuses on your units and 2 a gained crystal, summed over your turn ends
        self.crystals = 0  # crystals gained by abilities so far
        self.saved = 0  # growth: mana discounts saved
        self.held = 0  # fortress: healing, damage Guards took, damage Armor prevented
        self.taken = 0  # control: stat points abilities took from enemy units (stat losses summed over
        # your turn ends, like growth's bonuses), and discards
        self.drawn = 0  # spells: cards drawn by abilities
        self.ends = 0  # your turn ends

    def step(self, game: Game, result, before_active: int):
        me, them = self.seat, 1 - self.seat
        owner = lambda uid: game.card(uid).owner
        self.hero += result.hero_damage.get(them, 0)
        self.units += sum(d for uid, d in result.damage.items() if owner(uid) == them)
        self.crystals += result.crystals.get(me, 0)
        if result.moves and (m := result.moves[0]).owner == me and m.source == Zone.HAND \
                and m.dest in (Zone.PLAY, Zone.DISCARD) and game.card(m.uid).played_turn == game.state.turn:
            self.saved += max(0, game.card(m.uid).card.cost - result.mana_spent.get(me, 0))  # a play
        self.entered += sum(m.owner == me and m.source == Zone.HAND and m.dest == Zone.PLAY for m in result.moves)
        self.entered += sum(owner(uid) == me for uid in result.summoned)
        self.held += result.hero_healed.get(me, 0) + sum(h for uid, h in result.healed.items() if owner(uid) == me)
        self.held += sum(d for uid, d in result.damage.items() if owner(uid) == me and game.keyword(uid, "guard"))
        self.held += sum(d for uid, d in result.prevented.items() if owner(uid) == me)
        if not result.attacked:  # outside combat: what abilities did to enemy units
            gone = {m.uid for m in result.moves if m.owner == them and m.source == Zone.PLAY}
            self.taken += sum(game.card(uid).card.power + game.card(uid).card.health for uid in gone)
            self.taken += sum(d for uid, d in result.damage.items() if owner(uid) == them and uid not in gone)
        self.taken += sum(game.stat(e.uid, "power") for e in result.effects if e.kind == "freeze" and owner(e.uid) == them)
        self.taken += MANA * sum(m.owner == them and m.source == Zone.HAND and m.dest == Zone.DISCARD
                                 and game.card(m.uid).played_turn != game.state.turn for m in result.moves)
        draws = sum(m.owner == me and m.source == Zone.DECK for m in result.moves)
        began = game.state.active_player == me and before_active != me  # the turn's own draw
        if result.abilities:
            self.drawn += max(0, draws - began)
        if before_active == me and game.state.active_player != me:  # the end of your turn
            mine = [c for c in game.state.cards if c.owner == me and c.zone == Zone.PLAY]
            change = lambda c: game.stat(c.uid, "power") + game.stat(c.uid, "health") - c.card.power - c.card.health
            self.grown += sum(max(0, change(c)) for c in mine) + MANA * self.crystals
            theirs = [c for c in game.state.cards if c.owner == them and c.zone == Zone.PLAY]
            self.taken += sum(max(0, -change(c)) for c in theirs)  # weaken and debuffs, while they last
            self.ends += 1


def play(deck: list[Card], field_: list[list[Card]], agents: tuple,
         seed: int) -> tuple[float, dict[str, float], list[float]]:
    """Plays the deck against each field deck in both seats: fitness, the measures (one per play
    style, STYLE_MEASURES, and a few plain ones) and the result against each field deck (matchup
    data for the deck surrogate). The style measures count both wins and losses, per turn of yours.
    The games run in lockstep (`play_many`), so a neural agent batches its decisions across them."""
    games_, tallies = [], []
    for n, rival in enumerate(field_):
        for seat in (0, 1):
            games_.append(Game(*((deck, rival) if seat == 0 else (rival, deck)), seed=seed + n, first_player=0))
            tallies.append(Tally(seat))
    play_many(games_, [agents] * len(games_), lambda i, game, result, before: tallies[i].step(game, result, before))
    health = turns = actions = played = 0
    vs = []
    for n in range(len(field_)):
        health_before = health
        for seat in (0, 1):
            game = games_[2 * n + seat]
            players = game.state.players
            health += players[seat].health - players[1 - seat].health
            turns += game.state.turn
            mine = [c for c in game.state.cards if c.owner == seat and c.played_turn is not None]
            played += len(mine)
            actions += sum(c.card.type == "action" for c in mine)
        vs.append(round((health - health_before) / 2, 2))
    games = 2 * len(field_)
    total = lambda f: sum(f(t) for t in tallies)
    ends = max(1, total(lambda t: t.ends))
    rate = lambda f: round(total(f) / ends, 3)
    hero, units = total(lambda t: t.hero), total(lambda t: t.units)
    return round(health / games, 3), {
        "cost": round(sum(c.cost for c in deck) / len(deck), 4),
        "hero_share": round(hero / max(1, hero + units), 4),
        "turns": round(turns / games, 2),
        "action_share": round(actions / max(1, played), 4),
        # one per style, on the ring's order (STYLE_MEASURES), each per turn of yours
        "aggro": round(hero / ends, 3),
        "swarm": rate(lambda t: t.entered),
        "growth": rate(lambda t: t.grown + MANA * t.saved),
        "fortress": rate(lambda t: t.held),
        "control": rate(lambda t: t.taken),
        "spells": round((actions + total(lambda t: t.drawn)) / ends, 3)}, vs


_worker: dict = {}


def make_agent(spec: str):
    """"heuristic" or a checkpoint path (the network plays greedily)."""
    if spec == "heuristic":
        from src.agents.heuristic_agent import HeuristicAgent
        return HeuristicAgent()
    from src.agents.neural_agent import NeuralAgent
    return NeuralAgent.from_checkpoint(spec)


def _init(card_set: CardSet, field_: list[Deck], agent: str):
    import torch
    torch.set_num_threads(1)
    player = make_agent(agent)  # both seats: one agent, so their decisions batch together
    by_id = {c.id: c for c in card_set.cards}
    _worker.update(by_id=by_id, field=[[by_id[i] for i in d] for d in field_],
                   agents=(player, player))


def _evaluate(job: tuple[Deck, int]) -> tuple[float, dict[str, float], list[float]]:
    deck, seed = job
    return play([_worker["by_id"][i] for i in deck], _worker["field"], _worker["agents"], seed)


class Evaluator:
    """Plays decks against the field in worker processes (or here, with workers=0)."""

    def __init__(self, card_set: CardSet, field_: list[Deck], agent: str = "heuristic", workers: int = 0,
                 seed: int = 0):
        self.seed = seed
        self.pool = None
        if workers:
            self.pool = mp.get_context("spawn").Pool(workers, _init, (card_set, field_, agent))
        else:
            _init(card_set, field_, agent)

    def __call__(self, decks: list[Deck], seeds: list[int] | None = None) -> list[tuple[float, dict, list[float]]]:
        jobs = list(zip(decks, seeds or [self.seed] * len(decks)))
        if self.pool:
            return self.pool.map(_evaluate, jobs, chunksize=max(1, len(jobs) // (4 * self.pool._processes)))
        return [_evaluate(j) for j in jobs]

    def close(self):
        if self.pool:
            self.pool.terminate()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# ---------------------------------------------------------------------- the archive

def percentile_cuts(points: np.ndarray, grid: int) -> list[list[float]]:
    """Inner boundaries per axis at the 1/grid, 2/grid, … percentiles of the points."""
    return [[float(q) for q in np.quantile(points[:, a], np.arange(1, grid) / grid)] for a in range(points.shape[1])]


def cell_of(point, cuts: list[list[float]]) -> tuple[int, ...]:
    return tuple(int(np.searchsorted(c, v, side="right")) for v, c in zip(point, cuts))


def ring_point(measures: dict[str, float], reference: dict[str, tuple[float, float]]) -> tuple[float, float]:
    """The six style measures, each in standard deviations from the reference decks' mean, summed as
    vectors 60 degrees apart in the ring's order: (angle in degrees, radius). The angle is the play
    style (0 aggro, 60 swarm, … 300 spells), the radius how strongly the deck leans to it."""
    z = [(measures[m] - reference[m][0]) / reference[m][1] for m in STYLE_MEASURES]
    x = sum(v * math.cos(math.radians(60 * i)) for i, v in enumerate(z))
    y = sum(v * math.sin(math.radians(60 * i)) for i, v in enumerate(z))
    return round(math.degrees(math.atan2(y, x)) % 360, 2), round(math.hypot(x, y), 4)


def sector(angle: float, sectors: int) -> int:
    """Sectors centred on 0 degrees (aggro) and every 360/sectors after it."""
    width = 360 / sectors
    return int(((angle + width / 2) % 360) // width)


def nearest(points: np.ndarray, centres: np.ndarray) -> np.ndarray:
    """Each point's nearest centre (index)."""
    return np.concatenate([((points[k:k + 2048, None, :] - centres[None]) ** 2).sum(-1).argmin(1)
                           for k in range(0, len(points), 2048)]) if len(points) else np.zeros(0, dtype=int)


def kmeans(points: np.ndarray, k: int, init: np.ndarray | None = None, iterations: int = 20,
           seed: int = 0) -> np.ndarray:
    """k centroids by Lloyd's algorithm, from k-means++ seeds or from `init` (warm-started, so the
    cells move a little between calibrations instead of being redrawn)."""
    rng = np.random.default_rng(seed)
    if init is not None and len(init) == k:
        centres = init.astype(float).copy()
    else:
        centres = [points[rng.integers(len(points))]]
        d2 = ((points - centres[0]) ** 2).sum(1)
        for _ in range(1, k):
            centres.append(points[rng.choice(len(points), p=d2 / d2.sum() if d2.sum() > 0 else None)])
            d2 = np.minimum(d2, ((points - centres[-1]) ** 2).sum(1))
        centres = np.array(centres, dtype=float)
    for _ in range(iterations):
        labels = nearest(points, centres)
        moved = False
        for j in range(k):
            members = points[labels == j]
            if len(members):
                mean = members.mean(0)
                moved |= not np.allclose(mean, centres[j])
                centres[j] = mean
        if not moved:
            break
    return centres


class Space:
    """Where a deck goes: ("ring",) the six style measures projected onto the ring, cut into fixed
    angle sectors and sliding radius bands; ("cvt",) the six measures themselves, cut into the cells
    of sliding centroids; or a grid over the chosen measures."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        axes = tuple(cfg.axes)
        self.kind = "ring" if axes == ("ring",) else "cvt" if axes == ("cvt",) else "grid"
        self.ring = self.kind == "ring"
        self.styled = self.kind != "grid"  # on the style measures, with a reference
        self.reference: dict[str, tuple[float, float]] = {m: tuple(v) for m, v in (cfg.reference or {}).items()}
        self.cuts: list[list[float]] = []
        self.centroids: np.ndarray | None = None

    def z(self, measures: dict[str, float]) -> tuple[float, ...]:
        """The style measures in standard deviations from the reference."""
        return tuple((measures[m] - self.reference[m][0]) / self.reference[m][1] for m in STYLE_MEASURES)

    def point(self, e: Evaluation) -> tuple[float, ...]:
        if self.ring:
            return ring_point(e.measures, self.reference)
        if self.kind == "cvt":
            return self.z(e.measures)
        return tuple(e.measures[a] for a in self.cfg.axes)

    def calibrate(self, history: list[Evaluation], first: bool = False, reference: list[Evaluation] | None = None):
        """Sets the boundaries from the decks seen so far. The first call also fixes the reference
        (unless the config gives one), from the `reference` decks or else these, so points stay
        comparable through the run."""
        if self.styled and first and not self.cfg.reference:
            for m in STYLE_MEASURES:
                values = np.array([e.measures[m] for e in (reference or history)])
                self.reference[m] = (float(values.mean()), float(values.std()) or 1.0)
        points = np.array([self.point(e) for e in history])
        if self.ring:
            self.cuts = [[], percentile_cuts(points[:, 1:], self.cfg.rings)[0]]
        elif self.kind == "cvt":
            self.centroids = kmeans(points, min(self.cfg.cells, len(points)), self.centroids, seed=self.cfg.seed)
        else:
            self.cuts = percentile_cuts(points, self.cfg.grid)

    def cell(self, e: Evaluation) -> tuple[int, ...]:
        p = self.point(e)
        if self.ring:
            return sector(p[0], self.cfg.sectors), int(np.searchsorted(self.cuts[1], p[1], side="right"))
        if self.kind == "cvt":
            return (int(nearest(np.array([p]), self.centroids)[0]),)
        return cell_of(p, self.cuts)

    def size(self) -> int:
        if self.kind == "cvt":
            return self.cfg.cells
        return self.cfg.sectors * self.cfg.rings if self.ring else self.cfg.grid ** len(self.cfg.axes)


def build_archive(history: list[Evaluation], key) -> dict:
    """The best deck for each key (a cell)."""
    archive: dict[tuple, int] = {}
    for i, e in enumerate(history):
        c = key(e)
        if c not in archive or e.fitness > history[archive[c]].fitness:
            archive[c] = i
    return archive


def map_elites(card_set: CardSet, evaluate, cfg: Config, log=print, start: list[Deck] = (),
               proposer=None) -> Result:
    """Runs the search; `evaluate` maps a list of decks (and game seeds) to (fitness, measures) for each,
    or (fitness, measures, result against each field deck).
    `start` decks are evaluated first, in place of that many of the initial random decks; two or
    more of them also set the style measures' reference (the decks they play against are the field).
    `proposer` (src/deck_search/assisted.py) picks each batch's decks instead of plain mutations of
    random elites; it's told every batch's results."""
    rng = random.Random(cfg.seed)
    ids = [c.id for c in card_set.cards]
    pool, weights, group = (lambda deck: [ids]), (lambda deck: None), None
    if has_classes(card_set):  # a deck keeps to its class: swaps come from its class or the neutrals
        by_id = {c.id: c for c in card_set.cards}
        neutral = [c.id for c in card_set.cards if not c.aspects]
        pools = {a: [[c.id for c in card_set.cards if c.aspects == (a,)], neutral] for a in ASPECTS}
        pools[None] = [neutral]
        aspect = lambda deck: deck_class([by_id[i] for i in deck])
        pool = lambda deck: pools[aspect(deck)]
        weights = lambda deck: [1 - NEUTRAL_PICK, NEUTRAL_PICK] if aspect(deck) else None
        if cfg.per_class:  # one archive per class: cells are (class, *cell)
            group = lambda deck: aspect(deck) or ""
    space = Space(cfg)
    key = (lambda e: (group(e.deck), *space.cell(e))) if group else space.cell
    history: list[Evaluation] = []

    def add(decks, parents, swaps, predicted=None):
        seeds = None if cfg.fixed_seeds else [rng.randrange(2**31) for _ in decks]
        predicted = predicted or [None] * len(decks)
        for d, p, k, y, (f, m, *vs) in zip(decks, parents, swaps, predicted, evaluate(decks, seeds)):
            history.append(Evaluation(d, f, m, p, k, vs[0] if vs else None, y))

    first = list(start) + [deck_of(random_deck(card_set, rng)) for _ in range(max(0, cfg.initial - len(start)))]
    for b in range(0, len(first), cfg.batch):
        part = first[b:b + cfg.batch]
        add(part, [None] * len(part), [0] * len(part))
    space.calibrate(history, first=True, reference=history[:len(start)] if len(start) > 1 else None)
    archive = build_archive(history, key)
    slid = len(history)
    result = lambda: Result(cfg, space.cuts, archive, history, group is not None, space)
    while len(history) < cfg.budget:
        n = min(cfg.batch, cfg.budget - len(history))
        before = len(history)
        if proposer:
            proposals = proposer.propose(archive, history, key, n, lambda d: mutate(d, pool(d), rng, weights(d)), rng)
            add(*map(list, zip(*proposals)))
            proposer.observe(history, before)
        else:
            elites = sorted(archive.values())
            parents = [rng.choice(elites) for _ in range(n)]
            children = [mutate(history[p].deck, pool(history[p].deck), rng, weights(history[p].deck)) for p in parents]
            add([d for d, _ in children], parents, [k for _, k in children])
        if len(history) - slid >= cfg.slide_every:
            space.calibrate(history)
            archive = build_archive(history, key)
            slid = len(history)
        else:
            for i in range(before, len(history)):
                c = key(history[i])
                if c not in archive or history[i].fitness > history[archive[c]].fitness:
                    archive[c] = i
        if log and (len(history) // 1000) > (before // 1000):
            s = result().stats()
            log(f"{len(history):6} evaluations | {s['elites']} elites | best {s['best']:+.2f} "
                f"| mean elite {s['mean_elite']:+.2f} | QD {s['qd_score']}"
                + (f" | {proposer.report()}" if proposer else ""))
    return result()
