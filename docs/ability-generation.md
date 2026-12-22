# Ability generation

How the project makes abilities and cards from nothing, and how it decides which ones to keep.
This is a living document: update it whenever a stage, a test or a number below changes, and
add a line to the [log](#log) at the end.

The grammar itself (the building blocks and the hard constraints) is in
[technical-plan.md](technical-plan.md) section 3. This document is about the generator built
on top of it.

## The principle: generate and test, with general tests

There are no example cards to learn from or copy, so the generator samples many candidates
and throws most of them away. What matters is *how* it decides what to throw away:

- **No rules about particular cards.** A test never says "don't pair hero damage with healing".
  Each test looks at the *shape* of the ability tree (how many nodes, how the steps refer
  to each other, which numbers differ), so it keeps working as the grammar grows.
- **Hand-written numbers are placeholders.** Sampling weights, the complexity budget and
  the rough costing table are first guesses. Each one is meant to be replaced by something
  measured in self-play.
- **Structural tests are a cheap first filter.** The real judge is the trained agent and
  the learned cost model. Each structural test below has a measured counterpart in
  [Later: measured by the agent](#later-measured-by-the-agent) that eventually confirms or
  replaces it.

## The pipeline

```
sample a tree ─→ grammar ─→ quality tests ─→ build & cost the card ─→ variety ─→ kept
  (abilities.py)  validate()   quality.py        generate.py               generate.py
                    │              │                  │                         │
                    ✗ illegal      ✗ too complex      ✗ couldn't matter         ✗ shape already
                                   ✗ not connected      on this card              common
                                   ✗ fake choice
```

Every draw is recorded with the stage that stopped it and why (`Attempt` in
`src/cards/generate.py`), so the [card lab](#tools) can show what was thrown away as well as
what was kept.

### 1. Sample a tree

`AbilitySampler.raw()` walks the grammar: ability kind (triggered or static for units,
on-resolve for actions), then trigger, condition, step pattern, effects, targets and
numbers. The weights are hand-set placeholders (`EFFECT_WEIGHTS`, `TRIGGERS`, the step
patterns in `_steps`). Actions never get the "you may … if you do" pattern: you play an action
to use it, so an optional ability on one makes no sense.

**One ability per card for now.** One idea per card keeps cards readable and makes each
ability's effect on a card measurable on its own. The engine and the card schema support more;
only the generator is limited.

### 2. Grammar (legality)

`validate()` checks the hard constraints from the technical plan: scope, types, polarity,
size limits, no runaway abilities, grant durations. The sampler builds legal trees by
construction, so this stage rarely rejects anything. It exists so that trees written by hand
or by another generator are checked in the same way.

### 3. Quality tests (`src/cards/quality.py`)

Legal isn't the same as worth generating. Four tests, each a general property of the tree:

| Test | Rule | Catches |
|---|---|---|
| **Complexity budget** | At most `MAX_COMPLEXITY` = 4 nodes. A node is each step (choice, effect, if, may, choose one), the condition and each static modifier. | Long abilities that stack a condition, a "you may", a choice and a follow-up |
| **Narrowing budget** | At most `MAX_NARROWING` = 1 condition or restriction (damaged, cost ≤ n, job) on a filter that picks cards. Filters inside a condition or a "for each" count aren't counted again. In self-play each one roughly halved how often an ability hit; with two or more, abilities almost never fired (`experiments.py fire`). | "When this unit is defeated, if you have 2 or more other Chef units, chosen damaged enemy unit gets −2 power" (fired 0 times in 122 plays) |
| **Connected steps** | Every step after the first must act on a card that an earlier step acted on, or ask about it ("if it was defeated"). Choices only name a card and aren't counted. "You may … if you do" and choose one connect their parts by construction. An action's own steps may add an effect on a player ("Deal 2 damage. Draw a card.", since 2026-12-04). | Unrelated effects glued together: "+1 health this turn. Deal 1 damage to the enemy hero." |
| **No dominated options** | In a choose one, an option with the same shape as another (the same tree apart from its numbers) that is no bigger in any number is never worth picking. Every number in the grammar is better bigger for whoever chooses it, so no knowledge of particular effects is needed. | "Choose one: draw 2 cards, or draw a card." Also the same option twice. |
| **Not just a unit** (`quality.lone_summon`) | An action whose only step summons one unit is that unit with extra steps. Summoning two, or a summon with another step or option, stays. | "Summon a 4/3 Fruiting Bud." |
| **A real choice** (`costing.lopsided_choice`) | In a choose one, every option is priced at least half of the best one (`CHOICE_BALANCE`), each in its own price group. Options of different shapes can only be compared by price, so this is as good as the prices: it runs at the generator's prices. | "Choose one: draw 5 cards, or a unit of yours gains Duelist +1 this turn." |

The complexity budget is the main lever on how wild the set is. 4 rejects about 6% of raw
draws. Actions get 2 more nodes (`ACTION_COMPLEXITY`): an action is only its ability. Raising it later (by rarity, for example) is a one-line change.

Trade-offs worth knowing:

- **Players don't connect steps.** "Draw a card. Heal your hero for 2." fails, even though both effects
  are on you. Counting the player as a link would let almost any pair of player effects
  through. Two-part player effects can still be written as "you may … if you do".
- **Dominance only compares options of the same shape.** "Heal your hero for 5 or deal 1
  damage to the enemy hero" still gets through. Comparing different effects needs a value model, so it waits for
  the learned cost model or for the agent's choice statistics (below).

### 4. Build and cost the card

**Card kinds.** The first decision is the kind of card, from shares of the whole set. It is one
draw, traced as two decisions: "Card type" (unit or action), then for a unit "Unit kind"
(vanilla, keywords only or ability), whose odds multiply back to these shares:
- vanilla units (stats only, about 4%)
- keyword-only units (about 25%)
- action cards (25%)
- units with one ability (the rest)

Vanilla and keyword-only units skip the ability stages. They are neutral, and a **duplicate**
stage stops any with the same cost, stats and keywords as a card already in the set.

Only about 44–70 fair vanilla stat lines exist up to 10 mana, and about 1,200 keyword-only
ones with balanced stats (5 at 1 mana, 32 at 2). So after 100 duplicates in a row the generator
makes a unit with an ability instead. These counts come from the budget rule, with every stat
at least 1 and at most 12.

`CardGenerator._build` turns the ability into a card:
- **Names:** units are a species + job with a subtitle picked from the ability ("Porcini
  Baker – Up Before Dawn"). Actions get an event name: an aspect word plus a noun for the main
  effect ("Ember Volley"). See [theme.md](theme.md#card-names). Names are only reserved by kept
  cards, and every full name in a set is unique.
- **Aspect:** random, or neutral 10% of the time. Aspects have no identity yet (it will come
  from a designed generation vector per aspect, stage-2 research plan 4G), so for now decks
  ignore them.
- **Cost and stats:** from the ability's price in `src/cards/costing.py`: its rough value times
  a measured share (`PRICE_SCALE`: 0.4 for units, 0.2 for actions), the share at which a deck
  tied with a copy whose abilities were swapped for stats. Units also get an archetype (how
  stats are spread) and sometimes a keyword. A unit's **starting cost** is drawn before its
  ability, from the plain units' `COST_WEIGHTS` (1–10), and sets the ability's **size**
  (`size_for_cost`: 0 up to 4 mana, then +1 every 2 mana, up to 3). The size raises amounts,
  stat changes, token stats, scaling caps, the area-damage limit and static amounts (a lord
  gives +2 from size 2), but not draw or discard. The stat budget is 2 × cost + 1 (Hearthstone
  players' rule of thumb), minus the ability's price rounded to the nearest point; if that leaves
  less than a 1/1, the cost goes up. An action
  costs half its price in mana, to the nearest, and **an action worth less than 1 mana is
  rejected** (`MIN_ACTION_PRICE`): it isn't worth a card. Units have no minimum: a weak ability
  leaves more of the budget for stats, and the set's own cost model prices it from games.
- **Draws are at most 3 cards** (`MAX_DRAW`), and each card after the first is worth a quarter more
  (`DRAW_EXTRA`: draw 3 costs 1.5× three draws of one). Draw 4 and 5 for 2 mana were in every deck.
- **No ability twice in reach of one deck:** an ability card is a duplicate if a card of its class,
  or a neutral, already has the same ability (a neutral one: any card at all).
- **Then, optionally, a learned cost model** (`scripts.generate_cards --cost-model MODEL`): the
  prices above are only a start, and `cost_model.price_set` moves each card towards zero surplus
  under a model trained on the set's own games, a unit by its stats (a mana more or less if they
  leave their range), an action by its cost. The set's notes keep each moved card's hand price,
  since its trace still derives that one; a card redrawn by a mutation comes in at its hand price.
  A model trained on another set prices much worse (results.md, 2026-12-08).

Then the card-level checks run (`card_problems`). They reject abilities that could never
matter *on this card*:
- abilities that need the unit damaged, on a 1-health unit
- "this turn" bonuses for a unit that was just played
- healing a unit that was just played
- giving the unit a keyword without a number (Guard, Elusive, Charge) that it already has

### 5. Variety

Choosing a grammar branch uniformly over-produces small branches. For example, "Your other X
units get +1 health" is a large share of statics, because the static menu is short. With
`variety` = k, the generator draws k good cards for each one it keeps. It keeps the one whose
*shape* has been used least so far. The shape is the tree with numbers and jobs blanked out.
That approximates sampling evenly over distinct abilities rather than over branches, with no
per-branch weights. The default is 4 in the card lab and 1 elsewhere. The coverage generator
has its own diversity: it picks for building-block coverage and never takes the same
ability twice.

## What the generator can say

The grammar in technical-plan.md section 3 is the full design space. The generator covers only
part of it, and the engine runs a little more than the generator makes. Counts are from
`cardsets/set_200.json` (139 of its 200 cards have an ability), or `set_1000_g2` (716 of 1,000,
the grammar since P2's first batch) where marked.

**Generated now:**

- **Kinds:** triggered (16 triggers: when played, when it attacks, when it attacks the enemy hero,
  when it's defeated, start and end of your turn, when you play another unit of a job, when an
  enemy unit is defeated, and since P2: when another of your units (of a job) is defeated, when
  this unit takes damage and survives, when you play an action, when you summon a token; 79 of
  the newer ones in `set_1000_g2`; since the second batch: when you draw a card, after this unit
  attacks and survives, when another of your units (of a job) gets a lasting bonus, and at the end
  of each turn), static, and on-resolve for actions. One ability per card.
- **Effects (14):** deal damage, remove damage, defeat, return to hand, freeze, a "this turn"
  **power** bonus or penalty (never health: health only changes for good, through buffs), a
  **lasting buff** (+power and/or +health until the unit leaves play; 10 in `set_200`), grant a
  keyword (Guard, Armor or Duelist, for a set duration), draw, discard, heal your hero, damage a
  hero, gain a mana crystal, summon tokens (the most common effect, 42). Since the second batch:
  **weaken** (a lasting −power and/or −health on enemy units, the opposite of a buff; −1 at most
  each on all of them) and **decay** (a drawback: "at the end of your turn, this unit loses 1
  health", the whole ability of a unit, priced below zero so it buys stats).
- **Units that grow:** a lasting buff on this unit from a repeating trigger ("At the end of your
  turn, this unit gets +1 power and +1 health"). The target "this" is three times as likely for a
  buff on a repeating trigger, and the growth style leans to it further.
- **Step patterns:** one effect, two effects, "deal damage; if it was defeated, …", "you may … if
  you do …" (units only) and "choose one".
- **"For each" amounts:** damage, draw, hero healing, power bonuses and lasting buffs can scale
  with a count, up to a cap of 3–5: units of a job (yours or everyone's), damaged units, your
  units with a keyword, cards in your hand, or cards you played this turn. A static "while
  attacking" bonus can scale with units of a job: "+1 power for each other Miner you control".
  Health never scales with damaged units. 16 in `set_200`; in `set_1000_g2`, 22 count damaged
  units, 24 a keyword, 8 your hand and 22 buffs or power bonuses scale. Since the second batch,
  counts of units defeated this turn (yours, the enemy's or any), cards you drew this turn, and
  your **grown** units (units with a lasting bonus; the player-facing word is in `terms.py`), and
  **summons** can scale ("summon a 1/1 for each of your Bakers, up to 3", small tokens only).
- **Amounts from this unit's stat:** "deal damage equal to this unit's power" (to a unit or the
  enemy hero) and "heal your hero for as much as this unit's health", on repeating triggers only,
  so a unit that grows pays off.
- **Conditions:** "if you have 2 or 3 other units of a job", "if you've played 2 or 3 other cards
  this turn" (45 abilities mention cards played this turn in `set_1000_g2`), "if your hero has
  less health", "if it was defeated", since the second batch "if a unit (or 2) was defeated this
  turn" and "if you have 2 or 3 other grown units", and for statics "while attacking / defending /
  damaged".
- **Statics:** a bonus while attacking or defending, lords (+1 power, +1 health or both to your
  other units of a job, or to all your other units), a keyword while damaged or while you have
  other units of a job, cost −1 for a job, and −1 power for damaged enemy units.
- **Targets:** a chosen unit, a **random** unit (94 in `set_1000_g2`), all units matching a filter,
  this unit, you or your opponent, and **damage split at random** among enemy units ("deal 4
  damage split at random among enemy units": a `repeat` of a random choice and 1 damage; 7 in
  `set_1000_g2`, since the variety stage keeps few of one shape). Filters: whose, a job (your
  side only), damaged, cost at most 2–4. Random choices are made by the engine's random numbers,
  never a player; previews stop at them, so neither the network nor the client sees how they'll
  fall.
- **Rules that keep the new triggers sensible:** "when this takes damage and survives" never gives
  this unit health (no buff with health, no "remove damage"), and needs at least 2 health; "when
  you summon a token" never summons.

**The engine runs, but the generator doesn't make:** "else" branches, amounts equal to a
chosen unit's stat (`stat_of` a name; this unit's stat is generated), "its owner" as a target (`owner_of`), "if it's still in play" and "if it's your
turn" conditions, the "while this is in play" duration, choices the opponent makes
(`chooser`), and zone filters beyond the two uses the generator makes of the hand (a chosen
discard and a cost discount). Each is a small step: a sampler branch, its text,
its price and a test.

**In the grammar, but not built yet:** the `for_each` step (repeat steps for each matching
unit: "for each damaged enemy unit, draw a card"), the durations "until their next turn" and
"permanent", optional choices ("up to one"), and cost comparisons other than "at most". The
keyword filter is built but only used for counts, and `repeat` only for split damage.

**What's missing for a richer set** (the second grammar batch, blog part 3, roughly in order of value):

1. **Durations that fit the effect.** Done differently in P2's first batch: there are no
   temporary health changes at all (a "this turn" health bonus mostly did nothing).
2. **More things to count.** P2's first batch added damaged units, units with a keyword, cards
   in your hand and cards played this turn, and scaling buffs and power bonuses. The second batch
   added units defeated this turn, cards drawn this turn, grown units, this unit's stat as an
   amount, and scaling summons. Still missing: the stat of a chosen unit.
3. **More triggers.** P2's first batch added your own units being defeated, taking damage and
   surviving, playing an action, and summoning a token; the second batch drawing a card (never
   with a draw effect, so it can't loop), a unit surviving an attack it made, another unit getting
   a lasting bonus, and the end of each turn. Triggers are where combos and synergy come from, so
   this matters most for the synergy work.
4. **Other zones.** Abilities only touch the board, the hand (discard) and the deck (draw).
   Missing: bringing a unit back from the discard pile, searching the deck for a job, changing
   the cost of cards in hand, copying or transforming a card.
5. **Memory.** P2's first batch added "cards played this turn" (each card remembers the turn it
   was played), as a condition and a count; the second batch the turns cards were drawn and
   defeated, units that grow (a lasting buff on this unit from a repeating trigger), lasting losses
   (weaken) and decay. Still missing: counters and longer history (damage dealt this turn, units
   defeated this game).
6. **More card kinds and keywords.** Only units and actions, and five keywords. Items (lasting
   cards that aren't units), hidden traps that trigger on the opponent's turn, and keywords such
   as healing your hero when this deals damage or defeating any unit this damages are the
   obvious candidates, all with placeholder names.
7. **More than one ability per card,** once single abilities are priced well.

Compared with the genre as a whole (mechanics many card games share, described generically,
with placeholder names when built; never copied cards), also missing:

8. **Interacting with abilities.** Removing a unit's text, transforming a unit into another,
   taking control of an enemy unit, setting or swapping stats. Today an ability can only be
   answered by removing the whole unit.
9. **Making cards.** Adding a random card to hand, "pick one of three" generated options,
   shuffling cards into a deck. Card advantage and variety in play, and a good fit for a
   generated set.
10. **Randomness.** P2's first batch added random targets and damage split at random among enemy
    units. Still missing: split damage that can also hit the enemy hero, and random cards (with
    making cards, 9). Coin flips ("50%: …") are left out on purpose: they swing games and are hard
    to price.
11. **Keyword staples.** Heal your hero when this deals damage; defeat any unit this damages;
    ignore the first damage taken; attack twice a turn; can attack units but not the hero the
    turn it's played; extra damage on your actions; a delayed cost (locks mana next turn).
12. **Board position.** Nothing cares about neighbouring units.
13. **Hero-level play.** No repeatable hero power, no hero weapon or hero attacks, no hero armor.
    A hero power is a big structural change and a candidate for a game of our own.
14. **Card kinds.** Weapons for the hero, besides items and traps (6).
15. **Long-term goals.** Quest-like cards that reward completing a condition over several turns.
16. **Conditions on hand or deck.** "If you're holding a Baker", conditions on what's in your deck.

**Priority:** triggers, counting and memory (2, 3, 5) create synergy, so they give deck search
something to find; P2's first batch (2026-11-17) did the bulk of them, plus randomness (10).
Interaction and making cards (8, 9) add the most depth and are the obvious second batch. Hero-level play and
new card kinds (13, 14) change the game itself and probably belong to a game of our own. Which items go in
the first batch is decided when that work starts (stage-2 research plan, step P2).

## Where it stands

Card lab, seed 1, 60 cards, 6 jobs, variety 4: 449 draws, 60 kept (P2's first batch,
2026-11-17; 340 just before it).

| Stopped at | Draws | Main reason |
|---|---|---|
| Grammar | 1 | almost always legal by construction (the rare exception: a "this turn" bonus at the end of the turn) |
| Quality | 87 | mostly steps not connected, then too complex (dominated options are rare) |
| Card | 174 | mostly actions too weak to be a card (worth less than 1 mana): random targets are priced at 0.65 of a chosen one, so small random actions fall below it; then keywords a cheap unit can't pay for (89 before the batch) |
| Duplicate | 1 | the same card as one already kept |
| Variety | 126 | expected: most good draws are set aside |

Problems still visible in the output, and what will deal with each:

| Problem | Example | Fix |
|---|---|---|
| Options of different shapes where one is clearly better | "Heal your hero for 1 for each Archer (up to 5), or heal your hero for 2" | Value model (learned cost model, or agent choice spread) |
| Ability that does what a keyword does | "Duelist +1. While attacking, +2 power"; "While attacking, +1 power" is Duelist +1 | Keyword equivalence (planned, below) |
| Expensive units with weak stats; very strong repeating effects | cost 8, 2 power, 1 health; "at the start of your turn, defeat …" | Power budget decision, then the cost model |
| Conditions on jobs that rarely come up | "if you have 3 or more other Explorer units" | Job reachability (planned), then trigger rate |
| Sampling weights are guesses | — | Measured later, see below |

## Planned structural tests

- **Keyword equivalence.** Write keywords in the DSL too. When an ability compiles to the
  same thing as a keyword, replace it with the keyword (and then the card-level check above
  catches duplicates).
- **Fits the cost curve.** Reject cards whose estimated value is more than the most expensive
  card can pay for. It uses the rough table now and the cost model later, with no change
  to the rule. Waits on the power budget decision.
- **Job reachability.** Pass the set's job distribution in, and keep a job condition only if
  a deck built from the set can plausibly meet it. Waits on the jobs-per-set decision.

## Later: measured by the agent

Once the agent is trained on cards with abilities, these come from self-play logs, per
ability. Together they are the working definition of "card quality" for the curriculum stage.

| Measure | How | Replaces or confirms |
|---|---|---|
| **Fire rate** | Share of games where the card is in play and the ability resolves | Job reachability; finds dead triggers and conditions |
| **Choice spread** | How evenly the trained agent splits between a choose one's options, or accepts and declines a "you may" | Dominated options, including different shapes; may-costs that are always or never worth paying |
| **Impact** | The cost model's value of the card with the ability minus without it (or win rate with and without) | Card-level "can it matter" checks; finds abilities that never matter and ones that are too strong |
| **Card strength** | Win rate of decks with the card against the same decks with a vanilla card of the same cost | The rough costing table, via the learned cost model |

The complexity budget doesn't need replacing; it is a design choice about how readable the
cards are, not a guess about value.

## Tools

The card lab (`Blog/card_lab.py`) runs the whole pipeline and shows every stage, including
what was thrown away and why. Run these from the repository root: they use PythonServer's
environment.

The web page, at <http://localhost:8765>. Change the seed, set size, jobs, the vanilla, keyword-only and action shares, and variety there:

```bash
uv run --project PythonServer python Blog/card_lab.py
```

The same output in the terminal (`--rejected` adds the thrown-away draws):

```bash
uv run --project PythonServer python Blog/card_lab.py --text --count 50 --rejected
```

A self-contained page with one batch baked in, which needs no Python to view (for sharing or a blog post):

```bash
uv run --project PythonServer python Blog/card_lab.py --export lab.html --seed 7 --count 80
```

The page has the client's Lantern look, like the visualisers, and shows:
- each kept card as the client draws it (`Blog/painted_card.html`), with its painted art. The
  default seed, 0, gives the first cards of `set_200`, which have art (from a snapshot of their
  draws, `Blog/data/set_200_draws.json`, since today's grammar gives other cards for seed 0);
  other cards get a placeholder mushroom in their aspect's colour
- the funnel of draws through each stage, with counts per reason
- for each card, the checks it passed, its costing, its ability tree and its shape

One card's path through the grammar, animated, is the card generation visualiser
(`Blog/card_generation_visualiser.py`). It reads the sampler's derivation from
`src/cards/trace.py`, which makes exactly the same calls on the random generator as plain
sampling, so tracing never changes what is generated.

`scripts.generate_cards --kind set --count N` writes a playable set of N cards straight from
this pipeline (`cardsets/set_N.json`, plus a checklist `.md`), with `--vanilla-share`,
`--keyword-share` and `--action-share`. It uses 6 jobs, like the coverage set, so job conditions
can be met. Run the server on it with `scripts.server --cards cardsets/set_200.json`. `--kind coverage` builds the coverage set
for checking the engine and client. It uses the same pipeline.

## Log

- **2026-10-20:** First version.
  - New quality tests: complexity budget 4, connected steps, dominated options.
  - New variety stage and card lab.
  - One ability per card.
  - New card check: a keyword the unit already has.
  - Card text now says "chosen opposing Chef unit", not "chosen Chef opposing unit".
- **2026-10-20:** Derivation traces (`src/cards/trace.py`) and the card explorer, which shows
  the path through the grammar for one card at a time.
- **2026-10-20:** `generate_cards --kind abilities --count N`: playable sets straight from the pipeline.
- **2026-10-20:** Subtitles for units and event names for actions (`src/cards/names.py`),
  shown in the card lab and explorer.
- **2026-10-21:** Rules v2 (Hearthstone-style). The grammar's VP effects became hero effects
  (heal your hero, damage a hero), "can't ready" became freeze, energy became "gain an empty
  mana crystal", and the scoring trigger became "whenever this unit attacks the enemy hero".
  Activated abilities, `ready`, `exhaust` and the "exhausted" filter are no longer generated;
  Elusive is no longer granted. Stat budget 2 × cost + 1 from power and health only.
- **2026-10-21:** Card kinds: vanilla (4%) and keyword-only (25%) neutral units alongside ability
  cards, with a duplicate stage for them; keyword subtitles; aspects random or neutral (decks are
  one aspect plus neutral cards, behind `ONE_ASPECT`, off for now). `--kind abilities` became
  `--kind set` (`set_200`).
- **2026-10-22:** Measured with `scripts/experiments.py`: abilities were worth less than one stat
  point on average, and actions lost to a vanilla unit even at cost 0. A big reason: 54 of 133
  ability cards in `set_200` named a job, so with 6 jobs a filter like "enemy Baker unit" often
  had no target. Decks now focus on two jobs (70% of their units), and target restrictions on
  enemy units no longer use jobs (damaged or cost only). Next: price filters by how often they
  match, bigger amounts, a higher complexity limit for actions, lasting buffs and summons.
- **2026-10-22:** Step 2, from the fire check (`experiments.py fire`: how often a played ability
  card's ability hits a target). Only 53% of played ability cards ever did anything; each
  narrowing about halved the hits; triggers fired far less often than the value table assumed
  (start of turn 2.5 uses assumed, about 0.8 measured). Changes:
  - **Own job:** a unit's job is chosen before its ability, and job references are its own job
    75% of the time (`OWN_JOB`), so tribes reward their own members and focused decks meet them.
  - **Narrowing budget** quality test (at most 1).
  - **Costing:** `TRIGGER_USES` from the measurements; `NARROW_FACTOR` 0.5 per narrowing replaces
    the condition factor and also covers restricted filters, which were free before.
  - **Actions:** amounts start one higher and may go one higher, and actions get 2 more nodes of
    complexity.
  - **Prices** (`costing.price`): the rough value times a measured share, 0.4 for units and 0.2
    for actions (`experiments.py scale` on a set built with the changes above). Before these
    changes a deck lost 70–81% to a copy with its abilities swapped for stats; after them,
    the even point moved from about 0.1 to 0.3–0.5 of the value table.
- **2026-10-22:** Step 3a: lasting buffs. New effect `buff` (+power and/or +health on your
  units until they leave play: "A chosen unit of yours gets +2 power and +2 health", "Your
  units get +2 power"), weight 6. A buff on this unit when it's played is rejected (it's just
  more stats). Costing: a lasting point is worth one budget point, like a unit's own stats,
  and pays the full value: `PRICE_SCALE` now applies per effect, except to lasting stats
  (`STAT_RATE`), since it corrects the table's overvalued one-shot effects. Network: `op:buff`,
  `buff_power`, `buff_health` features, appended so older models still load (with zero weights
  for them) until the next retrain.
- **2026-10-22:** Step 3b: summons. New effect `summon` (weight 6): 1 or 2 tokens (2 only when
  a token has 3 stats or fewer), each 2–5 stats (6 on actions), sometimes a keyword (Guard,
  Charge, Armor +1, Duelist +1) and, on units, sometimes the unit's own job. Tokens are
  described inside the ability, so cards stay data; `src/cards/tokens.py` turns a description
  into a card with an id derived from it. Priced at the stat rate, like buffs: a token is a body
  in play. Network: `op:summon`, `token_power`, `token_health` (a token keyword uses the keyword
  features); the summoned unit is an ordinary card node.
- **2026-10-23:** Step 4: per-effect prices. `experiments.py effects` re-prices one group of cards
  (card type + main effect) at 0.5, 1 and 1.5 times its price, with 10 of each deck's 30 cards
  from the group, and fits where the deck ties with the same deck refunded (`costing.GROUP_SCALE`,
  measured with `tcgnet_v3`, retrained on summons and buffs). Damage, discard, bounce and freeze
  were underpriced (×1.2–2.3); unit draw (×0.35) and unit summons (×0.15) overpriced. Several
  groups lost even at the lowest price: buffs, heals, mana crystals, "this turn" stat and keyword
  grants, damage removal and statics. On units they now get ×0.1, and unit prices round to the
  nearest point (they rounded up), so these are mostly free extras. As actions they lose to a
  vanilla 1-mana unit at any price: open decision (stronger effects, or fewer of them as actions).
  Result on a fresh `set_200` (tcgnet_v3 / heuristic): real vs refunded 41% / 44% → 55% / 59%;
  real vs no actions 48% / 34% → 37% / 37%.
- **2026-10-23:** Stronger actions. Action amounts run from one above the effect's range to
  `ACTION_EXTRA` = 2 above it (the validator allowed only the base range, so since step 2 about
  10% of action draws had been rejected for "amount outside range"); stat bonuses and buffs on
  actions go to +4; summon actions get 3–7 stat tokens and pairs more often. Actions priced
  under 1 mana are rejected, and action costs round to the nearest mana. With today's prices
  that removes almost all heal, "this turn" grant, remove-damage, mana-crystal and hero-damage
  actions (each was worth less than a 1-mana vanilla unit in `experiments.py effects`); kept
  actions are mostly damage, summon, draw and buff. Weak unit groups go from 0.1 to 0.3
  (`GROUP_SCALE`): 0.1 overshot.
- **2026-10-28:** Activated (⟳) abilities removed from the code, not just closed off: the
  sampler, validator, card text, costing, complexity, coverage, engine (`ACTIVATE`), graph
  feature and client. Generated sets are unchanged (the option had weight 0). Checkpoints now
  save their feature and action names, and older ones load without the dropped column and row,
  with identical outputs.
- **2026-10-28:** The rest of the v1 exhaust / ready grammar removed: the `exhaust` and `ready`
  effects, the "exhausted" / "ready" filter and the "this unit is exhausted" condition (none
  were generated). The engine's `exhausted` flag is now `attacked`, and freeze is its own
  check, lasting through the frozen unit's owner's next turn. Generated sets are unchanged.
- **2026-10-29:** The trace's "Card kind" decision is now two: "Card type" (unit or action),
  then for units "Unit kind" (vanilla, keywords only or ability). It is still one draw, so
  generated sets are unchanged; only the derivation the explorer and visualiser show differs.
- **2026-10-29:** No "you may … if you do" on action cards: the sampler closes that step
  pattern for on-resolve abilities (a sampler test checks it). Units keep it. Generated sets
  change from here on; the committed card sets still have some may-actions until they are
  regenerated, and they still load (the engine and validator allow them).
- **2026-11-05:** New section "What the generator can say": what is generated, what the engine
  runs but isn't generated, what is in the grammar but not built, and what a richer set needs.
  No code change.
- **2026-11-15:** "What's missing" extended with gaps compared with the genre (8–16: interacting
  with abilities, making cards, randomness, keyword staples, board position, hero-level play,
  card kinds, long-term goals, conditions on hand or deck) and a priority note. No code change.
- **2026-11-17:** P2's first grammar batch (stage-2 plan, P2).
  - No temporary health: "this turn" stat changes are power only (health only changes through
    lasting buffs). Old sets with health bonuses still load and run.
  - Four triggers: another of your units (of a job) is defeated, this unit takes damage and
    survives (it never heals itself, and needs 2 health), you play an action, you summon a token
    (it never summons).
  - Counts: damaged units, your units with a keyword, cards in your hand, cards you played this
    turn (`played_this_turn`, a filter over cards in any zone but the deck). Lasting buffs and
    power bonuses can scale; health never scales with damaged units.
  - "If you've played 2 or more other cards this turn" as a condition.
  - Randomness: random targets (a choice whose chooser is `random`) and damage split at random
    (`repeat`, unrolled in the decision graph). Previews (the network's action outcomes and the
    client's) stop at the first random choice.
  - Rough prices: the new triggers' use rates are guesses (1.0, 0.8, 0.6, 0.5), a random target
    is worth 0.65 of a chosen one.
  - New sets `set_1000_g2`, `heldout_200_g2` and `armor_heavy_g2` (same seeds and recipes as the
    old ones); the old sets stay for comparisons. The coverage set was regenerated.
  - The card lab, generation visualiser and design loop keep `set_200`'s cards (the ones with
    painted art) from a snapshot of their draws made with the grammar of the time.
- **2026-11-18, measured use rates.** `experiments.py fire` with tcgnet_v7g2 on `set_1000_g2`
  (results.md): every trigger's use rate in `costing.TRIGGER_USES` is now the measured one. The
  four new guesses were all too high (`damaged` 0.8 → 0.43, `token_summoned` 0.5 → 0.32), and
  so were most of the 2026-10-22 rates (start of turn 1.1 → 0.64, end of turn 2.0 → 1.31); only
  an enemy unit being defeated went up (1.0 → 1.26). The `_g2` and coverage sets were
  regenerated with the same seeds; the new prices change which draws are kept, so most cards
  differ. The fire check's narrowing test no longer mistakes the `damaged` trigger for a filter.
- **2026-11-18, pricing from v6b.** `experiments.py effects` re-measured with v6b: removal was
  priced for a weak agent (`GROUP_SCALE` for unit and action damage up 1.5–2.3×), random targets
  were too cheap (`RANDOM_TARGET` 0.65 → 0.85), and unit groups priced at a floor (draw, summon,
  heal_hero, gain_crystal) take measured scales. `--groups` tests feature groups (random target,
  choose one). Deck search still finds over-used groups each round (results.md, deck search).
- **2026-11-18, classes.** `generate_card_set(classes=True)` (`src/cards/classes.py`): six play
  styles on a ring, each aspect two neighbouring ones; a style is a set of multipliers on the
  sampler's labelled choices, applied by the tracer (`Tracer.tilt`). A class never makes its
  opposite styles' signatures (a class check throws away what a forced path reaches) and damps
  its neighbours'. Class cards take one style or both (bridge, 20%); actions are a per-style
  share. Neutrals: 30%, units only, 70% vanilla (keywords allowed), the rest one style's ability
  with a one-stat-point tax. In class mode the variety stage compares only draws in the first
  draw's price group, since comparing across groups favoured damage (it has the most shapes).
  New sets `set_1000_c`, `heldout_200_c`, `armor_heavy_c` (194 cards: Armor is now Fortress only).
- **2026-11-20, clashing keywords.** A unit's second keyword can't clash with its first
  (`CLASHING_KEYWORDS` in `src/cards/vanilla.py`: Guard and Elusive). A playtest found an Elusive
  Guard that couldn't be attacked or chosen and didn't force attacks. The rules now let Guard
  override Elusive, so the one or two such cards in the saved sets play as plain Guards (their
  Elusive is wasted cost); the saved sets aren't regenerated, since any change to the draws
  reshuffles a whole set.
- **2026-11-20, home jobs.** `generate_card_set(home_jobs=True)`: each style on the ring has one
  of the set's jobs, so a class has two, shared one each with its neighbours. A class card's job
  choices (its own job, and the jobs its ability names: labels in `classes.JOB_LABELS`) lean 4× to
  them (`HOME_JOB`), and class decks focus on them (`notes["home_jobs"]`). Neutrals stay even.
  On by default for class sets (`home_jobs=False` turns it off): over three seeds payoffs find
  more of their job (5.2 → 6.9 units) and the spread between classes fell on two of three
  (docs/results.md).
- **2026-11-23:** Plain neutral units (vanilla and keyword-only) pay the neutral tax too, one stat
  point, as neutral ability units already did (`notes["neutral_tax"]`). Big Charge neutrals were
  in most class decks of the v8 loop's final table. Older sets take it in place with
  `reprice.tax_plain_neutrals`: `set_1000_cjpt` is the v8 loop's final set taxed (207 cards, 6 of
  them a mana dearer), `heldout_200_cjpt` the held-out set (46 cards).
- **2026-11-25, choose one.** Each option is priced on its own, in its own group with that
  group's scale, and the card pays 1.1× its best option (`costing.options`, `CHOICE_PREMIUM`);
  its group is its priciest option's. Before, a choose one was priced in its first option's
  group, so the order of the options set the price: Ember Gossip ("draw 2 cards, or summon two
  2/1s") paid the draw scale on a summon's value, 8 mana at generation and 10 after the loop,
  while Bonfire Gathering ("summon a 2/1, or draw 3 cards") paid the summon scale on draw 3 and
  cost 1. New quality test, a real choice (`lopsided_choice`): the sampler draws the second
  option as any effect, so the median option was worth a quarter of the other (59 of 88
  choose-ones in the loop's final set fail it); a set of 1,000 now has 36 choose-ones instead of
  88, none lopsided. Repricing keeps units whose ability needs them to survive damage at 2 health
  (`reprice.fit`).
- **2026-11-25, lone summons.** New quality test (`lone_summon`): no action whose only step
  summons one unit; it is a unit card that counts as an action, so a spells deck could be a units
  deck. The loop's final set had 26 (and 71 copies in its final table's 36 decks: at the summon
  scale, 0.63, "summon a 4/3" costs 2 mana). A new set of 1,000 has none, but 34 of its 250
  actions only summon two units (15 before), since redrawn summons land there.
- **2026-11-25, every effect at its own scale.** The choose-one fix, generalised: each effect is
  priced at its own group's scale wherever it is in the tree (`steps_value(..., scales)`), and a
  card's group stays its main effect, for the loop's correlations. A damage card with a
  follow-up summon ("deal 2; if it was defeated, summon two 3/1s") had paid the damage scale
  (4.81) on the summon too: 8 such actions came out at 7–10 mana in the regenerated set, none
  after. `set_1000_cr`: seed 0 with today's generator (per-effect prices, real choices, no lone
  summons, the neutral tax), repriced to the last loop's group prices (172 cards moved): actions
  cost 1–5, 38 choose-ones, no lone summons.
- **2026-12-03, second grammar batch (first half).** What's left of items 2, 3 and 5, plus bigger
  lords, so the growth classes have strong abilities (Moss's ability cards were priced at 1.02
  points on average and Meadow's at 1.47 in `set_1000_cr`, against Bog's 1.85; most were "+1 one
  stat" lords).
  - **Effects:** weaken (lasting loss on enemy units, a control signature) and decay (a drawback
    on this unit, its own step pattern; price below zero, kept out of group scales, where a lower
    scale would mean more stats).
  - **Triggers:** you draw a card, this attacks and survives, another unit gets a lasting bonus,
    the end of each turn. Guessed `TRIGGER_USES` (1.4, 0.5, 0.3, 2.4) until `experiments.py fire`
    measures them. Loop rules: no draw on the draw trigger, no buff on the bonus trigger.
  - **Counts and conditions:** units defeated this turn, cards drawn this turn, grown units;
    amounts from this unit's stat; scaling summons.
  - **Lords:** +1 to both stats, or to all your other units (no job), each priced as two.
    `quality.narrowing` counts a filter used twice (both stats of one lord) once.
  - **Growth units:** the target "this" for a buff on a repeating trigger is weighted 6 (2 before).
  - **Classes:** growth leans to repeating triggers (when played ×0.5), self-growth, the bonus
    trigger, grown counts, stat amounts, both-stat and all-unit lords, and decay; its lean to
    static abilities is gone (two thirds of Meadow's unit abilities were statics, mostly lords).
    Control gets weaken and defeated-this-turn; spells the draw trigger and drawn-this-turn;
    swarm scaling summons; aggro and fortress lean to "attacks and survives".
  - **Graph:** `op:weaken`, `op:decay` (negative buff amounts), `filter:drawn`, `filter:defeated`,
    `filter:buffed`, `amount_stat_of`, and an event feature per new trigger: 102 ability features.
    v8 loads with zero weights for them.
  - `set_1000_cb` (`generate_card_set(1000, seed=0, classes=True)`): Meadow's mean ability price
    1.63 (1.47 in `set_1000_cr`), Moss's 1.05 (1.02); about 5 self-growing units and 3–8 bonus-trigger
    payoffs per growth class (a class card takes one of its two styles, so about half of each
    growth class's cards are growth cards).
- **2026-12-04, class units across the curve.** An ability unit's starting cost had been
  `randint(1, 5)`, raised only when its ability didn't fit, and abilities take 7–13% of a unit's
  budget, so `set_1000_cb` had 2 ability cards at 6 mana out of 775 and none above (every 6+ card
  in the best decks was a neutral unit without an ability). Now the cost is drawn first from
  `COST_WEIGHTS` and the ability's numbers grow with it (size above). Actions are unchanged:
  they cost half their price, prices are linear in the amounts and the action scales are low,
  so a big action would need absurd numbers ("draw 7" priced at 2 mana in a trial); straight from
  the generator actions cost 1–3, and only the price loop moves them up. `set_1000_cc`
  (`generate_card_set(1000, seed=0, classes=True)`) and `heldout_200_cc` (seed 7): class ability
  units at 6+ mana (none before), their abilities priced about 2x the 1–3 mana ones'.
- **2026-12-04, actions with two effects.** The "double" step pattern (an effect, then one on a
  player: draw, summon, heal or damage a hero, gain a crystal, discard) had never made a card: the
  connected-steps test threw away all 275 doubles in a set of 1,000, since a player isn't a card an
  earlier step touched. An action's top-level steps may now add an effect on a player (units keep
  the rule: on them it reads as glue). Doubles then passed so much more often than other shapes that
  they took 86 of 205 actions; the double pattern's weight on actions is 1.5 (3 on units).
  Regenerated `set_1000_cc` and `heldout_200_cc` (same seeds): 267 actions, 104 one effect, 76 two
  effects ("Deal 2 damage to the enemy hero. Summon two 1/3 Sprouts with Charge."), 67 "if it
  was defeated", 20 choose one; 2 actions at 5–6 mana from the generator (none before).
- **2026-12-04, traces saved and replayable (for the loop's mutations).** `scripts.generate_cards
  --kind set` saves each card's derivation beside the set (`<set>.traces.json`; 4.3 MB for
  `set_1000_cc`), which doesn't change the cards (the set files regenerate identically). The tracer
  can replay a trace with some decisions freed or forced (`Tracer.replay`, matched by label in order),
  and `CardGenerator.redraw` runs a card through every stage again that way; a unit's stat split is
  reused from the trace when its budget is unchanged, so a replay with nothing freed gives the same
  card. `src/cards/mutate.py` builds the price loop's moves on it: re-cost (a new starting cost, the
  numbers drawn again at its size, the shape kept) and rewrite (a new ability in the card's class).
- **2026-12-06, re-costs keep the body.** `CardGenerator.size_down` draws a unit's numbers that many
  sizes below its cost's (`size_for_cost`); `mutate.recost` steps it up from 0 until the unit keeps
  `min_body` stat points (the median of the set's class units with abilities at the new cost). On the
  first mutation run's 72 re-costs, 42 now keep the body (the rest are rewritten instead), with stats
  0.76 above their peers' mean and ability prices 0.36 below (before: 0.81 below and 0.24 above).
- **2026-12-08, the learned cost model can price generated sets.** `generate_card_set(cost_model=…)`
  and `scripts.generate_cards --cost-model MODEL`. On a new seed (`set_1000_cd`, seed 7) the model
  trained on `set_1000_cc` moved 854 of 1,000 cards (class actions from 1–5 mana to 1–8), but
  balanced it badly, so it isn't the default: each set is priced by a model of its own games.
- **2026-12-08, playtest fixes** (the same day; general tests, no card named):
  - situational statics are only power while attacking that scales with a count: a fixed amount
    is Duelist, and "+N health while defending" is gone;
  - a start-of-turn trigger can't count this turn's cards played, drawn or defeated
    (`counts_nothing_yet`): there are none yet (3 such cards in `set_1000_ccl`);
  - "whenever you summon a token" fires for any unit that enters play on your side, played or
    summoned, and its text says so;
  - no duplicate abilities within a class and its neutrals (89 extra copies in `set_1000_ccl`);
  - draws are at most 3 cards and priced more per card the more they draw;
  - a minimum for unit abilities (0.25 points) was tried and dropped the same day: it cut "has Guard
    while damaged" and "+1 power for each Scholar while attacking" only because their groups'
    hand scales sit at an old 0.3 floor. The set's cost model prices them instead.
  On a sample of 1,000 class cards (seed 7): no duplicates, no start-of-turn counts, no transient
  health, and the only plain draw action is "draw 3" at 2 mana, once per class.
- **2026-12-08, part 3's set shape** (`set_2000_p3`, seed 11): 200 cards a class and 800 neutrals,
  with exact quotas. 200 neutral actions are made first (`NEUTRAL_ACTION_TILT`: one or two plain
  effects, no choices, follow-ups or class-plan effects such as defeat, bounce, discard, weaken and
  crystals), so a class can't remake a neutral staple. Neutral units are half plain (vanilla share
  of plain ones 0.14 → 0.4) and half with one style's ability; neutral jobs are even (89–111 each).
  Armor 2 only on units costing 5 or more (`keyword_range`). Action names: eight words per aspect,
  woodland words for neutrals, and generic nouns before borrowing another habitat's word (98
  borrowed names before, none after).
  - Neutral actions: damage 53, draw 39, buffs 38, summons 32, healing 19, face damage 10, freeze 5,
    remove damage 4; 129 of 200 have two effects.
  - Plain neutral units are capped by the duplicate rule (same cost, stats and keywords): 68 vanilla
    and 237 with keywords, so the generator makes ability units for the rest (295).
- **2026-12-09:** Home jobs only, after generation (`src/cards/retag.py`, `scripts.retag_jobs`).
  The generator only leans class units to their two home jobs, so about a third of each class had
  one of the other four. Re-tagging a priced set moves those units (and any class ability about a
  job outside the class) onto a home job, renaming the unit and patching its trace. Abilities that
  differed only by job then collide, so the repeats are drawn again (`mutate.rewrite`'s draw, the
  job forced) until they name only home jobs and repeat nothing, and priced by the set's cost
  model (`price_set(only=...)`). On `set_2000_p3h`: 276 units moved, 57 abilities moved, 70 redrawn.
  The generator itself still only leans: a new set needs the same step.
