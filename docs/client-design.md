# Client design

The look and the interaction model for the Unity client. The mockups are a design canvas:
<https://claude.ai/artifact/X7BvrK2fMP9huCZ6DdqsKt> (private to the owner; open it with the
Artifact tool or ask for a share). The **Art style** page has the board, the inspect screen and
the card style sheet. The **UX flows** page has one frame per gesture. The protocol the client
talks is in [client-protocol.md](client-protocol.md).

Everything named here (aspects, keywords, card names) is a placeholder, like the rest of the game.

> **Rules v2 (2026-10-21).** The game follows Hearthstone-style rules
> ([technical-plan.md](technical-plan.md) section 2). The client shows:
> - **Hero portraits** with health out of 30. The enemy hero is an attack target.
> - **Mana crystals:** full / total, up to 10, refilled each turn.
> - **The Spare Spore:** a small button for the second player's one-off +1 mana.
> - **Units only attack:** drag an arrow from a unit to any enemy unit or the enemy hero. A unit that has attacked just loses its glow (no "Zz" since 2026-10-22, no dimming since 2026-10-31); a frozen one shows ice; a
>   hidden (Elusive) one can't be targeted by enemies.
> - **Subtitles** under card names.
>
> As built: each hero is a painted panel (`Art/Sprites/hero_opponent.png` top left,
> `hero_you.png` bottom left) with its mushroom character, the name on the green banner, a red
> health fill in the bar slot and the health left in the heart; deck and hand counts sit beside
> it. The enemy hero's whole panel is the `attack_hero` drop target, with a soft red glow while an
> arrow is out and the health it would have left, in gold, in the heart under the finger.
> Mana crystals are painted stones (`Art/Sprites/mana_full.png` / `mana_empty.png`) in a
> glass pill with a "4/6" count, the same for both players (one row of up to 10; yours under
> END TURN, the enemy's left of the help button); the ones a play would spend get a gold disc
> behind them. Above END TURN sit "TURN 6" between two faint rules and, when legal, the
> Spare Spore, a purple-rimmed button labelled with the action's text. Frozen units show ice and a ❄ over the art;
> hidden ones a lilac veil. Unit names leave the banner's right end to the power and health
> badges.

## Look

**Lantern** (chosen 2026-10-31, replacing the earlier Clash Royale-style chrome): smoked-glass
panels over the painted art, thin pale rims, and a teal light taken from the glowing caps in the
forest background. The painted pieces (card frame, hero panels, mana stones, the arena) carry the
fantasy; the chrome stays quiet and clean. The exploration canvas, with the two directions not
taken (Heartwood: wood and parchment; Field Journal: paper tags and wax seals), is
<https://claude.ai/artifact/1P5dgXmvijWPn852gzAhpK>.

- **Panels and pills** (`Ui.Panel`, `Ui.Pill`): glass `#091310` at ~80% with a 1.5 px rim in
  `#A0EBD7` at 30%; a tinted pill adds a faint wash and a rim in its colour.
- **Buttons** (`Ui.Button`): an opaque glass pill with round ends (`View/RoundEnds.cs` keeps the
  radius at half the height, in edit mode too), a rim and label in the accent, stronger on
  primary buttons (END TURN, PLAY, CONFIRM). No glow as standard: only END TURN glows, when
  nothing else is left to do. Pressed (`View/ButtonPress.cs`): the button sinks to 95% and its
  glass lights up in the rim's colour. No lip, no shine, no thick outline.
- **The client renders in linear colour space**, so translucent washes read much stronger than in
  a browser mockup: washes are 2–5% and filled shapes that sit on a glow are opaque.

| Token | Value |
|---|---|
| Shadow (text outlines, drop shadows) | `#06100D` |
| Night (camera, scrims) | `#0B1612` |
| Glass (panels, buttons) | `#091310` |
| Lantern (primary accent, playable glow) | `#7EF0D8`; its pale text `#E6FBF4` |
| Firefly (warm accent: callouts, choices, previews) | `#F4C76B` |
| Subtle text | `#A9C9BC` |
| Parchment text / bold on parchment | `#4A3726` / `#1C1209` |
| Card name ink | `#1C1209` (ParchmentBold) |
| Health | `#E8364F` |
| Stat above printed value | `#7CFF7C` |
| Stat below printed value | `#FF8A96` |
| Glows | playable `#7EF0D8`, selected `#FFE08A`, unusable `#F0A84A`, target `#FF6A5C` |
| HUD fade | the arena darkens to `#050C0A` at the top and bottom edges |

Aspect colours, one per `aspect_N`: Ember `#F0533A`, Bog `#2F86E8`, Moss `#43B04F`,
Meadow `#F5B52E`, Glow `#9152E0`, Frost `#22BCC9`. Card art uses the aspect colour as a radial glow.
The aspect names and the rest of the theme are in [theme.md](theme.md).

Fonts (OFL, in `TCGClient/Assets/Fonts`): **Marcellus SC** for titles, card and hero names and
button labels (so labels are written in title case: "End Turn"); **Outfit** for body text (500,
with `<b>` at 800 and darker on parchment, so bold keywords and lead-ins stand out) and for numbers
(800 with a thin dark outline). Outfit has no italic: subtitles use TMP's slant. The Outfit weights
are static instances cut from the variable font with fontTools.

## Layout

Landscape only, designed at 1280×720 (16:9). Wider phones get extra space at the sides.

| Area | Where |
|---|---|
| Opponent bar | top strip: the enemy hero panel with deck and hand counts beside it (left); mana crystals and the help button, with the DEV / GNN dev buttons under it (right); painted card backs (`Art/Sprites/card_back.png`), the size of your cards, hang 62 px in at top centre in a mirror of your hand's fan |
| Opponent units | one row near the top: cards at 96% of hand size, 14 px apart. Rows keep clear of only the HUD level with them (`BoardView.FreeSpan`): a crowded row first closes its gaps (down to 6 px), then moves right, off the enemy hero panel, and shrinks only if it still doesn't fit, so a full row of 7 stays full size at 1280 wide |
| Arena | the painted forest clearing (`Art/Sprites/game_background.jpeg`), scaled to cover the screen with its centre line on the divider between the unit rows (`View/BackgroundFit.cs`), under a dark fade at the top and bottom for the HUD |
| Your units | one centred row below the divider, the same size; the play zone that lights up for a drag is sized to a full row of 7 |
| Action log | a narrow strip down the left edge, between the heroes: the latest 6 actions as chips (the acting card's art, rimmed in its player's colour, with the damage it dealt or the mana it cost), newest on top. Tapping it opens the history: every action this game, grouped by turn, as the server's action text plus what its result did ("Enoki Postman took 2 damage. Porcini Chef took 1 damage.") (`Board/ActionLog.cs`) |
| Your hero | bottom left: your hero panel, with the deck count beside it |
| Your mana, END TURN | bottom right, from the bottom up: your mana pill, END TURN, the turn number |
| Hand | fanned along the bottom centre, partly off-screen |

## The card

One card design is used everywhere: 150×210 at 100% in hand, 86% on the field, about 2× when
inspected. Every card on the field shows its full text.

- **Frame:** painted art for units and actions alike, one per class: `Art/Sprites/card_frame_aspect_N.png`
  (Ember's charred wood, Bog's driftwood, Moss's stone, Meadow's straw, Glow's night wood, Frost's
  frozen pine), and the woodland frame `card_frame_action.png` (no stat badges painted on) for
  neutral cards. `CardView.ShowFrame` picks it from the card's aspect. The card art shows through
  the oval window. The builder places every part in the frame art's own pixels
  (`ClientAssetBuilder.FrameBox`), so every class frame keeps the neutral frame's layout: they
  were made by editing it in Gemini (prompts in `Tools/card_art/class_frames.md`) on a green
  screen, keyed by `Tools/cut_card_frames.py` from `ArtSource/ui/frame_<habitat>.jpeg`. That
  script then gives every frame, the neutral one too (from `ArtSource/ui/frame_neutral.png`), a
  shorter art window and a taller text box (`Tools/stretch_card_frames.py`: the window's height
  squashed by 160 px, the banner and tab moved up, the text box's plain middle stretched), so the
  text has room without new art; the builder's placements are the stretched frame's.
- **Card parts:** the attack badge, the defence shield and the job banner are cut from the
  green-screen sheet `ArtSource/ui/card_parts_sheet.jpg` by `Tools/cut_card_parts.py` into
  `Art/Sprites/card_attack.png`, `card_defence.png` and `card_job_banner.png`. The builder places
  each by its focus point (the disc, the shield's face, the banner's parchment) with
  `ClientAssetBuilder.PartBox`.
- **Cost:** on the frame's pink gem, top left.
- **Name:** inked in Marcellus SC on the banner under the art, thickened (face dilate 0.4, max 14.5 pt) with a faint parchment highlight below, since its hairlines vanish at card size; the subtitle goes on the small tab below it.
- **Text box:** most of the parchment's width, in dark brown, above the stat badges in the bottom corners. Keywords are bold and end with a full stop (`Guard.`); triggers are bold and end with a colon (`On play:`). Text is centred and auto-sizes (10 down to 5 pt) so the box never resizes. Vanilla cards show flavour text in italics.
- **Job:** on the wooden banner across the bottom edge, inked on its parchment. It auto-sizes (9 down
  to 4 pt) so long jobs and two jobs fit. Action cards show "Action" there.
- **Power:** on the gold disc of the sword badge, in the bottom-left corner beside the job banner,
  overlapping the card's edge.
- **Health:** on the red shield in the bottom-right corner at the same height, showing health
  *left* (damage lowers the number).
- The badges poke out past the card's sides, so units on the field sit 14 px apart.
- **Guard:** a unit in play with Guard gets a steel frame around the card
  (`Art/Sprites/guard_shield.png`, 1503×2000: 189×254 around the 150×210 card, its rounded
  top-left corner around the cost gem), and the keyword isn't written in its text box (the inspect
  screen still explains it). In hand it's written as usual. The frame slams down as the unit lands:
  from 1.4× and clear to full size, then the card gives a little. Without the art the builder falls
  back to the placeholder (`Tools/make_placeholder_sprites.py` → `Art/Generated/guard_shield.png`).

States:

| State | Shown as |
|---|---|
| Attacked (this turn) | no glow (units that can still attack glow); the art isn't dimmed and the card isn't tilted |
| Damaged | health number in red |
| Buffed / debuffed | stat number in green / red |
| Selected | lifted 10 px, gold glow |
| Target | red glow |
| Playable (in hand), or can still attack (your units) | teal glow hugging the card's outline (the frame, cost gem, badges and job banner: `Tools/make_card_glow.py` bakes it from the art into `Art/Generated/card_glow_unit.png` and `card_glow_action.png`; rerun it when the frame or part art changes), so it's clear which card in the fan it belongs to |
| Affordable but can't be played now (an action with nothing to target: `unusable`) | yellow glow; dropping it on the field, or PLAY on the inspect screen, shows the reason in a short popup |
| A "choose one" option with nothing to choose | its answer button is greyed out |
| END TURN with nothing else left to do | the button pulses with a teal glow |

## Interaction

Two gestures, matching Hearthstone:

- **Hand cards follow the finger** and drop onto a zone.
- **Units on the field stay put**; you drag an **arrow** from them to a target.

While dragging, every valid drop shows a flat rounded rectangle: faint for the other options,
bright in its action colour under the finger, with a label. Highlights come from the state's
`legal_actions`, so a zone only lights up if a matching action exists, and a drop sends
`act(index)` for that action.

| Gesture | Drop on | Action | Highlight |
|---|---|---|---|
| Drag a hand card | your side of the field | `play` | green zone, "Drop to play · N mana"; a light slot shows where it lands; the crystals it will spend are outlined |
| Drag an arrow from a unit | an enemy unit | `attack` | valid targets get red rings, others dim; the hovered one shows the result ("Defeated", "Takes 2") |
| Drag an arrow from a unit | the enemy hero | `attack_hero` | the hero panel glows red; the heart shows the health left, in gold |
| Mouse over a hand card | — | read it | the card rises straight and large (1.6×) above its slot; the slot under the mouse picks the card, so sliding along the fan reads each in turn |
| Hold a hand card (touch) | — | read it | after 0.25 s, or as soon as the finger slides sideways, the card under the finger shows large; sliding left and right reads the others; moving up 50 px plays the one showing (it follows the finger as a drag); letting go does nothing. A quick swipe straight up still plays at once |
| Tap any card | — | inspect | the card at ~2× with an explanation box per keyword; the card keeps its teal glow if it can be played or attack; hand cards also get a PLAY button, grey when not legal; from a hand card, ◀ ▶ arrows (or the ← → keys) step through your hand with a "3 / 7" count, greyed at either end; board cards have no arrows |

Rules behind the highlights (from `src/game/engine.py`): any enemy unit can be attacked, but
while the enemy has a Guard unit, attacks must go to one; hidden Elusive units can't be
attacked; a unit can attack once per turn, not on the turn it's played (unless it has Charge);
a card can be played if its cost is at most your mana and, for a unit, you have fewer than 7
in play. The client doesn't need any of this: the legal actions already say it.

The opponent's played card and each of their abilities that starts resolving are lifted from
where they are (their hand, or their unit on the board) and held large in the middle for 10
seconds (`GameController.ReadHold`), or until a tap; a unit then flies back to its place.
An action's result plays out in stages (the result's `stages`): what the action itself did
first (an attack's damage and defeats), then each ability it set off. Each stage's animations
finish before the next ability shows, so an on-defeat trigger is read only once the unit has
gone, and the game over screen waits for the last blow's animations.

Drag previews come from each legal action's server-side `preview`
([client-protocol.md](client-protocol.md)), so the client never computes a result itself.

## Built without a design (simple placeholders, same style)

- **Mulligan:** the hand large over a dimmed board; tap cards to put back (they darken, still opaque, with a
  PUT BACK badge; tap again to keep one), then CONFIRM. Picking is local: CONFIRM sends the
  whole choice at once (a `mulligan` act per card, then `keep_hand`). END TURN always reads
  END TURN and is greyed out during the mulligan, the opponent's turn and after the game.
- **Game over:** result, final hero health for both players, NEW GAME.
- **The opponent's cards, to read:** before an action's result plays out, the card the opponent
  played and each of their cards whose ability fires (on either player's action) is shown large in
  the middle ("Opponent plays" / "Opponent's ability") over a dimmed board for 3 s
  (`GameController.ReadHold`). A tap skips.
- **The opponent's turn:** one `ai_move` every 0.6 s. A played card flies in from their hand and an
  attack bashes into its target. Damage ("-2"), defeats, hero damage and card moves come from each
  action record's `result`.

- **Abilities** (milestone 3):
  - *Card text:* keywords first (`Guard.`, a granted one in green), then one paragraph per
    ability line. The lead-in is bold: a trigger up to its first comma
    (`When you play this unit,`). Choose-one
    options go on their own lines. Long text ends in "…" on the card; the inspect panel has it all.
  - *Action cards:* no power, health or crowns. Played by dragging onto the field; the card
    shows large in the middle while it resolves, then fades to the discard pile.
  - *Stats:* current values from the server, green above the printed value, red below.
  - *Choices:* yours only, as a banner with the source card's name and the ability text, so the
    choice keeps its context. It sits over the middle of the board, on the divider; the hand stays
    where it is, since a choice can pick a card in it. **Hide** on its top rim collapses it to a
    "Show choice" pill at the right end of the divider, to read the cards under it (a new choice
    opens again). The unit whose ability is asking glows gold. Cards that can be chosen get a gold ring and a
    "Tap a highlighted card" hint; Yes / No and choose-one options are buttons, the options with
    nothing to choose greyed out. The AI's choices show nothing: the spotlight already showed its card.
  - *Inspect:* a box per keyword with the server's reminder text, the full card text, and chips
    for attacked, fresh, damage, frozen and hidden.
  - *Feedback:* the cards in `result.abilities` pulse gold in order; healing, stat changes,
    granted keywords and hero damage float up from the card.
  - *Dev panel:* the DEV button, bottom left, starts a `scenario` from text such as
    `hand: C1-004; opponent_play: C1-018, C1-036 attacked; mana: 2; seed: 1`.
  - *GNN overlay:* the GNN button, under DEV, darkens the board and draws the server's `graph`
    over it: card nodes on their cards with each card's ability graph unfolded below, player
    nodes on the heroes, the global node halfway between them. Each node is a disc coloured by
    node type, with its embedding inside as a greyscale column (4 cells, light positive, dark
    negative, so the node colours stand out); edges
    are coloured by type, tapping a type in the legend hides it, and hovering a node lights its
    edges. A panel in the top right lists the legal actions by the
    network's probability (top 10), and the value, with the legend below it; hovering a row (tap to keep it) fades the other nodes
    and draws a line from each node the head reads, coloured by its slot in the head's input
    (policy: actor, target, context, option, global; value: global, you, opponent). Tapping a node opens a popup (`Board/GraphNodePopup.cs`, from the `graph_node`
    request) that draws, left to right, the node's named input features, the stages that make its
    first embedding (for a card: an MLP on the static features, the dynamic ones joined on, a
    linear projection), then a box per GNN layer between its vectors (16-number columns, each
    with its size), and the head slots that read the final one. Under the layers, a table of
    what each one takes in: per edge type a bar for the size of its message, and per neighbour
    the attention it gets (all that fit). Tapping a layer opens a second popup on
    top (`Board/GraphLayerPopup.cs`, the `graph_layer` request) with the layer's maths for that node:
    a lane per edge type with the query, each neighbour's embedding and value, score and attention
    per head, and the message; then the messages added, ReLU, the input added back, and LayerNorm. It refreshes after every state while open
    (`Board/GraphOverlay.cs`).

## Help screen

Mockup: the canvas's UX flows page, artboard "6 · Help: how to read a card". A blue **?** button
(44 px, top right; the enemy's mana sits to its left) opens it over the dimmed board; the red ✕
or a tap outside closes it. Built in `Board/HelpView.cs`; the button in `ClientAssetBuilder`.

- **How to read a card:** the real card prefab at 2×, showing a unit from the loaded set (one with
  a keyword, ability text and a subtitle if there is one). Gold callouts with leader lines: Cost,
  Name, Attack on the left; Rules text, Health, Job on the right. Their targets are worked out
  from the card's own parts (`CardView.CostGem`, `NameText`, `BodyText`, `PowerIcon`, `HealthIcon`,
  `TraitTag`), so they follow layout changes: Attack ends on the gold disc, Health on the shield's
  face, Job on the banner's parchment. The card doesn't show its class, so there's no class
  callout; the Classes column lists them.
  Three notes under the card: green / red numbers, no attacking on the turn a unit is played
  (unless Charge), Frozen units skip their next attack.
- **Keywords:** a box per keyword from `card_set`'s `keywords` (numbered ones as "Duelist +N").
- **Classes:** the six habitats and Neutral, with names and one-line descriptions from
  `card_set`'s `aspects`; the colours are the client's (Neutral is `#8A93AD`).

## Not designed yet
- Phone sizes: board text is ~9 px at 86%, readable on tablets and desktop but small on phones.
