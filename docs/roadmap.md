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

## Now: the full set (blog part 3)

The method run on a full ~3,000-card set with the genre's usual mechanics. Part 3's headline
test: how close to balance does a set priced by the learned cost model start, before any loop?

- [ ] **One search, not two** (agreed 2026-12-02; results.md, 2026-12-02): the search against
  random decks becomes the price loop's round 0 (random decks are the mix before there is a
  metagame), and a deck's play style becomes the six measures themselves, not its point on the
  ring (which keeps 30–46% of them). Build it on `set_1000_cr`, alongside the grammar batch, and
  judge it against part 2's run there (best deck 62.1%, 4.0 effective classes), so the new set's
  first run uses the new method and the two changes aren't confused. Built (2026-12-02): round 0,
  the CVT map over the six measures centred on the table's decks against the mix, and up to 3
  decks a class a round from regions within 2 points of its best, with each round's map saved
  (`round_NN.map.json`, `viability`). Left:
  - the full run on `set_1000_cr` with v8 and the surrogate, against part 2's;
  - a viability-map picture for the blog (each class's regions against its best, the ring as
    the projection);
  - the surrogate's matchup head also predicts the six measures per matchup, so a deck's style
    against any mix is a weighted average, like its win rate, and repricing needs no games to
    re-place a map;
  - an aggro measure that doesn't rise with winning (+0.75 with fitness now), and a less noisy
    fortress one (neutral Guard units take hits in every class);
  - after the grammar batch: check that the new mechanics register in the measures (a card made
    in play, an ability interacted with).
- [ ] **The second grammar batch** (Card generation, below): interacting with abilities and
  making cards, with their engine rules, graph encoding and client text. With it, class units
  across the whole cost curve (Card generation, below), since both need a new set.
- [ ] **Generate the ~3,000-card class set,** and check that each class gets enough strong class
  cards: Meadow had 7 against Bog's 37 on `set_1000_cjp`, and was left out of the final mix with
  a best deck of 50%.
- [ ] **Jobs that hold decks together:** deck search drifts off the home jobs (elites 54–59% on
  them, against 77% for random class decks), and the best decks are slightly less focused
  (results.md, 2026-11-24). Weight mutations by the deck's focus jobs, as `NEUTRAL_PICK` does for
  neutrals, so a deck leaves its jobs only if that wins; and give the grammar batch more and
  stronger job payoffs (30% of class cards name a job now), or raise `HOME_JOB`.
- [ ] **Make the learned prices the default** (results.md, 2026-12-07): `set_1000_ccm`, priced by the
  learned cost model, starts nearer balance than the hand prices, and the price loop from it ends
  with the most balanced table yet (13.9 effective decks, class means 48–51%). Next: replace the
  hand-written value table with the model in the generator, and run a round or two more to see
  whether round 5's Bog deck stays fixed. Check the weaken prices (some fell to 1 mana). The model
  can't see deck context: payoffs like Enoki Scholar (discard whenever you play an action) stay the
  loop's job.
- [ ] **Fine-tune the agent** on the new mechanics, then P3's training on the settled set: about
  half random and half elite decks, judged with `scripts.benchmark --decks` on the held-out
  set's elites (v7c2, fine-tuned on random decks only, lost its lead there; results.md,
  2026-11-19).
- [ ] **Card ablations, near the final set:** take a kind of card out (actions that only summon,
  say) and check whether play and deckbuilding still look the same (the metagame, the style
  measures, what decks are built from). Cards that change nothing can go.
- [ ] **The final balance:** the one loop (surrogate-assisted, a bigger budget for the bigger deck
  space), with per-card fixes (`--fix-target`) until the best deck stays under 60%, then a fresh
  search against the final mix for a deck the loop missed.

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
  readout (price and style), a candidate for part 4.

## Card generation

Rule: general tests on the tree's shape, never rules about particular cards.

- [ ] **Second grammar batch:** interacting with abilities and making cards (ability-generation.md,
  "What's missing" 8 and 9), and what's left of 10 (split damage that can hit the hero). Items 2, 3
  and 5 and bigger lords are built (2026-12-03, `set_1000_cb`); left for them:
  - "another of your units gets a lasting bonus" fires on 4% of plays (results.md): growth needs
    more lasting buffs to feed it, or an easier trigger;
  - growth still lags in a v8 loop (Moss 45.2%, Meadow 53.3%; results.md, 2026-12-04): self-growth
    and decay units hardly make decks, and there are few of them. Growth's working cards are burst
    buffs and their payoffs: tilt growth towards those, or make self-growth faster;
  - check that growth registers in the style measures (a unit that grows should count as growth).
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

- [ ] **Part 4:** a game of our own: the twist that makes it its own (Open decisions), on part
  3's tools and set.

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

- **Part 4 twist:** what makes the game its own (Assist: drag a unit onto your own unit? a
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
