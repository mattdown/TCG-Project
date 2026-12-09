"""Re-tag a class set in place so each class's units have only its two home jobs (src/cards/retag.py).

    uv run python -m scripts.retag_jobs data/price_loop/set_2000_p3m_v11_loop_r10/set_2000_p3m.json \
        --traces cardsets/set_2000_p3.traces.json --cost-model models/cost_p3_v10_j.pt \
        --out cardsets/set_2000_p3h.json

Units move to a home job and abilities about other jobs move to one. With --traces, abilities that
now repeat (they differed only by job) are drawn again, and the traces are written beside --out;
with --cost-model, the set's own model prices the redrawn cards. Run a few price loop rounds after."""
import argparse
from collections import Counter
from pathlib import Path

from src.cards.mutate import load_traces, save_traces, traces_path
from src.cards.retag import redraw_repeats, repeats_in, retag_home_jobs, retag_trace
from src.cards.schema import load_card_set, save_card_set
from src.deck_search.card_mutations import _text
from src.game.terms import ASPECT_NAMES


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cards", type=Path)
    parser.add_argument("--traces", type=Path, help="the set's derivation traces: redraw abilities that now repeat")
    parser.add_argument("--cost-model", type=Path, help="price the redrawn cards with this model")
    parser.add_argument("--out", type=Path, help="where to write the re-tagged set (default: only report)")
    args = parser.parse_args()
    card_set = load_card_set(args.cards)
    before = {c.id: c for c in card_set.cards}
    name = args.out.stem if args.out else None
    retagged, moved, refs = retag_home_jobs(card_set, name)
    by_id = {c.id: c for c in retagged.cards}
    print(f"{len(moved)} class units re-tagged:")
    for aspect, n in sorted(Counter(by_id[i].aspects[0] for i in moved).items()):
        jobs = Counter(c.traits[0] for c in retagged.cards if c.type == "unit" and c.aspects == (aspect,))
        print(f"  {ASPECT_NAMES[aspect]:7} {n:3} moved, now {dict(jobs)}")
    for old, new in list(moved.values())[:5]:
        print(f"  {old}  →  {new}")
    print(f"{len(refs)} class cards had an ability about a job outside their class, now a home job")
    print(f"{len(repeats_in(retagged))} cards now repeat an ability their decks can already have")
    traces = None
    if args.traces:
        traces = load_traces(args.traces)
        for cid in set(moved) | set(refs):
            swaps = ({before[cid].traits[0]: by_id[cid].traits[0]} if cid in moved else {}) | refs.get(cid, {})
            traces[cid] = retag_trace(traces[cid], swaps)
        retagged, redrawn = redraw_repeats(retagged, traces)
        for cid, (_, _, trace) in redrawn.items():
            traces[cid] = trace
        print(f"{len(redrawn)} redrawn, {len(repeats_in(retagged))} repeats left")
        if args.cost_model:
            from src.cards.cost_model import CostModel, price_set
            retagged, _ = price_set(CostModel.load(args.cost_model), retagged, passes=6, only=set(redrawn))
        final = {c.id: c for c in retagged.cards}
        for cid, (old, _, _) in list(redrawn.items())[:6]:
            new = final[cid]
            print(f"  {old.cost} {old.power}/{old.health} {_text(old)}\n    → {new.cost} {new.power}/{new.health} {_text(new)}")
        retagged.notes["redrawn_for_home_jobs"] = sorted(redrawn)
    if args.out:
        save_card_set(retagged, args.out)
        print(f"wrote {args.out}")
        if traces is not None:
            save_traces(traces, traces_path(args.out))
            print(f"wrote {traces_path(args.out)}")


if __name__ == "__main__":
    main()
