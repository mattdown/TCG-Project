# TCG-Project

Goal: generate a complete, balanced ~3000-card set for an **original** trading card game from
scratch. The rules are written by hand; agents trained through self-play judge the cards.

1. **Part a:** rules engine and state graph.
2. **Part b:** self-play agent.
3. **Part c:** card set generation.

Stage 2 (balancing against the best decks, not the average) is planned in
[docs/stage-2-research-plan.md](docs/stage-2-research-plan.md).

The rules follow Hearthstone's broad structure (rules v2: mana, heroes, attacks; the earlier
Lorcana-style v1 is summarised in docs/technical-plan.md section 2). The card pool is entirely synthetic: never use real cards, names or text from any
existing game. Read [docs/technical-plan.md](docs/technical-plan.md)
for the design.

## Status and planning

- [docs/mission.md](docs/mission.md): the aim and the method, from card generation to the price
  loop, at a high level. It changes only if the aim or method does; read it first.
- [docs/roadmap.md](docs/roadmap.md): where things stand, open work, open decisions and known
  limitations. Open items only: when work lands, delete its item rather than ticking it.
- [docs/results.md](docs/results.md): every measurement, dated (model win rates, experiments,
  profiles). Add new numbers here, not in the roadmap.
- [docs/technical-plan.md](docs/technical-plan.md): the design as it is now. Change it when the
  design changes; history goes in a sentence, not a section.
- A private note outside the repository (`CLAUDE.local.md` says where) has personal things: blog
  drafts, costs, private links. Project status doesn't go there.

Decisions already made (don't re-open without a reason):
- **Cards:** fully synthetic cards; all game terms are placeholders. Every card is generated
  from the grammar, even for tests (the coverage set), never written by hand.
- **Rules v2:** Hearthstone-style, chosen because more players and readers know it. Heroes
  with 30 health, mana up to 10, units attack units or the hero. Units only attack.
- **Blog series:** "Building AI Playtesting Tools for Trading Card Game Design", three parts (decided 2026-12-22;
  a fourth, a game of our own, is now a separate future project with its own posts). Part 1 setup and card
  generation; part 2 self-play and balancing as a method (on `set_1000_c*`); part 3 the method on a
  bigger class set (200 cards a class, 800 neutrals) with the grammar as it is (decided 2026-12-08),
  priced by a cost model trained on its own games and balanced by the loop. The future game
  adds a twist of its own on these tools while keeping the usual TCG DNA. Each part ships as a
  tag on `main` (`part-1`, `part-2`) and a GitHub release with that part's agent as `tcgnet.pt`.
- **Model:** PyTorch, with the heterogeneous GNN (`--arch gnn`) as the default model. The
  entity transformer (`--arch transformer`) is kept for accelerators.
- **TPUs:** no TPU / JAX work until profiling shows the model is the bottleneck.
- **Training:** on the CPU (faster than MPS for these small graphs). Judge models with
  `scripts.benchmark` (400 paired games) on `heldout_200` and `armor_heavy` (their `_g2` versions
  for models trained on `set_1000_g2`, P2's grammar; for models trained on the class set
  `set_1000_c`, `heldout_200_c` only: with classes, Armor is one style's, so an Armor-heavy set
  no longer tests keywords evenly), not `set_200`, which is part of the training set; a 100-game training eval is too noisy to pick a checkpoint. No
  mirror-deck training (deck luck doesn't cap the win rate). Aspects are a player feature only,
  not a card feature, until they mean something.
- **Theme:** mushrooms with jobs ([docs/theme.md](docs/theme.md)). Game terms and keywords stay generic;
  aspects are habitats (Ember, Bog, Moss, Meadow, Glow, Frost) and, in sets generated with
  classes (`set_1000_c`, `src/cards/classes.py`), Hearthstone-style classes: a deck is one class
  plus neutral cards. Six play styles sit on a ring and each class takes two neighbouring ones
  (decided 2026-11-18); a class never makes its two opposite styles' signatures. Neutrals are 40%
  of the set (since 2026-12-08; 30% and units only before): a quarter of them actions, the simple
  staples any class might play (made first, so classes don't remake them), half plain units (vanilla or
  keywords) and a quarter units with one style's ability. Every neutral unit pays a 1-stat-point tax
  (plain ones too since 2026-11-23). One cost model for all classes ([docs/stage-2-research-plan.md](docs/stage-2-research-plan.md)
  4G). Older sets (`_g2` and before) keep random aspects and decks that draw from the whole set.
  Emergent classes (clustering, a synergy graph) are future work. Traits are jobs
  (tribes that cross aspects). In class sets each class has two home jobs, shared one each with
  its ring neighbours (decided 2026-11-20, `home_jobs` in `src/cards/classes.py`), and leans to
  them. Decks focus on two jobs (a class deck on its home jobs; 70% of their units, `FOCUS_JOBS` in
  `src/game/decks.py`), so abilities about your own jobs have something to work with; enemy-side
  job filters aren't generated.
- **Client:** the Unity client is a thin view. The Python server owns all rules and state.
- **Ability generation:** generate and test with general tests on the tree's shape, never
  rules about particular cards; one ability per card for now. Keep
  [docs/ability-generation.md](docs/ability-generation.md) up to date (stages, tests,
  numbers, log) whenever the generator changes.
- **Abilities:** authored as trees (the grammar in docs/technical-plan.md section 3), compiled to
  decision graphs that the engine walks and the GNN reads. Static abilities and keywords stay
  declarative.

## Layout

```
PythonServer/   Python 3.12, managed with uv. Run everything from here.
  src/cards/    card schema (pure data), generators (vanilla, keywords, coverage), ability
                sampler / validator / card text, quality tests, the card pipeline
                (generate.py), derivation traces (trace.py), rough costing, repricing a set
                in place (reprice.py), re-tagging a class set to its home jobs (retag.py), filling a set's cheap end of the curve (curve.py), pricing in small steps with fresh games between them (price_steps.py: an ensemble of cost models, a trust region), classes (classes.py: the ring of play styles), the learned cost
                model (cost_model.py: card values from matchups, a Bradley–Terry model over a card GNN,
                src/model/card_value.py)
  src/game/     rules engine, decks, terms.py (every player-facing name)
  src/graph/    encode.py (state → NumPy; abilities.py: ability nodes and edges) → builder.py (PyG) /
                dense.py (padded tensors)
  src/model/    gnn.py, transformer.py, registry.py (create / save / load by arch)
  src/agents/   random, heuristic, neural and search (within a turn) agents; match runner;
                tactical puzzles (positions with a sure lethal)
  src/training/ PPO self-play (ppo.py), self-play worker processes (workers.py)
  src/deck_search/ MAP-Elites over decks (map_elites.py): the archive of elite decks; the metagame
                (metagame.py): matchup tables, Nash and smoothed equilibria, balance targets; the
                price loop (price_loop.py): group prices from the metagame, with double-oracle deck search, and
                per-card fixes (card_fixes.py: nerf the cards that carry a dominant deck); the deck
                surrogate (surrogate.py, data from matchup_data.py): a deck-graph GNN
                (src/graph/deck_graph.py, src/model/deck_gnn.py) predicting matchups and profiles;
                surrogate-assisted MAP-Elites (assisted.py): the surrogate picks each batch's decks;
                card mutations in the loop (card_mutations.py); style drivers (style_drivers.py): which
                generator choices move each play-style measure
  src/server/   GameSession: JSON requests → engine (used by scripts/server.py)
  scripts/      generate_cards, experiments, train, benchmark, map_elites, server (run as `python -m scripts.<name>`)
  cardsets/     generated card sets (JSON, one card per line)
  models/       trained checkpoints (gitignored); models/tcgnet.pt is the server's AI
  tests/        pytest
TCGClient/      Unity 6000.3.28f1, URP 2D template
docs/           roadmap, results, technical plan, stage-2 plan, ability generation, client protocol
                and design, theme, draw.io diagrams (+ PNGs)
Blog/           everything that isn't the game or training: the card lab (card_lab.py,
                card_kit.html), the card explorer (card_explorer.py: every card of a set, filtered by class), card_generation_visualiser (one card's path through the grammar, animated),
                gnn_visualiser (how the GNN reads the board, one layer, and the policy and value heads, animated), design_loop (the
                series' generate-playtest-measure-tune loop as one animated panel), map_elites_visualiser (part 2: how
                MAP-Elites finds each class's best deck of every play style, replaying the real search's history), cvt_map_elites
                (the search on six measures, a CVT map against the mix, replaying one loop round's search; not in a post), class_styles
                (part 3: a still image of how each class's final decks play on the six measures), part 2's explainers on the
                price loop's real data: spaces_diagram (generation, pricing, card, deck and play-style space, one looping panel), metagame_styles (the final table's decks on the ring, played against the mix), playstyles_explainer (the ring of play styles, what each makes and how
                it's measured), pricing_explainer (the hand-written price, group prices from the metagame,
                per-card fixes), nash_explainer (the matchup table, Nash and smoothed equilibria, double
                oracle), painted_card.html (the client's card, shared), data/ (set_200's draws, saved before the grammar grew, so
                the demos keep the cards with painted art), tests/;
                uses PythonServer's environment, writes to Blog/build/ (gitignored)
```

## Commands (from `PythonServer/`)

```
uv sync
uv run pytest
uv run python -m scripts.generate_cards     # --kind keywords|vanilla|set|coverage, --count N;
                                            # --cost-model MODEL: price the set with a model of its own games
uv run python -m scripts.train [--arch gnn --iterations 100 --workers 4]   # CPU by default: MPS is slower for these small graphs;
                                            # --workers: self-play processes (4 suits an M4); --decks ARCHIVE_OR_FINAL
                                            # --deck-share 0.5: half of each side's decks from a search's elites
uv run python -m scripts.train --eval-cards cardsets/heldout_200.json cardsets/armor_heavy.json --wandb tcg-selfplay
                                            # evals on held-out sets during training; logs to W&B
uv run python -m scripts.benchmark --games 400 --no-random --cards cardsets/heldout_200.json cardsets/armor_heavy.json \
    --models models/a.pt models/b.pt    # paired games; --search adds each model with search within a turn;
                                            # --mirror, --hide-aspects (ablations);
                                            # --decks ARCHIVE [--vs-random]: MAP-Elites elites instead of random decks
uv run python -m scripts.puzzles --model models/a.pt   # does it find lethal? puzzles from its own games
uv run python -m scripts.map_elites --cards cardsets/set_1000_g2.json   # deck search (heuristic agent, ~12 min);
                                            # writes data/elites/<set>.json; --rescore ARCHIVE --agent MODEL;
                                            # --surrogate models/surrogate_gnn_120k.pt: screens each batch with it
                                            # --against LOOP/final.json: opponents from a price loop's final mix
uv run python -m scripts.metagame data/elites/heldout_200_c.json   # matchup table of the top elites per class,
                                            # its equilibria and balance targets (~1 min; --agent MODEL, --load)
                                            # --against LOOP/final.json: the elites against that table instead
uv run python -m scripts.price_loop --cards cardsets/set_1000_cr.json --rounds 8   # prices from the metagame,
                                            # from round 0 (a search against random decks); or an ARCHIVE's top elites;
                                            # (~6 min a round); writes data/price_loop/<set>_loop/ with each round's map;
                                            # --agent MODEL --surrogate CKPT: the model plays the table and the search
uv run python -m scripts.retag_jobs SET --traces TRACES --cost-model MODEL --out cardsets/NAME.json
                                            # each class's units on its two home jobs; repeats redrawn and priced
uv run python -m scripts.fill_curve SET --traces TRACES --maps LOOP/round_0*.map.json --cost-model MODEL --out cardsets/NAME.json
                                            # least used dear cards redrawn as 1- and 2-mana cards (no --out: the plan)
uv run python -m scripts.price_steps SET --pretrain HEURISTIC_DATA --data V11_DATA --archive ARCHIVE \
    --agent models/tcgnet_v11.pt --steps 4 --out data/price_steps/NAME   # cost-model pricing in steps: each card
                                            # moves at most a mana (2 stat points) by what an ensemble agrees on,
                                            # then fresh games at the new prices and a fine-tune (~15 min a step)
uv run python -m scripts.matchups data/elites/set_1000_cjp.json --pairs 40000   # deck pairs from a search's
                                            # history, 8 games each (~5 min; --agent MODEL is ~100x slower)
uv run python -m scripts.surrogate --arch gnn --data data/matchups/set_1000_cjp.heuristic.json \
    --history data/elites/set_1000_cjp.json --table data/metagame/set_1000_cjp.heuristic.json   # trains the
                                            # deck surrogate (--arch sets: the Deep Sets baseline); --load judges one
uv run python -m scripts.cost_model --data data/matchups/set_1000_cjp.heuristic.json --out models/cost.pt \
    --report cardsets/set_1000_cjp.json     # the learned cost model: card values from matchup data
                                            # (~1 min); --jitter N plays the data's decks on nudged copies
                                            # of its set, which pins down what stats and mana are worth;
                                            # --curve: a new model also values each deck's mana curve
uv run python -m scripts.server            # tcp://*:5555 for the Unity client; the AI searches its turn (--no-search: raw policy);
                                            # --elites ARCHIVE offers each class's best deck (data/elites/set_1000_c_share.json,
                                            # or a price loop's final.json: the latest is cardsets/set_2000_p3wd.json
                                            # with data/elites/set_2000_p3wd_final.json and models/tcgnet_v11.pt)
```

Blog tools, from the repository root:

```
uv run --project PythonServer python Blog/card_lab.py     # card lab web page: a batch and what was thrown away (--text, --export)
uv run --project PythonServer python Blog/card_explorer.py   # every card of set_1000_c by class (--cards SET, --before SET: what repricing changed,
                                                                              # --decks FINAL_OR_TABLE: the metagame's decks)
uv run --project PythonServer python Blog/card_generation_visualiser.py   # --card N (first card of set_200), --count N, --render for an MP4, --refresh-art (with pillow)
uv run --project PythonServer python Blog/gnn_visualiser.py               # also _1 to _3.html, one per part, for the blog; --render for MP4s
uv run --project PythonServer python Blog/design_loop.py                  # the design loop panel for the blog
uv run --project PythonServer python Blog/map_elites_visualiser.py        # part 2's MAP-Elites explainer; replays a per-class search saved with --history (--archive)
uv run --project PythonServer --with playwright python Blog/class_styles.py   # part 3: each class on the six measures, a PNG (--replay: play its games, ~30 s)
uv run --project PythonServer python Blog/cvt_map_elites.py               # not in a post: a CVT search against a loop's mix (map_elites --against --from-table --history)
uv run --project PythonServer python Blog/spaces_diagram.py               # part 2: the five spaces, one looping panel
uv run --project PythonServer python Blog/metagame_styles.py              # part 2: the metagame on the ring (--replay: play its games, ~2 min)
uv run --project PythonServer python Blog/playstyles_explainer.py        # part 2: the play styles and their measures (--render for an MP4)
uv run --project PythonServer python Blog/pricing_explainer.py            # part 2: card prices, group tuning, per-card fixes
uv run --project PythonServer python Blog/nash_explainer.py               # part 2: equilibria and double oracle
uv run --project PythonServer --with playwright python Blog/thumbnail.py  # part 1's thumbnail (cards + state graph), a 1200x630 JPEG
uv run --project PythonServer --with playwright python Blog/thumbnail_2.py  # part 2's: Ember's MAP-Elites map, simplified, no text
uv run --project PythonServer --with playwright python Blog/thumbnail_3.py  # part 3's: the six classes' average play-style shapes, no text
uv run --project PythonServer --with playwright python Blog/teaser.py    # part 1's teaser video: a clip of each demo, spliced (--pages DIR)
uv run --project PythonServer pytest Blog/tests
```

Training prints are buffered when piped. Use `PYTHONUNBUFFERED=1` to watch a log. For long runs, wrap
the command in `caffeinate -ims` (and `nohup ... &`) so the Mac doesn't sleep. The
`torch.jit.script` FutureWarning comes from PyG and is harmless.

## Conventions

- **PythonServer is the game and training only.** Anything else (viewers, explainers, blog pages
  and their tests) goes in `Blog/`. It imports PythonServer's code (each script puts `PythonServer`
  on `sys.path`) and runs with its environment, from the repository root.
- **Cards are data.** A new card must never need new code. The network never sees a card ID,
  only what the card is, so it handles unseen and generated cards.
- **Player-facing names** go through `src/game/terms.py`, so the game can be renamed in one place.
- **Hidden information.** Observations and the server's state are always from one player's
  point of view. Never leak the opponent's hand, deck list or deck order
  (search guesses them from the set: `Game.determinize`).
- **Engine changes** come with tests in `tests/test_engine.py`. Use the helpers in
  `tests/helpers.py` to set up positions.
- **Code style.** Match the surrounding code: dataclasses, type hints, short docstrings that
  say why, and few inline comments.
- **Diagrams.** Edit `docs/architecture.drawio` in draw.io, then re-export the PNGs:
  `drawio -x -f png -s 1.25 -p 1 -o docs/architecture_overview.png docs/architecture.drawio`
  (`-p 2` → `architecture_state_graph.png`, `-p 3` → `architecture_ability_grammar.png`).
- **Git.** Commit only when asked.

## Unity client

- **Protocol:** [docs/client-protocol.md](docs/client-protocol.md) has every request with
  real example responses, the state fields and the client flow. The server code is
  `PythonServer/src/server/session.py`.
- **Design:** [docs/client-design.md](docs/client-design.md) has the agreed look (colours,
  fonts, layout, the card and its states) and the interaction model (drag targets driven by
  `legal_actions`, tap to inspect). It links the mockup canvas; read the canvas with the
  Artifact tool when you need exact markup.
- **Reference implementation:** the PyTenTen project (its path is in `CLAUDE.local.md`)
  already solves the plumbing.
  - `Assets/Scripts/NetworkClient.cs`: NetMQ REQ socket on a background thread, with a queue.
  - `Assets/Scripts/UnityMainThreadDispatcher.cs`: hands responses back to the main thread.
  - NetMQ and its dependencies come from NuGetForUnity: see that project's
    `Packages/manifest.json`, `Assets/packages.config` and `Assets/NuGet.config`.
  - JSON uses Newtonsoft.Json. Animation uses DOTween (free).
- **Client code** (`TCGClient/Assets/Scripts/`): `Net/` (NetMQ REQ socket on a thread +
  main-thread dispatcher), `Protocol/` (JSON models, snake_case like the protocol), `View/`
  (`CardView`, palette, `Ui` building blocks and `UiTheme`, the client's few chrome strings in
  `UiText`), `Board/` (`BoardView` renders a state and animates action results,
  `BoardInteraction` handles drags, drop zones, taps and reading hand cards large (hover, or hold and slide on touch), `ActionLog` the log strip and history, `Overlays.cs` has inspect, mulligan,
  game over and the deck choice (from `deck_options`, before each game), `GameController` runs the request flow and steps the AI with `ai_move`).
  The human's decisions are commands (`Commands.cs`): each step picks its action from the
  latest `legal_actions`, so a multi-step choice like the mulligan is picked locally and sent
  in one go, and indexes never go stale.
  Ability UI: `View/CardText.cs` builds card text from the server's `keywords` and
  `ability_text`; `Board/AbilityPanels.cs` has the choice banner and the dev scenario panel
  (DEV button); `Board/GraphOverlay.cs` is the GNN overlay (the `graph` request: nodes, edges and embeddings
  over the darkened board, toggled by the GNN button; tapping a node opens `Board/GraphNodePopup.cs`, its
  features, stages, and each layer's messages and attention from the `graph_node` request, and tapping a layer
  there opens `Board/GraphLayerPopup.cs`, that layer's GATv2 steps from `graph_layer`); `Board/AutoPlayer.cs` is a dev-only random player for soak tests (add it to the
  Game object in Play mode). Marcellus SC and Outfit lack some symbols (→, ❄): DejaVu Sans Bold
  is their TMP fallback.
- **No rules in C#.** Drop zones come only from `legal_actions`; drag previews ("-2",
  "Defeated") come from each legal action's `preview`, and animations from each action
  record's `result`; the engine records both as it applies the rules (`StepResult`), so the
  client never works out a result. Animation uses DOTween (free; its TMP tweens are Pro-only, so tween TMP values by hand).
- **Generated assets:** the card prefab, `Scenes/Main.unity`, TMP font assets and sprite import
  settings are built by `Scripts/Editor/ClientAssetBuilder.cs` (menu **TCG > Rebuild Client
  Assets**, or `-executeMethod ClientAssetBuilder.BuildAll` in batch mode). Change layout there,
  not by hand: a rebuild overwrites the prefab and scene. Placeholder sprites come from
  `TCGClient/Tools/make_placeholder_sprites.py` (`uv run --no-project --with pillow python Tools/make_placeholder_sprites.py`).
- **Card art:** `Tools/card_art/card_art.py` (a written scene per card in `scenes.json` + the
  shared style → Gemini → `ArtSource/cards/` → shrink to `Assets/Resources/CardArt/`); see the
  docstring and docs/theme.md, "Generating card art". Scenes and art are keyed by name, subtitle
  and habitat (`src/cards/art.py`), never card ID: `card_set` sends each card's `art` key and
  `CardView` loads it, or a placeholder silhouette if there's no image. It uses its own key (`TCG_ART_GEMINI_KEY` or `~/.config/tcg-art.key`),
  never `GEMINI_API_KEY`.
- **NetMQ shutdown:** `NetMQConfig.Cleanup` can hang in Unity; it runs on the network thread,
  which is abandoned if slow. Never call it on the main thread (it froze the editor).
