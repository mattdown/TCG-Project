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

### Surrogate-assisted MAP-Elites (2026-11-21)

`src/deck_search/assisted.py` (`scripts.map_elites --surrogate`): before each batch of 64 real
evaluations, 10 generations of 256 decks on the surrogate's profile head; the batch plays the 48
new decks it rates furthest above their cell's real elite and 16 plain mutations; the surrogate
is fine-tuned on the run's own results every 1,000 evaluations (every 250 when it starts
untrained). `set_1000_cjp`, heuristic agent, per-class ring archive, 10,000 real evaluations
each, on a field the surrogates never saw (seed 1; they were trained on the seed-0 search's decks).
"Rescored" plays every elite again with new deals; the last two columns are each archive's top 10
elites per class (by rescored fitness) against the other archive's, 8 games a pair, same class
then any class:

| Search | Elites | Coverage | Mean elite (rescored) | Best | Time | Vs plain | Vs the 30k search |
|---|---|---|---|---|---|---|---|
| Plain | 370 | 64% | +10.40 (+8.47) | +22.09 | 349 s | | 41.4%, 38.4% |
| GNN, pretrained | 533 | 92% | +21.46 (+19.40) | +27.78 | 730 s | **73.8%, 72.3%** | **67.8%, 65.5%** |
| Deep Sets, pretrained | 529 | 92% | +20.79 (+18.18) | +26.91 | 410 s | **73.9%, 72.4%** | **69.2%, 65.3%** |
| GNN, untrained | 542 | 94% | +18.54 (+16.56) | +25.22 | 1,438 s | 69.0%, 66.6% | 61.4%, 57.2% |
| Deep Sets, untrained | 525 | 78% | +9.67 (+8.65) | +22.22 | 582 s | 52.6%, 46.2% | 45.3%, 39.0% |

The 30k search is the plain one from "A fresh search on the repriced home-jobs set" (30,000
evaluations, seed-0 field, 494 elites); pretrained GNN against pretrained Deep Sets: 49.5%, 46.1%;
untrained GNN against pretrained GNN: 45.9%, 39.8%.

- **It works, by a lot.** With a third of the real games, either pretrained surrogate's elites
  beat the plain 30,000-evaluation search's elites two games in three, and the same-budget plain
  search's about three in four. Mean elite fitness doubles and coverage goes from 64% to 92%.
- **It finds new decks, not old ones:** none of the pretrained GNN run's 533 elites was in the
  seed-0 history, and they share 8.6 cards of 30 with the nearest seed-0 elite (the plain run: 7.0).
- **Untrained, the graph matters.** Learning only from the run's own games, the GNN gets most of
  the way (elites beat the 30k search's 61%), while Deep Sets is no better than plain search
  (its elites lose to the plain run's on mixed classes, 46%). Pretrained on 960,000 heuristic games,
  the two are equal: the GNN learns synergies from less data; Deep Sets needs the data.
- **The surrogate's error, measured on its own picks:** predicted and real fitness correlate at
  r 0.6–0.65 for the decks it picked, 0.7–0.75 on plain mutations, with almost no bias once
  fine-tuned (picked: real +19.0, predicted +18.9). The picks average 2 points above the plain
  mutations.
- **Cost:** the screening doubles the GNN run's time (290 s screening, 130 s fine-tuning), and
  untrained, fine-tuning every 250 on the whole history took 677 s. With the heuristic that's a
  real cost; with the model as the player (games 100× slower) it's noise.
- Deep Sets untrained kept 57 elites with no class cards at all (all neutral decks: a class deck
  can mutate into one); the other runs had none.

Archives `data/elites/assist_{plain,gnn,sets,fresh_gnn,fresh_sets}.json` (+ `.rescored.json`,
`.history.json`); logs `data/assist_*.log`.

**Played by v8.** The same comparison with v8 playing every game: 2,500 real evaluations each
(80,000 games, about 2 hours a search at 11 games a second), the seed-1 field; the assisted search
starts from `surrogate_gnn_120k_v8.pt` and fine-tunes every 250 evaluations. Mutations now keep at
least one class card. Head to head is each archive's top 5 per class (by v8's replay) against
another's, 8 games a pair with v8, same class then any class:

| Search (v8) | Elites | Coverage | Mean elite (replayed) | Best |
|---|---|---|---|---|
| Plain | 267 | 46% | +8.75 (+7.09) | +21.59 |
| Surrogate-assisted | 487 | 84% | +16.06 (+14.54) | +26.62 |

| Head to head (v8) | Same class | Any class |
|---|---|---|
| Assisted against plain | 65.8% | 67.2% |
| Assisted against the heuristic's 30k search, ranked by v8 | 65.8% | 60.0% |
| Plain against the heuristic's 30k search, ranked by v8 | 48.3% | 42.2% |
| Assisted against the heuristic's assisted search, ranked by v8 | 58.2% | 57.9% |

Top-5 replayed fitness per class, assisted (v8): Ember 23.5, Bog 25.6, Moss 18.3, Meadow 20.7, Glow
23.8, Frost 22.4; plain (v8): 14.6, 16.9, 9.9, 15.7, 17.2, 17.3.

- **The surrogate helps as much with v8:** its elites beat the plain search's two games in three,
  and coverage nearly doubles. Predicted and real fitness of its picks correlate at r 0.63 by
  1,000 evaluations and 0.78 by 2,000, with the means within 0.7 points.
- **A small v8 search with the surrogate beats a big heuristic one:** 80,000 v8 games found decks
  that beat the heuristic's 30,000-evaluation search's elites (960,000 games) 60–66% of the time,
  where a plain v8 search of the same size loses to them.
- **Searching with the model is worth it:** the v8-played assisted search's elites beat the
  heuristic-played assisted search's 58%, though v8 rates the two archives' top decks about the
  same against random decks. The heuristic's search finds decks that beat random decks; v8's
  finds ones that also hold up against strong decks under v8's play. (v8 replayed the heuristic's
  assisted elites at +15.5 against the heuristic's +21.5, rank correlation 0.47.)
- Cost: screening and fine-tuning took about 2 of the 124 minutes; the games are everything.

Archives `data/elites/v8_{assist,plain}.json` (+ `.rescored.json`, `.history.json`),
`assist_gnn.v8.json`; logs `data/v8_*.log`, `data/assist_gnn_v8_rescore.log`.

### Prices from the metagame with v8 searching too (2026-11-22, `set_1000_cjp`)

The first loop with the model in every step: v8 plays the table and the best-response searches,
which the surrogate screens (`scripts.price_loop data/elites/v8_assist.json --top 6 --agent
models/tcgnet_v8.pt --surrogate models/surrogate_gnn_120k_v8.pt --population 36 --games 20
--search-budget 1500 --rounds 4`; about 105 minutes a round, 5.8 hours in all). It starts from the
heuristic loop's prices and the top 6 per class of the v8 assisted search above. Rows are each
round's table after its best responses join; class means are each class's mean against the other
five.

| Round | Effective decks | Effective classes | Mix | Best deck vs field | Class means | Moss | Meadow |
|---|---|---|---|---|---|---|---|
| start | 4.5 | 2.2 | Ember 63%, Bog 34% | 73.5% | 31.1–67.3% | 31.1% | 32.7% |
| 1 | 6.5 | 2.7 | Bog 45%, Ember 42% | 72.4% | 31.3–65.5% | 31.3% | 34.0% |
| 2 | 1.4 | 1.3 | Bog 92% | 77.7% | 37.5–61.8% | 37.5% | 39.4% |
| 3 | 3.5 | 2.4 | Glow 65%, Frost 26% | 76.0% | 39.5–62.7% | 39.5% | 48.3% |
| 4 | 5.4 | 4.2 | Frost 41%, Bog 29% | 71.8% | 43.6–55.8% | 49.9% | 43.6% |
| final table | 5.3 | 4.2 | Frost 40%, Bog 31% | 69.6% | 43.5–58.3% | 47.9% | 43.5% |

Price changes from the heuristic loop's: action deal_damage 3.50 → 4.03 → 4.83 → 4.14, action
draw 2.29 → 2.70, unit discard 5.20 → 5.73, unit damage_hero 1.12 → 1.22; cheaper: static
discount 0.55 → 0.35, gain_crystal 1.35 → 1.01, heal_hero 0.72 → 0.50, lord 0.63 → 0.54, action
buff 0.69 → 0.58. Round 4 moved three groups and repriced one card: the steps are inside the dead
band.

- **The spread halves:** 36 points at the start (Moss and Meadow at 31–33%) to 15 at the end,
  and the mix goes from two classes to four. Unlike the v7c_best loop, where Moss stayed at 33–39%
  with the heuristic searching, Moss and Meadow climb 12–17 points once v8 finds their decks too.
- **It isn't settled:** the mix's top class changes every round (Ember, Bog, Glow, Frost), and
  every round some class's best response still beats the mix by 9–15 points. Removal rose two
  rounds and fell back one, so v8's loop wants it dearer than the heuristic's but not at the
  v7c_best loop's 8.96.
- **The surrogate learns the field after one round:** its first-round picks scored −10.8 against
  the mix where it predicted −2.5 (r 0.31). From round 2, after fine-tuning on the run's games,
  its means are within 1.2 points and r is 0.69–0.74 for its picks and 0.77–0.83 for plain
  mutations. Screening and fine-tuning took about 55 s of each 105-minute round.
- Not yet checked: whether a fresh search on these prices finds a deck the loop missed, as it did
  for the heuristic loop.

Rounds, the repriced set and the fine-tuned surrogate: `data/price_loop/set_1000_cjp_v8/`; log
`data/price_loop_v8.log`.

**Four more rounds** (`--resume data/price_loop/set_1000_cjp_v8 --surrogate
data/price_loop/set_1000_cjp_v8/surrogate.pt`, the same settings; about 95 minutes a round):

| Round | Effective decks | Effective classes | Mix | Best deck vs field | Class means |
|---|---|---|---|---|---|
| 5 | 8.1 | 4.3 | Frost 33%, Glow 27%, Bog 19%, Ember 18% | 68.1% | 43.7–57.5% |
| 6 | 6.2 | 3.7 | Glow 36%, Ember 30%, Bog 27% | 65.5% | 46.3–57.2% |
| 7 | 7.9 | 4.0 | Glow 37%, Ember 30%, Bog 21%, Meadow 10% | 66.8% | 44.0–60.0% |
| 8 | 1.4 | 1.3 | Bog 92% | 77.7% | 43.0–57.3% |
| final table | 1.4 | 1.4 | Bog 92%, Ember 8% | 75.0% | 41.3–58.3% |

Final class means: Bog 58.3%, Frost 50.7%, Ember 50.0%, Moss 50.0%, Meadow 49.6%, Glow 41.3%.
Prices that moved, from round 4's: action deal_damage 4.14 → 4.72 → 5.63 → 4.61, unit discard
5.73 → 6.97 (every round), action draw 2.70 → 2.92, unit draw 1.53 → 1.81; cheaper: unit
deal_damage 3.81 → 3.15, gain_crystal 1.01 → 0.77, heal_hero 0.50 → 0.31, lord 0.54 → 0.47,
discount 0.35 → 0.28.

- **The class spread stops shrinking:** 11–16 points every round, and four of the six classes
  end within a point of 50%. The classes are close; one deck isn't.
- **One Bog deck keeps coming back:** in round 8 Bog's best response beat the mix by 15 points
  and took 92% of it, as in round 2. Its slots are keyword units (43%) and action removal (23%),
  the same shape as the deck v8 found on `set_1000_cjp` before any of this loop. Removal's price
  oscillates around 4.6 instead of rising to stop it, because the signal is a correlation across
  every deck and removal is in most of them: a group price can't single out one deck. That's the
  case for per-card fixes (plan 3C).
- **Discard climbs every round** (3.44 in the heuristic loop, 6.97 now) without its cards
  entering the mix: a small group the correlation keeps blaming. Worth a floor or a check that a
  group still appears in the decks before it's raised.
- **The surrogate starts accurate when it keeps its fine-tuning:** r 0.79–0.84 for its picks and
  0.86–0.89 for plain mutations from round 5, means within about 1 point.

Rounds, final table and set: `data/price_loop/set_1000_cjp_v8b/`; log `data/price_loop_v8b.log`.

### The price loop with per-card fixes (2026-11-24, `set_1000_cjpt`)

The loop on the fresh v8 search's elites (`data/elites/set_1000_cjpt.tcgnet_v8.json`, plain
neutrals taxed, no neutral drift), with the discard guard (`min_usage` 0.5) and per-card fixes
(`src/deck_search/card_fixes.py`: after the group step, the deck that beats the population by
more than 60% has each card nerfed by a mana's worth in turn, on the same deals against each
class's top 2 decks; the 2 cards it leans on most are nerfed). Settings as the v8 loop (top 6,
36 decks, 20 games, search budget 1,500, v8 plays and searches, the v8b loop's surrogate); 4
rounds, about 105 minutes each.

| Round | Effective decks | Effective classes | Mix | Best deck vs field | Class means | Fixed |
|---|---|---|---|---|---|---|
| 1 | 1.0 | 1.0 | Bog 99% | 91.4% | 37.7–63.8% | Turkey-tail Baker 1→2 mana, Mire Letters 2→3 |
| 2 | 5.4 | 3.4 | Bog 52%, Moss 20%, Glow 19% | 81.4% | 38.4–57.1% | Lantern Volley 1→2, Mire Letters 3→4 |
| 3 | 5.4 | 3.5 | Moss 42%, Ember 35% | 69.9% | 39.0–58.0% | Cinder Spore Burst 2→3, Inkcap Miner 4/9→3/8 |
| 4 | 5.8 | 3.3 | Glow 49%, Moss 33% | 69.6% | 44.5–53.8% | Porcini Chef 4/3→3/2, Waxcap Lamplighter 2/2→1/1 |
| final table | 8.1 | 4.8 | Glow 29%, Frost 28%, Bog 19%, Meadow 16% | 66.1% | 44.6–53.2% | |

Final class means (each class's decks, mean against the table): Ember 53.1%, Glow 53.2%, Moss
52.3%, Frost 51.7%, Meadow 47.0%, Bog 44.6%. Each class's best deck: 51.3% (Meadow) to 66.1%
(Glow).

- **The fixes hit the dominant deck where groups couldn't.** The Bog deck that took the v8b loop's
  mix (91.4% against the population) leaned on cheap class cards: its two fixes in round 1 were
  worth 9.9 points against its field, and the next round it scored 81.4%, then left the top.
  Each round's fixes landed on that round's dominant deck (Bog twice, then Ember, then Moss).
- **Against the v8b loop:** after 4 rounds here, 4.8 effective classes and the best deck at
  66.1%; after 8 rounds there, 1.4 classes and 75.0% (on the untaxed set, with the drifted
  elites, so the start differs too). The spread of class means is 9 points (11–16 there).
- **Not at the target yet:** the best deck is still above 60%, and two fixes a round can't get a
  90% deck there in one round. The class at the bottom moves (Meadow at 37.7% in round 1, Bog at
  44.6% at the end, after three fixes to its cards).
- **No Charge neutral was among any deck's top 5 carriers;** the neutral tax may have been enough
  for them. The carriers were cheap class actions (removal, draw) and efficient class units.
- **The discard guard held:** unit discard stayed at 6.97 all four rounds. Action removal still
  moves both ways (4.61 → 4.25 → 4.81).
- **Elites are 31% neutral** in the final table (26% weighted by the mix), against 43% in the
  v8b loop's.

Rounds, final table and set (`notes["card_fixes"]`): `data/price_loop/set_1000_cjpt_v8/`; log
`PythonServer/data/price_loop_cjpt_v8.log`.

**One more round** (`--resume data/price_loop/set_1000_cjpt_v8`, that loop's surrogate, the same
settings; the population is the final mix's 36 decks plus new best responses):

| Round | Effective decks | Effective classes | Mix | Best deck vs field | Class means | Fixed |
|---|---|---|---|---|---|---|
| 5 | 8.6 | 4.7 | Frost 32%, Bog 24%, Glow 19%, Ember 17%, Moss 8% | 64.3% (Glow) | 45.0–53.9% | Puffball Chef 2→3 mana |
| final table | 10.6 | 4.2 | Frost 38%, Ember 24%, Bog 24%, Moss 9%, Glow 6% | 61.5% (Ember) | 46.6–52.9% | |

Final class means: Frost 52.9%, Ember 52.8%, Bog 51.8%, Moss 50.9%, Meadow 46.7%, Glow 46.6%.
Each class's best deck: Meadow 50.0%, Moss 54.6%, Glow 56.0%, Frost 60.6%, Bog 60.8%, Ember 61.5%.

- **Near the target:** the best deck is 61.5%, and three classes' best decks sit at 60.6–61.5%:
  no one deck stands out any more. One fix was enough this round (Puffball Chef carried the Glow
  deck 5.2 points, which put its expected win rate under 60%), and Glow fell from the top of the
  mix to 6%.
- **Meadow is left out:** its best deck is 50.0% and it has no share of the mix, as at the end
  of the four rounds (16% there, 0% here). Its class pool is the thinnest (7 strong class cards
  against Bog's 37); prices alone may not fix it.
- **Discard got cheaper** (6.97 → 5.71): the guard stops it rising while the mix doesn't play it,
  but still lets it fall.

Rounds, final table and set: `data/price_loop/set_1000_cjpt_v8b/`; log
`PythonServer/data/price_loop_cjpt_v8b.log`.

### The clean re-run (2026-11-26, `set_1000_cr`)

Everything again on today's generator, for blog part 2: a new set (`generate_card_set(1000, seed=0,
classes=True)`: per-effect pricing, no lopsided choose-ones, no lone summons, the neutral tax),
repriced to the last loop's group scales (172 cards moved). v8 needs no retraining: 74.5% against
the heuristic on it (78.5% on `heldout_200_cjpt`, 400 games each). A fresh per-class v8 search
(2,500 decks, surrogate-assisted, 80,000 games in 2 hours): 500 elites, 87% coverage. Then 5
rounds of the price loop with the settled `qre`, per-card fixes and the same settings as the
`cjpt` loop (about 9 hours).

| Round | Effective decks | Effective classes | Mix | Best deck vs field | Class means | Fixed |
|---|---|---|---|---|---|---|
| start | | | Ember 100% | | | |
| 1 | 4.8 | 1.3 | Ember 95% | 77.0% | 30.3–72.9% | Lion's-mane Lamplighter 1→2 mana, Bonfire Pelting 2→3 |
| 2 | 4.9 | 3.6 | Moss 43%, Ember 34%, Meadow 15% | 77.7% | 42.5–61.1% | Smoulder Sprouting 2→3, Smoulder Ambush 2→3 |
| 3 | 4.8 | 2.7 | Moss 60%, Frost 28%, Ember 10% | 71.7% | 44.1–55.7% | Fern Pelting 3→4, Lichen Feeding 1→2 |
| 4 | 4.4 | 2.9 | Moss 50%, Glow 39% | 74.9% | 45.3–55.8% | Starlit Nurture 1→2, Firefly Growth 2→3 |
| 5 | 12.5 | 4.6 | Glow 41%, Frost 22%, Moss 13%, Ember 13% | 63.6% | 46.8–53.0% | Cinder Thump 3→4 |
| final table | 12.4 | 4.0 | Bog 37%, Moss 26%, Frost 19%, Glow 16% | 62.1% (Glow) | 38.4–56.9% | |

Final class means: Bog 56.9%, Moss 52.9%, Frost 52.8%, Glow 51.3%, Ember 47.7%, Meadow 38.4%.
Each class's best deck: Meadow 44.6%, Ember 54.4%, Frost 58.9%, Moss 59.9%, Bog 61.1%, Glow 62.1%.

- **The same story as the `cjpt` loop:** one class takes the starting mix (Ember here, Bog
  there), per-card fixes knock each round's leading deck down, and after five rounds the best
  deck is 62.1% (61.5% there) with no single deck standing out. 9 cards fixed; 165 cards differ
  from the starting set.
- **Round 2's deck held on:** the Ember deck's round-1 fixes were worth 6.0 points, but it scored
  77.7% in round 2: six new best responses joined the table and group prices moved. Two other
  cards carried it then, and it left the top in round 3.
- **Damage actions got dearer twice by the most a round allows** (4.81 → 5.87 → 7.01); unit damage
  got cheaper three rounds running (3.16 → 2.11); crystal units rose four rounds (0.95 → 1.65) until
  the min-usage guard held them in round 5.
- **Meadow is still left out**, and further than before (best deck 44.6%, class mean 38.4%):
  prices alone don't fix a thin class.
- **Settled equilibrium:** the final table's Nash equilibrium has 6.2 effective decks (7 at 1% or
  more); the smoothed one 12.3. Replaying every pair moves the Nash mix 51% of its weight, the
  smoothed 33%.
- **The play-style measures separate classes less here:** averaged over each class's elites, only
  growth (Moss) is topped by a class that owns the style (3 of 6 on the `cjpt` search, 4 of 6 on
  its strongest quarter; 1 of 6 here either way). The search fills the whole ring for every class
  on purpose, so class averages say little; the measures themselves are unchanged.
- **Elites are 31% neutral** (31% weighted by the mix).

**Measured afterwards (2026-12-01), for the blog's review:**

- **The best response against the mix it answered** (each round's smoothed mix of the table before its best
  responses, on that round's prices; the best of the six new decks): 51.5%, 74.6%, 61.0%, 58.9%, 52.7% in rounds
  1 to 5. The gap doesn't close steadily: prices move between rounds, so the game changes under the search.
- **Exploitability within the table** (`metagame.exploitability`: the best table deck against the mix, less 50%)
  is small every round, 1.1–2.4 points (final table 1.7): the smoothed mix is close to the table's equilibrium.
  It says nothing about decks outside the table; the best responses above do.
- **"Best deck vs field" is the number the per-card fixes target** (`table.mean(1).max()`, the best deck's mean
  against the table, and the fixes nerf the deck above 60% on it), and the table changes every round.
- **`set_1000_cr` isn't unseen by v8:** it was generated with the same seed as v8's training set
  (`set_1000_cjp`, seed 0), so 286 of its 768 ability cards (37%) have the same type, ability and keywords as a
  training card, and 185 name-subtitle pairs are shared. v8's clean held-out number is 78.5% on
  `heldout_200_cjpt`; its 74.5% on `set_1000_cr` is on partly familiar cards.

Set: `cardsets/set_1000_cr.json`. Search: `data/elites/set_1000_cr.tcgnet_v8.json`. Rounds, final
table and set: `data/price_loop/set_1000_cr_v8/`; log `PythonServer/data/price_loop_cr_v8.log`.
The server's decks: `data/elites/set_1000_cr_v8.json` and
`data/metagame/set_1000_cr_v8.tcgnet_v8.json`. The part 2 explainers and the card explorer read
this run.

### How the metagame plays (2026-12-01, `set_1000_cr`)

Each of the clean re-run's 36 final-table decks played 32 games (v8, both seats) against 16 decks drawn from the
table's equilibrium mix, on the final prices (`Blog/metagame_styles.py`; games in
`data/metagame/set_1000_cr_v8.styles.json`, about 2 minutes).

- **The opponents move every deck:** the table's mean Fortress measure is 12.6 (random decks against random decks:
  5.65) and Control 3.0 (1.78). On the search's reference the whole metagame sits around Fortress–Control, so the
  ring is centred on the table's own decks instead.
- **Centred, and weighted by the mix:** Bog (37% of the mix) leans between control and spells, Glow (16%) between
  aggro and swarm, Ember (1%) to spells: their own arcs. Moss (26%) leans to control and Frost (19%) between control
  and spells, both away from fortress. Meadow isn't in the mix.
- **Against random decks it was different:** each class's strongest tenth in the search put Moss at swarm and the
  other five in their own arcs (`Blog/playstyles_explainer.py`). The metagame pulls Moss and Frost towards control.

### Jobs in class decks: the same drift (2026-11-24, `set_1000_cjpt`)

Home jobs shape the set but don't hold decks together. In the loop's final set, 64–81% of each
class's units are on its two home jobs (Ember 81%, Glow 65%, Bog 64%); neutral units spread
evenly over all six. 211 of 704 class cards (30%) name a job, 131 of them only home jobs.

| Decks | Units on home jobs | Jobs per deck |
|---|---|---|
| Random class decks (`random_deck`, 70% focus) | 77% | 5.0 |
| The v8 search's elites (2,500 decks) | 59% (best 10%: 56%) | 5.6 |
| The loop's final table | 54% (weighted by the mix: 50%) | 5.4 |

- **Drift:** a mutation swaps in any card of the class pool or the neutrals, whatever its job;
  with 35% neutrals that settles at about 57% home jobs, where the elites are.
- **No pull back:** the share of home jobs correlates −0.22 with fitness. Building around jobs
  doesn't pay yet: the payoffs aren't strong or common enough to beat the best-value cards.
  Left for part 3 (roadmap): mutations weighted by focus jobs, and more job payoffs.

### The smoothed equilibrium didn't settle (2026-11-25)

`metagame.qre` damped its fixed-point iteration with a fixed step (0.2). At the loop's temperature
(0.02) that cycles instead of settling: on the last loop's final table its mix was 0.75 (L1) from
its own softmax response, and random zero-sum tables of 36 decks cycle every time (1.2–1.6). The
step now halves whenever the iteration stops closing in (it settles exactly). Every price loop so
far priced against an unsettled mix, so its effective-decks and effective-classes numbers are a
little off: the last loop's final table is 11.5 effective decks and 4.3 effective classes
settled, against the 10.6 and 4.2 recorded above. The best deck against the field (61.5%) doesn't
depend on the mix. Found by the part 2 Nash explainer (`Blog/nash_explainer.py`).

### Choose one, priced by its first option (2026-11-25, `set_1000_cjpt`)

A choose one was priced in its first option's group, at that group's scale, so the order of the
options set the price. In the loop's final set, 72 of 88 choose-ones have options in different
groups. Four "draw, or summon" actions hit the 10-mana cap (Ember Gossip, Starlit Scouting, Glow
Insight; Bonfire Scouting at 9): the summon option's value at the draw scale (4.15 against
0.63). Priced per option (`costing.options`), each is about 2 mana. Bonfire Gathering ("summon a
2/1, or draw 3 cards") went the other way, 1 mana for a draw-3 option worth 5 points.

- **Dead cards survive deck search:** Ember Gossip is in one of the table's 36 decks, the one
  the server offers as Ember's best. Against the 12 most-played decks (22 games, v8), it was drawn
  in 18 and played in none. One unplayable card in 30 costs less than the noise, and per-card
  fixes only nerf.
- **Most choices weren't choices:** priced per option, the median choose-one's cheaper option is
  worth 0.24 of the other (quartiles 0.10 and 0.50); 59 of 88 fall under half. The new quality
  test rejects them: a newly generated set of 1,000 has 36 choose-ones, none lopsided.

### The learned cost model (2026-11-23, `set_1000_cjp`)

A value per card from a GNN over the card alone (its node and its ability nodes, no deck
context), trained so that P(deck A beats deck B) = σ(Σ values of A − Σ values of B) on the deck
surrogate's matchup data (`src/cards/cost_model.py`, `scripts.cost_model`). Values are read in
stat points: one point is the mean value of +1 power and +1 health on that card; a card's surplus
is its value minus the set's mean, in points (0 is the average card, not a vanilla one). To tell
stats from abilities, it also trains on **jittered** copies of the set: half the cards nudged
(a unit's stats ±1 or ±2, otherwise cost ±1, recorded in `notes["jitter"]`), the same deck
pairs replayed on them.

| Model | Trained on | Held-out pairs explained | +1 power / health / cost (points) | Vanilla fair line | Group surplus vs the loop's moves |
|---|---|---|---|---|---|
| heuristic | `set_1000_cjp` (heuristic, 2 datasets) | 89% (validation), 60% `heldout_200_cjp` | poorly identified | 1.90 × cost (costs 2–3 only) | −0.51 (heuristic loop) |
| v8, fine-tuned | + v8's games, no jitter | 83% | 1.17 / 0.83 / −1.40 | breaks (1.56 × cost + 11.2) | +0.25 (v8 loop) |
| heuristic + jitter | + j1–j3 (20,000 pairs each, heuristic) | 90% j4, 61% `heldout_200_cjp` | 1.17 / 0.83 / −2.13 | 2.64 × cost − 1.1 | |
| **v8 + jitter** (`models/cost_v8_j.pt`) | from the above; v8's games + j1 (4,000 pairs, v8) | 88% j2 (v8) | 1.03 / 0.97 / −1.74 | **2.09 × cost + 1.5** | **+0.38** (v8 loop) |

"Explained" is the share of the always-50% Brier score above the noise floor that the model removes,
as for the surrogate. Fair stats per cost for the v8 model: 3.9, 5.7, 7.8, 9.7, 11.7, 13.8, 15.9,
18.1, 20.6, 22.6 (costs 1–10), against the generator's 3, 5, 7, … 21.

- **Without jitter the stats aren't identified.** In the cjp set a card's stats follow from its
  cost, so the model can put their value anywhere; a stat point was worth 0.009 logits for v8 and
  the fair line broke. With jitter it's 0.030–0.039, and the fair line comes back.
- **It rediscovers the vanilla rule.** v8 + jitter: 2.09 × cost + 1.5 against the generator's
  2 × cost + 1, and one mana worth 1.74 points (rule: 2). The heuristic agent's line is steeper
  (2.64): a scripted player gets less from expensive units. Stats are worth less as cost rises
  (power 1.54 points at cost 1, 0.35 at 10): a big unit's extra power often has nothing to hit.
- **It finds the mis-costed cards.** On a jittered set's nudged cards, the value change against
  the rule's change (power + health − 2 × cost): heuristic on j4 (455 cards) correlation 0.94,
  sign right 100%, slope 1.05 for stats and 1.00 for cost, means −1.97 / −1.11 / +0.99 / +2.08
  points for nudges of −2 / −1 / +1 / +2. v8 on j2 (491 cards; j2's v8 games are held out, its
  heuristic games weren't) correlation 0.94, sign 100%, slope 0.92, means −1.81 / −1.14 / +1.01 /
  +1.80. The model never sees which cards were nudged or the rule.
- **Cards and groups (v8 + jitter).** Above the average card: cheap removal (1–2 mana deal_damage
  actions, +6 to +9 points), summon-on-play units (Puffball Baker +7.4). Below: 8-mana "choose
  one" draw actions, Moss Fortifying (−7.6), on-attack units with weak effects. Groups: action
  deal_damage +2.75, unit defeat +2.52, action draw +2.28, action summon +1.21; vanilla −0.03;
  heal_hero −2.62, freeze −2.26, damage_hero −2.11, unit discard −1.77.
- **Against the v8 loop: it agrees on direction, not on discard.** Correlation +0.38 over the 19
  groups the loop moved: both raise removal and action draw, both cut heal_hero, grant_keyword and
  lords. The loop raised unit discard every round (5.20 → 6.97) while the model puts it at −1.77;
  Enoki Scholar (Elusive; whenever you play an action, the opponent discards 2 at random) is −5.2
  on the set before the loop (which then cut its health), and Puffball Chef −1.3. The model averages over the
  matchup data's decks, so a payoff that needs many actions in the deck is valued at what a
  typical deck gets from it: exactly the deck context it leaves to the loop. Playtesting found it
  strong in the right deck.

Data: jittered sets and their games in `data/cost_model/`; logs `data/cost_heuristic*.log`,
`data/cost_v8*.log`, `data/cost_jitter_*.log`; the v8 report `data/cost_model/report_v8_j.json`.

### Neutral cards in class decks: drift, Charge and thin classes (2026-11-23)

Elite decks are often over 40% neutral (the set is 30%). In the heuristic search on
`set_1000_cjp` (30,000 decks), each class's neutral share against fitness:

| Class | First 1,000 decks | All | Best 5% | Correlation with fitness |
|---|---|---|---|---|
| Ember | 37% | 46% | 47% | +0.09 |
| Bog | 38% | 52% | 51% | +0.17 |
| Moss | 36% | 37% | 34% | −0.10 |
| Meadow | 35% | 48% | 40% | −0.50 |
| Glow | 39% | 44% | 41% | −0.25 |
| Frost | 35% | 40% | 40% | +0.01 |

- **Mostly drift.** A mutation drew each new card from the class's pool or the neutrals at even
  odds, so without selection a deck ends at 50% neutral. The best decks are no more neutral than
  the average one, and for Meadow and Glow neutrals cost fitness. Fixed: class decks now draw
  neutrals with `NEUTRAL_PICK` (35%, the share random class decks start with).
- **Some neutrals are strong anywhere.** In the v8 loop's final table (36 decks, 43% neutral on
  average, the winning Bog deck 43%), Oyster Scholar (4 mana 7/1 Charge) and Portobello Baker
  (4 mana 6/2 Charge) are each in 16 decks; big Charge units fill most of the rest, 1 to 5 points
  above the average card by the cost model. Plain neutrals now pay the neutral tax too
  (`set_1000_cjpt`).
- **Thin classes lean on neutrals.** Class cards more than 2 points above the average card (cost
  model, v8 set): Ember 35, Bog 37, Glow 20, Frost 19, Moss 11, Meadow 7. A generator question,
  not a price one.
- **After both fixes.** The same v8 search (2,500 decks, surrogate-assisted, seed 1) on
  `set_1000_cjpt` with `NEUTRAL_PICK`, against the earlier run on `set_1000_cjp`
  (`v8_assist.json`). Each class's elites, neutral share (share of elites over 50% neutral):

  | Class | Before | After |
  |---|---|---|
  | Ember | 50% (35%) | 40% (1%) |
  | Bog | 56% (75%) | 33% (0%) |
  | Moss | 41% (11%) | 29% (0%) |
  | Meadow | 52% (52%) | 34% (2%) |
  | Glow | 43% (11%) | 36% (0%) |
  | Frost | 39% (4%) | 30% (0%) |
  | All | 47% | 34% |

  The best 10% of each class are no more neutral than the rest (28–38%). Coverage 86% (84.5%
  before), mean elite +14.6 (+16.1; the sets differ, so not comparable). 7,640 s.

### How deck search scores and places decks: three checks (2026-12-02)

Before changing deck search (roadmap, "One search, not two"): do the style measures fit on the ring,
is hero-health difference a good fitness, and can the deck surrogate already score a card's
synergy?

**The six style measures don't fit on the ring.** Each measure standardised over a search's decks;
the participation ratio of their correlation matrix counts the independent dimensions, and "the
ring keeps" is the share of their variance recovered from the ring's point (least squares):

| History | Decks | Dimensions (of 6) | Largest component | The ring keeps |
|---|---|---|---|---|
| v8 search, `set_1000_cr` | 2,500 | 4.8 | 32% | 30% |
| Heuristic search, `set_1000_cjp` | 30,000 | 4.9 | 31% | 46% |

- **About five independent dimensions.** No two measures correlate beyond ±0.32 in the v8 search
  (aggro and control −0.51 in the heuristic's). On the ring, opposite styles cancel: a deck high in
  both aggro and fortress sits near the centre.
- **Aggro goes with winning:** its correlation with fitness is +0.75 (v8; heuristic +0.57), and
  control's +0.49 (v8). A deck that wins deals more of its damage to the hero, so the measure is
  partly quality. `aggro` and `hero_share` are the same formula.

**Fitness: health difference against win rate and the value head.** Decks played 32 games each, two
against each of 16 random decks (a fresh field, seed 7), on `set_1000_cr`. Each half of the field's
games (16) predicts the other half's win rate; rank correlation, the mean of both directions:

| Score from 16 games | Heuristic, 300 decks of the v8 search's history | v8, 60 of its elites |
|---|---|---|
| Win rate | 0.58 | 0.59 |
| Hero-health difference (the fitness now) | **0.62** | **0.64** |
| Health difference clipped to ±5 | 0.59 | 0.60 |
| Win rate + α × health difference / 30, α 0.5–4 | 0.61–0.62 | 0.62–0.64 |
| The value head's estimate at each turn's start, averaged | | 0.46 |
| The TD(λ) return from the first turn, λ 0.9 / 0.7 | | 0.51 / 0.19 |

- **Health difference stays.** It counts blowouts more (wins average +21.7 / +25.4 health, losses
  −16.0 / −17.9, heuristic / v8), but at 32 games it predicts a deck's win rate on unseen opponents
  better than its own win rate does. It ranks decks nearly as win rate does: rank r 0.95 / 0.94,
  0.77 / 0.84 within the strongest third.
- **The value head's average is repeatable but measures something else.** Its two halves agree more
  (r 0.74, win rate's 0.59), yet it predicts wins worse. The head never sees a deck list, so the
  first turn's value says little about the deck (mean 0.42, sd 0.14, for decks that won 69%). Later
  it's calibrated: mid-game values of 0–0.2, 0.2–0.4, 0.4–0.6, 0.6–0.8 and 0.8–1 won 13%, 36%, 48%,
  72% and 86%. A search on its average would find decks the head overrates. Worth re-checking once
  the agent sees deck lists or has trained on elite decks.

**Can the deck surrogate score a card's synergy?** `surrogate_gnn_120k_v8.pt` on its own set,
`set_1000_cjp`: each class card swapped into 48 random decks of its class (a neutral into 8 of
each class) in place of one card, against the same swap with a plain neutral (Lion's-mane
Lamplighter, 3 mana 4/3); the profile head's predicted fitness difference. Its mean is the card's
value; its spread over the decks, how much that value depends on the deck:

| Cards | Count | Mean value | Spread (sd) |
|---|---|---|---|
| Class, names a job | 211 | +0.25 | 0.20 |
| Class, scales with a count | 79 | +0.47 | 0.36 |
| Class, other ability | 414 | +0.55 | 0.26 |
| Neutral, vanilla or keywords | 207 | −0.01 | 0.24 |
| Neutral, ability | 89 | −0.20 | 0.28 |

- **Values agree with the cost model** (v8 + jitter): r 0.61 with its surplus.
- **The spread doesn't single out payoffs.** Plain neutrals vary as much as ability cards, and job
  payoffs least: Waxcap Baker (+1 power while attacking for each of your Bakers, up to +3) is among
  the least deck-dependent cards (0.07). Count scalers vary most. So the surrogate isn't a synergy
  measure as it stands (or random class decks don't vary their job counts enough to show one).

Scripts and games: `PythonServer/data/checks_2026-12-02/` (`measures_pca.py`, `fitness_signals.py` and
`analyse.py`, `synergy_probe.py`).

### One search, not two: a first check (2026-12-02, heuristic, `set_1000_cr`)

The price loop from round 0 (`scripts.price_loop --cards`): a per-class search against random decks
(3,000 evaluations) gives the first table each class's best decks of 6 regions; then two rounds,
each search on the CVT map (200 centroids per class over the six measures, centred on the table's
decks against the mix) adding up to 3 decks a class from regions within 2 points of its best. The
heuristic plays everything, with the default settings; about 14 minutes. A check that it runs,
not a comparison with part 2's v8 run.

| | Decks | Effective decks | Effective classes | Top class | Best deck vs table |
|---|---|---|---|---|---|
| Round 1 | 50 | 5.2 | 2.0 | 80% (Glow) | 73.5% |
| Round 2 | 62 | 4.7 | 2.1 | 72% (Ember) | 70.0% |
| Final table | 62 | 7.8 | 2.7 | 66% | 69.6% |

- **Classes have several near-best regions:** 14 extra region decks joined the tables, and against
  the mix 1–6 regions per class were within 2 points of its best.
- **Bog is the thin class here, not Meadow:** best +9.8 against random decks in round 0 (the others
  +15 to +20; one region near its best), and its best responses lose to the mix (−3.5) in both
  rounds. In part 2's v8 run Bog led the final mix and Meadow was left out: the heuristic and v8
  disagree about these classes.
- **The map is sparse:** 426 of 1,200 cells (36%) after 3,000 evaluations; the table's decks set the
  centre, so many centroids sit where few decks of a class go.

Run: `data/price_loop/set_1000_cr_loop_check/` (each round's map in `round_NN.map.json`); log
`PythonServer/data/price_loop_cr_loop_check.log`.

### One search, not two: the full v8 run (2026-12-03, `set_1000_cr`)

The same loop with v8 playing everything, set against part 2's v8 run: round 0 a per-class search
against random decks (2,500 evaluations), then 5 rounds (1,500 evaluations each), CVT map of 200
centroids per class, up to 3 region decks a class, surrogate-assisted, 20 games a pairing,
population 36, 8 workers. About 12 hours.

| Round | Effective decks | Effective classes | Mix | Best deck vs field | Class means | Fixed |
|---|---|---|---|---|---|---|
| 1 | 4.4 | 1.3 | Ember 94% | 81.6% | 39.1–71.1% | Ember Insight 3→4 mana, Smoulder Insight 2→3 |
| 2 | 11.1 | 4.2 | Ember 33%, Bog 24%, Meadow 22%, Glow 19% | 66.3% | 44.4–57.2% | Bog Ambush 3→4, Lion's-mane Baker 3/6→2/5 |
| 3 | 7.2 | 3.5 | Ember 44%, Glow 35%, Bog 15% | 68.6% | 41.5–55.6% | Morel Postman 2→3, Smoulder Ambush 2→3 |
| 4 | 10.4 | 4.3 | Ember 32%, Glow 32%, Meadow 18%, Bog 14% | 67.3% | 43.4–55.7% | Clover Mulching 1→2, Clover Colony 2→3 |
| 5 | 14.0 | 3.7 | Glow 52%, Ember 22%, Meadow 16%, Moss 7% | 66.3% | 46.1–60.7% | Portobello Chef 4/2→3/1, Oyster Baker 3/3→2/2 |
| final table | 12.7 | 4.0 | Glow 39%, Ember 30%, Bog 17%, Frost 10% | 63.9% | 36.3–58.4% | |

Final class means: Frost 58.4%, Bog 54.8%, Ember 52.0%, Glow 49.6%, Moss 48.9%, Meadow 36.3%.
Part 2's run ended at 12.4 effective decks, 4.0 effective classes and a 62.1% best deck.

- **About the same end point as part 2, from one search instead of two:** 12.7 effective decks and
  4.0 effective classes (12.4 and 4.0 there), best deck 63.9% (62.1%). It gets there faster: round 2
  already had 4.2 effective classes and a 66.3% best deck, where part 2's run was at 3.6 and 77.7%.
  10 cards fixed; 197 cards differ from the starting set (165 there).
- **More than one deck per class from the map:** each round added 3–6 region decks beside the
  classes' best, and against the mix 1–5 regions per class came within 2 points of its best.
- **Meadow is still left out** (class mean 36.3%, 0.2% of the final mix), as in part 2 (38.4%), and
  the heuristic check left out Bog instead. Meadow did lead round 4 on two cheap Clover cards; one
  mana each on them dropped it out of the mix. Moss was the weak class for most rounds (best
  responses −2.1 to +1.3 against the mix in rounds 1–3) and recovered to 48.9% by the end.
- **Some group prices haven't settled:** draw actions went 4.15 → 4.64 → 4.09 → 4.81 → 5.23 → 5.72
  and damage actions 4.81 → 5.87 → 6.37 → 5.81. Five rounds swing rather than converge for these
  groups: a smaller step in later rounds would show whether they have a fixed point.

Run: `data/price_loop/set_1000_cr_v8_loop/` (`final.json`, each round's table and map, the
repriced set); log `PythonServer/data/price_loop_cr_v8_loop.log`.

### The second grammar batch, first half: a heuristic check (2026-12-03, `set_1000_cb`)

Items 2, 3 and 5 of ability-generation.md and bigger lords (its log, 2026-12-03), meant to give the
growth classes strong abilities. `set_1000_cb` is `generate_card_set(1000, seed=0, classes=True)` on
the new grammar. Mean price of each class's ability cards (`costing.price` at `GROUP_SCALE`):

| | Ember | Bog | Frost | Moss | Meadow | Glow |
|---|---|---|---|---|---|---|
| `set_1000_cr` | 1.87 | 1.85 | 1.33 | 1.02 | 1.47 | 1.57 |
| `set_1000_cb` | 1.77 | 1.77 | 1.43 | 1.05 | 1.63 | 1.62 |

Then the same quick loop as the `set_1000_cr` check above (heuristic, round 0 and 2 rounds, default
settings, about 15 minutes). Class means against the table:

| | Round 1, `cr` | Round 1, `cb` | Round 2, `cr` | Round 2, `cb` |
|---|---|---|---|---|
| Ember | 52.8% | 65.0% | 56.2% | 59.5% |
| Frost | 51.9% | 55.8% | 54.0% | 51.5% |
| Glow | 61.2% | 49.7% | 53.6% | 52.1% |
| Meadow | 52.5% | 46.6% | 50.1% | 49.5% |
| Bog | 35.1% | 43.9% | 37.4% | 45.4% |
| Moss | 46.5% | 39.0% | 48.6% | 42.1% |

Final table: 22.8 effective decks, 4.2 effective classes, best deck 61.4% (`cr`: 7.8, 2.7, 69.6%).

- **The heuristic doesn't show the growth classes catching up:** Meadow is about where it was, and
  Moss is lower (42.1% against 48.6% in round 2). The table is more even overall, mostly because
  Bog rose.
- **The heuristic is the wrong judge for growth:** it plays the most expensive card it can afford
  and trades when it wins the fight, so it never plans a unit's growth or holds back a payoff. The
  v8 tables already disagreed with it about which classes are weak (Meadow and Moss for v8, Bog for
  the heuristic). It's also a different random set, so some of the change is the draw.
- **Moss's prices barely moved** (1.02 to 1.05): it gets fewer of the new growth cards than Meadow,
  since its other style (fortress) doesn't use them, and its lords are still about a fifth of its
  ability cards.
- Each growth class has about 5 self-growing units and 3–8 payoffs for growth ("whenever another of
  your units gets a lasting bonus", "for each grown unit"); the new mechanics are a small share of a
  class's cards.

Next (roadmap): measure the new triggers' rates, fine-tune v8 on the new features, and judge the
growth classes with v8. Run: `data/price_loop/set_1000_cb_loop_check/`; log
`PythonServer/data/price_loop_cb_loop_check.log`.

### Fine-tuning v8 on the second batch (2026-12-03, set_1000_cbr)

v8 fine-tuned for 300 iterations on `set_1000_cbr` (`--init models/tcgnet_v8.pt --seed 5`, about
75 min; log `PythonServer/data/train_v9.log`) as `tcgnet_v9`. 400 paired games on `heldout_200_cbr`
(log `PythonServer/data/bench_v9_cbr.log`; the first draw of the set, before the fire rates below
regenerated it):

| | vs heuristic | vs v8 |
|---|---|---|
| v8 | 74.5% | |
| v9 (final = best) | 72.0% | 46.0% |

- **v8 already plays the new cards well:** its 74.5% equals its rate on `set_1000_cr`, even though
  its weights for the six new ability features start at zero. Generalising from card features
  works for this batch.
- **The fine-tune didn't help:** v9 is a little worse on both measures (46% head to head is about 1.6
  standard errors below even). The training evals stayed flat (67–74% on the held-out set). v8
  stays the judge.

### Fire rates for the second batch's triggers (2026-12-03, v8, `set_1000_cbr`, 800 games)

`experiments.py fire`, as for P2's grammar: hits per card played, relative to an un-narrowed "when
played" unit (1.12 hits a play); narrowed rows relative to narrowed "when played" (0.62).

| Trigger | Played | Measured | Narrowed | Guessed |
|---|---|---|---|---|
| card_drawn | 101 | 1.28 | 1.21 | 1.4 |
| attack_survived | 139 | 0.77 | 0.73 | 0.5 |
| ally_buffed | 178 | 0.10 | 0.02 | 0.3 |
| end_of_each_turn | 84 | 1.82 | 0.84 | 2.4 |

- **"Whenever another of your units gets a lasting bonus" almost never fires:** 4% of the units
  played saw it once: lasting buffs on your other units are rare, on random decks at least. It's
  priced as a tenth of a use now, so these cards are cheap, but they're also nearly blank: the
  growth classes need more buffs to feed it, or a trigger that's easier to meet.
- Surviving an attack is more common than guessed (0.77, close to "on attack"'s 0.87). Each turn's
  end is a bit under twice a turn's own end, since units die between the two.
- The old triggers moved under v8 too (end of turn 1.57 against 1.31, damaged 0.90 against 0.43,
  ally defeated 0.39 against 0.87), but on 60–500 plays each; left as they are.

`costing.TRIGGER_USES` takes the four measured rates; `set_1000_cb`, `heldout_200_cb` and their
repriced `_cbr` copies were regenerated with them (every draw changes, so it's a new set: 261 and
66 cards repriced). Log: `PythonServer/data/fire_v8cb.log`.

### The second batch in a v8 loop, and why growth still lags (2026-12-04, `set_1000_cb`)

The same loop as the full v8 run on `set_1000_cr` (round 0 plus 5 rounds, 20 games a pairing, the
`set_1000_cjpt_v8b` surrogate with the new ability features mapped by name), on `set_1000_cb` with
the measured trigger rates. About 13 hours.

| Round | Effective decks | Effective classes | Mix | Best deck vs field | Class means (low to high) |
|---|---|---|---|---|---|
| 0 (vs random) | | | | | best decks: Meadow +10.1, Moss +15.6, Glow +16.7, Bog +21.6, Ember +25.3, Frost +25.5 |
| 1 | 4.8 | 2.6 | Ember 59%, Frost 26% | 83.3% | Meadow 23.1%, Moss 37.4%, … Frost 72.8% |
| 2 | 1.5 | 1.0 | Ember 100% | 82.3% | Meadow 29.9%, Moss 35.6%, … Ember 69.4% |
| 3 | 6.3 | 2.8 | Ember 47%, Frost 42% | 74.2% | Meadow 30.7%, Moss 36.6%, … Frost 70.0% |
| 4 | 8.6 | 2.6 | Ember 70% | 67.7% | Moss 34.1%, Meadow 42.0%, … Ember 59.9% |
| 5 | 10.9 | 4.2 | Bog 33%, Frost 26%, Ember 25% | 69.3% | Moss 39.8%, Meadow 44.6%, … Frost 64.5% |
| final table | 10.9 | 2.8 | Frost 64%, Glow 21%, Bog 8% | 66.1% | Ember 42.7%, Moss 45.2%, Bog 46.0%, Meadow 53.3%, Glow 53.5%, Frost 60.0% |

- **Meadow got to the middle of the final table** (53.3%, 5% of the mix; 36.3% on `set_1000_cr`).
  **Moss didn't** (45.2%, none of the mix). It's less even than `set_1000_cr`'s run (2.8 effective
  classes against 4.0): Frost dominates on cheap, narrow removal that draws cards ("deal 4 damage
  to an enemy unit with cost 4 or less; if it was defeated, draw 4 cards" at 2 mana).
- **The new growth mechanics hardly make decks.** In Moss's and Meadow's ten fittest elites of
  round 5, units that grow themselves fill 0.3% of the slots (2 of their 6 cards used), and decay
  none (0 of 5). What the growth classes do play is one-shot buffs ("+3/+3 to a unit of yours",
  1 mana), summons, discounts and the cheap "whenever another of your units gets a lasting bonus"
  payoffs (Waxcap Lamplighter, 1 mana: deal 4 damage), priced at that trigger's low measured rate.
- **There are few of them, too:** 2 self-growing units in Moss and 4 in Meadow, 2–3 decay units each.
- **Search doesn't help growth more** (each class's two best final decks against the 36 final
  decks, 144 games each, the deck played by v8 and then v8 with search, the field by v8):

  | | Ember | Bog | Moss | Meadow | Glow | Frost |
  |---|---|---|---|---|---|---|
  | v8 | 50.0% | 54.9% | 48.6% | 55.6% | 59.7% | 66.7% |
  | v8 with search | 72.2% | 82.6% | 61.8% | 64.6% | 79.2% | 86.1% |
  | gain | +22.2 | +27.8 | +13.2 | +9.0 | +19.4 | +19.4 |

  The growth classes gain the least, so v8 isn't misplaying them within a turn, as far as search
  can tell. Search within a turn can't test planning over several turns, which slow growth needs.
- **So the cards, not the play:** a +1/+1 a turn is too slow for these games, where units rarely
  live to their next turn (start-of-turn triggers fire on 30% of the units played). Price can't fix
  that, and decay is already a discount. Growth's working cards are burst buffs and their payoffs.

Run: `data/price_loop/set_1000_cb_v8_loop/`; logs `PythonServer/data/price_loop_cb_v8_loop.log`,
`search_check_cb.log`.

### What the GNN can't see: changed stats and counts (2026-12-04)

Two blind spots in the state graph, found while checking whether it can read growth:

- **A unit's current stats and keywords aren't in its features.** Card static features are the
  printed cost, power, health and keywords; dynamic features have damage and `health_left`, which is
  printed health minus damage. Buffs, weakens, decay, lords' bonuses and granted keywords (Guard,
  Armor) change nothing on the unit's node. A 1/1 with a lasting +3/+3 and Armor 2, 2 damage taken,
  encodes exactly as a printed 1/1 with `health_left` −0.1: dead, with no Armor. Only the player's
  `power_in_play` and the action previews (which play the move on a copy) see the real numbers.
  Over 60 heuristic games on the cb loop's set, 22.4% of units in play had stats or keywords that
  differ from their printed card (2.2% had a lasting buff), so `health_left` was wrong for 14.9%.
  "Equal to this unit's power" amounts read a stat the network can't see either.
- **Message passing can't count.** Every edge type is a GATv2 convolution, whose attention is a
  softmax over a node's incoming edges: a weighted mean. An ability node matched by one, three or
  five identical cards gets exactly the same message (checked on a GATv2Conv), so "for each grown
  unit", "if you have 3 or more Chefs" and two copies of one lord read the same as one. A node only
  tells none from some.

Earlier fixes were of the same kind: Armor and Duelist combat sums were left to the action previews
(the outcome features) rather than learned from rewards.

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

### Batched inference across games (2026-12-07, v10, `set_1000_cc`)

A worker now plays all of a job's games in lockstep (`play_many`, src/agents/match.py): each tick,
every game whose decision is the network's goes into one forward pass (`NeuralAgent.choose_many`).
MAP-Elites plays a deck's 32 games (16 field decks, both seats) together; the matchup tables group
pairs until a worker has at least 64 games at once. Greedy play picks the same actions, so results
are identical for fixed seeds (`tests/test_batched_play.py`).

Before, in one process with one thread: a game was about 0.52 s and 62 decisions, and the GNN's
forward at batch size 1 was 7.2 ms of each decision's 8.3 ms (87%). Batched, it is 1.2 ms a state
at 8 states and 0.64 ms at 32.

| Setup | Before | After | Speedup |
|---|---|---|---|
| `map_elites.Evaluator`, 8 workers: 16 decks × 32 games, after a warm-up batch | 5.8 games/s (88.4 s) | 29.1 games/s (17.6 s) | 5.0× |
| One process, 32 random-deck games, v10 against itself | 0.92 s a game | 0.12 s a game | 7.4× |

Both runs shared the machine with another 8-worker job (load average 9 before, 22 during), so the
absolute numbers are low; the before and after ran back to back under the same load, and gave the
same fitness. A price loop spends about 75% of its games in these searches, so a 12-hour run
should take about 3 hours.

### v10: v8 fine-tuned with current stats and counts (2026-12-04)

The fix for the two blind spots above: each unit's power, health and keyword changes from its printed
card, a "grown" flag and health left from current health; each ability node's match count, whether
its condition holds and its scaling amount's value (technical-plan.md section 6). v8 loads with zero
weights for them, and was fine-tuned for 300 iterations on `set_1000_cbr` as v9 was (`--init
models/tcgnet_v8.pt --seed 5`, log `PythonServer/data/train_v10.log`). 400 paired games (log
`PythonServer/data/bench_v10.log`):

| | `heldout_200_cbr` | `heldout_200_cc` |
|---|---|---|
| v8 vs heuristic | 76.5% | 76.2% |
| v10 vs heuristic | 74.2% | 79.8% |
| v10_best vs heuristic | 76.0% | 74.8% |
| v10 vs v8 | 49.2% | 56.5% |

- **On the new set it's better:** `heldout_200_cc` has the bigger numbers and dearer units (class
  units across the curve, two-effect actions), and v10 beats v8 56.5% (2.6 standard errors) and the
  heuristic by 3.6 points more. On the set it was trained on it is even. v9, the same fine-tune
  without the features, lost to v8 (46%), so the features, not more training, make the difference.
- **v10 judges the `set_1000_cc` loop.** The final checkpoint, not `_best` (picked on noisy
  100-game evals).

### The `set_1000_cc` loop, without and with card mutations (2026-12-04 to 12-05, v10)

Both runs use the same settings: `--agent models/tcgnet_v10.pt --games 20 --population 36
--search-budget 1500 --round0-budget 2500 --surrogate data/price_loop/set_1000_cjpt_v8b/surrogate.pt`,
5 rounds, about 12½ hours each. The second adds `--mutate 4` (stage-2-research-plan.md, I). Out
dirs `data/price_loop/set_1000_cc_v10_loop` and `set_1000_cc_v10_mutate`, logs beside them.

| Round | Baseline: classes / top class / best deck | `--mutate 4`: classes / top class / best deck |
|---|---|---|
| 1 | 1.6 / 86% / 83.0% | 1.6 / 86% / 83.0% |
| 2 | 2.9 / 56% / 80.7% | 2.9 / 56% / 80.7% |
| 3 | 3.3 / 51% / 72.9% | 2.7 / 65% / 74.5% |
| 4 | 3.3 / 49% / 69.9% | 1.1 / 99% / 76.0% |
| 5 | 4.3 / 34% / 64.2% | 3.5 / 52% / 65.9% |
| Final prices | 3.1 / 53% / 61.5% (8.3 effective decks) | 2.8 / 66% / 62.8% (7.0 effective decks) |

(Classes are effective classes; best deck is its win rate against the field.) Rounds 1 and 2 match
because the first moves come after round 2's repricing.

- **The baseline's decks play two-effect actions, but few big class cards with abilities.** In the
  final mix's decks, 4 to 13 two-effect actions each, and 6 or 7 cards at 6+ mana, but only 0 to 3
  of those are class cards with an ability: the rest are plain or neutral bodies.
- **Mutations made no measurable difference.** The final tables are within one run's noise, and the
  final mix's decks hold 3 mutated cards in all. Round 4's collapse (one aspect_2 deck, 98% of the
  mix) had no mutated card in it; per-card fixes nerfed two of its cards and round 5 recovered.
- **The moves:** 112 (28 a round, rounds 2 to 5), 72 re-costs (47 up, 25 down: a class short of
  cheap cards gets them) and 40 rewrites.
- **Moved cards come back a little more often than dead ones left alone.** Of the 84 moves a later
  search judged, 26 (31%) were in a class's top-10 elites or the mix the next round; of the dead
  cards not moved, 169 of 702 (24%). Rewrites did better than re-costs (17 of 32 in a top-10 elite,
  against 9 of 52). Almost none reached the mix (1 of 84, against 10 of 702 unmoved).
- **Why re-costs stay dead:** a re-costed unit trades body for ability. Against unmoved class
  units at the same cost, its stats are 0.8 lower and its ability's price 0.24 higher (moved up:
  −1.1 stats, +0.41 price). The price model calls that fair; the agent prefers the stats.
- **Nothing reprices a moved card afterwards.** Its cost at the move was its final cost for 109 of
  112: group scales move whole groups, and per-card fixes only nerf. A new card priced a little
  high has no way back into play.

### The `--mutate 4` re-run, with the body floor and buffs (2026-12-06, v10)

Same settings and seed as the two runs above, with re-costs that keep a full body and buffs for
moved cards that stay dead (stage-2-research-plan.md, I). Out dir
`data/price_loop/set_1000_cc_v10_mutate2`, log `data/price_loop_cc_v10_mutate2.log`, about 11½ hours.

| Round | Effective decks | Classes / top class / best deck | Cards used | Moved |
|---|---|---|---|---|
| 1 | 1.8 | 1.6 / 86% / 83.0% | 9% | 0 |
| 2 | 6.5 | 2.9 / 56% / 80.7% | 14% | 28 |
| 3 | 5.6 | 2.1 / 56% / 77.4% | 8% | 28 |
| 4 | **19.8** | **4.3 / 32% / 63.0%** | **22%** | 47 |
| 5 | 1.1 | 1.1 / 98% / 79.3% | 3% | 47 |
| Final prices | 3.9 | 3.3 / 58% / 70.3% | | |

- **Round 4 was the most varied table of any run so far.** It had 20 effective decks over four
  classes, with no class above a third. One round later, the table collapsed.
- **Round 5's collapse is one aspect_1 (Ember: spells + aggro) burn deck: 98% of the mix.** It
  never loses a matchup in the table (none below 50%) and wins 79% against the table's decks on
  average.
  - The deck is 15 actions: 9 damage actions and 5 draw actions, mostly two-effect ones ("draw 3,
    deal 5 to the enemy hero" at 3 mana, "deal 4 to a unit; if it was defeated, draw 3" at 3,
    "draw 3" at 2).
  - Its units are Charge bodies and three Scholar or Postman lords for attacking units.
  - It is new: before round 5, no elite on any map shared more than 13 of its 30 cards. Round 5's
    map has four elites that share 15 or more.
- **Mutations didn't make it.** One of its 30 cards was moved: a round 3 rewrite into "draw 3,
  deal 5 to the enemy hero", which was then repriced from 2 to 3 mana.
- **The group prices saw it coming, but too slowly.** "Action, draw" rose at the cap (×1.22 a
  round, `max_change` 0.2) in rounds 2 to 4, from 1.7 to 3.5; "action, deal_damage" rose from 3.45
  to 5.6. Repricing worked: the deck's actions each cost a mana more than at the start, and match
  a fresh price at the new scales. But their effects are still cheap at 2 to 3 mana. Once enough
  of them could fit in one deck, the search found the combination.
- **Per-card fixes couldn't stop it.** Round 5's fixes raised two of its actions from 2 to 3 mana
  (each "carried" 3%). The same deck is still 58% of the final mix, at 70% against the field.
- **Moved cards came back less often, not more.** These are moves a later search judged, in rounds
  2 to 4, counted the same way as the first run:

  | Move | First run: moved / in a top-10 elite next round | Re-run: moved / in a top-10 elite next round |
  |---|---|---|
  | Re-cost | 52 / 9 (17%) | 28 / 4 (14%) |
  | Rewrite | 32 / 17 (53%) | 56 / 15 (27%) |
  | Buff | not in that run | 19 / 4 (21%) |
  | All | 84 / 26 (31%) | 103 / 23 (22%) |

  Each run had one moved card in the mix. The body floor turned many re-costs into rewrites, since
  no draw kept the body, and the extra rewrites did worse.

So neither mutation run beats the baseline's final table (8.3 effective decks, 3.1 classes, top
class 53%). Twice, a round collapsed to one deck that had no moved card or only one. Both decks
have the same shape. The first run's round 4 deck (aspect_2) has 16 actions: 9 damage and 6
draw, 11 of them at 1 or 2 mana. The collapses come from cheap, efficient actions that the group
prices chase at a capped pace. They don't come from moves.

### Which generator choices drive each play style (2026-12-06, `set_1000_cc` baseline loop)

`scripts.style_drivers` (src/deck_search/style_drivers.py): a ridge regression from each elite deck's
generator choices (the share of its cards with each effect, trigger, keyword, target and so on, plus
its mean cost and stats) to each style measure, on the 2,835 distinct elite decks of the baseline
loop's six maps (`data/style_drivers/set_1000_cc_v10_loop.json`). R² is cross-validated (5 folds);
weights are standardised.

| Measure | R², class alone | R², with the cards' choices | Top drivers |
|---|---|---|---|
| aggro | 0.07 | 0.45 | charge +0.28, mean cost −0.20 |
| swarm | 0.05 | 0.45 | "two" tokens +0.26, summon +0.16, draw +0.14, mean cost −0.37 |
| growth | 0.45 | 0.83 | buff both stats +0.38, gain crystal +0.37, buff +0.30 |
| fortress | 0.04 | 0.81 | guard +0.78, heal hero +0.27 |
| control | 0.53 | 0.90 | deal damage +0.37, chosen target +0.21 |
| spells | 0.44 | 0.89 | draw +0.40, actions +0.15 |

- **Four measures read the cards; aggro and swarm only half do.** Growth, fortress, control and
  spells are 81–90% explained by what the deck's cards are. Aggro and swarm are 45%, and lean on a
  low mean cost: they partly measure a cheap curve, and partly how the games went.
- **The measures see plain effects, not the synergies.** Each style is driven by one or two plain
  effects or keywords. Almost every other signature of the hand-written tilt (classes.OFFSETS)
  weighs about nothing on its own style: triggers (attacks the hero, a token summoned, an ally
  buffed, an action played), counts, conditions, lords and discounts (−0.07 to +0.05). Armor
  doesn't count towards fortress (−0.07), nor freeze, defeat or weaken towards control.
- **Strength by style** (round 5's map; decks at least a standard deviation into a style, and the
  best one's fitness against the mix): every class has decks in both its own styles, and mostly
  the same best deck scores in both. The gap is aspect_3 (growth + fortress): its best deck is
  −3.5 against the mix (the others +5 to +10) and it has 5 fortress decks, the best −6.1.

So steering the generator by version 1 of the measures would push it towards plain guard, heal,
damage and draw cards. Steering needs measures that see what the synergy cards do (a trigger's fires, a
count's size, a lord's bonus), or a target that isn't a measure at all (the surrogate's predicted
matchups).

### Play-style measures, version 2: the check (2026-12-07)

Version 2 of the measures is in stage-2-research-plan.md, I2. Every style is now a rate per turn of
yours, counted in stat points where a style adds different things. Changes from version 1:
- aggro is damage to the enemy hero;
- swarm is units entering play;
- fortress adds damage Armor stopped;
- control counts stat points taken, plus weaken, debuffs and discards;
- growth adds discounts, and counts crystals as stat points.

**How it was checked:** `scripts.style_drivers --replay 1000 --agent models/tcgnet_v10.pt`.
1,000 distinct elites from the baseline `set_1000_cc` loop's maps were played again with version
2, against 10 random field decks (20 games each), about 25 minutes on 8 workers. They are compared
with the same decks' saved version 1 measures. The version 1 measures came from games against
each round's mix, so the two fields differ. Output:
`data/style_drivers/set_1000_cc_v10_loop.replay.json`.

| Measure | Version 1: R² class / with cards | Version 2: R² class / with cards |
|---|---|---|
| aggro | 0.09 / 0.40 | 0.26 / **0.64** |
| swarm | 0.04 / 0.37 | 0.36 / **0.84** |
| growth | 0.46 / 0.82 | 0.50 / 0.82 |
| fortress | 0.04 / 0.81 | 0.08 / 0.80 |
| control | 0.54 / 0.89 | 0.64 / 0.92 |
| spells | 0.44 / 0.87 | 0.45 / 0.90 |

| Opposite styles on the ring | Version 1 correlation | Version 2 correlation |
|---|---|---|
| aggro, fortress | −0.09 | −0.32 |
| swarm, control | −0.13 | −0.53 |
| growth, spells | −0.43 | −0.43 |

- **Three of the four tests pass.**
  - Aggro and swarm are now read from the cards (R² 0.64 and 0.84, against 0.40 and 0.37).
  - No measure is above 0.95, so none is just counting cards.
  - Opposite styles pull apart, more than before.
- **The fourth passes only in part.** 17 of 43 readable signatures now push their own style, up
  from 10. The new ones are the outcomes version 2 added:
  - Armor on fortress (−0.07 → +0.11);
  - discard (+0.06), bounce (+0.07) and weaken (+0.03) on control;
  - direct hero damage (+0.03) and "attacks the hero" triggers (+0.05) on aggro;
  - token-summoned triggers (+0.02) on swarm;
  - card-drawn triggers (+0.03) on spells.

  The other triggers, the counts and the conditions still weigh about nothing. These synergy
  choices are on 0.3 to 2% of the cards, so a deck seldom holds more than one, and their effects
  are already counted by the plain measures.
- **New in version 2: aggro and growth go together (+0.54).** Aggro's drivers now include buffs
  of both stats (+0.14) and gained crystals (+0.11): big units hit the hero harder per turn. On the
  ring they are two apart, so this pulls growth decks towards aggro's angle.
- **Strength by style** (against random decks this time, so the fitnesses are all high and don't
  compare with the mix's): every class has many decks in both its own styles. aspect_3 has 61
  growth decks and 29 fortress decks, against 5 fortress decks on the round 5 map in version 1.
  This is against random decks, not the mix, so it doesn't yet say aspect_3 is strong.

### Why cheap actions slip past the group prices (2026-12-07, the `--mutate 4` re-run)

- **Second effects were never priced.** 157 of the 267 actions in `set_1000_cc` have two effects,
  and each effect is priced at its own group's scale. But the loop counted each card only in its
  main effect's group, and only groups with 10 or more cards move. Some groups that many cards pay
  into have almost no cards of their own, so they never moved:

  | Group | Cards with it as main effect | Cards paying into it |
  |---|---|---|
  | action, heal_hero | 3 | 31 |
  | action, damage_hero | 8 | 20 |
  | action, gain_crystal | 0 | 14 |

  Face damage on an action stayed at the hand-written 0.1 mana a point (damage to a unit: 0.35), so
  "draw 3, deal 5 to the enemy hero" pays half a mana for the 5 damage.
- **What changed (built):**
  - A card counts in every group it pays into, weighted by that group's share of its price
    (`costing.price_shares`: how much the price moves when the group's scale does).
  - A group's size, and whether the mix holds its cards, count every card that pays into it.
  - A group that hit the cap last round, moving the same way, may move twice as far (`cap_growth`
    2), up to 4× after two such rounds (`max_streak`).
- **The counterfactual:** the new step, run on the re-run's saved round 1 to 4 tables (the decks
  as they were, not as the new prices would have changed them):
  - draw reaches 4.09 by round 4 (actual: 3.55);
  - face damage rises 1.0 → 1.37, healing falls to 0.70 and crystals to 0.46.
  - Not one of round 5's dominant deck's 14 actions would cost a mana more: the changes don't
    cross a mana.
- **Why the group step barely saw the deck:**
  - Draw's correlation with the result against the mix fell to 0.27 in round 4 and 0.15 in round 5
    (dead band 0.15): the decks of round 4's table didn't win by drawing.
  - Once the burn deck is 98% of the mix, the result against the mix is each deck's result against
    it, and it scores 0.5 against itself. It is 1 deck of 47 in the correlation.
  - Per-card fixes are the lever for one dominant deck, but its strength is spread over 15 actions
    (each nerfed card carried about 3%). Two nerfs of a mana a round don't touch it.
- **The dominance step (built the same day).** Each deck in the mix that beats the population by
  more than the fix target (0.6) raises the groups it holds more of than the average deck does:
  - the group it leans on most rises by `dominance` (2.0) × its margin, and the others in
    proportion;
  - a group only moves into the room its cap leaves after the correlation's step, so one round
    never moves it past the cap.

  An uncapped first version on the same saved rounds took action draw to 7.8 by round 4: the
  overcorrection that makes the loop swing. Capped, the counterfactual on the re-run's saved
  rounds 1 to 5 gives:

  | | Actual run | New price step |
  |---|---|---|
  | action, draw scale by round 4 | 3.55 | 4.41 |
  | action, deal_damage scale by round 4 | 5.15 | 6.38 |
  | Mana of the burn deck's 14 actions, at round 5 | 38 (27 at the start) | 47 |
  | "draw 3" | 2 | 3 |
  | 1-mana damage actions | 2 | 3 |

  The dominance step moved prices in every round where a deck beat the population (rounds 1, 2, 3
  and 5). These are the saved decks, which never answer the new prices, so a real run should
  move less.

### `set_1000_cc` priced by the learned cost model: round 0 (2026-12-07, v10)

The cost model (`models/cost_cc_v10_j.pt`) was trained on `set_1000_cc`'s heuristic matchups and
three jittered copies of it (16,000 pairs), then fine-tuned on 4,000 pairs played by v10 on the set
and one jittered copy. On v10's games it explains 93% of what can be explained on the set and 84% on
the jittered copy. `scripts.cost_model --price` then moved each card towards zero surplus:
`set_1000_ccm`, with 807 cards changed (601 units, 206 actions).

- **Its view of the hand prices:**
  - The fair line for vanilla units is stats ≈ 2.24 × cost − 0.24 (the generator's rule is
    2 × cost + 1). A stat point is worth less the more a card costs.
  - Cheap actions are the most underpriced groups. Damage actions are +4.5 points above the average
    card, hero damage +4.2, draw +2.0. Vanilla units are −1.7 and units that heal the hero −3.4.
  - This model agrees with the adversarial review that face damage is cheap. The older v8 model on
    `set_1000_cjp` had rated it overpriced.
  - After pricing, every group's mean surplus is within ±0.8 points.
- **Class actions now have a curve:**

  | Cost | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
  |---|---|---|---|---|---|---|---|---|
  | Hand prices | 134 | 103 | 15 | 13 | 1 | 1 | – | – |
  | Cost model | 42 | 67 | 51 | 42 | 32 | 21 | 9 | 3 |

  - Units mostly keep their cost (675 of 733) and move a few stat points.
  - The biggest rises are cheap actions with two strong effects ("draw 2, your opponent discards
    4" and "deal 2 to all enemy units", both 1 → 7 mana).
  - A few drops look too cheap ("chosen enemy unit loses 3 power and 3 health", 3 → 1). The model
    may undervalue weaken.
- **Round 0** (the search against random decks, then the table and its smoothed mix; same settings as
  the baseline loop: `--games 20 --population 36 --search-budget 1500 --round0-budget 2500`, the
  `set_1000_cjpt_v8b` surrogate, 8 workers). The hand-priced row is the baseline loop's round-0
  table (`set_1000_cc_v10_loop`, round 1's "before").

  | Prices | Effective decks | Effective classes | Top class | Best deck vs the field | Class means | Cards used |
  |---|---|---|---|---|---|---|
  | Hand prices | 5.8 | 3.3 | 39% | 79.0% | 29.2–67.8% | 16% |
  | Cost model | **8.2** | **4.6** | **28%** | **66.7%** | **46.7–54.1%** | 20% |

  - The learned prices start nearer balance on every measure, before any loop round. The spread of
    class means fell from 39 points to 7, smaller than any loop's final table so far.
  - Mix by class: Glow and Moss 28% each, Frost 24%, Bog 14%, Ember 5%, Meadow 1%. Meadow's decks
    still average 48% against the table.
  - Decks in the mix still lean on cheap actions: per deck, about 2.0 actions at 1 mana, 2.4 at 2,
    2.3 at 3, 1.2 at 4, and under 1 at 5 or more.
- **Batched inference** (merged the same day) took round 0 from about 2.5 hours to 28 minutes.

### The price loop from the learned prices (2026-12-07, v10, `set_1000_ccm`)

Five rounds from `set_1000_ccm`, with the same settings as the hand-priced baseline loop
(`set_1000_cc_v10_loop`): no mutations and no dominance step. Each row is the round's table after
its best responses join. The run took about 2 h 20 min, against about 12 h before batching.

| Round | Hand prices: effective decks | classes / top class / best deck | Cost model: effective decks | classes / top class / best deck |
|---|---|---|---|---|
| 0 (start) | 5.8 | 3.3 / 39% / 79.0% | 8.2 | 4.6 / 28% / 66.7% |
| 1 | 1.8 | 1.6 / 86% / 83.0% | 7.5 | 3.5 / 50% / 65.0% |
| 2 | 6.5 | 2.9 / 56% / 80.7% | 9.0 | 4.3 / 29% / 67.2% |
| 3 | 7.8 | 3.3 / 51% / 72.9% | 7.1 | 3.6 / 43% / 68.5% |
| 4 | 7.8 | 3.3 / 49% / 69.9% | 14.0 | 5.3 / 30% / 63.3% |
| 5 | 11.5 | 4.3 / 34% / 64.2% | 3.7 | 2.3 / 72% / 71.1% |
| Final prices | 8.3 | 3.1 / 53% / 61.5% | **13.9** | **5.4 / 29% / 58.5%** |

Class means in the final table: 42.0–58.7% with hand prices, **48.4–51.3%** from the learned prices.

- **The learned prices start better and end better.** The final table is the most balanced of any
  loop so far. It has 14 effective decks over more than five classes, and the mix is Bog 29%,
  Glow 25%, Frost 17%, Meadow 11%, Moss 11%, Ember 7%. No deck wins more than 58.5% against the
  field, and every class's mean is within 1.6 points of 50%.
- **No round collapsed early.** The hand-priced loop's round 1 fell to one class (86%); this one
  never went below 3.5 effective classes until round 5.
- **Round 5 still found a strong deck.** A Bog deck took 72% of the mix, winning 71% against the
  field. Its per-card fixes (two nerfs) and the group step brought the final table back to 13.9
  effective decks.
- **Three more rounds (2026-12-08, `--resume`, `set_1000_ccm_v10_loop_r6`): the fix held, and the
  table kept getting more varied.**

  | Round | Effective decks | Classes / top class / best deck | Class means | Cards used |
  |---|---|---|---|---|
  | 6 | 16.8 | 5.4 / 28% / 58.0% | 49.3–50.8% | 27% |
  | 7 | 18.1 | 5.3 / 25% / 62.9% | 47.3–53.1% | 27% |
  | 8 | 24.8 | 5.1 / 36% / 57.0% | 45.6–53.3% | 32% |
  | Final prices | **23.5** | **5.1 / 37% / 56.4%** | **48.1–52.2%** | |

  - No search found a deck above 63% against the field. Bog leads the final mix (37%), then
    Glow 18%, Moss 16%, Meadow 13%, Frost 10%, Ember 6%.
  - The loop barely moved prices: 3 to 5 groups a round and one nerf (Fly-agaric Lamplighter,
    2 mana 3/3 → 2/2).
  - Cards used rose from 20% at round 0 to 32%.
- **The loop left the cost model's curve alone.** It changed 109 cards: 73 units and 36 actions.
  Thirty-four actions went down a mana and two went up. Class actions still cost 1 to 8 mana
  (1: 42, 2: 76, 3: 50, 4: 42, 5: 30, 6: 16, 7: 8, 8: 3).
- **Nerfs:** eight cards over five rounds: seven cheap units (Ghost Lamplighter, Fly-agaric Chef,
  Turkey-tail Scholar, Truffle Postman, Porcini Chef, Oyster Postman, Button Chef) plus Oyster
  Baker (7 mana 1/1 → 8 mana). No action was nerfed.

### The learned prices on unseen cards: round 0 on a new seed (2026-12-08, v10)

`set_1000_cd` is a new seed (7), priced by the generator's new default: the hand prices, then the
learned cost model trained on `set_1000_cc` (`models/cost.pt`), which moved 854 of its 1,000 cards.
`set_1000_cdh` has the same cards at hand prices. Round 0 on each, with the same settings as above:

| Prices | Effective decks | Effective classes | Top class | Best deck vs the field | Class means |
|---|---|---|---|---|---|
| Hand prices | 3.1 | 2.7 | 53% | 88.2% | 32.8–69.1% |
| Cost model | 1.5 | 1.2 | 97% | 78.5% | 37.8–64.8% |

- **On unseen cards the model helps much less.** The class means are closer (a 27-point spread
  against 36) and the best deck is weaker. But one Frost deck (Frost is fortress + control) takes
  90% of the mix, winning 78.5% against the table, where on `set_1000_cc` the learned prices gave
  a 7-point spread and 8 effective decks.
- **The Frost deck is removal: units whose abilities damage enemy units, and cheap removal
  actions.**
  - The model raised the actions' costs (four of them from 1 mana to 3–5).
  - It buffed the removal units. Porcini Miner ("at the start of your turn, deal 6 damage to
    chosen enemy unit") went from a 5-mana 2/2 to a 4/5. Honey Baker ("at the end of your turn,
    deal 5 damage to a random enemy unit") went from a 6-mana 1/5 to a 3/11.
  - It left Icicle Pummel ("deal 7 damage to chosen enemy unit") at 2 mana.
  - On `set_1000_cc` the model rated units that damage enemy units 1.4 points overpriced, so on
    the new set it buffed them. That reading doesn't hold for repeating removal this strong.
- **The hand prices are lopsided on this seed too** (one deck wins 88% against the field), so the
  seed is a hard start either way.

### What the cost model makes of keywords (2026-12-08, `cost_cc_v10_j`)

Each keyword on a plain neutral unit (2-mana 2/3, 4-mana 4/5, 6-mana 6/7), in stat points, against
the hand prices (`KEYWORD_VALUE`):

| Keyword | 2 mana | 4 mana | 6 mana | Hand price | Mean surplus of `set_1000_cc`'s cards with it |
|---|---|---|---|---|---|
| Armor 1 | +0.7 | +0.9 | +0.8 | 2 | −2.41 (all Armor) |
| Armor 2 | +0.9 | +1.7 | +1.3 | 4 | |
| Duelist 1 / 3 | +0.2 / +0.6 | −0.2 / +1.2 | −0.4 / +0.5 | 1 / 3 | −2.04 |
| Guard | +0.6 | +2.1 | +2.6 | 1 | −1.03 |
| Elusive | −0.7 | −0.3 | −0.4 | 2 | −2.69 |
| Charge | +3.8 | +5.2 | +3.9 | 1 | +1.53 |

- **By the model, Armor is overpriced, not too strong:** worth about a point, priced at two. Armor 2
  felt very strong in play, but the model averages over all matchups, and Armor walls off small
  attackers only. On a cheap body it stops every early attack, so Armor 2 now only goes on units
  costing 5 or more.
- **Charge is the underpriced keyword,** by 3 to 4 points. Guard is worth more on bigger units;
  Elusive is worth nothing to v10. A set priced by its own model corrects these.

### The part-3 set priced by its own cost model: round 0 (2026-12-08, v10)

`set_2000_p3` is the part-3 shape: 200 cards a class and 800 neutrals, a quarter of them actions.
Its cost model (`models/cost_p3_v10_j.pt`) was trained on its own matchups, 60,000 pairs played
by the heuristic, with jitter, and then fine-tuned on 8,000 pairs played by v10. It explains 95% of
what can be explained on the set and 92% on the jittered copies. Six passes of
`scripts.cost_model --price` moved 1,779 of the 2,000 cards: `set_2000_p3m`. After pricing the
surplus spread is 0.73 points, and only 4 cards sit above +3, all four already at 10 mana.

- **Its view of the hand prices:**
  - The vanilla fair line is stats ≈ 2.40 × cost + 0.34.
  - The most underpriced group is cheap actions: discard +17.7 points, damage and draw +4.9 each.
    The top card is a 1-mana "draw 2, your opponent discards" at +25.
  - The most overpriced are units that grant keywords (−3.4) and vanilla units (−1.8).
- **Actions get a curve, perhaps too steep:**

  | Cost | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
  |---|---|---|---|---|---|---|---|---|---|---|
  | Hand prices | 236 | 247 | 104 | 18 | 6 | – | – | 1 | 1 | – |
  | Cost model | 66 | 70 | 87 | 73 | 117 | 69 | 55 | 37 | 13 | 26 |

  - Units keep their curve.
  - Some new action prices look wrong. "Draw 3 cards" went from 2 to 5 mana and "deal 2 damage
    to all enemy units, draw 2" from 2 to 10. Going the other way, "your units get +1/+1 for each
    of your Knight units (up to 5)" went from 3 to 1.
- **Round 0,** with the same settings as `set_1000_ccm`'s:

  | Prices | Effective decks | Effective classes | Top class | Best deck vs the field | Class means | Cards used |
  |---|---|---|---|---|---|---|
  | Hand prices | 3.6 | 1.9 | 69% | 81.1% | 28.2–72.4% | 26% |
  | Cost model | **13.0** | **5.0** | **22%** | **61.1%** | **41.8–55.4%** | 29% |

  - **At hand prices, cheap removal and draw rule.**
    - Frost takes 69% of the mix and Bog 30%.
    - Frost's top deck holds 19 actions: 9 at 1 mana, 7 at 2 and 3 at 3.
    - The mix's decks average 8 one-mana and 6 two-mana actions each.
  - **At learned prices every class but Glow is in the mix,** at 17–22% each.
    - The top deck (Bog, 18%) is 25 units and 5 cheap actions.
    - The mix's decks average 1.2 actions at each of 1, 2 and 3 mana, and fewer above.
  - **Glow is the weak class here** (41.8%, none in the mix), as it was the hard class in play on
    `set_1000_ccl`.
  - The best deck at learned prices (61.1%) is already near the loop's 60% target, before any round.
    That is the best start so far: `set_1000_ccm` round 0 had 8.2 effective decks, best deck 66.7%.

### Going first on the part-3 set, and v11 (2026-12-08, `set_2000_p3m`)

**Going first** (`scripts.experiments first`, 300 random deck pairs, each deck going first once:
600 games a row, about ±2 points):

| Second player gets | Heuristic | v10 | Mean |
|---|---|---|---|
| 3/5 cards, 1 spore (the rule until now) | 55.3% | 56.3% | 55.8% |
| 3/4 cards, 1 spore | 57.3% | 65.2% | 61.3% |
| 3/5 cards, 0 spores | 62.5% | 63.5% | 63.0% |
| 3/5 cards, 2 spores | 46.8% | 46.0% | 46.4% |
| **3/6 cards, 1 spore** | 53.5% | 47.7% | **50.6%** |

The second player now starts with 6 cards (`GameConfig.opening_hand`). The experiment's variant
labels were stale (three of five were the same rules) and are fixed.

**v10 on the new set** (400 paired games; search is `--search`, within a turn; 5 opening cards):

| | Random decks | Round-0 elite decks (top 10 a class) |
|---|---|---|
| v10 vs heuristic | 70.0% | 69.5% |
| v10 + search vs heuristic | 88.0% | |
| v10 + search vs v10 | 71.3% | |

**v11:** v10 fine-tuned for 300 iterations on `set_2000_p3m` with the 6-card rule (`--init
models/tcgnet_v10.pt --seed 5`), about 1 h. Half of each side's decks come from round 0's map
(437 elites; `--decks`, `--deck-share 0.5`, new). Log `PythonServer/data/train_v11.log`;
400 paired games under the new rule (logs `data/bench_v11_p3m*.log`):

| | Random decks | Round-0 elite decks |
|---|---|---|
| v10 vs heuristic | 72.2% | 72.5% |
| v11 vs heuristic | 76.0% | 77.5% |
| v11 vs v10 | 51.5% | **55.8%** |

- **v11 is a little better, mostly on elite decks** (55.8% is about 2.3 standard errors), the decks
  the metagame table is made of. v11 judges the part-3 loop.
- **Search still finds much better play within a turn** (71% against the raw policy). The tables
  are judged by the raw policy, so they are only as good as its play.

### The part-3 loop with v11 (2026-12-09, `set_2000_p3m`)

Six rounds from `set_2000_p3m`, with v11 and the 6-card rule, and the same settings as the
`set_1000_ccm` loop (`--games 20 --population 36 --search-budget 1500 --round0-budget 2500`, the
`set_1000_cjpt_v8b` surrogate, 8 workers). Out `data/price_loop/set_2000_p3m_v11_loop/`, log
`PythonServer/data/price_loop_p3m_v11_loop.log`, about 7 hours. The loop changed 418 cards.

| Round | Effective decks | Effective classes | Top class | Best deck vs the field | Class means | Cards used |
|---|---|---|---|---|---|---|
| 0 (start) | 8.9 | 3.1 | 59% | 68.7% | 38.6–60.9% | 13% |
| 1 | 10.1 | 2.8 | 64% | 67.9% | 39.7–60.9% | 12% |
| 2 | 11.0 | 4.6 | 37% | 67.8% | 40.0–55.8% | 10% |
| 3 | 7.5 | 3.8 | 37% | 71.9% | 43.6–53.8% | 9% |
| 4 | 11.0 | 3.8 | 36% | 64.5% | 43.1–54.2% | 11% |
| 5 | 7.4 | 2.5 | 64% | 67.8% | 46.5–53.8% | 9% |
| 6 | 11.3 | 3.8 | 37% | 63.8% | 43.1–55.3% | 8% |
| Final prices | **12.3** | **4.1** | **32%** | **62.1%** | **44.0–54.3%** | |

- **Round 0 is worse than v10's** under the old rule (8.9 effective decks and a 68.7% best deck,
  against 13.0 and 61.1%). v11 finds stronger decks, and Frost leads (60.9%).
- **The loop brings it back but stops short of the target:** a 62.1% best deck, not under 60%,
  and class means 44.0–54.3% (`set_1000_ccm`'s loop ended at 58.5% and 48.4–51.3%).
- **Final mix:** Bog 32%, Meadow 31%, Ember 25%, Frost 6%, Glow 5%, Moss 0%. Moss is now the
  weakest class (44.0%), and Glow is level (50.1%).
- **Few cards are used:** 8–13% of the set per table. A 36-deck table can't hold much more of a
  2,000-card set, so this is a limit of the table, not a sign of dead cards.

**Four more rounds** (`--resume data/price_loop/set_2000_p3m_v11_loop`, that loop's surrogate, the
same settings; out `data/price_loop/set_2000_p3m_v11_loop_r10/`, log
`PythonServer/data/price_loop_p3m_v11_loop_r10.log`, about 2½ hours awake):

| Round | Effective decks | Effective classes | Top class | Best deck vs the field | Class means |
|---|---|---|---|---|---|
| 7 | 13.9 | 3.4 | 47% | 62.0% | 44.6–55.6% |
| 8 | 15.3 | 3.1 | 62% | 60.9% | 45.4–54.2% |
| 9 | 12.9 | 4.3 | 38% | 63.6% | 45.8–52.9% |
| 10 | 7.3 | 3.1 | 61% | 66.9% | 47.6–55.4% |
| Final prices | **14.8** | **5.1** | **28%** | **57.5%** | **47.0–52.0%** |

- **The target is met:** the best deck wins 57.5% against the field, under 60%. This is the
  best final table so far (`set_1000_ccm`'s loop: 13.9 effective decks, 58.5%, 48.4–51.3%).
- **Every class is in the mix:** Meadow 28%, Frost 25%, Ember 20%, Glow 15%, Moss 8%, Bog 4%.
  Moss is back to level (50.0%), and Bog is now the lowest class (47.0%).
- The rounds still swing (round 10's table had 7.3 effective decks), so the final table, played
  after the last reprice, is the one to judge by.

**Home jobs only** (`scripts.retag_jobs`, 2026-12-09): the final set re-tagged so each class's
units have only its two home jobs, `set_2000_p3h`. 276 class units moved (30–56 a class), each to
the home job its class had fewer of, so each class's two jobs are now within one unit of even.
Names follow the job; stats and costs stay. 100 of the moved units had an ability about their own
job, which moved with them. 57 more class cards had an ability about a job outside their class
(Meadow 21, Glow 16, Ember 9, Moss 5, Bog 3, Frost 3), such as Moss's "Sailor cards you play cost
1 less"; that job moved to a home job too.
- **With two jobs, abilities that differed only by job collide:** 70 class cards repeated an
  ability their decks could already have (Moss 17, Meadow 16, Glow 12, Ember 11, Bog 7, Frost 7),
  such as two Meadow units with "your other Beekeeper units get +1 health" (one was Postman). Most
  were "+1 power for each X while attacking". Each repeat after the first got a new ability under
  its class's tilt (job forced, only home jobs, no repeats; all 70 on the first try) and was priced
  by the set's cost model (`cost_p3_v10_j`, six passes over those cards only).
- **Four loop rounds on it** (`--resume data/price_loop/set_2000_p3h_start`, which is r10's final
  table pointed at `set_2000_p3h`; r10's surrogate and the same settings; out
  `data/price_loop/set_2000_p3h_v11_loop/`, log `PythonServer/data/price_loop_p3h_v11_loop.log`,
  about 2 hours):

| Round | Effective decks | Effective classes | Top class | Best deck vs the field | Class means | Cards repriced |
|---|---|---|---|---|---|---|
| 1 | 17.2 | 4.2 | 47% | 60.0% | 47.1–56.4% | 202 |
| 2 | 22.3 | 4.3 | 33% | 57.0% | 45.8–53.0% | 234 |
| 3 | 19.7 | 4.2 | 31% | 58.4% | 43.2–54.4% | 68 |
| 4 | 21.7 | 4.3 | 31% | 58.9% | 45.6–53.8% | 157 |
| Final prices | **17.0** | **3.5** | **41%** | **58.3%** | | |

- **The re-tag didn't break the balance:** every round's best deck is at or under 60%, and the
  tables are wider than before the re-tag (17–22 effective decks against 7–15 in rounds 7–10).
  The final table keeps the target (58.3%, r10 had 57.5%) with more effective decks (17.0 against 14.8).
- **But fewer classes share the mix:** Meadow 41%, Bog 39%, Frost 10%, Ember 8%, Glow 1%, Moss 1%
  (3.5 effective classes, r10 had 5.1). Moss is the weakest class in every round (43–47%), so
  home jobs only may have cost Moss more than the others. Glow averages 52–53% and holds 21–31% of
  the mix in rounds 2–4, yet is almost absent from the final mix, so the class picture still swings
  from table to table. 9% of the set is used.

### A fresh search against the p3h loop's final mix (2026-12-09, v11)

Does the loop's final table on `set_2000_p3h` hide a deck it missed? A per-class MAP-Elites search
from scratch (`scripts.map_elites --against .../final.json`: 16 opponents drawn from the final mix,
CVT axes, 200 cells a class), played by v11 and screened by the loop's surrogate: 10,000 evaluations
(320,000 games in 7,463 s; 928 elites, 77% coverage, best +14.8). Its top 10 elites per class then
played the final table's 36 decks (`scripts.metagame --against`, 20 games a pair, 43,200 games in
836 s). The table's own best deck wins 58.3% against its decks and 51.7% against its mix.

| Class | Best fresh deck vs the table's decks | vs the mix |
|---|---|---|
| Bog | **62.9%** | **61.3%** |
| Moss | 59.2% | 56.3% (another deck) |
| Frost | 51.2% | 48.5% |
| Meadow | 49.4% | 48.1% |
| Glow | 45.0% | 41.5% |
| Ember | 42.8% | 41.2% |

- **The loop missed a Bog deck:** 62.9% against the table and 61.3% against the mix, about 10 points
  above anything in the mix. 4 of the 60 fresh decks beat the table's best (58.3%).
- **Moss is stronger than the loop's tables said:** three fresh Moss decks win 58–59% against the
  table, though Moss was the weakest class in every round (43–47%) and 1% of the final mix. The
  loop's short best responses (1,500 evaluations, started from the population) didn't find them.
- As on `set_1000_cjp` (2026-11-21), a long fresh search finds stronger decks than the loop's best
  responses, so the loop's final numbers flatter the set. This search ran on `set_2000_p3h`,
  before the curve fill.
- Archive `data/elites/set_2000_p3h_vs_final.json` (+ `.history.json`); table
  `data/metagame/set_2000_p3h_vs_final.vs_final.tcgnet_v11.json`; logs
  `PythonServer/data/map_elites_p3h_vs_final.log`, `metagame_p3h_vs_final.log`.

### Filling the cheap end of the curve (2026-12-09, `set_2000_p3c`)

The part-3 set had 3% of its cards at 1 mana and 13% at 2, but the final mix's decks spend 8.6% of
their slots on 1-mana cards and 27.8% on 2-mana ones: players would find little to build a curve
from. The causes, from the generated set (`set_2000_p3`, 15% at 1 mana) to the loop's:
- **Generation:** of 124 units drawn at a 1-mana starting cost, 56 rose to 2–4 because their
  ability didn't fit; a 1-mana plain neutral can only be a 1/1 after the neutral tax, so only one
  exists and other 1-mana plain draws were duplicates, redrawn at other costs.
- **The cost model's pricing only raises units:** a strong unit loses stats, and at 1 mana it has
  none to lose, so it gains a mana; nothing lowers a unit's cost. 1-mana units went 69 → 32.
- **Actions spread up the curve:** hand prices put 236 actions at 1 mana; the cost model's steep
  action prices moved them to every cost (66 left at 1), and the loop's group scales to 24.

`scripts.fill_curve` (`src/cards/curve.py`) fills each pool's (each class's, and the neutrals')
1- and 2-mana shortfall against a target curve (1: 10%, 2: 20%, 3: 18%, 4: 15%, 5: 12%, 6: 9%,
7: 7%, 8: 4%, 9: 3%, 10: 2%), taking cards from the dearer costs above target in proportion to
their excess, the least used first (in each class's fittest quarter of the elites of the p3h loop's
four round maps). Each is drawn again as a new card of its class, styles, kind, job and species:
a unit at the new starting cost, an action set to the new cost and picked, out of 12 draws, as the
one the set's cost model (`cost_p3_v10_j`) finds fairest there. The new cards are then priced by
that model, and any that lands at another cost is drawn again (up to 6 rounds).
- **288 cards replaced** (Neutral 180, Bog 27, Ember 22, Moss 21, Frost 20, Meadow 12, Glow 6);
  239 landed at their target cost. The curve went from 1: 3%, 2: 13%, 3: 17%, 4: 17%, 5: 15%,
  6: 12%, 7: 10%, 8: 6%, 9: 5%, 10: 3% to 1: 8%, 2: 20%, 3: 18%, 4: 15%, 5: 12%, 6: 9%, 7: 8%,
  8: 4%, 9: 3%, 10: 2%.
- With actions picked by hand price only, 92 of 141 actions landed at 3–10 mana once the model
  priced them; picking by the model's own verdict fixed that. The pick favours the actions the
  model rates cheapest, so it may also pick ones it underrates (such as a 1-mana "summon a 3/1 for
  each other card you played this turn"): the loop's per-card fixes are the check.

**Four loop rounds on `set_2000_p3c`**, starting from the p3h loop's final table with the fresh
search's 10 best decks added (the six that won at least 53% against that table, Bog and Moss, and
each other class's best; the start table's 10 least played decks made room). Same settings as
before (v11, 20 games a pair, population 36, 1,500-evaluation best responses, the p3h loop's
surrogate); out `data/price_loop/set_2000_p3c_v11_loop/`, log
`PythonServer/data/price_loop_p3c_v11_loop.log`, about 2 hours.

| Round | Effective decks | Effective classes | Top class | Best deck vs the field | Class means |
|---|---|---|---|---|---|
| 1 | 11.8 | 2.7 | 66% (Bog) | 63.6% | 40.8–55.0% |
| 2 | 18.4 | 3.8 | 33% | 59.7% | 39.8–56.8% |
| 3 | 22.1 | 4.6 | 34% | 58.0% | 47.6–55.9% |
| 4 | 11.9 | 4.1 | 46% (Frost) | 61.8% | 47.1–56.5% |
| Final prices | **17.4** | **5.5** | **26%** | **59.4%** | |

- **The fresh decks shake the table up, and the loop absorbs them:** the strong Bog deck takes 66%
  of round 1's mix, as the fresh search said it would, and two rounds of repricing bring the best
  deck back under 60%. Moss, the weakest class on p3h, is the strongest class in rounds 1–3.
- **The final table is the best spread of classes so far:** Meadow 26%, Moss 23%, Ember 19%,
  Bog 15%, Frost 9%, Glow 7% (5.5 effective classes; p3h's final had 3.5 and a 58.3% best deck).
  Glow is the weakest class in every round (40–48%).
- **The curve holds:** 9% of cards at 1 mana and 19% at 2 after the loop (8% and 20% before it);
  31 of the 288 new cards moved, about as many down as up. The final mix's decks put 13% of their
  slots at 1 mana and 29% at 2.
- **The new cards don't carry decks:** they are 7.6% of the final mix's deck slots against 14.4%
  of the set, and neither per-card nerf (Murk Gossip, Inkcap Postman) hit one.

### A fresh search against the p3c loop's final mix (2026-12-09, v11)

The same check as on p3h: a per-class MAP-Elites search from scratch against 16 opponents drawn
from `set_2000_p3c_v11_loop/final.json`'s mix (CVT axes, 200 cells a class, v11, the loop's
surrogate): 10,000 evaluations (320,000 games in 6,447 s; 948 elites, 79% coverage, best +10.3).
Its top 10 elites per class then played the final table's decks (20 games a pair, 43,200 games in
761 s). The table's own best deck wins 59.4% against its decks and 51.6% against its mix.

| Class | Best fresh deck vs the table's decks | Best vs the mix |
|---|---|---|
| Moss | 59.0% | 56.8% |
| Meadow | 57.4% | 53.1% |
| Frost | 56.9% | 56.5% |
| Ember | 51.5% | 51.8% |
| Bog | 48.5% | 45.9% |
| Glow | 48.5% | 43.7% |

- **The loop holds this time:** none of the 60 fresh decks beats the table's best (59.4%); the best,
  a Moss deck, wins 59.0%. On p3h the same search found a Bog deck 4.6 points above the table's best.
- A few fresh decks beat the mix itself by more than its own decks do (Moss 56.8%, Frost 56.5%
  against 51.6%), so the mix's equilibrium isn't exact, but no deck breaks the 60% target.
- **Glow and Bog are the weak classes:** their best fresh decks win under 49% against the table,
  matching Glow's place in every loop round. Bog fell from the strongest class on p3h to among the
  weakest after the loop's group prices.
- Archive `data/elites/set_2000_p3c_vs_final.json` (+ `.history.json`); table
  `data/metagame/set_2000_p3c_vs_final.vs_final.tcgnet_v11.json`; logs
  `PythonServer/data/map_elites_p3c_vs_final.log`, `metagame_p3c_vs_final.log`.

### The cost model retrained on `set_2000_p3c`'s own games (2026-12-14)

Playing p3c, Murk Whim ("deal 2 to a chosen enemy unit; if it's defeated, draw 2") felt far too
dear at 8 mana. The set's cost model (`cost_p3_v10_j`) had moved it from its hand price, 1, to 7 (the
most six passes allow), and the loop's damage and draw groups took it to 8; its two copies in other
classes went the same way. Was that the model or its data? The old model learned from games on the
hand-priced set, where nearly every action cost 1 to 3, so it had no evidence about these cards at
7 or 8. The same recipe on p3c after the loop: 60,000 pairs from the fresh search's archive played
by the heuristic, three jittered copies at 20,000 pairs each (`models/cost_p3c_h_j.pt`, 86–91%
explained), then a fine-tune on 8,000 pairs and one jittered copy at 4,000 played by v11
(`models/cost_p3c_v11_j.pt`, 93–95% on the set, 86–88% on the copy). About 50 minutes in all;
log `PythonServer/data/cost_retrain_p3c.log`.

| Card (cost now) | Old model's fair cost | Retrained, heuristic | Retrained, v11 |
|---|---|---|---|
| Murk Whim, Charcoal Barrage, Frost Barrage (8) | 7 | 2 | 3 |
| Hoarfrost Pummel, Cinder Pelting, Mire Ambush (8) | 7–8 | 2 | 3 |
| Peat Ritual, Kindling Thump (8) | 7 | 3 | 3 |
| Ash Barrage, random target (6) | 7 | 3 | 3 |
| Ash Pummel: deal 2, draw 1 a card in hand (3) | 4 | 2 | 3 |
| Fen Pummel: deal up to 4, draw 2 (2) | 2 | 2 | 3 |

| Actions at | 1–3 mana | 4–6 | 7–10 | Mean \|surplus\| | Over +1 / under −1 |
|---|---|---|---|---|---|
| Old model, mean surplus | +0.18 | +0.23 | +0.23 | 0.61 mana | 76 / 26 |
| Retrained on v11's games | +0.44 | −0.85 | −1.77 | 1.13 mana | 124 / 206 |

- **The data was the problem, not the model's design:** on games where these cards cost 8, the
  model puts them at 3, as play suggested, and its prices are consistent again (Fen Pummel, the
  stronger card, no longer costs a third of Murk Whim).
- **Dear actions are overpriced across the set:** −1.8 mana on average at 7–10 and −0.9 at 4–6,
  while cheap ones are slightly underpriced. The old model's prices looked fair only by its own
  reading of the hand-priced games.
- The lesson is the one PPO's design encodes: a model trained on one set of prices can't be trusted
  far from them. The new model's "fair at 3" is itself a reading from games at 8, so prices should
  move a bounded step per round of fresh games, with the model retrained between steps.

### Pricing `set_2000_p3c` in steps with fresh games between them (2026-12-14, v11)

The cost model in a trust region (`src/cards/price_steps.py`, `scripts.price_steps`): four members,
each trained from scratch on its own bootstrap copy of p3c's heuristic games and jittered copies,
then fine-tuned on v11's (members started from one trained model barely disagreed: spread 0.10
mana on actions, against 0.27 from scratch). Each step a card moves by the members' mean surplus
less their spread, at most 1 mana or 2 stat points; then 4,000 fresh pairs (archive history plus
2,000 random decks) are played by v11 at the new prices, the members predict them, then fine-tune
on them. Four steps, 50 minutes; out `data/price_steps/set_2000_p3c/`, log
`PythonServer/data/price_steps_p3c.log`.

| Step | Cards moved | Actions' mean \|surplus\| (spread) | Units' (spread) | Fresh games explained, before / after training | Spread of pair results (Brier at 50%) |
|---|---|---|---|---|---|
| Start | | | | | 0.058 |
| 1 | 1,116 | 1.06 mana (0.27) | 1.56 points (0.56) | 55% / 68% | 0.052 |
| 2 | 618 | 0.63 (0.28) | 0.89 (0.53) | 33% / 52% | 0.049 |
| 3 | 473 | 0.49 (0.29) | 0.72 (0.48) | 26% / 44% | 0.046 |
| 4 | 479 | 0.41 (0.29) | 0.73 (0.46) | 25% / 41% | 0.044 |

| In each step's games | Start | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| Win rate per extra unit (for an action) | +1.05 | +0.87 | +0.92 | +0.75 | +0.41 |
| Win rate per extra 7+ mana card | −1.79 | −0.55 | +0.25 | +0.88 | +1.32 |
| Actions at 7–10 mana | 86 | 62 | 46 | 38 | 21 |

- **Murk Whim** (and its two copies) goes 8 → 7 → 6 → 5 → 5 and stops: −2.5 ± 0.25 mana at step 1,
  −0.6 ± 0.08 at step 4. The retrained model's one-shot reading (fair at 3) overshot, as expected
  from a reading made at 8. Fen Pummel goes 2 → 3.
- **Actions settle:** the mean surplus falls from 1.06 to 0.41 mana, and moves fall from 352 to 56.
- **The set gets more balanced by the games themselves,** not just by the model: pair results sit
  closer to 50% every step (0.058 → 0.044). "Explained before training" falls for the same reason:
  less spread to explain, while the Brier score stays about 0.040.
- **Units are drained, with the games' backing:** units lose 1.2 stat points on average (class
  and neutral alike), and the advantage of a unit over an action falls from +1.05 to +0.41.
- **The dear end overshoots:** dear cards go from too weak (−1.8 points each) to too strong (+1.3),
  as 7+ mana actions fall from 86 to 21 cards; step 4 turns to nerfing dear units (126 of its 404).
  The data lags the prices by one step, so a bounded step still overshoots where many cards move the
  same way at once.

**Three damped steps on from step 4** (`--resume --damping 0.5 --max-points 1`: a card moves only
when the members agree on a full mana or stat point, a unit at most one point a step; 37 minutes,
log `PythonServer/data/price_steps_p3c_resume.log`):

| Step | Cards moved | Actions' mean \|surplus\| | Units' | Fresh games explained, before / after | Win rate per extra unit | Per extra 7+ mana card | Spread of pair results |
|---|---|---|---|---|---|---|---|
| 5 | 83 (77 units nerfed) | 0.41 mana | 0.63 points | 29% / 41% | +0.30 | +1.35 | 0.046 |
| 6 | 74 (71) | 0.40 | 0.67 | 32% / 43% | +0.42 | +0.96 | 0.043 |
| 7 | 75 (70) | 0.43 | 0.65 | 34% / 40% | +0.25 | +1.22 | 0.044 |

- **Actions have settled:** 2 to 5 move a step; Murk Whim stays at 5, Fen Pummel at 3.
- **Units are still nerfed about 70 a step, one way,** and the games still back it, weakly: a unit
  over an action is worth +0.25 to +0.4 points of win rate (+1.05 at the start).
- **The dear-card edge is real but not per card:** among searched decks only, each 7+ mana card
  is worth +1.2 to +1.8 points at steps 4–7, while a higher mean cost loses (−0.6 to −2.2 points
  a mana). One or two finishers win and many lose: a deck-level curve effect, which a model that
  sums per-card values can't price, so the members don't move dear cards back up.
- Pair results stop getting closer to 50% after step 4 (0.044 to 0.046): this is about as far as
  per-card pricing goes on this set.

**Four price-loop rounds on step 7** (`set_2000_p3s`: step 7 renamed; from the p3c loop's final
decks and mix, the same settings as the p3c loop: v11, 20 games a pair, population 36, 1,500
evaluations a best response; about 2 hours, log `PythonServer/data/price_loop_p3s_v11_loop.log`,
out `data/price_loop/set_2000_p3s_v11_loop/`):

| Round | Effective decks | Effective classes | Top class | Best deck vs the field | p3c loop's best deck |
|---|---|---|---|---|---|
| 1 | 4.5 | 3.9 | 46% | 71.1% | 63.6% |
| 2 | 12.5 | 5.1 | 33% | 62.9% | 59.7% |
| 3 | 3.9 | 2.6 | 51% | 77.8% | 58.0% |
| 4 | 5.6 | 3.4 | 41% | 68.2% | 61.8% |
| Final | 8.9 | 5.6 | 28% (Meadow) | 63.2% | 59.4% |

| Final table | p3c loop | p3s loop |
|---|---|---|
| Effective decks | 17.4 | 8.9 |
| Cards used | 14% | 11% |
| 7+ mana cards in a deck (mix-weighted) | 2.1 | 5.3 |
| Mean cost of a deck's cards | 3.35 | 4.12 |
| Murk Whim | 8 mana | 5 |

- **Stepwise pricing made the metagame worse, not better:** the rounds swing further (one class
  takes half the mix in round 3, with a 77.8% deck) and the final table is narrower, with the best
  deck further from 50%. Classes end about as even (5.6 effective; Frost and Ember weakest at 10%).
- **The decks went dear:** the final mix plays 5.3 cards of 7+ mana a deck, against 2.1 on p3c,
  mostly big units the steps had already nerfed (Fly-agaric Beekeeper 10/9 → 8/7 at 7 mana is in
  over half the mix). Nerfing units across the board about 70 a step made cheap units worse
  against dear ones, and the deck-level edge of dear cards, which the cost model can't see,
  decided the metagame.
- So per-card steps fixed the single cards the model was sure of (Murk Whim, overpriced actions)
  but shouldn't run on unchecked: three or four steps, then the loop, or a cost model that sees
  the deck's curve.

## A curve term in the cost model (2026-12-14)

`--curve` (`cost_model.CostModel(curve=True)`, `card_value.CurveNet`) adds a value for each deck's
mana curve (its share of cards at each cost, 11 bins, a 32-unit MLP) to the sum of its cards' values.
A card's price then includes its cost's marginal on the curve: the change when one card of that cost
replaces an average card, averaged over the decks in the games. Trained as the flat model (heuristic
data and three jittered copies from scratch, then v11's games on p3c, its jittered copy and steps
1–6 at lr 3e-4), judged on step 7's 4,000 pairs, which neither saw (log
`PythonServer/data/cost_curve_fit.log`; `models/cost_p3c_{h,v11}_{curve,flat}.pt`):

| Held-out step 7 | Flat | Curve |
|---|---|---|
| Heuristic only: explained | −45% | −46% |
| + v11's games: explained | 35% | 40% |
| Brier (50%: 0.0441, floor 0.0294) | 0.0389 | 0.0382 |

The curve it learned, on the p3c loop's final decks, swapping 3- and 4-drops for 8-drops (stat
points for the whole deck, against the mix's own curves, 2.1 dear cards on average):

| 7+ mana cards | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|---|
| Curve value | −0.07 | +0.01 | +0.01 | −0.06 | −0.18 | −0.34 | −0.54 | −0.76 | −1.01 |

- **The shape is the one the step results pointed to:** one or two finishers are best, more hurt,
  and the loss grows with each one.
- **But it's small:** eight dear cards cost the deck about one stat point in all (about 1% of win
  rate), and the marginal a card's cost adds is within ±0.4 points at every cost.
- **Dear cards are a little cheap card by card, under both models:** on step 7, cards of 7–10 mana
  are +0.3 points above the average card (flat +0.29, curve +0.31), and those of 1–3 mana are about
  even (−0.05 and −0.14). This fits the p3s loop's decks going dear, and spare mana late in a game
  when played by hand. So the swing to dear decks is the cards being good, not a curve effect that
  per-card pricing missed.

## Abilities that add nothing: cost-model worth against firing (2026-12-16)

Can the cost model find abilities that could go? Each unit ability's **worth** is the card's value
less the same card without it, in stat points, by the four step-pricing members
(`data/price_steps/set_2000_p3c/member_*.pt`, on `set_2000_p3s`, the p3s loop's final prices); the
curve model agrees (correlation 0.89). **Firing** comes from `scripts.experiments fire --per-card`
(new): 3,000 deck pairs of v11 self-play on random class decks (6,000 games, 126,024 ability plays,
median 94 plays a card), and a card fired if any effect of it hit something at least once while it
was in play (`data/fire/set_2000_p3s.tcgnet_v11.json`, log `PythonServer/data/fire_p3s.log`).

| 1,083 units with an ability | Cards |
|---|---|
| Worth under 0.5 points with confidence (mean + spread), drawbacks (decay) left out | 227 |
| Triggered, 10+ plays | 853 (median fire rate 34%) |
| … low worth / the rest: median fire rate | 21% / 38% |
| Low worth and firing under 25% | 97 (73 of 20+ words; 35 in the final table's decks) |
| Statics with low worth (firing doesn't apply) | 52 of 214 |

- **The two signals agree:** worth and fire rate correlate +0.51 over triggered abilities, so the
  cost model's low readings are mostly abilities that rarely happen, not misreadings.
- **The flagged 97 are mostly long, narrowed triggers:** "if you have 3 or more other Beekeeper
  units", "if you've played 2 or more other cards this turn", "whenever another of your units gets a
  lasting bonus" (that trigger fires 12% of the time, 5% narrowed). By effect they spread across
  groups (modify_stat and grant_keyword 14 each, remove_damage and heal_hero 12).
- **What it means for the generator:** the narrowing budget counts one condition, but a condition on
  a rare trigger is still two narrowings in effect. A trigger's own rarity (measurable once, per
  trigger, from these games) could count against the budget, and long texts could have a word budget.

**Stripping the 97 (2026-12-16):** `set_2000_p3t` is the p3s loop's final set with those units'
abilities removed (36 neutral; Moss 20, Meadow 13, Ember 11, Glow 7, Frost 5, Bog 5) and only those
cards repriced, one trust-region pass of the members (`price_steps.step_prices`, at most 2 stat
points): 56 moved, mostly 1–3 points weaker, since many of the abilities cost the card value. More
passes see-sawed 23 cards by a point. The set has 401 plain units; 78 stat lines are shared (fine:
two plain twins read better than an ability that does nothing). Two loop rounds from the p3s loop's
final decks, same settings (log `PythonServer/data/price_loop_p3t_v11_loop.log`):

| Final table | p3c loop (4 rounds) | p3s loop (4) | p3t loop (2) |
|---|---|---|---|
| Effective decks | 17.4 | 8.9 | 15.0 |
| Effective classes | 5.5 | 5.6 | 4.2 |
| Top class | 26% | 28% | 37% (Ember) |
| Best deck vs the field | 59.4% | 63.2% | 59.6% |
| 7+ mana cards a deck | 2.1 | 5.3 | 3.8 |

Rounds: 6.0 effective decks and 70.0% in round 1, 11.5 and 62.4% in round 2. The final mix plays
about 2 stripped cards a deck. Moss (2.7% of the mix, the class that lost most abilities) and Bog
(0.7%, a class mean of 44.4%, the weakest in p3s too) have nearly dropped out: two rounds aren't
enough to tell whether the loop brings them back.

Two more rounds on p3t (from the loop's final, the same settings; log
`PythonServer/data/price_loop_p3t_v11_loop2.log`, out `data/price_loop/set_2000_p3t_v11_loop2/`):

| p3t round | Effective decks | Effective classes | Top class | Best deck vs the field |
|---|---|---|---|---|
| 3 | 14.7 | 4.7 | 41% | 62.1% |
| 4 | 16.7 | 5.4 | 25% | 61.4% |
| Final | **20.8** | 5.3 | 32% (Ember) | **56.7%** |

- **The best final table of the three sets:** more effective decks than p3c (20.8 against 17.4) and
  the best deck closest to 50% (56.7% against 59.4%), with classes about as even (5.3).
- **Bog came back** (15% of the mix, a class mean of 50.9% in round 4); Moss is still low (5%).
  Ember is the strongest class in every round (a class mean of 54%), so it leads the mix.
- The final mix plays 3.5 cards of 7+ mana a deck (p3c 2.1, p3s 5.3) and 1.8 stripped cards; it
  uses 14% of the set's cards. Only 2 nerfs in these rounds (Fly-agaric Tailor, Snowcap Tailor).


**Statics: how often they're on (2026-12-16).** Firing doesn't apply to statics, so
`scripts.experiments fire --per-card` now also records, for each static card, the turn ends it spends
in play and how many of them its modifier changes a unit (the condition holds and something matches),
and the plays in which it touched a fight (the attacker or defender is one it changes, during the
attack) or cut a card's cost. 3,000 deck pairs of v11 on `set_2000_p3t`
(`data/fire/set_2000_p3t.tcgnet_v11.json`, per static `data/fire/set_2000_p3t.statics.json`, log
`PythonServer/data/fire_p3t.log`):

| Statics on p3t | Cards | Median share of plays it touched a fight or a cost |
|---|---|---|
| Low worth (the 52) | 52 | 20% |
| The rest | 162 | 47% |
| … of the 52, "while you have 2 or more other [job] units, this unit has …" | 25 | 12% (1–22%) |
| … of the 52, the rest (lords, per-job attack bonuses, while damaged, discount) | 27 | 44% (16–91%) |

- **The job-count conditions are the rare ones:** the 1/1 and 2/1 bodies seldom see two other units
  of the job (off-job neutrals, such as an Explorer that counts Knights, 1–6%). They read like the
  stripped 97: a condition that rarely holds.
- **The rest are on but small:** the 7–8 mana "+1 power for each [job] unit when attacking" units
  touch a fight in 50–90% of plays, and the 2/1 health lords in 30–50%. Their low worth is a small
  effect, not a rare one.

## p3v: 122 abilities stripped, plain units priced as plain, a floor for cheap vanillas (2026-12-17)

`set_2000_p3v` is the p3s loop's final set with 122 unit abilities stripped: the 97 flagged above
and the 25 job-count statics. Three changes to how it's priced:

- **Why p3t's stripped cards sat low:** at 1 mana, 94% of abilities read as worth less than nothing
  (7–18% at other costs). The set had no vanilla 1-drops, so the members' "same card without its
  ability" was an extrapolation, and the 2-point trust region then held stripped cards below the line.
- **Harmless abilities:** `abilities.harmless` is true when every forced step helps its owner or
  hurts the other side ("may" and choose one are optional); in p3s everything is harmless but the
  16 decay cards. `CostModel.values` now floors a harmless unit at its value without the ability.
- **Stripped cards priced as plain units:** `price_steps.strip_abilities` keeps the cost and keywords
  and picks, with no cap, the stat total whose ensemble surplus is nearest zero. 61 cards moved.
- **A floor for cheap vanillas:** even so, the members rate a 1/1 for 1 at +1.3 stat points of
  surplus (2/1 +3.1, 1/2 +1.7), so every vanilla 1-drop came out 1/1 and 40 of 42 vanilla 2-drops
  too. `vanilla.vanilla_floor` gives a vanilla unit at 1 or 2 mana at least the hand-written line
  (2 × cost + 1 stat points, less the neutral tax), extra points leaning to the class's styles (power
  for aggro and swarm, health for fortress and control), seeded by the card's id. Every cost-model
  pass applies it last (`price_set`, `step_prices`, `strip_abilities`); only the loop's per-card fixes
  go below it. 54 cards raised: vanilla 1-drops are now 8 × 1/2 and 5 × 2/1, 2-drops 3/1, 1/3, 2/2,
  2/3, 3/2, 4/1 and 1/4.

Six loop rounds from the p3s loop's final decks, same settings as p3t (logs
`PythonServer/data/price_loop_p3v_v11_loop.log` and `_loop2.log`, out `data/price_loop/set_2000_p3v_v11_loop/`
and `_loop2/`):

| Round | Effective decks | Effective classes | Top class | Best deck vs the field |
|---|---|---|---|---|
| 1 | 5.8 | 3.8 | 47% (Moss) | 68.0% |
| 2 | 12.6 | 5.3 | 24% (Bog) | 66.2% |
| 3 | 16.0 | 4.7 | 36% (Moss) | 62.3% |
| 4 | 10.2 | 4.3 | 45% (Ember) | 63.5% |
| Final prices after 4 | 10.8 | 4.6 | 39% | 61.5% |
| 5 | 11.7 | 3.6 | 55% (Ember) | 63.2% |
| 6 | 13.2 | 4.6 | 40% (Ember) | 61.2% |
| Final prices after 6 | 14.8 | 5.3 | 26% (Meadow) | 60.4% |
| p3t, final (4 rounds) | 20.8 | 5.3 | 32% | 56.7% |

- **Calmer after six rounds, still behind p3t:** the top class went Moss, Bog, Moss, Ember, Ember,
  Ember; the final table is Meadow 26%, Frost 25%, Ember 23%, Bog 12%, Moss 8%, Glow 6% (5.3 effective
  classes, as p3t), but 14.8 effective decks against 20.8 and a best deck of 60.4% against 56.7%.
- **Moss came back hard** (47% and 36% of the mix in rounds 1 and 3, from 5% in p3t): its cheap
  vanillas lean to health (1/2s, 1/4 for 2) and are its most played floored cards.
- **The cheap end is played, not dominant:** the final table's decks hold 9.7 cards of 1–2 mana
  (p3t 9.0), 2.4 floored cards and 3.9 of 7+ mana a deck (weighted by the mix). Nerfs: 8 in six
  rounds, one a floored card (Button Explorer, a 2-mana 1/3 to 1/1, which carried +8.1%).

**p3w: the floor at every cost (2026-12-17).** On p3v, vanilla 3-drops averaged 4.1 stat points, below
the 2-drops' 4.3. `vanilla.floor_line` now covers every cost: the hand-written line while it's below
cost + 3, then a point a mana (3, 5, 6, 7, 8, 9, …; neutrals a point less). A raised card keeps its
stats and gains the missing points by its class's lean, and cards the loop nerfed
(`notes["card_fixes"]`) are left as the games set them, in every cost-model pass too. On the p3v
loop's final prices, 20 cards rose (13 at 3 mana, 7 at 4; two nerfed cards kept): `set_2000_p3w`,
vanilla averages 3.0, 4.3, 5.4, 6.7, 8.2, 9.7, 11.6 from 1 to 7 mana. Two loop rounds from the p3v
loop's final decks (log `PythonServer/data/price_loop_p3w_v11_loop.log`, out
`data/price_loop/set_2000_p3w_v11_loop/`):

| Round | Effective decks | Effective classes | Top class | Best deck vs the field |
|---|---|---|---|---|
| 1 | 17.2 | 4.3 | 30% (Frost) | 59.8% |
| 2 | 16.8 | 3.8 | 34% (Meadow) | 61.9% |
| Final prices | 18.5 | 4.1 | 38% (Frost) | 57.6% |
| p3v, final (6 rounds) | 14.8 | 5.3 | 26% | 60.4% |
| p3t, final (4 rounds) | 20.8 | 5.3 | 32% | 56.7% |

- **More decks and a weaker best deck than p3v, nearly p3t's**, but fewer classes: the final mix is
  Frost 38%, Moss 26%, Meadow 25%, Ember 6%, Bog 4%, Glow 1%. The health-leaning classes (Frost and
  Moss are fortress, Meadow growth) gained most from the raised cheap bodies.
- Decks hold 10.2 cards of 1–2 mana, 0.4 vanilla 3-drops and 4.2 cards of 7+ mana. One nerf in two rounds.

Two more rounds (log `PythonServer/data/price_loop_p3w_v11_loop2.log`, out
`data/price_loop/set_2000_p3w_v11_loop2/`):

| Round | Effective decks | Effective classes | Top class | Best deck vs the field |
|---|---|---|---|---|
| 3 | 10.5 | 3.9 | 39% (Frost) | 63.1% |
| 4 | 17.2 | 5.3 | 27% (Glow) | 63.1% |
| Final prices | 15.8 | 4.9 | 32% (Ember) | 60.3% |

- **The classes came back, the decks didn't hold:** the final mix is Ember 32%, Glow 27%, Meadow 17%,
  Frost 12%, Bog 9%, Moss 3%, so the aggro classes that had fallen away now lead and Moss has fallen
  instead. Decks and the best deck are back to p3v's level (14.8, 60.4%). The table swings from round
  to round more than it settles. Three nerfs (Ember Letters, Shiitake Sailor, Portobello Sailor, all
  carrying an Ember deck); the vanilla curve is unchanged (3.0 to 11.6).

Rounds 5 and 6 (log `PythonServer/data/price_loop_p3w_v11_loop3.log`, out
`data/price_loop/set_2000_p3w_v11_loop3/`):

| Round | Effective decks | Effective classes | Top class | Best deck vs the field |
|---|---|---|---|---|
| 5 | 13.4 | 4.5 | 39% (Meadow) | 61.7% |
| 6 | 21.9 | 4.4 | 33% (Frost) | 59.1% |
| Final prices | 18.6 | 4.1 | 50% (Meadow) | 59.7% |

- **It doesn't settle; it orbits.** The final tables after 2, 4 and 6 rounds sit in a band (15.8 to 18.6
  decks, 57.6% to 60.3%, 4.1 to 4.9 classes), but the leading class rotates: Frost, then Ember, now
  Meadow at 50% (Glow 16%, Frost 15%, Moss 13%, Ember 5%, Bog 2%). Each round reprices over 200 cards,
  so group scales keep chasing whichever class led. One nerf (Turkey-tail Beekeeper).

Six damped rounds from round 6's prices (2026-12-18; log `PythonServer/data/price_loop_p3w_v11_damped.log`, out
`data/price_loop/set_2000_p3w_v11_damped/`): `--decay 0.75` (each round's step and cap are 0.75 of the last's: the
cap falls 0.2 → 0.047), `--dead-band-z 2` (a correlation must clear two standard errors over the round's decks,
2/sqrt(n − 3): 0.31 with 44 decks, against the fixed 0.15, about one) and `--average 3` (the final prices are the
geometric mean of the last three rounds'). The orbit came from noise passed as signal (with 36 decks a fixed band of
0.15 lets one-standard-error correlations through) and from a step that never shrank.

| Round | Step, cap | Groups moved | Cards repriced | Effective decks | Effective classes | Top class | Best deck vs the field |
|---|---|---|---|---|---|---|---|
| 1 | 0.5, 0.2 | 8 | 200 | 18.2 | 3.7 | 52% (Meadow) | 61.0% |
| 2 | 0.38, 0.15 | 2 | 3 | 17.0 | 4.3 | 48% (Meadow) | 61.8% |
| 3 | 0.28, 0.11 | 3 | 36 | 22.3 | 5.5 | 27% (Bog) | 58.3% |
| 4 | 0.21, 0.084 | 1 | 0 | 25.0 | 5.7 | 24% (Moss) | 56.5% |
| 5 | 0.16, 0.063 | 5 | 42 | 21.4 | 4.9 | 35% (Moss) | 57.9% |
| 6 | 0.12, 0.048 | 4 | 5 | 17.2 | 4.3 | 46% (Moss) | 61.9% |
| Final (averaged) | | 9 | 16 | **22.2** | 4.2 | 49% (Moss) | **55.6%** |

- **The prices settle.** Undamped rounds repriced 120 to 225 cards each; damped rounds 200, then 3, 36, 0, 42 and
  5. After round 3 no group's price changes direction. Three nerfs (Oyster Explorer, Thistle Muster, Porcini
  Postman).
- **The classes are the closest yet:** class means against the mix 48.1% (Frost) to 53.0% (Moss), a spread of 4.8
  points, against 9.3–11.3 for the undamped finals (p3t 9.9). The best deck against the field, 55.6%, is the lowest
  of any part-3 set (p3t 56.7%), with 22.2 effective decks (p3t 20.8).
- **The table still wobbles, the prices don't.** Round 4 repriced no cards, yet round 5's table differs (21.4 decks,
  Moss 35%): each round adds that round's best responses, and the smoothed equilibrium concentrates on the few best
  decks, so which class tops the mix is mostly which counter the search found. Moss tops the final mix at 49%
  with a class mean only 3 points above the field's; the mix's top-class share overstates a small edge.
- The repriced set is `cardsets/set_2000_p3wd.json` (282 cards differ from `set_2000_p3w`), its table's decks
  `data/elites/set_2000_p3wd_final.json`.

## The ring against six measures, in a search against the mix (2026-12-18, v11, `set_2000_p3t`)

One price-loop round's search, re-run for part 3's demo (`Blog/cvt_map_elites.py`): `scripts.map_elites
--per-class --axes cvt --cells 200 --against` the p3t loop's `final.json` `--from-table` (started from its 36
decks, which centres the measures on them, as a round does), v11, the loop's surrogate, 1,500 decks (48,000 games in
1,081 s): 399 elites, 33% of 1,200 slots, best +11.3 (Moss) against the table's own best +5.8. Each class sends 1–3
decks; Ember only its best (no other region within 2 points).

With measures v2 and a field from the mix, the six measures agree more than in the 2026-12-02 check (measures v1,
random fields): standardised over the run, they span 3.4 independent dimensions (was 4.8–4.9), the largest component
46% (was 31–32%). **The ring keeps 64% of their variance, and the best flat view (two principal components) 67%**:
the ring is nearly the best 2-D picture now, and any 2-D map still loses a third. Aggro and swarm go together
(+0.52), against control (−0.71 with swarm) and spells (control–spells +0.68).

### How flat the decks are, and how finely the map can tell them apart (2026-12-22)

The same run's 1,500 decks, each measure standardised over them. The best plane keeps 67% of the variance and three
dimensions 82%. Within a class its own best plane keeps 64–73%, and the planes differ: the shared one keeps only
40–57% of a class's variance. 160 of the decks were replayed twice against the same field with new seeds (32 games each):

- **What's off the plane is real:** 30% of the repeatable variance, and principal components 3 to 6 repeat at 0.80–0.87.
- **The measures repeat well,** 0.93–0.97, except aggro (0.72); fitness 0.70.
- **The regions are finer than the measurement:** a deck landed in the same one of the 200 regions 32% of the time.
  Fewer regions, or more games a deck, would make "the best deck of this region" firmer.
- Not tested: the ring map against the CVT map with the same budget and field.

### How the classes play in part 3's final metagame (2026-12-22, v11, `set_2000_p3wd`)

The final table's 36 decks against 16 drawn from its mix, 32 games each (`Blog/class_styles.py`). Class means, in
standard deviations from the 36 decks' mean; bold for the styles a class was built for:

| Class | Decks | Aggro | Swarm | Growth | Fortress | Control | Spells |
|---|---|---|---|---|---|---|---|
| Ember | 8 | **+0.1** | −0.6 | +0.1 | −0.1 | +1.1 | **+1.1** |
| Bog | 3 | −0.4 | −0.1 | −1.7 | −0.9 | **+1.6** | **+1.3** |
| Moss | 10 | +0.1 | +0.7 | **+0.1** | **+0.5** | −1.1 | −0.6 |
| Meadow | 5 | −0.7 | **+0.7** | **+0.2** | −0.1 | −0.4 | −0.8 |
| Glow | 5 | **+1.6** | **+0.6** | −1.0 | −1.5 | −0.4 | +0.1 |
| Frost | 5 | −1.2 | −1.6 | +1.3 | **+1.2** | **+0.1** | −0.7 |

Ember plays control rather than aggro, and Frost leans on growth more than control. Three to ten decks a class.
