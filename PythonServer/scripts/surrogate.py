"""Trains and judges the deck surrogate (src/deck_search/surrogate.py).

    uv run python -m scripts.surrogate --arch gnn --data data/matchups/set_1000_cjp.heuristic.json \\
        --history data/elites/set_1000_cjp.json --table data/metagame/set_1000_cjp.heuristic.json \\
        --test data/matchups/heldout_200_cjp.heuristic.json --out models/surrogate_gnn.pt
    uv run python -m scripts.surrogate --load models/surrogate_gnn.pt --table data/metagame/set_1000_cjp.tcgnet_v8.json

--data: matchup files (scripts.matchups) to train on. --history: archives whose search history
(<archive>.history.json) trains the profile head. --table: saved metagame tables; their decks are
left out of training and the surrogate is judged on rebuilding them. --test: matchup files to
judge on (another set, or another agent). --init fine-tunes a saved surrogate; --load only judges.
"""
import argparse
import json
from pathlib import Path

from src.deck_search.matchup_data import MatchupData
from src.deck_search.surrogate import (Surrogate, TrainConfig, load_table, pair_metrics, pairs_of, profiles_of,
                                       table_report, train)
from src.game.terms import ASPECT_NAMES
from src.model.deck_gnn import DeckSurrogateNet


def report(surrogate: Surrogate, tables: list[Path], tests: list[Path]) -> dict:
    out = {"tables": {}, "tests": {}}
    for path in tests:
        m = pair_metrics(surrogate, pairs_of(MatchupData.load(path)))
        out["tests"][str(path)] = m
        print(f"{path}: Brier {m['brier']:.4f} (50%: {m['brier_50']:.4f}, floor {m['noise_floor']:.4f}), "
              f"explained {m['explained']:.0%}, r {m['correlation']:.2f} over {m['pairs']:,} pairs")
    for path in tables:
        r = table_report(surrogate, load_table(path))
        out["tables"][str(path)] = r
        print(f"{path} ({r['decks']} decks, {r['games']} games a pair): Brier {r['brier']:.4f} (50%: {r['brier_50']:.4f}, "
              f"floor {r['noise_floor']:.4f}), r {r['correlation']:.2f}, deck means' rank r {r['deck_mean_rank_correlation']:.2f}")
        print("  class means, real → predicted: " + ", ".join(
            f"{ASPECT_NAMES.get(c, c)} {v[0]:.1%} → {v[1]:.1%}" for c, v in sorted(r["class_means"].items(),
                                                                                  key=lambda kv: -kv[1][0])))
        fmt = lambda mix: ", ".join(f"{ASPECT_NAMES.get(c, c)} {v:.0%}" for c, v in mix.items())
        print(f"  smoothed mix, real: {fmt(r['mix']['real'])}; predicted: {fmt(r['mix']['predicted'])}")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, nargs="*", default=[])
    parser.add_argument("--history", type=Path, nargs="*", default=[])
    parser.add_argument("--table", type=Path, nargs="*", default=[])
    parser.add_argument("--test", type=Path, nargs="*", default=[])
    parser.add_argument("--arch", choices=("gnn", "sets"), default="gnn")
    parser.add_argument("--hidden", type=int, default=64)
    parser.add_argument("--layers", type=int, default=3)
    parser.add_argument("--init", type=Path, help="a saved surrogate to fine-tune")
    parser.add_argument("--load", type=Path, help="a saved surrogate to judge, without training")
    parser.add_argument("--out", type=Path)
    for name, value in vars(TrainConfig()).items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=type(value), default=value)
    args = parser.parse_args()

    if args.load:
        report(Surrogate.load(args.load), args.table, args.test)
        return
    held = {tuple(d) for path in args.table for d in load_table(path)["decks"]}
    pairs = [p for path in args.data for p in pairs_of(MatchupData.load(path), held)]
    profiles = []
    for archive in args.history:
        history = json.loads(archive.with_suffix(".history.json").read_text())
        profiles += profiles_of(history, json.loads(archive.read_text())["cards"], held)
    surrogate = Surrogate.load(args.init) if args.init else Surrogate(
        DeckSurrogateNet(args.arch, args.hidden, args.layers))
    cfg = TrainConfig(**{k: getattr(args, k) for k in vars(TrainConfig())})
    print(f"{surrogate.net.arch}: {sum(p.numel() for p in surrogate.net.parameters()):,} weights; "
          f"{len(pairs):,} pairs, {len(profiles):,} profiles, {len(held)} table decks held out")
    result = train(surrogate, pairs, profiles, cfg)
    out = args.out or Path(f"models/surrogate_{surrogate.net.arch}.pt")
    judged = report(surrogate, args.table, args.test)
    surrogate.save(out, {"config": vars(cfg), "data": [str(p) for p in args.data], "result": result, **judged})
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
