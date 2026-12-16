"""The learned cost model (src/cards/cost_model.py): train it on matchup data, or report what it
says about a card set.

    uv run python -m scripts.cost_model --data data/matchups/set_1000_cjp.heuristic.json \
        data/matchups/set_1000_cjp.heuristic_s1.json --eval data/matchups/heldout_200_cjp.heuristic.json \
        --out models/cost_heuristic.pt
    uv run python -m scripts.cost_model --load models/cost_heuristic.pt --data data/matchups/set_1000_cjp.tcgnet_v8.json \
        data/matchups/set_1000_cjp.tcgnet_v8_s1.json --out models/cost_v8.pt     # fine-tune on v8's games
    uv run python -m scripts.cost_model --load models/cost_v8.pt --report cardsets/set_1000_cjp.json
    uv run python -m scripts.cost_model --jitter 4 --from-data data/matchups/set_1000_cjp.heuristic.json --pairs 20000

--jitter N plays pairs of the matchup data's decks on N jittered copies of its set (cost_model.jitter:
half the cards' stats or cost nudged at random), so the model can tell what stats and mana are worth
apart from the abilities; the copies and their matchup data go to data/cost_model/.

Datasets on the same card set are trained as one. The report gives what a stat point and a mana
are worth, the vanilla fair line (against 2 × cost + 1), the cards furthest above and below the
average card, and each price group's mean surplus; --scales-before/--scales-after compare that
with how the price loop moved the groups. --price SET re-prices a set towards zero surplus
(cost_model.price_set) and writes it beside SET as <name>_m.json (or --set-out).
"""
import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import torch

from src.cards.cost_model import (CostModel, Games, TrainConfig, fair_line, games_of, group_surplus, jitter,
                                  metrics, point_value, price_set, stat_values, surpluses, train)
from src.cards.reprice import scales_of
from src.cards.schema import load_card_set, save_card_set
from src.deck_search.matchup_data import MatchupData, play_pairs
from src.paths import ROOT


def load_games(paths: list[Path]) -> list[Games]:
    """One Games per card set: datasets of the same set are joined."""
    by_set: dict[str, list[MatchupData]] = {}
    for p in paths:
        d = MatchupData.load(p)
        by_set.setdefault(d.cards, []).append(d)
    out = []
    for cards, datas in by_set.items():
        card_set = load_card_set(ROOT / cards)
        parts = [games_of(d, card_set=card_set) for d in datas]
        k = max(g.idx.size(1) for g in parts)
        pad = lambda t: torch.nn.functional.pad(t, (0, k - t.size(1)))
        out.append(Games(Path(cards).stem, parts[0].cards, torch.cat([pad(g.idx) for g in parts]),
                         torch.cat([pad(g.coef) for g in parts]), torch.cat([g.win for g in parts]),
                         torch.cat([g.games for g in parts]), torch.cat([g.curve for g in parts])))
    return out


def make_jittered(args):
    data = MatchupData.load(args.from_data)
    card_set = load_card_set(ROOT / data.cards)
    rng = np.random.default_rng(args.seed)
    out_dir = Path("data/cost_model")
    for seed in range(1, args.jitter + 1):
        jittered = jitter(card_set, seed)
        path = out_dir / f"{jittered.name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        save_card_set(jittered, path)
        rows = rng.choice(len(data.pairs), size=min(args.pairs, len(data.pairs)), replace=False)
        pairs = [(data.decks[data.pairs[r][0]], data.decks[data.pairs[r][1]]) for r in rows]
        print(f"{jittered.name}: {len(jittered.notes['jitter'])} cards nudged; playing {len(pairs):,} pairs with {args.agent}")
        played = play_pairs(jittered, str(path), pairs, agent=args.agent, games=data.games, workers=args.workers, seed=seed,
                            log=lambda s: print(s, flush=True))
        played.save(out_dir / f"{jittered.name}.{Path(args.agent).stem}.json")


def report(model: CostModel, args):
    card_set = load_card_set(args.report)
    stats = stat_values(model, card_set)
    point = point_value(stats)
    print(f"{card_set.name}: one stat point is {point:.4f} logits; +1 power {stats['power'] / point:.2f} points, "
          f"+1 health {stats['health'] / point:.2f}, +1 cost {stats['cost'] / point:+.2f}")
    print("  by cost (points): " + ", ".join(
        f"{c}: P {s['power'] / point:.2f} H {s['health'] / point:.2f} cost {s['cost'] / point:+.2f}"
        for c, s in stats["by_cost"].items()))
    if model.curve is not None:
        print("What a card's cost adds to a deck's curve (stat points, against an average card): " + ", ".join(
            f"{c}: {m / point:+.2f}" for c, m in enumerate(model.marginal)))
    line = fair_line(model, card_set)
    print(f"Vanilla fair line: stats ≈ {line['slope']:.2f} × cost + {line['intercept']:.2f} (the generator's rule: 2 × cost + 1)")
    print("  " + ", ".join(f"{c}: {s:.1f}" for c, s in line["fair_stats"].items()))
    rows = surpluses(model, card_set, stats)
    by_id = {c.id: c for c in card_set.cards}
    for title, part in (("Most above the average card", rows[:args.top]), ("Most below", rows[-args.top:][::-1])):
        print(f"{title} (surplus in stat points):")
        for r in part:
            c = by_id[r["id"]]
            text = json.dumps(c.abilities[0])[:110] if c.abilities else ", ".join(k for k, _ in c.keywords) or "vanilla"
            print(f"  {r['surplus']:+6.2f}  {r['id']} {r['name']} ({r['cost']} mana {r['power']}/{r['health']}) {text}")
    groups = group_surplus(rows)
    print("Price groups, mean surplus (cards):")
    print("  " + ", ".join(f"{g} {s:+.2f} ({n})" for g, (s, n) in groups.items()))
    if args.scales_before and args.scales_after:
        before, after = scales_of(load_card_set(args.scales_before)), scales_of(load_card_set(args.scales_after))
        common = [g for g in groups if g in before and g in after and before[g] != after[g]]
        if len(common) > 2:
            s = np.array([groups[g][0] for g in common])
            moved = np.array([np.log(after[g] / before[g]) for g in common])
            print(f"Against the price loop ({len(common)} groups it moved): correlation of surplus with log(scale change) "
                  f"{np.corrcoef(s, moved)[0, 1]:+.2f}")
            for g in sorted(common, key=lambda g: -groups[g][0]):
                print(f"  {g}: surplus {groups[g][0]:+.2f}, loop {before[g]:.2f} → {after[g]:.2f}")
    if args.save_report:
        args.save_report.write_text(json.dumps({"stats": stats, "fair_line": line, "cards": rows,
                                                "groups": groups}, indent=1))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, nargs="*", default=[], help="matchup data to train on")
    parser.add_argument("--eval", type=Path, nargs="*", default=[], help="matchup data to judge on only")
    parser.add_argument("--load", type=Path, help="a cost model to start from (or report on)")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--epochs", type=int, default=TrainConfig.epochs)
    parser.add_argument("--lr", type=float, default=TrainConfig.lr)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--curve", action="store_true", help="a new model also values each deck's mana curve")
    parser.add_argument("--report", type=Path, help="a card set to report on")
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument("--scales-before", type=Path)
    parser.add_argument("--scales-after", type=Path)
    parser.add_argument("--save-report", type=Path)
    parser.add_argument("--price", type=Path, help="a card set to re-price towards zero surplus (with --load)")
    parser.add_argument("--set-out", type=Path, help="where --price writes the new set (its name: the file's stem)")
    parser.add_argument("--jitter", type=int, default=0, help="jittered copies of --from-data's set to play")
    parser.add_argument("--from-data", type=Path, help="matchup data whose decks the jittered sets play")
    parser.add_argument("--pairs", type=int, default=20_000)
    parser.add_argument("--agent", default="heuristic")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    torch.set_num_threads(8)
    if args.jitter:
        return make_jittered(args)
    model = CostModel.load(args.load) if args.load else CostModel(curve=args.curve)
    if args.data:
        result = train(model, load_games(args.data), TrainConfig(epochs=args.epochs, lr=args.lr, seed=args.seed))
        for g in load_games(args.eval):
            print(f"Held-out set {g.name}: {metrics(model, g)}")
        if args.out:
            model.save(args.out, {"data": [str(p) for p in args.data], "best_val_brier": result["best_val_brier"]})
            print(f"Wrote {args.out}")
    if args.price:
        priced, changes = price_set(model, load_card_set(args.price), name=(args.set_out or args.price).stem)
        out = args.set_out or args.price.with_name(f"{args.price.stem}_m.json")
        save_card_set(priced, out)
        kinds = Counter(c.group.split(",")[0] for c in changes)
        print(f"Re-priced {len(changes)} cards ({dict(kinds)}); wrote {out}")
    if args.report:
        report(model, args)


if __name__ == "__main__":
    main()
