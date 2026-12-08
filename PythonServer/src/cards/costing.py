"""A rough value for abilities, in stat-budget points, so cards with abilities can be costed.

This is a hand-written first guess, not data: it's a prior about how much things are worth,
and the learned cost model replaces it later (docs/technical-plan.md section 10). One budget
point is one point of power or health (see vanilla.py).
"""
import math

from src.cards.names import main_effect, static_kind
from src.cards.quality import narrowing
from src.cards.vanilla import KEYWORD_VALUE, keyword_value

# Value of one use of each effect on one target, per point of its amount where it has one.
EFFECT_VALUE = {
    "deal_damage": 1.0, "remove_damage": 0.5, "defeat": 4.0, "return_to_hand": 3.0, "freeze": 1.5,
    "draw": 2.0, "discard": 1.5, "heal_hero": 0.5, "damage_hero": 1.0, "gain_crystal": 2.5,
    "grant_keyword": 1.0, "discard_card": 1.0,
}
# Drawing n cards at once is worth more than n draws of one: it digs for answers now. Each card after
# the first adds this much on top (draw 3 costs 1.5x three draws of one; playtest, 2026-12-08).
DRAW_EXTRA = 0.25
STAT_VALUE = {"power": 0.5, "health": 0.5}  # per point, for one turn
BUFF_VALUE = 1.0  # per lasting point: a unit's own stats are one point each
ALL_TARGETS = 2.0  # hitting everything that matches, instead of one chosen card
REMOVE_ALL_DAMAGE = 3  # treated as removing this much

# How often an ability gets used per card played, relative to "when played": hits per card played
# in self-play (`scripts/experiments.py fire`, 2026-11-18, tcgnet_v7g2 on set_1000_g2). The
# 2026-10-22 rates (league model, set_200) were mostly higher; "another played" was only measured
# narrowed (its rate here is that divided by narrowed "when played", 0.73).
TRIGGER_USES = {"on_play": 1.0, "on_defeated": 0.77, "on_attack_hero": 0.43, "on_attack": 0.79,
                "start_of_turn": 0.64, "end_of_turn": 1.31, "another_played": 0.33, "opposing_defeated": 1.26,
                "ally_defeated": 0.87, "damaged": 0.43, "action_played": 0.51, "token_summoned": 0.32,
                # The second grammar batch, measured with v8 (`experiments.py fire`, set_1000_cbr, 2026-12-03).
                "card_drawn": 1.28, "attack_survived": 0.77, "ally_buffed": 0.10, "end_of_each_turn": 1.82}
NARROW_FACTOR = 0.5  # per condition or restriction (quality.narrowing): each about halved the hits measured
IF_FACTOR = 0.5  # "if it was defeated, …"
CHOICE_PREMIUM = 1.1  # a choose one is worth a little more than its best option: you pick the one that fits
CHOICE_BALANCE = 0.5  # an option priced under this share of another is never picked: not a real choice
RANDOM_TARGET = 0.85  # a random target instead of a chosen one (0.65 guessed; cards with one measured 1.23-1.38x
                      # underpriced at that, experiments.py effects, 2026-11-18)


def _amount(amount) -> float:
    if amount is None:
        return 1
    if amount == "all":
        return REMOVE_ALL_DAMAGE
    if isinstance(amount, int):
        return amount
    if "per" in amount:
        return amount["cap"] / 2  # about half the cap, on average
    return 2  # the stat of an earlier choice


def effect_value(step: dict, card_type: str | None = None) -> float:
    """The step's rough value; with `card_type`, what that card pays for it (see PRICE_SCALE)."""
    op = step["effect"]
    if op == "modify_stat":  # a scaling amount multiplies the change
        value = STAT_VALUE[step["stat"]] * abs(step["delta"]) * _amount(step.get("amount"))
    elif op == "buff":
        value = BUFF_VALUE * (step["power"] + step["health"]) * _amount(step.get("amount"))
    elif op == "summon":  # a body in play, like a unit's own stats and keywords
        token = step["token"]
        value = _amount(step["amount"]) * (BUFF_VALUE * (token["power"] + token["health"])
                                           + keyword_value(token.get("keywords", {})))
    elif op == "weaken":  # a lasting point taken from an enemy unit is worth what a buff point gives
        value = BUFF_VALUE * (step["power"] + step["health"]) * _amount(step.get("amount"))
    elif op == "decay":  # a drawback: the points this unit loses, priced below zero
        value = -BUFF_VALUE * (step["power"] + step["health"])
    elif op == "grant_keyword":
        value = KEYWORD_VALUE[step["keyword"]] * step.get("value", 1) * 0.5  # for one turn
    elif op == "draw" and isinstance(step.get("amount"), int):  # each extra card at once is worth more
        n = step["amount"]
        value = EFFECT_VALUE[op] * n * (1 + DRAW_EXTRA * (n - 1))
    else:
        value = EFFECT_VALUE[op] * _amount(step.get("amount"))
    if isinstance(step["target"], dict) and "all" in step["target"]:
        value *= ALL_TARGETS
    if card_type:
        value *= 1.0 if op in STAT_RATE else PRICE_SCALE[card_type]
    return value


def steps_value(steps: list, card_type: str | None = None, random_names: frozenset = frozenset(),
                scales: dict[str, float] | None = None) -> float:
    """With `scales`, each effect is priced at its own group's scale ("action, summon" for a summon,
    wherever it is in the tree): groups are calibrated apart, so a follow-up summon on a damage card
    isn't worth the damage scale (Cinder Sting, "deal 2; if defeated, summon two 3/1s", 10 mana)."""
    total = 0.0
    for step in steps:
        if "choose" in step and step["choose"].get("chooser") == "random":
            random_names = random_names | {step["as"]}
        elif "repeat" in step:
            total += step["repeat"] * steps_value(step["steps"], card_type, random_names, scales)
        elif "effect" in step:
            target = step["target"]
            random_ = isinstance(target, dict) and target.get("ref") in random_names
            # Decay's price is below zero, where a group scale would work backwards (a lower price, more stats):
            # it keeps the table's price and per-card fixes adjust its cards.
            scale = (scales.get(f"{card_type}, {step['effect']}", 1.0)
                     if scales is not None and step["effect"] != "decay" else 1.0)
            total += effect_value(step, card_type) * (RANDOM_TARGET if random_ else 1.0) * scale
        elif "if" in step:
            total += IF_FACTOR * steps_value(step["then"], card_type, random_names, scales)
        elif "may" in step:
            # What you get, less what you pay; never worth less than nothing, since you can decline.
            total += max(0.0, steps_value(step["if_you_do"], card_type, random_names, scales)
                         - steps_value(step["may"], card_type, random_names, scales))
        elif "choose_one" in step:
            total += CHOICE_PREMIUM * max(steps_value(b, card_type, random_names, scales) for b in step["choose_one"])
    return total


def static_value(ability: dict, card_type: str | None = None) -> float:
    total = 0.0
    for m in ability["modifiers"]:
        if "cost_reduction" in m:
            total += 2.0
            continue
        many = m["subject"] != "this"
        if "keyword" in m:
            value = KEYWORD_VALUE[m["keyword"]] * m.get("value", 1)
        else:
            value = STAT_VALUE[m["stat"]] * 2 * abs(_amount(m["amount"]))  # lasting, not one turn
        total += value * (ALL_TARGETS if many else 1)
    return total * NARROW_FACTOR ** narrowing(ability) * (PRICE_SCALE[card_type] if card_type else 1.0)


def ability_value(ability: dict, card_type: str | None = None, scales: dict[str, float] | None = None) -> float:
    """Rough value of one ability in budget points; with `card_type`, its price before group scales
    (see price); with `scales` too, each effect at its own group's scale."""
    kind = ability["kind"]
    if kind == "static":
        return static_value(ability, card_type)
    value = steps_value(ability["steps"], card_type, scales=scales)
    if kind == "on_resolve":
        value *= NARROW_FACTOR ** narrowing(ability)
    elif kind == "triggered":
        value *= TRIGGER_USES[ability["trigger"]["event"]] * NARROW_FACTOR ** narrowing(ability)
    return value if value < 0 else max(value, 0.5)  # below zero only for a drawback (decay)


# What a card pays for its ability, as a share of the rough value above: units pay in stats,
# actions in mana (one mana per two points). Lasting stats (STAT_RATE) pay the full value: the
# share corrects the table's overvalued one-shot effects, and a lasting point is worth what a
# unit's own stat point is. Measured in self-play (`scripts/experiments.py
# scale`, 2026-10-22): a deck tied with a copy whose abilities were swapped for stats (units) or
# whose actions were swapped for vanilla units (actions) at about these shares. The learned cost
# model replaces both.
PRICE_SCALE = {"unit": 0.4, "action": 0.2}
STAT_RATE = ("buff", "summon", "weaken", "decay")


# Each group's own correction on top: the price at which a deck with 10 cards of the group ties
# with the same deck with them refunded (units) or swapped for vanilla units (actions), as a share
# of the price above (`experiments.py effects`). First measured 2026-10-23 (tcgnet_v3 on set_1000);
# re-measured 2026-11-18 with tcgnet_v6b on set_1000_g2 at 0.5-2.5x the prices of the time, and
# each group that crossed 50% got its old scale times the crossing. Removal had been priced for a
# weak agent: damage now costs about 1.5x (actions) and 2.3x (units) what it did. Action draw
# measured 0.7 but stays: deck search puts it in elites twice as often as random decks do
# (results.md), the first group where average decks and the best decks disagree. Groups whose
# win rate didn't cross 50% keep their scale; units whose scale was a floor (draw, summon,
# heal_hero, gain_crystal) were then tested at up to 8x and take their crossing too. "Choose one"
# needed no change of its own once those were fixed (actions measured 0.94). Groups not listed keep 1.
GROUP_SCALE: dict[str, float] = {
    "action, deal_damage": 3.45, "action, draw": 1.7, "action, buff": 0.62, "action, summon": 0.77,
    "unit, deal_damage": 3.28, "unit, discard": 3.44, "unit, return_to_hand": 2.47, "unit, damage_hero": 0.6,
    "unit, freeze": 2.0,  # won 58% even at the lowest price in 2026-10: worth at least double
    "unit, draw": 1.23, "unit, summon": 0.57, "unit, heal_hero": 0.82, "unit, gain_crystal": 0.91,
    **{f"unit, {g}": 0.3 for g in ("buff", "grant_keyword", "modify_stat",
                                    "remove_damage", "static self_keyword", "static self_situational")},
}


def round_points(value: float) -> int:
    """A unit's price in whole stat points: to the nearest, halves up, so a small ability can be free."""
    return math.floor(value + 0.5)


def options(ability: dict) -> list[dict]:
    """A choose one as one ability per option (its choose-one step replaced by that option's
    steps); empty for any other ability. Options are priced apart because groups are calibrated
    apart: a draw option and a summon option aren't in the same units until each has its own
    group's scale (Ember Gossip, "draw 2 or summon two 2/1s", priced as draw, cost 10 mana)."""
    steps = ability.get("steps", [])
    at = next((i for i, step in enumerate(steps) if "choose_one" in step), None)
    if at is None:
        return []
    return [ability | {"steps": steps[:at] + branch + steps[at + 1:]} for branch in steps[at]["choose_one"]]


def price_group(ability: dict, card_type: str) -> str:
    """Cards are calibrated in groups: card type and main effect ("unit, deal_damage", "action,
    summon"), or the kind of static ability ("unit, static lord"). A choose one is in its priciest
    option's group (at GROUP_SCALE, so a card doesn't change groups as the loop moves prices)."""
    if opts := options(ability):
        return price_group(max(opts, key=lambda o: price(o, card_type)), card_type)
    what = f"static {static_kind(ability)}" if ability["kind"] == "static" else main_effect(ability)
    return f"{card_type}, {what}"


def price(ability: dict, card_type: str, scales: dict[str, float] | None = None) -> float:
    """What a card with this ability pays for it, in budget points; `scales` replaces GROUP_SCALE.
    Each effect pays its own group's scale, so a choose one pays CHOICE_PREMIUM times its best
    option in that option's group; a static ability pays its kind's."""
    scales = GROUP_SCALE if scales is None else scales
    if ability["kind"] == "static":
        return ability_value(ability, card_type) * scales.get(price_group(ability, card_type), 1.0)
    return ability_value(ability, card_type, scales)


def effects_in(steps: list) -> list[str]:
    """Every effect an ability's steps can make, anywhere in the tree."""
    out = []
    for step in steps:
        if "effect" in step:
            out.append(step["effect"])
        for key in ("steps", "then", "may", "if_you_do"):
            out += effects_in(step.get(key, []))
        for branch in step.get("choose_one", []):
            out += effects_in(branch)
    return out


def price_shares(ability: dict, card_type: str, scales: dict[str, float] | None = None) -> dict[str, float]:
    """Each group's share of what the card pays: how much of its price moves when that group's
    scale does. A two-effect card ("draw 3, deal 5 to the enemy hero") pays into both groups, so
    both should answer for how it does. A static ability is all its kind's group."""
    scales = GROUP_SCALE if scales is None else scales
    own = price_group(ability, card_type)
    if ability["kind"] == "static":
        return {own: 1.0}
    base = price(ability, card_type, scales)
    moves = {}
    for g in {f"{card_type}, {e}" for e in effects_in(ability["steps"]) if e != "decay"}:
        moved = price(ability, card_type, scales | {g: scales.get(g, 1.0) * 1.01}) - base
        if moved > 1e-9:
            moves[g] = moved
    total = sum(moves.values())
    return {g: m / total for g, m in moves.items()} if total else {own: 1.0}


def lopsided_choice(ability: dict, card_type: str, scales: dict[str, float] | None = None) -> list[str]:
    """A choose one whose cheapest option is priced under CHOICE_BALANCE of its best is no choice:
    the best one is always picked. Options of the same shape are compared exactly by
    quality.dominated_options; this compares any two, by price, so it is only as good as the prices."""
    prices = [price(o, card_type, scales) for o in options(ability)]
    if not prices or min(prices) >= CHOICE_BALANCE * max(prices):
        return []
    lo, hi = prices.index(min(prices)), prices.index(max(prices))
    return [f"choose one: option {lo + 1} is worth under half of option {hi + 1} "
            f"(price {prices[lo]:.1f} against {prices[hi]:.1f}), so it would never be picked"]
