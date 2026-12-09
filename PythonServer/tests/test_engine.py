import copy
import random
from dataclasses import replace

import pytest

from src.cards.generate import generate_card_set
from src.cards.vanilla import generate_vanilla_set
from src.game.actions import Action, ActionType
from src.game.decks import random_deck
from src.game.engine import Game, GameConfig, Move, deck_aspect
from src.game.state import Phase, Zone
from tests.helpers import action, fixture_set, give_mana, put_in_hand, put_in_play, started_game, unit, filler_deck

END = Action(ActionType.END_TURN)


def test_new_game_deals_three_and_six_and_starts_with_mulligan():
    game = Game(filler_deck(), filler_deck(), seed=0, first_player=1)
    assert game.state.phase == Phase.MULLIGAN
    assert game.state.decision_player == 1
    assert [len(p.hand) for p in game.state.players] == [6, 3]
    assert [len(p.deck) for p in game.state.players] == [24, 27]
    assert [p.spare_spore for p in game.state.players] == [1, 0]
    assert [p.health for p in game.state.players] == [30, 30]


def test_mulligan_replaces_marked_cards_without_redrawing_them():
    game = Game(filler_deck(), filler_deck(), seed=0, first_player=0)
    marked = game.state.players[0].hand[:2]
    for uid in marked:
        game.step(Action(ActionType.MULLIGAN, uid))
    assert Action(ActionType.MULLIGAN, marked[0]) not in game.legal_actions()
    game.step(Action(ActionType.KEEP_HAND))
    hand = game.state.players[0].hand
    assert len(hand) == 3 and not set(marked) & set(hand)
    assert game.state.decision_player == 1  # now the second player's mulligan
    game.step(Action(ActionType.KEEP_HAND))
    assert game.state.phase == Phase.MAIN and game.state.turn == 1 and game.state.active_player == 0


def test_every_turn_draws_and_adds_a_mana_crystal():
    game = started_game()
    assert len(game.state.players[0].hand) == 4  # 3 + the first turn's draw
    assert (game.state.players[0].crystals, game.mana(0)) == (1, 1)
    game.step(END)
    assert len(game.state.players[1].hand) == 7  # 6 + the draw
    assert (game.state.players[1].crystals, game.mana(1)) == (1, 1)
    game.step(END)
    assert (game.state.players[0].crystals, game.mana(0)) == (2, 2)


def test_mana_caps_at_ten_and_refills():
    game = started_game()
    give_mana(game, 0, 10)
    game.state.players[0].mana = 3
    game.step(END)
    game.step(END)
    assert (game.state.players[0].crystals, game.mana(0)) == (10, 10)


def test_play_costs_mana_and_unit_is_fresh():
    game = started_game()
    uid = put_in_hand(game, 0, unit(cost=3, name="Three"))
    give_mana(game, 0, 2)
    assert Action(ActionType.PLAY, uid) not in game.legal_actions()
    give_mana(game, 0, 3)
    game.step(Action(ActionType.PLAY, uid))
    assert game.card(uid).zone == Zone.PLAY and game.card(uid).fresh
    assert game.mana(0) == 0
    assert not any(a.card == uid and a.type in (ActionType.ATTACK, ActionType.ATTACK_HERO)
                   for a in game.legal_actions())


def test_board_holds_seven_units():
    game = started_game()
    for _ in range(7):
        put_in_play(game, 0, unit())
    uid = put_in_hand(game, 0, unit(cost=0, name="Zero"))
    assert Action(ActionType.PLAY, uid) not in game.legal_actions()


def test_spare_spore_gives_one_mana_once():
    game = started_game()
    game.step(END)
    assert Action(ActionType.SPARE_SPORE) in game.legal_actions()
    game.step(Action(ActionType.SPARE_SPORE))
    assert game.mana(1) == 2 and not game.state.players[1].spare_spore
    assert Action(ActionType.SPARE_SPORE) not in game.legal_actions()


def test_units_can_attack_again_at_start_of_owners_turn():
    game = started_game()
    uid = put_in_play(game, 0, unit(), attacked=True, fresh=True)
    game.step(END)
    assert game.card(uid).attacked  # still the opponent's turn
    game.step(END)
    assert not game.card(uid).attacked and not game.card(uid).fresh
    assert Action(ActionType.ATTACK_HERO, uid) in game.legal_actions()


def test_attack_any_enemy_unit_or_the_hero():
    game = started_game()
    attacker = put_in_play(game, 0, unit(power=2, health=3))
    ready = put_in_play(game, 1, unit())
    attacked = put_in_play(game, 1, unit(), attacked=True)
    attacks = {(a.type, a.target) for a in game.legal_actions() if a.card == attacker}
    assert attacks == {(ActionType.ATTACK, ready), (ActionType.ATTACK, attacked), (ActionType.ATTACK_HERO, None)}


def test_guard_must_be_attacked_first():
    game = started_game()
    attacker = put_in_play(game, 0, unit(power=2, health=3))
    put_in_play(game, 1, unit())
    guard = put_in_play(game, 1, unit(guard=1))
    attacks = [(a.type, a.target) for a in game.legal_actions() if a.card == attacker]
    assert attacks == [(ActionType.ATTACK, guard)]


def test_elusive_hides_until_it_attacks():
    game = started_game()
    attacker = put_in_play(game, 0, unit(power=2, health=3))
    sneaky = put_in_play(game, 1, unit(power=1, health=3, elusive=1))
    assert not any(a.target == sneaky for a in game.legal_actions())
    game.step(END)
    game.step(Action(ActionType.ATTACK, sneaky, attacker))
    game.step(END)
    assert Action(ActionType.ATTACK, attacker, sneaky) in game.legal_actions()


def test_guard_overrides_elusive():
    game = started_game()
    attacker = put_in_play(game, 0, unit(power=2, health=3))
    guard = put_in_play(game, 1, unit(guard=1, elusive=1))
    put_in_play(game, 1, unit())
    attacks = [a for a in game.legal_actions() if a.card == attacker]
    assert attacks == [Action(ActionType.ATTACK, attacker, guard)] and not game.hidden(guard)
    freeze = put_in_hand(game, 0, action({"choose": {"count": 1, "filter": {"owner": "opponent"}}, "as": "it"},
                                         {"effect": "freeze", "target": {"ref": "it"}}))
    give_mana(game, 0, 1)
    game.step(Action(ActionType.PLAY, freeze))
    assert guard in {a.target for a in game.legal_actions() if a.type == ActionType.CHOOSE_TARGET}


def test_attack_deals_damage_both_ways_and_defeats():
    game = started_game()
    attacker = put_in_play(game, 0, unit(power=3, health=4))
    defender = put_in_play(game, 1, unit(power=2, health=3))
    game.step(Action(ActionType.ATTACK, attacker, defender))
    assert game.card(attacker).damage == 2 and game.card(attacker).attacked
    assert game.card(defender).zone == Zone.DISCARD and game.card(defender).damage == 0
    assert defender in game.state.players[1].discard


def test_attacking_the_hero_and_winning():
    game = started_game()
    attacker = put_in_play(game, 0, unit(power=4, health=1, duelist=1))
    game.step(Action(ActionType.ATTACK_HERO, attacker))
    assert game.state.players[1].health == 25 and game.card(attacker).damage == 0
    game.state.players[1].health = 3
    game.card(attacker).attacked = False
    game.step(Action(ActionType.ATTACK_HERO, attacker))
    assert game.is_over and game.state.winner == 0 and game.legal_actions() == []
    assert game.state.players[1].health == 0  # overkill doesn't take it below 0


def test_charge_attacks_the_turn_its_played_and_zero_power_cant_attack():
    game = started_game()
    rusher = put_in_play(game, 0, unit(power=2, charge=1), fresh=True)
    wall = put_in_play(game, 0, unit(power=0, health=5))
    assert Action(ActionType.ATTACK_HERO, rusher) in game.legal_actions()
    assert not any(a.card == wall for a in game.legal_actions())


def test_damage_persists_between_turns():
    game = started_game()
    attacker = put_in_play(game, 0, unit(power=1, health=5))
    defender = put_in_play(game, 1, unit(power=1, health=5))
    game.step(Action(ActionType.ATTACK, attacker, defender))
    game.step(END)
    game.step(END)
    assert game.card(attacker).damage == 1 and game.card(defender).damage == 1


def test_empty_deck_deals_growing_damage():
    game = started_game()
    game.state.players[1].deck.clear()
    game.step(END)
    assert game.state.players[1].health == 29
    game.step(END)
    game.step(END)
    assert game.state.players[1].health == 27


def test_full_hand_burns_the_drawn_card():
    game = started_game()
    while len(game.state.players[1].hand) < 10:
        put_in_hand(game, 1, unit())
    top = game.state.players[1].deck[-1]
    game.step(END)
    assert game.card(top).zone == Zone.DISCARD and len(game.state.players[1].hand) == 10


def test_turn_cap_is_a_draw():
    game = started_game(config=GameConfig(max_turns=3))
    for _ in range(3):
        game.step(END)
    assert game.is_over and game.state.winner is None


def test_illegal_action_raises():
    game = started_game()
    with pytest.raises(ValueError):
        game.step(Action(ActionType.ATTACK_HERO, 0))


def test_clone_is_independent_and_shares_card_definitions():
    game = started_game()
    copy = game.clone()
    copy.step(END)
    assert game.state.turn == 1 and copy.state.turn == 2
    assert copy.state.cards[0].card is game.state.cards[0].card


@pytest.fixture(scope="module")
def ability_set():
    return generate_card_set(120, seed=4)


@pytest.mark.parametrize("seed", range(6))
def test_clone_matches_deepcopy_and_plays_on_identically(ability_set, seed):
    """The hand-written clone must copy everything a step can change: checked against deepcopy at
    every decision of random games with abilities, then by playing both copies on."""
    rng = random.Random(seed)
    game = Game(random_deck(ability_set, rng), random_deck(ability_set, rng), seed=seed)
    while not game.is_over:
        actions = game.legal_actions()
        fast, slow = game.clone(), copy.deepcopy(game)
        assert fast.state == slow.state and fast.rng.getstate() == game.rng.getstate()
        if rng.random() < 0.2:  # play a few moves on both: same results, and the original untouched
            before = copy.deepcopy(game.state)
            move_rng = random.Random(seed)
            for g in (fast, slow):
                for _ in range(5):
                    if g.is_over:
                        break
                    g.step(move_rng.choice(g.legal_actions()))
                move_rng = random.Random(seed)
            assert fast.state == slow.state and game.state == before
        game.step(rng.choice(actions))


@pytest.mark.parametrize("seed", range(20))
def test_random_games_finish_and_conserve_cards(seed):
    card_set = generate_vanilla_set()
    rng = random.Random(seed)
    game = Game(random_deck(card_set, rng), random_deck(card_set, rng), seed=seed)
    while not game.is_over:
        actions = game.legal_actions()
        assert actions
        game.step(rng.choice(actions))
        for p, ps in enumerate(game.state.players):
            zones = ps.deck + ps.hand + ps.play + ps.discard
            assert len(zones) == 30 and all(game.card(u).owner == p for u in zones)
            assert all(game.card(u).zone == Zone.PLAY for u in ps.play)
            assert len(ps.play) <= 7 and len(ps.hand) <= 10
    assert game.state.winner in (0, 1, None)


# --- step results (what the client animates and previews)

def test_step_records_nothing_unless_asked():
    game = started_game()
    assert game.step(END) is None


def test_attack_result_has_damage_defeat_and_moves():
    game = started_game()
    attacker = put_in_play(game, 0, unit(power=3, health=4))
    defender = put_in_play(game, 1, unit(power=2, health=3))
    result = game.step(Action(ActionType.ATTACK, attacker, defender), record=True)
    assert result.damage == {attacker: 2, defender: 3}
    assert result.defeated == [defender] and result.attacked == [attacker]
    assert result.moves == [Move(defender, 1, Zone.PLAY, Zone.DISCARD)]


def test_attack_result_records_what_armor_prevented():
    game = started_game()
    attacker = put_in_play(game, 0, unit(power=3, health=5, armor=1))
    defender = put_in_play(game, 1, unit(power=2, health=6, armor=5))
    result = game.step(Action(ActionType.ATTACK, attacker, defender), record=True)
    assert result.damage == {attacker: 1}
    assert result.prevented == {attacker: 1, defender: 3}  # never more than the blow


def test_play_and_hero_attack_results():
    game = started_game()
    card = put_in_hand(game, 0, unit(cost=2))
    attacker = put_in_play(game, 0, unit(power=3))
    give_mana(game, 0, 3)
    played = game.step(Action(ActionType.PLAY, card), record=True)
    assert played.mana_spent == {0: 2} and played.moves == [Move(card, 0, Zone.HAND, Zone.PLAY)]
    hit = game.step(Action(ActionType.ATTACK_HERO, attacker), record=True)
    assert hit.hero_damage == {1: 3} and hit.attacked == [attacker]


def test_end_turn_result_has_the_draw():
    game = started_game()
    top = game.state.players[1].deck[-1]
    result = game.step(END, record=True)
    assert result.moves == [Move(top, 1, Zone.DECK, Zone.HAND)]


def test_keep_hand_result_has_mulligan_moves():
    game = Game(filler_deck(), filler_deck(), seed=0, first_player=0)
    marked = game.state.players[0].hand[0]
    game.step(Action(ActionType.MULLIGAN, marked))
    result = game.step(Action(ActionType.KEEP_HAND), record=True)
    assert result.moves[0] == Move(marked, 0, Zone.HAND, Zone.DECK)
    assert result.moves[1].source == Zone.DECK and result.moves[1].dest == Zone.HAND


def test_recorded_step_matches_unrecorded_step():
    game = started_game()
    attacker = put_in_play(game, 0, unit(power=2, health=2))
    defender = put_in_play(game, 1, unit(power=2, health=2))
    plain = game.clone()
    game.step(Action(ActionType.ATTACK, attacker, defender), record=True)
    plain.step(Action(ActionType.ATTACK, attacker, defender))
    assert game.state == plain.state


def test_results_record_lasting_effects():
    cards = {c.id: c for c in fixture_set().cards}
    game = started_game()
    chef = put_in_play(game, 0, cards["WARMUP"])  # "At the start of your turn, this unit gets +1 power this turn."
    game.step(END)
    result = game.step(END, record=True)
    assert [(e.uid, e.kind, e.stat, e.value) for e in result.effects] == [(chef, "stat", "power", 1)]
    assert game.stat(chef, "power") == cards["WARMUP"].power + 1


def test_hero_takes_the_decks_aspect():
    glow = replace(unit(name="Glow"), aspects=("aspect_5",))
    neutral = replace(unit(name="Neutral"), aspects=())
    assert deck_aspect([glow] * 10 + [neutral] * 20) == "aspect_5"
    assert deck_aspect([neutral] * 30) is None
    game = Game([glow] * 10 + [neutral] * 20, filler_deck(), seed=0, first_player=0)
    assert [p.aspect for p in game.state.players] == ["aspect_5", "aspect_1"]


def test_buff_lasts_until_the_unit_leaves_play():
    game = started_game()
    a = put_in_play(game, 0, unit(power=1, health=1, name="A"))
    b = put_in_play(game, 0, unit(power=2, health=2, name="B"))
    feast = action({"effect": "buff", "power": 2, "health": 1, "target": {"all": {"owner": "you"}}}, name="Feast")
    uid = put_in_hand(game, 0, feast)
    give_mana(game, 0, 1)
    game.step(Action(ActionType.PLAY, uid))
    assert [(game.stat(u, "power"), game.stat(u, "health")) for u in (a, b)] == [(3, 2), (4, 3)]
    for _ in range(4):  # it doesn't wear off
        game.step(END)
    assert (game.stat(a, "power"), game.stat(a, "health")) == (3, 2)
    game._move(a, Zone.HAND)
    assert (game.stat(a, "power"), game.stat(a, "health")) == (1, 1)



SPROUT = {"name": "Sprout", "power": 1, "health": 2, "keywords": {"guard": 1}, "trait": "Baker"}


def test_summon_puts_fresh_tokens_into_play_up_to_a_full_board():
    game = started_game()
    for i in range(5):
        put_in_play(game, 0, unit(name=f"U{i}"))
    sprouts = action({"effect": "summon", "amount": 3, "target": "you", "token": SPROUT}, name="Sprouts")
    uid = put_in_hand(game, 0, sprouts)
    give_mana(game, 0, 1)
    result = game.step(Action(ActionType.PLAY, uid), record=True)
    tokens = game.state.players[0].play[5:]
    assert len(tokens) == 2 and result.summoned == tokens  # 7 units is a full board
    token = game.card(tokens[0])
    assert token.fresh and token.card.traits == ("Baker",) and game.keyword(tokens[0], "guard")
    assert (game.stat(tokens[0], "power"), game.stat(tokens[0], "health")) == (1, 2)


def test_a_token_returned_to_hand_is_gone():
    game = started_game()
    sprouts = action({"effect": "summon", "amount": 1, "target": "you", "token": SPROUT}, name="Sprouts")
    uid = put_in_hand(game, 0, sprouts)
    give_mana(game, 0, 1)
    game.step(Action(ActionType.PLAY, uid))
    token = game.state.players[0].play[-1]
    gust = action({"effect": "return_to_hand", "target": {"all": {"owner": "opponent"}}}, name="Gust")
    gust_uid = put_in_hand(game, 1, gust)
    game.step(END)
    give_mana(game, 1, 1)
    game.step(Action(ActionType.PLAY, gust_uid))
    assert game.card(token).zone == Zone.DISCARD and token not in game.state.players[0].hand


ENEMY_UNIT = {"choose": {"count": 1, "filter": {"owner": "opponent"}}, "as": "it"}
HIT_IT = {"effect": "deal_damage", "target": {"ref": "it"}, "amount": 2}


def test_an_action_with_nothing_to_choose_cant_be_played():
    game = started_game()
    bolt = put_in_hand(game, 0, action(ENEMY_UNIT, HIT_IT, name="Bolt"))
    give_mana(game, 0, 1)
    assert game.unusable(bolt) and Action(ActionType.PLAY, bolt) not in game.legal_actions()
    put_in_play(game, 1, unit(health=3))
    assert not game.unusable(bolt) and Action(ActionType.PLAY, bolt) in game.legal_actions()


def test_choose_one_offers_only_options_with_something_to_choose():
    draw = {"effect": "draw", "amount": 1, "target": "you"}
    charm = action({"choose_one": [[ENEMY_UNIT, HIT_IT], [draw]]}, name="Charm")
    game = started_game()
    uid = put_in_hand(game, 0, charm)
    give_mana(game, 0, 1)
    assert not game.unusable(uid)  # the draw option still does something
    game.step(Action(ActionType.PLAY, uid))
    assert [a.option for a in game.legal_actions()] == [1]

    only_targets = action({"choose_one": [[ENEMY_UNIT, HIT_IT], [ENEMY_UNIT, HIT_IT]]}, name="Twin")
    assert game.unusable(put_in_hand(game, 0, only_targets))


# --- safety caps against loops within a turn

def test_after_max_turn_actions_only_ending_the_turn_is_legal():
    game = started_game(config=GameConfig(max_turn_actions=2))
    for _ in range(3):
        put_in_hand(game, 0, unit(cost=0))
    game.step(Action(ActionType.PLAY, game.state.players[0].hand[-1]))
    game.step(Action(ActionType.PLAY, game.state.players[0].hand[-1]))
    assert game.legal_actions() == [END]
    game.step(END)
    assert game.state.turn_actions == 0 and len(game.legal_actions()) > 1


def test_abilities_past_max_turn_abilities_fizzle_until_next_turn():
    ping = {"effect": "damage_hero", "amount": 1, "target": "opponent"}
    game = started_game(config=GameConfig(max_turn_abilities=2))
    give_mana(game, 0, 3)
    for _ in range(3):
        game.step(Action(ActionType.PLAY, put_in_hand(game, 0, action(ping, cost=1))))
    assert game.state.players[1].health == 28  # the third one fizzled
    game.step(END)
    give_mana(game, 1, 1)
    game.step(Action(ActionType.PLAY, put_in_hand(game, 1, action(ping, cost=1))))
    assert game.state.players[0].health == 29  # a new turn, a new allowance


def _midgame(card_set, seed: int, decisions: int = 60) -> Game:
    rng = random.Random(seed)
    game = Game(random_deck(card_set, rng), random_deck(card_set, rng), seed=seed)
    for _ in range(decisions):
        if game.is_over:
            break
        game.step(rng.choice(game.legal_actions()))
    return game


@pytest.mark.parametrize("seed", range(4))
def test_determinize_redeals_only_what_the_player_cant_see(ability_set, seed):
    game = _midgame(ability_set, seed)
    me = game.state.decision_player
    before = copy.deepcopy(game.state)
    game.determinize(me, random.Random(1), ability_set)
    s, mine, theirs = game.state, game.state.players[me], game.state.players[1 - me]
    old_mine, old_theirs = before.players[me], before.players[1 - me]
    assert mine.hand == old_mine.hand and sorted(mine.deck) == sorted(old_mine.deck)
    assert len(theirs.hand) == len(old_theirs.hand) and len(theirs.deck) == len(old_theirs.deck)
    assert sorted(theirs.hand + theirs.deck) == sorted(old_theirs.hand + old_theirs.deck)
    assert all(game.card(u).card in ability_set.cards for u in theirs.hand + theirs.deck)
    assert [game.card(u).card for u in mine.hand] == [before.cards[u].card for u in mine.hand]
    for p in (mine, theirs):
        assert all(game.card(u).zone == Zone.HAND for u in p.hand) and all(game.card(u).zone == Zone.DECK for u in p.deck)
    for p, old in ((mine, old_mine), (theirs, old_theirs)):
        assert p.play == old.play and p.discard == old.discard and p.health == old.health
    assert s.effects == before.effects and s.turn == before.turn


def test_determinize_gives_the_same_game_whatever_the_hidden_cards_were(ability_set):
    """Two games that differ only in what the player can't see (the opponent's hand and deck list, the
    order of their own deck) come out identical."""
    game = _midgame(ability_set, 2)
    me = game.state.decision_player
    other = game.clone()
    other.determinize(me, random.Random(99), ability_set)  # other hidden cards, and new randomness
    for g in (game, other):
        g.determinize(me, random.Random(5), ability_set)
    assert copy.deepcopy(game.state) == copy.deepcopy(other.state)
    assert game.rng.getstate() == other.rng.getstate()


def _on(event, *steps, **trigger):
    return {"kind": "triggered", "trigger": {"event": event, **trigger}, "condition": None, "steps": list(steps)}


GROW = {"effect": "buff", "power": 1, "health": 1, "target": "this"}


def test_weaken_is_a_lasting_loss_that_can_defeat():
    game = started_game()
    small = put_in_play(game, 1, unit(power=3, health=1, name="Small"))
    big = put_in_play(game, 1, unit(power=3, health=4, name="Big"))
    blight = action({"effect": "weaken", "power": 1, "health": 1, "target": {"all": {"owner": "opponent"}}}, name="Blight")
    uid = put_in_hand(game, 0, blight)
    give_mana(game, 0, 1)
    game.step(Action(ActionType.PLAY, uid))
    assert game.card(small).zone == Zone.DISCARD  # its last point of health
    for _ in range(2):  # it doesn't wear off
        game.step(END)
    assert (game.stat(big, "power"), game.stat(big, "health")) == (2, 3)


def test_decay_takes_this_units_health_each_turn_until_it_falls():
    game = started_game()
    fading = put_in_play(game, 0, unit(power=5, health=3, name="Fading", abilities=(
        _on("end_of_turn", {"effect": "decay", "power": 0, "health": 1, "target": "this"}),)))
    game.step(END)
    assert game.stat(fading, "health") == 2 and game.card(fading).zone == Zone.PLAY
    game.step(END)  # the opponent's turn: no decay
    assert game.stat(fading, "health") == 2
    for _ in range(3):
        game.step(END)
    assert game.card(fading).zone == Zone.DISCARD


def test_a_unit_grows_whenever_you_draw():
    game = started_game()
    reader = put_in_play(game, 0, unit(power=1, health=1, name="Reader", abilities=(_on("card_drawn", GROW),)))
    game.step(END)
    game.step(END)  # player 0's turn starts with a draw
    assert game.stat(reader, "power") == 2
    letters = action({"effect": "draw", "amount": 2, "target": "you"}, name="Letters")
    give_mana(game, 0, 1)
    game.step(Action(ActionType.PLAY, put_in_hand(game, 0, letters)))
    assert game.stat(reader, "power") == 4


def test_attack_survived_fires_only_if_the_attacker_lives():
    game = started_game()
    hardy = put_in_play(game, 0, unit(power=2, health=3, name="Hardy", abilities=(_on("attack_survived", GROW),)))
    frail = put_in_play(game, 0, unit(power=2, health=1, name="Frail", abilities=(_on("attack_survived", GROW),)))
    weak, strong = put_in_play(game, 1, unit(power=1, health=1, name="Weak")), put_in_play(game, 1, unit(power=3, health=5, name="Strong"))
    game.step(Action(ActionType.ATTACK, hardy, weak))
    assert game.stat(hardy, "power") == 3
    game.step(Action(ActionType.ATTACK, frail, strong))
    assert game.card(frail).zone == Zone.DISCARD


def test_ally_buffed_fires_for_the_other_units_of_the_buffed_ones_side():
    game = started_game()
    proud = put_in_play(game, 0, unit(power=1, health=2, name="Proud", abilities=(_on(
        "ally_buffed", {"effect": "damage_hero", "amount": 1, "target": "opponent"}),)))
    child = put_in_play(game, 0, unit(name="Child"))
    feed = action({"effect": "buff", "power": 1, "health": 0, "target": {"all": {"owner": "you"}}}, name="Feed")
    give_mana(game, 0, 1)
    game.step(Action(ActionType.PLAY, put_in_hand(game, 0, feed)))
    assert game.state.players[1].health == 29  # for Child only: its own buff doesn't count
    assert game.buffed(child) and game.buffed(proud)


def test_end_of_each_turn_fires_on_both_turns():
    game = started_game()
    clock = put_in_play(game, 0, unit(power=1, health=1, name="Clock", abilities=(_on("end_of_each_turn", GROW),)))
    game.step(END)
    game.step(END)
    assert game.stat(clock, "power") == 3


def test_counts_of_this_turns_history_and_grown_units():
    game = started_game()
    drawn = {"owner": "you", "drawn_this_turn": True, "zone": "any", "type": "any"}
    defeated = {"owner": "opponent", "zone": "discard", "defeated_this_turn": True}
    grown = {"owner": "you", "buffed": True}
    game.step(END)
    game.step(END)
    assert len(game.candidates(drawn, 0, None)) == 1  # this turn's draw
    put_in_play(game, 1, unit(name="Victim"))
    give_mana(game, 0, 2)
    zap = action({"effect": "deal_damage", "amount": 1, "target": {"all": {"owner": "opponent"}}}, name="Zap")
    game.step(Action(ActionType.PLAY, put_in_hand(game, 0, zap)))
    assert len(game.candidates(defeated, 0, None)) == 1
    mine = put_in_play(game, 0, unit(name="Mine"))
    assert not game.candidates(grown, 0, None)
    feed = action({"effect": "buff", "power": 1, "health": 1, "target": {"all": {"owner": "you"}}}, name="Feed")
    game.step(Action(ActionType.PLAY, put_in_hand(game, 0, feed)))
    assert game.candidates(grown, 0, None) == [mine]
    game.step(END)
    assert not game.candidates(defeated, 0, None) and not game.candidates(drawn, 0, None)


def test_amount_equal_to_this_units_power_and_scaling_summons():
    game = started_game()
    hitter = put_in_play(game, 0, unit(power=4, health=3, name="Hitter", abilities=(_on(
        "end_of_turn", {"effect": "damage_hero", "amount": {"stat_of": "this", "stat": "power"}, "target": "opponent"}),)))
    game.step(END)
    assert game.state.players[1].health == 30 - 4
    for _ in range(3):
        put_in_play(game, 1, unit(name="Baker", traits=("Baker",)))
    crowd = action({"effect": "summon", "target": "you", "token": SPROUT,
                    "amount": {"per": {"owner": "you", "trait": "Baker"}, "k": 1, "cap": 2}}, name="Crowd")
    give_mana(game, 1, 1)
    game.step(Action(ActionType.PLAY, put_in_hand(game, 1, crowd)))
    assert len(game.state.players[1].play) == 3 + 2  # three Bakers, capped at two
    assert hitter in game.state.players[0].play


def test_a_result_splits_where_each_ability_starts():
    game = started_game()
    on_defeated = {"kind": "triggered", "trigger": {"event": "on_defeated"}, "condition": None,
                   "steps": [{"effect": "damage_hero", "amount": 1, "target": "opponent"}]}
    attacker = put_in_play(game, 0, unit(power=3, health=3))
    defender = put_in_play(game, 1, unit(power=1, health=2, abilities=(on_defeated,)))
    result = game.step(Action(ActionType.ATTACK, attacker, defender), record=True)
    combat, trigger = result.stages()
    assert combat.defeated == [defender] and combat.damage == {defender: 3, attacker: 1} and not combat.abilities
    assert trigger.abilities == [defender] and trigger.hero_damage == {0: 1} and not trigger.defeated
