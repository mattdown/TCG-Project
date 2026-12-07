from pathlib import Path

import torch
from torch import nn

from src.agents.base import Agent
from src.game.actions import Action
from src.game.engine import Game
from src.graph.encode import hide_aspects, observe
from src.model.common import segment_ptr
from src.model.registry import load_model


class NeuralAgent(Agent):
    name = "neural"

    def __init__(self, net: nn.Module, device: str = "cpu", greedy: bool = True, name: str | None = None,
                 aspects: bool = True):
        self.net = net
        self.device = device
        self.greedy = greedy
        self.aspects = aspects  # False hides the aspect features (an ablation)
        if name:
            self.name = name

    @classmethod
    def from_checkpoint(cls, path, device: str = "cpu", greedy: bool = True, aspects: bool = True) -> "NeuralAgent":
        return cls(load_model(path, device), device, greedy, name=Path(path).stem + ("" if aspects else "-noaspect"),
                   aspects=aspects)

    def _observe(self, game: Game, player: int):
        obs = observe(game, player)
        if not self.aspects:
            hide_aspects(obs.encoded)
        return obs

    def choose(self, game: Game) -> Action:
        obs = self._observe(game, game.state.decision_player)
        self.net.eval()
        with torch.no_grad():
            logits, _, _ = self.net(self.net.collate([obs.encoded]).to(self.device))
        index = int(logits.argmax()) if self.greedy else int(torch.multinomial(logits.softmax(-1), 1))
        return obs.actions[index]

    def choose_many(self, games: list[Game]) -> list[Action]:
        """`choose` for many games with one forward pass, each seen by its own decision player. Greedy
        play picks what `choose` would (the batched graphs don't touch each other); sampling draws in
        game order."""
        if not games:
            return []
        observations = [self._observe(g, g.state.decision_player) for g in games]
        self.net.eval()
        with torch.no_grad():
            logits, index, _ = self.net(self.net.collate([o.encoded for o in observations]).to(self.device))
        ptr = segment_ptr(index, len(games)).tolist()
        picks = []
        for k, obs in enumerate(observations):
            part = logits[ptr[k]:ptr[k + 1]]
            picks.append(obs.actions[int(part.argmax()) if self.greedy else int(torch.multinomial(part.softmax(-1), 1))])
        return picks

    def value(self, game: Game, player: int) -> float:
        """The network's estimate of player's chance to win, in [-1, 1]."""
        obs = self._observe(game, player)
        self.net.eval()
        with torch.no_grad():
            _, _, value = self.net(self.net.collate([obs.encoded]).to(self.device))
        return float(value[0])
