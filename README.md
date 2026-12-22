# TCG-Project

AI playtesting for trading card game design. Cards are generated from a hand-written grammar, and an agent
trained by self-play, a graph neural network that reads what each card does, plays them, so designers can see
which cards are too strong or too weak, and which decks a good player would build.

The blog series is the readable version, with interactive demos:

- [Part 1: generating cards and a GNN agent](https://mattdown.ai/posts/tcg-part-1/)
- [Part 2: balancing against the best decks](https://mattdown.ai/posts/tcg-part-2/)
- Part 3 (next): the method on a bigger set of 2,000 cards.

The goal for the future is to use the tools to make an original game, as a separate project.

Everything is synthetic: no real cards, names or text from any existing game. All game terms are placeholders,
so the game can be renamed in one place (`PythonServer/src/game/terms.py`).

## Where to read more

- [docs/technical-plan.md](docs/technical-plan.md): the design as it is now (rules, the ability grammar, the
  state graph, the network).
- [docs/results.md](docs/results.md): every measurement, dated.
- [docs/roadmap.md](docs/roadmap.md): open work.
- [docs/stage-2-research-plan.md](docs/stage-2-research-plan.md): the balancing method and related work.
- [docs/ability-generation.md](docs/ability-generation.md): how abilities are generated and tested.
- [docs/client-protocol.md](docs/client-protocol.md) and [docs/client-design.md](docs/client-design.md): the
  Unity client.
- [docs/theme.md](docs/theme.md): mushrooms with jobs.

## Repository layout

```
PythonServer/       the game and training (Python 3.12, uv); run everything from here
  src/cards/        card schema, generators, ability sampler / validator / card text, costing, classes,
                    repricing, the learned cost model
  src/game/         rules engine, decks, terms.py (every player-facing name)
  src/graph/        game state → graph arrays (encode.py) → PyG graphs (builder.py)
  src/model/        the GNN (default) and an entity transformer
  src/agents/       random, heuristic, neural and search agents; match runner
  src/training/     PPO self-play
  src/deck_search/  MAP-Elites deck search, the metagame and its equilibria, the price loop, per-card
                    fixes, the deck surrogate
  src/server/       JSON game session for the Unity client
  scripts/          command-line entry points (python -m scripts.<name>)
  cardsets/         generated card sets (JSON)
  tests/            pytest
  models/, data/    checkpoints and run output (not in git)
TCGClient/          Unity 6 client (6000.3.28f1): a thin view, the server owns every rule
Blog/               the blog's interactive pages, built from real runs, and their tests
docs/               design, results, roadmap
```

## Getting started

Needs [uv](https://docs.astral.sh/uv/). From `PythonServer/`:

```
uv sync
uv run pytest
```

Checkpoints aren't in git. Download `tcgnet.pt` from the
[releases page](https://github.com/mattdown/TCG-Project/releases) into `PythonServer/models/`: the `part-2`
release has `tcgnet_v8`, the current agent, and `part-1` has part 1's. Or train one:

```
uv run python -m scripts.train --iterations 100    # models/tcgnet.pt; the CPU is faster than MPS for these small graphs
```

### Playing

Start the server on part 2's card set, then open `TCGClient/` in Unity 6000.3.28f1 and press Play in
`Scenes/Main.unity`:

```
uv run python -m scripts.server --cards cardsets/set_1000_cr.json    # tcp://*:5555; the AI searches its turn
```

The client talks JSON over ZeroMQ; its drop zones, previews and animations all come from the server. The GNN
button overlays the state graph on the board. With `--elites ARCHIVE` the server offers each class's best deck
from a deck search (below).

### The main commands

```
uv run python -m scripts.generate_cards --kind set --count 1000 --classes   # a class set, like part 2's
uv run python -m scripts.benchmark --games 400 --no-random --cards cardsets/heldout_200.json --models models/a.pt models/b.pt
uv run python -m scripts.map_elites --cards cardsets/set_1000_cr.json --per-class   # deck search; data/elites/<set>.json
uv run python -m scripts.metagame data/elites/set_1000_cr.json      # the matchup table and its equilibria
uv run python -m scripts.price_loop data/elites/set_1000_cr.json --rounds 5   # prices from the metagame
uv run python -m scripts.cost_model --help                          # the learned cost model
```

Each script's `--help` has its options. [CLAUDE.md](CLAUDE.md) lists them all with typical arguments, and
[docs/results.md](docs/results.md) has the exact commands behind each measurement.

### The blog's demos

From the repository root; each writes a self-contained page to `Blog/build/`:

```
uv run --project PythonServer python Blog/card_generation_visualiser.py   # part 1: one card's path through the grammar
uv run --project PythonServer python Blog/gnn_visualiser.py                # part 1: the GNN, in three parts (needs a model)
uv run --project PythonServer python Blog/card_lab.py                      # part 1: the first 200 cards
uv run --project PythonServer pytest Blog/tests
```

Part 2's pages (`spaces_diagram`, `playstyles_explainer`, `map_elites_visualiser`, `nash_explainer`,
`pricing_explainer`, `metagame_styles`, `card_explorer`) replay saved runs from `PythonServer/data/`, which
isn't in git: run the deck search and the price loop first. Their docstrings say which runs they read.

## The game

Hearthstone-style ([docs/technical-plan.md](docs/technical-plan.md), section 2). Two players, each with a hero
on 30 health and a 30-card deck of one class's cards and neutrals (up to 2 copies of a card). Each turn: gain a
mana crystal (up to 10) and refill them all, draw a card, then play cards and attack. A unit can't attack the
turn it's played; units attack enemy units or the enemy hero, and damage on units stays. A hero at 0 health
loses.

Keywords: **Guard** (must be attacked first), **Elusive** (can't be attacked or chosen by enemy abilities until
it attacks), **Charge** (can attack at once), **Duelist +N** (+N power while attacking), **Armor +N** (takes N
less damage from attacks). The six classes are habitats (Ember, Bog, Moss, Meadow, Glow, Frost), each built on
two neighbouring play styles from a ring of six; jobs work like tribes.

## Licence and credits

The code is under the [MIT licence](LICENSE). Fonts and third-party packages keep their own licences.

- Fonts: Outfit, Marcellus SC, Nunito, Lilita One (SIL Open Font License), DejaVu Sans; licences in
  `TCGClient/Assets/Fonts/`.
- Unity packages: NetMQ (via NuGetForUnity), DOTween (free), TextMesh Pro.
- Card art was generated with Gemini, from a written scene per card (`TCGClient/Tools/card_art/`).
- AI was used to help build this project, write its docs and generate the game's assets.
