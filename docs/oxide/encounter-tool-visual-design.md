# Encounter and Dex tool: visual design

Project: Platinum Oxide. Written 2026-09-22. Status: v1.1, palette decided; built and signed off by Ian on 2026-09-22, and updated for the redesign of 2026-09-29 (the build plan's item 46).

This document covers how the tool looks: color, type, spacing, both themes, and each component. What the tool does is in `encounter-tool-design.md`, and what already exists is in the build plan's M4 and M8 entries. Nothing here changes behavior, an API, or a test's expectations. It was written against the `worktree-encounter-step0` branch as of 2026-09-22, where the Dex view (M8 D1 to D3) then lived; both are on `oxide` now.

Palette: B, Lake Guardians (Azelf teal for odds, Mesprit pink for place, Uxie gold for the number to act on), chosen by Ian on 2026-09-22 from the four options in the palette preview (`palette-options.html`, sent in that day's Cowork chat).

## 0. What changes and what stays

The layout, every interaction, and the existing color logic stay. The M4 design pass settled on one hue per meaning and on drawing anything caught as absence, and both rules carry over unchanged. What changes is the palette (teal, pink and gold replacing teal and ochre), a dark theme beside the light one, a pixel display face for the tool's identity, color on type chips and gym splits, and more presence on the Dex species page.

The tool's constraints still hold: no CDN, no npm, no build step, a stdlib server. The only binaries are the font files in `ui/fonts/`, committed with their licences (since the redesign, seven files and about 120 KB, `ui/fonts/README.md`).

Browser policy: the current Chrome or Edge on Ian's Windows desktop. `light-dark()` (Chrome and Edge 123 and later) is used without a fallback.

## 1. Principles

These decide every case the component list does not cover.

1. Each hue has one meaning. Teal is probability mass: odds, ladder segments, a passing game metric. Pink is place: the selected area, the active tab, the species being viewed, a hidden ability. Gold is the one number worth acting on: the uplift headline and the best rung of the ladder. Red is a lint error and nothing else, and orange-brown is a lint warning.
2. Anything caught is drawn as absence. A caught or duped species is hatched, faded or struck through, and never gets a color of its own.
3. The eighteen type colors appear only on type chips and on gym-split tags, which borrow the leader's type. Kept to those two places, an eighteen-color set cannot compete with the five meanings above.
4. The pixel face is for identity. It sets the title, the view tabs, the uplift headline and the dex number, while anything read or compared stays in the sans or the tabular mono.
5. Each view has one loud element: the repel ladder on Tables, the sprite on Dex.

## 2. Color tokens

All colors live in one new file, `tools/oxide/encounters/ui/theme.css`, as custom properties on `:root`, each written once with `light-dark()`. No hex value appears anywhere else in the page or its scripts.

| Token | Used for | Light | Dark |
|---|---|---|---|
| `--ground` | Page and centre-column background | #EEF4F3 | #0F1C1E |
| `--panel` | Side columns, header, menus, inputs | #FAFCFC | #142627 |
| `--sunken` | Hover, tracks, tags, hatching | #E1EBEA | #1B3032 |
| `--rule` | Borders and dividers | #C9D8D6 | #294446 |
| `--ink` | Body text | #172524 | #E3EEED |
| `--dim` | Secondary text and labels | #536667 | #93AAA9 |
| `--faint` | Caught rows, disabled text, placeholders | #7A9191 | #5A7272 |
| `--mass` | Odds, passing metrics, focus ring | #1B7879 | #4CC3C0 |
| `--on-mass` | Text on a `--mass` fill | #FFFFFF | #0E1819 |
| `--place-bg` | Selected row, active tab fill | #F8D7E3 | #3B2230 |
| `--place-ink` | Selected row bar, active tab text, "Oxide" in the title | #A33E63 | #F6A9C6 |
| `--act` | Uplift headline, best rung, planner percentages | #926C0E | #E6BD55 |
| `--warn` | Lint warnings | #B35E17 | #E89250 |
| `--error` | Lint errors, a failing game metric | #A02433 | #F06B78 |
| `--stat-0` to `--stat-4` | Stat bands, low to high | pink-red to teal | same |

The ladder alternates teal and pink so that neighbouring species separate at a glance without either hue meaning anything new. The stat bands run warm to cool, which the type-matchup grid in section 7 reuses: warm is bad for the species, cool is good for it.

**Dim, a third theme (Ian, 2026-09-28).** Between Dark and Light for brightness, on the same scheme: the dark theme on a cyan ground, not a new palette. The first version was a soft teal-grey; Ian asked for more of a cyan, so the surfaces are one clearer blue-green hue (189 degrees, the ground at saturation 0.40), a touch brighter. theme.css defines Dim as a `:root[data-theme="dim"]` block over the dark values, and theme.js sets the attribute when it is pinned. The theme button steps through the three looks and back to following Windows, skipping the pin that would look the same as Windows. Dim redefines only these tokens, each meaning a little lighter in its own hue so it keeps 4.5:1 on the cyan:

| Token | Dim |
|---|---|
| `--ground` / `--panel` / `--sunken` / `--rule` | #204E56 / #26565E / #2D5C65 / #427B85 |
| `--ink` / `--dim` / `--faint` | #F2F7F6 / #C4D3D2 / #A0B5B4 |
| `--mass` / `--on-mass` | #7FDFDC / #1B2627 |
| `--place-bg` / `--place-ink` | #563E4B / #FAC0D5 |
| `--act` / `--warn` / `--error` | #EFCB70 / #F9C197 / #FDBAC0 |

A type chip mixes 25% of its type into the panel in Dim, against 34% in Dark, so ink stays at 5:1 on the palest types, Ice and Electric. The lowest text pairing is error on the panel at 5.5:1, and every meaning keeps 4.7:1 or better on a sunken well. test_m4 holds the Dim values to WCAG's ratios, reading the chip mix from the page.

The light values are slightly darker than the ones in `palette-options.html`. The preview's light-mode secondary text, faint text, pink ink and gold missed WCAG AA by a few tenths, and were darkened in small steps until every pairing in section 10 passed.

```css
:root {
  color-scheme: light dark;
  --ground: light-dark(#EEF4F3, #0F1C1E);
  --panel: light-dark(#FAFCFC, #142627);
  --sunken: light-dark(#E1EBEA, #1B3032);
  --rule: light-dark(#C9D8D6, #294446);
  --ink: light-dark(#172524, #E3EEED);
  --dim: light-dark(#536667, #93AAA9);
  --faint: light-dark(#7A9191, #5A7272);
  --mass: light-dark(#1B7879, #4CC3C0);
  --place-bg: light-dark(#F8D7E3, #3B2230);
  --place-ink: light-dark(#A33E63, #F6A9C6);
  --act: light-dark(#926C0E, #E6BD55);
  --warn: light-dark(#B35E17, #E89250);
  --error: light-dark(#A02433, #F06B78);
  --on-mass: light-dark(#FFFFFF, #0E1819);
  --stat-0: light-dark(#D0708F, #E07A9A);
  --stat-1: light-dark(#D9A35B, #E6AA62);
  --stat-2: light-dark(#C9B85A, #D7C765);
  --stat-3: light-dark(#5AB0AE, #7ED8D5);
  --stat-4: light-dark(#1C7C7D, #4CC3C0);
  accent-color: var(--mass);              /* native checkboxes and radios */
  scrollbar-color: var(--faint) var(--panel);
}
```

### Type colors

These are the usual community values. Chips blend them into the panel rather than using them at full strength, so the ink text stays readable on all eighteen: the lowest contrast is 10.5 to 1 in light mode (Fighting) and 5.7 to 1 in dark (Electric).

| Type | Hex | Type | Hex | Type | Hex |
|---|---|---|---|---|---|
| Normal | #A8A77A | Fighting | #C22E28 | Bug | #A6B91A |
| Fire | #EE8130 | Poison | #A33EA1 | Rock | #B6A136 |
| Water | #6390F0 | Ground | #E2BF65 | Ghost | #735797 |
| Electric | #F7D02C | Flying | #A98FF3 | Dragon | #6F35FC |
| Grass | #7AC74C | Psychic | #F95587 | Dark | #705746 |
| Ice | #96D9D6 | Steel | #B7B7CE | Fairy | #D685AD |

The chip rule. `light-dark()` accepts only colors, so the blend strength cannot be a token of its own; the rule wraps two `color-mix()` calls instead:

```css
.chip {
  --t: var(--type-normal);                /* set per chip, e.g. style="--t: var(--type-fire)" */
  background: light-dark(color-mix(in srgb, var(--t) 24%, var(--panel)),
                         color-mix(in srgb, var(--t) 34%, var(--panel)));
  border: 1px solid color-mix(in srgb, var(--t) 60%, var(--panel));
  color: var(--ink);
  border-radius: 999px; padding: 0 7px; font-size: 11.5px; font-weight: 600;
}
```

Declare the eighteen as `--type-<name>` in `theme.css`. They are the same in both themes.

### Gym splits

Split tags take the leader's type through the chip rule, so the area list reads as the game's progression at a glance.

| Split | Type | Split | Type |
|---|---|---|---|
| Roark | Rock | Byron | Steel |
| Gardenia | Grass | Candice | Ice |
| Maylene | Fighting | Volkner | Electric |
| Wake | Water | League | Dragon (Cynthia's Garchomp) |
| Fantina | Ghost | Post | plain tag, no type |

## 3. Light, dark and the toggle

The page follows Windows by default and offers a toggle for the moments it should not.

1. `index.html` gets `<meta name="color-scheme" content="light dark">` in its head, before any stylesheet.
2. `theme.css` sets `color-scheme: light dark` on `:root` and never pins it there. With JavaScript off, the page still follows the system.
3. A small `ui/theme.js`, loaded as an ordinary blocking script in the head (not a module, not `defer`), reads `localStorage["oxide-color-scheme"]` and, if it holds `light` or `dark`, writes that into the meta tag before first paint. Wrap every storage read and write in try/catch; an empty or throwing store means "follow the system".
4. The switch is four buttons at the right end of the header (Ian, 2026-09-29, the redesign): Dark, Dim and Light pin that look, so if Windows later switches the page stays where Ian put it, and Auto follows Windows again. The one in force is marked, and the marks update from a `matchMedia("(prefers-color-scheme: dark)")` change listener. Until then it was one button that stepped through the looks, which theme.js still wires on any page marked `data-theme-toggle`.
5. The theme preference is per browser and belongs in `localStorage`. It is the one piece of state that should not go through the server the way the caught list does.

## 4. Typography

| Role | Face | Size | Weight |
|---|---|---|---|
| Title "Platinum Oxide" | Silkscreen | 16px | 400 |
| View tabs, time-of-day tabs | Silkscreen | 13px | 400 |
| Uplift headline | Silkscreen | 28px | 400 |
| Dex number | Silkscreen | 16px | 400 |
| Area or species name | sans | 18px (22px on the species page) | 650 |
| Centre column body | sans | 15.5px | 400 |
| Base body | sans | 13.5px | 400 |
| Section labels, captions | sans | 12.5px | 600 labels, 400 captions |
| Meta and tags | sans | 11.5px | 400 |
| Every aligned number | mono, tabular figures | size of its context | 400 or 600 |

The 15.5px centre column is Ian's M4 request and stays.

Changed 2026-09-22 at Ian's request: every size in this table is 2.5px larger in
the build (base 16px, centre 18px, title 18.5px), the left column is 460px, and
the slot table's party icons are 64px in 68px rows. "What a player meets" sits
beside the slot table without a heading, and the slot table no longer has a real
odds column. The build plan's entry for that date has the details.

Stacks, since the redesign (Ian, 2026-09-29): sans is `"Atkinson Hyperlegible", system-ui, "Segoe UI Variable", "Segoe UI", sans-serif`; mono is `"JetBrains Mono", ui-monospace, "Cascadia Mono", Consolas, monospace` with `font-variant-numeric: tabular-nums`; the pixel face is Silkscreen.

### The pixel face

Silkscreen since the redesign (Ian, 2026-09-29), in place of Pixelify Sans: SIL Open Font License 1.1, one weight, latin subset, from the fontsource 5.3.0 package, shipped as `ui/fonts/Silkscreen-400-latin.woff2` with its licence beside it, like the sans and the mono (`ui/fonts/README.md`). It is declared for weights 400 to 700, so the browser draws it as it is where the page asks for 600, and with `font-display: block`: the files are local and small, and a swap would make the page jump. Python's `mimetypes` already maps `.woff2` to `font/woff2`, so `server.py` needs no change.

The latin subset covers digits, `%`, `×` and A to Z, which is everything the pixel roles print. A species name with a symbol (Nidoran♀) never appears in the pixel face; if one ever does, the browser falls back per glyph, which is acceptable. Pixel faces smear at some sizes: check the four pixel sizes above at Ian's Windows display scaling and move any that look soft by one pixel.

## 5. Layout and spacing

Keep the grid exactly as it is: a 44px header, then three columns of 420px, `minmax(520px, 1fr)` and 400px, on both views. The side columns are `--panel` and the centre is `--ground`, so the centre reads as the work surface inside a frame.

Spacing uses 4, 8, 12, 16 and 24px and nothing between. Radii are 3px for controls and tags, 999px for chips, and 6px for the dex sprite stage. Borders are 1px `--rule` everywhere.

| Element | Height |
|---|---|
| Header | 44px |
| Area list row | 44px (two lines) |
| Slot table row | 36px (fits a 32px party icon) |
| Dex list row | 36px |
| Ladder bar | 22px |
| Stat bar | 9px |

The header runs left to right: title, view tabs, the game-metric strip (wraps if it must), a flexible gap, the checkout name in faint mono, the theme switch.

## 6. Tables view

Since 2026-12-22 this view shows what helps while playing and nothing else (Ian: "have the right panel be items only and the rest can go"). Gone from the page: the header's row of table metrics, the area's description and its band and archetype tags, the lint dots and the Problems sort, and from the right column the repel headline and ladder, what is still needed, the planner, the shape and the findings. The command line still gives them (`cli report`, `plan`, `lint`). "Caught" and its reset sit in the area list's sort bar.

### Area list

Hover is `--sunken`. The selected row gets `--place-bg` with a 3px inset bar of `--place-ink` on its left edge. The four-step progress fade stays. The split moves out of the "· Roark" suffix into a split tag. When an area has a recorded catch, its 32px party icon leads the encounter column; the M8 note held icons back from this list because most rows would be blank, and drawing one only where a catch exists answers that.

### Buttons and tabs

Resting buttons are `--panel` with a `--rule` border. Every "on" state (sort bar, Grass/Surf/rod tabs, Morning/Day/Night, the view tabs) becomes `--place-bg` fill with `--place-ink` text and border. Today these fill with teal; under the new rules teal is reserved for mass, and "which one am I on" is place.

### Slot table

36px rows, 32px icons with `image-rendering: pixelated`, no zebra striping, `--sunken` on hover. A caught row turns `--faint`, strikes the name, and drops the icon to 35% opacity. Rate is `--dim` mono; real odds are `--ink` mono. Level inputs are mono.

### Inputs and combobox

`--panel` background, `--rule` border, 3px radius. Focus is a 2px `--mass` outline offset by 1px. The combobox menu is `--panel` with a `--mass` border and a soft shadow, using `light-dark(rgba(20,40,40,.16), rgba(0,0,0,.5))` for its color.

### Encounter block

(top right of the centre column). Label in `--dim` 12.5px; the caught species in sans 600 24px, with its 32px icon before it.

### Items

The right column holds what there is to pick up in the area (Ian, 2026-12-22): balls, hidden items, gifts, optional trainers' rewards and the TMs a counter sells once, each with a box to tick. Under a name go the field moves the item needs, outlined in neutral ink, and the split it opens in when that is later than the area's. An item the watched save already has ticks itself; a tick by hand holds over the save and is kept in `items-picked.json`, out of git. The rest of a place with several tables folds under "Elsewhere in". A place with items and nothing to catch has a row in the area list and shows its items in the middle. `areaitems.py` says how the moves are found.

### Toast

`--ink` background with `--ground` text, which inverts correctly in both themes; the error variant uses `--error` with `--on-mass` text.

## 7. Dex view

Since 2026-12-22 the page gives its space to what a species is chosen for (Ian: too much of the centre held nothing, or the weight, the entry and the note against the real species). The species column runs: name, types and evolution line; abilities, each name the largest text after the species' own, with what it does; base stats; damage taken, only the types that differ from ×1, a row for each multiplier. Weight, gender, held item and entry fold away at its foot. The rest of the page holds all four move lists side by side (two by two on a narrow window), then where the line is met. A clicked move opens in the corner over the page, so the lists stay in view. A move only this stage of the line learns is tagged "Exclusive!", and one it learns sooner than the next stage "9 Lvls early" (Ian, after the Platinum Kaizo dex); the tag is pink when having the move means holding off an evolution, and quiet when it does not. "TM32 later" means the later stages learn it only that way, and "Lv 45 as Lombre" that an earlier stage held back gets it sooner. Where a section below says otherwise, this paragraph wins.

### List rows

36px: icon, name, two mini type chips, and the base-stat total in mono with its delta. A new species shows "new" in `--place-ink`. Deltas are `--mass` when up and `--dim` when down; a stat change is information, not the one number to act on, so it does not use gold.

### Species header

The front sprite at 2x (160 by 160, pixelated) standing on a stage: a 120 by 24px ellipse of `--sunken` under its feet, the platform the DS draws under a battler. Beside it, the dex number in the pixel face in `--faint`, the name in sans 22px 650, the type chips, and the canon note in `--dim`.

### Stats

9px bars on a `--sunken` track, filled by band with `--stat-0` to `--stat-4`; value in mono, delta beside it.

### Abilities

Neutral chips; the hidden ability's chip is `--place-bg` with `--place-ink` and the word "hidden".

### Evolution line

32px icons with name and table count, separated by a `›` in `--faint`. The stage being viewed gets a 2px `--place-ink` underline.

### Learnset

Level in mono, move name, a small type chip, the class as `--dim` text, power and accuracy in mono.

### Where it is met

Rows are clickable and turn `--sunken` on hover; each has its split tag and its share in `--mass` mono.

### Type matchups

A grid of the eighteen type chips, six by three, each with its multiplier. Weaknesses take the warm end of the stat bands and resistances the cool end, so the grid and the stat bars agree on what warm and cool mean:

| Multiplier | Fill |
|---|---|
| ×4 | `--stat-0` at 45% into `--panel` |
| ×2 | `--stat-0` at 24% |
| ×1 | no fill, `--faint` text |
| ×0.5 | `--stat-4` at 24% |
| ×0.25 | `--stat-4` at 45% |
| ×0 | no fill, dashed `--rule` border: an immunity drawn as absence |

## 7b. Likelihood view

Added on 2026-12-24 at Ian's request ("a heat map of Pokemon"): how likely a run is to have each family by the end of each split, and which families come together. `likelihood.py` works it out with the Box sim's rules, in C (`likelihood.c`), whenever an encounter table or anything else it reads has changed: about a minute, in the background, with the last figures on screen meanwhile. The result stays under `build/oxide-likelihood` and is never committed. The page is `ui/likelihood.html`, shown in a frame.

Players bias the odds with repels and route choices, so there is no single neutral chart. The view offers three players (takes what comes, steers half the time, steers at every place) and, as a gold mark, how often a run planned around one family gets it. How much each player steers is Claude's assumption. Teal is the chance, as everywhere; the warm end of the stat scale marks a chance that drops.

## 8. The damage calculator (D5)

The vendored Dynamic Calc keeps its own markup and layout. Since D5 landed, `calc/oxide-skin.css` comes after its stylesheets. The skin links `../ui/theme.css`, loads `../ui/theme.js` so the calculator follows the same toggle, and maps its backgrounds, text, borders, buttons and select menus onto the tokens. Record the skin in `VENDORED.md`'s patch list so an upstream update re-applies it. Do not restyle its layout.

## 9. Flavor, each optional and small

1. The title reads "Platinum Oxide" with the second word in `--place-ink`.
2. A favicon as an inline SVG data URI: a 16 by 16 pixel mark, a teal diamond with a pink core. No Poké Ball.
3. The empty centre column ("Choose an area") shows one party icon from the pick-list at 40% opacity, chosen at random on each load.
4. Ladder segments ease their widths over 200ms when a species is ticked, so the redistribution the M4 comment describes can actually be watched. This needs the ladder updated in place rather than rebuilt through `innerHTML`. Skip it under `prefers-reduced-motion`.

## 10. Accessibility

Contrast for palette B after tuning, WCAG ratios:

| Pair | Light | Dark |
|---|---|---|
| ink on ground | 14.2 | 15.2 |
| ink on place-bg | 11.9 | 12.2 |
| dim on panel | 5.9 | 6.7 |
| dim on place-bg | 4.6 | 5.9 |
| faint on panel (de-emphasised only, target 3.0) | 3.2 | 3.2 |
| mass on panel | 5.1 | 7.8 |
| mass on ground | 4.7 | 8.5 |
| place-ink on place-bg | 4.6 | 7.8 |
| place-ink on panel | 6.0 | 9.0 |
| act on panel | 4.7 | 9.3 |
| warn on panel | 4.5 | 6.8 |
| error on panel | 7.3 | 5.6 |
| on-mass on mass | 5.2 | 8.5 |

Every text role meets AA's 4.5 except `--faint`, which is reserved for caught, disabled and placeholder text and meets 3.0. Color never carries a meaning alone: lint has a dot and a rule code, metrics have words, caught has a strike-through. The focus ring is visible in both themes. Motion respects `prefers-reduced-motion`. Keyboard behavior is unchanged.

## 11. Implementation notes for Claude Code

Work on a worktree branch of the encounter track and merge when the suites are green.

Files: new `ui/theme.css`, new `ui/theme.js`, new `ui/fonts/PixelifySans-600-latin.woff2` and `ui/fonts/OFL.txt`, and `ui/index.html`. `server.py` should need nothing, since it already serves `ui/` as static files and knows the font's MIME type. (Built as planned; the redesign later replaced Pixelify Sans with the three faces in section 4.)

Order:

1. Tokens and theme mechanics: `theme.css`, `theme.js`, the meta tag, the toggle.
2. Replace every literal color in `index.html` with a token. Today's file has them in the stylesheet (`#fff`, `#e6eaef`, `#dfeaf0` and others), in the `SEGMENT` array, and in the stat bands `.s0` to `.s4` on the M8 branch.
3. The pixel face and the type scale.
4. Type chips, split tags, and the "on" states moving from teal to place.
5. The Dex species page: stage, chips, matchup grid.
6. Flavor items, if wanted.

Add one check to `test_m4`: `index.html` and `theme.js` contain no hex color literal, so a stray one fails the suite instead of breaking a theme quietly. `test_m4` and `test_m8` must otherwise stay at their current counts.

Acceptance: Ian opens the tool in both themes at his usual display scaling and signs off, and the contrast pairs above are re-checked against the final token values if any were changed during implementation.
