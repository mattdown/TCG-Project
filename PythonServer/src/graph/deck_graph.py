"""Deck graphs for the deck surrogate (docs/stage-2-research-plan.md, section 4D).

One deck, or two in a matchup, as a graph the surrogate GNN reads once: no game state, only what
the decks hold and how their cards relate.

Nodes:
  card     each distinct card of a deck (a card in both decks is two nodes): what it is, as the
           gameplay GNN's card features, plus how many copies, unit or action, neutral or class
  ability  the steps of its abilities, the same encoding as in play (src/graph/abilities.py)
  deck     one per deck: its cost curve and shares

Edges, each with its reverse so information flows both ways:
  part_of        ability node → its card
  next, uses     inside a card's abilities, as in play
  matches_own    an ability node with a filter → every card of its own deck the filter could pick
  matches_enemy  … → every card of the other deck it could pick
  in_deck        card → its deck
  opposes        deck → the other deck

"Could pick" is the static part of the engine's filter (Game.matches): owner, card type, job,
cost and printed keywords; zones, damage and "played this turn" depend on the game, so they're
left to the ability node's own features. So a job payoff links to its job's units, a lord to the
units it buffs, a discount to what it discounts and removal to the enemy units: the relations come
from the filters' shape, never from rules about particular cards. Card IDs never reach the model.
"""
from collections import Counter
from dataclasses import dataclass

import numpy as np
import torch
from torch_geometric.data import HeteroData

from src.cards.schema import Card, CardSet
from src.graph.abilities import NODE_DIM, card_ability_graph
from src.graph.encode import CARD_STATIC_FEATURES, card_static_features

DECK_CARD_FEATURES = (*CARD_STATIC_FEATURES, "copies", "action", "neutral")
CURVE = (1, 2, 3, 4, 5, 6, 7)  # cost buckets: up to 1, 2, …, 7 or more
DECK_FEATURES = ("mean_cost", "actions", "neutrals", *(f"curve_{c}" for c in CURVE))
CARD_DIM, DECK_DIM = len(DECK_CARD_FEATURES), len(DECK_FEATURES)

NODE_TYPES = ("card", "ability", "deck")
EDGES = {  # name: ((forward), (reverse))
    "part_of": (("ability", "part_of", "card"), ("card", "has_part", "ability")),
    "next": (("ability", "next", "ability"), ("ability", "prev", "ability")),
    "uses": (("ability", "uses", "ability"), ("ability", "used_by", "ability")),
    "matches_own": (("ability", "matches_own", "card"), ("card", "matched_by_own", "ability")),
    "matches_enemy": (("ability", "matches_enemy", "card"), ("card", "matched_by_enemy", "ability")),
    "in_deck": (("card", "in_deck", "deck"), ("deck", "has_card", "card")),
}
EDGE_TYPES = (*(et for pair in EDGES.values() for et in pair), ("deck", "opposes", "deck"))


@dataclass
class DeckGraph:
    """One deck or a matchup (decks 0 and 1), with edges in local indices."""
    card_x: np.ndarray  # [N, CARD_DIM]
    card_deck: np.ndarray  # [N] which deck
    copies: np.ndarray  # [N]
    node_x: np.ndarray  # [M, NODE_DIM]
    deck_x: np.ndarray  # [D, DECK_DIM]
    edges: dict[str, np.ndarray]  # name in EDGES (and "opposes") → [2, E]


def _pairs(edges) -> np.ndarray:
    return np.array(edges, dtype=np.int64).reshape(-1, 2).T.copy()


class DeckEncoder:
    """Turns decks of one card set into deck graphs. Everything about single cards (features,
    ability graphs, and which cards of the set each filter could pick) is worked out once here."""

    def __init__(self, card_set: CardSet):
        self.cards: list[Card] = list(card_set.cards)
        self.index = {c.id: i for i, c in enumerate(self.cards)}
        n = len(self.cards)
        cost = np.array([c.cost for c in self.cards])
        unit = np.array([c.type == "unit" for c in self.cards])
        traits = {t for c in self.cards for t in c.traits}
        trait_mask = {t: np.array([t in c.traits for c in self.cards]) for t in traits}
        keywords = {k for c in self.cards for k, _ in c.keywords}
        keyword_mask = {k: np.array([c.keyword(k) > 0 for c in self.cards]) for k in keywords}
        none = np.zeros(n, dtype=bool)

        def could_pick(f: dict) -> np.ndarray:
            kind = f.get("type", "unit")
            mask = np.ones(n, dtype=bool) if kind == "any" else (unit if kind == "unit" else ~unit)
            if "trait" in f:
                mask = mask & trait_mask.get(f["trait"], none)
            if "cost_max" in f:
                mask = mask & (cost <= f["cost_max"])
            if "keyword" in f:
                mask = mask & keyword_mask.get(f["keyword"], none)
            return mask

        self.card_x = np.stack([np.concatenate([card_static_features(c), [0.0, c.type == "action", not c.aspects]])
                                for c in self.cards]).astype(np.float32)
        self.graphs = [card_ability_graph(c) for c in self.cards]
        # per card: (local node, owner, the cards of the set it could pick, the filter's not_this)
        self.filters = [[(local, f.get("owner", "any"), could_pick(f), bool(f.get("not_this")))
                         for local, f in g.filters] for g in self.graphs]

    def deck_features(self, deck) -> np.ndarray:
        cards = [self.cards[self.index[i]] for i in deck]
        costs = np.array([c.cost for c in cards])
        bucket = np.clip(costs, CURVE[0], CURVE[-1])
        curve = [np.mean(bucket == c) for c in CURVE]
        return np.array([costs.mean() / 10, np.mean([c.type == "action" for c in cards]),
                         np.mean([not c.aspects for c in cards]), *curve], dtype=np.float32)

    def encode(self, deck_a, deck_b=None) -> DeckGraph:
        decks = [deck_a] if deck_b is None else [deck_a, deck_b]
        sides = []  # per deck: (set indices of its distinct cards, copies, first card node)
        start = 0
        for deck in decks:
            counts = Counter(self.index[i] for i in deck)
            idx = np.array(sorted(counts), dtype=np.int64)
            sides.append((idx, np.array([counts[i] for i in idx]), start))
            start += len(idx)
        card_idx = np.concatenate([s[0] for s in sides])
        copies = np.concatenate([s[1] for s in sides]).astype(np.float32)
        card_x = self.card_x[card_idx].copy()
        card_x[:, CARD_DIM - 3] = copies / 2
        card_deck = np.concatenate([np.full(len(s[0]), d, dtype=np.int64) for d, s in enumerate(sides)])

        feats, part_of, nxt, uses, own, enemy = [], [], [], [], [], []
        offset = 0
        for node, (i, d) in enumerate(zip(card_idx, card_deck)):
            g = self.graphs[i]
            m = len(g.features)
            if not m:
                continue
            feats.append(g.features)
            part_of.append(np.stack([offset + np.arange(m), np.full(m, node)]))
            nxt.append(g.next + offset)
            uses.append(g.uses + offset)
            for local, owner, mask, not_this in self.filters[i]:
                for t, (idx, n_copies, first) in enumerate(sides):
                    if owner != "any" and (t == d) != (owner == "you"):
                        continue
                    hits = np.flatnonzero(mask[idx])
                    if not_this and t == d:  # "another": the card itself only counts with a second copy
                        hits = hits[(idx[hits] != i) | (n_copies[hits] > 1)]
                    pairs = np.stack([np.full(len(hits), offset + local), first + hits])
                    (own if t == d else enemy).append(pairs)
            offset += m

        def cat(parts):
            return np.concatenate(parts, axis=1).astype(np.int64) if parts else np.zeros((2, 0), dtype=np.int64)

        n_decks = len(decks)
        edges = {"part_of": cat(part_of), "next": cat(nxt), "uses": cat(uses), "matches_own": cat(own),
                 "matches_enemy": cat(enemy), "in_deck": np.stack([np.arange(len(card_idx)), card_deck]),
                 "opposes": _pairs([(0, 1), (1, 0)]) if n_decks == 2 else np.zeros((2, 0), dtype=np.int64)}
        return DeckGraph(card_x, card_deck, copies,
                         np.concatenate(feats) if feats else np.zeros((0, NODE_DIM), dtype=np.float32),
                         np.stack([self.deck_features(d) for d in decks]), edges)


def _edges(pairs: np.ndarray) -> torch.Tensor:
    return torch.from_numpy(np.ascontiguousarray(pairs, dtype=np.int64)).view(2, -1)


def collate_decks(graphs: list[DeckGraph]) -> HeteroData:
    """One batched HeteroData. deck.ptr gives each graph's first deck node (2 per matchup)."""
    n_cards = np.array([len(g.card_x) for g in graphs])
    n_nodes = np.array([len(g.node_x) for g in graphs])
    n_decks = np.array([len(g.deck_x) for g in graphs])
    ptr = {t: np.concatenate([[0], np.cumsum(n)]) for t, n in (("card", n_cards), ("ability", n_nodes),
                                                                 ("deck", n_decks))}
    data = HeteroData()
    data["card"].x = torch.from_numpy(np.concatenate([g.card_x for g in graphs]))
    data["card"].copies = torch.from_numpy(np.concatenate([g.copies for g in graphs]))
    data["card"].deck = torch.from_numpy(np.concatenate([g.card_deck + ptr["deck"][b] for b, g in enumerate(graphs)]))
    data["ability"].x = torch.from_numpy(np.concatenate([g.node_x for g in graphs]).astype(np.float32))
    data["deck"].x = torch.from_numpy(np.concatenate([g.deck_x for g in graphs]))
    for t in NODE_TYPES:
        data[t].num_nodes = int(ptr[t][-1])
        data[t].ptr = torch.from_numpy(ptr[t].astype(np.int64))
    for name, (forward, reverse) in {**EDGES, "opposes": (("deck", "opposes", "deck"), None)}.items():
        src_t, _, dst_t = forward
        shifted = [g.edges[name] + np.array([[ptr[src_t][b]], [ptr[dst_t][b]]]) for b, g in enumerate(graphs)]
        pairs = np.concatenate(shifted, axis=1) if shifted else np.zeros((2, 0), dtype=np.int64)
        data[forward].edge_index = _edges(pairs)
        if reverse:
            data[reverse].edge_index = _edges(pairs[::-1])
    return data
