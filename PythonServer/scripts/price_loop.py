"""Prices from the metagame (src/deck_search/price_loop.py): the matchup table, the best response
to its smoothed equilibrium, and a market step on group prices, repeated.

    uv run python -m scripts.price_loop --cards cardsets/set_1000_cr.json --rounds 8

With --cards alone the loop starts from round 0: a per-class search against random decks gives
the first table its decks. With an archive it starts from the archive's --top elites per class on
the archive's set instead:

    uv run python -m scripts.price_loop data/elites/set_1000_c_share.json --rounds 8

It writes each round (with its search's map, round_NN.map.json), the final table and the repriced
set to data/price_loop/<archive>/ (<set>_loop/ from round 0). --resume DIR starts instead from a
finished loop's repriced set and decks (the --population its final mix uses most), e.g. to go on
with a model playing the table:

    uv run python -m scripts.price_loop --resume data/price_loop/set_1000_c_share \
        --agent models/tcgnet_v7c_best.pt --search-agent heuristic --population 36 --games 20 \
        --out data/price_loop/set_1000_c_v7c_best

--mutate N reworks up to N unplayed cards per class a round through the grammar (re-cost or rewrite,
src/deck_search/card_mutations.py); it needs the set's derivation traces (<set>.traces.json, saved by
scripts.generate_cards).

--surrogate lets a model search the best responses as well (the surrogate picks the decks worth
its games):

    uv run python -m scripts.price_loop data/elites/v8_assist.json --top 6 --agent models/tcgnet_v8.pt \
        --surrogate models/surrogate_gnn_120k_v8.pt --population 36 --games 20 --search-budget 1500 --rounds 4
"""
import argparse
import json
from pathlib import Path

import numpy as np

from src.cards.mutate import traces_path
from src.cards.schema import load_card_set
from src.deck_search.metagame import top_elites
from src.deck_search.price_loop import LoopConfig, prune, run
from src.game.decks import deck_class
from src.paths import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, nargs="?")
    parser.add_argument("--cards", type=Path, help="start from round 0 on this set")
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--out", type=Path)
    for name, value in vars(LoopConfig()).items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=type(value), default=value)
    args = parser.parse_args()
    cfg = LoopConfig(**{k: getattr(args, k) for k in vars(LoopConfig())})
    if args.resume:
        final = json.loads((args.resume / "final.json").read_text())
        name = final.get("cards") or next(p.stem for p in args.resume.glob("*.json")
                                          if p.name != "final.json" and not p.name.startswith("round_"))
        card_set = load_card_set(args.resume / f"{name}.json")
        decks = [tuple(d) for d in final["decks"]]
        classes = [deck_class([card_set[i] for i in d]) for d in decks]
        decks = [decks[k] for k in prune(decks, np.array(final["mix"]), classes, cfg.population, cfg.keep_per_class)]
        out = args.out or args.resume.with_name(args.resume.name + "_resumed")
    elif args.cards:
        card_set = load_card_set(args.cards)
        decks = None
        out = args.out or Path("data/price_loop") / f"{card_set.name}_loop"
    else:
        archive = json.loads(args.archive.read_text())
        card_set = load_card_set(ROOT / archive["cards"])
        decks = [tuple(e["deck"]) for e in top_elites(archive, args.top)]
        out = args.out or Path("data/price_loop") / args.archive.stem
    if cfg.mutate and not cfg.traces:  # beside the set the loop starts from
        source = (args.cards if args.cards else args.resume / f"{name}.json" if args.resume
                  else ROOT / archive["cards"])
        cfg.traces = str(traces_path(source))
    run(card_set, decks, cfg, out, log=lambda s: print(s, flush=True))


if __name__ == "__main__":
    main()
