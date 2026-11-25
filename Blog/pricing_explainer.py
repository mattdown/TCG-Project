"""Pricing explainer: how the cards get their prices, animated for the blog (part 2a).

    uv run --project PythonServer python Blog/pricing_explainer.py              # Blog/build/pricing_explainer.html, opened
    uv run --project PythonServer --with playwright python Blog/pricing_explainer.py --render   # also the .mp4

Run from the repository root; it uses PythonServer's environment and reads saved runs (no games are played).

Three steps, each with the real numbers of the v8 price loop on set_1000_cjpt (PythonServer/data/price_loop/
set_1000_cjpt_v8 for rounds 1-4, set_1000_cjpt_v8b for round 5):

1. The first guess (src/cards/costing.py): a hand-written value for each effect, a share for what a card type pays
   for it, and a scale per price group; a unit pays its price out of its stat budget (2 x cost + 1), an action costs
   half its price in mana. Two real cards of the loop's final set are worked through with the code's own numbers.
2. Tuning the population (src/deck_search/price_loop.py, price_step): each round, a group's price moves with the
   correlation between how many of its cards a metagame deck holds and how well that deck does against the mix.
   The correlations are recomputed here from each round's decks and table, with the groups as the loop had them
   (a choose one went by its first option until 2026-11-25), and match the round files.
3. Per-card fixes (src/deck_search/card_fixes.py): the deck that still wins most has each card nerfed in turn on
   the same deals; the cards that carry it most get dearer. The carriers come from the loops' logs.
"""
import argparse
import json
import re
import webbrowser
from collections import Counter
from pathlib import Path

import numpy as np

from card_explorer import card_json  # next to this file; it puts PythonServer on the path
from card_generation_visualiser import OUT, render
from card_lab import bake, describe
from src.cards.costing import (EFFECT_VALUE, PRICE_SCALE, RANDOM_TARGET, TRIGGER_USES, ability_value,  # noqa: E402
                               price, price_group, round_points)
from src.cards.names import main_effect, static_kind  # noqa: E402
from src.cards.quality import narrowing  # noqa: E402
from src.cards.schema import Card, CardSet, load_card_set  # noqa: E402
from src.cards.vanilla import keyword_value, stat_budget  # noqa: E402
from src.game.terms import ASPECT_NAMES, TERMS  # noqa: E402

TEMPLATE = Path(__file__).with_name("pricing_explainer.html")
SUMMARY = ("How the cards of an AI-playtested trading card game get their prices: a hand-written first guess (a value "
           "for each effect, the vanilla rule of 2 stat points a mana plus 1, scales per price group), then tuning "
           "the whole population of cards by group from the metagame (a group's price follows the correlation "
           "between its cards in a deck and the deck's win rate against the equilibrium mix), then per-card fixes "
           "for the deck that still dominates (nerf each of its cards in turn on the same deals, and make the cards "
           "that carry it dearer). Real numbers from five rounds of the price loop.")
SERVER = Path(__file__).parents[1] / "PythonServer"
LOOPS = [SERVER / "data" / "price_loop" / "set_1000_cjpt_v8", SERVER / "data" / "price_loop" / "set_1000_cjpt_v8b"]
LOGS = [SERVER / "data" / "price_loop_cjpt_v8.log", SERVER / "data" / "price_loop_cjpt_v8b.log"]
START = SERVER / "cardsets" / "set_1000_cjpt.json"  # the set the loop started from
FINAL = LOOPS[-1] / "set_1000_cjpt.json"
WORKED = ("S4-058", "S4-239")  # Cinder Pelting (deal 7, an action) and Morel Lamplighter (on play, deal 5, a unit)
SCATTER = (2, "action, draw")  # the round and group shown as a scatter
GUARD = (3, "unit, discard")  # a group the min-usage guard kept from rising
TRACKED = ("action, draw", "action, deal_damage", "unit, deal_damage", "unit, summon", "unit, discard", "unit, draw")
TABLE_ROWS = ("deal_damage", "draw", "defeat", "return_to_hand", "freeze", "discard", "damage_hero", "heal_hero")


def loop_group(card: Card) -> str:
    """A card's price group as the loop had it: a choose one went by its first option (costing.price_group
    since 2026-11-25 uses its priciest one). With this the round files' correlations come out exactly."""
    if not card.abilities:
        return "unit, keywords" if card.keywords else "unit, vanilla"
    a = card.abilities[0]
    return f"{card.type}, " + (f"static {static_kind(a)}" if a["kind"] == "static" else main_effect(a))


def rounds() -> list[dict]:
    """Every round of the loop, in order: rounds 1-4 of the first run, then the one more round."""
    return [json.loads(p.read_text()) for loop in LOOPS for p in sorted(loop.glob("round_*.json"))]


def worked(card: Card, scales: dict[str, float]) -> dict:
    """One card's price, step by step, for abilities of one effect with a whole-number amount (the two shown)."""
    a = card.abilities[0]
    effect = next(s for s in a["steps"] if "effect" in s)
    op, amount = effect["effect"], effect["amount"]
    random_ = any(s.get("choose", {}).get("chooser") == "random" for s in a["steps"])
    group = price_group(a, card.type)
    steps = [{"label": f"{op.replace('_', ' ')}: {EFFECT_VALUE[op]:g} a point", "factor": EFFECT_VALUE[op] * amount,
              "tex": f"{EFFECT_VALUE[op]:g} \\times {amount}"}]
    if random_:
        steps.append({"label": "a random target", "factor": RANDOM_TARGET, "tex": f"\\times {RANDOM_TARGET:g}"})
    if a["kind"] == "triggered":
        event = a["trigger"]["event"]
        steps.append({"label": f"how often it fires ({event.replace('_', ' ')})", "factor": TRIGGER_USES[event],
                      "tex": f"\\times {TRIGGER_USES[event]:g}"})
    steps.append({"label": f"what {'an' if card.type == 'action' else 'a'} {card.type} pays", "factor": PRICE_SCALE[card.type],
                  "tex": f"\\times {PRICE_SCALE[card.type]:g}"})
    steps.append({"label": f"group scale: {group}", "factor": scales[group], "tex": f"\\times {scales[group]:.2f}"})
    value = 1.0
    for s in steps:
        value *= s["factor"]
        s["running"] = round(value, 2)
    assert narrowing(a) == 0 and abs(value - price(a, card.type, scales)) < 1e-6, card.id
    assert abs(value / scales[group] - ability_value(a, card.type)) < 1e-6, card.id
    points = round_points(value)
    out = {"card": card_json(card), "group": group, "steps": steps, "price": round(value, 2), "points": points}
    if card.type == "action":
        out["cost"] = round_points(value / 2)
    else:
        out["budget"] = stat_budget(card.cost)
        out["keywords"] = keyword_value(dict(card.keywords))
        out["stats"] = out["budget"] - points - out["keywords"]
    return out


def scatter(r: dict, group: str, card_set: CardSet, sizes: Counter) -> dict:
    """One round's decks: how many of the group's cards each holds against its win rate against the mix."""
    mix = np.array(r["mix"])
    value = np.array(r["table"]) @ mix
    n = np.array([sum(loop_group(card_set[i]) == group for i in d) for d in r["decks"]], dtype=float)
    corr = float(np.corrcoef(n, value)[0, 1])
    cfg = r["config"]
    change = max(-cfg["max_change"], min(cfg["max_change"], cfg["step"] * corr))
    return {"round": r["round_no"], "group": group, "size": sizes[group], "corr": round(corr, 3),
            "stored": r["correlation"][group], "usage": round(float(n @ mix), 2), "change": round(change, 4),
            "old": r["scales"].get(group, 1.0), "new": r["changed"].get(group),
            "points": [{"n": int(k), "v": round(float(v), 4), "w": round(float(w), 4), "c": c}
                       for k, v, w, c in zip(n, value, mix, r["classes"])]}


def carriers() -> list[dict]:
    """Each round's per-card step from the logs: the dominant deck, its top five carriers and what was nerfed."""
    out = []
    head = re.compile(r"per-card: deck (\d+) \((\w+)\) ([\d.]+)% against the population, ([\d.]+)% against its "
                      r"field of (\d+); most carried by (.*)")
    for log in LOGS:
        for line in log.read_text().splitlines():
            if m := head.search(line):
                top = [{"id": i, "name": n, "effect": float(e) / 100}
                       for i, n, e in re.findall(r"(S\d+-\d+) (.+?) ([+-][\d.]+)%", m[6])]
                out.append({"deck": int(m[1]), "class": m[2], "value": float(m[3]) / 100, "field_value": float(m[4]) / 100,
                            "field": int(m[5]), "top": top})
    return out


def repriced() -> list[int]:
    return [int(n) for log in LOGS for n in re.findall(r"repriced (\d+) cards", log.read_text())]


def pricing_data() -> dict:
    start, final = load_card_set(START), load_card_set(FINAL)
    rs = rounds()
    for k, r in enumerate(rs):
        r["round_no"] = k + 1
    sizes = Counter(loop_group(c) for c in start.cards)
    cfg = rs[0]["config"]

    # Scales through the rounds: each round starts from the last one's, moved by the groups it changed.
    trajectory = {g: [rs[0]["scales"].get(g, 1.0)] + [(r["scales"] | r["changed"]).get(g, 1.0) for r in rs] for g in TRACKED}
    per_card = carriers()
    fixes = [f | {"round": k + 1} for k, r in enumerate(rs) for f in r["fixes"]]
    assert [p["deck"] for p in per_card] == [r["fixes"][0]["deck"] for r in rs if r["fixes"]]
    shown = {f["card"] for f in fixes} | set(WORKED)
    cards = {}
    for i in sorted(shown):
        cards[i] = card_json(final[i])
    best = [{"round": k + 1, "best": r["after"]["balance"]["best_vs_field"],
             "class": per_card[k]["class"] if k < len(per_card) else None} for k, r in enumerate(rs)]
    finals = [json.loads((loop / "final.json").read_text())["after"]["balance"]["best_vs_field"] for loop in LOOPS]
    return {
        "config": {k: cfg[k] for k in ("step", "dead_band", "max_change", "min_cards", "min_usage", "fix_target",
                                       "fix_max", "fix_games", "fix_field_per_class", "games", "population")},
        "terms": {"hero": TERMS["hero"], "unit": TERMS["unit"]},
        "classes": {a: n for a, n in ASPECT_NAMES.items()},
        "vanilla": [{"cost": c, "budget": stat_budget(c)} for c in range(1, 11)],
        "learned": {"slope": 2.09, "intercept": 1.5, "power": 1.03, "health": 0.97, "mana": 1.74},  # results.md, v8 + jitter
        "table": [{"effect": e, "value": EFFECT_VALUE[e]} for e in TABLE_ROWS],
        "price_scale": PRICE_SCALE,
        "worked": [worked(final[i], final.notes["group_scale"]) for i in WORKED],
        "groups": len({loop_group(c) for c in start.cards if c.abilities}),
        "sizes": [{"group": g, "cards": n} for g, n in sizes.most_common() if g not in ("unit, keywords", "unit, vanilla")][:10],
        "scatter": scatter(rs[SCATTER[0] - 1], SCATTER[1], start, sizes),
        "guard": scatter(rs[GUARD[0] - 1], GUARD[1], start, sizes),
        "trajectory": trajectory,
        "changed": [len(r["changed"]) for r in rs],
        "repriced": repriced(),
        "carriers": per_card,
        "fixes": fixes,
        "best": best,
        "finals": finals,  # the first run's final table (after round 4), then the one-more-round's (after round 5)
        "cards": cards,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=OUT / "pricing_explainer.html")
    parser.add_argument("--render", action="store_true", help="also render the video next to the page (needs playwright)")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    data = pricing_data()
    keys = {c["art"] for c in data["cards"].values()}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(describe(bake(TEMPLATE, data, keys), "How cards get their prices", SUMMARY))
    print(f"Wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")
    if args.render:
        render(args.out, args.out.with_suffix(".mp4"), args.fps)
    elif not args.no_browser:
        webbrowser.open(args.out.resolve().as_uri())


if __name__ == "__main__":
    main()
