"""The deck surrogate's networks (src/graph/deck_graph.py for the graph).

Both read the same inputs and have the same heads; only the middle differs:
  gnn   GATv2 message passing over the deck graph (per edge type, residual and layer norm, as
        the gameplay GNN), so a card's embedding hears its abilities, what they could pick in
        both decks and its deck
  sets  Deep Sets, the baseline: each card's embedding plus the mean of its ability nodes', with
        no edges between cards or decks

A deck's embedding is its deck node with the copy-weighted mean of its cards. Heads:
  matchup  deck A's win probability against B as a logit g(A, B) − g(B, A), so the two
           directions of a matchup always add up to 1 and A against itself is even
  profile  one deck alone: its fitness against the search's field and its style measures,
           standardised (PROFILE)
"""
import torch
import torch.nn.functional as F
from torch import nn
from torch_geometric.nn import GATv2Conv, HeteroConv
from torch_geometric.utils import scatter

from src.deck_search.map_elites import STYLE_MEASURES
from src.graph.abilities import NODE_DIM
from src.graph.deck_graph import CARD_DIM, DECK_DIM, EDGE_TYPES, NODE_TYPES
from src.model.common import mlp

PROFILE = ("fitness", *STYLE_MEASURES)


class DeckSurrogateNet(nn.Module):
    def __init__(self, arch: str = "gnn", hidden: int = 64, num_layers: int = 3, heads: int = 4):
        super().__init__()
        if arch not in ("gnn", "sets"):
            raise ValueError(f"unknown deck surrogate {arch!r}: gnn or sets")
        self.arch = arch
        self.hparams = {"arch": arch, "hidden": hidden, "num_layers": num_layers, "heads": heads}
        self.card_in = mlp(CARD_DIM, hidden, hidden)
        self.ability_in = mlp(NODE_DIM, hidden, hidden)
        self.deck_in = mlp(DECK_DIM, hidden, hidden)
        if arch == "gnn":
            self.convs = nn.ModuleList(
                HeteroConv({et: GATv2Conv(hidden, hidden // heads, heads=heads, add_self_loops=False)
                            for et in EDGE_TYPES}, aggr="sum")
                for _ in range(num_layers))
            self.norms = nn.ModuleList(nn.ModuleDict({nt: nn.LayerNorm(hidden) for nt in NODE_TYPES})
                                       for _ in range(num_layers))
        else:
            self.card_out = mlp(2 * hidden, hidden, hidden)
        self.deck_out = mlp(2 * hidden, hidden, hidden)
        self.matchup_head = mlp(3 * hidden, hidden, 1)
        self.profile_head = mlp(hidden, hidden, len(PROFILE))

    def decks(self, batch) -> torch.Tensor:
        """Every deck node's embedding: [number of decks in the batch, hidden]."""
        x = {"card": self.card_in(batch["card"].x), "ability": self.ability_in(batch["ability"].x),
             "deck": self.deck_in(batch["deck"].x)}
        if self.arch == "gnn":
            for conv, norms in zip(self.convs, self.norms):
                out = conv(x, batch.edge_index_dict)
                x = {nt: norms[nt](h + F.relu(out[nt])) if nt in out else h for nt, h in x.items()}
            cards = x["card"]
        else:
            part_of = batch["ability", "part_of", "card"].edge_index
            abilities = scatter(x["ability"][part_of[0]], part_of[1], dim=0, dim_size=x["card"].size(0), reduce="mean")
            cards = self.card_out(torch.cat([x["card"], abilities], dim=-1))
        copies = batch["card"].copies[:, None]
        n_decks = x["deck"].size(0)
        pooled = scatter(cards * copies, batch["card"].deck, dim=0, dim_size=n_decks, reduce="sum")
        pooled = pooled / scatter(copies, batch["card"].deck, dim=0, dim_size=n_decks, reduce="sum").clamp(min=1)
        return self.deck_out(torch.cat([x["deck"], pooled], dim=-1))

    def matchup_logit(self, a: torch.Tensor, b: torch.Tensor) -> torch.Tensor:
        g = lambda u, v: self.matchup_head(torch.cat([u, v, u * v], dim=-1)).squeeze(-1)
        return g(a, b) - g(b, a)

    def matchups(self, batch) -> torch.Tensor:
        """Logits of deck 0 beating deck 1, one per matchup graph in the batch."""
        z = self.decks(batch).view(-1, 2, self.hparams["hidden"])
        return self.matchup_logit(z[:, 0], z[:, 1])

    def profiles(self, batch) -> torch.Tensor:
        """Standardised PROFILE values, one row per single-deck graph in the batch."""
        return self.profile_head(self.decks(batch))
