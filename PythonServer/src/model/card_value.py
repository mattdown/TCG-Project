"""The cost model's network (src/cards/cost_model.py): one value per card, from the card alone.

A card node (its static features, as the gameplay GNN's) and its ability nodes (the same encoding as
in play, src/graph/abilities.py), joined only by the card's own edges (part_of, next, uses), so a
card's value can't depend on the deck around it: deck context is the price loop's job. GATv2 message
passing per edge type with residuals and layer norm, as the deck surrogate's GNN; then a scalar.

CurveNet is the one deck-level term beside it: a value for a deck's mana curve (the share of its
cards at each cost), so the model can learn what no sum of card values can, such as one or two
dear finishers helping a deck and many hurting it.
"""
import numpy as np
import torch
import torch.nn.functional as F
from torch import nn
from torch_geometric.data import HeteroData
from torch_geometric.nn import GATv2Conv, HeteroConv

from src.cards.schema import Card
from src.graph.abilities import NODE_DIM, CardAbilityGraph, card_ability_graph
from src.graph.encode import CARD_STATIC_FEATURES, card_static_features
from src.model.common import mlp

CARD_VALUE_FEATURES = (*CARD_STATIC_FEATURES, "action")
CARD_DIM = len(CARD_VALUE_FEATURES)
EDGES = {  # name: (forward, reverse)
    "part_of": (("ability", "part_of", "card"), ("card", "has_part", "ability")),
    "next": (("ability", "next", "ability"), ("ability", "prev", "ability")),
    "uses": (("ability", "uses", "ability"), ("ability", "used_by", "ability")),
}
EDGE_TYPES = tuple(et for pair in EDGES.values() for et in pair)


def card_features(card: Card) -> np.ndarray:
    return np.concatenate([card_static_features(card), [card.type == "action"]]).astype(np.float32)


def card_batch(cards: list[Card], graphs: list[CardAbilityGraph] | None = None) -> HeteroData:
    """The cards as one graph, each card with its own ability nodes. `graphs` saves recompiling
    abilities when only stats change."""
    graphs = graphs if graphs is not None else [card_ability_graph(c) for c in cards]
    feats, part_of, nxt, uses, offset = [], [], [], [], 0
    for i, g in enumerate(graphs):
        m = len(g.features)
        if not m:
            continue
        feats.append(g.features)
        part_of.append(np.stack([offset + np.arange(m), np.full(m, i)]))
        nxt.append(g.next + offset)
        uses.append(g.uses + offset)
        offset += m

    def cat(parts):
        return torch.from_numpy(np.concatenate(parts, axis=1).astype(np.int64)) if parts else torch.zeros((2, 0), dtype=torch.long)

    data = HeteroData()
    data["card"].x = torch.from_numpy(np.stack([card_features(c) for c in cards]))
    data["ability"].x = torch.from_numpy(np.concatenate(feats) if feats else np.zeros((0, NODE_DIM), dtype=np.float32))
    for name, edges in (("part_of", cat(part_of)), ("next", cat(nxt)), ("uses", cat(uses))):
        forward, reverse = EDGES[name]
        data[forward].edge_index = edges
        data[reverse].edge_index = edges.flip(0)
    return data


class CardValueNet(nn.Module):
    def __init__(self, hidden: int = 64, num_layers: int = 3, heads: int = 4):
        super().__init__()
        self.hparams = {"hidden": hidden, "num_layers": num_layers, "heads": heads}
        self.card_in = mlp(CARD_DIM, hidden, hidden)
        self.ability_in = mlp(NODE_DIM, hidden, hidden)
        self.convs = nn.ModuleList(
            HeteroConv({et: GATv2Conv(hidden, hidden // heads, heads=heads, add_self_loops=False)
                        for et in EDGE_TYPES}, aggr="sum")
            for _ in range(num_layers))
        self.norms = nn.ModuleList(nn.ModuleDict({nt: nn.LayerNorm(hidden) for nt in ("card", "ability")})
                                   for _ in range(num_layers))
        self.value_head = mlp(hidden, hidden, 1)

    def forward(self, batch: HeteroData) -> torch.Tensor:
        """One value per card node: [number of cards]."""
        x = {"card": self.card_in(batch["card"].x), "ability": self.ability_in(batch["ability"].x)}
        edges = {et: e for et, e in batch.edge_index_dict.items() if e.size(1)}
        for conv, norms in zip(self.convs, self.norms):
            out = conv(x, edges) if edges else {}
            x = {nt: norms[nt](h + F.relu(out[nt])) if nt in out else norms[nt](h) for nt, h in x.items()}
        return self.value_head(x["card"]).squeeze(-1)


CURVE_BINS = 11  # costs 0 to 10


def deck_curve(costs: list[int]) -> np.ndarray:
    """The share of a deck's cards at each cost."""
    out = np.zeros(CURVE_BINS, dtype=np.float32)
    for c in costs:
        out[min(max(c, 0), CURVE_BINS - 1)] += 1
    return out / max(1, len(costs))


class CurveNet(nn.Module):
    def __init__(self, hidden: int = 32):
        super().__init__()
        self.hparams = {"hidden": hidden}
        self.body = mlp(CURVE_BINS, hidden, 1)

    def forward(self, curves: torch.Tensor) -> torch.Tensor:
        """One value per curve: [..., CURVE_BINS] → [...]."""
        return self.body(curves).squeeze(-1)
