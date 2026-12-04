"""Heterogeneous GNN policy-value network.

1. Card encoder: static card features → card embedding.
2. Message passing: GATv2 attention per edge type, with residuals and layer norm.
3. Policy head: each legal action is [action | actor | target | context | option | global]
   embeddings concatenated into one vector and scored. The action slot is the action type's
   embedding plus a projection of its outcome features (what it would do). Context is the ability
   node being decided, option the first node of a choose-one option. Unused slots get a learned
   "empty" vector.
4. Value head: win probability for the observing player, in [-1, 1].
"""
import torch
import torch.nn.functional as F
from torch import nn
from torch_geometric.data import Batch
from torch_geometric.nn import GATv2Conv, HeteroConv

from src.game.actions import ActionType
from src.graph.abilities import NODE_INPUT_DIM
from src.graph.builder import EDGE_TYPES, NODE_TYPES, collate_hetero
from src.graph.encode import CARD_DYNAMIC_DIM, CARD_STATIC_DIM, GLOBAL_DIM, OUTCOME_DIM, PLAYER_DIM, EncodedObs
from src.model.common import mlp


class GNNNet(nn.Module):
    arch = "gnn"

    def __init__(self, hidden: int = 128, num_layers: int = 4, heads: int = 4):
        super().__init__()
        self.hparams = {"hidden": hidden, "num_layers": num_layers, "heads": heads}
        self.card_encoder = mlp(CARD_STATIC_DIM, hidden, hidden)
        self.card_in = nn.Linear(hidden + CARD_DYNAMIC_DIM, hidden)
        self.player_in = nn.Linear(PLAYER_DIM, hidden)
        self.global_in = nn.Linear(GLOBAL_DIM, hidden)
        self.ability_in = mlp(NODE_INPUT_DIM, hidden, hidden)
        self.convs = nn.ModuleList(
            HeteroConv({et: GATv2Conv(hidden, hidden // heads, heads=heads, add_self_loops=False)
                        for et in EDGE_TYPES}, aggr="sum")
            for _ in range(num_layers))
        self.norms = nn.ModuleList(nn.ModuleDict({nt: nn.LayerNorm(hidden) for nt in NODE_TYPES})
                                   for _ in range(num_layers))
        self.action_type_emb = nn.Embedding(len(ActionType), hidden)
        self.outcome_in = nn.Linear(OUTCOME_DIM, hidden)
        self.empty_slot = nn.Parameter(torch.zeros(4, hidden))
        self.policy_head = mlp(6 * hidden, hidden, 1)
        self.value_head = mlp(3 * hidden, hidden, 1)

    @staticmethod
    def collate(observations: list[EncodedObs]) -> Batch:
        return collate_hetero(observations)

    def node_states(self, batch: Batch, messages: list | None = None) -> list[dict[str, torch.Tensor]]:
        """Every node's embedding by node type: the input projection, then after each layer.

        With a `messages` list, also appends one dict per layer for the client's GNN overlay:
        edge type → (its summed message into each destination node, edge_index, attention per
        edge averaged over the heads).
        """
        card = batch["card"]
        x = {
            "card": self.card_in(torch.cat([self.card_encoder(card.x_static), card.x_dynamic], dim=-1)),
            "player": self.player_in(batch["player"].x),
            "global": self.global_in(batch["global"].x),
            "ability": self.ability_in(batch["ability"].x),
        }
        states = [x]
        for conv, norms in zip(self.convs, self.norms):
            out = conv(x, batch.edge_index_dict) if messages is None else self._conv_messages(conv, x, batch, messages)
            x = {nt: norms[nt](h + F.relu(out[nt])) if nt in out else h for nt, h in x.items()}
            states.append(x)
        return states

    def forward(self, batch: Batch) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        card = batch["card"]
        x = self.node_states(batch)[-1]

        actions = batch["action"]
        offset = card.ptr[actions.batch]
        node_offset = batch["ability"].ptr[actions.batch]
        slots = [self._slot(x["card"], actions.actor, offset, 0), self._slot(x["card"], actions.target, offset, 1),
                 self._slot(x["ability"], actions.context, node_offset, 2),
                 self._slot(x["ability"], actions.option, node_offset, 3)]
        action_in = torch.cat([self.action_embedding(actions.type, actions.outcome), *slots, x["global"][actions.batch]],
                              dim=-1)
        logits = self.policy_head(action_in).squeeze(-1)

        hidden = x["player"].size(-1)
        players = x["player"].view(-1, 2, hidden)  # the observing player is always node 0
        value = torch.tanh(self.value_head(torch.cat([x["global"], players[:, 0], players[:, 1]], dim=-1)))
        return logits, actions.batch, value.squeeze(-1)

    def action_embedding(self, action_type: torch.Tensor, outcome: torch.Tensor) -> torch.Tensor:
        """The action slot: what kind of action, plus what it would do."""
        return self.action_type_emb(action_type) + self.outcome_in(outcome)

    @staticmethod
    def _conv_messages(conv: HeteroConv, x: dict, batch: Batch, messages: list) -> dict[str, torch.Tensor]:
        """HeteroConv's sum over edge types, done by hand to keep each type's message and attention."""
        out, layer = {}, {}
        for edge_type, gat in conv.convs.items():
            src, _, dst = edge_type
            edge_index = batch.edge_index_dict[edge_type]
            h, (edge_index, alpha) = gat((x[src], x[dst]), edge_index, return_attention_weights=True)
            layer[edge_type] = (h, edge_index, alpha.mean(-1))
            out[dst] = out[dst] + h if dst in out else h
        messages.append(layer)
        return out

    def _slot(self, h: torch.Tensor, local_idx: torch.Tensor, offset: torch.Tensor, slot: int) -> torch.Tensor:
        used = local_idx >= 0
        if h.size(0) == 0:
            return self.empty_slot[slot].expand(local_idx.size(0), -1)
        gathered = h[torch.where(used, local_idx + offset, 0)]
        return torch.where(used[:, None], gathered, self.empty_slot[slot])
