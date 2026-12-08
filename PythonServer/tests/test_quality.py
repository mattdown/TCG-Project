import json
import random
import re
from collections import Counter

import pytest

from src.cards.abilities import AbilitySampler, card_problems
from src.cards.costing import CHOICE_PREMIUM, lopsided_choice, options, price, price_group
from src.agents.heuristic_agent import HeuristicAgent
from src.agents.match import play_match
from src.agents.random_agent import RandomAgent
from src.cards.generate import CardGenerator, generate_card_set, identity
from src.cards.quality import (MAX_COMPLEXITY, complexity, disconnected_steps, dominated_options, lone_summon,
                               quality_problems, skeleton)
from src.cards.names import full_name, main_effect, static_kind
from src.cards.theme import ACTION_WORDS, JOBS
from src.cards.trace import Tracer, path_probability

OPPOSING = {"owner": "opponent"}


def on_play(*steps, condition=None):
    return {"kind": "triggered", "trigger": {"event": "on_play"}, "condition": condition, "steps": list(steps)}


def choose(name="it", f=OPPOSING):
    return {"choose": {"count": 1, "filter": f}, "as": name}


def damage(n, target=None):
    return {"effect": "deal_damage", "amount": n, "target": target or {"ref": "it"}}


def gain(n):
    return {"effect": "heal_hero", "amount": n, "target": "you"}


def test_complexity_counts_every_node():
    assert complexity(on_play(gain(1))) == 1
    assert complexity(on_play(choose(), damage(2), {"if": {"defeated": "it"}, "then": [gain(1)]})) == 4
    assert complexity(on_play(gain(1), condition={"behind_on_health": True})) == 2


def test_steps_must_connect():
    follow_up = on_play(choose(), damage(2), {"if": {"defeated": "it"}, "then": [gain(1)]})
    assert disconnected_steps(follow_up["steps"]) == []
    glued = on_play(choose(), damage(2), gain(1))
    assert disconnected_steps(glued["steps"]) == ["'heal_hero' isn't connected to the steps before it"]
    # Player effects don't connect: "draw a card, heal your hero" is two ideas.
    assert disconnected_steps([{"effect": "draw", "amount": 1, "target": "you"}, gain(1)])
    # Choose one's options are alternatives, not a sequence.
    assert disconnected_steps([{"choose_one": [[gain(1)], [choose(), damage(1)]]}]) == []
    # An action may add an effect on a player: "Deal 2 damage to chosen enemy unit. Heal your hero for 1."
    assert disconnected_steps(glued["steps"], "action") == []
    # but not an unrelated effect on another unit.
    assert disconnected_steps([*glued["steps"][:2], choose("other"), damage(1, {"ref": "other"})], "action")


def test_dominated_options():
    assert dominated_options(on_play({"choose_one": [[gain(3)], [gain(1)]]}))
    assert dominated_options(on_play({"choose_one": [[gain(2)], [gain(2)]]}))  # the same option twice
    assert dominated_options(on_play({"choose_one": [[gain(2)], [choose(), damage(1)]]})) == []
    # Same shape, but each option is bigger somewhere: a real choice.
    a = [choose("it", {"owner": "opponent", "cost_max": 2}), damage(3)]
    b = [choose("it", {"owner": "opponent", "cost_max": 4}), damage(1)]
    assert dominated_options(on_play({"choose_one": [a, b]})) == []


def test_a_choose_one_is_priced_by_its_best_option_in_that_options_own_group():
    """Groups are calibrated apart, so each option pays its own group's scale, whatever the order."""
    draw = [{"effect": "draw", "amount": 2, "target": "you"}]
    summon = [{"effect": "summon", "token": {"name": "Sporeling", "power": 2, "health": 1}, "amount": 2, "target": "you"}]
    action = lambda *opts: {"kind": "on_resolve", "steps": [{"choose_one": list(opts)}]}
    alone = lambda steps: {"kind": "on_resolve", "steps": steps}
    scales = {"action, draw": 4.0, "action, summon": 0.5}
    for a in (action(draw, summon), action(summon, draw)):
        assert [price(o, "action", scales) for o in options(a)] in (
            [price(alone(draw), "action", scales), price(alone(summon), "action", scales)],
            [price(alone(summon), "action", scales), price(alone(draw), "action", scales)])
        assert price(a, "action", scales) == pytest.approx(
            CHOICE_PREMIUM * max(price(alone(draw), "action", scales), price(alone(summon), "action", scales)))
    assert price_group(action(draw, summon), "action") == price_group(action(summon, draw), "action")
    assert options(alone(draw)) == [] and lopsided_choice(alone(draw), "action") == []


def test_each_effect_pays_its_own_groups_scale_wherever_it_is():
    """A follow-up summon on a damage card pays the summon scale, not the damage card's."""
    target = choose("it")
    hit = {"effect": "deal_damage", "amount": 2, "target": {"ref": "it"}}
    summon = {"effect": "summon", "token": {"name": "Puffling", "power": 3, "health": 1}, "amount": 2, "target": "you"}
    act = lambda *steps: {"kind": "on_resolve", "steps": list(steps)}
    combo = act(target, hit, {"if": {"defeated": "it"}, "then": [summon]})
    scales = {"action, deal_damage": 5.0, "action, summon": 0.5}
    alone = price(act(target, hit), "action", scales)
    assert price(combo, "action", scales) == pytest.approx(alone + 0.5 * price(act(summon), "action", scales))
    assert price_group(combo, "action") == "action, deal_damage"  # grouped by its main effect


def test_a_choice_where_one_option_is_worth_far_less_is_no_choice():
    draw5 = [{"effect": "draw", "amount": 5, "target": "you"}]
    duelist = [choose("it", {"owner": "you"}), {"effect": "grant_keyword", "keyword": "duelist", "value": 1, "target": {"ref": "it"}}]
    act = lambda *opts: {"kind": "on_resolve", "steps": [{"choose_one": list(opts)}]}
    assert lopsided_choice(act(draw5, duelist), "action")
    assert lopsided_choice(act([gain(2)], [gain(3)]), "action") == []  # close enough to be a real choice
    cards = generate_card_set(400, seed=2, classes=True, prefix="T")
    chosen = [c for c in cards.cards if c.abilities and options(c.abilities[0])]
    assert chosen and not any(lopsided_choice(c.abilities[0], c.type) for c in chosen)


def test_an_action_that_only_summons_one_unit_isnt_made():
    summon = lambda n: {"effect": "summon", "token": {"name": "Sprout", "power": 2, "health": 2}, "amount": n, "target": "you"}
    act = lambda *steps: {"kind": "on_resolve", "steps": list(steps)}
    assert lone_summon(act(summon(1)), "action")
    assert lone_summon(act(summon(2)), "action") == []  # two bodies for one card
    assert lone_summon(act({"choose_one": [[summon(1)], [{"effect": "draw", "amount": 1, "target": "you"}]]}), "action") == []
    assert lone_summon(on_play(summon(1)), "unit") == []  # a unit that brings a friend
    cards = generate_card_set(400, seed=2, classes=True, prefix="T")
    assert not any(lone_summon(c.abilities[0], c.type) for c in cards.cards if c.abilities)


def test_skeleton_ignores_numbers_and_optionally_jobs():
    lord = lambda job, n: {"kind": "static", "condition": None, "modifiers": [
        {"subject": {"all": {"owner": "you", "trait": job, "not_this": True}}, "stat": "health", "amount": n}]}
    assert skeleton(lord("Chef", 1)) == skeleton(lord("Chef", 2))
    assert skeleton(lord("Chef", 1)) != skeleton(lord("Fisher", 1))
    assert skeleton(lord("Chef", 1), abstract_traits=True) == skeleton(lord("Fisher", 1), abstract_traits=True)


def test_sampled_abilities_pass_the_quality_tests():
    rng = random.Random(0)
    sampler = AbilitySampler(rng)
    for i in range(1000):
        card_type = "action" if i % 4 == 0 else "unit"
        ability = sampler.ability(card_type)
        assert quality_problems(ability, card_type=card_type) == [] and complexity(ability) <= MAX_COMPLEXITY


def test_actions_never_say_you_may():
    """You play an action to use it, so its ability is never optional."""
    sampler = AbilitySampler(random.Random(5))
    assert not any("may" in step for _ in range(500) for step in sampler.ability("action")["steps"])


def test_keyword_the_unit_already_has_cant_matter():
    elusive = {"kind": "static", "condition": {"this_is": "damaged"},
               "modifiers": [{"subject": "this", "keyword": "elusive", "value": 1}]}
    assert card_problems("unit", 3, {"elusive": 1}, [elusive])
    assert card_problems("unit", 3, {}, [elusive]) == []
    armor = {**elusive, "modifiers": [{"subject": "this", "keyword": "armor", "value": 1}]}
    assert card_problems("unit", 3, {"armor": 1}, [armor]) == []  # numbered keywords add up


def test_generator_records_every_attempt_and_keeps_one_ability_per_card():
    generator = CardGenerator(random.Random(1), variety=3)
    kept = [generator.card() for _ in range(40)]
    assert all(a.stopped_at is None and len(a.card.abilities) == 1 for a in kept)
    assert len(generator.attempts) >= 3 * len(kept)
    stopped = [a for a in generator.attempts if a.stopped_at]
    assert all(a.problems for a in stopped)
    assert {a.stopped_at for a in stopped} <= {"grammar", "quality", "card", "duplicate", "variety"}


def test_variety_spreads_shapes():
    def distinct(variety):
        generator = CardGenerator(random.Random(2), variety=variety)
        return len({skeleton(generator.card().ability, abstract_traits=True) for _ in range(60)})
    assert distinct(4) > distinct(1)


def _decisions(node):
    for c in node["children"]:
        if "section" in c:
            yield from _decisions(c)
        else:
            yield c


def test_trace_records_every_decision_with_its_options():
    generator = CardGenerator(random.Random(4))
    for _ in range(30):
        a = generator.card()
        steps = list(_decisions(a.trace))
        assert steps[0]["decision"] == "Card type"
        assert (steps[1]["decision"] == "Unit kind") == (a.card_type == "unit")
        assert any(d["decision"] == "Ability kind" for d in steps)
        for d in steps:
            chosen = next(o for o in d["options"] if o["name"] == d["chosen"])
            assert chosen["p"] > 0
            # each p is rounded to 4 places
            assert abs(sum(o["p"] for o in d["options"]) - 1) <= max(5e-3, 5e-5 * len(d["options"]))
        assert 0 < path_probability(a.trace) <= 1


def test_tracing_matches_plain_sampling():
    """The tracer draws from the random generator exactly as plain calls would."""
    rng = random.Random(9)
    plain = random.Random(9)
    tracer = Tracer(rng)
    assert tracer.weighted("x", {"a": 1, "b": 0, "c": 3}) == plain.choices(["a", "c"], [1, 3])[0]
    assert tracer.chance("y", 0.3) == (plain.random() < 0.3)
    assert tracer.small("z", 1, 5) == plain.choices([1, 2, 3, 4, 5], [1, 1 / 2, 1 / 3, 1 / 4, 1 / 5])[0]
    assert rng.random() == plain.random()


def test_names_are_unique_and_actions_get_event_names():
    generator = CardGenerator(random.Random(6), jobs=JOBS[:2])
    cards = [generator.card().card for _ in range(300)]
    assert len({full_name(c) for c in cards}) == len(cards)
    for c in cards:
        if c.type == "unit":
            assert c.subtitle and c.name.split()[-1] in JOBS[:2]
        else:
            assert not c.subtitle and not any(job in c.name for job in JOBS)
            assert c.name.split()[0] in {w for words in ACTION_WORDS.values() for w in words}


def test_main_effect_and_static_kind():
    may = on_play({"may": [{"effect": "damage_hero", "target": "you", "amount": 2}], "if_you_do": [gain(3)]})
    assert main_effect(may) == "heal_hero"
    discount = {"kind": "static", "condition": None, "modifiers": [{"cost_reduction": 1, "filter": {"owner": "you"}}]}
    assert static_kind(discount) == "discount"


def test_card_set_is_playable():
    card_set = generate_card_set(60, seed=2)
    assert len(card_set) == 60 and card_set.name == "set_60"
    assert [c.id for c in card_set.cards[:2]] == ["S1-001", "S1-002"]
    assert {c.traits[0] for c in card_set.cards if c.type == "unit"} <= set(card_set.notes["jobs"])
    result = play_match(RandomAgent(), HeuristicAgent(), card_set, num_games=4, seed=1)
    assert result


def test_kinds_follow_their_shares_and_plain_cards_are_neutral_and_unique():
    generator = CardGenerator(random.Random(8), vanilla_share=0.1, keyword_share=0.3, action_share=0.2)
    kept = [generator.card() for _ in range(300)]
    kinds = Counter(a.kind for a in kept)
    assert 15 <= kinds["vanilla"] <= 45 and 60 <= kinds["keywords"] <= 120 and 35 <= kinds["action"] <= 85
    plain = [a.card for a in kept if a.kind in ("vanilla", "keywords")]
    assert all(c.aspects == () and not c.abilities for c in plain)
    assert all(not c.keywords for a in kept if a.kind == "vanilla" for c in [a.card])
    assert all(c.keywords for a in kept if a.kind == "keywords" for c in [a.card])
    assert len({identity(c) for c in plain}) == len(plain)
    assert any(a.stopped_at == "duplicate" for a in generator.attempts)


def test_plain_cards_fall_back_to_ability_units_when_every_stat_line_is_taken():
    generator = CardGenerator(random.Random(9), vanilla_share=1.0, action_share=0.0)
    kept = [generator.card() for _ in range(120)]  # there are only about 70 fair vanilla stat lines
    assert sum(a.kind == "vanilla" for a in kept) < 80 and any(a.kind == "unit" for a in kept)


def test_units_mostly_refer_to_their_own_job():
    generator = CardGenerator(random.Random(3), jobs=("Baker", "Chef", "Miner", "Scholar", "Fisher", "Burglar"))
    own = other = 0
    for _ in range(150):
        card = generator.card("unit").card
        jobs = re.findall(r'"trait": "(\w+)"', json.dumps(card.abilities[0]))
        own += sum(j == card.traits[0] for j in jobs)
        other += sum(j != card.traits[0] for j in jobs)
    assert own > 2 * other


def test_a_start_of_turn_trigger_cannot_count_this_turns_events():
    from src.cards.quality import counts_nothing_yet
    played = {"owner": "you", "played_this_turn": True, "zone": "any", "type": "any", "not_this": True}
    draw = [{"effect": "draw", "amount": 1, "target": "you"}]
    at = lambda event, condition: {"kind": "triggered", "trigger": {"event": event},
                                   "condition": condition, "steps": draw}
    assert counts_nothing_yet(at("start_of_turn", {"count": played, "at_least": 2}))
    assert not counts_nothing_yet(at("end_of_turn", {"count": played, "at_least": 2}))
    assert not counts_nothing_yet(at("start_of_turn", None))


def test_situational_statics_are_power_that_scales_while_attacking():
    """A fixed bonus while attacking is Duelist, and health that comes and goes is gone."""
    seen = 0
    for seed in range(400):
        sampler = AbilitySampler(random.Random(seed))
        ability = sampler.raw("unit")
        if ability["kind"] == "static" and ability["condition"] and "this_is" in ability["condition"] \
                and ability["condition"]["this_is"] in ("attacking", "defending"):
            seen += 1
            assert ability["condition"]["this_is"] == "attacking"
            assert all(m["stat"] == "power" and isinstance(m["amount"], dict) for m in ability["modifiers"])
    assert seen
