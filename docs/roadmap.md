# Roadmap

Open work only. When something lands, delete its item (git history keeps it), put any numbers in
[results.md](results.md), and record a decision where it constrains future work: in CLAUDE.md, or the
design doc it belongs to. The design is [technical-plan.md](technical-plan.md); part 2's plan is
[stage-2-research-plan.md](stage-2-research-plan.md).

Where things stand (2026-11-26): the engine runs rules v2 with generated ability cards, and the
class sets have six classes on a ring of play styles, each with two home jobs. The best agent
is `tcgnet_v8`; the server's AI searches within its turn. MAP-Elites (surrogate-assisted
with v8) finds each class's best decks; the price loop prices card groups from the metagame and
nerfs the cards that carry a dominant deck; the learned cost model values cards from matchups.
On a clean re-run (`set_1000_cr`, today's generator) the loop ended with the best deck at
62.1% and 4.0 effective classes (results.md, 2026-11-26); the server plays that set. The Unity client plays all of it, with painted art and a GNN overlay.
Blog part 1 is published.

**The order (decided 2026-11-19):** the agent, the prices and the metagame depend on each other,
so they're iterated together, with the cheap parts inside and the expensive part outside. Prices
and the metagame loop many times with a fixed agent; the agent (hours a round) is retrained
rarely, and since it sees card features, not IDs, a fine-tune adapts it to repriced cards.
Pricing comes from the equilibrium, not from average decks, and repricing and double-oracle deck
building are one loop (`src/deck_search/price_loop.py`).

## Now: blog part 2a (decided 2026-11-24)

Prices from the metagame are proved as a method and stop here: the price loop with v8 playing
and searching, then per-card fixes, took the dominant Bog deck from 91% against the population
to a best deck of 61.5%, and a clean re-run on today's generator repeated it (77% to 62.1%;
results.md, 2026-11-22 to 2026-11-26; the set part 2a shows is `data/price_loop/set_1000_cr_v8/`). The final balance is done once, on the
full set (part 2b). Part 2a writes up what's built:

- [ ] The batched blog corrections and rebuilt demos (Blog, below), since part 2a links to them.
- [ ] **Part 2a's explainers** (`Blog/`): the play styles and how they're measured, the pricing
  (hand-written prices, group prices from the metagame, per-card fixes), and the equilibrium and
  double oracle, next to the MAP-Elites explainer and the card explorer. Built 2026-11-25 and
  rebuilt on the clean re-run 2026-11-26; review them against the post's draft. The MAP-Elites
  explainer still plays its own small run.
- [ ] **Part 2a:** self-play and balancing as a method. The agent (P1a, v6b to v8), MAP-Elites
  and its explainer, the metagame and its equilibria, the price loop, the deck surrogate, the
  learned cost model (it rediscovers the vanilla line, 2.09 × cost + 1.5), per-card fixes, and the
  neutral drift detour; it ends on the numbers above.

## Next: the full set (blog part 2b)

The method run on a full ~3,000-card set with the genre's usual mechanics. Part 2b's headline
test: how close to balance does a set priced by the learned cost model start, before any loop?

- [ ] **The second grammar batch** (Card generation, below): interacting with abilities and
  making cards, with their engine rules, graph encoding and client text.
- [ ] **Generate the ~3,000-card class set,** and check that each class gets enough strong class
  cards: Meadow had 7 against Bog's 37 on `set_1000_cjp`, and was left out of the final mix with
  a best deck of 50%.
- [ ] **Jobs that hold decks together:** deck search drifts off the home jobs (elites 54–59% on
  them, against 77% for random class decks), and the best decks are slightly less focused
  (results.md, 2026-11-24). Weight mutations by the deck's focus jobs, as `NEUTRAL_PICK` does for
  neutrals, so a deck leaves its jobs only if that wins; and give the grammar batch more and
  stronger job payoffs (30% of class cards name a job now), or raise `HOME_JOB`.
- [ ] **Price it with the learned cost model** (`scripts.cost_model`, results.md, 2026-11-23):
  each card's cost or stats moved towards zero surplus. Check that it starts nearer balance than
  the hand-written value table gives, then replace the table. The model can't see deck context:
  payoffs like Enoki Scholar (discard whenever you play an action) stay the loop's job.
- [ ] **Fine-tune the agent** on the new mechanics, then P3's training on the settled set: about
  half random and half elite decks, judged with `scripts.benchmark --decks` on the held-out
  set's elites (v7c2, fine-tuned on random decks only, lost its lead there; results.md,
  2026-11-19).
- [ ] **Card ablations, near the final set:** take a kind of card out (actions that only summon,
  say) and check whether play and deckbuilding still look the same (the metagame, the style
  measures, what decks are built from). Cards that change nothing can go.
- [ ] **The final balance:** MAP-Elites (surrogate-assisted, a bigger budget for the bigger deck
  space), the price loop with per-card fixes (`--fix-target`) until the best deck stays under
  60%, then a fresh search on the final prices for a deck the loop missed.

## Later: a stronger and faster agent (part 2, plan section 6)

- [ ] **P4, search in training** (expert iteration), once P3 has trained on elite decks.
- [ ] **Faster learning:** the PPO update is now about 85% of an iteration (results.md, speed), and
  it's compute: more threads, MPS and bigger minibatches don't help. Options: a CUDA GPU, a
  smaller or cheaper model (fewer edge types or layers), or fewer epochs. No TPU / JAX work until
  the model is the bottleneck.
- [ ] **Faster model-played games:** the GNN plays about 0.9 games a second per process (10 with 8
  workers), about 100× slower than the heuristic, which makes model-played searches and price
  loops the slow part (the deck surrogate already screens their decks). Batching its inference
  across games would help.
- [ ] Actions are still a little weak (37% against vanilla swaps before v4; v4 50%): re-check
  once the loop prices them.
- [ ] **Merge `part2-agent` into `main`** once the Unity client is checked against it (v6b needs
  this branch's code). Optionally restore the Unity 6000.3.28 upgrade on `main` first.

## Deck search and classes, alongside

- [ ] **Classes, what's left** (the ring is built, plan 4G): enabler checks per class (every payoff
  has enough enablers, e.g. token payoffs and summoners, action_played and actions); put the
  class on the hero only (cards keep their aspect as data, not a network feature); the client
  (class on the hero, neutral grey).
- [ ] **Check the ring map's measures** (built 2026-11-18: six style measures projected onto the
  ring, `--axes ring`, the default): with 65% class decks every class's best decks land in or
  next to its own sectors (results.md, 2026-11-19). The fortress measure is still noisy (neutral
  Guard units take hits in every class) and the spells sectors fill least; refine them if classes
  overlap. A CVT archive over all six measures is the fallback if different decks share
  cells.
- [ ] **M0 / M1, planted synergies:** a planted-synergy benchmark, and does the search find the
  planted combos within a known budget? Re-evaluate elites on fresh games (their search scores
  are a maximum over noisy evaluations).
- [ ] Play-style space (plan 4H): generation → card statistics → play style; a synergy graph
  and community detection for emergent archetypes.

## Card generation

Rule: general tests on the tree's shape, never rules about particular cards.

- [ ] **Second grammar batch:** interacting with abilities and making cards (ability-generation.md,
  "What's missing" 8 and 9), and what's left of 2, 3, 5 and 10 (split damage that can hit the
  hero, a draw trigger).
- [ ] **Choose-one options that fit each other:** the sampler draws the second option as any
  effect, so most draws are lopsided and the quality test throws them away (88 choose-ones in a
  set of 1,000 before it, 36 after). Draw the second option's amount to match the first's price
  instead, so the spells style keeps its choices.
- [ ] Split damage is rare (7 in `set_1000_g2`): the variety stage keeps few of one shape. Raise
  its weight if deck search needs more of it.

- [ ] Keyword equivalence: write keywords in the DSL; an ability that compiles to a keyword becomes
  the keyword ("+1 power while attacking" = Duelist +1).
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

## Blog

- [ ] **Batched updates** (do together, not piecemeal):
  - Part 1 and the README say v4 won 69% "on unseen cards"; that was `set_200`, which v4 trained
    on. On held-out cards it was 61.8%; v6b now gets 79%.
  - The README's agent section: 18 card features (8 static, 10 state; it says 24), one
    self-play process (it says 10), an iteration's time, and v6b's numbers.
  - Rebuild the demos (GNN visualiser: the card now has 8 static features, not 14) and re-copy
    them to the blog.
- [ ] **Part 3:** a game of our own: the twist that makes it its own (Open decisions), on part
  2b's tools and set.

## Research questions (later)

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

- **Part 3 twist:** what makes the game its own (Assist: drag a unit onto your own unit? a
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
- **Publish trained models?** Checkpoints are gitignored; the README points to the releases page
  for `tcgnet.pt`. Put v6b there?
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
