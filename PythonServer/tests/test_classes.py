import random
from collections import Counter

import pytest

from src.cards import classes as cls
from src.cards.generate import generate_card_set
from src.game.decks import random_deck


@pytest.fixture(scope="module")
def class_set():
    return generate_card_set(400, seed=3, classes=True, prefix="T")


def test_the_ring_gives_each_style_to_two_neighbouring_classes():
    styles = Counter(s for pair in cls.CLASSES.values() for s in pair)
    assert set(styles) == set(cls.STYLES) and set(styles.values()) == {2}
    for a, b in cls.CLASSES.values():
        assert abs(cls.STYLES.index(a) - cls.STYLES.index(b)) in (1, 5)  # neighbours on the ring
    for aspect, own in cls.CLASSES.items():
        assert not set(own) & set(cls.opposite(aspect)) and not set(own) & set(cls.neighbours(aspect))


def test_a_class_never_makes_its_opposite_styles_signatures():
    for aspect in cls.CLASSES:
        tilt = cls.tilt(cls.CLASSES[aspect], aspect)
        for label, options in cls.zeros(aspect).items():
            assert all(tilt[label][o] == 0 for o in options)
        assert cls.zeros(aspect)  # every class gives something up


def test_class_cards_keep_to_their_class(class_set):
    for card in class_set.cards:
        if card.aspects:
            assert not cls.class_problems(card, card.aspects[0]), card


def test_classes_are_even_and_neutrals_are_units(class_set):
    by_class = Counter(c.aspects[0] if c.aspects else "neutral" for c in class_set.cards)
    counts = [n for a, n in by_class.items() if a != "neutral"]
    assert len(counts) == 6 and max(counts) - min(counts) <= 1
    neutral = [c for c in class_set.cards if not c.aspects]
    assert 0.2 < len(neutral) / len(class_set.cards) < 0.4
    assert all(c.type == "unit" for c in neutral)
    plain = sum(not c.abilities for c in neutral) / len(neutral)
    assert 0.55 < plain < 0.85


def test_every_neutral_unit_pays_a_tax():
    from src.cards.generate import CardGenerator
    from src.cards.vanilla import keyword_value, stat_budget
    import random
    g = CardGenerator(random.Random(0), ("Baker", "Miner"), classes=True)
    taxed = [a for a in (g.card() for _ in range(200)) if not a.card.aspects]
    assert any(a.card.abilities for a in taxed) and any(not a.card.abilities for a in taxed)
    for a in taxed:
        notes = [n for n in a.trace["children"] if n.get("section") == "card"]
        assert any(d.get("decision") == "Neutral tax" for n in notes for d in n["children"])
        if not a.card.abilities:
            c = a.card
            assert c.power + c.health == stat_budget(c.cost) - keyword_value(dict(c.keywords)) - cls.NEUTRAL_TAX


def test_classes_lean_towards_their_styles(class_set):
    """Each class's own signature effects are more common in it than in the opposite class."""
    def share(aspect, effect):
        cards = [c for c in class_set.cards if c.aspects == (aspect,) and c.abilities]
        return sum(f'"effect": "{effect}"' in str(c.abilities).replace("'", '"') for c in cards) / len(cards)
    assert share("aspect_5", "summon") > share("aspect_2", "summon")  # Glow (swarm) vs Bog
    assert share("aspect_2", "draw") > share("aspect_3", "draw")  # Bog (spells) vs Moss


def test_home_jobs_share_a_job_with_each_neighbour_and_lean_class_cards_to_them():
    jobs = ("A", "B", "C", "D", "E", "F")
    homes = {a: set(cls.home_jobs(a, jobs)) for a in cls.CLASSES}
    assert all(len(h) == 2 for h in homes.values()) and len(set().union(*homes.values())) == 6
    cards = generate_card_set(400, seed=2, classes=True, prefix="T")
    home = {a: set(j) for a, j in cards.notes["home_jobs"].items()}
    units = [c for c in cards.cards if c.aspects and c.type == "unit"]
    assert sum(c.traits[0] in home[c.aspects[0]] for c in units) / len(units) > 0.55  # 1/3 without
    deck = random_deck(cards, random.Random(0), aspect="aspect_3")
    jobs_in_deck = Counter(c.traits[0] for c in deck if c.traits)
    assert {j for j, _ in jobs_in_deck.most_common(2)} == home["aspect_3"]


def test_class_units_with_abilities_fill_the_curve_and_big_ones_get_bigger_numbers(class_set):
    """An ability unit's cost is drawn before its ability (as plain units' is), and its numbers grow with it,
    so a class has big units with abilities, not only 1–5 mana ones (roadmap, 2026-12-04)."""
    from src.cards.costing import price
    units = [c for c in class_set.cards if c.aspects and c.type == "unit" and c.abilities]
    big = [c for c in units if c.cost >= 7]
    small = [c for c in units if c.cost <= 3]
    assert len(big) >= 0.08 * len(units)
    mean = lambda cs: sum(price(c.abilities[0], "unit") for c in cs) / len(cs)
    assert mean(big) > 1.5 * mean(small)
