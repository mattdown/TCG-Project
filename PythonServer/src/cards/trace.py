"""Records every random decision a generator makes: its derivation through the grammar.

Each decision keeps all the options that were open at that point, their probabilities and
the one taken, grouped into nested sections (trigger, steps, effect, target, …). The card
explorer (Blog/card_lab.py) draws this as the path the sampler took. The tracer makes the
same calls on the random generator as plain sampling would, so tracing never changes what is
generated.

A saved trace can be replayed (`replay`): each decision takes the option it took before, unless it
is freed or forced, so a card can be redrawn with only some of its decisions changed (the price
loop's mutations, src/cards/mutate.py). Decisions are matched by label in order, looking a few
ahead, since a changed decision can add or skip later ones; a decision with no match, or whose old
option isn't open any more, is drawn fresh.
"""
import random
from collections.abc import Callable
from contextlib import contextmanager

LOOKAHEAD = 12  # how far ahead in a replayed trace a decision looks for its label


class Tracer:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.tilt: dict[str, dict] = {}  # label -> option -> weight multiplier (a class's style, src/cards/classes.py)
        self._queue: list[tuple[str, str]] | None = None  # a trace being replayed: (label, chosen) in order
        self._at = 0
        self._free: Callable[[str], bool] = lambda label: False
        self._force: dict[str, object] = {}
        self.reset()

    @contextmanager
    def replay(self, trace: dict, free: Callable[[str], bool] = lambda label: False, force: dict | None = None):
        """Within the block, decisions repeat `trace` except freed labels (drawn fresh) and forced
        ones (label → option, for its first decision with that label)."""
        self._queue, self._at, self._free, self._force = flatten(trace), 0, free, dict(force or {})
        try:
            yield
        finally:
            self._queue, self._at, self._free, self._force = None, 0, (lambda label: False), {}

    def recorded(self, label: str) -> str | None:
        """For a value the generator works out itself (a unit's stat split): what the replayed trace
        recorded for it, unless it's freed; None outside a replay."""
        if self._queue is None:
            return None
        match = next((k for k in range(self._at, min(self._at + LOOKAHEAD, len(self._queue)))
                      if self._queue[k][0] == label), None)
        if match is None:
            return None
        self._at = match + 1
        return None if self._free(label) else self._queue[match][1]

    def _replayed(self, label: str, open_options: list):
        """The option this decision takes in the replay, or None to draw it."""
        want = None
        if self._queue is not None:
            match = next((k for k in range(self._at, min(self._at + LOOKAHEAD, len(self._queue)))
                          if self._queue[k][0] == label), None)
            if match is not None:
                self._at = match + 1
                if not self._free(label):
                    want = self._queue[match][1]
        if label in self._force:
            want = _name(self._force.pop(label))
        if want is None:
            return None
        return next((o for o in open_options if _name(o) == want), None)

    def _tilted(self, label: str, options: dict) -> dict:
        """The options' weights times the tilt for this label. If the tilt closes every open option,
        the untilted weights are used (the class check then throws the card away)."""
        factors = self.tilt.get(label)
        if not factors:
            return options
        tilted = {o: w * factors.get(o, 1.0) for o, w in options.items()}
        return tilted if any(tilted.values()) else options

    def reset(self):
        self.root = {"section": "card", "children": []}
        self._stack = [self.root]

    @contextmanager
    def section(self, label: str):
        node = {"section": label, "children": []}
        self._stack[-1]["children"].append(node)
        self._stack.append(node)
        try:
            yield
        finally:
            self._stack.pop()

    def record(self, label: str, options: list[tuple[str, float]], chosen, note: str = ""):
        """A decision made elsewhere (with the random generator already called)."""
        total = sum(w for _, w in options) or 1
        self._stack[-1]["children"].append({
            "decision": label, "chosen": _name(chosen), "note": note,
            "options": [{"name": _name(o), "p": round(w / total, 4)} for o, w in options]})

    def weighted(self, label: str, options: dict, note: str = ""):
        """Options with weight 0 are shown as closed at this point but can't be chosen."""
        options = self._tilted(label, options)
        open_ = {o: w for o, w in options.items() if w}
        chosen = self._replayed(label, list(open_))
        if chosen is None:
            chosen = self.rng.choices(list(open_), list(open_.values()))[0]
        self.record(label, list(options.items()), chosen, note)
        return chosen

    def chance(self, label: str, p: float, note: str = "") -> bool:
        replayed = self._replayed(label, [o for o, q in (("yes", p), ("no", 1 - p)) if q > 0])
        result = replayed == "yes" if replayed is not None else self.rng.random() < p
        self.record(label, [("yes", p), ("no", 1 - p)], "yes" if result else "no", note)
        return result

    def choice(self, label: str, seq, note: str = ""):
        seq = list(seq)
        if label in self.tilt and all(isinstance(o, (str, int)) for o in seq):
            return self.weighted(label, {o: 1 for o in seq}, note)
        chosen = self._replayed(label, seq)
        if chosen is None:
            chosen = self.rng.choice(seq)
        self.record(label, [(o, 1) for o in seq], chosen, note)
        return chosen

    def small(self, label: str, lo: int, hi: int, note: str = "") -> int:
        """A number in [lo, hi], weighted towards the low end."""
        values = list(range(lo, hi + 1))
        weights = [1 / (i + 1) for i in range(len(values))]
        chosen = self._replayed(label, values)
        if chosen is None:
            chosen = self.rng.choices(values, weights)[0]
        self.record(label, list(zip(values, weights)), chosen, note)
        return chosen

    def randint(self, label: str, lo: int, hi: int, note: str = "") -> int:
        if label in self.tilt:
            return self.weighted(label, {v: 1 for v in range(lo, hi + 1)}, note)
        chosen = self._replayed(label, list(range(lo, hi + 1)))
        if chosen is None:
            chosen = self.rng.randint(lo, hi)
        self.record(label, [(v, 1) for v in range(lo, hi + 1)], chosen, note)
        return chosen

    def fixed(self, label: str, value, note: str):
        """A step the grammar forces: shown on the path, but no randomness involved."""
        self.record(label, [(value, 1)], value, note)


def _name(option) -> str:
    if isinstance(option, tuple):
        return " ".join(str(o) for o in option)
    if isinstance(option, dict):
        return ", ".join(f"{k} {v}" for k, v in option.items())
    return str(option)


def flatten(node: dict) -> list[tuple[str, str]]:
    """Every decision under `node`, in the order it was made: (label, chosen)."""
    out = []
    for child in node["children"]:
        out += [(child["decision"], child["chosen"])] if "decision" in child else flatten(child)
    return out


def path_probability(node: dict) -> float:
    """Chance of this exact path: the product of every chosen option's probability."""
    p = 1.0
    for child in node["children"]:
        if "decision" in child:
            p *= next(o["p"] for o in child["options"] if o["name"] == child["chosen"])
        else:
            p *= path_probability(child)
    return p


def decisions(node: dict) -> int:
    return sum(decisions(c) if "section" in c else len(c["options"]) > 1 for c in node["children"])
