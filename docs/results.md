# Results

What has been measured, with dates, so the numbers live in one place. The generator's own numbers
(funnel, rejection reasons, pricing steps) are in [ability-generation.md](ability-generation.md);
the design is in [technical-plan.md](technical-plan.md) and open work in [roadmap.md](roadmap.md).
Add new measurements here when they land.

Win rates are the first-named agent's, over paired games (each deck pair played twice with the
seats swapped) unless noted. Over 400 games one standard error is about ±2.4 points; over 100
games it's about ±4–5, so single 100-game evals can't separate checkpoints.

## Card sets used for evaluation

| Set | What it is |
|---|---|
| `set_1000` | The training set (seed 0) |
| `set_200` | The first 200 cards of `set_1000` (same seed), so **not** unseen by models trained on `set_1000` |
| `heldout_200` | 200 cards from seed 7: never trained on. The fair test of unseen cards |
| `armor_heavy` | 276 cards from seed 8 with plenty of Armor, which the agent used to play badly |
| `set_1000_g2`, `heldout_200_g2`, `armor_heavy_g2` | The same seeds and recipes with P2's first grammar batch (2026-11-17): new triggers, counts, "played this turn", random targets. Regenerated 2026-11-18 with measured trigger use rates (`armor_heavy_g2` has 220 cards; 228 before); numbers dated 2026-11-17 and v7g2's are on the first version |
| `keywords_200`, `vanilla_200`, `coverage` | Older and special-purpose sets |

Before 2026-11-15 the docs and blog part 1 called `set_200` "unseen". It isn't: v4's "69% on
unseen cards" was on cards it trained on. On truly held-out cards v4 scores 61.8%.

## The agent over time

| Model | Date | Training | vs heuristic | Notes |
|---|---|---|---|---|
| first model | 2026-10-15 | 100 iterations, rules v1, vanilla cards | 95.5% | The v1 heuristic was weak |
| keywords | 2026-10-18 | rules v1, `keywords_200` | 91.8% | |
| `tcgnet_v2` | 2026-10-21 | rules v2, from scratch | best 65% (100 games) | Plateaued at 55–65% |
| `tcgnet_abilities` | 2026-10-22 | 150 iterations, `set_1000`, reads abilities | 61% on `set_200` | The ability-blind model 52%; 55–58% head to head against it |
| `tcgnet_league` | 2026-10-22 | 400 iterations, league, mixed sets | 64% on `set_200` (400 games) | The "best" checkpoint was a lucky 100-game eval |
| `tcgnet_v3` | 2026-10-23 | 200 iterations from league, summons and buffs | 62.5% on `set_200` | |
| `tcgnet_v4` | 2026-10-23 | 120-iteration fine-tune on repriced sets | 68.8% `set_200`, 61.8% held-out, 60.0% Armor-heavy (400 games) | First measured as 74.8% over 100 games |
| `tcgnet_v5_control` | 2026-11-15 | 120-iteration fine-tune from v4 | 68.2% / 65.2% / 59.5% | Control for P1a |
| `tcgnet_v5_outcomes` | 2026-11-15 | same, with action-outcome features | 70.0% / 68.0% / 59.5% | |
| **`tcgnet_v6b`** | 2026-11-16 | 3,000 iterations from scratch, outcome features, about a day | **81.5% / 79.0% / 74.0%** | The server's AI since 2026-11-16; with search since 2026-11-17 |

### v6b against the earlier models (2026-11-16, 400 games each, seed 0)

| | `set_200` | `heldout_200` | `armor_heavy` |
|---|---|---|---|
| v6b vs heuristic | 81.5% | 79.0% | 74.0% |
| v6b vs v4 | 68.0% | 71.5% | 65.0% |
| v6b vs v5_outcomes | 65.0% | 64.8% | 65.8% |
| v6b vs `v6b_best` | 50.2% | 49.5% | 55.0% |

The biggest gain is on held-out cards, so the longer run generalises rather than memorises. The
"best" checkpoint (picked on one 100-game eval) was no better than the final one. Logs:
`PythonServer/data/eval_v6b_<set>.log` (not in git).

### Search within a turn (P1b, 2026-11-17, 400 games each, seed 0)

`SearchAgent` (beam 4, top-k 4, depth 12) around v6b, no retraining. Win rates are v6b+search's.
"Fair" guesses the opponent's hidden cards from the set; the first version ("leaky") re-dealt their
real remaining cards, so it knew their deck list (not their hand).

| | `set_200` | `heldout_200` | `armor_heavy` |
|---|---|---|---|
| v6b vs heuristic (same run) | 81.2% | 80.5% | 74.8% |
| v6b+search vs heuristic, fair | 87.5% | 89.5% | 83.8% |
| v6b+search vs v6b, fair | 59.5% | 65.8% | 63.5% |
| v6b+search vs heuristic, leaky | 88.0% | 89.2% | 84.8% |
| v6b+search vs v6b, leaky | 62.5% | 65.0% | 64.2% |

Search adds 7–9 points against the heuristic, most on held-out and Armor-heavy cards, and wins
about 63% head to head; games end about a turn sooner. Knowing the deck list made no difference
beyond noise, so the gain is from searching the turn. It costs about 90 ms a decision (about 25
positions scored each). Logs: `PythonServer/data/eval_search_fair_<set>.log` (and
`eval_search_<set>.log` for the leaky run).

### Search width (2026-11-17, v6b+search vs plain v6b, 400 games per set, seed 0)

| Beam × top-k | `heldout_200` | `armor_heavy` | Mean | Positions a decision | ms a decision |
|---|---|---|---|---|---|
| 1 × 1 | 44.0% | 43.0% | 43.5% | 5 | 55 |
| 2 × 2 | 54.7% | 60.5% | 57.6% | 11 | 70 |
| 4 × 2 | 56.0% | 58.8% | 57.4% | 17 | 80 |
| 2 × 4 | 60.0% | 60.0% | 60.0% | 15 | 74 |
| **4 × 4** | **64.0%** | **63.7%** | **63.9%** | **26** | **90** |
| 4 × 8 | 62.3% | 62.0% | 62.1% | 32 | 100 |
| 8 × 4 | 62.5% | 65.0% | 63.7% | 41 | 115 |
| 8 × 8 | 65.2% | 66.0% | 65.6% | 58 | 140 |

Each mean is 800 games (one standard error about ±1.7). The gain levels off at 4 × 4: 8 × 8 is
within noise of it at more than twice the positions, so 4 × 4 stays the default. Considering more
moves (top-k) helps more than keeping more lines (beam). The narrowest search, 1 × 1 (at each step,
the policy's favourite move or ending the turn), *loses* to the plain policy, which suggests
the value head is worse than the policy at choosing when to stop unless it also sees alternatives. Times are per
decision of the whole game, with 8 runs sharing the CPU on one thread each, so they're higher than
alone. Log: `PythonServer/data/search_sweep.jsonl`.

### Tactical puzzles: lethal (2026-11-17)

Positions from 200 v6b-vs-v6b games per set where the player to move has a sure win this turn
(`scripts/puzzles.py`; see the technical plan, section 8). The score is how often each agent takes
it. "Face": attacking the hero with everything is enough; "tactical": it takes more.

| | `heldout_200` face (144) | tactical (90) | `armor_heavy` face (189) | tactical (44) |
|---|---|---|---|---|
| heuristic | 72.9% | 40.0% | 58.2% | 47.7% |
| v6b | 89.6% | 77.8% | 89.4% | 65.9% |
| v6b+search | 93.8% | 88.9% | 94.7% | 81.8% |

- v6b misses about 1 in 10 face lethals. In almost every miss it attacks enemy units first and runs
  out of attackers: it trades when going face wins. The heuristic misses more for the same reason
  (it makes favourable trades before attacking the hero).
- Search fixes about half the misses, most on tactical puzzles (+11 and +16 points).
- About 7% of turns (256 of 3,617 and 244 of 3,943) were too big to search within 20,000
  positions, so the hardest positions are under-represented. The puzzles come from v6b's own games,
  so they're the lethals v6b's play leads to.

Puzzles: `PythonServer/data/puzzles_<set>.jsonl`, logs `puzzles_<set>.log` (not in git).

### Training on puzzles (2026-11-17)

Two 150-iteration fine-tunes from v6b on `set_1000` (seed 2): a control, and the same run with 64
puzzle episodes per iteration on top of the 64 games (776 lethal puzzles from 600 v6b games on
`set_1000`; one turn from the puzzle position, +1 for a win, otherwise minus the opponent's value
at their first decision). Scored on the held-out puzzles above (face / tactical, no search):

| | `heldout_200` | `armor_heavy` |
|---|---|---|
| v6b | 89.6% / 77.8% | 89.4% / 65.9% |
| control | 93.8% / 72.2% | 96.8% / 72.7% |
| puzzles | 86.8% / 70.0% | 87.8% / 52.3% |
| control+search | 96.5% / 87.8% | 97.4% / 84.1% |
| puzzles+search | 94.4% / 85.6% | 94.2% / 81.8% |

400 paired games (`heldout_200` / `armor_heavy`): the heuristic scores 19.5% / 25.2% against v6b,
18.0% / 25.0% against the control and 23.2% / 25.8% against the puzzle model. Head to head, v6b vs
the control 50.0% / 51.0%, v6b vs the puzzle model 48.0% / 47.8%, the control vs the puzzle model
46.0% / 46.2%.

- **Puzzle training made lethal worse,** not better, and its in-training solve rate didn't rise
  (65% over the first 10 iterations, 61% over the last 10). A likely reason: a missed lethal is
  scored by the value of the position left behind, which is usually already winning, so taking
  lethal is barely better than playing on.
- **More self-play alone helped:** the control takes 94–97% of face lethals, up from 89%.
- The puzzle model wins head to head (about 54%, just outside the noise) but does slightly worse
  against the heuristic, so it isn't clearly stronger. Neither fine-tune replaces v6b yet.

Logs: `PythonServer/data/train_v7_{control,puzzles}.log`, `puzzles_v7_*.log`, `bench_v7.log`.

### v6b on P2's grammar (2026-11-17, 400 paired games, seed 0)

v6b against the heuristic on the `_g2` sets, whose new triggers, counts, memory and random
targets it has never seen (their features load with zero weights): 73.2% on `heldout_200_g2` and
69.8% on `armor_heavy_g2`, against 80.5% and 74.8% on the old sets. So it still plays, but loses
6–7 points on the richer cards: a fine-tune on `set_1000_g2` is the next step.

### v7g2: v6b fine-tuned on `set_1000_g2` (2026-11-18, 400 paired games, seed 0)

300 iterations from v6b on `set_1000_g2` (seed 2, 4 workers, about 65 minutes). Win rate against
the heuristic:

| Model | `heldout_200_g2` | `armor_heavy_g2` |
|---|---|---|
| v6b | 73.2% | 69.8% |
| v7g2 (final) | 76.5% | 73.8% |
| v7g2_best (iteration 50) | 76.8% | 75.0% |

- **It wins back about half the drop** (3–5 points of the 6–7), each gain just above the noise.
- **Head to head it isn't clearly stronger:** v6b scores 51.0% and 49.0% against the two v7g2
  checkpoints on `heldout_200_g2`, 47.5% against both on `armor_heavy_g2`; final against best is
  49.2% and 47.8%. All within the noise.
- The 100-game evals were flat from iteration 50 on (73–80%), so most of the gain came early:
  the zero-weight features for the new constructs learn quickly, then it plateaus as v6b did.

Logs: `PythonServer/data/train_v7g2.log`, `bench_v7g2.log`.

### Fire rates on P2's grammar (2026-11-18, v7g2, `set_1000_g2`, 800 games)

`experiments.py fire`: hits per card played, relative to an un-narrowed "when played" unit (1.20
hits a play), next to `costing.TRIGGER_USES`. Narrowed rows are relative to narrowed "when played"
(0.88).

| Trigger | Measured | Narrowed | In `TRIGGER_USES` |
|---|---|---|---|
| ally_defeated | 0.87 (103 played) | 0.43 | 1.0 (guess) |
| damaged | 0.43 | 0.31 | 0.8 (guess) |
| action_played | 0.51 | 0.48 | 0.6 (guess) |
| token_summoned | 0.32 | 0.28 | 0.5 (guess) |
| on_defeated | 0.77 | 0.53 | 0.85 |
| on_attack | 0.79 | 0.49 | 1.2 |
| on_attack_hero | 0.43 | 0.24 | 0.7 |
| start_of_turn | 0.64 | 0.63 | 1.1 |
| end_of_turn | 1.31 | 1.65 | 2.0 |
| opposing_defeated | 1.26 | 0.70 | 1.0 |
| another_played | — | 0.24 | 0.8 |

- All four guesses were too high, `damaged` and `token_summoned` most (about 0.5× and 0.6×).
- The 2026-10-22 rates (league model, `set_200`) are mostly too high now as well: attacks, start
  and end of turn are about 0.6–0.65× of the table; only `opposing_defeated` is higher.
- Narrowing costs less than `NARROW_FACTOR` (0.5) assumes for most triggers: narrowed "when
  played" is 0.73× un-narrowed.

`costing.TRIGGER_USES` now uses all of the un-narrowed rates (`another_played` 0.24 / 0.73 =
0.33), and the `_g2` sets were regenerated with them; `NARROW_FACTOR` stays 0.5.

Log: `PythonServer/data/fire_v7g2.log`.

### v6b and v7g2 on the repriced `_g2` sets (2026-11-18, 400 paired games, seed 0)

Against the heuristic (in brackets: on the first `_g2` sets):

| Model | `heldout_200_g2` | `armor_heavy_g2` |
|---|---|---|
| v6b | 78.2% (73.2%) | 73.2% (69.8%) |
| v7g2 (final) | 79.5% (76.5%) | 69.5% (73.8%) |
| v7g2_best (iteration 50) | 79.8% (76.8%) | 75.2% (75.0%) |

Head to head, v6b scores 50.7% against v7g2 and 52.5% against v7g2_best on `heldout_200_g2`, and
56.2% and 47.0% on `armor_heavy_g2`; v7g2 against v7g2_best: 53.2% and 47.8%.

- **The repriced cards suit the agents:** v6b gains 3–5 points against the heuristic.
- **The fine-tune's lead is gone:** v7g2_best is level with v6b, and the final v7g2 loses to it
  on `armor_heavy_g2` (56.2%, about 2.5 standard errors). No model clearly beats v6b on the new
  sets, so there's nothing a re-fine-tune for the new prices would recover.

Log: `PythonServer/data/bench_v7g2_repriced.log`.

### v7c: v6b fine-tuned on the class set `set_1000_c` (2026-11-18, 400 paired games, seed 0)

300 iterations from v6b (seed 2, 4 workers); decks are one class plus neutrals. Against the
heuristic on `heldout_200_c`: v6b 68.8%, v7c (final) 71.5%, v7c_best 72.0%. Head to head v7c_best
beats v6b 54.8% (219–181, about two standard errors); the final v7c is even with v6b (50.5%).
(`armor_heavy_c`, no longer a judging set for class models: v6b 62.2%, v7c 64.8%, v7c_best
63.0%; v7c_best beats v6b 54.2%.)

- **One-class decks are harder to beat the heuristic with:** v6b wins 68.8% here, 78% on the
  `_g2` sets.
- **Random class decks are only 33% class cards**: the pool has 290 neutrals and about 118 cards
  per class, and `random_deck` weights them alike. So training and the field mostly see neutral
  cards, and the MAP-Elites elites stayed at 28–40% class cards: mutation draws from the same
  pool, and the plain neutrals (half of each deck) aren't taxed.

Logs: `PythonServer/data/train_v7c.log`, `bench_v7c.log`.

**v7c2, with the class share** (2026-11-19): 300 iterations from v7c_best (seed 3) on decks with 65%
class cards. Against the heuristic on `heldout_200_c`, with the same deck mix: v6b 74.2%, v7c_best
76.5%, v7c2 (final) 77.0%, v7c2_best 77.8%. Head to head, v7c2_best beats v6b 53.5% and v7c_best
53.2%, and v7c_best beats v6b 54.2%: each step is about one to two standard errors. Every model wins
more against the heuristic with more class cards (v6b 68.8% → 74.2%). Logs: `train_v7c2.log`,
`class_share_runs.log`.

### v8: v7c_best fine-tuned on the home-jobs set (2026-11-20, 400 paired games, seed 0)

300 iterations from v7c_best (seed 4, 4 workers) on `set_1000_cjp`: the home-jobs class set with
the heuristic price loop's final prices (above). Decks are one class plus neutrals, 65% class
cards, focused on the class's home jobs. Judged on `heldout_200_cjp` (`heldout_200_c`'s seed and
recipe with home jobs, repriced with the same scales: 27 of 200 cards change).

| Model | Against the heuristic | Against v7c_best |
|---|---|---|
| v7c_best | 68.0% | |
| v8 (final) | **76.0%** | 54.0% |
| v8_best | 67.8% | 52.2% |

v8 beats v8_best 53.8%.

- **The final checkpoint is the one to keep:** +8 points on the heuristic (about 3 standard
  errors) and 54% head to head (1.6). v8_best was picked by a 100-game eval at iteration 100
  (78%), which was noise; the 100-game training evals ranged 67–78%.

**On elite decks** (`--decks`, the 10 fittest elites per class: `set_1000_cj`'s archive, on the
training set's cards before the price loop, and a new per-class search on `heldout_200_cjp`,
20,000 evaluations, 701 s: 501 elites, 87% of cells, best +22.9). Against the heuristic, and v8
against v7c_best:

| | Elites, `set_1000_cj` | Elite vs random, `set_1000_cj` | Elites, `heldout_200_cjp` | Elite vs random, `heldout_200_cjp` |
|---|---|---|---|---|
| v7c_best vs heuristic | 71.5% | 68.0% | 69.8% | 69.8% |
| v8 vs heuristic | 73.0% | 73.5% | **75.8%** | **77.0%** |
| v8 vs v7c_best | 48.3% | 52.2% | 51.5% | 53.0% |

- **v8's lead over the heuristic holds on tuned decks** (+1.5 to +7 points; most on held-out
  cards), unlike v7c2's, and it barely shrinks from random decks (76%), where every earlier
  model lost 6–10 points.
- **Head to head it's close:** 51.3% over the four runs (1,600 games, about one standard error).
  v8 is the better player against the heuristic and at least as good as v7c_best.

Logs: `PythonServer/data/train_v8.log`, `bench_v8.log`, `bench_v8_elites.log`; archive
`data/elites/heldout_200_cjp.json`.

### Class models on elite decks (2026-11-19, 400 paired games, seed 0)

`scripts.benchmark --decks`: the 10 fittest elites per class (60 decks) from a MAP-Elites archive,
on the archive's own set: elite against elite, or with `--vs-random` an elite against a random
deck. The training set's archive is `set_1000_c_share.json`; for a held-out test, a new per-class
search on `heldout_200_c` (20,000 evaluations, 752 s: 427 elites, 74% of cells, best +23.1,
archive `heldout_200_c.json`). Win rates against the heuristic:

| Model | Random decks, `heldout_200_c` | Elites, `set_1000_c` | Elite vs random, `set_1000_c` | Elites, `heldout_200_c` | Elite vs random, `heldout_200_c` |
|---|---|---|---|---|---|
| v6b | 74.2% | 67.2% | 66.2% | 68.0% | 66.2% |
| v7c_best | 76.5% | 68.2% | 68.2% | 71.0% | 70.2% |
| v7c2_best | 77.8% | 67.5% | 66.2% | 71.5% | 70.5% |

Head to head (the first model's win rate):

| Match | Elites, `set_1000_c` | Elite vs random, `set_1000_c` | Elites, `heldout_200_c` | Elite vs random, `heldout_200_c` |
|---|---|---|---|---|
| v7c_best vs v6b | 52.0% | 50.0% | 53.0% | 51.8% |
| v7c2_best vs v6b | 51.2% | 49.8% | 46.0% | 48.8% |
| v7c_best vs v7c2_best | 52.8% | 52.2% | 52.5% | 52.0% |

- **v7c2's lead doesn't carry over to tuned decks.** On random decks it beat both older models; on
  elite decks v7c_best beats it in all four runs (52–53%, together about 2.5 standard errors), and
  it is level with v6b or behind it. Fine-tuning only on random decks seems to fit the model to how
  random decks play. P3's plan to train on half elite decks is the fix to try.
- **Every model's lead over the heuristic shrinks by 6–10 points with elite decks.** More games are
  decided by the decks, and the elites were found by the heuristic, so they suit how it plays.
  Archives searched or re-scored with a model would be the fairer test.
- **Elite against random** doesn't widen the gap over the heuristic: the elite deck wins most of
  those games whoever plays it.

Logs: `bench_elites_train.log`, `bench_elites_heldout.log`, `elites/heldout_200_c.log`.

## Deck search

### MAP-Elites on `set_1000_g2` (2026-11-18, heuristic agent)

`scripts.map_elites`: 20,000 evaluations, a 10 × 10 map over average cost and the share of damage
dealt to the enemy hero (sliding boundaries every 100 evaluations), fitness the average
hero-health difference against a field of random decks in both seats. The heuristic plays both
sides. Every run filled all 100 cells.

How well the elites do against a fresh field (16 other random decks, other seeds), where random
decks average −1.3:

| Run | Games | Time (8 workers) | Elites on the search field | On a fresh field | Correlation |
|---|---|---|---|---|---|
| 8 field decks, the same game seeds for every deck | 320,000 | 376 s | +27.7 | +18.2 | −0.09 |
| 8 field decks, new seeds each evaluation | 320,000 | 403 s | +26.4 | +18.8 | 0.24 |
| 16 field decks, new seeds each evaluation (default) | 640,000 | 689 s | +27.6 | **+22.0** | 0.38 |

- **The elites are far stronger than random decks**, but overfit the field: a bigger field helps
  most; fixed seeds let the search fit the deals. Search scores are also a maximum over noisy
  evaluations, so they overstate the elites.
- **v6b agrees they're strong:** re-scored with v6b playing both sides, the elites average +23.6.
  But neither agent's order of the elites matches the other's (correlation 0.06): they're all
  close, and the differences between elites are mostly noise.
- **One core of underpriced cards:** 246 cards appear in any elite, but about a dozen are in 85–99
  of the 100, mostly cheap removal and draw: 1-mana actions that deal 5–7 damage to a unit or
  draw 3–4 cards, and 2-mana units that deal 3–5 damage to a random enemy unit. None are the
  deliberately mis-costed cards (those are only in the vanilla and keyword sets); the rough costing
  prices them too low.
- **The map is narrow:** across the elites the hero-damage share is only 0.36–0.51 and the average
  cost 2.4–3.9, since every elite plays the same core.
- **Speed:** about 850–930 games a second with the heuristic (8 workers); the GNN 6.9 (8 workers,
  not batched), so it can re-score an archive (3,200 games in 8 minutes) but not search.

Archives: `PythonServer/data/elites/` (`set_1000_g2_before_groups.json` is the 16-deck run).

### Group prices re-measured with v6b (2026-11-18, `set_1000_g2`)

`experiments.py effects`: decks with 10 cards of a group against the same decks with them refunded
(units) or swapped for vanilla units (actions), v6b on both sides, 300 games per point. The real
deck's win rate at each scale of the price of the time:

| Group | Cards | 0.5 | 1.0 | 1.5 | 2.5 | Fair |
|---|---|---|---|---|---|---|
| unit, deal_damage | 124 | 76.7% | 64.0% | 56.3% | 48.0% | 2.26 |
| unit, discard | 16 | 77.3% | 66.7% | 63.7% | 44.7% | 2.22 |
| unit, return_to_hand | 9 | 71.0% | 60.0% | 54.7% | 43.0% | 1.90 |
| action, deal_damage | 111 | 84.7% | 64.0% | 50.0% | 38.7% | 1.50 |
| action, summon | 66 | 68.0% | 34.7% | 26.3% | 31.3% | 0.77 |
| action, draw | 30 | 62.3% | 31.0% | 25.0% | 14.7% | 0.70 |
| action, buff | 16 | 53.3% | 39.0% | 29.0% | 23.0% | 0.62 |
| unit, damage_hero | 27 | 50.0% | 38.0% | 38.0% | 27.7% | 0.50 |
| unit, buff | 27 | 57.7% | 49.7% | 48.7% | 44.0% | 0.98 |
| unit, draw / summon / gain_crystal / heal_hero | 48 / 54 / 14 / 47 | 63–68% | 56–67% | 55–65% | 55–62% | — |
| unit, grant_keyword / modify_stat / remove_damage / statics | 11–32 | 44–53%, flat | | | | — |

- **Removal was priced for a weak agent:** damage is worth 1.5× (actions) to 2.3× (units) the
  price measured with v3. `GROUP_SCALE` now multiplies each crossing group's scale by its fair
  value, and the `_g2` and coverage sets were regenerated.
- **Action draw disagrees:** in average decks it loses to vanilla units (fair 0.7), but the elites
  use it twice as often as random decks. It keeps its price: the first group where average decks
  and the best decks point opposite ways.
- **Units whose abilities are nearly free** (draw, summon, gain_crystal, heal_hero: group scales
  0.15–0.35) still win 55–68% even at 2.5×: their prices are too small to move a unit's stats.

Log: `PythonServer/data/effects_v6b_g2.log`.

**MAP-Elites again on the repriced set** (same settings, 20,000 evaluations, 1,060 s): elites +26.0
on the search field, +19.4 on the fresh one (random decks −2.0; correlation 0.31). How much more
the elites use each group than random decks do, before and after:

| Group | Before | After |
|---|---|---|
| unit, deal_damage | 2.0× | 1.25× |
| action, deal_damage | 2.0× | 1.64× |
| action, draw | 2.0× | 1.36× |
| unit, heal_hero | 0.87× | **2.31×** |
| action, summon | 0.17× | 1.27× |
| unit, summon | 0.22× | 1.14× |
| unit, draw | 0.14× | 0.96× |

- **The core broke up:** 307 cards appear in some elite (246 before), and 6 are in 80 or more of
  the 100 (12 before). The map widened a little (hero-damage share 0.38–0.56, action share
  0.15–0.48).
- **Removal still leads, less:** the most shared card is a 1-mana action that deals 6 damage split
  at random among enemy units (95 elites); random targets and split damage may be too cheap.
- **New outliers:** units that heal your hero (2.3×; their group scale is 0.3, and they won 55–63%
  at every price in the effects test), and 1-mana "choose one" actions.

Archive: `PythonServer/data/elites/set_1000_g2_after_groups.json`; log `rerun_after_groups.log`.

### Random targets, "choose one" and floor-priced units (2026-11-18, v6b, `set_1000_g2`)

The effects test on feature groups (`--groups`; random targets include split damage), at 0.5–8×
the price of the time:

| Group | Cards | 0.5 | 1 | 2 | 4 | 8 | Fair |
|---|---|---|---|---|---|---|---|
| action, random target | 49 | 82.7% | 55.3% | 32.0% | 29.7% | 44.0% | 1.23 |
| unit, random target | 59 | 63.0% | 54.3% | 43.0% | 36.0% | 28.3% | 1.38 |
| action, choose one | 81 | 83.7% | 45.0% | 22.7% | 29.3% | 47.0% | 0.94 |
| unit, choose one | 62 | 77.0% | 68.7% | 62.7% | 48.3% | 38.7% | 3.77 |
| unit, heal_hero | 38 | 56.3% | 56.7% | 56.0% | 39.7% | 36.3% | 2.73 |
| unit, draw | 61 | 70.7% | 71.0% | 56.3% | 48.0% | 34.7% | 3.52 |
| unit, summon | 48 | 73.3% | 69.3% | 63.3% | 48.7% | 31.0% | 3.82 |
| unit, gain_crystal | 13 | 65.0% | 65.0% | 60.7% | 40.0% | 33.0% | 3.03 |

- `RANDOM_TARGET` 0.65 → 0.85 (about 1.3× for both card types).
- The floor groups take their crossings (unit draw 1.23, summon 0.57, heal_hero 0.82,
  gain_crystal 0.91). 48 of the 62 unit "choose one" cards are in those groups, so "choose one"
  got no factor of its own; actions measured 0.94.
- Actions at 8× win more again: their cost goes past what the deck can play, a quirk of the test.

Log: `PythonServer/data/effects_v6b_g2_features.log`. The `_g2` and coverage sets were regenerated.

**MAP-Elites on these prices** (20,000 evaluations, 626 s): elites +26.4 on the search field and
+23.6 on the fresh one (random decks +0.1; correlation 0.20), so they generalise better than
before, but the over-used groups moved rather than went away:

| Group | First run | After group scales | After this |
|---|---|---|---|
| action, deal_damage | 2.0× | 1.64× | **2.52×** |
| action, buff | 1.17× | 0.29× | 2.08× |
| unit, keywords | 1.07× | 0.91× | 1.42× |
| unit, heal_hero | 0.87× | 2.31× | 1.35× |
| action, draw | 2.0× | 1.36× | 1.14× |
| unit, deal_damage | 2.0× | 1.25× | 0.38× |
| unit, draw | 0.14× | 0.96× | 0.40× |
| unit, summon | 0.22× | 1.14× | 0.42× |

253 cards appear in some elite, 11 in 80 or more. The elites are control decks: 2-mana actions
that deal 5–6 damage to a unit, Guard units and hero healing.

- **Average-deck prices and the best decks keep disagreeing.** Each re-measure moved the
  over-use somewhere else: `action, deal_damage` was measured fair at 1.5× its old price and
  still leads, and unit damage went from over-used to under-used. Removal is worth more in a
  deck built around it (Guard bodies, healing) than in an average deck, which is what the effects
  test measures. Fixing that is P3's job (pricing from the decks that are good), not more
  average-deck measurements.
- The search agent is the heuristic, which trades readily; control may suit it more than it
  would v6b.

Archive: `PythonServer/data/elites/set_1000_g2.json`; log `rerun_after_features.log`.

### MAP-Elites on the class set, `set_1000_c` (2026-11-18, heuristic agent)

**Cost and hero-damage axes, one shared map** (20,000 evaluations): Bog took all 100 cells. Its
top 10% of decks averaged +24.2 against the field, the other classes +11 to +16. The measures
already split the classes as their styles predict: Meadow and Glow dealt the most damage to the
hero in the shortest games (hero share 0.49 / 0.47, 14.7 / 15.4 turns), Bog the least in the
longest (0.38, 18.3 turns, the most actions).

**The ring map, one shared map** (30,000 evaluations, 960,000 games in 895 s): all 96 cells filled
(mean elite +25.0), but by two classes. Ember took the half of the ring from fortress/control
round through spells to aggro (51 elites, mean angle 289°), Moss the half from aggro/swarm to
fortress (42 elites, 109°); Bog kept 2 cells, Glow 1, Meadow and Frost none.

- Each class's elites sit on its side of the ring (Ember near spells/aggro, Moss near
  swarm/growth), so the angle does track play style.
- The elites' fitness is within a couple of points everywhere (+24.6 to +25.5 by class), so the
  takeover is a founder effect more than a strength gap: a mutation can't change a deck's class,
  so the classes that did well among the first random decks colonise the map and the others
  never get cells to improve in. A shared map can't compare classes; an archive per class can.

Archives: `PythonServer/data/elites/set_1000_c_shared.json` (cost and hero share),
`set_1000_c_ring_shared.json` (ring).

**The ring map, an archive per class** (`--per-class`, 30,000 evaluations, 1,149 s): 556 of 576
cells (96%); every class reaches every sector (with its neutrals). Each class's top 10 elites:

| Class | Own styles | Top-10 mean | Their mean angle | Its best sectors |
|---|---|---|---|---|
| Moss | growth, fortress (120–180°) | +23.2 | 117° | growth +25.4, fortress +25.1 |
| Frost | fortress, control (180–240°) | +23.0 | 288° | control +24.8, spells/aggro +23.8 |
| Glow | aggro, swarm (0–60°) | +22.5 | 63° | aggro/swarm +23.7, swarm +23.6 |
| Bog | control, spells (240–300°) | +21.8 | 272° | fort/control +22.8, spells/aggro +22.7 |
| Meadow | swarm, growth (60–120°) | +21.0 | 69° | aggro/swarm +22.5, swarm +21.8 |
| Ember | spells, aggro (300–360°) | +20.0 | **206°** | fort/control +20.6, growth/fort +20.5 |

- **Most classes win in their own styles:** Moss, Glow, Bog and Meadow's best decks sit in or next
  to their sectors, and Frost's best is control.
- **Ember doesn't:** its best decks are on the far side of the ring, using its burn as removal
  behind neutral Guard units, and it's the weakest class. Its aggro plan isn't paying off (the
  heuristic may play aggro badly, or Ember's hero damage is too weak for its price).
- **Class balance:** the top-10 means span 3.2 points (Moss +23.2 to Ember +20.0); by mean elite
  over all cells Meadow is lowest (+14.5, the others +17.7 to +19.9).

Archive: `set_1000_c_per_class.json`.

**With the class share** (2026-11-19, `--per-class`, 30,000 evaluations, 1,080 s): random decks now
draw 65% class cards (`CLASS_SHARE`), so the field changed too and fitness isn't comparable with the
run above, and mutation picks class or neutral evenly before the card. 475 of 576 cells (82%; the
spells sectors fill least, 29–36 cells).

| Class | Own styles | Top-10 mean | Their mean angle | Class / plain neutral / taxed neutral (top 10) |
|---|---|---|---|---|
| Ember | spells, aggro (300–360°) | +23.7 | 278° | 63% / 33% / 4% |
| Frost | fortress, control (180–240°) | +22.7 | 171° | 72% / 20% / 8% |
| Bog | control, spells (240–300°) | +21.3 | 238° | 59% / 29% / 13% |
| Glow | aggro, swarm (0–60°) | +20.9 | 55° | 54% / 41% / 5% |
| Moss | growth, fortress (120–180°) | +20.5 | 156° | 65% / 26% / 9% |
| Meadow | swarm, growth (60–120°) | +18.5 | 94° | 63% / 29% / 7% |

- **Every class's best decks now sit in or next to its own styles,** Ember included (278°, between
  control and spells, where before it was 206°). Over all elites the classes split the ring:
  Glow, Meadow and Moss on the aggro-to-growth half, Frost, Bog and Ember on the fortress-to-spells
  half.
- **Elites keep more class cards:** 48–69% over all elites (54–72% in the top 10), up from
  28–40%. Even mutation alone would drift a deck towards half and half, so selection favours class
  cards a little, but plain neutrals still make up 20–41% of the best decks. They aren't
  dominant, and taxed neutrals are rare (4–13%): the tax prices them out.
- **Class balance:** the top-10 means span 5.2 points. Meadow is weakest, as before by mean elite;
  Ember has gone from weakest to strongest now that its decks are mostly Ember cards.

Archive: `set_1000_c_share.json`.

### The metagame between class elites: matchup table and Nash equilibrium (2026-11-19, heuristic)

The 10 fittest elites per class (60 decks) from each per-class archive, every pair played 40 times
(20 deals, each with the decks in both seats; 70,800 games in about a minute). The equilibrium is
the symmetric zero-sum Nash mix of the table (regret matching): the mix of decks no deck beats.
One matchup's standard error is about 7.9 points.

| | `set_1000_c` (`set_1000_c_share.json`) | `heldout_200_c` (`heldout_200_c.json`) |
|---|---|---|
| Decks in the mix | 3 of 60 | 5 of 60 |
| Class weight | Bog 100% | Bog 68%, Frost 28%, Ember 4% |
| Best deck on average | Bog, 72.6% against the other 59 | Bog, 66.9% |

Class against class (the row's mean win rate over its decks' pairings, `set_1000_c`; held-out in
brackets):

| | Ember | Bog | Moss | Meadow | Glow | Frost |
|---|---|---|---|---|---|---|
| **Bog** | 56.6 (55.6) | – | 78.0 (69.2) | 73.3 (66.6) | 61.0 (70.7) | 62.9 (56.0) |
| **Ember** | – | 43.4 (44.4) | 79.7 (65.5) | 71.3 (61.6) | 58.0 (64.7) | 52.9 (55.3) |
| **Frost** | 47.1 (44.7) | 37.1 (44.0) | 67.9 (63.1) | 68.6 (61.0) | 58.5 (60.9) | – |
| **Glow** | 42.0 (35.4) | 39.0 (29.3) | 59.0 (53.4) | 58.1 (46.3) | – | 41.5 (39.1) |
| **Meadow** | 28.7 (38.4) | 26.7 (33.4) | 51.3 (53.4) | – | 41.9 (53.7) | 31.4 (39.0) |
| **Moss** | 20.3 (34.5) | 22.0 (30.8) | – | 48.7 (46.6) | 41.0 (46.5) | 32.1 (36.9) |

- **The classes form a ladder, not rock-paper-scissors:** Bog > Ember > Frost > Glow > Meadow ≈ Moss
  on both sets; on the training set every class beats every class below it (held out, Meadow
  edges Glow, 53.7%). Bog (control, spells) beats every
  class, so the equilibrium is nearly all Bog: the "no dominant deck" and "diverse metagame"
  targets both fail.
- **The control and spells half of the ring beats the growth half.** Moss and Meadow, which fill
  the swarm-to-fortress sectors, lose to everything above them by 20–30 points on the training set.
- **The random field hid this.** Against random decks the top-10 elites were within 5 points of
  each other (Moss's best was +20.5, Bog's +21.3); against each other Bog's decks win 70–78% of
  matchups with Moss. Fitness against weak decks rewards beating weak decks.
- **Caveats:** the heuristic plays every deck, and it may favour control (it plays removal and
  trades well but doesn't plan a growth curve); the elites were picked for beating random decks;
  and a Nash mix over noisy matchups favours the luckiest decks, so its exact decks mean less than
  the class ladder, which averages 100 pairings per cell. The over-used groups from the first
  deck search (action removal, action draw) are Bog's and Ember's tools.

Tables: `PythonServer/data/nash_<archive>.npz`, log `nash.log`.

Re-played with `scripts.metagame` (the module, new deals; heldout_200_c, heuristic, 78 s): the
same ladder (Bog 55.6–69.7% against every class, Moss and Glow at the bottom). The Nash mix moved
with the deals (Bog 92%, Ember 4%, Frost 4%; before, Bog 68%, Frost 28%), which is why prices will
follow the smoothed mix (temperature 0.02): Bog 70%, Ember 24%, Frost 6%, 6.4 effective decks,
2.2 effective classes. Balance targets on that mix: the best deck wins 67.2% against the other 59,
40% of the set's cards are used, and one card is in decks holding 94% of the mix (must-play).
Table: `data/metagame/heldout_200_c.heuristic.json`.

**Played by v7c_best** (`heldout_200_c`, the same 60 decks and deals; 70,800 games in 7,576 s): the
ladder isn't the heuristic's. It gets steeper with the stronger player, and the mix is one Bog deck.

| Class | Mean win rate against all 60, heuristic | v7c_best |
|---|---|---|
| Ember | 56.9% | 71.4% |
| Bog | 61.4% | 70.7% |
| Frost | 53.9% | 52.5% |
| Glow | 42.3% | 40.4% |
| Moss | 40.9% | 33.8% |
| Meadow | 44.7% | 31.1% |

- Ember and Bog beat Moss, Meadow and Glow 82–90% with the model (62–71% with the heuristic), and
  Bog still edges Ember (55.5%). The two tables agree well (deck means correlate 0.85, single
  matchups 0.68 at about ±8 points each).
- So the imbalance is in the cards, not the heuristic: a better player gets more out of the
  control and spells classes' removal and draw. The growth classes' decks were still found by the
  heuristic, so a model-found archive could do better for them, but not by 40 points.

Table: `nash_heldout_200_c_v7c_best.npz`, log `nash_v7c_best.log`.

**What the winning decks lean on** (the same 60 elites; a deck's score is its mean win rate in the
tables). Correlation of a deck's cards of each group with its score, held-out (both tables
averaged) and training set (heuristic):

| Group | Held-out | Training |
|---|---|---|
| action, draw | +0.81 | +0.55 |
| action, deal_damage | +0.76 | +0.74 |
| unit, static self_situational | +0.55 | – |
| unit, damage_hero | +0.46 | +0.44 |
| unit, static lord | −0.57 | −0.50 |
| action, summon | −0.56 | −0.64 |
| action, buff | −0.61 | −0.56 |

- **Action draw is far too cheap:** draw is priced at about a third of a mana a card (2 points ×
  0.2 × 1.7), so "Draw 3 cards" and "Draw 4 cards" cost 1 mana, and so do choose-ones like "Draw 4
  cards or deal 6 damage to a unit". 8 of Bog's and 9 of Ember's 10 decks play one. Average-deck
  pricing measured action draw at 0.7 of its price; the best decks turn the extra cards into
  removal and threats, so average decks undervalue it. The same goes for removal that draws
  ("Deal 5 damage to a unit; if it was defeated, draw 2", 2 mana).
- **Self-situational units are cheap** (the 0.3 floor): a 1-mana 2/1 that attacks as a 4/1 is in
  all 10 Bog decks, a neutral 1/1 that defends as a 1/3 in 9 of Ember's.
- **The growth classes have none of these:** Meadow and Glow have no action removal and almost no
  draw (classes never make their opposite styles' signatures), so they rely on summons, buffs and
  lords, and those go with losing decks. Underpriced removal and draw lift the classes that have
  them; whether the growth groups are also overpriced is unclear until those are fixed.

### Prices from the metagame: the combined loop (2026-11-19, heuristic, `set_1000_c`)

`scripts.price_loop data/elites/set_1000_c_share.json --rounds 8` (`src/deck_search/price_loop.py`;
about 6 minutes a round, 8 workers). Each round: the matchup table of the population (40 games a
pair) → its smoothed equilibrium (QRE, temperature 0.02) → each class's best response (MAP-Elites,
3,000 evaluations, field drawn from the mix, started from the population: double oracle) → the
price step → reprice the set in place. The price step: across the decks, the correlation of a
group's card count with the deck's win rate against the mix; the group's log scale moves by 0.5 ×
that correlation (at most ±0.2 a round, dead band 0.15). Started from the top 10 elites per class.

A first signal, the mix's use of a group against the set's supply, failed and was replaced: it
made action draw cheaper, because draw belongs to classes then out of the mix, and a class out of
the mix never gets a signal.

| Round | Effective decks | Effective classes | Top class | Best deck vs field | Cards used | Cards repriced |
|---|---|---|---|---|---|---|
| 1 | 5.1 | 2.0 | Bog 65% | 73.5% | 7% | 112 |
| 2 | 7.0 | 2.2 | Bog 68% | 72.8% | 10% | 104 |
| 3 | 5.4 | 1.5 | Bog 90% | 71.3% | 12% | 59 |
| 4 | 19.3 | 4.1 | Bog 41% | 63.0% | 22% | 32 |
| 5 | 24.1 | 4.0 | Glow 38% | 61.8% | 24% | 31 |
| 6 | 23.2 | 3.6 | Glow 35% | 61.2% | 21% | 58 |
| 7 | 17.1 | 4.6 | Bog 37% | 64.6% | 22% | 15 |
| 8 | 11.0 | 4.3 | Meadow 40% | 63.5% | 15% | 9 |
| final table | 11.0 | 4.3 | | 62.4% | | |

Class means went from 36.0–63.5% (round 1) to 48.1–51.6% (round 8). Final scales against the
generator's (`costing.GROUP_SCALE`):

| Group | Before | After | | Group | Before | After |
|---|---|---|---|---|---|---|
| action, deal_damage | 3.45 | 6.09 | | unit, static debuff | 1 | 2.02 |
| action, draw | 1.7 | 1.62 | | unit, draw | 1.23 | 2.16 |
| action, buff | 0.62 | 0.49 | | unit, summon | 0.57 | 0.90 |
| action, summon | 0.77 | 0.58 | | unit, modify_stat | 0.3 | 0.57 |
| unit, deal_damage | 3.28 | 2.18 | | unit, static self_keyword | 0.3 | 0.37 |
| unit, heal_hero | 0.82 | 0.29 | | unit, static discount | 1 | 0.65 |
| unit, damage_hero | 0.6 | 0.48 | | unit, static lord | 1 | 0.71 |
| unit, grant_keyword | 0.3 | 0.11 | | unit, static self_situational | 0.3 | 0.18 |
| unit, buff | 0.3 | 0.19 | | | | |

- **Action removal was the culprit, not draw:** it got 1.77× dearer (it includes removal that
  draws); once it moved, action draw went up in rounds 1–3 and back down in 4–7, ending where it
  started. Self-situational units got cheaper, not dearer as the deck correlations suggested.
- The growth groups (summons on units, lords, discounts, heals) got cheaper or the same, and
  Meadow went from the bottom of the ladder to the top of the mix.
- Rounds 1–3 are slow: the mix stays one class until the removal price has moved three times.

Rounds: `data/price_loop/set_1000_c_share/round_XX.json`, `final.json` and the repriced set; log
`data/price_loop_set_1000_c.log`.

**On cards the loop never saw** (`heldout_200_c` repriced with the final scales: 51 cards change;
a new per-class archive, `heldout_200_c_p1`, 20,000 evaluations; then the 60-deck table with each
agent). Class means (the row's mean win rate in the class table), before and after:

| Class | Heuristic, before | after | v7c_best, before | after |
|---|---|---|---|---|
| Bog | 61.4% | 50.0% | 70.7% | 62.5% |
| Ember | 56.9% | 48.6% | 71.4% | 61.5% |
| Frost | 53.9% | 55.8% | 52.5% | 61.1% |
| Glow | 42.3% | 53.6% | 40.4% | 52.2% |
| Meadow | 44.7% | 50.1% | 31.1% | 35.2% |
| Moss | 40.9% | 41.8% | 33.8% | 27.5% |

| Smoothed mix | Heuristic, before | after | v7c_best, after |
|---|---|---|---|
| Effective decks | 6.4 | 12.4 | 1.6 |
| Effective classes | 2.2 | 4.2 | 1.5 (Bog 91%) |
| Best deck against the field | 67.2% | 64.2% | 81.1% |
| Cards used | 40% | 67% | 30% |

- **With the heuristic the prices carry to new cards:** the spread of class means fell from 20.5
  to 14 points and the mix spreads over four classes. Moss is still last (41.8%).
- **With v7c_best they only half do:** the top three classes level out (61–63%) and Glow rises 12
  points, but Meadow and Moss still lose 77–85% to Bog, Ember and Frost, and the mix is one Bog
  deck. A better player still gets more out of removal and draw than the heuristic does, so prices
  set by the heuristic under-price them for the model. This is the bias the loop's model check was
  meant to catch; the archive was also searched by the heuristic, so the growth classes' decks may
  suit it.

Tables: `data/metagame/heldout_200_c_p1.heuristic.json`, `heldout_200_c_p1.tcgnet_v7c_best.json`;
log `data/price_loop_validation.log`.

**With v7c_best playing the table** (2026-11-19; `scripts.price_loop --resume
data/price_loop/set_1000_c_share --agent models/tcgnet_v7c_best.pt --search-agent heuristic
--population 36 --games 20 --rounds 6`; about 40 minutes a round). It starts from the heuristic
loop's prices and 36 of its decks; the heuristic still searches the best responses.

| Round | Effective decks | Effective classes | Top class | Best deck vs field | Class means | Moss |
|---|---|---|---|---|---|---|
| 1 | 8.1 | 2.3 | Bog 57% | 68.5% | 44.5–64.6% | 33.4% |
| 2 | 16.6 | 4.5 | Frost 34% | 64.9% | 51.4–55.2% | 33.2% |
| 3 | 15.6 | 3.8 | Frost 42% | 64.2% | 44.1–55.6% | 38.6% |
| 4 | 12.1 | 3.4 | Frost 41% | 63.9% | 45.5–55.9% | 37.4% |
| 5 | 11.3 | 2.9 | Frost 62% | 64.2% | 42.8–56.5% | 39.0% |
| 6 | 11.5 | 2.8 | Frost 57% | 63.3% | 47.1–58.4% | 38.5% |
| final table | 11.9 | 3.0 | Frost 54% | 61.4% | | |

(Class means leave Moss out; it has its own column.) Prices it moved most, from the heuristic
loop's: action deal_damage 6.09 → 8.96, unit draw 2.16 → 4.73, unit static debuff 2.02 → 2.47,
action draw 1.62 → 2.18; unit static lord 0.71 → 0.25, unit buff 0.19 → 0.09, action buff 0.49 →
0.32, unit freeze 2 → 0.90.

- **The model's first table agrees with the held-out check:** the heuristic's prices leave Bog on
  top (64.6%), and the model wants removal and draw dearer still. After that Bog falls to 42–54%
  and five classes sit within about 10 points.
- **Moss doesn't move** (33–39% every round), though lords, 28 of its 119 cards, got 4× cheaper.
  Its decks are 15% lords and lose anyway, so Moss's weakness isn't a price group prices can fix.
- **It hasn't settled:** unit draw and action removal rose almost every round. The signal is a
  correlation across all decks, so a group gets the credit or blame for its class's strength;
  the lord price keeps falling because Moss keeps losing.

Rounds: `data/price_loop/set_1000_c_v7c_best/`; log `data/price_loop_v7c_best.log`.

### Home jobs: each class leans to two jobs (2026-11-20, heuristic)

In `set_1000_c`, jobs are drawn evenly whatever the class. Moss, Meadow and Glow have 45–50% of
their cards naming a job (Ember, Bog, Frost 13–22%), but those payoffs spread over all six jobs
(the top two take 46–51%), and Moss's best deck has payoffs with only 1–2 units of their job.
With home jobs (`generate_card_set(home_jobs=True)`), each style on the ring has one of the set's
jobs and a class card's job choices lean 4× to its class's two; class decks focus on them. A
class's payoffs then name a home job 60–67% of the time.

Two new sets from seed 0 and today's code: `set_1000_cj` (home jobs) and `set_1000_cn` (the
control, without). Each was searched like `set_1000_c_share` (per-class MAP-Elites, ring axes,
30,000 evaluations: cj 521 elites, 90% of cells; cn similar), then the 10 fittest elites per class
went into a metagame table (40 games a pair). Each class's mean against the other five, and in
its smoothed-equilibrium best deck, its job payoffs / the mean number of units of their job:

| Class | `set_1000_c` | control `set_1000_cn` | home jobs `set_1000_cj` |
|---|---|---|---|
| Ember | 61.5% (4 / 3.5) | 66.8% (1 / 4.0) | 57.1% (9 / 7.0) |
| Bog | 66.3% (4 / 8.5) | 53.2% (5 / 5.2) | 51.6% (2 / 5.0) |
| Frost | 55.5% (4 / 5.5) | 57.2% (7 / 5.3) | 53.5% (4 / 8.5) |
| Glow | 46.9% (9 / 7.8) | 34.7% (2 / 10.0) | 53.0% (7 / 6.9) |
| Moss | 33.7% (7 / 4.9) | 43.6% (10 / 4.4) | 45.2% (8 / 6.1) |
| Meadow | 36.2% (9 / 7.7) | 44.5% (7 / 4.1) | 39.6% (13 / 6.2) |
| Spread (std) | 32.6 (12.2) | 32.1 (10.4) | 17.5 (5.8) |
| Smoothed mix | Bog 79%, Ember 19% | Ember 58%, Frost 40% | Ember 56%, Bog 23%, Glow 16%, Frost 5% |

- On seed 0, home jobs halved the spread between classes (32 → 17.5 points), and the equilibrium
  used four classes instead of two. Payoffs in the best decks find about 6–7 units of their job,
  against 4–5 without.
- **Set-to-set noise is large:** the control differs from `set_1000_c` only by the Guard/Elusive
  ban, yet Bog moves 13 points and Glow 12.

**Three seeds** (seeds 1 and 2 searched and played the same way; spread = best class mean −
worst, "in mix" = effective number of classes in the smoothed equilibrium, job support = units of
a payoff's job in the best decks):

| Set | Ember | Bog | Moss | Meadow | Glow | Frost | Spread | In mix | Job support |
|---|---|---|---|---|---|---|---|---|---|
| cn (seed 0) | 66.8 | 53.2 | 43.6 | 44.5 | 34.7 | 57.2 | 32.1 | 2.1 | 5.0 |
| cn1 | 55.1 | 57.3 | 51.3 | 33.6 | 42.5 | 60.3 | 26.7 | 3.2 | 4.9 |
| cn2 | 64.1 | 58.8 | 43.9 | 32.7 | 42.5 | 58.1 | 31.4 | 2.4 | 5.8 |
| cj (seed 0) | 57.1 | 51.6 | 45.2 | 39.6 | 53.0 | 53.5 | 17.5 | 3.0 | 6.6 |
| cj1 | 58.9 | 53.4 | 46.4 | 47.2 | 42.7 | 51.4 | 16.2 | 3.9 | 7.2 |
| cj2 | 65.4 | 68.0 | 39.8 | 35.0 | 49.7 | 42.1 | 33.0 | 1.4 | 7.0 |
| **control mean** | 62.0 | 56.4 | 46.3 | 36.9 | 39.9 | 58.5 | 30.1 ± 2.4 | 2.6 | 5.2 |
| **home-jobs mean** | 60.5 | 57.7 | 43.8 | 40.6 | 48.5 | 49.0 | 22.2 ± 7.6 | 2.8 | 6.9 |

- **Job support rises every time** (5.2 → 6.9 units), so the mechanism works: payoffs find their
  jobs.
- **Balance improves on two seeds of three, not on the third:** cj2 is as lopsided as the
  controls (Bog and Ember on top again). The mean spread falls 30 → 22, but with a ±7.6 swing
  it's suggestive, not proven.
- **It doesn't fix Moss** (46 → 44) and barely helps Meadow (37 → 41). Glow gains (+9) and Frost
  loses (−9). The control-and-spells classes (Ember, Bog) stay on top in both arms: that's the
  prices (draw and removal), which home jobs don't touch, so the growth classes' weakness isn't
  mainly job scatter.

Archives `data/elites/set_1000_{cj,cn}{,1,2}.json`; tables
`data/metagame/set_1000_{cj,cn}{,1,2}.heuristic.json`.

### Prices from the metagame on the home-jobs set (2026-11-20, heuristic, `set_1000_cj`)

The new default class set (home jobs, seed 0: card for card `set_1000_cj`) through the same loop
as `set_1000_c` above: `scripts.price_loop data/elites/set_1000_cj.json --rounds 8`, from its
per-class archive's top 10 elites per class (about 6 minutes a round).

| Round | Effective decks | Effective classes | Top class | Best deck vs field | Class means | Moss | Meadow |
|---|---|---|---|---|---|---|---|
| 1 | 11.3 | 3.4 | Ember 55% | 64.0% | 40.7–55.9% | 46.9% | 40.7% |
| 2 | 16.0 | 3.8 | Glow 51% | 64.2% | 41.8–57.0% | 46.7% | 41.8% |
| 3 | 15.9 | 3.6 | Glow 57% | 64.4% | 45.6–55.9% | 45.6% | 47.7% |
| 4 | 18.1 | 4.9 | Bog 31% | 66.3% | 48.0–51.7% | 49.4% | 48.0% |
| 5 | 20.9 | 5.2 | Frost 28% | 65.7% | 48.6–52.1% | 48.8% | 49.4% |
| 6 | 24.2 | 5.2 | Bog 28% | 64.0% | 48.0–51.7% | 49.2% | 51.2% |
| 7 | 27.3 | 5.3 | Moss 24% | 62.7% | 48.3–52.6% | 49.2% | 50.3% |
| 8 | 25.6 | 5.5 | Bog 25% | 61.2% | 48.2–52.1% | 50.3% | 50.6% |
| final table | 25.5 | 5.5 | | 59.6% | | | |

Against `set_1000_c`'s loop (start 36.0–63.5%, end 48.1–51.6%, 4.3 effective classes, best
deck 62.4%, 15% of cards used):

- **It starts closer and ends wider:** round 1's spread is 15 points instead of 27, and the final
  mix uses all six classes (5.5 effective, every class 7–25%) and 22% of the cards. Meadow is the
  only class at the bottom of round 1, and it's level by round 4.
- **Prices move much less.** Action removal, which `set_1000_c` needed 1.77× dearer (3.45 →
  6.09), ends at 3.50; draw rises less too (action 1.7 → 2.29, unit 1.23 → 1.61). The
  growth groups get cheaper as before (summon on units 0.57 → 0.40, lords 1 → 0.63, discounts 1 →
  0.55). With home jobs, less of the imbalance was the prices.
- **Discard keeps climbing** (3.44 → 5.20, every round from 5 on, a few cards each time): a small
  group whose decks keep winning. Watch it if the loop runs longer.

Final scales: action buff 0.69, deal_damage 3.50, draw 2.29, summon 0.53; unit buff 0.18,
damage_hero 1.12, deal_damage 3.54, discard 5.20, draw 1.61, freeze 2.0, gain_crystal 1.35,
grant_keyword 0.19, heal_hero 0.72, modify_stat 0.27, summon 0.40, static discount 0.55, lord 0.63,
debuff 0.62, self_situational 0.33 (the rest unchanged). Rounds and the repriced set:
`data/price_loop/set_1000_cj/`; log `data/price_loop_set_1000_cj.log`.

### A fresh search on the repriced home-jobs set, played by v8 (2026-11-21)

`set_1000_cjp` (the loop's final prices) searched from scratch: per-class MAP-Elites, ring axes,
30,000 evaluations with the heuristic (979 s: 494 elites, 86% of cells, best +23.7;
`--history` keeps all 30,000 evaluations for a surrogate). Its top 10 elites per class (60 decks)
were played as a metagame table by the heuristic and by v8 (40 games a pair; v8 70,800 games in
6,749 s), and v8 re-scored the whole archive (15,808 games, 1,517 s). Class means (the row's mean
against the other five):

| Class | Heuristic | v8 |
|---|---|---|
| Bog | 63.0% | 75.0% |
| Meadow | 56.5% | 37.5% |
| Glow | 51.6% | 53.3% |
| Frost | 50.3% | 41.0% |
| Ember | 46.0% | 58.5% |
| Moss | 39.2% | 34.9% |
| Smoothed mix | Bog 68%, Glow 16%, Meadow 14%, Frost 2% | Bog 100% (1.4 decks) |
| Best deck against the field | 65.9% | 82.6% |

- **The loop's balance doesn't survive a fresh search.** It ended at 48–52% on its own
  population, but a 30,000-evaluation search finds a Bog deck that the loop's 3,000-evaluation
  best responses didn't: even the heuristic has a 24-point spread again. The loop's best
  responses are too short to find the strongest decks.
- **v8 widens it:** one Bog deck takes the whole mix and wins 82.6% against the field. Its
  slots are keyword units (37%) and action removal (26–27%), the group the heuristic loop left
  at 3.50 and the v7c_best loop pushed to 8.96. As on `heldout_200_c`, removal and draw are
  worth more to the model than to the heuristic, and the control and spells classes (Bog,
  Ember) rise while Meadow and Frost fall.
- **The heuristic and v8 rank the decks only loosely:** the re-score's correlation with the
  search's fitness is 0.55 (rank 0.57), and mean elite fitness falls +15.4 → +7.3.

Archives `data/elites/set_1000_cjp.json` (+ `.history.json`, `.tcgnet_v8.json`); tables
`data/metagame/set_1000_cjp.{heuristic,tcgnet_v8}.json`; logs `data/map_elites_set_1000_cjp.log`,
`metagame_set_1000_cjp_v8.log`, `rescore_set_1000_cjp_v8.log`.

### The deck surrogate: deck-graph GNN against Deep Sets (2026-11-21)

The surrogate (stage-2 plan, 4D; `src/deck_search/surrogate.py`) predicts deck A's win rate
against B from a graph of both decks (cards, their ability nodes, `matches` edges across both
decks); the baseline, Deep Sets, pools the same card and ability features with no edges. Data
(`scripts.matchups`, 8 games a pair, from `set_1000_cjp`'s search history, the 60 metagame-table
decks held out): 40,000 heuristic pairs (320,000 games in 5 minutes), 4,000 v8 pairs (32,000
games in 55 minutes), and 3,000 heuristic pairs on `heldout_200_cjp` (its elites and 500 random
decks). Both nets also learn each history deck's fitness and style measures (the profile head).
Hidden 64, 3 GATv2 layers (380,000 weights; Deep Sets 62,000); up to 20 epochs, stopping after 4
without a better validation Brier score (GNN about 2 minutes an epoch on the CPU alone, Deep Sets
50 s).

Brier scores against observed win rates. With 8 games a pair the noise floor (what a perfect
predictor would still score) is high, so "explained" is the share of the gap between always
predicting 50% and the floor that the model closes:

| Trained on → judged on | Deep Sets | GNN |
|---|---|---|
| Heuristic → validation pairs (floor 0.0281, 50%: 0.0532) | 0.0311, 88% | 0.0306, 90% |
| Heuristic → `heldout_200_cjp`, unseen cards (floor 0.0256, 50%: 0.0708) | 0.0388, 71% | 0.0377, 73% |
| Heuristic → the heuristic's table, unseen decks (floor 0.0058, 50%: 0.0222) | 0.0107, r 0.72 | **0.0089, r 0.78** |
| Heuristic + v8 fine-tune → v8's table (floor 0.0051, 50%: 0.0516) | 0.0106, r 0.89 | 0.0106, r 0.88 |
| v8 only → v8's table | | 0.0160, r 0.83 |

Rebuilding the heuristic's table without having seen its decks (GNN): class means within 1.6
points except Moss (39.3% → 42.1%), deck means' rank correlation 0.94 (Deep Sets 0.91). The
fine-tuned GNN on v8's table: Bog 70.9% → 69.6%, Ember 57.1 → 54.8, Glow 52.8 → 48.8, Frost 42.5
→ 45.1, Meadow 39.7 → 41.7, Moss 37.1 → 40.1, and the smoothed mix Bog 99% (real 100%).

- **Both work.** Unseen decks' matchups, class means and the dominant class come out right; even
  unseen cards (`heldout_200_cjp`) keep 71–73% of the explainable signal.
- **The graph helps, modestly, with the heuristic's data:** on the held-out table it closes 37%
  of the gap Deep Sets leaves to the noise floor (0.0107 → 0.0089), and it's better on unseen
  cards. With only 4,000 v8 pairs the two tie.
- **Pretraining on the heuristic carries to v8:** fine-tuned, the GNN's v8-table error is a third
  lower than training on v8's pairs alone (0.0106 against 0.0160), so cheap heuristic games can
  stand in for most of the model's.
- **Equilibria are touchy:** the heuristic table's smoothed mix (Bog 68%, Glow 16%, Meadow 14%)
  comes out Bog 96% from the GNN and Bog 84% from Deep Sets. Small errors in the top decks' rows
  move a temperature-0.02 equilibrium a lot, so check its best responses with real games.
- Validation stalls near the noise floor, so more pairs (not more epochs) is what would separate
  the two.

**Three times the data.** 80,000 more heuristic pairs and 4,000 more v8 pairs (seed 1, the same
history and held-out decks), so 120,000 heuristic pairs and 8,000 v8 pairs; the same nets and
settings (the GNN stopped after 12 epochs, best at 8; Deep Sets ran all 17 it improved on).

| Trained on → judged on | Deep Sets 40k → 120k | GNN 40k → 120k |
|---|---|---|
| Heuristic → validation pairs (new split, floor 0.0282) | 0.0311 → 0.0304, 91% | 0.0306 → 0.0301, 92% |
| Heuristic → `heldout_200_cjp`, unseen cards | 0.0388 → 0.0404, 67% | 0.0377 → 0.0390, 70% |
| Heuristic → the heuristic's table | 0.0107 → 0.0090, r 0.77 | 0.0089 → 0.0087, r 0.79 |
| Heuristic + v8 fine-tune → v8's table | 0.0106 → 0.0100, r 0.89 | 0.0106 → **0.0091, r 0.90** |

- **Deep Sets caught up on the heuristic's table** (0.0090 against the GNN's 0.0087): the GNN's
  lead there at 40k was mostly data efficiency, not something Deep Sets can't learn.
- **The GNN pulled ahead on v8's table:** with 8,000 v8 pairs it closes 18% of the gap Deep Sets
  leaves to the floor, and every class mean is within 2.3 points (Bog 70.9% → 70.7%, Ember 57.1 →
  57.3, Glow 52.8 → 51.9, Frost 42.5 → 43.7, Meadow 39.7 → 37.4, Moss 37.1 → 39.0; deck means' rank
  r 0.94, Deep Sets 0.92). Both give the smoothed mix as Bog 100%, as it really is.
- **Unseen cards got slightly worse for both** (67–70% explained, from 71–73%): more pairs on
  `set_1000_cjp`'s cards fit those cards a little more closely. The GNN stays ahead there.
- **The heuristic table's equilibrium is closer, still not right:** predicted Bog 50%, Glow 34%,
  Meadow 14% (GNN) and Bog 61%, Meadow 21%, Glow 17% (Deep Sets), against the real Bog 68%, Glow
  16%, Meadow 14%; at 40k the GNN said Bog 96%.
- So the GNN is the better surrogate for the model's games, where interactions between cards
  matter more, by a modest margin; Deep Sets is 5× faster to train and nearly as good for the
  heuristic.

Models `models/surrogate_{sets,gnn}.pt` and `_v8.pt`, `surrogate_gnn_v8only.pt`, and the 120k
runs `surrogate_{sets,gnn}_120k.pt` and `_120k_v8.pt`; data `data/matchups/` (the seed-1 pairs in
`*_s1.json`); logs `data/surrogate_*.log`, `data/matchups_*.log`.

## Training findings

- **The eval curve flattens, slowly rising.** v6b's 100-game evals averaged a score (held-out and
  Armor-heavy) of about 72 for the first 800 iterations, then 75–77 to the end. Entropy fell
  slowly (0.57 → 0.53), KL stayed near 0.02 with early stopping after 2–3 epochs.
- **Action-outcome features (P1a, 2026-11-15).** As a 120-iteration fine-tune from v4 they gave
  small gains that weren't significant (Armor-heavy 61.8% vs 59.5% for the control, head to head
  49–53%), and the new input's weights barely grew. Trained from scratch for longer (v6b) the agent
  is much stronger, but that run changed length, starting point and features at once, so it
  doesn't isolate the features.
- **Best-checkpoint selection.** Twice (the league run and v6b) the "best" checkpoint from a
  single 100-game eval was no better than the last one. Training evals now use the same deals
  every time (`PPOConfig.eval_seed`); pick checkpoints with a 400-game benchmark.
- **Deck luck doesn't cap the win rate (2026-11-16).** v6b vs the heuristic with the same deck on
  both sides (mirror decks): 83.5% / 79.2% / 74.2%, almost the same as with different decks. So
  training on mirror decks (`PPOConfig.mirror_share`) isn't worth it; it stays at 0.
- **Aspects were ignored (2026-11-16).** Hiding the aspect features changed nothing beyond noise
  (vs heuristic 82.5% / 78.5% / 73.0%; head to head 47–50%), so the per-card aspect features were
  dropped. Old checkpoints load with those columns removed, with identical outputs.
- **Free hero attacks (2026-10-29).** v4 sometimes ended the turn instead of making a free hero
  attack (1–2% of the spots where both were legal; `v4_best` 6.7%), mostly early with 1-power
  units: a ±1 reward at the end of the game hides 1 damage on turn 3. Not re-checked on v6b yet.

## Card pricing (stage 1, 2026-10-22 to 10-23)

Decks played against altered copies of themselves, 800 games per comparison
(`scripts/experiments.py`); full steps in the ability-generation log.

| Test | Before repricing | After step 2 | After step 4 / v4 |
|---|---|---|---|
| Real deck vs abilities removed (same stats) | 57–63% | 68–71% | |
| Real deck vs abilities' points refunded as stats | 20–25% | 44–48% | 55–59% (v4: 58%) |
| Real deck vs actions swapped for vanilla units | 23% | 35–41% | 37% (v4: 50.1%) |

- The rough value table overpriced abilities badly: units' abilities were worth less than one
  stat point on average, and actions lost to a 1-mana vanilla unit even at cost 0.
- Only 53% of played ability cards ever hit anything; each narrowing of a filter about halved the
  hits, and triggers fired 2–3× less often than the table assumed.
- No global price scale fixed it. Measured scales (0.4 units, 0.2 actions), then per-effect
  scales (`costing.GROUP_SCALE`), did.
- How well a card is priced depends on the agent: v4 got more out of unit abilities than v3 on the
  same cards.

## Luck and going first

- **Going first:** with Hearthstone's 4-card opening hand for the second player, the first player
  won 58–59% of mirror games. With 5 cards: 49% (league model) and 54% (heuristic agent)
  (2026-10-22). Not re-measured since the cards were repriced.
- **Deck quality (2026-10-22, before repricing):** in the league model's mirror games one deck won
  all four games (both players, both seats) on 60% of deck pairs; the skill ceiling against an
  equal player looked like ~70%. Since repricing, mirror decks barely change the result (above).

## Speed

**An iteration** (64 games of self-play plus a PPO update, one process, M4 Mac):

| Date | Setup | Time | Split |
|---|---|---|---|
| 2026-11-15 | MPS, deepcopy previews | 25.5 s | play 18.0, learn 7.5 |
| 2026-11-15 | CPU, deepcopy previews | 21 s | play 13.4 (previews 7.7, model 4.7), learn 7.6 |
| 2026-11-15 | CPU, hand-written `Game.clone()` | 15 s | play 7.2 (previews 1.3), learn 7.9 |
| 2026-11-16 | CPU, v6b late in training | ~20–25 s | play ~12, learn ~8–13: longer games than the profile's |
| 2026-11-17 | CPU, fine-tuning v6b, one process | ~20 s | play 5.7, learn ~14 |
| 2026-11-17 | CPU, the same with 4 self-play workers (`--workers 4`) | ~16 s | play 2.5, learn ~14 |

**Self-play workers (2026-11-17).** Splitting the 64 games over worker processes: 2 workers 4.6 s,
4 workers 3.1 s, 6 or 8 workers 3.4–3.8 s, against 6.7–7.7 s in one process (v6b on `set_1000`,
30% league games). So about 2.3× at 4, and no better beyond: the M4 has 4 performance cores, and
an iteration waits for its slowest worker. Learning is now about 85% of an iteration, and it's
compute, not overhead: a PPO update (about 6,000 steps, 3 epochs) took 15.5 s with 4 threads,
16.4 s with 2, 18.7–20.4 s with 6–10, 14.6 s on MPS, and the same per step with minibatches of
512, 1,024 or 2,048 (about 1,200 steps a second forward and backward).

The graphs are small, so the GNN is overhead-bound: about 350 µs a position on CPU and 190–250 µs
on MPS, and MPS only wins from batches of 32 up. The model is now about 85% of an iteration.

**Per decision** (2026-10-16, before abilities; 512-decision minibatches):

| Stage | Time |
|---|---|
| Engine step (vanilla rules) | 5 µs |
| Encode state | 16 µs |
| Collate: GNN / transformer | 7 µs / 11 µs |
| GNN forward + backward: CPU / MPS | 155 µs / 101 µs |
| Transformer forward + backward: CPU / MPS | 499 µs / 131 µs |

With abilities, encoding takes about 85 µs a state and a GNN pass about 2.4× as long. The GNN has
about 1M parameters. Deck search with the heuristic agent runs about 215 games a second
(MAP-Elites explainer, 2026-11-15).
