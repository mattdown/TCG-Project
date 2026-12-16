"""Prices a set with the cost model in small steps, with fresh games between them
(src/cards/price_steps.py: an ensemble, bounded moves, a trust region).

    uv run python -m scripts.price_steps data/price_loop/set_2000_p3c_v11_loop/set_2000_p3c.json \\
        --pretrain data/matchups/set_2000_p3c.heuristic.json data/cost_model/set_2000_p3c_j[123].heuristic.json \\
        --archive data/elites/set_2000_p3c_vs_final.json \\
        --data data/matchups/set_2000_p3c.tcgnet_v11.json data/cost_model/set_2000_p3c_j1.tcgnet_v11.json \\
        --agent models/tcgnet_v11.pt --steps 4 --out data/price_steps/set_2000_p3c

--data is the games the model has already seen (any card sets; datasets of a set are joined). Each
step's games are pairs of decks from the archive's history plus --random random decks (so cards the
search never played get some evidence), played at that step's prices. Writes, in --out, each step's
set (<name>_s<k>.json) and games, the members' predictions of each step's games before training on
them, the members after each step (member_<i>.pt) and a summary (steps.json). --resume carries on
from the last step, e.g. with --damping 0.5 --max-points 1 once the big moves are done.
"""
import argparse
import json
import time
from collections import Counter
from pathlib import Path

import torch

from scripts.cost_model import load_games
from src.cards.cost_model import CostModel, games_of
from src.cards.price_steps import StepConfig, ensemble_metrics, fine_tune, pretrain, step_prices
from src.cards.schema import load_card_set, save_card_set
from src.deck_search.matchup_data import MatchupData, deck_pool, play_pairs, sample_pairs
from src.paths import ROOT


def curve(card_set, kind: str) -> dict[int, int]:
    return dict(sorted(Counter(c.cost for c in card_set.cards if c.type == kind).items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cards", type=Path)
    parser.add_argument("--model", type=Path, help="the cost model the members start from (without --pretrain)")
    parser.add_argument("--data", type=Path, nargs="*", default=[], help="matchup data the model has seen")
    parser.add_argument("--pretrain", type=Path, nargs="*", default=[],
                        help="train each member from scratch on this data first (then on --data), instead of from --model")
    parser.add_argument("--archive", type=Path, required=True, help="a MAP-Elites archive: the decks to play")
    parser.add_argument("--agent", default="heuristic")
    parser.add_argument("--steps", type=int, default=4)
    parser.add_argument("--pairs", type=int, default=4000, help="fresh pairs a step")
    parser.add_argument("--games", type=int, default=8)
    parser.add_argument("--random", type=int, default=2000, help="random decks added to the archive's")
    parser.add_argument("--members", type=int, default=StepConfig.members)
    parser.add_argument("--z", type=float, default=StepConfig.z)
    parser.add_argument("--max-mana", type=int, default=StepConfig.max_mana)
    parser.add_argument("--max-points", type=int, default=StepConfig.max_points)
    parser.add_argument("--damping", type=float, default=StepConfig.damping)
    parser.add_argument("--curve", action="store_true", help="members also value each deck's mana curve (with --pretrain)")
    parser.add_argument("--resume", action="store_true",
                        help="carry on from --out's last step: its set, members and games (with --data again)")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    torch.set_num_threads(8)
    cfg = StepConfig(members=args.members, z=args.z, max_mana=args.max_mana, max_points=args.max_points,
                     damping=args.damping, curve=args.curve)

    summary_path = args.out / "steps.json"
    summary = json.loads(summary_path.read_text()) if args.resume else None
    card_set = load_card_set(Path(summary["steps"][-1]["set"]) if summary else args.cards)
    base = summary["base"] if summary else card_set.name
    args.out.mkdir(parents=True, exist_ok=True)
    archive = json.loads(args.archive.read_text())
    history_path = args.archive.with_suffix(".history.json")
    history = json.loads(history_path.read_text()) if history_path.exists() else None
    pool, _ = deck_pool(archive, history, card_set, args.random, 0, args.seed)
    data = load_games(args.data)
    start = time.time()
    if summary:
        for step in summary["steps"]:
            stepped = load_card_set(Path(step["set"]))
            played = MatchupData.load(Path(step["set"]).with_suffix(f".{Path(summary['agent']).stem}.json"))
            data.append(games_of(played, name=stepped.name, card_set=stepped))
        members = [CostModel.load(args.out / f"member_{i}.pt") for i in range(cfg.members)]
        print(f"Resuming {base} after step {len(summary['steps'])}: {len(pool):,} decks to draw from; "
              f"{sum(len(g) for g in data):,} pairs seen")
    else:
        print(f"{base}: {len(pool):,} decks to draw from; {sum(len(g) for g in data):,} pairs seen")
        if args.pretrain:
            members = pretrain(cfg.members, load_games(args.pretrain), seed=args.seed + 1, curve=cfg.curve)
            print(f"{cfg.members} members trained from scratch in {time.time() - start:.0f} s")
        else:
            members = [CostModel.load(args.model)] * cfg.members
        members = fine_tune(members, data, cfg, seed=args.seed + 1)
        print(f"{cfg.members} members fine-tuned in {time.time() - start:.0f} s")
        summary = {"base": base, "config": vars(cfg), "cards": str(args.cards), "model": str(args.model),
                   "pretrain": [str(p) for p in args.pretrain], "agent": args.agent,
                   "start": {"action_curve": curve(card_set, "action")}, "steps": []}
    first = len(summary["steps"]) + 1
    for k in range(first, first + args.steps):
        t = time.time()
        name = f"{base}_s{k}"
        card_set, changes, stepped = step_prices(members, card_set, cfg, name)
        path = args.out / f"{name}.json"
        save_card_set(card_set, path)
        moved = Counter((c.group.split(",")[0], "up" if c.new[0] > c.old[0] or sum(c.new[1:]) < sum(c.old[1:]) else "down")
                        for c in changes)
        print(f"Step {k}: {len(changes)} cards moved ({dict(moved)}); actions' mean |surplus| "
              f"{stepped['actions']['mean_abs_surplus']:.2f} mana (spread {stepped['actions']['mean_spread']:.2f}), "
              f"units' {stepped['units']['mean_abs_surplus']:.2f} points (spread {stepped['units']['mean_spread']:.2f})")

        pairs = sample_pairs(pool, args.pairs, args.seed + k)
        rel = str(path.resolve().relative_to(ROOT)) if path.resolve().is_relative_to(ROOT) else str(path.resolve())
        played = play_pairs(card_set, rel, pairs, args.agent, args.games, args.workers, args.seed + k, log=None)
        played.save(args.out / f"{name}.{Path(args.agent).stem}.json")
        fresh = games_of(played, name=name, card_set=card_set)
        before = ensemble_metrics(members, fresh)
        data.append(fresh)
        members = fine_tune(members, data, cfg, seed=args.seed + 1 + k)
        after = ensemble_metrics(members, fresh)
        print(f"  {len(pairs):,} pairs at the new prices: predicted {before['explained']:.0%} before training on "
              f"them, {after['explained']:.0%} after | actions {curve(card_set, 'action')} | {time.time() - t:.0f} s")
        summary["steps"].append({"step": k, "set": str(path), "config": vars(cfg), "changed": [vars(c) for c in changes],
                                 "before": before, "after": after, "action_curve": curve(card_set, "action"),
                                 **{key: stepped[key] for key in ("mana_in_points", "actions", "units", "surplus")}})
        for i, m in enumerate(members):
            m.save(args.out / f"member_{i}.pt", {"steps": k})
        summary_path.write_text(json.dumps(summary))
    print(f"Wrote {args.out} ({time.time() - start:.0f} s)")


if __name__ == "__main__":
    main()
