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


def test_classes_are_even_and_neutrals_have_their_shares(class_set):
    by_class = Counter(c.aspects[0] if c.aspects else "neutral" for c in class_set.cards)
    counts = [n for a, n in by_class.items() if a != "neutral"]
    assert len(counts) == 6 and max(counts) - min(counts) <= 1
    neutral = [c for c in class_set.cards if not c.aspects]
    assert len(neutral) == round(len(class_set.cards) * cls.NEUTRAL_SHARE)
    actions = [c for c in neutral if c.type == "action"]
    assert len(actions) == round(len(neutral) * cls.NEUTRAL_ACTION)
    for c in actions:  # the common staples: no choices and none of the class-plan effects
        assert not any(step.get("choose_one") for step in c.abilities[0]["steps"])
        assert not any(cls.NEUTRAL_ACTION_TILT["Effect"].get(step.get("effect"), 1) == 0
                       for step in c.abilities[0]["steps"])
    units = [c for c in neutral if c.type == "unit"]
    assert 0.4 < sum(not c.abilities for c in units) / len(units) < 0.8


def test_every_neutral_unit_pays_a_tax():
    from src.cards.generate import CardGenerator
    from src.cards.vanilla import keyword_value, stat_budget
    import random
    g = CardGenerator(random.Random(0), ("Baker", "Miner"), classes=True)
    taxed = [a for a in (g.card() for _ in range(200)) if not a.card.aspects and a.card.type == "unit"]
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


def test_retagging_puts_every_class_unit_on_a_home_job_and_keeps_the_rest(class_set):
    import json
    from src.cards.names import full_name
    from src.cards.retag import retag_home_jobs
    jobs = tuple(class_set.notes["jobs"])
    from src.cards.retag import _named_jobs
    retagged, moved, refs = retag_home_jobs(class_set)
    assert moved  # the lean lets other jobs through, so some units move
    before = {c.id: c for c in class_set.cards}
    for card in retagged.cards:
        old = before[card.id]
        assert (card.cost, card.power, card.health, card.keywords, card.subtitle) == \
               (old.cost, old.power, old.health, old.keywords, old.subtitle)
        if card.type == "unit" and card.aspects:
            assert card.traits[0] in cls.home_jobs(card.aspects[0], jobs)
            assert card.name.endswith(card.traits[0])
        if card.aspects:
            home = cls.home_jobs(card.aspects[0], jobs)
            assert all(j in home for a in card.abilities for j in _named_jobs(a))
        if card.id in moved:
            own = json.dumps(old.abilities).count(f'"trait": "{old.traits[0]}"')
            assert json.dumps(card.abilities).count(f'"trait": "{card.traits[0]}"') >= own
        elif card.id not in refs:
            assert card == old
    assert len({full_name(c) for c in retagged.cards}) == len(retagged.cards)


def test_repeats_left_by_retagging_are_redrawn_and_traces_keep_the_new_jobs():
    from src.cards.mutate import recost
    from src.cards.retag import _named_jobs, redraw_repeats, repeats_in, retag_home_jobs, retag_trace
    traces = {}
    cards = generate_card_set(400, seed=3, classes=True, prefix="T", traces=traces)
    before = {c.id: c for c in cards.cards}
    retagged, moved, refs = retag_home_jobs(cards)
    after = {c.id: c for c in retagged.cards}
    for cid in set(moved) | set(refs):
        swaps = ({before[cid].traits[0]: after[cid].traits[0]} if cid in moved else {}) | refs.get(cid, {})
        traces[cid] = retag_trace(traces[cid], swaps)
    redrawn_set, redrawn = redraw_repeats(retagged, traces)
    assert not repeats_in(redrawn_set)
    jobs = tuple(cards.notes["jobs"])
    for card in redrawn_set.cards:
        if card.aspects:
            assert all(j in cls.home_jobs(card.aspects[0], jobs) for a in card.abilities for j in _named_jobs(a))
    # A recost replays the trace: a re-tagged unit's ability stays about its new jobs.
    options = [after[i] for i in sorted(set(moved) | set(refs))
               if after[i].type == "unit" and after[i].abilities and i not in redrawn]
    unit = max(options, key=lambda c: len(_named_jobs(list(c.abilities))))
    out = recost(retagged, unit, traces[unit.id], unit.cost, "test")
    assert out is not None
    assert set(_named_jobs(out[0].abilities)) <= set(cls.home_jobs(unit.aspects[0], jobs))


def test_filling_the_curve_replaces_the_least_used_dear_cards_with_cheap_ones_of_the_same_kind():
    from src.cards.curve import TARGET_CURVE, plan, pool_of, replace_to_curve
    traces = {}
    cards = generate_card_set(400, seed=4, classes=True, prefix="T", traces=traces)
    by_id = {c.id: c for c in cards.cards}
    used = Counter({c.id: 5 for c in cards.cards if c.cost >= 6 and c.id.endswith("1")})
    planned = plan(cards, used)
    assert planned and set(planned.values()) <= {1, 2}
    for cid, cost in planned.items():
        assert by_id[cid].abilities and by_id[cid].cost > 2
    # the least used go first: a used card is picked only if every unused one of its pool and cost is
    for cid in planned:
        c = by_id[cid]
        if used[cid]:
            assert all(o.id in planned for o in cards.cards if pool_of(o) == pool_of(c) and o.cost == c.cost
                       and o.abilities and not used[o.id])
    new_set, replaced = replace_to_curve(cards, traces, planned)
    after = {c.id: c for c in new_set.cards}
    assert len(replaced) >= 0.8 * len(planned)
    for cid, (old, new, _) in replaced.items():
        assert after[cid].cost == planned[cid]
        assert (new.type, new.aspects, new.traits) == (old.type, old.aspects, old.traits)
    # no pool is filled past the target
    for pool in {pool_of(c) for c in cards.cards}:
        n = sum(pool_of(c) == pool for c in cards.cards)
        for k in (1, 2):
            count = lambda s: sum(pool_of(c) == pool and c.cost == k for c in s.cards)
            assert count(new_set) <= max(count(cards), round(TARGET_CURVE[k] * n))
