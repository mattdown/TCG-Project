"""Game session behind the ZeroMQ server: turns JSON requests into engine calls.

Every request is a JSON object with a "type"; every response has "status" ("ok" or
"error") and, where relevant, "state": the game as the human player sees it.

  {"type": "card_set"}                         → all card definitions
  {"type": "deck_options"}                     → the decks the human can choose: random cards, or a class's
                                                 random or best deck (best: needs a MAP-Elites archive)
  {"type": "new_game", "human_seat": 0,        → starts a game on random decks
   "opponent": "neural"|"heuristic"|"random",   (neural: the network with search within a turn)
   "seed": 123,
   "deck": {"mode": "random"}                  → optional: the human's deck, random cards from the whole set,
     or {"mode": "class", "aspect": "aspect_3", "pick": "random"|"best"}   or a class's (see _deck)
   "opponent_deck": {"mode": "class", "pick": "best"}  → optional: the AI's deck, a choice like "deck" (no aspect:
                                                 a random class); without it, a random class deck
   "scenario": {...}}                          → optional: skip the mulligan and set up chosen cards (see _set_up)
  {"type": "state"}                            → current state
  {"type": "act", "action_index": 3}           → applies the human's choice from state.legal_actions
  {"type": "ai_move"}                          → the AI makes one decision (call in a loop to animate)
  {"type": "ai_turn"}                          → the AI decides until it's the human's turn or the game ends
  {"type": "graph"}                            → the state graph the GNN reads, from the human's side (graph_view.py)
  {"type": "graph_node", "node": 12}           → one node of it: input features, stages and each layer's messages
  {"type": "graph_layer", "node": 12, "layer": 2} → one layer for that node, step by step (needs a GNN model)

The state never includes the AI's hand or either deck's contents; new_game returns the human's
own deck list.
"""
import json
import random
from pathlib import Path

from src.agents.base import Agent
from src.agents.heuristic_agent import HeuristicAgent
from src.agents.neural_agent import NeuralAgent
from src.agents.random_agent import RandomAgent
from src.agents.search_agent import SearchAgent
from src.cards.abilities import Renderer, render
from src.cards.art import art_key
from src.cards.schema import Card, CardSet
from src.cards.tokens import tokens_of
from src.deck_search.metagame import best_decks
from src.game.actions import Action, ActionType
from src.game.decks import deck_class, has_classes, random_deck
from src.game.engine import Game, Move, StepResult, describe_action
from src.game.state import Phase, Zone
from src.game.terms import (ASPECT_DESCRIPTIONS, ASPECT_NAMES, ASPECTS, KEYWORD_NAMES, KEYWORD_RULES, KEYWORDS,
                            NEUTRAL, NEUTRAL_DESCRIPTION, NEUTRAL_NAME, STYLE_NAMES)
from src.model.registry import load_model
from src.server.graph_view import graph_view, layer_view, node_view

# Zones whose cards both players see. A card burned from a full hand goes to the discard pile face up.
PUBLIC_ZONES = (Zone.PLAY, Zone.DISCARD)


class GameSession:
    def __init__(self, card_set: CardSet, model_path=None, search: bool = True, elites: Path | None = None,
                 metagame: Path | None = None):
        """With `search` the neural opponent searches its turn (SearchAgent); without, it plays the raw policy.
        `elites` (a MAP-Elites archive of this set) offers each class's best deck: the one the smoothed
        equilibrium of `metagame` (a scripts.metagame table of that archive) plays most, or else its
        fittest elite. It can also be a price loop's final.json: each class's deck its mix plays most."""
        self.card_set = card_set
        self.model_path = model_path
        self.search = search
        self.best = self._load_best(elites, metagame) if elites is not None else {}
        self.game: Game | None = None
        self.human_seat = 0
        self.deck_kinds = ["class", "class"]  # each seat's deck: "best", "class" (random) or "mixed" (_deck_kind)
        self.ai: Agent | None = None
        self._net = None  # the network the graph overlay runs, loaded on first use

    def handle(self, request: dict) -> dict:
        handler = {
            "card_set": self._card_set,
            "deck_options": self._deck_options,
            "new_game": self._new_game,
            "state": self._state,
            "act": self._act,
            "ai_move": self._ai_move,
            "ai_turn": self._ai_turn,
            "graph": self._graph,
            "graph_node": self._graph_node,
            "graph_layer": self._graph_layer,
        }.get(request.get("type"))
        if handler is None:
            return {"status": "error", "msg": f"unknown request type {request.get('type')!r}"}
        if handler not in (self._card_set, self._deck_options, self._new_game) and self.game is None:
            return {"status": "error", "msg": "no game in progress: send new_game first"}
        try:
            return handler(request)
        except ValueError as e:
            return {"status": "error", "msg": str(e)}

    # --- handlers

    def _card_set(self, _):
        cards = [{**c.to_dict(), "ability_text": [render(a, c.type) for a in c.abilities],
                  "art": art_key(c.name, c.subtitle, c.aspects)} for c in self.card_set.cards]
        # Tokens the cards can summon, so the client can show them like any card.
        tokens = {t.id: t for c in self.card_set.cards for t in tokens_of(c)}
        cards += [{**t.to_dict(), "ability_text": [], "token": True, "art": art_key(t.name, t.subtitle, t.aspects)}
                  for t in tokens.values()]
        keywords = {k: {"name": KEYWORD_NAMES[k], "numbered": KEYWORDS[k], "rule": KEYWORD_RULES[k]} for k in KEYWORDS}
        aspects = {a: {"name": ASPECT_NAMES[a], "description": ASPECT_DESCRIPTIONS[a]} for a in ASPECTS}
        aspects[NEUTRAL] = {"name": NEUTRAL_NAME, "description": NEUTRAL_DESCRIPTION}
        return {"status": "ok", "name": self.card_set.name, "cards": cards, "keywords": keywords, "aspects": aspects}

    def _deck_options(self, _):
        classes = self.card_set.notes.get("classes", {}) if has_classes(self.card_set) else {}
        return {"status": "ok", "random": True,
                "classes": [{"aspect": a, "name": ASPECT_NAMES[a], "styles": [STYLE_NAMES[s] for s in classes[a]],
                             "best": a in self.best} for a in ASPECTS if a in classes]}

    def _new_game(self, request):
        seed = request.get("seed")
        rng = random.Random(seed)
        self.human_seat = int(request.get("human_seat", 0))
        self.ai = self._make_agent(request.get("opponent", "neural"), rng.randrange(2**31))
        scenario = request.get("scenario")
        # Seat order, so a game without deck choices deals what it always did.
        choices = {self.human_seat: request.get("deck"), 1 - self.human_seat: request.get("opponent_deck")}
        decks = [self._deck(choices[seat], rng) for seat in (0, 1)]
        self.deck_kinds = [self._deck_kind(choices[seat]) for seat in (0, 1)]
        self.game = Game(*decks, seed=rng.randrange(2**31), first_player=self.human_seat if scenario else None)
        if scenario:
            self._set_up(scenario)
        return {"status": "ok", "opponent": self.ai.name, "deck": sorted(c.id for c in decks[self.human_seat]),
                "state": self.view()}

    def _deck(self, choice: dict | None, rng: random.Random) -> list[Card]:
        """A deck from a deck choice: None for the default (a random class deck on a set with
        classes, random cards otherwise), {"mode": "random"} for random cards from the whole set,
        {"mode": "class", "aspect": ..., "pick": "random"|"best"} for a class's random or best deck
        (without an aspect, a random class: one with a best deck for "best")."""
        if choice is None:
            return random_deck(self.card_set, rng)
        if not isinstance(choice, dict):
            raise ValueError("deck must be an object with a mode")
        mode = choice.get("mode")
        if mode == "random":
            return random_deck(self.card_set, rng, one_aspect=False)
        if mode != "class":
            raise ValueError(f"unknown deck mode {mode!r}: random or class")
        if not has_classes(self.card_set):
            raise ValueError(f"the card set {self.card_set.name} has no classes")
        aspect, pick = choice.get("aspect"), choice.get("pick", "random")
        if aspect is None:
            if pick == "best" and not self.best:
                raise ValueError("no best decks: start the server with --elites")
            aspect = rng.choice(sorted(self.best) if pick == "best" else ASPECTS)
        if aspect not in ASPECTS:
            raise ValueError(f"unknown class {aspect!r}")
        if pick == "random":
            return random_deck(self.card_set, rng, aspect=aspect)
        if pick != "best":
            raise ValueError(f"unknown deck pick {pick!r}: random or best")
        if aspect not in self.best:
            raise ValueError(f"no best deck for {ASPECT_NAMES[aspect]}: start the server with --elites")
        return [self.card_set[i] for i in self.best[aspect]]

    def _deck_kind(self, choice: dict | None) -> str:
        """What kind of deck a choice deals, for the client's label: a class's best deck, a random
        class deck, or random cards from the whole set ("mixed", whose aspect is only its commonest)."""
        if choice is None:
            return "class" if has_classes(self.card_set) else "mixed"
        if choice.get("mode") == "random":
            return "mixed"
        return "best" if choice.get("pick") == "best" else "class"

    def _load_best(self, elites: Path, metagame: Path | None) -> dict[str, list[str]]:
        """Each class's best deck from a MAP-Elites archive (and its metagame table, if given)."""
        if not elites.exists():
            raise ValueError(f"no MAP-Elites archive at {elites}")
        archive = json.loads(elites.read_text())
        if "mix" in archive:  # a price loop's final.json: its table's decks and their mix
            best = self._loop_best(archive)
            ids = {c.id for c in self.card_set.cards}
            if any(i not in ids for deck in best.values() for i in deck):
                raise ValueError(f"{elites} has decks of {archive.get('cards')}, not of the card set {self.card_set.name}")
            return best
        saved = None
        if metagame is not None:
            saved = json.loads(metagame.read_text())
            if Path(saved["archive"]).stem != elites.stem:
                raise ValueError(f"{metagame} is the metagame of {saved['archive']}, not {elites}")
        best = best_decks(archive, saved)
        ids = {c.id for c in self.card_set.cards}
        if any(i not in ids for deck in best.values() for i in deck):
            raise ValueError(f"{elites} has decks of {archive.get('cards')}, not of the card set {self.card_set.name}")
        return best

    def _loop_best(self, final: dict) -> dict[str, list[str]]:
        """Each class's deck that a price loop's final mix plays most."""
        best: dict[str, tuple[float, list[str]]] = {}
        by_id = {c.id: c for c in self.card_set.cards}
        for weight, deck in zip(final["mix"], final["decks"]):
            aspect = deck_class([by_id[i] for i in deck]) if all(i in by_id for i in deck) else None
            if aspect and (aspect not in best or weight > best[aspect][0]):
                best[aspect] = (float(weight), list(deck))
        return {a: deck for a, (_, deck) in sorted(best.items())}

    def _set_up(self, scenario: dict):
        """Starts the human's first turn with chosen cards, for checking single cards by hand.

            {"hand": ["C1-004"], "play": ["C1-007", {"id": "C1-010", "attacked": true, "damage": 1}],
             "opponent_play": ["C1-002"], "opponent_hand": [], "mana": 5, "opponent_mana": 0,
             "health": 30, "opponent_health": 12}

        Both mulligans are skipped. Units placed in play can attack straight away. `mana` sets
        the mana crystals, all full.
        """
        g = self.game
        while g.state.phase == Phase.MULLIGAN:
            g.step(Action(ActionType.KEEP_HAND))
        for key, zone, player in (("hand", Zone.HAND, self.human_seat), ("play", Zone.PLAY, self.human_seat),
                                  ("opponent_hand", Zone.HAND, 1 - self.human_seat),
                                  ("opponent_play", Zone.PLAY, 1 - self.human_seat)):
            for entry in scenario.get(key, []):
                entry = {"id": entry} if isinstance(entry, str) else entry
                try:
                    card = self.card_set[entry["id"]]
                except KeyError:
                    raise ValueError(f"unknown card id {entry['id']!r} in scenario")
                uid = g.add_card(player, card, zone, attacked=entry.get("attacked", False))
                g.card(uid).damage = entry.get("damage", 0)
        for prefix, player in (("", self.human_seat), ("opponent_", 1 - self.human_seat)):
            ps = g.state.players[player]
            if prefix + "mana" in scenario:
                ps.crystals = ps.mana = min(int(scenario[prefix + "mana"]), g.config.max_mana)
            ps.health = int(scenario.get(prefix + "health", ps.health))

    def _state(self, _):
        return {"status": "ok", "state": self.view()}

    def _act(self, request):
        if self.game.state.decision_player != self.human_seat or self.game.is_over:
            raise ValueError("it is not the human player's decision")
        actions = self.game.legal_actions()
        index = int(request["action_index"])
        if not 0 <= index < len(actions):
            raise ValueError(f"action_index {index} out of range (0..{len(actions) - 1})")
        record = self._apply(actions[index])
        return {"status": "ok", "action": record, "state": self.view()}

    def _ai_move(self, _):
        if self.game.state.decision_player == self.human_seat or self.game.is_over:
            raise ValueError("it is not the AI's decision")
        record = self._apply(self.ai.choose(self.game))
        return {"status": "ok", "action": record, "state": self.view()}

    def _ai_turn(self, _):
        records = []
        while not self.game.is_over and self.game.state.decision_player != self.human_seat:
            records.append(self._apply(self.ai.choose(self.game)))
        return {"status": "ok", "actions": records, "state": self.view()}

    def _graph(self, _):
        return {"status": "ok", "graph": graph_view(self.game, self.human_seat, self._graph_net())}

    def _graph_node(self, request):
        return {"status": "ok", "node": node_view(self.game, self.human_seat, int(request.get("node", -1)), self._graph_net())}

    def _graph_layer(self, request):
        return {"status": "ok", "layer": layer_view(self.game, self.human_seat, int(request.get("node", -1)),
                                                    int(request.get("layer", 0)), self._graph_net())}

    # --- helpers

    def _graph_net(self):
        """The AI's network if it has one, else the saved model; None without either."""
        if isinstance(self.ai, (NeuralAgent, SearchAgent)):
            return self.ai.net
        if self._net is None and self.model_path is not None and self.model_path.exists():
            self._net = load_model(self.model_path)
        return self._net

    def _make_agent(self, name: str, seed: int) -> Agent:
        if name == "neural":
            if self.model_path is None or not self.model_path.exists():
                raise ValueError("no trained model found: train one or choose another opponent")
            if self.search:
                return SearchAgent.from_checkpoint(self.model_path, self.card_set, seed=seed)
            return NeuralAgent.from_checkpoint(self.model_path)
        if name == "heuristic":
            return HeuristicAgent()
        if name == "random":
            return RandomAgent()
        raise ValueError(f"unknown opponent {name!r}")

    def _apply(self, action: Action) -> dict:
        record = {**action.to_dict(), "player": self.game.state.decision_player,
                  "text": describe_action(self.game, action)}
        result = self.game.step(action, record=True)
        record["result"] = self._result_view(result)
        record["result"]["stages"] = [self._result_view(stage) for stage in result.stages()]
        return record

    def view(self) -> dict:
        """The game as the human player sees it."""
        g, s = self.game, self.game.state
        human_decides = s.decision_player == self.human_seat and not g.is_over
        main_decision = human_decides and s.phase == Phase.MAIN and not s.pending

        def card_view(uid):
            c = g.card(uid)
            view = {"uid": uid, "card_id": c.card.id, "attacked": c.attacked, "fresh": c.fresh, "damage": c.damage,
                    "cost": g.play_cost(uid) if c.zone == Zone.HAND else c.card.cost}
            if (main_decision and c.zone == Zone.HAND and g.play_cost(uid) <= s.players[c.owner].mana
                    and g.unusable(uid)):
                # Affordable, but it would have nothing to choose, so it can't be played: say why.
                view["unusable"] = f"{c.card.name} has nothing to target."
            if c.card.type == "unit":
                # Current values, with abilities' changes: the client shows them against the card's own.
                view.update({"power": g.stat(uid, "power"), "health": g.stat(uid, "health"),
                             "keywords": {k: (g.keyword(uid, k) if KEYWORDS[k] else True)
                                          for k in KEYWORDS if g.keyword(uid, k)},
                             "can_attack": g.can_attack(uid) and c.owner == s.active_player,
                             "frozen": g.frozen(uid), "hidden": c.zone == Zone.PLAY and g.hidden(uid)})
            return view

        players = []
        for p, ps in enumerate(s.players):
            players.append({
                "aspect": ps.aspect,
                "deck_kind": self.deck_kinds[p],
                "health": ps.health,
                "mana": ps.mana,
                "crystals": ps.crystals,
                "spare_spore": ps.spare_spore > 0,
                "fatigue": ps.fatigue,
                "deck_count": len(ps.deck),
                "hand_count": len(ps.hand),
                "hand": [card_view(u) for u in ps.hand] if p == self.human_seat else None,
                "play": [card_view(u) for u in ps.play],
                "discard": [card_view(u) for u in ps.discard],
                "mulligan_marked": ps.mulligan_marked if p == self.human_seat else None,
            })
        legal = g.legal_actions() if human_decides else []
        return {
            "turn": s.turn,
            "phase": s.phase.name.lower(),
            "active_player": s.active_player,
            "decision_player": s.decision_player,
            "human_seat": self.human_seat,
            "game_over": s.phase == Phase.GAME_OVER,
            "winner": s.winner,
            "players": players,
            "hero_health": g.config.hero_health,
            "max_mana": g.config.max_mana,
            "pending": self._pending_view(),
            "legal_actions": [{"index": i, **a.to_dict(), "text": describe_action(g, a), "preview": self._preview(a)}
                              for i, a in enumerate(legal)],
        }

    def _pending_view(self) -> dict | None:
        """The ability waiting for a decision, if any: whose it is, what kind of choice, its text."""
        decision = self.game.pending_decision()
        if decision is None:
            return None
        frame, node = decision
        card = self.game.card(frame.source).card
        view = {"source": frame.source, "card_id": card.id, "kind": node.kind,
                "chooser": self.game.state.decision_player, "ability_text": render(card.abilities[frame.ability], card.type)}
        if node.kind == "choose_one":
            # Every option, so the client can grey out the ones with nothing to choose.
            usable = self.game.usable_options()
            view["options"] = [{"option": i, "text": Renderer(card.type).steps(o), "usable": i in usable}
                               for i, o in enumerate(node.data["options"])]
        return view

    def _preview(self, action: Action) -> dict | None:
        """What a play or an attack would do: the action tried on a copy of the game, up to the
        first choice an ability asks for or makes at random.

        The client shows these while dragging ("−3 to the hero", "Defeated") without knowing any rules.
        Only moves of cards that were in play are kept, so a preview never reveals a card an
        ability would draw or discard at random.
        """
        if action.type not in (ActionType.PLAY, ActionType.ATTACK, ActionType.ATTACK_HERO):
            return None
        trial = self.game.clone(preview=True)
        result = trial.step(action, validate=False, record=True)
        result.moves = [m for m in result.moves if m.source == Zone.PLAY or m.uid == action.card]
        return self._result_view(result, trial)

    def _result_view(self, r: StepResult, game: Game | None = None) -> dict:
        """A step result as the human may see it: hidden moves keep only who and where."""
        return {
            "damage": [{"uid": uid, "amount": n} for uid, n in r.damage.items()],
            "defeated": r.defeated,
            "hero_damage": [{"player": p, "amount": n} for p, n in r.hero_damage.items()],
            "hero_healed": [{"player": p, "amount": n} for p, n in r.hero_healed.items()],
            "mana_spent": [{"player": p, "amount": n} for p, n in r.mana_spent.items()],
            "crystals": [{"player": p, "amount": n} for p, n in r.crystals.items()],
            "attacked": r.attacked,
            "moves": [self._move_view(m) for m in r.moves],
            "summoned": [{"uid": uid, "player": (game or self.game).card(uid).owner,
                          "card_id": (game or self.game).card(uid).card.id} for uid in r.summoned],
            "abilities": r.abilities,
            "healed": [{"uid": uid, "amount": n} for uid, n in r.healed.items()],
            "effects": [{"uid": e.uid, "kind": e.kind, "stat": e.stat, "keyword": e.keyword, "value": e.value,
                         "this_turn": e.expires_turn == self.game.state.turn,
                         "lasts": self._lasts(e)} for e in r.effects],
        }

    def _lasts(self, e) -> str:
        """How long a lasting effect lasts, for the client's label."""
        if e.kind == "freeze":
            return "until_its_next_turn"
        if e.expires_turn is None:
            return "while_in_play" if e.source is not None else "permanent"
        return "this_turn" if e.expires_turn == self.game.state.turn else "until_your_next_turn"

    def _move_view(self, m: Move) -> dict:
        public = m.owner == self.human_seat or m.dest in PUBLIC_ZONES or m.source in PUBLIC_ZONES
        return {"uid": m.uid if public else None,
                "card_id": self.game.card(m.uid).card.id if public else None,
                "player": m.owner, "from": m.source.name.lower(), "to": m.dest.name.lower()}
