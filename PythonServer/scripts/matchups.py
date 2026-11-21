"""Plays pairs of decks from a MAP-Elites search, as training data for the deck surrogate
(src/deck_search/matchup_data.py).

    uv run python -m scripts.matchups data/elites/set_1000_cjp.json --pairs 25000
    uv run python -m scripts.matchups data/elites/set_1000_cjp.json --agent models/tcgnet_v8.pt --pairs 4000
    uv run python -m scripts.matchups data/elites/heldout_200_cjp.json --random 400 --pairs 3000 --hold-out 0

Decks come from the archive's history (<archive>.history.json, written by map_elites --history)
or, without one, its elites; --random adds random decks. The top --hold-out elites of each class
are left out, so the surrogate can be judged on the metagame table of those decks. Writes
data/matchups/<archive>.<agent>.json.
"""
import argparse
import json
from pathlib import Path

from src.cards.schema import load_card_set
from src.deck_search.matchup_data import deck_pool, play_pairs, sample_pairs
from src.paths import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--agent", default="heuristic", help='"heuristic" or a checkpoint')
    parser.add_argument("--pairs", type=int, default=10_000)
    parser.add_argument("--games", type=int, default=8, help="games a pair (each deal in both seats)")
    parser.add_argument("--random", type=int, default=0, help="random decks to add to the pool")
    parser.add_argument("--hold-out", type=int, default=10, help="the top N elites per class are left out")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    archive = json.loads(args.archive.read_text())
    card_set = load_card_set(ROOT / archive["cards"])
    history_path = args.archive.with_suffix(".history.json")
    history = json.loads(history_path.read_text()) if history_path.exists() else None
    pool, held = deck_pool(archive, history, card_set, args.random, args.hold_out, args.seed)
    print(f"{len(pool):,} decks ({'history' if history is not None else 'elites'}"
          f"{f' + {args.random} random' if args.random else ''}), {len(held)} held out")
    pairs = sample_pairs(pool, args.pairs, args.seed)
    data = play_pairs(card_set, archive["cards"], pairs, args.agent, args.games, args.workers, args.seed)
    out = args.out or ROOT / "data" / "matchups" / f"{args.archive.stem}.{Path(args.agent).stem}.json"
    data.save(out)
    print(f"Wrote {len(data.pairs):,} pairs to {out}")


if __name__ == "__main__":
    main()
