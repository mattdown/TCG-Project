import json
import random

import numpy as np
import pytest

from src.cards.generate import generate_card_set
from src.deck_search.map_elites import deck_of
from src.cards.costing import price_shares
from src.deck_search.price_loop import (LoopConfig, averaged_scales, dominance_step, group_counts, group_sizes, mix_field,
                                         next_streaks, price_step, prune, round_config, run)
from src.game.decks import deck_class, random_deck


def test_groups_that_go_with_winning_get_dearer_and_losing_ones_cheaper():
    cfg = LoopConfig(step=0.5, max_change=0.2, min_cards=10, dead_band=0.15)
    value = np.array([0.4, 0.45, 0.5, 0.55, 0.6, 0.65])
    counts = {"action, draw": np.array([0, 1, 2, 3, 4, 5.0]),  # more of it, more wins
              "action, summon": np.array([5, 4, 3, 2, 1, 0.0]),
              "unit, buff": np.array([1, 0, 0, 1, 1, 0.0]),  # unrelated
              "unit, vanilla": np.array([0, 1, 2, 3, 4, 5.0]), "tiny": np.array([0, 1, 2, 3, 4, 5.0])}
    sizes = {"action, draw": 50, "action, summon": 50, "unit, buff": 50, "unit, vanilla": 200, "tiny": 5}
    new, corr = price_step(counts, value, {"action, draw": 1.7, "action, summon": 0.77}, sizes, cfg)
    assert new["action, draw"] == pytest.approx(1.7 * np.exp(0.2), rel=1e-3)  # capped
    assert new["action, summon"] == pytest.approx(0.77 * np.exp(-0.2), rel=1e-3)
    assert set(new) == {"action, draw", "action, summon"}  # noise, priceless and tiny groups stay
    assert corr["unit, buff"] == pytest.approx(0, abs=0.3)


def test_later_rounds_step_less_and_a_small_table_needs_a_stronger_correlation():
    cfg = LoopConfig(step=0.5, max_change=0.2, dead_band=0.15, decay=0.5, dead_band_z=2.0)
    first, third = round_config(cfg, 0, 103), round_config(cfg, 2, 103)
    assert (first.step, first.max_change) == (0.5, 0.2) and (third.step, third.max_change) == pytest.approx((0.125, 0.05))
    assert first.dead_band == pytest.approx(0.2)  # two standard errors over 103 decks
    assert round_config(cfg, 0, 2000).dead_band == 0.15  # never below the set band
    assert round_config(LoopConfig(), 3, 40) == LoopConfig()  # off by default


def test_orbiting_prices_average_to_their_middle():
    history = [{"a": 2.0, "b": 1.0}, {"a": 0.5, "b": 1.0}, {"a": 2.0, "b": 4.0}, {"a": 0.5}]
    assert averaged_scales(history, 2) == {"a": 1.0, "b": 2.0}  # a group missing from a round is at 1
    assert averaged_scales(history, 10)["a"] == 1.0


def test_the_field_follows_the_mix_and_pruning_keeps_every_class():
    decks = [("a",), ("b",), ("c",), ("d",)]
    field_ = mix_field(decks, np.array([0.7, 0.3, 0, 0]), 200, random.Random(0))
    assert set(field_) == {("a",), ("b",)} and field_.count(("a",)) > field_.count(("b",))
    keep = prune(decks, np.array([0.6, 0.3, 0.1, 0.0]), ["x", "x", "x", "y"], cap=2, keep=1)
    assert keep == [0, 3]  # y's only deck stays though the mix doesn't use it


def test_a_small_loop_runs_reprices_and_writes_its_rounds(tmp_path):
    cards = generate_card_set(300, seed=1, classes=True, prefix="T")
    rng = random.Random(0)
    decks = list({deck_of(random_deck(cards, rng)) for _ in range(6)})
    cfg = LoopConfig(rounds=2, games=2, search_budget=30, opponents=1, workers=0, population=8, min_cards=3,
                     step=2.0, dead_band=0.0, min_usage=0.0, fix_target=0.5, fix_games=2, fix_min_effect=-1.0)
    out = run(cards, decks, cfg, tmp_path, log=lambda s: None)
    rounds = [json.loads((tmp_path / f"round_{r:02d}.json").read_text()) for r in (1, 2)]
    assert rounds[0]["changed"] and rounds[1]["scales"] == rounds[0]["scales"] | rounds[0]["changed"]
    assert len(rounds[0]["decks"]) > len(decks)  # best responses were added
    assert out.notes["group_scale"] == rounds[1]["scales"] | rounds[1]["changed"]
    fixed = [f["card"] for r in rounds for f in r["fixes"]]
    assert fixed and sorted(out.notes["card_fixes"]) == sorted(set(fixed))  # the dominant deck's cards
    assert [c.id for c in out.cards] == [c.id for c in cards.cards] and out.cards != cards.cards
    assert (tmp_path / "final.json").exists() and (tmp_path / f"{cards.name}.json").exists()


def test_a_loop_can_end_on_its_rounds_average_prices(tmp_path):
    cards = generate_card_set(300, seed=1, classes=True, prefix="T")
    rng = random.Random(0)
    decks = list({deck_of(random_deck(cards, rng)) for _ in range(6)})
    cfg = LoopConfig(rounds=2, games=2, search_budget=30, opponents=1, workers=0, population=8, min_cards=3,
                     step=2.0, dead_band=0.0, min_usage=0.0, fix_target=0.0, decay=0.5, average=2)
    out = run(cards, decks, cfg, tmp_path, log=lambda s: None)
    final = json.loads((tmp_path / "final.json").read_text())
    assert len(final["history"]) == 2 and final["averaged"] == averaged_scales(final["history"], 2)
    assert out.notes["group_scale"] == final["history"][-1] | final["averaged"]
    second = json.loads((tmp_path / "round_02.json").read_text())["round_config"]
    assert (second["step"], second["max_change"]) == pytest.approx((1.0, 0.1))


def test_the_loop_can_search_its_best_responses_with_a_surrogate(tmp_path):
    cards = generate_card_set(300, seed=1, classes=True, prefix="T")
    rng = random.Random(0)
    decks = list({deck_of(random_deck(cards, rng)) for _ in range(6)})
    cfg = LoopConfig(rounds=1, games=2, search_budget=232, opponents=1, workers=0, population=8, min_cards=3,
                     surrogate="sets", retrain_every=200, fix_target=0.0)
    log = []
    run(cards, decks, cfg, tmp_path, log=log.append)
    assert len(json.loads((tmp_path / "round_01.json").read_text())["decks"]) > len(decks)
    assert any("surrogate: picked" in line for line in log) and (tmp_path / "surrogate.pt").exists()


def test_a_group_the_mix_hardly_plays_isnt_raised_but_can_still_get_cheaper():
    cfg = LoopConfig(step=0.5, max_change=0.2, min_cards=10, dead_band=0.15, min_usage=0.5)
    value = np.array([0.4, 0.45, 0.5, 0.55, 0.6, 0.65])
    up, down = np.array([0, 1, 2, 3, 4, 0.0]), np.array([5, 4, 3, 2, 1, 0.0])
    counts = {"unit, discard": up, "action, summon": down}
    sizes = {"unit, discard": 20, "action, summon": 20}
    mix = np.array([0, 0, 0, 0, 0, 1.0])  # the mix plays the one deck with neither
    new, corr = price_step(counts, value, {}, sizes, cfg, mix)
    assert corr["unit, discard"] > 0.15 and "unit, discard" not in new
    assert new["action, summon"] < 1.0
    assert "unit, discard" in price_step(counts, value, {}, sizes, cfg)[0]  # without the mix it would be


def test_region_elites_take_each_classs_best_and_close_regions_only():
    from src.deck_search.map_elites import Evaluation, Result
    from src.deck_search.price_loop import region_elites, viability
    cards = generate_card_set(300, seed=1, classes=True, prefix="T")
    rng = random.Random(0)
    decks = [deck_of(random_deck(cards, rng)) for _ in range(40)]
    classes = {}
    for d in decks:
        classes.setdefault(deck_class([cards[i] for i in d]), []).append(d)
    c, mine = next((c, ds) for c, ds in classes.items() if len(ds) >= 4)
    history = [Evaluation(d, f, {}) for d, f in zip(mine[:4], (10.0, 9.0, 3.0, 8.5))]
    result = Result(None, [], {(c, k): k for k in range(4)}, history, classes=True)
    picked = region_elites(cards, result, exclude={mine[3]}, per_class=3, margin=2.0)
    assert [e.fitness for e in picked] == [10.0, 9.0]  # 8.5 is a table deck; 3.0 is too far behind
    assert viability(cards, result)[str(c)] == {"best": 10.0, "regions": 4, "within_2": 3, "within_5": 3}


def test_without_decks_the_loop_starts_with_round_zero_against_random_decks(tmp_path):
    cards = generate_card_set(300, seed=1, classes=True, prefix="T")
    cfg = LoopConfig(rounds=1, games=2, search_budget=240, round0_decks=2, cells=6, opponents=1, workers=0,
                     population=24, min_cards=3, fix_target=0.0)
    log = []
    run(cards, None, cfg, tmp_path, log=log.append)
    first = json.loads((tmp_path / "round_01.json").read_text())
    zero = json.loads((tmp_path / "round_00.map.json").read_text())
    assert {e["class"] for e in zero["elites"]} >= set(first["classes"]) - {None}
    assert set(first["reference"]) and first["viability"]
    assert (tmp_path / "round_01.map.json").exists() and any(line.startswith("round 0") for line in log)


def test_a_two_effect_card_answers_to_both_groups_by_price():
    draw_and_burn = {"kind": "on_resolve", "steps": [{"effect": "draw", "amount": 3, "target": "you"},
                                                     {"effect": "damage_hero", "amount": 5, "target": "opponent"}]}
    shares = price_shares(draw_and_burn, "action")
    assert set(shares) == {"action, draw", "action, damage_hero"} and sum(shares.values()) == pytest.approx(1)
    assert shares["action, draw"] > shares["action, damage_hero"]  # 3 draws cost more than 5 to the hero
    lord = {"kind": "static", "condition": None, "modifiers": [{"subject": {"all": {"owner": "you"}}, "stat": "power",
                                                                "amount": 1}]}
    assert len(price_shares(lord, "unit")) == 1


def test_group_counts_split_two_effect_cards_and_sizes_count_every_payer():
    cards = generate_card_set(300, seed=4, classes=True, prefix="T")
    decks = [deck_of(random_deck(cards, random.Random(s))) for s in range(3)]
    counts, held = group_counts(cards, decks), group_counts(cards, decks, presence=True)
    assert all(sum(n[k] for n in counts.values()) == pytest.approx(len(decks[k])) for k in range(3))
    assert all((held[g] >= counts[g] - 1e-9).all() for g in counts)
    assert sum(group_sizes(cards).values()) > len(cards.cards)  # two-effect cards pay into two groups


def test_a_group_that_keeps_hitting_the_cap_moves_further():
    cfg = LoopConfig(step=0.5, max_change=0.2, min_cards=10, dead_band=0.15, cap_growth=2.0)
    value = np.array([0.4, 0.45, 0.5, 0.55, 0.6, 0.65])
    counts = {"action, draw": np.array([0, 1, 2, 3, 4, 5.0])}
    sizes = {"action, draw": 50}
    first, _ = price_step(counts, value, {"action, draw": 1.0}, sizes, cfg)
    streaks = next_streaks(first, {"action, draw": 1.0}, cfg, {})
    assert first["action, draw"] == pytest.approx(np.exp(0.2), rel=1e-3) and streaks == {"action, draw": 1}
    second, _ = price_step(counts, value, first, sizes, cfg, streaks=streaks)
    assert second["action, draw"] / first["action, draw"] == pytest.approx(np.exp(0.4), rel=1e-3)
    assert next_streaks(second, first, cfg, streaks) == {"action, draw": 2}
    cut, _ = price_step({"action, draw": counts["action, draw"][::-1].copy()}, value, second, sizes, cfg, streaks=streaks)
    assert cut["action, draw"] / second["action, draw"] == pytest.approx(np.exp(-0.2), rel=1e-3)  # a turn starts over


def test_a_deck_that_beats_the_field_makes_the_groups_it_leans_on_dearer():
    cfg = LoopConfig(fix_target=0.6, dominance=2.0, max_change=0.4, min_cards=10)
    counts = {"action, draw": np.array([12, 2, 3, 2.0]), "action, summon": np.array([6, 4, 5, 3.0]),
              "unit, buff": np.array([0, 6, 5, 7.0]), "unit, vanilla": np.array([12, 18, 17, 18.0])}
    sizes = {g: 50 for g in counts}
    table = np.array([[0.5, 0.9, 0.85, 0.9], [0.1, 0.5, 0.5, 0.5], [0.15, 0.5, 0.5, 0.5], [0.1, 0.5, 0.5, 0.5]])
    mix = np.array([0.97, 0.01, 0.01, 0.01])
    new, moved = dominance_step(counts, table, mix, {"action, draw": 2.0}, sizes, cfg)
    wins = table[0].mean() - 0.6
    assert moved["action, draw"] == pytest.approx(min(0.4, 2.0 * wins), abs=1e-3)  # leaned on most
    assert 0 < moved["action, summon"] < moved["action, draw"] and "unit, buff" not in moved
    assert "unit, vanilla" not in moved and new["action, draw"] == pytest.approx(2.0 * np.exp(moved["action, draw"]), rel=1e-3)
    even = np.full((4, 4), 0.5)
    assert dominance_step(counts, even, mix, {}, sizes, cfg) == ({}, {})  # no deck beats the field
    _, capped = dominance_step(counts, table, mix, {}, sizes, cfg, room={"action, draw": 0.05})
    assert capped["action, draw"] == pytest.approx(0.05)  # only what the cap leaves after the group step
