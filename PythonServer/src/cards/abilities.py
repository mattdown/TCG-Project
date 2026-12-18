"""Ability trees: sampling, validation and card text (first version).

Abilities use the authoring form from docs/technical-plan.md section 3: plain dicts and lists.

    ability = {"kind": "triggered", "trigger": {...}, "condition": None, "steps": [...]}
            | {"kind": "on_resolve", "steps": [...]}
            | {"kind": "static", "condition": None, "modifiers": [...]}
    step    = {"choose": {"count": 1, "filter": F, "chooser"?: "random"}, "as": "it"}
            | {"repeat": n, "steps": [...]}             (a random choice and one effect, n times)
            | {"effect": op, "target": T, "amount": A, ...}
            | {"if": C, "then": [...]}
            | {"may": [...], "if_you_do": [...]}
            | {"choose_one": [[...], [...]]}
    target  = "this" | "you" | "opponent" | {"ref": name} | {"all": F}
    amount  = int | "all" | {"per": F, "k": 1, "cap": 4}
    filter  = {"owner": "you" | "opponent" | "any", "trait"?, "damaged"?, "cost_max"?, "not_this"?, "keyword"?,
               "played_this_turn"?, "zone"?: "play" | "hand" | "discard" | "any", "type"?: "unit" | "any"}

The sampler builds trees that satisfy the constraints by construction; validate() checks
them independently, so it can also vet trees written by hand or by another generator. The
quality tests in quality.py then drop legal abilities that aren't worth generating.
The sampling weights are hand-tuned placeholders, and the cost model will set cards' cost
and stats later.
"""
import random

from src.cards.quality import quality_problems
from src.cards.trace import Tracer
from src.cards.theme import JOBS, TOKEN_NAMES
from src.game.terms import KEYWORD_NAMES, KEYWORDS, TERMS, keyword_text

TRAITS = JOBS  # traits are jobs (docs/theme.md)
HELPS, HURTS = "helps", "hurts"
MAX_STEPS, MAX_DEPTH, MAX_CHOICES = 4, 2, 2

# op: (target kind, polarity, amount range or None)
EFFECTS = {
    "deal_damage": ("unit", HURTS, (1, 5)),
    "remove_damage": ("unit", HELPS, (1, 5)),
    "defeat": ("unit", HURTS, None),
    "return_to_hand": ("unit", HURTS, None),
    "freeze": ("unit", HURTS, None),
    "modify_stat": ("unit", None, (1, 3)),  # power only; polarity follows the sign; a bonus or penalty that ends
    "buff": ("unit", HELPS, None),  # lasting +power / +health ("+2/+2"), until the unit leaves play
    "grant_keyword": ("unit", HELPS, None),
    "draw": ("player", HELPS, (1, 3)),
    "discard": ("player", HURTS, (1, 2)),
    "heal_hero": ("player", HELPS, (2, 5)),
    "damage_hero": ("player", HURTS, (1, 3)),
    "gain_crystal": ("player", HELPS, None),
    "summon": ("player", HELPS, None),  # puts tokens (src/cards/tokens.py) into play: the amount is how many
    "weaken": ("unit", HURTS, None),  # lasting −power / −health on enemy units: the opposite of a buff
    "decay": ("unit", None, None),  # a lasting loss on this unit from a repeating trigger: a drawback that buys stats
}
EFFECT_WEIGHTS = {"deal_damage": 10, "remove_damage": 3, "defeat": 2, "return_to_hand": 3, "freeze": 4,
                  "modify_stat": 8, "buff": 6, "grant_keyword": 4, "draw": 8, "discard": 3, "heal_hero": 5, "damage_hero": 5,
                  "gain_crystal": 2, "summon": 6, "weaken": 4, "decay": 0}  # decay only comes from its own step pattern
OWN_JOB = 0.75  # chance a job reference is the unit's own job
# An action is only its ability and spends a whole card, so its numbers run higher: amounts start
# one above the effect's range and go ACTION_EXTRA above it; stat bonuses and tokens grow too.
ACTION_EXTRA = 2
# A card's cost is drawn before its ability (CardGenerator), and dearer cards get bigger numbers: amounts,
# stat changes, tokens, caps and area damage all go up by its size, so a 9-mana card isn't a 9-mana body
# with a 1-mana ability.
MAX_SIZE = 3
UNSIZED = ("draw", "discard")  # a hand only holds so much: dearer cards don't draw or discard more
MAX_DRAW = 3  # draw 4 and 5 for 2 mana were staples of every deck (playtest, 2026-12-08)


def size_for_cost(cost: int) -> int:
    """0 up to 4 mana, then one more every 2 mana: 5–6 → 1, 7–8 → 2, 9–10 → 3."""
    return min(MAX_SIZE, max(0, (cost - 3) // 2))


TOKEN_KEYWORDS = (("guard", 1), ("charge", 1), ("armor", 1), ("duelist", 1))
GRANTABLE_KEYWORDS = (("guard", 1), ("duelist", 1), ("duelist", 2), ("armor", 1))
# Guard and Armor protect a unit during the opponent's turn, so a grant lasts until the start of
# your next turn; Duelist only matters when you attack, so it lasts this turn. Charge is never
# granted: it only matters on the turn a unit is played. Elusive isn't either: a unit that has
# attacked can't hide again.
GRANT_DURATION = {"guard": "until_your_next_turn", "elusive": "until_your_next_turn",
                  "armor": "until_your_next_turn", "duelist": "this_turn"}
DURATION_TEXT = {"this_turn": "this turn", "until_your_next_turn": "until the start of your next turn"}
# "token_summoned" (the name is older than the rule): another unit enters play on your side, played or
# summoned; tokens are units like any other (playtest, 2026-12-08).
TRIGGERS = {"on_play": 10, "on_attack_hero": 3, "on_attack": 3, "on_defeated": 3, "start_of_turn": 3, "end_of_turn": 2,
            "another_played": 2, "opposing_defeated": 2, "ally_defeated": 2, "damaged": 2, "action_played": 2,
            "token_summoned": 2, "card_drawn": 2, "attack_survived": 2, "ally_buffed": 2, "end_of_each_turn": 1}
# Triggers that fire once per card at most; the others repeat while the unit is in play, so a buff or a stat
# from them grows the unit.
ONCE = ("on_play", "on_defeated")
# A "this turn" effect would end as soon as these resolve.
TURN_END = ("end_of_turn", "end_of_each_turn")
# Repeating triggers a decaying unit loses stats on ("this unit loses 1 health at the end of your turn").
DECAY_TRIGGERS = ("start_of_turn", "end_of_turn", "end_of_each_turn", "on_attack")
# What a scaling amount can count (_count_filter), and how often each comes up.
COUNTS = {"job": 4, "damaged": 2, "keyword": 2, "hand": 1, "played": 2, "defeated": 2, "drawn": 2, "buffed": 2}
COUNTED_KEYWORDS = ("guard", "armor", "duelist", "charge")
PLAYED = {"owner": "you", "played_this_turn": True, "zone": "any", "type": "any"}  # cards you played this turn
DRAWN = {"owner": "you", "drawn_this_turn": True, "zone": "any", "type": "any"}  # cards you drew this turn
BUFFED = {"owner": "you", "buffed": True}  # your units with a lasting bonus ("grown")
SITUATIONS = ("attacking", "defending", "damaged")
SPLIT_MAX = 5  # damage split at random: up to this many points (more on actions)
RESTRICTING = {"cost_max", "damaged"}  # filter fields that limit how strong a defeat target can be
# Effects whose amount can be one of this unit's stats ("deal damage equal to this unit's power"): the
# payoff for a unit that grows.
STAT_AMOUNTS = {"deal_damage": "power", "damage_hero": "power", "heal_hero": "health"}


def polarity(step: dict) -> str:
    if step["effect"] == "decay":
        return HURTS
    _, pol, _ = EFFECTS[step["effect"]]
    if pol is None:
        return HELPS if step["delta"] > 0 else HURTS
    return pol


# ------------------------------------------------------------------ sampling


class AbilitySampler:
    """Every random decision goes through a Tracer, so the path taken through the grammar can be
    shown afterwards (self.trace.root after raw())."""

    def __init__(self, rng: random.Random, traits: tuple[str, ...] = TRAITS):
        self.rng = rng
        self.trace = Tracer(rng)
        self.traits = traits  # the jobs abilities may refer to
        self.own_job = None  # the unit's own job, when it's known before the ability (CardGenerator)
        self.size = 0  # how much bigger the numbers run: size_for_cost of the card's drawn cost

    def ability(self, card_type: str = "unit") -> dict:
        """A random ability that passes validate() and the quality tests (src/cards/quality.py).
        Abilities that fail are resampled."""
        while True:
            ability = self.raw(card_type)
            if not validate(ability, card_type) and not quality_problems(ability, card_type=card_type):
                return ability

    def raw(self, card_type: str, reset: bool = True) -> dict:
        """One draw from the grammar, before any checks. `reset=False` adds to the current trace."""
        t = self.trace
        if reset:
            t.reset()
        if card_type == "action":
            t.fixed("Ability kind", "on_resolve", "action cards only have on-resolve abilities")
            kind = "on_resolve"
        else:
            kind = t.weighted("Ability kind", {"triggered": 5, "static": 3})
        self.card_type = card_type
        self.names = []  # (name, side) of choices made so far
        if kind == "static":
            with t.section("static"):
                return {"kind": "static", **self._static()}
        ability = {"kind": kind}
        if kind == "triggered":
            ability["trigger"] = self._trigger()
            has_condition = t.chance("Add a condition?", 0.2)
            with t.section("condition"):
                ability["condition"] = self._condition() if has_condition else None
        with t.section("steps"):
            ability["steps"] = self._steps(ability)
        if kind == "triggered" and ability["trigger"]["event"] == "end_of_turn":
            # A "this turn" bonus at the end of your turn would end at once: make it last through
            # the opponent's turn instead.
            for step in _effects_in(ability["steps"]):
                if step["effect"] == "modify_stat":
                    step["duration"] = "until_your_next_turn"
        return ability

    def _trigger(self) -> dict:
        t = self.trace
        with t.section("trigger"):
            event = t.weighted("Trigger", TRIGGERS)
            trigger = {"event": event}
            if event == "another_played":
                trigger["filter"] = {"owner": "you", "trait": self._job("Which job"), "not_this": True}
            elif event == "ally_defeated":
                trigger["filter"] = {"owner": "you", "zone": "discard"}  # it's left play by the time it triggers
                if t.chance("Only units of one job?", 0.5):
                    trigger["filter"]["trait"] = self._job("Which job")
            elif event == "ally_buffed" and t.chance("Only units of one job?", 0.4):
                trigger["filter"] = {"owner": "you", "trait": self._job("Which job")}
        return trigger

    def _job(self, label: str) -> str:
        """A job to refer to: usually the unit's own, since decks focus on two jobs and tribes
        reward their own members."""
        t = self.trace
        if self.own_job is None:
            return t.choice(label, self.traits)
        if t.chance(f"{label}: its own ({self.own_job})?", OWN_JOB):
            return self.own_job
        return t.choice(label, [j for j in self.traits if j != self.own_job] or self.traits)

    def _token(self) -> dict:
        """A token to summon: 2–5 stats (more on actions), sometimes a keyword or a job."""
        t = self.trace
        action = self.card_type == "action"
        with t.section("token"):
            size = t.small("Token stats (power + health)", 2 + action + self.size, 5 + ACTION_EXTRA * action + 2 * self.size,
                           f"bigger for a {self.size}-size card" if self.size else "")
            power = t.randint("Token power", 1, size - 1)
            token = {"name": t.choice("Token name", TOKEN_NAMES), "power": power, "health": size - power}
            if t.chance("Token keyword?", 0.25):
                keyword, value = t.choice("Token keyword", TOKEN_KEYWORDS)
                token["keywords"] = {keyword: value}
            if self.own_job is not None and t.chance("Token job? (its own job)", 0.5):
                token["trait"] = self.own_job
        return token

    def _condition(self) -> dict:
        t = self.trace
        kind = t.weighted("Condition", {"count": 3, "played": 2, "behind_on_health": 1, "defeated": 1, "buffed": 1})
        if kind == "count":
            return {"count": {"owner": "you", "trait": self._job("Count which job"), "not_this": True},
                    "at_least": t.choice("At least", (2, 3))}
        if kind == "played":
            return {"count": {**PLAYED, "not_this": True}, "at_least": t.choice("At least", (2, 3))}
        if kind == "defeated":
            return {"count": self._defeated_filter("Count whose defeated units"), "at_least": t.choice("At least", (1, 2))}
        if kind == "buffed":
            return {"count": {**BUFFED, "not_this": True}, "at_least": t.choice("At least", (2, 3))}
        return {"behind_on_health": True}

    def _defeated_filter(self, label: str) -> dict:
        return {"owner": self.trace.choice(label, ("you", "opponent", "any")), "zone": "discard",
                "defeated_this_turn": True}

    def _count_filter(self, health: bool = False) -> dict:
        """What a scaling amount counts. Not damaged units for a health bonus: damage that buys
        health reads oddly and feeds itself."""
        t = self.trace
        kind = t.weighted("Count what", {k: 0 if health and k == "damaged" else w for k, w in COUNTS.items()},
                          "not damaged units for health" if health else "")
        if kind == "job":
            return {"owner": t.choice("Count whose units", ("you", "any")), "trait": self._job("Count which job")}
        if kind == "damaged":
            return {"owner": t.choice("Count whose damaged units", ("you", "opponent", "any")), "damaged": True}
        if kind == "keyword":
            return {"owner": "you", "keyword": t.choice("Count your units with", COUNTED_KEYWORDS)}
        if kind == "hand":
            return {"owner": "you", "zone": "hand", "type": "any"}
        if kind == "defeated":
            return self._defeated_filter("Count whose units defeated this turn")
        if kind == "drawn":
            return dict(DRAWN)
        if kind == "buffed":
            return {**BUFFED, **({"not_this": True} if self.card_type == "unit" else {})}
        return {**PLAYED, **({"not_this": True} if self.card_type == "action" else {})}

    def _scaling(self, health: bool = False, cap: tuple = (3, 4, 5)) -> dict:
        return {"per": self._count_filter(health), "k": 1, "cap": self.trace.choice("Up to", tuple(c + self.size for c in cap))}

    def _filter(self, owner: str, extra_chance: float = 0.35) -> dict:
        t = self.trace
        f = {"owner": owner}
        if owner == "you" and self.card_type == "unit":
            f["not_this"] = True
        if 0 < extra_chance < 1:
            restrict = t.chance("Restrict the target?", extra_chance)
        else:
            restrict = self.rng.random() < extra_chance  # forced either way; drawn so the random stream is unchanged
            if restrict:
                t.fixed("Restrict the target?", "yes", "defeat always needs a restricted target")
        if restrict:
            # A job filter on enemy units rarely has a target: decks focus on two of the jobs.
            extra = t.weighted("Restriction", {"damaged": 2, "cost_max": 2, "trait": 2 if owner != "opponent" else 0},
                               "no enemy jobs: decks focus on two jobs" if owner == "opponent" else "")
            if extra == "cost_max":
                f["cost_max"] = t.choice("Cost at most", (2, 3, 4))
            elif extra == "trait":
                f["trait"] = self._job("Job")
            else:
                f[extra] = True
        return f

    def _steps(self, ability: dict) -> list:
        t = self.trace
        action = ability["kind"] == "on_resolve"
        event = ability.get("trigger", {}).get("event")
        can_decay = event in DECAY_TRIGGERS and not ability.get("condition")
        pattern = t.weighted("Step pattern", {"single": 7, "double": 1.5 if action else 3, "follow_up": 3, "may": 0 if action else 3,
                                              "choose_one": 2, "decay": 1.5 if can_decay else 0},
                             "; ".join(w for w, on in (("no \"you may\" on actions: you play an action to use it; fewer doubles,"
                                                        " which pass the tests more often than the other shapes", action),
                                                       ("decay needs a repeating trigger and no condition", not can_decay))
                                       if on))
        if pattern == "decay":
            with t.section("decay"):
                stat = t.weighted("Loses", {"power": 1, "health": 2})
                return [{"effect": "decay", "target": "this", "power": int(stat == "power"),
                         "health": int(stat == "health")}]
        if pattern == "single":
            with t.section("effect"):
                return self._effect(ability)
        if pattern == "double":
            with t.section("first effect"):
                first = self._effect(ability)
            with t.section("second effect"):
                return first + self._effect(ability, player_only=True, exclude=list(_effects_in(first))[-1]["effect"])
        if pattern == "follow_up":
            with t.section("effect"):
                steps = self._effect(ability, op="deal_damage", choose=True)
            name = self.names[-1][0]
            with t.section("if it was defeated"):
                return steps + [{"if": {"defeated": name},
                                 "then": self._effect(ability, player_only=True, helps_only=True)}]
        if pattern == "may":
            with t.section("you may (cost)"):
                cost = self._self_cost()
            self.names = [n for n in self.names if n[0] != "that"]  # the reward doesn't target what was paid
            same_resource = "heal_hero" if cost[-1]["effect"] == "damage_hero" else None  # "lose 2, heal 3" is just "heal 1"
            with t.section("if you do (reward)"):
                reward = self._effect(ability, helps_only=True, strong=True, exclude=same_resource)
            return [{"may": cost, "if_you_do": reward}]
        with t.section("option 1"):
            first = self._effect(ability, player_only=True)
        with t.section("option 2"):
            return [{"choose_one": [first, self._effect(ability)]}]

    def _self_cost(self) -> list:
        t = self.trace
        kind = t.weighted("Cost to pay", {"discard": 3, "damage_own": 1, "damage_hero": 2})
        if kind == "discard":
            return [{"effect": "discard", "target": "you", "amount": 1, "chosen": True}]
        if kind == "damage_hero":
            return [{"effect": "damage_hero", "target": "you", "amount": t.choice("Damage", (2, 3))}]
        self.names.append(("that", "you"))
        choose = {"choose": {"count": 1, "filter": self._filter("you", extra_chance=0)}, "as": "that"}
        return [choose, {"effect": "deal_damage", "target": {"ref": "that"}, "amount": t.choice("Damage", (1, 2))}]

    def _effect(self, ability: dict, op: str | None = None, player_only=False, helps_only=False, choose=False,
                strong=False, exclude: str | None = None) -> list:
        t = self.trace
        event = ability.get("trigger", {}).get("event")
        # An effect that would set off its own trigger again: summons on "when you summon a token", draws on
        # "when you draw", buffs on "when one of your units gets a buff".
        loop = {"token_summoned": "summon", "card_drawn": "draw", "ally_buffed": "buff"}.get(event)
        no_turn_bonus = event == "end_of_each_turn"  # a "this turn" bonus would end at once (or on their turn)
        options = {o: (w if (not player_only or EFFECTS[o][0] == "player") and (not helps_only or EFFECTS[o][1] != HURTS)
                       and o != exclude and o != loop
                       and not (no_turn_bonus and o in ("modify_stat", "grant_keyword")) else 0)
                   for o, w in EFFECT_WEIGHTS.items()}
        why = [w for w, on in (("player effects only", player_only), ("helpful effects only", helps_only),
                               (f"not {exclude} again", exclude), (f"no {loop}: it would set off the trigger again", loop),
                               ("no \"this turn\" bonuses at the end of each turn", no_turn_bonus)) if on]
        if op:
            t.fixed("Effect", op, "this step pattern always deals damage first")
        else:
            op = t.weighted("Effect", options, "; ".join(why))
        kind, pol, rng_ = EFFECTS[op]
        step = {"effect": op}
        if op == "modify_stat":
            t.fixed("Stat", "power", "health changes never wear off: only lasting buffs give health")
            sign = 1 if helps_only or t.chance("Raise it? (else lower)", 0.7) else -1
            big = strong or self.card_type == "action"
            step.update(stat="power", delta=sign * t.small("By", 1 + (self.card_type == "action") + self.size,
                                                           (3 if big else 2) + (self.card_type == "action") + self.size,
                                                           "an action spends a whole card" if self.card_type == "action" else ""),
                        duration="this_turn")
            pol = HELPS if sign > 0 else HURTS
            if t.chance("Scale with a count instead?", 0.15):
                step.update(delta=sign, amount=self._scaling())
        elif op in ("buff", "weaken"):
            shape = t.weighted("Buff" if op == "buff" else "Weaken", {"power": 2, "health": 2, "both": 3})
            big = strong or self.card_type == "action"
            n = t.small("By", 1 + (self.card_type == "action") + self.size,
                        (3 if big else 2) + (self.card_type == "action") + self.size,
                        "an action spends a whole card" if self.card_type == "action" else "")
            step.update(power=n if shape != "health" else 0, health=n if shape != "power" else 0)
            if t.chance("Scale with a count instead?", 0.15):
                step.update(power=int(shape != "health"), health=int(shape != "power"),
                            amount=self._scaling(health=shape != "power"))
        elif op == "summon":
            step["token"] = self._token()
            action = self.card_type == "action"
            small = step["token"]["power"] + step["token"]["health"] <= 3 + action + self.size
            how_many = t.weighted("How many", {"one": 1.0, "two": (1.0 if action else 0.55) if small else 0,
                                               "one for each": 0.35 if small else 0},
                                  "" if small else "only small tokens come in pairs or more")
            step["amount"] = {"one": 1, "two": 2}.get(how_many) or self._scaling(cap=(2, 3))
        elif op == "grant_keyword":
            keyword, value = t.choice("Keyword", GRANTABLE_KEYWORDS)
            step.update(keyword=keyword, value=value, duration=GRANT_DURATION[keyword])
        elif op == "discard":
            step["random"] = True

        if rng_ and op != "modify_stat":
            lo, hi = rng_
            # An action spends a whole card, so its effects start one higher (as rewards do).
            bump = 1 if strong or self.card_type == "action" else 0
            why = "a reward is at least 2" if strong else "an action spends a whole card" if bump else ""
            size = 0 if op in UNSIZED else self.size
            top = hi + ACTION_EXTRA * (self.card_type == "action") + size
            if op == "draw":
                top = min(top, MAX_DRAW)
                why = "; ".join(w for w in (why, f"a draw is at most {MAX_DRAW} cards") if w)
            why = "; ".join(w for w in (why, f"bigger for a {size}-size card" if size else "") if w)
            step["amount"] = t.small("Amount", min(lo + bump + size, top), top, why)
            if op == "remove_damage" and t.chance("Remove all damage instead?", 0.3):
                step["amount"] = "all"
            elif op in ("deal_damage", "draw", "heal_hero") and t.chance("Scale with a count instead?", 0.15):
                step["amount"] = self._scaling()
            elif (op in STAT_AMOUNTS and self.card_type == "unit" and ability.get("kind") == "triggered"
                  and event not in ONCE
                  and t.weighted("Equal to this unit's stat?", {"no": 7, "yes": 1}) == "yes"):
                step["amount"] = {"stat_of": "this", "stat": STAT_AMOUNTS[op]}

        side = "you" if pol == HELPS else "opponent"
        if kind == "player":
            t.fixed("Target", side, "helpful effects target you, harmful ones your opponent")
            step["target"] = side
            return [step]

        # Unit effects: reuse an earlier choice, make a new one, hit everything matching, or this card.
        with t.section("target"):
            earlier = [name for name, s in self.names if s == side]
            event = ability.get("trigger", {}).get("event")
            heals = op == "remove_damage" or (op == "buff" and step["health"])  # never "when this is damaged, it heals"
            can_use_this = (side == "you" and ability.get("kind") in ("triggered", "static")
                            and event != "on_defeated" and not (event == "damaged" and heals))
            choose = choose or op == "defeat"  # defeat always goes through a restricted choice
            if earlier and not choose and t.chance(f"Reuse '{earlier[-1]}'?", 0.6):
                step["target"] = {"ref": earlier[-1]}
                return [step]
            can_split = op == "deal_damage" and side == "opponent" and isinstance(step.get("amount"), int) \
                and step["amount"] >= 2
            if choose:
                how = t.weighted("Target", {"choose": 3, "random": 1}, "defeat always targets a restricted unit"
                                 if op == "defeat" else "the follow-up needs a unit to refer to")
            else:
                grows = op == "buff" and event not in ONCE  # a unit that grows: a buff on itself from a repeating trigger
                how = t.weighted("Target", {"choose": 6, "random": 2, "all": 2,
                                            "this": (6 if grows else 2) if can_use_this else 0,
                                            "split": 3 if can_split else 0},
                                 "" if can_use_this else "'this' isn't possible here")
            if how == "split":
                n = step["amount"]
                pick = {"choose": {"count": 1, "filter": self._filter(side), "chooser": "random"}, "as": "it"}
                return [{"repeat": n, "steps": [pick, {**step, "target": {"ref": "it"}, "amount": 1}]}]
            if how == "this":
                step["target"] = "this"
                return [step]
            if how == "all":
                step["target"] = {"all": self._filter(side)}
                if isinstance(step.get("amount"), int) and op == "deal_damage" and step["amount"] > 2 + self.size:
                    t.fixed("Amount", 2 + self.size, "area damage stays small")
                    step["amount"] = 2 + self.size
                if op == "weaken" and step["power"] + step["health"] > 2 + self.size:
                    t.fixed("By", 1, "an area loss stays small")
                    step.update(power=min(step["power"], 1), health=min(step["health"], 1))
                return [step]
            name = "it" if not any(n == "it" for n, _ in self.names) else "other"
            self.names.append((name, side))
            f = self._filter(side, extra_chance=1.0 if op == "defeat" else 0.35)
            if op == "defeat" and "trait" in f:
                del f["trait"]  # a trait alone doesn't limit how strong the target is
                f["cost_max"] = t.choice("Cost at most", (2, 3), "a job alone doesn't limit a defeat target")
        choose_step = {"choose": {"count": 1, "filter": f}, "as": name}
        if how == "random":
            choose_step["choose"]["chooser"] = "random"
        step["target"] = {"ref": name}
        return [choose_step, step]

    def _static(self) -> dict:
        t = self.trace
        kind = t.weighted("Static kind", {"self_situational": 4, "lord": 3, "self_keyword": 2, "discount": 1, "debuff": 1})
        trait = self._job("Job")
        if kind == "self_situational":
            # A fixed bonus while attacking is just Duelist, and health that comes and goes is hard to
            # read (Armor does that job): only power that scales with a count (playtest, 2026-12-08).
            t.fixed("Amount", "a count", "a fixed bonus while attacking is the Duelist keyword")
            amount = {"per": {"owner": t.choice("Count whose units", ("you", "any")), "trait": trait}, "k": 1,
                      "cap": t.choice("Up to", (3 + self.size, 4 + self.size))}
            t.fixed("While", "attacking", "power while attacking; no health that comes and goes")
            return {"condition": {"this_is": "attacking"},
                    "modifiers": [{"subject": "this", "stat": "power", "amount": amount}]}
        if kind == "lord":
            # +1 to one stat, or to both; usually for one job, sometimes for all your other units.
            who = {"owner": "you", "not_this": True}
            if t.weighted("Lord of", {"one job": 3, "all your units": 1}) == "one job":
                who["trait"] = trait
            stats = {"power": ("power",), "health": ("health",), "both": ("power", "health")}[
                t.weighted("Stat", {"power": 2, "health": 2, "both": 2})]
            amount = 1 + (self.size >= 2)  # a big lord gives +2
            return {"condition": None, "modifiers": [{"subject": {"all": who}, "stat": stat, "amount": amount}
                                                     for stat in stats]}
        if kind == "self_keyword":
            condition = t.choice("While", ({"this_is": "damaged"},
                                           {"count": {"owner": "you", "trait": trait, "not_this": True}, "at_least": 2}))
            return {"condition": condition,
                    "modifiers": [{"subject": "this", **dict(zip(("keyword", "value"), t.choice("Keyword", GRANTABLE_KEYWORDS)))}]}
        if kind == "discount":
            return {"condition": None, "modifiers": [{"cost_reduction": 1, "filter": {"owner": "you", "trait": trait}}]}
        return {"condition": None, "modifiers": [{"subject": {"all": {"owner": "opponent", "damaged": True}},
                                                  "stat": "power", "amount": -1}]}


# ------------------------------------------------------------------ validation


def validate(ability: dict, card_type: str = "unit") -> list[str]:
    """Returns a list of problems; empty means the tree satisfies every constraint."""
    problems = []
    if ability["kind"] == "static":
        for m in ability["modifiers"]:
            amount = m.get("amount")
            if isinstance(amount, dict) and "cap" not in amount:
                problems.append("scaling amount without a cap")
            if m.get("subject") == "this" and card_type != "unit":
                problems.append("'this' modifier on a card that isn't in play")
            if m.get("keyword") == "charge":
                problems.append("Charge can't be granted: it only matters on the turn a unit is played")
        return problems
    if card_type == "action" and ability["kind"] != "on_resolve":
        problems.append("action cards only have on-resolve abilities")
    choices = 0

    def walk(steps, scope, depth, cost_context):
        nonlocal choices
        if depth > MAX_DEPTH:
            problems.append("nested too deeply")
        if len(steps) > MAX_STEPS:
            problems.append("too many steps")
        scope = dict(scope)
        for step in steps:
            if "choose" in step:
                choices += 1
                scope[step["as"]] = step["choose"]["filter"]
            elif "effect" in step:
                check_effect(step, scope, cost_context)
            elif "if" in step:
                ref = step["if"].get("defeated")
                if ref is not None and ref not in scope:
                    problems.append(f"condition refers to unknown {ref!r}")
                walk(step["then"], scope, depth + 1, cost_context)
            elif "may" in step:
                walk(step["may"], scope, depth + 1, True)
                inner = dict(scope)
                for s in step["may"]:
                    if "choose" in s:
                        inner[s["as"]] = s["choose"]["filter"]
                walk(step["if_you_do"], inner, depth + 1, cost_context)
            elif "choose_one" in step:
                for branch in step["choose_one"]:
                    walk(branch, scope, depth + 1, cost_context)
            elif "repeat" in step:
                body = step["steps"]
                if not (len(body) == 2 and body[0].get("choose", {}).get("chooser") == "random"
                        and body[1].get("target") == {"ref": body[0].get("as")}):
                    problems.append("repeat must be a random choice and one effect on it")
                top = SPLIT_MAX + ACTION_EXTRA * (card_type == "action") + MAX_SIZE
                if not 2 <= step["repeat"] <= top:
                    problems.append(f"repeat {step['repeat']} times outside 2–{top}")
                walk(body, scope, depth + 1, cost_context)

    def check_effect(step, scope, cost_context):
        op = step["effect"]
        kind, _, rng_ = EFFECTS[op]
        target = step["target"]
        amount = step.get("amount")
        if (op in ("buff", "modify_stat") and isinstance(amount, dict) and amount.get("per", {}).get("damaged")
                and step.get("health")):
            problems.append("health that scales with damaged units")
        if event == "damaged" and target == "this" and (op == "remove_damage" or (op == "buff" and step["health"])):
            problems.append("this unit heals whenever it's damaged")
        if event == "token_summoned" and op == "summon":
            problems.append("summons tokens whenever you summon a token")
        if event == "card_drawn" and op == "draw":
            problems.append("draws whenever you draw")
        if event == "ally_buffed" and op == "buff":
            problems.append("buffs whenever one of your units gets a buff")
        if event == "end_of_each_turn" and op in ("modify_stat", "grant_keyword"):
            problems.append("a temporary effect at the end of each turn ends at once or on the wrong turn")
        if isinstance(amount, dict) and "stat_of" in amount:
            if amount["stat_of"] == "this" and (card_type != "unit" or ability["kind"] != "triggered" or event in ONCE):
                problems.append("an amount from this unit's stat needs a unit with a repeating trigger")
            if op not in STAT_AMOUNTS:
                problems.append(f"{op} can't take its amount from a stat")
        if op == "decay":
            if target != "this" or card_type != "unit":
                problems.append("decay is a loss on this unit")
            if event not in DECAY_TRIGGERS or len(ability["steps"]) != 1:
                problems.append("decay is the whole ability, on a repeating trigger")
            return
        if op == "grant_keyword":
            if step["keyword"] in ("charge", "elusive"):
                problems.append(f"{step['keyword']} can't be granted (it only matters before a unit first acts)")
            elif step.get("duration") != GRANT_DURATION[step["keyword"]]:
                problems.append(f"{step['keyword']} must last {DURATION_TEXT[GRANT_DURATION[step['keyword']]]}")
        if isinstance(target, dict) and "ref" in target:
            if target["ref"] not in scope:
                problems.append(f"{op} refers to {target['ref']!r} before it is chosen")
                return
            side, target_kind = scope[target["ref"]]["owner"], "unit"
            if op == "defeat" and not RESTRICTING & set(scope[target["ref"]]):
                problems.append("defeat needs a restricted target (low cost or damaged)")
        elif isinstance(target, dict) and "all" in target:
            side, target_kind = target["all"]["owner"], "unit"
            if op == "defeat":
                problems.append("defeat can't target all(…)")
        elif target == "this":
            side, target_kind = "you", "unit"
            if card_type != "unit":
                problems.append("'this' target on a card that isn't in play")
        else:
            side, target_kind = target, "player"
        if target_kind != kind:
            problems.append(f"{op} needs a {kind} target")
        wanted = "you" if polarity(step) == HELPS else "opponent"
        if side != wanted and not cost_context:
            problems.append(f"{op} {polarity(step)} its target but targets {side}")
        top = rng_[1] + ACTION_EXTRA * (card_type == "action") + MAX_SIZE if rng_ else None
        if isinstance(amount, int) and rng_ and not rng_[0] <= amount <= top:
            problems.append(f"{op} amount {amount} outside {rng_}")
        if isinstance(amount, dict) and "per" in amount and "cap" not in amount:
            problems.append("scaling amount without a cap")

    event = ability.get("trigger", {}).get("event")
    walk(ability["steps"], {}, 0, False)
    if ability["kind"] == "triggered" and ability["trigger"]["event"] == "end_of_turn" and any(
            e["effect"] in ("modify_stat", "grant_keyword") and e.get("duration", "this_turn") == "this_turn"
            for e in _effects_in(ability["steps"])):
        problems.append("a 'this turn' effect at the end of your turn ends as soon as it starts")
    if choices > MAX_CHOICES:
        problems.append("too many choices")
    return problems


def _effects_in(steps: list):
    """Every effect step, including ones nested inside if / may / choose one."""
    for step in steps:
        if "effect" in step:
            yield step
        for key in ("then", "else", "may", "if_you_do", "steps"):
            yield from _effects_in(step.get(key, []))
        for branch in step.get("choose_one", []):
            yield from _effects_in(branch)


def _sides(target, owners: dict) -> set[str]:
    """Whose cards or hero an effect can land on: "you", "opponent" or both. A unit the controller
    picks from either side counts as theirs to aim, so it lands where they want."""
    if target in ("this", "you"):
        return {"you"}
    if target == "opponent":
        return {"opponent"}
    if "ref" in target:
        return owners.get(target["ref"], {"you", "opponent"})
    owner = target["all"].get("owner", "any")
    return {"you", "opponent"} if owner == "any" else {owner}


def _harmless_steps(steps: list, owners: dict) -> bool:
    for step in steps:
        if "choose" in step:
            owner = step["choose"]["filter"].get("owner", "any")
            random_ = step["choose"].get("chooser") == "random"
            owners[step["as"]] = ({"you", "opponent"} if random_ else set()) if owner == "any" else {owner}
        elif "effect" in step:
            sides = _sides(step["target"], owners)
            pol = polarity(step)
            if (pol == HURTS and "you" in sides) or (pol == HELPS and "opponent" in sides):
                return False
        elif "may" in step:
            continue  # optional: the controller pays only when it's worth it
        elif "choose_one" in step:
            if not any(_harmless_steps(b, dict(owners)) for b in step["choose_one"]):
                return False
        else:
            for key in ("then", "else", "steps"):
                if not _harmless_steps(step.get(key, []), owners):
                    return False
    return True


def harmless(ability: dict) -> bool:
    """Whether the ability can only help its controller: every step it must take helps their side or
    hurts the other, and the rest is optional ("you may", a choice of one). Such an ability is worth
    at least nothing, so a card is never priced as if it would be better without it."""
    if ability["kind"] == "static":
        for m in ability["modifiers"]:
            if "cost_reduction" in m:
                continue
            amount = m.get("amount", m.get("value", 1))
            helps = not isinstance(amount, int) or amount > 0
            sides = _sides(m["subject"], {})
            if (helps and "opponent" in sides) or (not helps and "you" in sides):
                return False
        return True
    return _harmless_steps(ability["steps"], {})


def card_problems(card_type: str, health: int, keywords: dict, abilities) -> list[str]:
    """Problems that depend on the card as well as the ability: abilities that could never matter."""
    problems = []
    for ability in abilities:
        conditions = [ability.get("condition") or {}]
        effects = list(_effects_in(ability.get("steps", [])))
        on_this = [e for e in effects if e["target"] == "this"]
        # A 1-health unit is defeated by its first damage, so it's never "damaged" while in play.
        if card_type == "unit" and health < 2 and (
                any(c.get("this_is") == "damaged" for c in conditions)
                or any(e["effect"] == "remove_damage" for e in on_this)
                or ability.get("trigger", {}).get("event") == "damaged"):
            problems.append("only matters once this unit is damaged, but 1 damage defeats it")
        # Decay that takes the last of its health in a turn or two is a unit that barely exists.
        if any(e["effect"] == "decay" and e["health"] for e in effects) and health < 3:
            problems.append("loses health every turn but has under 3 to lose")
        # Keywords without a number don't stack, so giving this unit one it already has does nothing.
        given = [m for m in ability.get("modifiers", []) if m.get("subject") == "this" and "keyword" in m]
        given += [e for e in on_this if e["effect"] == "grant_keyword"]
        if any(not KEYWORDS[g["keyword"]] and keywords.get(g["keyword"]) for g in given):
            problems.append("gives this unit a keyword it already has")
        # A unit is fresh the turn it's played: it can only attack with Charge.
        # It also has no damage yet.
        if ability["kind"] == "triggered" and ability["trigger"]["event"] == "on_play":
            if any(e["effect"] == "remove_damage" for e in on_this):
                problems.append("removes damage from a unit that was just played and has none")
            if any(e["effect"] == "buff" for e in on_this):
                problems.append("a lasting bonus to this unit when it's played is just more stats")
            for e in on_this:
                if e["effect"] == "modify_stat" and e.get("duration", "this_turn") == "this_turn" and (
                        e["stat"] == "power" and not keywords.get("charge")):
                    problems.append(f"+{e['stat']} this turn on a unit that was just played and can't use it")
    return problems


# ------------------------------------------------------------------ card text


def _a(word: str) -> str:
    return ("an " if word[0].lower() in "aeiou" else "a ") + word


def _cap(text: str) -> str:
    return text[0].upper() + text[1:]


def _low(text: str) -> str:
    return text if text.split(" ", 1)[0] in TRAITS else text[0].lower() + text[1:]


def _adjectives(f: dict) -> str:
    words = []
    if f.get("not_this"):
        words.append("other")
    if f.get("damaged"):
        words.append("damaged")
    if f.get("buffed"):
        words.append(TERMS["buffed"])
    if f.get("trait"):
        words.append(f["trait"])
    return " ".join(words)


def _opposing(f: dict) -> str:
    """"damaged enemy Chef": the job goes next to the noun, like on your own units."""
    words = [_adjectives({k: v for k, v in f.items() if k not in ("trait", "not_this")}), "enemy", f.get("trait", "")]
    return " ".join(w for w in words if w)


def _suffix(f: dict) -> str:
    return f" with cost {f['cost_max']} or less" if "cost_max" in f else ""


def _all_phrase(f: dict) -> str:
    adj = _adjectives(f)
    noun = f"{adj} units".strip() if adj else "units"
    if f["owner"] == "opponent":
        return f"all {_opposing(f)} units{_suffix(f)}"
    if f["owner"] == "you":
        return f"your {noun}{_suffix(f)}"
    return f"all {noun}{_suffix(f)}"


def _count_phrase(f: dict) -> str:
    if f.get("played_this_turn"):
        return f"each {'other ' if f.get('not_this') else ''}card you played this turn"
    if f.get("drawn_this_turn"):
        return "each card you drew this turn"
    if f.get("defeated_this_turn"):
        return {"you": "each of your units defeated this turn", "opponent": "each enemy unit defeated this turn",
                "any": "each unit defeated this turn"}[f["owner"]]
    if f.get("zone") == "hand":
        return "each card in your hand"
    adj = _adjectives(f)
    if "keyword" in f:
        return f"each of your units with {KEYWORD_NAMES[f['keyword']]}"
    if f["owner"] == "you":
        return f"each of your {adj + ' ' if adj else ''}units"
    if f["owner"] == "opponent":
        return f"each {_opposing(f)} unit"
    return f"each {adj + ' ' if adj else ''}unit in play"


def _chosen_phrase(f: dict, random_: bool = False) -> str:
    adj = _adjectives({k: v for k, v in f.items() if k != "not_this"})
    unit = f"{adj} unit".strip() if adj else "unit"
    if random_:
        if f["owner"] == "opponent":
            return f"a random {_opposing(f)} unit{_suffix(f)}"
        return f"a random {'other ' if f.get('not_this') else ''}{unit} of yours{_suffix(f)}"
    if f["owner"] == "opponent":
        return f"chosen {_opposing(f)} unit{_suffix(f)}"
    other = "another" if f.get("not_this") else "a"
    return f"{other} chosen {unit} of yours{_suffix(f)}"


def _among_phrase(f: dict) -> str:
    """"damaged enemy units": what split damage lands on."""
    if f["owner"] == "opponent":
        return f"{_opposing(f)} units{_suffix(f)}"
    adj = _adjectives(f)
    return f"your {adj + ' ' if adj else ''}units{_suffix(f)}"


def _amount_suffix(amount, unit_word: str = "") -> str:
    if isinstance(amount, dict) and "per" in amount:
        return f" for each {_count_phrase(amount['per']).removeprefix('each ')} (up to {amount['cap']}{unit_word})"
    return ""


def _stat_amount(amount) -> str | None:
    """"this unit's power", for an amount equal to one of this unit's stats."""
    if isinstance(amount, dict) and amount.get("stat_of") == "this":
        return f"this unit's {amount['stat']}"
    return None


def _token_text(token: dict, n: int) -> str:
    """'a 2/2 Sporeling', 'two 1/1 Baker Sporelings with Guard'."""
    name = " ".join(filter(None, (token.get("trait"), token["name"])))
    keywords = " and ".join(keyword_text(k, v) for k, v in token.get("keywords", {}).items())
    count = "two" if n == 2 else "a"
    noun = f"{token['power']}/{token['health']} {name}{'s' if n == 2 else ''}"
    return f"{count} {noun}{' with ' + keywords if keywords else ''}"


class Renderer:
    def __init__(self, card_type: str):
        self.card_type = card_type
        self.chosen = {}  # name → filter
        self.introduced = set()

    def target(self, t) -> tuple[str, bool]:
        """(phrase, plural)"""
        if t == "this":
            return f"this {self.card_type}", False
        if isinstance(t, dict) and "ref" in t:
            name = t["ref"]
            if name in self.introduced:
                return ("that unit" if len(self.introduced) > 1 else "it"), False
            self.introduced.add(name)
            return _chosen_phrase(self.chosen[name], self.chosen[name].get("chooser") == "random"), False
        if isinstance(t, dict) and "all" in t:
            return _all_phrase(t["all"]), True
        raise ValueError(t)

    def effect(self, s: dict) -> str:
        op, amount = s["effect"], s.get("amount")
        if op in ("draw", "discard", "heal_hero", "damage_hero", "gain_crystal", "summon"):
            you = s["target"] == "you"
            n = amount if isinstance(amount, int) else 1
            if op == "draw":
                text = "draw a card" if n == 1 else f"draw {n} cards"
                if isinstance(amount, dict):
                    text = "draw a card" + _amount_suffix(amount)
                return _cap(text) + "." if you else f"Your opponent {text.replace('draw', 'draws')}."
            if op == "discard":
                cards = "a card" if n == 1 else f"{n} cards"
                return f"Discard {cards}." if you else f"Your opponent discards {cards} at random."
            if op == "heal_hero":
                if stat := _stat_amount(amount):
                    return f"Heal your hero for as much as {stat}."
                return f"Heal your hero for {n if isinstance(amount, int) else 1}{_amount_suffix(amount)}."
            if op == "damage_hero":
                if stat := _stat_amount(amount):
                    return f"Deal damage equal to {stat} to {'your' if you else 'the enemy'} hero."
                return f"Deal {n} damage to {'your' if you else 'the enemy'} hero."
            if op == "summon":
                return f"Summon {_token_text(s['token'], n)}{_amount_suffix(amount)}."
            return "Gain an empty mana crystal."

        t, plural = self.target(s["target"])
        s_ = "" if plural else "s"
        its = "their" if plural else "its"
        if op == "deal_damage":
            if stat := _stat_amount(amount):
                return f"Deal damage equal to {stat} to {t}."
            n = amount if isinstance(amount, int) else 1
            return f"Deal {n} damage to {t}{_amount_suffix(amount)}."
        if op == "remove_damage":
            return f"Remove {'all' if amount == 'all' else amount} damage from {t}."
        if op == "defeat":
            return f"Defeat {t}."
        if op == "return_to_hand":
            return f"Return {t} to their owners’ hands." if plural else f"Return {t} to its owner’s hand."
        if op == "freeze":
            return f"Freeze {t}: {'they' if plural else 'it'} can’t attack on {its} next turn."
        if op == "modify_stat":
            sign = "+" if s["delta"] > 0 else "−"
            duration = DURATION_TEXT[s.get("duration", "this_turn")]
            return f"{_cap(t)} get{s_} {sign}{abs(s['delta'])} {s['stat']} {duration}{_amount_suffix(amount)}."
        if op == "buff":
            gains = " and ".join(f"+{s[stat]} {stat}" for stat in ("power", "health") if s[stat])
            return f"{_cap(t)} get{s_} {gains}{_amount_suffix(amount)}."
        if op in ("weaken", "decay"):
            losses = " and ".join(f"{s[stat]} {stat}" for stat in ("power", "health") if s[stat])
            return f"{_cap(t)} lose{s_} {losses}{_amount_suffix(amount)}."
        if op == "grant_keyword":
            duration = DURATION_TEXT[s.get("duration", "this_turn")]
            return f"{_cap(t)} gain{s_} {keyword_text(s['keyword'], s.get('value', 1))} {duration}."
        raise ValueError(op)

    def steps(self, steps: list) -> str:
        out = []
        for s in steps:
            if "choose" in s:
                self.chosen[s["as"]] = {**s["choose"]["filter"], **({"chooser": "random"} if s["choose"].get("chooser") == "random" else {})}
            elif "repeat" in s:
                pick, hit = s["steps"]
                out.append(f"Deal {s['repeat']} damage split at random among {_among_phrase(pick['choose']['filter'])}."
                           if hit["effect"] == "deal_damage" else
                           f"{s['repeat']} times: {_low(Renderer(self.card_type).steps(s['steps']))}")
            elif "effect" in s:
                out.append(self.effect(s))
            elif "if" in s:
                out.append(f"If {'it was' if len(self.introduced) == 1 else 'that unit was'} defeated, "
                           f"{_low(self.steps(s['then']))}")
            elif "may" in s:
                cost = self.steps(s["may"]).rstrip(".")
                out.append(f"You may {_low(cost)}. If you do, {_low(self.steps(s['if_you_do']))}")
            elif "choose_one" in s:
                options = [Renderer(self.card_type).steps(b) for b in s["choose_one"]]
                out.append("Choose one: " + " ".join(f"• {o}" for o in options))
        return " ".join(out)


def _condition_text(c: dict, card_type: str) -> str:
    if "count" in c:
        f = c["count"]
        if f.get("played_this_turn"):
            return f"you've played {c['at_least']} or more {'other ' if f.get('not_this') else ''}cards this turn"
        if f.get("defeated_this_turn"):
            whose = {"you": "of your units", "opponent": "enemy units", "any": "units"}[f["owner"]]
            n = c["at_least"]
            return (f"{'a unit' if f['owner'] == 'any' else 'an enemy unit' if f['owner'] == 'opponent' else 'one of your units'}"
                    " was defeated this turn" if n == 1 else f"{n} or more {whose} were defeated this turn")
        return f"you have {c['at_least']} or more {_adjectives(f)} units in play"
    if "behind_on_health" in c:
        return "your hero has less health than the enemy hero"
    return f"this {card_type} is {c['this_is']}"


def _trigger_text(t: dict) -> str:
    return {
        "on_play": "When you play this unit",
        "on_attack_hero": "Whenever this unit attacks the enemy hero",
        "on_attack": "Whenever this unit attacks",
        "on_defeated": "When this unit is defeated",
        "start_of_turn": "At the start of your turn",
        "end_of_turn": "At the end of your turn",
        "another_played": f"Whenever you play another {t.get('filter', {}).get('trait', '')} unit",
        "opposing_defeated": "Whenever an enemy unit is defeated",
        "ally_defeated": f"Whenever another of your {t.get('filter', {}).get('trait', '') + ' ' if t.get('filter', {}).get('trait') else ''}units is defeated",
        "damaged": "Whenever this unit takes damage and survives",
        "action_played": "Whenever you play an action",
        "token_summoned": "Whenever another unit enters play on your side",
        "card_drawn": "Whenever you draw a card",
        "attack_survived": "After this unit attacks, if it survives",
        "ally_buffed": f"Whenever another of your {t.get('filter', {}).get('trait', '') + ' ' if t.get('filter', {}).get('trait') else ''}units gets a lasting bonus",
        "end_of_each_turn": "At the end of each turn",
    }[t["event"]]


def render(ability: dict, card_type: str = "unit") -> str:
    kind = ability["kind"]
    if kind == "static":
        mods = ability["modifiers"]
        if (len(mods) == 2 and all(m.get("stat") and m.get("amount") == 1 for m in mods)
                and mods[0]["subject"] == mods[1]["subject"] and mods[0]["subject"] != "this"
                and not ability.get("condition")):
            return _cap(f"{_all_phrase(mods[0]['subject']['all'])} get +1 power and +1 health.")
        parts = []
        for m in ability["modifiers"]:
            cond = ability.get("condition")
            prefix = f"While {_condition_text(cond, card_type)}, " if cond else ""
            if "cost_reduction" in m:
                parts.append(f"{prefix}{m['filter']['trait']} cards you play cost {m['cost_reduction']} less.")
                continue
            subject = m["subject"]
            if subject == "this":
                who, s_ = ("it" if cond and "this_is" in cond else f"this {card_type}"), "s"
            else:
                who, s_ = _all_phrase(subject["all"]), ""
            if "keyword" in m:
                text = f"{who} {'has' if s_ else 'have'} {keyword_text(m['keyword'], m.get('value', 1))}."
            else:
                amount = m["amount"]
                n = amount if isinstance(amount, int) else amount["k"]
                sign = "+" if n > 0 else "−"
                text = f"{who} get{s_} {sign}{abs(n)} {m['stat']}{_amount_suffix(amount, '')}."
                if isinstance(amount, dict):
                    text = text.replace(f"(up to {amount['cap']})", f"(up to {sign}{amount['cap']})")
            parts.append(prefix + (text if prefix else _cap(text)))
        return " ".join(parts)

    body = Renderer(card_type).steps(ability["steps"])
    if kind == "on_resolve":
        return body
    lead = _trigger_text(ability["trigger"])
    cond = ability.get("condition")
    if cond:
        lead += f", if {_condition_text(cond, card_type)}"
    return f"{lead}, {_low(body)}"
