# Class card frames: Gemini prompts

One frame per class (habitat); neutral cards keep the woodland frame,
`ArtSource/ui/frame_neutral.png` (unstretched; the client's `card_frame_action.png` is it after
`Tools/stretch_card_frames.py`).

**How to use.** Start a new Gemini chat for each class, attach `ArtSource/ui/frame_neutral.png`, and paste
that class's prompt on its own. Each prompt is complete: one class per request, so Gemini makes one
full-size card rather than a sheet of them.

`ClientAssetBuilder.FrameBox` places the cost, name, subtitle, text, job banner and stat badges in
the frame's own pixels, so every class frame must keep the reference's layout exactly. The stat
badges and the job banner cover the bottom corners and the bottom edge, so decorations go on the
top and sides only.

Save each result as `ArtSource/ui/frame_<habitat>.jpeg` (`frame_ember.jpeg`, …) and run
`Tools/cut_card_frames.py`, which keys the green screen into `Assets/Art/Sprites/card_frame_aspect_N.png`
and gives every frame its shorter window and taller text box; then rebuild the client assets. Check
each result by laying it over `frame_neutral.png` (the unstretched one) at 50%
opacity: the window, banner and text box edges must line up. (Frost's first, white-birch version had
no contrast; the prompt below is the dark pine one that worked.)

The cost gem stays the same pink gem in a grey stone setting on every class, so mana reads the same
everywhere; the class shows in the border around it.

---

## Ember (`aspect_1`, `#F0533A`): burn, spells and aggro

```text
Edit the attached trading card frame into a fire-themed version. Make exactly one card, filling the image, at the same resolution and 2:3 portrait aspect ratio as the attached image. Trace the attached image's shapes exactly.

Keep exactly as in the attached image, same size, shape and position:
- the outer silhouette, a rounded rectangle
- the oval art window
- the pink gem in its grey stone setting at the top left
- the flat, straight name banner under the window (a straight band, not a curled ribbon)
- the small tab at the top of the text box, and the large text box

Change only the material of the border and its decorations: the border is charred, blackened wood from a burnt woodland, with thin cracks glowing orange-red like embers underneath and fine grey ash on the ledges. Two or three small scarlet toadstools with white spots grow from the top edge and the upper sides. Palette: charcoal, ember orange and fiery red (#F0533A), with warm light catching the edges.

Rules:
- The name banner, the tab and the text box are blank, light parchment exactly like the attached image. There are no words, letters or numbers anywhere in the image.
- Decorations sit on the border, on the top edge and the upper half of the two sides only. Nothing covers the banner, the tab, the text box or the window. Nothing sticks out past the outer silhouette.
- The bottom corners and the bottom edge stay plain charred wood with no decorations.
- No smoke, sparks, glitter, glow or anything floating in the air.
- Everything outside the card and inside the oval window is flat, pure green (#00FF00), with no shadow or glow on it.

Painted, highly rendered fantasy card-game style, matching the attached image's style and lighting.
```

## Bog (`aspect_2`, `#2F86E8`): control and spells

```text
Edit the attached trading card frame into a rainy-marsh version. Make exactly one card, filling the image, at the same resolution and 2:3 portrait aspect ratio as the attached image. Trace the attached image's shapes exactly.

Keep exactly as in the attached image, same size, shape and position:
- the outer silhouette, a rounded rectangle
- the oval art window
- the pink gem in its grey stone setting at the top left
- the flat, straight name banner under the window (a straight band, not a curled ribbon)
- the small tab at the top of the text box, and the large text box

Change only the material of the border and its decorations: the border keeps the attached image's rounded shape but is made of weathered, rain-soaked driftwood, dark and glossy, with raindrops beading on it. A few thin reeds and cattails lie flat along the two sides, tied with twine, staying within the border. One small lily pad rests on the top edge and a tiny snail shell sits on the top right corner. Palette: slate, deep teal and rain blue (#2F86E8), cool and a little mysterious, with a wet sheen on the wood.

Rules:
- The name banner, the tab and the text box are blank, light parchment exactly like the attached image. There are no words, letters or numbers anywhere in the image.
- Decorations sit on the border, on the top edge and the upper half of the two sides only. Nothing covers the banner, the tab, the text box or the window. Nothing sticks out past the outer silhouette.
- The bottom corners and the bottom edge stay plain driftwood with no decorations.
- No falling rain, splashes, mist or anything floating in the air.
- Everything outside the card and inside the oval window is flat, pure green (#00FF00), with no shadow on it.

Painted, highly rendered fantasy card-game style, matching the attached image's style and lighting.
```

## Moss (`aspect_3`, `#43B04F`): growth and fortress

```text
Edit the attached trading card frame into an ancient-forest version. Make exactly one card, filling the image, at the same resolution and 2:3 portrait aspect ratio as the attached image. Trace the attached image's shapes exactly.

Keep exactly as in the attached image, same size, shape and position:
- the outer silhouette, a rounded rectangle
- the oval art window
- the pink gem in its grey stone setting at the top left
- the flat, straight name banner under the window (a straight band, not a curled ribbon)
- the small tab at the top of the text box, and the large text box

Change only the material of the border and its decorations: the border is old, weathered grey stone wrapped in thick, gnarled roots, with cushions of deep, dark forest-green moss and patches of pale lichen. A few small fern fronds lie flat against the top edge and a small cluster of brown bracket fungi grows from the upper right side. It feels old, solid and protective, like a ruin the forest has grown over. Palette: dark mossy green (#43B04F and darker), grey stone and dark bark brown. Keep every green dark and muted, never a bright yellow-green.

Rules:
- The name banner, the tab and the text box are blank, light parchment exactly like the attached image. There are no words, letters or numbers anywhere in the image.
- Decorations sit on the border, on the top edge and the upper half of the two sides only. Nothing covers the banner, the tab, the text box or the window. Nothing sticks out past the outer silhouette: no fern curls or roots poking out.
- The bottom corners and the bottom edge stay plain stone and moss with no decorations.
- Nothing floating in the air.
- Everything outside the card and inside the oval window is flat, pure green (#00FF00), with no shadow on it.

Painted, highly rendered fantasy card-game style, matching the attached image's style and lighting.
```

## Meadow (`aspect_4`, `#F5B52E`): swarm and growth

```text
Edit the attached trading card frame into a sunny-farm-meadow version. Make exactly one card, filling the image, at the same resolution and 2:3 portrait aspect ratio as the attached image. Trace the attached image's shapes exactly.

Keep exactly as in the attached image, same size, shape and position:
- the outer silhouette, a rounded rectangle
- the oval art window
- the pink gem in its grey stone setting at the top left
- the flat, straight name banner under the window (a straight band, not a curled ribbon)
- the small tab at the top of the text box, and the large text box

Change only the material of the border and its decorations: the whole border, all the way round and evenly on both sides, is woven golden wicker and bundled straw tied with twine. A few ears of wheat lie flat along the upper sides, staying within the border, and a few small wildflowers (daisies, buttercups, a sprig of clover) are tucked into the weave at the top. Warm, cheerful harvest-time light. Palette: honey gold (#F5B52E), straw yellow and warm brown, with touches of white and soft pink from the flowers.

Rules:
- The name banner, the tab and the text box are blank, light parchment exactly like the attached image. There are no words, letters or numbers anywhere in the image.
- Decorations sit on the border, on the top edge and the upper half of the two sides only. Nothing covers the banner, the tab, the text box or the window. Nothing sticks out past the outer silhouette: no wheat or flowers poking out.
- The bottom corners and the bottom edge stay plain wicker with no decorations: no mushrooms or flowers there.
- No pollen, petals or anything floating in the air.
- Everything outside the card and inside the oval window is flat, pure green (#00FF00), with no shadow on it.

Painted, highly rendered fantasy card-game style, matching the attached image's style and lighting.
```

## Glow (`aspect_5`, `#9152E0`): aggro and swarm

```text
Edit the attached trading card frame into a night-forest version. Make exactly one card, filling the image, at the same resolution and 2:3 portrait aspect ratio as the attached image. Trace the attached image's shapes exactly.

Keep exactly as in the attached image, same size, shape and position:
- the outer silhouette, a rounded rectangle
- the oval art window
- the pink gem in its grey stone setting at the top left
- the flat, straight name banner under the window (a straight band, not a curled ribbon)
- the small tab at the top of the text box, and the large text box

Change only the material of the border and its decorations: the border is smooth, dark indigo-stained wood, moonlit. Soft, organic threads of faint violet light run through the wood like fungal roots (rounded, branching and gentle, not jagged like lightning). Two small clusters of tiny glowing mushrooms grow on the upper left and upper right sides, and two or three fireflies rest on the top edge. Palette: midnight navy, violet (#9152E0) and soft cyan, with the light coming from the mushrooms themselves and staying on the wood.

Rules:
- The name banner, the tab and the text box are blank, light parchment exactly like the attached image. There are no words, letters or numbers anywhere in the image.
- Decorations sit on the border, on the top edge and the upper half of the two sides only. Nothing covers the banner, the tab, the text box or the window. Nothing sticks out past the outer silhouette.
- The bottom corners and the bottom edge stay plain dark wood with no decorations: no mushrooms there.
- No sparkles, glitter, flying fireflies, halos or anything floating in the air.
- Everything outside the card and inside the oval window is flat, pure green (#00FF00), with no shadow or glow on it.

Painted, highly rendered fantasy card-game style, matching the attached image's style and lighting.
```

## Frost (`aspect_6`, `#22BCC9`): fortress and control

```text
Edit the attached trading card frame into a winter-wood version. Make exactly one card, filling the image, at the same resolution and 2:3 portrait aspect ratio as the attached image. Trace the attached image's shapes exactly.

Keep exactly as in the attached image, same size, shape and position:
- the outer silhouette, a rounded rectangle
- the oval art window
- the pink gem in its grey stone setting at the top left
- the flat, straight name banner under the window (a straight band, not a curled ribbon)
- the small tab at the top of the text box, and the large text box

Change only the material of the border and its decorations: the border is dark blue-grey pine wood, glazed with clear ice, with white frost feathering along its edges and a thin line of snow lying on the top edge, inside the outline. A small sprig of pine needles and one tiny white snowcap mushroom sit on the upper right, inside the border. No icicles. The frame is darker than the parchment so the two stand apart, and the parchment stays the same warm tan as the attached image, with no frost on it. Palette: deep slate blue, glacier cyan (#22BCC9) highlights and white frost.

Rules:
- The name banner, the tab and the text box are blank, light parchment exactly like the attached image. There are no words, letters or numbers anywhere in the image.
- Decorations sit on the border, on the top edge and the upper half of the two sides only. Nothing covers the banner, the tab, the text box or the window: no icicles under the banner. Nothing sticks out past the outer silhouette: no snow overhang.
- The bottom corners and the bottom edge stay plain frosted birch with no decorations: no pine or mushrooms there.
- No falling snow, snowflakes or anything floating in the air.
- Everything outside the card and inside the oval window is flat, pure green (#00FF00), with no shadow on it.

Painted, highly rendered fantasy card-game style, matching the attached image's style and lighting.
```
