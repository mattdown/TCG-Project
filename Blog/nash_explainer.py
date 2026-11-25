"""Nash explainer: the metagame's matchup table, its equilibrium, and how double oracle grows the population of
decks with best responses, animated for the blog (part 2a).

    uv run --project PythonServer python Blog/nash_explainer.py            # Blog/build/nash_explainer.html, opened
    uv run --project PythonServer --with playwright python Blog/nash_explainer.py --render   # also the .mp4

Run from the repository root; it uses PythonServer's environment and takes a few seconds. Everything on the page
is real except the rock-paper-scissors example, which the page labels as an illustration:

- the table is the final matchup table of the price loop on set_1000_cjpt (data/price_loop/set_1000_cjpt_v8b/
  final.json): 36 elite decks, every pair played 20 times by the tcgnet_v8 agent; a cell is the row deck's win rate;
- its Nash equilibrium (metagame.nash, regret matching+) and the smoothed equilibrium the loop uses
  (metagame.qre, the logit quantal response at temperature 0.02), worked out here on that table. Their
  robustness is shown on noisy copies of the table: each cell redrawn as 20 games at its own win rate;
- the double-oracle rounds are the loop's own records: the four rounds of set_1000_cjpt_v8, then one more round
  (set_1000_cjpt_v8b), with each round's table before and after its best responses, the class shares of both
  mixes and each best response's win rate against the mix it answered (worked out from the round's table, the
  same games the loop played; the log's "+x against the mix" is the search's own health-difference score).

The loop also reprices cards between rounds (the pricing explainer covers that); this page only follows the decks.
"""
import argparse
import json
import re
import webbrowser
from pathlib import Path

import numpy as np

from card_generation_visualiser import OUT, render  # next to this file; it puts PythonServer on the path
from card_lab import bake, describe
from src.cards.schema import load_card_set  # noqa: E402
from src.deck_search.metagame import effective_number, exploitability, nash, qre  # noqa: E402
from src.game.decks import deck_class  # noqa: E402
from src.game.terms import ASPECT_NAMES, ASPECTS  # noqa: E402

TEMPLATE = Path(__file__).with_name("nash_explainer.html")
SUMMARY = ("How an AI-playtested trading card game finds its metagame: a matchup table of 36 elite decks played by a "
           "self-play agent, why a table needs an equilibrium rather than an average (rock-paper-scissors), the Nash "
           "equilibrium and the smoothed (quantal response) equilibrium that survives noisy win rates, effective "
           "decks and classes as balance targets, and double oracle: search each class's best response to the mix, "
           "add it to the table, solve again, round by round.")
DATA = Path(__file__).parents[1] / "PythonServer" / "data"
LOOPS = [("set_1000_cjpt_v8", DATA / "price_loop_cjpt_v8.log"), ("set_1000_cjpt_v8b", DATA / "price_loop_cjpt_v8b.log")]
CARDS = DATA / "price_loop" / "set_1000_cjpt_v8b" / "set_1000_cjpt.json"
TEMPERATURE = 0.02  # the loop's (LoopConfig.temperature)
# The rounds keep the mixes the loop itself recorded; before 2026-11-25 metagame.qre could cycle at low temperature,
# so those are a little off its fixed point (the final table's 10.6 effective decks against 11.5 settled).
GAMES = 20  # games a pair in the loop's tables
RESAMPLES = 20  # noisy copies of the table
TOY = [[0.5, 0.3, 0.7], [0.7, 0.5, 0.3], [0.3, 0.7, 0.5]]  # the illustration: each deck beats the next one 70%


def best_responses(log: Path) -> list[dict[str, float]]:
    """Each round's "best response <class>: +x against the mix" lines from a loop's log."""
    rounds, current = [], {}
    for line in log.read_text().splitlines():
        if m := re.match(r"\s+best response (\S+): ([+-][\d.]+) against the mix", line):
            current[m[1]] = float(m[2])
        elif re.match(r"round \d+:", line):
            rounds.append(current)
            current = {}
    return rounds


def shares(mix, classes) -> dict[str, float]:
    out = {a: 0.0 for a in ASPECTS}
    for w, c in zip(mix, classes):
        out[c or "neutral"] = out.get(c or "neutral", 0.0) + float(w)
    return {a: round(v, 4) for a, v in out.items() if v > 0 or a in ASPECTS}


def mix_stats(table: np.ndarray, mix: np.ndarray, classes: list) -> dict:
    s = shares(mix, classes)
    return {"decks": round(effective_number(mix), 2), "effective_classes": round(effective_number(s.values()), 2),
            "classes": s, "best_vs_field": round(float(table.mean(1).max()), 4),
            "exploitability": round(exploitability(table, mix), 4), "support": int((mix >= 0.01).sum())}


def rounds_data(card_set) -> list[dict]:
    """The double-oracle rounds, in order: the population's table and mix, the best responses added, the new mix."""
    out = []
    for name, log in LOOPS:
        found = best_responses(log)
        files = sorted((DATA / "price_loop" / name).glob("round_*.json"))
        for path, brs in zip(files, found):
            r = json.loads(path.read_text())
            table, classes = np.array(r["table"]), r["classes"]
            n = len(table) - len(brs)  # the best responses are the decks the round added, at the end
            before = qre(table[:n, :n], TEMPERATURE)
            after = np.array(r["mix"])
            responses = [{"class": classes[k], "win": round(float(table[k, :n] @ before), 4),
                          "score": brs.get(classes[k])} for k in range(n, len(table))]
            out.append({"loop": name, "round": len(out) + 1, "population": n, "added": len(table) - n,
                        "before": mix_stats(table[:n, :n], before, classes[:n]),
                        "after": mix_stats(table, after, classes), "responses": responses,
                        "fixes": [f["card"] for f in r["fixes"]]})
        final = json.loads((DATA / "price_loop" / name / "final.json").read_text())
        table = np.array(final["table"])
        classes = [deck_class([card_set[i] for i in d]) for d in final["decks"]]
        out[-1]["final"] = mix_stats(table, np.array(final["mix"]), classes)
    return out


def rounds_final() -> dict:
    """The loop's own record of its final table (its smoothed mix at the default damping)."""
    return json.loads((DATA / "price_loop" / LOOPS[-1][0] / "final.json").read_text())["after"]["balance"]


def resampled(table: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """The table as if every pair were played again: GAMES games at its own win rate, kept zero-sum."""
    noisy = rng.binomial(GAMES, np.clip(table, 0, 1)) / GAMES
    upper = np.triu(noisy, 1)
    out = upper + (1 - upper.T) * np.tril(np.ones_like(table), -1)
    np.fill_diagonal(out, 0.5)
    return out


def run(seed: int = 0) -> dict:
    card_set = load_card_set(CARDS)
    final = json.loads((DATA / "price_loop" / "set_1000_cjpt_v8b" / "final.json").read_text())
    table = np.array(final["table"])
    classes = [deck_class([card_set[i] for i in d]) for d in final["decks"]]
    smooth, exact = qre(table, TEMPERATURE), nash(table)
    # Order the decks by class (the ring's order), then by their share of the smoothed mix.
    order = sorted(range(len(table)), key=lambda k: (ASPECTS.index(classes[k]) if classes[k] else 99, -smooth[k]))
    t, cl = table[np.ix_(order, order)], [classes[k] for k in order]
    smooth, exact = smooth[order], exact[order]

    rng = np.random.default_rng(seed)
    moves = {"nash": [], "smooth": []}
    support = []
    for _ in range(RESAMPLES):
        noisy = resampled(t, rng)
        again = nash(noisy)
        moves["nash"].append(0.5 * np.abs(again - exact).sum())
        moves["smooth"].append(0.5 * np.abs(qre(noisy, TEMPERATURE) - smooth).sum())
        support.append(int((again >= 0.01).sum()))
    toy = np.array(TOY)
    rounds = rounds_data(card_set)
    rounds[-1]["final"] = mix_stats(t, smooth, cl)  # the table solved above, so the page quotes one equilibrium
    return {
        "config": {"temperature": TEMPERATURE, "loop_final": rounds_final(), "games": GAMES, "resamples": RESAMPLES, "decks": len(t),
                   "target": 0.6, "agent": "tcgnet_v8"},
        "classes": [{"aspect": a, "name": ASPECT_NAMES[a]} for a in ASPECTS],
        "table": {"cells": np.round(t, 3).tolist(), "classes": cl,
                  "field": np.round(t.mean(1), 4).tolist(),
                  "nash": np.round(exact, 5).tolist(), "smooth": np.round(smooth, 5).tolist(),
                  "vs_nash": np.round(t @ exact, 4).tolist(), "vs_smooth": np.round(t @ smooth, 4).tolist(),
                  "nash_stats": mix_stats(t, exact, cl), "smooth_stats": mix_stats(t, smooth, cl)},
        "noise": {k: round(float(np.mean(v)), 3) for k, v in moves.items()} | {"nash_support": [min(support), max(support)]},
        "toy": {"cells": TOY, "nash": np.round(nash(toy), 3).tolist(), "field": toy.mean(1).tolist()},
        "rounds": rounds,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=OUT / "nash_explainer.html")
    parser.add_argument("--render", action="store_true", help="also render the video next to the page (needs playwright)")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    data = run()
    s, n = data["table"]["smooth_stats"], data["table"]["nash_stats"]
    print(f"{data['config']['decks']} decks: Nash {n['decks']:.1f} effective decks ({n['support']} with 1%+), "
          f"smoothed {s['decks']:.1f}; under noise the mix moves {data['noise']['nash']:.0%} (Nash) "
          f"against {data['noise']['smooth']:.0%} (smoothed); {len(data['rounds'])} rounds")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(describe(bake(TEMPLATE, data, set()), "The metagame: Nash and double oracle", SUMMARY))
    print(f"Wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")
    if args.render:
        render(args.out, args.out.with_suffix(".mp4"), args.fps)
    elif not args.no_browser:
        webbrowser.open(args.out.resolve().as_uri())


if __name__ == "__main__":
    main()
