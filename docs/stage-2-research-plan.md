# Stage 2 research plan: balancing against the best decks

Stage 1 showed the system works: an agent that reads cards it has never seen, a generator
whose prices can be measured in play, and a loop where better prices made skill matter more
(the trained agent went from 62% to about 70% against the heuristic agent on `set_200` once actions
and abilities were priced from measurements, `ability-generation.md` log, 2026-10-23; `set_200` turned
out to be part of the training set, see results.md).

Stage 2 is the research problem: pricing cards so that **no deck is broken**, not just so that
the average card is fair.

## 1. Why stage 1's method isn't enough

Every measurement so far prices a card by its **average value across random decks**: the
deck tests, the price scales and the per-effect calibration (`scripts/experiments.py`).

Real balance is about the **best decks a card can be in**. Players find them, and the
metagame forms around them. A card that is fair in 99% of decks and twice as strong in one
combination defines the format. The current method misses it twice over:

- **Random decks almost never assemble a synergy.** A specific two-card combination in a
  1,000-card pool shows up in a tiny share of games.
- **Averaging hides it when it does.** A 1% tail barely moves a mean.
- **A synergy only shows if the agent can play it.** Combos need setup and sequencing, so a
  weaker agent undervalues exactly the cards that are dangerous in skilled hands. Prices are
  already skill-dependent: v4 got more out of unit abilities than v3 did on the same cards.

So the question changes from "what is this card worth on average?" to "what is the most this
card can be worth, in the decks a strong player would build?"

## 2. What "balanced" means: targets we can measure

Stage 2 needs targets that are numbers, so methods can be compared:

| Target | Measure |
|---|---|
| **No dominant deck** | The best deck found wins at most X% (e.g. 60%) against the field of strong decks |
| **A diverse metagame** | Many decks in the equilibrium mixture (below), from different jobs and card types |
| **Most cards playable** | Share of cards that appear in at least one strong deck |
| **No must-play card** | No card appears in more than Y% of strong decks |
| **Fair on average** | Stage 1's tests stay near 50% (a regression check, not the goal) |
| **Skill matters** | A stronger agent beats a weaker one by a clear margin on balanced sets |

## 3. Building blocks we already have

- **Engine:** fast, deterministic, hidden information handled, fuzz-tested.
- **Agent:** reads ability trees as graphs, so it handles any generated card;
  `tcgnet_v6b` beats the heuristic agent 79% on cards it has never seen (`heldout_200`,
  400 games; [results.md](results.md)).
- **Generator:** controls where synergy can come from (jobs, triggers such as "whenever you
  play another Baker", summons, buffs, "for each" counts), with derivation traces.
- **Measurement harness:** `scripts/experiments.py` with paired seats, parallel workers, and
  re-priced copies of cards. Throughput on this Mac is roughly 5–10 games a second with the
  neural agent across 10 processes; the heuristic agent is much faster.

The main constraint is compute: every method below spends games, and search over decks spends
a lot of them.

## 4. Approaches

### A. Deck search

Search deck space for the strongest decks, with the agent playing them. Candidates:
- **Evolutionary search:** mutate decks (swap cards), keep the winners against a field.
- **Quality-diversity (MAP-Elites):** keep the best deck in each niche (e.g. by main job,
  curve, share of actions), so the search maps the space of *different* strong decks instead
  of converging on one.

A card's value is then measured in the decks that are good. Cost: thousands of games per
generation, so it needs a cheap evaluator (D).

**MAP-Elites in detail** (following Fontaine et al. 2019, section 8; built in `src/deck_search/`,
first results in results.md):
- **Fitness:** the hero health difference summed over a deck's games against a fixed field, not
  the win rate, so the margin counts and the signal is smoother.
- **Behaviour descriptors (built 2026-11-18: the ring map):** one measure per play style from the
  games (hero-damage share, board width, stat bonuses and crystals, healing and damage to your
  Guard units, enemy units removed by abilities, actions and cards drawn), each in standard
  deviations from the first random decks, summed as vectors 60 degrees apart in the ring's order:
  the angle is the play style, the radius how strongly a deck leans to it. Cells are 12 fixed
  sectors times 8 sliding radius bands. The paper's descriptors are deck statistics known before
  any game (mean and
  variance of cost). Keep mean cost for comparison, and add at least one measured from play
  (share of damage to the hero rather than units, game length, board width), so the archive
  maps play-styles, not mana curves.
- **Six measures, not the ring (built 2026-12-02, `--axes cvt`, the price loop's map):** the six
  measures span about five independent dimensions and the ring's point keeps 30–46% of them
  (results.md, 2026-12-02), so the archive's cells are the nearest of 200 centroids per class in
  6-D (CVT-MAP-Elites, Vassiliades et al. 2017), found by k-means over the decks seen; the ring
  stays as the picture. The measures are centred on the search's start decks against its field:
  in the price loop, the metagame table's decks against the mix, so each round's map shows how
  decks differ within that metagame.
- **Sliding boundaries:** cell edges at percentiles of the decks seen so far (or the centroids,
  warm-started), recomputed every 100 evaluations, because decks bunch up and an even grid wastes
  most cells.
- **Which agent:** the GNN is the judge, but at 5–10 games a second the paper's budget (about
  2 million games) would take days. Build and tune the loop with the heuristic agent, then
  either batch the GNN's inference across games or search with the heuristic and re-score
  only the archive with the GNN (about 400 elites × 200 games). Where the two agents disagree
  about a deck is a result in itself.
- **Bias:** the map depends on the agent. One fixed policy may play extreme decks badly, so
  the map shows the agent's weak spots as well as the decks'. Check elites with a second agent.
- **Later:** CMA-ME emitters instead of random card swaps once the search runs over continuous
  parameters (G below).

### B. The metagame as a game

Treat deck choice as a game between players and solve it:
- **Double oracle / PSRO:** keep a population of decks, compute the equilibrium mixture of
  the matchup table, add the best response to that mixture (found with A), repeat. Built in
  `src/deck_search/price_loop.py`; since 2026-12-02 the search against random decks is the loop's
  round 0 (random decks are the mix before there is a metagame), and each round adds each class's
  best deck of a few regions within 2 points of its best, not only its single best, so the table
  holds its viable play styles. Group prices move with each group's correlation with a deck's
  result against the mix. Since 2026-12-07, a card counts in every group it pays into, by price
  share, so second effects are priced too, and a group that keeps hitting the per-round cap may
  move up to 4× as far. A dominance step raises the groups a deck that beats the population leans
  on, within each group's cap: the correlation hardly sees one deck that has taken over the mix
  (results.md, 2026-12-07).
- The equilibrium gives the balance targets directly: how many decks it uses, whether one
  dominates, which cards appear in it.

### C. Worst-case pricing per card (red-team decks)

For each card, search for the deck that gets the most out of it, then raise its price until
even that deck isn't dominant. This is minimax pricing instead of averaging, and it is the
direct answer to the "1% of decks" problem. Doing it for every card is expensive, so it
should run on cards flagged by D or E.

### D. Deck-level surrogate model (synergy-aware cost)

Predict a deck's strength from its cards, trained on game results and matchups from A–C.
- **Synergy becomes measurable:** the deck's predicted value minus the sum of its cards' values.
- **It's the cheap evaluator** deck search needs, with real games only to check the best candidates.
- **It generalises the cost model:** a card's price is no longer one number but a function of
  the deck around it, and the price that matters is its value in the best decks.

**The design (decided 2026-11-21): a deck-graph GNN over a matchup.** A deck's strength is in how
its cards relate, so the surrogate reads them as a graph instead of pooling card vectors and
hoping the relations come back. It's a lighter cousin of the gameplay GNN: no game state, no
policy, run once per matchup instead of every decision.

- **Nodes:** each distinct card of both decks (what it is, as the gameplay GNN's card features,
  plus its copies, unit or action, neutral or class), its ability nodes (`src/graph/abilities.py`,
  the same encoding), and one node per deck.
- **Edges:** part_of, next and uses inside each card's abilities, as in play; `matches` from an
  ability node with a filter to every card in either deck the filter could ever pick (owner,
  type, job, cost, printed keywords: the static part of the engine's filter), so a job payoff
  links to its job's units, a lord to what it buffs, removal to the enemy units, a discount to
  what it discounts; cards to their deck; the two decks to each other. Edges come from the
  filters' shape, never from rules about particular cards.
- **Heads:** a matchup head, deck A's win probability against B, antisymmetric by construction
  (logit g(A, B) − g(B, A)), so the matchup's two directions always add to 1 and a whole
  metagame table can be filled in; a profile head for one deck alone (its fitness against the
  search's field and the six style measures), which places a deck on the ring for MAP-Elites.
- **Baseline:** Deep Sets: the same card and ability features pooled per deck, no edges. The
  graph has to beat it on held-out matchups to earn its place.
- **Data:** matchups sampled from a search's decks (`scripts.matchups`, 8 games a pair): cheap
  with the heuristic (40,000 pairs in minutes), dear with the model. Pretrain on the heuristic's,
  fine-tune on the model's. Hold out the decks of a metagame table, so the surrogate can be
  judged on that table (its class means and equilibrium), and a held-out set for transfer.
- **Surrogate-assisted search** (`src/deck_search/assisted.py`, after Zhang et al. 2022): before
  each batch of real games, a short MAP-Elites runs on the surrogate's profile head (predicted
  fitness and style measures, one graph per deck, about 40× faster than the matchup head against
  a 16-deck field), starting from the real elites. The batch plays the inner archive's new decks
  rated furthest above their cell's real elite (empty cells first), plus 25% plain mutations;
  only real games decide the archive. The surrogate is fine-tuned on the run's own results every
  1,000 evaluations, so it learns that field. Next: screen double-oracle best responses.

### E. Targeted exploration from the generator

The generator knows which cards reference each other: a job trigger and that job's units,
"for each unit" and summons, buffs and wide boards. A graph of these references can point A
and C at likely combinations, instead of waiting to find them by chance.

### F. A stronger player

Synergies only matter if the agent can play them. A known weakness: the agent doesn't use
Armor well. Armor is one number on a card (`armor / 2` in `src/graph/encode.py`); using it means
comparing my attack minus their armor with their health, a threshold over two units' features
that rare Armor cards and a reward only at the end of the game make hard to learn. In order of cost:
- **Action-outcome features (first):** the engine already works out every legal action's result
  for the client's drag previews (damage dealt and taken, who is defeated, hero damage), but the
  graph never reads it. Add it as features on each action: a one-step lookahead in the inputs.
  Combat is deterministic, so nothing hidden leaks. Armor, Duelist and Guard trades become
  visible instead of learned.
- **Search within a turn, at play time:** your own turn is deterministic apart from draws, and
  `Game.clone()` exists. A beam search over sequences of plays and attacks, scoring the
  end-of-turn state with the value head, fixes ordering mistakes (attacking before buffing,
  trading in the wrong order).
- **Search past the end of the turn:** determinized MCTS or IS-MCTS (guess the hidden cards,
  search each guess) with the value head at the leaves. Needs `determinize(player)`, not built yet.
- **Measure each step** against the heuristic agent on held-out cards, including an Armor-heavy
  set, so each one's gain is known.
- **Longer training on more varied decks**, including decks from A, so the agent learns to play
  strong archetypes, not just random piles. Probably on a cloud GPU.
- **Search in training (expert iteration):** use the same shallow search while training, so the
  policy learns to imitate moves the search found and the value head learns from their
  outcomes (AlphaZero-style), instead of PPO alone. Play-time search makes one agent stronger;
  search in training makes the network itself stronger, which helps every measurement that runs
  the raw network. Train on A's elite decks, so A and F feed each other: deck search finds real
  archetypes, and a stronger agent makes deck search's verdicts trustworthy. It multiplies the
  cost of every training game, so it comes after the loop below is running.

### F2. Agent, decks and cost model trained together

The three are coupled: prices depend on how well the agent plays and which decks it plays, the
agent learns only what its decks teach it, and good decks depend on prices. None can finish
first, so alternate in short rounds:
1. **Train** the agent on a mix, about half random decks and half elite decks. The random half
   keeps it general and keeps the cost measurements average-case; the elite half teaches combos.
2. **Price:** with that round's agent frozen, measure each card's effect on win rate, update the
   cost model (card embedding → fair cost) and re-cost the set.
3. **Search decks:** a short MAP-Elites run on the re-costed set gives the next round's elite
   decks. It's cheap with the heuristic agent (the blog explainer's run: 16,000 games in 73 s),
   so move `map_elites()` from `Blog/map_elites_visualiser.py` into `PythonServer` as the deck source.
4. **Check** against a fixed benchmark (held-out cards, the heuristic agent, later the planted
   combos), since with every part moving, progress is otherwise hard to see.

**Revised 2026-11-19:** the first metagame showed average-deck pricing misses what the best decks
exploit (draw measured overpriced on average decks; the equilibrium was nearly all Bog, built on
it). So prices now come from the equilibrium, in an inner loop with a fixed agent: solve the mix,
move each group's price by its over- or under-use in the mix, reprice, add the best response
(double oracle, B), repeat. The agent is retrained in the outer loop, rarely, and the learned
cost model distils the prices the loop settles on. The roadmap has the steps.

The cost model prices single cards. The deck model
(D, M2) prices combinations; the loop's games are its training data, but the loop doesn't need it.

### G. Class identity: generation vectors

**Decided (2026-11-15): classes are designed**, top-down, with the emergent routes in H left for
later (and for the blog as what could come next). Balancing pulls classes together, so tuning
needs a term that keeps them apart.

Aspects become classes by changing what the generator makes, not what cards cost:
- **A shared base grammar plus a sparse offset per class** on the sampler's log-weights, keyed by
  the choice labels the sampler already has (`t.weighted("Effect", …)` in `src/cards/abilities.py`).
  Neutral cards use the base. **Hard zeros** (things a class never does) give more identity than
  soft tilts.
- **Themes:** bundles of offsets that go together (go-wide: make tokens, scale with unit count,
  buff all). Each card samples a theme first. Independent per-choice weights can't express
  choices that go together, and synergy lives in exactly those pairs.
- **More than abilities:** stat ratios, keyword frequency and the cost curve are part of the
  vector. **The cost model stays the same for every class**, so a style can't just mean cheaper.
- **Set-level checks:** quotas (or over-generate and select) so each class hits its targets, and
  enough enablers for every payoff. Measure the distribution that comes out (the derivation
  traces), not the input weights: the validator's rejections skew it.

**Built (2026-11-18): a ring of play styles.** Six play styles on a ring, Aggro - Swarm - Growth - Fortress - Control - Spells, and each class
takes two neighbouring styles: Glow {Aggro, Swarm}, Meadow {Swarm, Growth}, Moss {Growth,
Fortress}, Frost {Fortress, Control}, Bog {Control, Spells}, Ember {Spells, Aggro}.
Neighbouring classes share a style and opposite classes share none, so a class's weaknesses
come from the structure: it never makes the signatures (offset ×4) of its two opposite styles
(hard zeros), and the signatures of the two styles next to its own are damped (×0.5), so the
grammar's heaviest generic options (damage, draw) don't drown its identity. A class card takes
one of its styles (40% each) or both (20%, bridge cards, where its synergy lives); actions are a
style-dependent share (Spells 60% down to Growth and Fortress 20%). Themes became the styles.
Neutrals are 30% of the set, units only: 70% vanilla (keywords allowed), the rest a single style's
ability. Every neutral pays a one-stat-point tax (half a mana), so it's a little weaker than a class
card (plain ones from 2026-11-23, when big Charge neutrals turned up in most class decks). The offsets,
ring and rules are data in `src/cards/classes.py`; the tracer applies them to the sampler's
labelled choices, and a class check throws away anything a forced grammar path still reaches.
The variety stage only compares draws in the same price group in class mode, so it evens out
shapes without undoing a class's mix of effects.

### H. A play-style space

Three spaces and two maps: **generation (G) → card statistics (C) → play-style (S)**.
- **G → C** needs no play: generate a set and count. **C → S** needs self-play, so learn a
  surrogate on decks (one set gives thousands of decks).
- **S** starts from readable descriptors (game length, share of damage to the hero, board width,
  hand size, mana efficiency, how often units trade), measured against a fixed field. Later, a
  learned space from the GNN's state embeddings averaged over a deck's games, with the readable
  descriptors as labelled directions in it.
- **G → S:** nudge each generation weight and measure the change in style; an SVD of that
  Jacobian shows the few generation directions that move play-style at all.
  **S → G:** optimise toward a target style (CMA-ES on the surrogate, checked with real games),
  preferring sparse vectors, since many vectors give the same style.

**Letting styles emerge** instead of naming them up front (future work; for now classes are designed, G):
- **Synergy graph:** for each card pair, how much more often decks with both win than decks
  with either alone. Community detection gives archetypes; fit a class vector to each,
  regenerate, replay and recluster (like EM). This is "identity from clustering" made concrete.
- **Metagame check (B):** archetypes are real if they survive in the equilibrium mixture.
- **Learned descriptors** (AURORA-style) in MAP-Elites, or **co-evolving K classes** with a
  penalty for being too close.
- Styles that show up with only one agent are the agent's, not the cards'.

### I. Changing cards in the loop (mutations)

**Designed and built 2026-12-04** (re-cost and rewrite; the body floor and buffs 2026-12-06; retune not yet; `src/cards/mutate.py`, `src/deck_search/card_mutations.py`, `--mutate N` in `scripts.price_loop`). The price loop moves prices (group scales, then a nerf for a card
that carries a dominant deck), but a price can't change what a card does. Some problems a price
can't reach: a dead card (a payoff whose trigger fires on 4% of plays is dead at any price), a
class's cost curve with no top end (until `set_1000_cc` no class unit cost more than 5), and a
class built from weak options (Meadow and Moss in every loop so far). So the loop gets a second
lever: it rewrites cards, always through the grammar (never by hand), within the card's class.
Tuning the generator's class weights (G) from what the loop learns is the slower, set-wide version
of the same idea and comes later (part 3).

**Replaying a card's draw.** The generator already records every decision with its label and the
option taken (`Attempt.trace`); it isn't saved. Save it beside each set (`<set>.traces.json`,
card id → trace). The trace also holds the card's class and styles (its "Class" decision) and its
job. A mutation replays the trace with some decisions freed: the tracer gets a replay queue, and
the i-th decision returns its recorded option unless that decision is freed, or the option is no
longer open (an earlier change closed it), in which case it draws fresh. Each mutation draws from
its own `random.Random` seeded by (set seed, card id, round), so changing one card never redraws
another; this is why the loop can mutate cards even though one generator draws the whole set.
Every result goes through the usual stages (grammar, quality tests, the card checks, the class
check), and if one fails, the mutation draws again (8 tries for a re-cost, 60 for a rewrite, since
about 1 draw in 17 passes every stage; then it gives up). A unit's stat split isn't a sampler decision
(it comes from the generator's own random numbers), so the trace's recorded split is reused when the
budget is unchanged: a replay with nothing freed gives back exactly the same card (tested on every
ability card of a class set).

**Three moves, from small to large:**
- **Re-cost:** a new starting cost; every number decision is freed (amounts, stat changes, token
  stats, caps), so the numbers are redrawn at the new cost's size (`size_for_cost`), while the shape
  stays the same (`quality.skeleton` is unchanged). This is how a dead 3-mana card becomes a 7-mana
  finisher, or a dominant 2-mana card a fair 4-mana one, without changing what it is. The body
  comes first: the move keeps at least the median stats of the set's class units with abilities at
  the new cost (`min_body`), drawing the numbers a size smaller at a time until it does, else the
  card is rewritten instead. Without it, a re-cost traded stats for ability price, which the agent
  doesn't value (results.md, 2026-12-05).
- **Retune:** one number decision freed and moved one step: a softer nerf than a mana (`nerf`
  stays for when a card carries a deck), or a buff for a card that is nearly good.
- **Rewrite:** everything after the card's class, kind and job is freed, so the ability is redrawn
  under the class's tilt at the card's cost. It keeps the card's name (species and job); the
  subtitle follows the ability, so a rewritten card may need new art.

Each new card is priced as generated cards are (`costing.price` at the loop's current group scales,
then `fit` for its stats), so a mutation changes what a card is, never whether it pays for it.

**Which cards get which move, from data the loop already has:**
- **Dead:** in no deck of the round's table or the search's region elites for two rounds in a row.
  A dead card in a class short of cards at some cost (against `COST_WEIGHTS` for units, and the
  costs its best decks actually play) is re-costed into the gap; any other dead card is rewritten.
  The weakest class (lowest class mean against the mix) gets the most moves.
- **Moved and still dead:** buffed a mana's worth (`card_fixes.buff`, the mirror of `nerf`) up to
  twice before it can move again. Group prices move whole groups and nerfs only go down, so
  without it a moved card priced a little high kept its price to the end.
- **Carriers:** a card that carries a dominant deck (`card_fixes`' measure) is still nerfed;
  re-costing up becomes the alternative when the nerf would push a unit below a 1/1 shape.
- **Budget:** `--mutate N` moves per class per round (the weakest class gets 2N), and a card moved at most once every 2 rounds,
  so the deck search can judge each move before the next one. Moves aren't tested on their own:
  the next round's best-response search either puts the card in decks or it stays dead. The
  move is the proposal; the metagame is the test.

**Guards:**
- **Identity:** a move keeps the card's class and styles (they come from the trace), and rewrites
  draw under that class's tilt, so the opposite styles' signatures stay banned and each class
  keeps its mix of styles card for card. The style map (H) should still place the class's decks
  in its own styles.
- **The judge:** a move is judged by whichever agent plays the table, so it inherits the agent's
  blind spots (v8 couldn't see a grown unit's stats before 2026-12-04's features). Run with the
  best agent available, and look at a class's rewrites by hand before trusting a trend.
- **History:** every move is recorded in the round's file and in `notes["mutations"]` (old and new
  card, move, reason), and the card explorer's `--before` shows them.

**Built in this order:** (1) save traces with each set (regenerating with the same seed gives the
same cards); (2) the tracer's replay queue, with a test that replaying with nothing freed gives the
same card; (3) re-cost and rewrite (`src/cards/mutate.py`), tested on shape, class and price; (4)
selection and budget in `src/deck_search/card_mutations.py`, called after the fixes in
`price_loop.run`, behind a `--mutate` flag; (5) retune. **The experiment:** the `set_1000_cc` loop
with and without `--mutate`, same seed and rounds. The first run (results.md, 2026-12-05) ended
where the baseline did, and moved cards almost never reached the mix; the body floor and the buff
came from it, and the run is repeated with them. **Done when** with mutations more of the set is
used (21% after round 4 of an earlier loop), every class's best decks play some 6+ mana class cards, class means are
closer, and each class's decks still sit in its own styles.

### I2. Play-style measures, version 2 (designed 2026-12-06, built 2026-12-07)

The style drivers (results.md, 2026-12-06) showed that version 1 of the measures read plain effects
(guard, heal, damage, draw) and almost none of the synergy signatures in `classes.OFFSETS`.

**Version 1 had these problems:**
- **Aggro was a ratio.** A deck that deals 3 damage, all of it to the hero, was as aggro as a deck
  can be.
- **Swarm was board width alone,** which also rewards sturdy units that survive.
- **Growth added stat bonuses and crystals in different units.**
- **Fortress missed Armor.**
- **Control counted events:** freezing a 1/1 counted the same as defeating a 9/9. It also missed
  weaken, debuffs and discards.
- **Every measure counted per game,** so long games (control's) inflated them.

**Synergy cards are also rare:** each synergy signature is on 0.3 to 2% of a class set's cards,
under one card in a 30-card deck. A perfect measure would still barely see them. Making more of
them is steering's job, not the measures'.

**Principles.**
- Count what happened in the games (wins and losses alike), never which cards the deck holds. A
  measure that only counts cards needs no play, and R² from cards near 1 would be the warning sign.
- Every style is a **rate per turn of yours**: aggro owns speed, and the others shouldn't grow with
  game length.
- Where a measure adds different things, everything is in **stat points**, with 1 mana = 2 points,
  as the prices count it.
- Lasting changes (buffs, lords, gained crystals, weakens and debuffs) count at **each of your turn
  ends while they last**, so growth and control mirror each other.

**Version 2** (`map_elites.Tally` and `play`, `MEASURES_VERSION = 2`, saved in each map):

| Style | Per turn of yours |
|---|---|
| aggro | damage to the enemy hero (in a win, 30 ÷ your turns) |
| swarm | your units entering play, played or summoned |
| growth | stat bonuses on your units at your turn ends, plus 2 for each crystal gained so far at each turn end, plus 2 for each mana a discount saved |
| fortress | healing to your hero and units, damage your Guard units took, combat damage Armor stopped (`StepResult.prevented`) |
| control | from abilities, outside combat: the printed stats of each enemy unit removed from play (defeated or bounced), damage to enemy units that survive, the power of each enemy unit frozen; enemy stat losses at your turn ends (weaken and debuffs); 2 for each card discarded from the enemy hand |
| spells | actions played plus cards drawn by abilities (a draw action counts for both: drawing is what the style does) |

`hero_share` (version 1's aggro) stays as a plain measure. Trigger fires are not counted. Lords,
discounts and Armor now count through what they do, and so does the effect of every trigger. If
triggers still weigh nothing on their own styles in the check, crediting each fire to its
trigger's style (OFFSETS' Trigger options) is the next step.

**The check:** `scripts.style_drivers --replay N --agent MODEL` plays N of a loop's elites again
against random field decks. It reports the saved (version 1) and replayed (version 2) measures
side by side on the same decks. It passes if:
- more signatures push their own style;
- aggro's and swarm's R² with cards is at least 0.6;
- no R² is above 0.95 (that would be counting cards);
- opposite styles on the ring stay uncorrelated or negative.

Then `style_strength`: is aspect_3 still weak in its own styles?

**What it changes elsewhere:**
- Maps of different versions don't compare, and a loop's fixed reference is per version.
- The deck surrogate's profile head was trained on version 1. Assisted searches fine-tune it as
  they go, but it should be retrained on version 2 data before it is trusted.
- Part 2's explainers (`Blog/playstyles_explainer.py`) describe version 1, and must change with the
  data they show.

**Later: a learned space** (section H). Average the GNN's state embeddings over a deck's games and
check how well a linear map from them predicts the six readable measures. If it predicts them
well, the readable measures become labelled directions in it.

**Then steering:** tilt a class's rewrites, and later its generation, towards the drivers of its
weak styles. Because synergy cards are so rare, the first step is probably a larger share of them
in class cards.

## 5. A first experiment with ground truth: planted synergies

Before trusting any method, test it on synergies we put there on purpose:
1. Take a balanced-on-average set and **plant** a few deliberately broken combinations: two
   fair-looking cards that together are far too strong (e.g. "your Bakers get +2/+2" plus
   cheap Baker summons), and a few deliberately overpriced cards as controls.
2. Ask each method to find them. Can random-deck averaging see them (expected: no)? Does
   deck search find the combination? Does the surrogate flag it as synergy? Does red-teaming
   price it correctly?
3. Measure how many games each method needs to find each planted combination.

This gives stage 2 what the ±1 mis-costed vanilla cards gave stage 1: a known answer to check
methods against. It's also a clear story for the blog.

## 6. Proposed order

**Part 2 starts with the cost model and a stronger agent** (decided 2026-11-15), before M0:

| Step | Work | Done when |
|---|---|---|
| **P1** | Action-outcome features (F), then search within a turn at play time | Measured gain against the heuristic agent, including on an Armor-heavy set |
| **P2** | A first batch of grammar work, alongside P1 (`ability-generation.md`, "What's missing"; which items is decided when it starts) | New sets generate, pass the tests and are priced roughly |
| **P3** | The joint loop (F2): agent, decks and cost model | The cost model is stable across rounds, rediscovers the vanilla formula and finds the mis-costed cards |
| **P4** | Search in training (F), once P3 runs | The raw network beats the P3 agent |

P2 comes before P3 so the expensive training runs happen on the richer grammar and aren't
repeated when it changes.

| Milestone | Work | Done when |
|---|---|---|
| **M0** | Planted-synergy benchmark (section 5); metrics from section 2 as code | Random-deck averaging is shown to miss the planted combos |
| **M1** | Deck search (A): evolutionary first, then MAP-Elites, starting by adapting Fontaine et al. 2019 to our engine (heuristic agent, health-difference fitness, sliding boundaries, one play-measured descriptor). Measure games a second for both agents, batched and not, first | It finds the planted combos within a known budget of games |
| **M2** | Deck-level surrogate (D): the deck-graph GNN, trained on M1's games (heuristic first, then the model's) | It predicts held-out matchups and a held-out metagame table better than Deep Sets, and flags planted synergies |
| **M3** | Metagame loop (B) using M1 for best responses and M2 to screen | An equilibrium over decks with diversity numbers |
| **M4** | Worst-case pricing (C) on flagged cards, then re-generate | The section 2 targets hold on a fresh set |
| **M5** | Stronger player (F) and scale to 3,000 cards | Targets still hold with a stronger agent; cloud runs |

F can start alongside any milestone: a stronger player makes every other measurement more
trustworthy. Search in training fits best once M1 has elite decks to train on.

Class identity (G and H) runs alongside M0–M1, since it only changes the generator: per-class
vectors with themes and set-level checks first, then MAP-Elites over decks from a class-weighted
set to see whether the classes land in different regions of the map. That is the first real
test of the idea. The emergent route (synergy graph, then fitted class vectors) needs M1's games.

## 7. Open questions

- **Where does the price live?** One cost per card, or a base cost plus learned deck-dependent
  corrections? Printed cards have one cost, so worst-case pricing has to collapse to one number.
- **Which field?** Balance against what: the equilibrium mixture, a fixed set of archetypes, or
  every deck found so far?
- **Skill dependence:** prices measured with agent N can be wrong for agent N+1. Re-measure
  after every agent improvement, or price for a fixed reference agent?
- **Aspects as classes:** turning on one aspect per deck (`ONE_ASPECT`) shrinks deck space a lot
  and is how real games contain synergy. When should it come in: before deck search, or after
  the class vectors (G) exist?
- **Compute:** how much of this fits on the Mac, and what goes to a cloud GPU (training) or many
  CPUs (games)?
- **Changing the generator vs re-pricing:** when a combination is broken, raise a price, change
  the card, or stop the generator making that pattern (a new general test)?

## 8. Related work to check

From memory, to verify before relying on it:
- Deck building by evolutionary search for Hearthstone (several papers around 2016–2019).
- "Evolving the Hearthstone meta": balancing by simulating a metagame (around 2019).
- Quality-diversity: Mouret & Clune, MAP-Elites (2015); Zhang, Fontaine et al., deep
  surrogate assisted MAP-Elites (2022); Grillotti & Cully, AURORA, learned behaviour descriptors (2022).
- Play-style: Holmgård et al., procedural personas (around 2014–15); Lin et al., playstyle
  metrics (2021, and ICLR 2024).
- Directions in a generator's latent space: InterFaceGAN and GANSpace (2020); Mario levels from a
  GAN's latent space (Volz et al. 2018; Fontaine et al. 2021).
- Summerville & Mateas, Mystical Tutor (2016): card text generation, no play in the loop.
- As far as we know, generating the whole card pool conditioned on a play-style space measured
  by self-play is new. Do a proper literature search before claiming it.
- PSRO (policy-space response oracles, 2017) and double-oracle methods for population-based
  game solving.
- Legends of Code and Magic: a research card game with competitions on drafting and playing.

The method in blog part 2 builds on:
- Mouret and Clune, [Illuminating search spaces by mapping elites](https://arxiv.org/abs/1504.04909) (2015).
- Fontaine et al., [Mapping Hearthstone Deck Spaces](https://arxiv.org/abs/1904.10656) (GECCO 2019; notes below).
- Zhang, Fontaine, Hoover and Nikolaidis, [Deep Surrogate Assisted MAP-Elites for Automated Hearthstone
  Deckbuilding](https://arxiv.org/abs/2112.03534) (GECCO 2022).
- de Mesentier Silva et al., [Evolving the Hearthstone Meta](https://arxiv.org/abs/1907.01623) (IEEE CoG 2019):
  changes to real cards, evolved so that a simulated metagame's decks are evenly matched.
- Hernandez et al., [Metagame Autobalancing for Competitive Multiplayer
  Games](https://arxiv.org/abs/2006.04419) (IEEE CoG 2020): parameters tuned until a target metagame emerges.
- McMahan, Gordon and Blum (2003), double oracle, and Lanctot et al., [PSRO](https://arxiv.org/abs/1711.00832) (2017).
- McKelvey and Palfrey (1995), the logit
  [quantal response equilibrium](https://econweb.ucsd.edu/~jandreoni/Econ264/papers/McKelvey%20Palfrey%20GEB%201995.pdf):
  the smoothed mix.

Read in full:
- **Fontaine et al., "Mapping Hearthstone Deck Spaces through MAP-Elites with Sliding
  Boundaries"** (GECCO 2019, arXiv 1904.10656). SabberStone simulator; basic and classic cards
  (171 per class); a genome is a 30-card deck, mutated by replacing k random cards (k geometric,
  k = 1 half the time), no crossover. Fitness is the hero health difference summed over 200
  games against a field. Descriptors: the mean and variance of the deck's costs. Hunter,
  paladin and warlock, each played by scripted aggro and control agents. 10,000 evaluations per
  run on a 500-node cluster, the grid growing from 2×2 to 20×20. Aggro does best at low mean
  cost, control across a range; a nerf-and-buff experiment changed how often cards appear in
  elites, mostly as expected. Stated limitation: the results depend on the scripted agent.
- **Fontaine et al., CMA-ME** (GECCO 2020, arXiv 1912.02400). CMA-ES "emitters" inside MAP-Elites,
  rewarded for improving the archive. Its Hearthstone domain evolves the 109 weights of a small
  state-scoring network (descriptors: mean hand size and number of turns), and roughly doubles
  MAP-Elites' QD-score.
- **AI Playtesting** (<https://aiplaytesting.github.io/>), a 14-week project: an AI playtester for
  Slay the Spire, with 32 reimplemented cards and fixed 12–13 card decks against one scripted
  boss. The rules run in Python with Unity as a front end (the same split as ours), plus a
  designer app to build decks, train the agent with one click and chart playtest statistics.
  The agent is Deep Q-learning on a hand-made state vector with one output per card, so new
  cards mean retraining; action masking took it from a few percent to about 60%, and to 87–90%
  on two test decks a human always wins. Balancing is a designer reading the statistics.
  Useful for us:
  - **Decks with a known answer** to judge the agent: the same idea as our planted synergies.
  - **The agent missed the designers' combo** (playing Flex before attacks): a concrete case of
    section 4F, where an agent that can't execute a synergy undervalues its cards.
  - **The differences** are the point of this project: an agent that reads cards it has never
    seen (generated cards), two-player self-play instead of a scripted boss, and a closed loop
    that re-prices and regenerates cards instead of handing a designer a chart.

## 9. Blog part 2

The frame: **average-case balance versus worst-case balance.** Stage 1 is the average case,
and it worked (the hand-written cost table was off by about 2×, and self-play proved it).
Then the planted-synergy experiment shows why that isn't enough, and the rest of the post is
the search for the decks that break a set. A MAP-Elites explainer (`Blog/map_elites_visualiser.py`)
introduces the deck search, and classes with their own play-styles are the natural bridge to a game of our own.
Close on how classes could emerge instead of being designed (H): archetypes found in self-play,
then encoded as class vectors.
