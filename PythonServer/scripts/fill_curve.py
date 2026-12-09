"""Move a priced class set towards a mana curve (src/cards/curve.py): its least used cards, by a
search's elites, are drawn again as cards at the costs it is short of.

    uv run python -m scripts.fill_curve data/price_loop/set_2000_p3h_v11_loop/set_2000_p3h.json \\
        --traces cardsets/set_2000_p3h.traces.json --maps data/price_loop/set_2000_p3h_v11_loop/round_0*.map.json \\
        --cost-model models/cost_p3_v10_j.pt --out cardsets/set_2000_p3c.json

Without --out it only prints the plan. Run a few price loop rounds after."""
import argparse
from collections import Counter
from pathlib import Path

from src.cards.curve import TARGET_CURVE, plan, pool_of, replace_to_curve, usage
from src.cards.mutate import load_traces, save_traces, traces_path
from src.cards.schema import load_card_set, save_card_set
from src.deck_search.card_mutations import _text
from src.game.terms import ASPECT_NAMES


def curve(cards) -> str:
    n, have = len(cards), Counter(c.cost for c in cards)
    return " ".join(f"{k}:{have[k] / n:.0%}" for k in range(1, 11))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cards", type=Path)
    parser.add_argument("--traces", type=Path, required=True)
    parser.add_argument("--maps", type=Path, nargs="+", required=True, help="search maps or archives of this set")
    parser.add_argument("--cost-model", type=Path, help="price the new cards with this model")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    card_set = load_card_set(args.cards)
    planned = plan(card_set, usage(args.maps))
    print("target  " + " ".join(f"{k}:{s:.0%}" for k, s in TARGET_CURVE.items()))
    print("before  " + curve(card_set.cards))
    by_id = {c.id: c for c in card_set.cards}
    for pool, n in sorted(Counter(pool_of(by_id[i]) for i in planned).items(), key=lambda kv: str(kv[0])):
        moves = Counter((by_id[i].cost, k) for i, k in planned.items() if pool_of(by_id[i]) == pool)
        print(f"  {ASPECT_NAMES.get(pool, 'Neutral'):8} {n:3} cards: "
              + ", ".join(f"{a}→{b} ×{m}" for (a, b), m in sorted(moves.items())))
    if not args.out:
        return
    from src.cards.cost_model import CostModel
    model = CostModel.load(args.cost_model) if args.cost_model else None
    traces = load_traces(args.traces)
    new_set, replaced = replace_to_curve(card_set, traces, planned, model)
    final = {c.id: c for c in new_set.cards}
    missed = [i for i, k in planned.items() if final[i].cost != k]
    print(f"{len(replaced)} of {len(planned)} replaced; {len(missed)} landed at another cost")
    print("after   " + curve(new_set.cards))
    for cid, (old, _, trace) in replaced.items():
        traces[cid] = trace
    for cid, (old, _, _) in list(replaced.items())[:8]:
        new = final[cid]
        print(f"  {old.cost} {old.power}/{old.health} {_text(old)}\n    → {new.cost} {new.power}/{new.health} {_text(new)}")
    new_set.name = args.out.stem
    new_set.notes["filled_to_curve"] = sorted(replaced)
    save_card_set(new_set, args.out)
    save_traces(traces, traces_path(args.out))
    print(f"wrote {args.out} and {traces_path(args.out)}")


if __name__ == "__main__":
    main()
