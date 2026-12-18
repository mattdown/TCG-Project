"""The card lab's data: what its pages and the card generation visualiser are built from."""
from pathlib import Path

from card_lab import run
from src.cards.abilities import render


def test_card_lab_data():
    data = run(seed=3, count=30, jobs=6, action_share=0.25, vanilla_share=0.1, keyword_share=0.3, variety=2)
    assert len(data["kept"]) == 30
    for a in data["attempts"]:
        assert a["checks"][0]["test"] == ("grammar" if a["tree"] else "card")
        assert (a["card"] is None) == (a["stopped_at"] in ("grammar", "quality", "card"))
    kept = [data["attempts"][i] for i in data["kept"]]
    assert all(a["card"]["traits"][0] in data["job_list"] for a in kept if a["card"]["type"] == "unit")
    assert {a["kind"] for a in kept} >= {"vanilla", "keywords", "on_resolve"}
    assert all(a["card"]["aspect"] is None for a in kept if a["kind"] in ("vanilla", "keywords"))
    ability = next(a for a in kept if a["tree"])
    assert render(ability["tree"], ability["card_type"])



def test_card_lab_default_batch_has_art():
    """The default seed is the saved set's, so the lab opens on cards with painted art, and an export bakes it in."""
    from card_lab import ART, DEFAULTS, PAGE, art_keys, bake
    data = run(**DEFAULTS | {"count": 5})
    keys = {data["attempts"][i]["card"]["art"] for i in data["kept"]}
    assert all((ART / "cards" / f"{k}.webp").exists() for k in keys)
    html = bake(PAGE, data, art_keys(data))
    assert "<!--" + "CARD_ART-->" not in html and all(f'"{k}": "data:image/webp' in html for k in keys)

def test_visualiser_shows_the_set_with_art():
    """The visualiser's cards are the saved set's, so each one has the art painted for it."""
    from card_generation_visualiser import ART, SET_SIZE, pool_data
    from src.cards.schema import load_card_set
    saved = load_card_set(Path(__file__).parents[2] / "PythonServer" / "cardsets" / f"set_{SET_SIZE}.json").cards
    cards = pool_data(5)["cards"]
    assert [c["number"] for c in cards] == [1, 2, 3, 4, 5]
    assert [c["kept"]["card"]["name"] for c in cards] == [c.name for c in saved[:5]]
    assert all("trace" in c["kept"] and (ART / "cards" / f"{c['art']}.webp").exists() for c in cards)


def test_gnn_visualiser_reads_the_encoder():
    """The focus card's features are the encoder's own numbers, and it has neighbours of each edge type shown."""
    import pytest
    from gnn_visualiser import MODEL, graph_data
    if not MODEL.exists():
        pytest.skip("needs the trained model (models/ is gitignored)")
    data = graph_data()
    assert len(data["embedding"]["encoded"]) == len(data["embedding"]["projected"]) == data["embedding"]["hidden"]
    focus = data["nodes"][data["focus"]]
    assert focus["type"] == "card" and [f["value"] for f in data["features"]] == focus["vector"]
    assert all(r["value"] in (0.0, 1.0) for r in data["features"] if r["rule"] == "1 if yes")
    types = {e["type"] for e in data["edges"] if data["focus"] in (e["src"], e["dst"])}
    assert types == {"belongs_to", "faces", "part_of", "matches"}


def test_design_loop_shows_cards_with_art():
    """The loop's cards are the saved set's, so each one has its painted art baked in."""
    from card_lab import ART
    from design_loop import loop_data
    data = loop_data()
    cards = [*data["fan"], data["tuned"]]
    assert all(c["card"]["text"] or c["kind"] in ("vanilla", "keywords") for c in cards)
    assert all((ART / "cards" / f"{c['art']}.webp").exists() for c in cards)
    assert data["tuned"]["card"]["type"] == "unit"


def test_describe_gives_a_page_a_summary():
    """Pages draw everything with script, so each carries a plain-text summary for crawlers and no-JS readers."""
    from card_lab import describe
    html = describe("<html><head><title>Old</title></head><body><script>x()</script></body></html>",
                    "Card Lab", 'Cards & "draws" <thrown away>')
    assert "<title>Card Lab</title>" in html and "Old" not in html
    assert '<meta name="description" content="Cards &amp; &quot;draws&quot; &lt;thrown away>">' in html
    assert html.index("<noscript>") > html.index("<script>") and html.endswith("</noscript>\n</body></html>")


def test_card_explorer_shows_every_card_and_what_repricing_changed():
    """Every card of the set, with its class's styles; with a before set, only changed cards carry their old numbers."""
    from card_explorer import PAGE, explorer_data
    from card_lab import bake
    from src.cards.generate import generate_card_set
    from src.cards.reprice import reprice
    cards = generate_card_set(120, seed=5, classes=True, prefix="T")
    repriced, changes = reprice(cards, {"unit, deal_damage": 6.0, "action, draw": 4.0})
    data = explorer_data(repriced, cards)
    assert [c["id"] for c in data["cards"]] == [c.id for c in cards.cards]
    assert {c["id"] for c in data["cards"] if "before" in c} == {ch.card for ch in changes}
    assert all(len(k["styles"]) == 2 for k in data["classes"])
    assert all(c["text"] for c in data["cards"] if c["kind"] not in ("vanilla", "keywords"))
    assert any(not c["aspect"] for c in data["cards"] if c["type"] == "action")  # neutral staples (since 2026-12-08)
    html = bake(PAGE, data, set())
    assert "window.LAB_DATA" in html and "<!--" + "CARD_KIT-->" not in html


def test_card_explorer_shows_each_class_s_best_deck_from_a_metagame_table():
    """Decks come with copies, win rate against the table and mix share; a class's best deck is the one the
    mix plays most, not its highest win rate."""
    import random

    import pytest
    from card_explorer import explorer_data
    from src.cards.generate import generate_card_set
    from src.deck_search.map_elites import deck_of
    from src.game.decks import deck_class, random_deck
    cards = generate_card_set(200, seed=5, classes=True, prefix="T")
    rng = random.Random(0)
    decks = [deck_of(random_deck(cards, rng)) for _ in range(4)]
    classes = [deck_class([cards[i] for i in d]) for d in decks]
    table = [[0.5, 0.7, 0.6, 0.4], [0.3, 0.5, 0.5, 0.5], [0.4, 0.5, 0.5, 0.6], [0.6, 0.5, 0.4, 0.5]]
    data = explorer_data(cards, decks={"decks": decks, "table": table, "mix": [0.1, 0.6, 0.0, 0.3]})["decks"]
    assert len(data) == 4 and all(sum(d["cards"].values()) == d["size"] == len(decks[0]) for d in data)
    by_mix = {}
    for k, a in enumerate(classes):
        if a not in by_mix or [0.1, 0.6, 0.0, 0.3][k] > [0.1, 0.6, 0.0, 0.3][by_mix[a]]:
            by_mix[a] = k
    assert sorted(d["share"] for d in data if d["best"]) == sorted([0.1, 0.6, 0.0, 0.3][k] for k in by_mix.values())
    assert {round(d["win"], 3) for d in data} == {0.55, 0.45, 0.5}
    with pytest.raises(ValueError):
        explorer_data(cards, decks={"decks": [["X-1"] * 30], "table": [[0.5]]})
    assert explorer_data(cards, decks={"decks": decks, "table": table})["decks"][0]["share"] > 0  # no mix: its equilibrium
