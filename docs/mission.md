# Mission

What this project is for and how its parts fit together. This page changes only if the aim or
the method does. Measurements are in [results.md](results.md), open work in
[roadmap.md](roadmap.md), and the design in [technical-plan.md](technical-plan.md).

> Generate cards → self-play on random decks prices the average card → but players build decks,
> so synergies escape average pricing → MAP-Elites finds strong decks in each class's play styles
> → strong decks meet strong decks, so take the equilibrium of their matchup table → reprice from
> the equilibrium and search for decks that beat it, in a loop → the model, not a scripted player,
> plays and searches, because balance depends on skill → a GNN surrogate makes that affordable.

## The aim

Create an **interesting** and **well-balanced** trading card game from scratch. Procedural
generation creates every card, and an ML agent trained through self-play judges them: it checks
that the game is balanced and that several different play styles are viable.

- **Interesting** is measured: many decks and classes are viable at the top (the equilibrium below
  spreads over them), and much of the card pool sees play.
- **No LLMs write card abilities.** They would produce cards derived from existing games, and
  wouldn't give us tooling for designing an original one. Abilities come from a hand-written
  grammar, so every card is new and the generator can be extended deliberately.

## 1. Average-case balance: self-play on random decks

A complete set is generated, random decks are dealt from it, and the agent learns the game by
playing itself. What it learns tells us what cards are worth (how often a card's presence wins
games, by effect group), and about the game's dynamics: how much luck matters, how strong going
first is.

The agent is a graph neural network (GNN). The game state is a graph: cards, heroes and players
are nodes, and each card's ability is its own small graph, compiled from the grammar's tree: its
steps (choosing a target, an effect, a condition, an optional "you may") are nodes, linked in the
order they run and to the cards on the board each step could affect. The agent reads
what a card *is* through those graphs, never a card ID. That is what lets one agent play any
generated set, including cards it has never seen: a new ability is a new combination of familiar
parts. After a set is repriced, a short fine-tune is enough.

## 2. Worst-case balance: players build decks

Random decks aren't enough. Deckbuilding is a huge part of a TCG: players choose cards that work
together, so those cards appear together far more often than in random decks. Pricing from
random decks under-prices synergy. Strong decks have to be found before cards can be priced
accurately, or before we draw conclusions about play styles.

## 3. Strong and diverse decks: MAP-Elites

MAP-Elites is a quality-diversity algorithm: it looks for the best solution of every kind, not
one best solution. Here a deck's kind is its play style, measured in play (how much damage goes
to the hero rather than units, how much of it comes from Guard units, and so on).

The styles are designed first. Six play styles sit on a ring, and each class takes two
neighbouring ones. Cards can't be mixed across classes (only with neutral cards), so a class's
cards push its decks towards its styles. MAP-Elites then checks whether those styles are actually
viable: does each class have strong decks in its own part of the ring?

Elite decks beat random decks by a wide margin. They're also what the agent should eventually
train on, so that it learns to play synergies, not just average cards.

## 4. Strong decks meet strong decks: the equilibrium

At the top, strong decks play other strong decks, not random ones. So the top elites of each class
play each other, giving a matchup table, and we solve for its **Nash equilibrium**: a mix of decks
in which no one can do better by switching to another deck. It models where a real metagame
ends up once every player has optimised their deck. We use a smoothed version, so near-equal
decks share the weight instead of one taking it all.

The equilibrium is also how "interesting" is measured: how many decks and classes it
effectively uses, and how much of the card pool appears in it.

## 5. Balancing: prices from the equilibrium, in a loop

The equilibrium sets the prices. Effect groups whose cards are in the winning mix get dearer, and
groups that never make it get cheaper; the set is repriced in place. Then, for each class, a
search looks for a new deck that beats the current mix (a best response). The new decks join the
table, and the loop repeats. Deck search and pricing are one loop, not two stages.

Group prices balance classes and effects. A single deck that stays too strong needs fixes to its
own cards, since a group price can't single out one deck without changing every card in its
groups.

## 6. The player matters

Balance depends on how well the game is played. A strong player gets more out of some cards
(removal and card draw, for example) than a simple scripted one, so prices that balance the game
for a scripted player can leave a deck dominant for a skilled one. The model, not a scripted
player, has to play the tables and run the searches, and where the two disagree the prices follow
the model.

## 7. Making it affordable: the deck surrogate

The model plays far slower than a scripted player, so every game counts. A deck surrogate, a GNN
over the cards of a deck or a matchup, predicts how a deck will do without playing it. It
**screens** candidates: before each batch of real games it tries thousands of decks and passes on
the most promising. Only real games decide which decks count, so a deck that fools the surrogate
costs one evaluation and no more. It reads cards as graphs, the same way the agent does, so it
also handles cards it has never seen, and it keeps learning from the real games as the search runs.
