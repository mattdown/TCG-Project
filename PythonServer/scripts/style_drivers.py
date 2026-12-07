"""Which generator choices drive each play-style measure, from saved deck searches
(src/deck_search/style_drivers.py).

    uv run python -m scripts.style_drivers data/price_loop/set_1000_cc_v10_loop \
        --traces cardsets/set_1000_cc.traces.json

Reads every `round_NN.map.json` in the loop's directories (and its `set_1000.json` for the cards),
prints each measure's R² (class alone, and with the cards' choices), its top drivers, how the
hand-written style signatures (classes.OFFSETS) score, and each class's strength in each style on
the last round's map. Writes it all to `data/style_drivers/<first dir's name>.json`.

With `--replay N --agent MODEL`, it plays N of those decks again with today's measures (against a
field of random decks) and reports the saved and the replayed measures side by side on the same
decks, with the correlations between styles: the check of new measures (stage-2 plan, I2). Writes
`data/style_drivers/<first dir's name>.replay.json`.
"""
import argparse
import json
import random
from pathlib import Path

from src.cards import classes as cls
from src.cards.mutate import load_traces
from src.cards.schema import load_card_set
from src.deck_search.style_drivers import correlations, drivers, load_elites, offsets_check, replay, style_strength


def report(title: str, elites, card_set, traces, alpha: float) -> dict:
    result = drivers(elites, card_set, traces, alpha)
    print(f"\n== {title}: {len(elites)} decks")
    for style, r in result.items():
        top = list(r["weights"].items())
        print(f"{style}: R² class {r['r2_class']:.2f}, with the cards' choices {r['r2_cards']:.2f}")
        print("  most:  " + ", ".join(f"{k} {v:+.2f}" for k, v in top[:6]))
        print("  least: " + ", ".join(f"{k} {v:+.2f}" for k, v in top[-4:]))
    check = offsets_check(result)
    print("The style signatures (classes.OFFSETS), weight on their own style:")
    for style, d in check.items():
        print(f"  {style}: " + ", ".join(f"{k} {'n/a' if v is None else f'{v:+.2f}'}" for k, v in d.items()))
    read = [v for d in check.values() for v in d.values() if v is not None]
    print(f"  {sum(v > 0.02 for v in read)} of {len(read)} readable signatures push their own style (> +0.02)")
    corr = correlations(elites)
    print("Correlations, each style with the next three round the ring:")
    for i, a in enumerate(cls.STYLES):
        print(f"  {a}: " + ", ".join(f"{b} {corr[a][b]:+.2f}" for b in (cls.STYLES[(i + k) % 6] for k in (1, 2, 3))))
    return {"drivers": result, "offsets": check, "correlations": corr}


def strength_report(elites) -> dict:
    strength = style_strength(elites)
    print("Each class's decks strong in each style: count / best fitness")
    for aspect, row in strength.items():
        print(f"  {aspect} ({' + '.join(row['own'])}), best {row['best']:+.1f}: " + ", ".join(
            f"{s}{'*' if s in row['own'] else ''} {row[s]['decks']}/"
            f"{'-' if row[s]['best'] is None else format(row[s]['best'], '+.1f')}" for s in cls.STYLES))
    return strength


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("loops", nargs="+", type=Path, help="price-loop output directories")
    p.add_argument("--traces", type=Path, required=True, help="the set's derivation traces")
    p.add_argument("--max-round", type=int, default=99, help="only maps up to this round (a mutating loop's "
                                                               "later maps hold cards the traces don't)")
    p.add_argument("--alpha", type=float, default=30.0, help="ridge penalty")
    p.add_argument("--replay", type=int, default=0, help="play this many of the decks again with today's measures")
    p.add_argument("--agent", default="heuristic", help="who plays the replays")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--opponents", type=int, default=10, help="random field decks for the replays (two games each)")
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args()

    card_set = load_card_set(args.loops[0] / "set_1000.json")
    traces = load_traces(args.traces)
    maps = sorted(m for loop in args.loops for m in loop.glob("round_*.map.json")
                  if int(m.stem.split("_")[1].split(".")[0]) <= args.max_round)
    elites = load_elites(maps, card_set)
    out = Path("data/style_drivers")
    out.mkdir(parents=True, exist_ok=True)
    if args.replay:
        random.Random(args.seed).shuffle(elites)
        sample = elites[:args.replay]
        new = replay(sample, card_set, args.agent, args.workers, args.opponents, args.seed)
        record = {"maps": [str(m) for m in maps], "agent": args.agent, "opponents": args.opponents,
                  "saved": report("Saved measures", sample, card_set, traces, args.alpha),
                  "replayed": report("Replayed, today's measures", new, card_set, traces, args.alpha)}
        record["replayed"]["strength"] = strength_report(new)
        path = out / f"{args.loops[0].name}.replay.json"
        path.write_text(json.dumps(record, indent=1))
        print(f"\nwrote {path}")
        return
    record = report(f"{len(maps)} maps", elites, card_set, traces, args.alpha)
    last = max((m for m in maps if m.parent == args.loops[0]), key=lambda m: m.name)
    print(f"\n({last.parent.name}/{last.name})")
    record["strength"] = strength_report(load_elites([last], card_set))
    path = out / f"{args.loops[0].name}.json"
    path.write_text(json.dumps({"maps": [str(m) for m in maps], "decks": len(elites), **record}, indent=1))
    print(f"\nwrote {path}")


if __name__ == "__main__":
    main()
