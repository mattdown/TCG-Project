import random
from dataclasses import replace

import numpy as np
import pytest

from src.cards.generate import generate_card_set
from src.cards.reprice import reprice, scales_of
from src.deck_search.card_fixes import VARIANT, FixConfig, apply, field_of, fix_cards, nerf, nerf_effects, nerfable, pick
from src.deck_search.map_elites import deck_of
from src.deck_search.metagame import Matchups
from src.cards.schema import CardSet
from src.game.decks import random_deck


@pytest.fixture(scope="module")
def cards():
    return generate_card_set(300, seed=1, classes=True, prefix="T")


def test_a_nerf_is_a_manas_worth(cards):
    action = next(c for c in cards.cards if c.type == "action" and c.cost < 10)
    assert nerf(action).cost == action.cost + 1
    unit = next(c for c in cards.cards if c.type == "unit" and c.power + c.health >= 6)
    n = nerf(unit)
    assert (n.cost, n.power + n.health) == (unit.cost, unit.power + unit.health - 2)
    assert n.abilities == unit.abilities and n.keywords == unit.keywords
    small = replace(unit, cost=3, power=1, health=2)
    assert (nerf(small).cost, nerf(small).power + nerf(small).health) == (4, 3)  # can't lose 2: a mana dearer
    assert not nerfable(replace(unit, cost=10, power=1, health=1))


def test_cards_are_picked_by_how_much_they_carry_until_the_deck_is_down_to_the_target():
    effects = {"a": 0.01, "b": 0.06, "c": 0.04, "d": 0.03}
    cfg = FixConfig(target=0.6, max_fixes=3, min_effect=0.015)
    assert pick(effects, 0.68, cfg) == ["b", "c"]  # 0.68 - 0.06 = 0.62 > 0.6, - 0.04 = 0.58
    assert pick(effects, 0.75, cfg) == ["b", "c", "d"]  # capped at max_fixes
    assert pick(effects, 0.59, cfg) == []
    assert pick({"a": 0.01}, 0.9, cfg) == []  # noise


def test_a_fix_is_recorded_and_survives_a_group_reprice(cards):
    unit = next(c for c in cards.cards if c.type == "unit" and c.abilities and c.power + c.health >= 8)
    fixed = apply(apply(cards, [unit.id]), [unit.id])
    assert fixed.notes["card_fixes"] == {unit.id: 2}
    group = next(g for g in scales_of(cards) if g.startswith("unit"))
    before, _ = reprice(cards, {group: scales_of(cards)[group] * 1.5})
    after, _ = reprice(fixed, {group: scales_of(cards)[group] * 1.5})
    b, a = before[unit.id], after[unit.id]
    assert (b.power + b.health - 2 * b.cost) - (a.power + a.health - 2 * a.cost) == 4


def test_a_variant_is_played_on_its_keys_deals(cards):
    """A deck with a card renamed (the same card) gets exactly the original pair's result: the
    nerf's effect is measured on the same deals, so only the nerf changes."""
    rng = random.Random(0)
    a, b = (deck_of(random_deck(cards, rng)) for _ in range(2))
    card = a[0]
    twin = CardSet(cards.name, list(cards.cards) + [replace(cards[card], id=card + VARIANT)], cards.notes)
    swap = lambda d: tuple(sorted(i + VARIANT if i == card else i for i in d))
    with Matchups(twin, "heuristic", 6) as m:
        plain, renamed = m.play([(a, b), (swap(a), swap(b))], [(a, b), (a, b)])
        assert plain == renamed == m.table([a, b])[0, 1]


def test_the_dominant_decks_carrying_cards_are_nerfed(cards):
    rng = random.Random(1)
    decks = [deck_of(random_deck(cards, rng)) for _ in range(4)]
    table = np.full((4, 4), 0.5)
    table[0, 1:], table[1:, 0] = 0.9, 0.1  # deck 0 dominates
    mix = np.array([0.7, 0.1, 0.1, 0.1])
    classes = ["x", "y", "y", "z"]
    assert field_of(decks, mix, classes, 1, decks[0]) == [decks[1], decks[3]]
    cfg = FixConfig(target=0.6, games=2, workers=0, min_effect=-1.0, max_fixes=2)
    base, effects = nerf_effects(cards, decks[0], decks[1:3], "heuristic", cfg)
    assert 0 <= base <= 1 and set(effects) == {i for i in set(decks[0]) if nerfable(cards[i])}
    fixed, fixes = fix_cards(cards, decks, table, mix, classes, "heuristic", cfg, log=lambda s: None)
    assert 1 <= len(fixes) <= 2 and all(f.deck == 0 and f.card in decks[0] for f in fixes)
    for f in fixes:
        assert fixed[f.card] == nerf(cards[f.card]) and fixed.notes["card_fixes"][f.card] == 1
    assert sum(c != d for c, d in zip(cards.cards, fixed.cards)) == len(fixes)
