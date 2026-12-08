import random

import numpy as np
import pytest

from src.cards import classes as cls
from src.cards.abilities import validate
from src.cards.costing import price
from src.cards.generate import class_of, generate_card_set, generator_for
from src.cards.mutate import recost, rewrite
from src.cards.quality import quality_problems, skeleton
from src.deck_search.card_fixes import buff, nerf
from src.deck_search.card_mutations import MutateConfig, Mutator, bodies, min_body, scalable


@pytest.fixture(scope="module")
def generated():
    traces = {}
    card_set = generate_card_set(200, seed=4, classes=True, prefix="T", traces=traces)
    return card_set, traces


def test_replaying_a_trace_with_nothing_freed_gives_the_same_card(generated):
    card_set, traces = generated
    for card in card_set.cards:
        if card.abilities:
            again = generator_for(card_set, random.Random(99)).redraw(card, traces[card.id])
            assert again is not None
            assert (again.card.abilities, again.card.cost, again.card.power, again.card.health, again.card.keywords,
                    again.card.subtitle) == (card.abilities, card.cost, card.power, card.health, card.keywords,
                                             card.subtitle)


def test_a_trace_knows_its_cards_class_and_styles(generated):
    card_set, traces = generated
    for card in card_set.cards:
        aspect, styles = class_of(traces[card.id])
        assert aspect == card.aspects
        assert all(s in cls.STYLES for s in styles)


def test_recost_keeps_the_shape_and_scales_the_numbers(generated):
    card_set, traces = generated
    units = [c for c in card_set.cards if c.type == "unit" and c.abilities and c.aspects and c.cost <= 3
             and scalable(traces[c.id])]
    moved = [(c, recost(card_set, c, traces[c.id], 9, "test")) for c in units[:12]]
    moved = [(c, out[0]) for c, out in moved if out]
    assert len(moved) >= 6
    for old, new in moved:
        assert (new.id, new.name, new.aspects) == (old.id, old.name, old.aspects)
        assert skeleton(new.abilities[0]) == skeleton(old.abilities[0])
        assert new.cost >= 9
    mean = lambda cards: sum(price(c.abilities[0], "unit") for c in cards) / len(cards)
    assert mean([n for _, n in moved]) > mean([o for o, _ in moved])


def test_rewrite_draws_a_new_legal_ability_in_the_cards_class(generated):
    card_set, traces = generated
    cards = [c for c in card_set.cards if c.abilities and c.aspects][:15]
    changed = 0
    for card in cards:
        out = rewrite(card_set, card, traces[card.id], "test")
        assert out is not None
        new, trace = out
        assert (new.id, new.name, new.aspects, new.type) == (card.id, card.name, card.aspects, card.type)
        assert not validate(new.abilities[0], new.type)
        assert not quality_problems(new.abilities[0], 6 if new.type == "action" else 4, new.type)
        assert not cls.class_problems(new, new.aspects[0])
        assert class_of(trace) == class_of(traces[card.id])
        changed += new.abilities != card.abilities
    assert changed >= 12


def test_the_mutator_moves_only_long_unplayed_cards_within_its_budget(generated):
    card_set, traces = generated
    mutator = Mutator(dict(traces), MutateConfig(per_class=2, dead_rounds=2, cooldown=2))
    played_deck = tuple(c.id for c in card_set.cards[:30])
    step = lambda s, r: mutator.step(s, [played_deck], np.array([1.0]), np.array([0.5]), [], r, log=lambda _: None)
    card_set, moves = step(card_set, 1)
    assert moves == []  # unplayed one round only
    card_set, moves = step(card_set, 2)
    assert moves and all(m["card"] not in played_deck for m in moves)
    per_class = {}
    for m in moves:
        per_class[card_set[m["card"]].aspects] = per_class.get(card_set[m["card"]].aspects, 0) + 1
    assert max(per_class.values()) <= 4  # twice the budget for the weakest class at most
    assert card_set.notes["mutations"] == moves
    first = {m["card"] for m in moves}
    card_set, moves = step(card_set, 3)
    assert not first & {m["card"] for m in moves}  # the cooldown


def test_a_recost_keeps_a_full_body(generated):
    card_set, traces = generated
    peers = bodies(card_set)
    units = [c for c in card_set.cards if c.type == "unit" and c.abilities and c.aspects and c.cost <= 3
             and scalable(traces[c.id])]
    kept = 0
    for card in units:
        body = min_body(card, 7, peers)
        out = recost(card_set, card, traces[card.id], 7, "body", body)
        if out:
            new = out[0]
            assert new.power + new.health >= body + 2 * (new.cost - 7)
            assert skeleton(new.abilities[0]) == skeleton(card.abilities[0])
            kept += 1
    assert kept >= len(units) / 2


def test_a_buff_is_a_mana_s_worth_stronger(generated):
    card_set, _ = generated
    for card in card_set.cards[:60]:
        up = buff(card)
        if card.type == "action":
            assert up.cost == max(card.cost - 1, 1)
        elif up.cost == card.cost:
            assert up.power + up.health == card.power + card.health + 2
        else:
            assert up.cost == card.cost - 1
        assert buff(nerf(card)).cost == card.cost or card.type == "unit"


def test_a_moved_card_that_stays_dead_is_buffed_before_it_moves_again(generated):
    card_set, traces = generated
    mutator = Mutator(dict(traces), MutateConfig(per_class=2, dead_rounds=2, cooldown=2, max_buffs=1))
    step = lambda s, r: mutator.step(s, [], np.array([]), np.array([]), [], r, log=lambda _: None)
    card_set, _ = step(card_set, 1)
    card_set, first = step(card_set, 2)
    moved = {m["card"] for m in first}
    card_set, third = step(card_set, 3)
    assert not moved & {m["card"] for m in third}  # the cooldown
    can = {i for i in moved if buff(card_set[i]) != card_set[i]}  # a 1-mana action can't get cheaper
    card_set, fourth = step(card_set, 4)
    buffed = {m["card"] for m in fourth if m["move"] == "buff"}
    assert buffed == can and len(can) >= len(moved) - 3  # unplayed two rounds since the move
    for m in fourth:
        if m["move"] == "buff":
            assert (m["new"]["power"] + m["new"]["health"] > m["old"]["power"] + m["old"]["health"]
                    or m["new"]["cost"] < m["old"]["cost"])
    card_set, _ = step(card_set, 5)
    card_set, sixth = step(card_set, 6)
    assert not buffed & {m["card"] for m in sixth if m["move"] == "buff"}  # buffs used up: it can only move
