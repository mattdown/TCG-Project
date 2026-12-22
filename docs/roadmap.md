# Roadmap

Open work only. When something lands, delete its item (git history keeps it), put any numbers in
[results.md](results.md), and record a decision where it constrains future work: in CLAUDE.md, or the
design doc it belongs to. The design is [technical-plan.md](technical-plan.md); part 2's plan is
[stage-2-research-plan.md](stage-2-research-plan.md).

Where things stand (2026-12-01): the engine runs rules v2 with generated ability cards, and the
class sets have six classes on a ring of play styles, each with two home jobs. The best agent
is `tcgnet_v8`; the server's AI searches within its turn. MAP-Elites (surrogate-assisted
with v8) finds each class's best decks; the price loop prices card groups from the metagame and
nerfs the cards that carry a dominant deck; the learned cost model values cards from matchups.
On a clean re-run (`set_1000_cr`, today's generator) the loop ended with the best deck at
62.1% and 4.0 effective classes (results.md, 2026-11-26); the server plays that set. The Unity
client plays all of it, with painted art and a GNN overlay. Blog parts 1 and 2 are published (part 2
on 2026-12-01: the method on `set_1000_cr`; tag `part-2` and its release with v8 as `tcgnet.pt`).

**The order (decided 2026-11-19):** the agent, the prices and the metagame depend on each other,
so they're iterated together, with the cheap parts inside and the expensive part outside. Prices
and the metagame loop many times with a fixed agent; the agent (hours a round) is retrained
rarely, and since it sees card features, not IDs, a fine-tune adapts it to repriced cards.
Pricing comes from the equilibrium, not from average decks, and repricing and double-oracle deck
building are one loop (`src/deck_search/price_loop.py`).

## Now: the part-3 set (blog part 3)

The method run on a bigger class set with the grammar as it is (no new mechanics; decided
2026-12-08): 200 cards per class and 800 neutrals, priced per set by a cost model trained on that
set's own games, then balanced by the loop. The aim is to prove the tools and write about them, not
to build a complex game, so the set gets pinned down soon. Steps, in order:

- [ ] **Price the set with its own cost model:** done once: `set_2000_p3m`, by
  `models/cost_p3_v10_j.pt`, starts round 0 at 13 effective decks with the best deck at 61%
  (results.md, 2026-12-08). Left: action prices that look too steep. Draw seems overvalued ("draw
  3" at 5 mana, 26 actions at 10), so check them in play and with the loop before trusting them. A
  model for every set is not needed: the generator keeps the hand prices unless given a model.
- [ ] **The agent:** v11 (v10 fine-tuned on `set_2000_p3m`, half elite decks) beats v10 56% on elite
  decks, but search within a turn beats the raw policy 71% (results.md, 2026-12-08). If tables look
  odd, a longer fine-tune or search in training (P4) comes before more balancing.
- [ ] **The final balance:** after ten rounds and the re-tag to home jobs only, four more rounds
  on `set_2000_p3h` end at a 58.3% best deck and 17.0 effective decks, but only 3.5 effective
  classes: Moss is the weakest class every round (43–47%) and Moss and Glow are nearly out of the final mix
  (results.md, 2026-12-09). A fresh 10,000-evaluation search against that mix found a Bog deck at
  62.9% against the table (61.3% against the mix) and Moss decks at 58–59%, which the loop's short
  best responses had missed: the loop needs longer or fresh searches before its numbers can be trusted.
  The set's cheap end was then filled (`set_2000_p3c`), and four rounds with the fresh decks added
  end at a 59.4% best deck, 17.4 effective decks and 5.5 effective classes, with Glow the weakest
  class. A fresh search against this mix found nothing above the table's best (59.0%, Moss), so the
  loop holds on p3c; Glow and Bog are the weak classes (best fresh decks 48.5%). Next: lift Glow and
  Bog, or call this set balanced for part 3.
- [ ] **The cost model in the loop, with a trust region:** built (`scripts.price_steps`, 2026-12-14).
  Seven steps on p3c (four full, three damped) settle actions (Murk Whim 8 → 5) and bring pair
  results closer to 50% until step 4; after that units drift down about 70 a step and dear cards
  keep a deck-level edge (one or two finishers win, many lose) that a sum of per-card values can't
  price (results.md, 2026-12-14). Four loop rounds on step 7 (`set_2000_p3s`) came out worse
  than on p3c (best deck 63.2% against 59.4%, 8.9 effective decks against 17.4): the decks went dear
  (5.3 cards of 7+ mana against 2.1), A curve term in the cost model (`--curve`)
  predicts held-out games a little better (40% explained against 35%) and finds the expected
  shape (one or two finishers best), but the effect is small: about one stat point for eight
  dear cards. Dear cards are about +0.3 points each, card by card, so the p3s loop's dear decks
  come from the cards being good. Open: whether p3s (dearer decks, wider swings) or p3c is part
  3's set, from play; with the curve model as the default for any later pricing.
- [ ] **Draw to a curve at generation:** the next generated set should reject draws whose cost falls
  off a target curve (`curve.TARGET_CURVE`), after pricing, instead of filling the cheap end after
  the loop; and the cost model's pricing should be able to lower a unit's cost.
- [ ] **Card ablations, near the final set:** take a kind of card out and check whether play and
  deckbuilding still look the same. Cards that change nothing can go.
- [ ] **Remove abilities that add nothing** (measured 2026-12-16, results.md): on p3s, 97 unit
  abilities are both worth under half a stat point to the cost model and fire under 25% of the
  times they're played, and 25 job-count statics ("while you have 2 or more other [job] units")
  matter in a fight in a median 12% of plays. `set_2000_p3t` strips the 97 (best table yet: 20.8
  effective decks, best deck 56.7%); `set_2000_p3v` strips all 122, prices stripped cards as plain
  units and floors cheap vanillas at the hand line (2/1s and 1/2s for 1): after six rounds 14.8
  decks, 5.3 classes and 60.4%, calmer but behind p3t. `set_2000_p3w` floors vanillas at every cost
  (each mana buys more stats): 18.5 decks and 57.6% after two rounds, but 4.1 classes (Glow 1%, Bog
  4%); after four, 15.8 decks, 4.9 classes and 60.3%; after six, 18.6, 4.1 and 59.7% (Meadow 50%): it
  orbited. Six damped rounds (steps shrinking, a dead band of two standard errors, prices averaged) settle
  it: 22.2 decks, best deck 55.6%, class means within 4.8 points. That set, `set_2000_p3wd` (decks:
  `data/elites/set_2000_p3wd_final.json`), is part 3's and the server's. Next at generation: count a rare trigger against the narrowing budget and add a
  word budget. (A minimum value at generation was tried and dropped 2026-12-08: it cut plausible
  statics only because of old hand scales.)
- [ ] **Cheap plain bodies in the cost model:** the members have seen almost no vanilla 1- and
  2-drops, so they rate a 1/1 for 1 above the line; `vanilla_floor` holds the hand line for now.
  Retrain on games with p3v's cheap vanillas and see whether the floor still binds.
- [ ] **One search, not two** (built 2026-12-02): round 0 of the price loop is the search against
  random decks. Left for the blog: a viability-map picture (each class's regions against its best,
  the ring as the projection).
- [ ] **Jobs that hold decks together:** deck search drifts off the home jobs (elites 54–59% on
  them, against 77% for random class decks). Weight mutations by the deck's focus jobs, as
  `NEUTRAL_PICK` does for neutrals, so a deck leaves its jobs only if that wins.

## Later: a stronger and faster agent (stage 2, plan section 6)

- [ ] **P4, search in training** (expert iteration), once P3 has trained on elite decks.
- [ ] **Faster learning:** the PPO update is now about 85% of an iteration (results.md, speed), and
  it's compute: more threads, MPS and bigger minibatches don't help. Options: a CUDA GPU, a
  smaller or cheaper model (fewer edge types or layers), or fewer epochs. No TPU / JAX work until
  the model is the bottleneck.
- [ ] **Faster model-played games:** batching the GNN across a worker's games made model-played
  searches and matchup tables 5× faster (29 games a second with 8 workers, results.md, speed). Still
  open: per-decision overhead outside the network (observe and encode about 0.7 ms, collate 0.3 ms)
  is now a bigger share; batching across a worker's jobs, not just within one, would raise the batch
  further; search agents (`--search`) still evaluate one game at a time.
- [ ] Actions are still a little weak (37% against vanilla swaps before v4; v4 50%): re-check
  once the loop prices them.
- [ ] **Merge `part2-agent` into `main`** once the Unity client is checked against it (v6b needs
  this branch's code). Optionally restore the Unity 6000.3.28 upgrade on `main` first.

## Deck search and classes, alongside

- [ ] **Classes, what's left** (the ring is built, plan 4G): enabler checks per class (every payoff
  has enough enablers, e.g. token payoffs and summoners, action_played and actions); put the
  class on the hero only (cards keep their aspect as data, not a network feature); the client
  (class on the hero, neutral grey).
- [ ] **A synergy measure for the enabler checks:** the deck surrogate's card swaps don't show
  synergy (job payoffs vary with the deck less than vanilla units; results.md, 2026-12-02). A
  second-order term in the learned cost model instead: each card also gets an "offers" and a
  "wants" vector, and a pair's synergy is one's offers times the other's wants. Enablers,
  payoffs and filler can then be counted per class, and pairs with synergy but no filter between
  them are synergies nobody wrote. Checked on the planted synergies (M0).
- [ ] **M0 / M1, planted synergies:** a planted-synergy benchmark, and does the search find the
  planted combos within a known budget? Re-evaluate elites on fresh games (their search scores
  are a maximum over noisy evaluations).
- [ ] Play-style space (plan 4H): generation → card statistics → play style; a synergy graph
  and community detection for emergent archetypes. A card's own style from a model shaped like
  the cost model (a deck's six measures as the sum of its cards'), set against the style the
  generator gave it: do cards play as designed? With the cost model it's a card designer's
  readout (price and style), a candidate for the game of our own.

## Card generation

Rule: general tests on the tree's shape, never rules about particular cards.

- [ ] **Growth check with v10** (results.md, 2026-12-04, v10): v10 sees each unit's stat changes and
  each ability's match count; re-run the growth check with it as the judge (does growth gain?).
- [ ] **Card mutations that get played** (stage-2-research-plan.md, I; results.md 2026-12-05 and
  12-06): neither `--mutate 4` run beats the baseline. The re-run with the body floor and buffs
  had the best round yet (round 4: 20 effective decks, top class 32%), then collapsed to one
  aspect_1 burn deck. Moved cards came back less often (22% in a top-10 elite next round, against
  31%), and only one per run reached the mix. Big class cards with abilities are still rare in
  played decks (0 to 3 a deck). Retune (one number a step) is still to build.
- [ ] **Cheap efficient actions break the loop** (results.md 2026-12-06 and 12-07): both mutate runs
  collapsed to one deck of 2-to-3-mana draw and damage actions. Built 2026-12-07:
  - second effects are priced (a card counts in every group it pays into, by price share);
  - a group that keeps hitting the cap may move up to 4× as far;
  - a dominance step raises the groups a deck that beats the population leans on, within each
    group's cap.

  On the re-run's saved tables, the burn deck's actions would cost 47 mana by round 4 instead of
  38. Left: a loop run to check (`set_1000_cc`, v10, the run's other settings unchanged). The deck
  surrogate's profile head is still trained on version 1 of the measures (see below).
  Re-measuring the starting prices of action draw and face damage (`experiments.py effects`) is
  the fallback.
- [ ] **Steer generation by play style** (results.md 2026-12-06 and 12-07, `scripts.style_drivers`):
  version 2 of the measures (stage-2 plan I2) is built and checked. Aggro and swarm are now read
  from the cards (R² 0.64 and 0.84), and opposite styles pull apart. Triggers, counts and
  conditions still weigh about nothing; they are rare (0.3 to 2% of cards). Next:
  - run the price loop with version 2;
  - retrain the deck surrogate's profile head on version 2 data;
  - update part 2's explainers (`Blog/playstyles_explainer.py`) to describe version 2;
  - then steer rewrites by the drivers (a class's tilt moved towards its weak styles') and make
    more synergy cards in class sets.

  Watch aggro and growth going together (+0.54). Crediting trigger fires to their style is the
  fallback if synergies still don't show.
- [ ] **A learned play-style space** (stage-2 plan H and I2): average the GNN's state embeddings
  over each deck's games, and check how well a linear map from them predicts the six readable
  measures. If it predicts them well, those measures are labelled directions in the learned space.
  After part 2.
- [ ] **Choose-one options that fit each other:** the sampler draws the second option as any
  effect, so most draws are lopsided and the quality test throws them away (88 choose-ones in a
  set of 1,000 before it, 36 after). Draw the second option's amount to match the first's price
  instead, so the spells style keeps its choices.
- [ ] Split damage is rare (7 in `set_1000_g2`): the variety stage keeps few of one shape. Raise
  its weight if deck search needs more of it.

- [ ] Fits the cost curve: reject cards worth more than the top cost can pay for.
- [ ] Job reachability: keep job conditions that a deck from the set can meet.
- [ ] More varied "you may" costs (only 4 kinds, so they repeat).

## Engine and graph

- [ ] The `for_each` step: repeat steps once per matching card ("for each damaged enemy unit,
  draw a card"). In the grammar, not sampled or run. "For each" *amounts* ("deal 1 damage for
  each Miner you control, up to 4") are already built and generated.
- [ ] Items (a card type).
- [ ] Active effects as graph nodes (`active_effect`, `affects`, `source_of` edges).
- [ ] Search past the end of the turn (IS-MCTS with the value head), on `Game.determinize`;
  a belief over the opponent's deck (their focus jobs from what they've played) instead of a prior.
- [ ] Check new cards in Unity against the coverage checklist after each grammar addition.

## Unity client

- [ ] Milestone 5 (small): neutral cards in grey, the hero's aspect on the portrait, vanilla
  cards' text box.
- [ ] Animate `summoned` (new units already appear from the state).
- [ ] GNN overlay step 2: animate message passing layer by layer (the `graph` reply has every
  layer).
- [ ] Design the mulligan, game-over and AI-turn screens properly.
- [ ] Later: a standalone mode (C# engine + ONNX model, as in PyTenTen).

## A game of our own (future)

- [ ] A separate project with its own blog posts, after part 3 ends the series: the twist that makes
  it its own (Open decisions), on part 3's tools.

## Research questions (later)

- [ ] **How far from the true equilibrium?** The loop balances the decks the search finds: 1,500
  decks a round for all six classes (about 250 each) over 2,000 cards, and mutation rarely assembles a narrow combo whose
  halves score badly alone (each round's decks use only 9–11% of the set). The test is a human: hand-build decks
  around a few synergies and play them against the final mix (`--elites LOOP/final.json`); a deck
  that clearly beats it (60%+) measures how exploitable the set still is. A talking point for the
  blog, and a lead-in to the next item.
- [ ] **Deliberate build-arounds (rarity).** The loop pushes every card to a fair price, so decks
  converge on the whole pool. Real games price a few cards (legendaries, chase rares) a little
  above the curve on purpose, so decks form around them and the metagame narrows to distinct
  archetypes. Possible: a rarity per card with a power budget (e.g. a legendary worth +1 mana),
  generated build-around cards that drive synergy, and a loop that balances the decks built around
  them instead of flattening them, measured by a handful of distinct, even archetypes. A candidate
  for the twist of a game of our own.

- [ ] **Missed lethal** (parked 2026-11-17: better decks in P3 may teach this anyway): v6b misses
  about 1 in 10 face lethals by trading instead of going face (results.md, tactical puzzles).
  Puzzle episodes in PPO (`--puzzles`) made it worse; plain extra self-play helped (94–97%). Next:
  reward a puzzle win more than a merely winning position (e.g. score a miss as 0, or a small
  bonus for winning sooner), or potential-based reward shaping, and re-score with
  `scripts.puzzles`. Re-check free hero attacks on v6b at the same time.
- [ ] **More puzzles:** "a much better line" beyond lethal (needs a judge other than the value head),
  and the checks "does it value draw 2, removal, may-costs sensibly?".
- [ ] Ablations: GATv2 vs SAGE / R-GCN; with and without `faces` edges; the flat per-ability
  baseline instead of ability subgraphs.
- [ ] Auxiliary value targets (final health difference, turns remaining).
- [ ] Does the agent use keywords well now (Armor-heavy 74% vs 79% held-out)? Per-keyword
  scenario tests if not.

## Open decisions

- **The twist for a game of our own:** what makes it its own (Assist: drag a unit onto your own unit? a
  mycelium link between units? something from the dropped v1 mechanics?).
- **Game name.**
- **LLM naming pass?** Subtitles and action names come from phrase banks (~290 subtitles, 1,800
  action names); an LLM reading the card text could name cards better.
- **Jobs:** do jobs lean towards certain abilities? The final job and species lists, and how many
  jobs a set has.
- **Power budget while sampling?** Cap a rough power score while sampling, or let auto-costing
  reject anything above the top cost.
- **Sampling weights:** tune by hand, or fit them (keep / reject feedback, self-play measures)?
- **Complexity budget by rarity?** It's 4 nodes for every card.
- **When to move the engine off pure Python** (Rust / C# / numba), based on profiling.
- **DSL granularity:** template-sized building blocks or finer ones (a larger space, harder
  search)?
- **Set skeleton:** how much to fix by hand (cost curve, rarity, cards per class)?
- **Unity:** port the engine to C# for a standalone build later?
- Stage 2's own open questions are in its plan, section 7.

## Known limitations

- The network sees active effects ("frozen until…", "+1 power this turn") only through their
  results on stats and flags, not as nodes.
- The `for_each` step and items aren't in the engine ("for each" amounts are).
- A new set's ability prices still start from a hand-written value table; the price loop then
  scales them per effect group from the metagame (the learned cost model doesn't price sets yet).
- "Choose one" options of different shapes are compared only by price (`lopsided_choice`), as
  rough as the prices; abilities equal to a keyword aren't caught.
- Training runs on the CPU of one machine (self-play in up to 4 worker processes).
- The opponent's hand and deck are counts only, with no belief model. Search (`SearchAgent`)
  covers only the agent's own turn and guesses the opponent's cards from the set (a prior).
- The heuristic agent is deliberately simple (plays its most expensive card, makes favourable
  trades, otherwise attacks the hero; always says yes to "you may").
- A turn is capped at 50 plays and attacks and 100 abilities (`GameConfig`), so a runaway loop
  ends the turn instead of hanging.
- Unity: `NetMQConfig.Cleanup` can hang, so the network thread is abandoned on exit.
