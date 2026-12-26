# Platinum Oxide: sprite pass, scope

Written 2026-09-25 in a project chat. Status: parts 1 and 2 (extraction, audit and
picker) done 2026-09-25. Next, Ian works the pilot in the picker; then part 4 imports it. Per-species comparison data is in
`sprite-pass-natives-three-way.csv` beside this file; the extracted files and their
manifest are in `Claude outputs\sprite-pass\` in the hub folder.

## What Ian asked for (2026-09-25)

- Target is Platinum Oxide, the main project.
- Three kinds of change: shiny palettes; a cleanup of the 159 imported species; and
  for the natives, picking the better of the versions that already exist.
- Any new art comes from community resources Ian chooses, with credits recorded.
  Claude does not draw or recolour species itself. Ian makes the art decisions;
  Claude builds the tools, runs the audits, converts and imports.
- Start with a pilot batch of about twenty species, then scale. The pilot below was
  approved as proposed.

## What "every sprite" means in Oxide

The current test build (`pokeplatinum-oxide-testkit-48c6d1f63.nds`) has 653 slots
in `pl_pokegra`: the null slot, 493 natives and the 159 imports.

| Asset | Per species | Constraint |
|---|---|---|
| Front and back sheets | 2 (plus female variants for some) | 160x80, two 80x80 frames, 15 colours plus transparency |
| Normal and shiny palettes | 2 | One palette serves both sheets; the shiny must keep the normal palette's indices |
| Icon | 1 | Uses one of three palettes shared by every icon |
| Offsets and Pokedex size scale | data | Need a look whenever a species' art changes |

Overworld sprites are out of scope while followers are deferred.

## Finding: most natives exist in three versions

The Oxide build, the base ROM and Hardlove 0.6.9 were decoded and compared pixel by
pixel. All three use the same forward-seeded encryption over a linear 160x80 sheet.

| Compared with what Oxide ships now | All 493 natives | 203 on the pick-list |
|---|---|---|
| Hardlove: different front art | 252 | 77 |
| Hardlove: different back art | 20 | 8 |
| Hardlove: different shiny on the same art | 1 | 0 |
| Base ROM: different front art | 239 | 81 |
| Base ROM: same art, frames stored in the opposite order (backs) | 397 | 159 |
| Base ROM: same art, different shiny | 203 | 100 |
| Pick-list natives with at least one real alternative | | 183 |

Hardlove's alternatives are HeartGold's redraws, almost all of them Kanto and Johto
species (Charmander through Larvitar, plus Milotic and Torterra). Its shinies match
Oxide's wherever the art matches.

The base ROM carries its own set. Its fronts are largely the same HeartGold-style art,
often with the two frames in the other order. Its shinies are custom: 203 natives
whose art is identical to Oxide's still have a different shiny, concentrated in Hoenn
and Sinnoh (Treecko through Darkrai). Vanilla Platinum's shinies were confirmed
against pret/pokeplatinum's `res/pokemon/charmander/shiny.pal`. That file matches
Oxide and Hardlove and not the base ROM.

Ian confirmed (2026-09-25) that he changed no sprites. The base ROM's sprite set and
custom shinies are Platinum Unlocked's, a hack by Yosammy whose feature list includes
"Updated Shiny Palettes". Anything taken from that set is credited to Platinum
Unlocked. Its public pages don't name an original source for the sprites.

**Naclstack** (2026-12-26) wore Bulbasaur's pictures, and has its own since: front
and back, normal and shiny, in one sheet Ian sent, after he was pointed to
PokeCommunity's "DS-style Gen VII and beyond Pokemon Sprite Repository (in 64x64)",
which lists its Naclstack as the work of Axel_CodeInfinity. That is the credit.
Each 64x64 picture sits in the middle of its 80x80 frame, and both frames are the
same.

**Correction to `phase3-base-rom-inventory.md`.** The inventory called `pl_pokegra`'s
2,788 differences header-only DSPRE re-saves. They are not header-only: the base ROM
carries a sprite and shiny set that the Phase 3 carry-over dropped. This is the backlog
item "re-examine the tool side-effect archives" paying off for one archive. The others
on that list (`pl_otherpoke`, `trfgra`, `pl_batt_bg`, `pl_batt_obj`, `box`, `mmodel`,
`titledemo`) deserve the same pixel-level look.

## Floette's white flower is already in the donor

Hardlove carries every flower form. The form table (`a/0/2/8` member 12) maps them as
follows:

| Species | Donor slots | Order |
|---|---|---|
| Flabebe | 1239 to 1242 | yellow, orange, blue, white |
| Floette | 1243 to 1247 | yellow, orange, blue, white, eternal |
| Florges | 1248 to 1251 | yellow, orange, blue, white |

The white form was confirmed from its palette at Floette 1246. Floette also has one
more form at 1455, not identified. The art is in hand; what remains is a form record
in Oxide, which is engine work for Claude Code.

## Rules the tools enforce

- For natives with different art, the choice is made per species as a bundle: front,
  back, normal and shiny palettes travel together, because the palette indices belong
  to the art. Where the art is identical, the shiny can be chosen on its own.
- Which frame is the idle pose is a per-species toggle. The base ROM flipped many of
  them, and the choice is cosmetic.
- 15 colours plus transparency, and the shiny keeps the normal palette's indices.
- Icons can only pick among the three shared palettes.
- A species whose art changes gets its offsets and dex size scale checked in the
  emulator. The 159-species import is the model for carrying them over.

## Tooling plan

1. **Extract.** Every species from the Oxide build, the base ROM and Hardlove, as PNG
   plus palette, into `Claude outputs\sprite-pass\sources\`.
2. **Picker.** A local HTML page, never published because it holds Nintendo's art. It
   shows each species with one column per source, both frames, normal and shiny. It
   has the frame-order toggle and a shiny palette editor where Ian picks the colours,
   and it exports `choices.json`.
3. **Audit and validator.** Colour count, outline darkness, fill and index checks,
   used to rank the 159 imports by how far they sit from Platinum's style.
4. **Import.** Claude Code applies `choices.json` on branch `oxide`, writing the
   species' files under `res/pokemon/` with one commit per batch. Ian then checks the
   result in the emulator.

## Pilot batch (19 species; imports settled by the audit)

| Group | Species | What it tests |
|---|---|---|
| Art choice, Platinum or HeartGold | Charmander, Charizard, Pikachu, Gengar, Eevee, Umbreon, Scizor, Magikarp | Bundle swap, offsets, frame toggle |
| Base ROM custom shiny vs vanilla | Sceptile, Lucario, Metagross, Drifblim, Weavile | Palette-only choice |
| Imports: cleanup and shiny | Gyarados M, Primarina, Meowscarada, Kleavor, Snivy | One audit problem each (see part 2) |
| Form | Floette white flower | Donor art plus a new form record |

## Part 1 result: extraction (2026-09-25)

`Claude outputs\sprite-pass\extract_sprites.py` read these three sources:
- the newest Oxide test build (`pokeplatinum-oxide-testkit-48c6d1f63.nds`)
- the base ROM's `pl_pokegra`
- Hardlove's `a/0/0/4`

It covered 652 species (1,797 source folders) and the 13 Hardlove flower forms. For
each species it wrote `sources\<id>_<name>\<source>\` containing:
- `male_front.png`, `female_front.png`, `male_back.png` and `female_back.png` where
  the source has them
- `normal.pal` and `shiny.pal`

This is the decomp's own layout and format: 4-bit indexed PNGs carrying the normal
palette, plus JASC palettes using the decomp's 5-bit to 8-bit rule.

`manifest.json` lists every species with its tier, its files, and how the base and
Hardlove versions relate to Oxide's. It also carries the pilot list and the credits.
Re-running the script replaces `sources\` and the manifest. The run takes about 90
seconds on the linked computer, plus about a minute to delete the old `sources\`
first.

Verification:
- Oxide's Charmander, Eevee and Gengar PNGs are pixel-identical to pret/pokeplatinum's
  `res/pokemon/` files, with identical embedded palettes.
- Charmander's and Gengar's `.pal` files are byte-identical to the repo's.
- A random 60 PNGs were read back and all matched the decoded ROM data.

Things the extraction surfaced:
- All 159 imports in the Oxide build are identical to their Hardlove donors, so the
  species import was faithful.
- Litten (13 colours) and Pikipek (11) have short palettes in both Oxide and
  Hardlove. They are padded with black in the `.pal` files, and the manifest records
  the real count.
- Guzzlord fills its frame (only 22% background) and tripped the decode sanity
  check. It is not a decode fault, but the audit should look at its size.
- 89 species in Oxide have female sheets that differ from the male sheets.

## Part 2 result: audit and picker (2026-09-25)

`build_picker.py` writes `audit.csv` and `picker-data.js` in about five seconds. It
reads the newest Oxide build unless it is given `--oxide-narc`. Re-run it after every
new Oxide build.

**The audit.** Every species in the Oxide build is measured and compared with the 493
natives. The measures are colours used, fill, framing, outline contrast, saturation,
light range, how much the second frame changes, stray pixels, back-sprite fill, and
how many colours the shiny changes. The score is 0 for a species that sits with the
natives; imports are ranked by it.

What it found in the 159 imports:
- **51 imports have no second frame** (both frames identical), against 2 natives.
  This is the largest problem, and the one that needs art, since a second pose has
  to come from somewhere. Where it comes from is to be decided after the pilot.
- 26 imports are cut off at the top of the frame (2% of natives), and 24 touch its
  sides (5% of natives). Some of these may only need offsets. The emulator check in
  part 4 will say which.
- Ten imports are oversized, filling 42 to 78% of the frame against the natives'
  median of 21%. The largest are Guzzlord, Celesteela, Garganacl, Stakataka,
  Gyarados M and Buzzwole.
- Colour count, outline contrast, saturation and light range are otherwise in line
  with the natives. Beyond these framing and animation gaps, the imported art is in
  Platinum's style.

The placeholder pilot imports were changed to match the audit. Greninja and
Decidueye had no flags and Sylveon only a minor one. The five chosen:

| Import | Audit rank | Problem it represents |
|---|---|---|
| Gyarados M | 2 | Oversized, cut off, no second frame |
| Primarina | 11 | No second frame, touches the side |
| Meowscarada | 73 | Cut off at the top |
| Kleavor | 80 | Touches the side |
| Snivy | 103 | Shiny changes only a couple of colours |

**The picker.** Open `picker.html` in Chrome or Edge. It opens on the pilot. For
each species it shows every version: Oxide now, HeartGold art from Hardlove, and
Platinum Unlocked. Each version has its front and back, normal and shiny. The
version's buttons choose the art, and choose the normal or shiny colours from any
version whose pixels match the chosen art.

Below the versions is the result, with:
- the frame-order toggles for front and back
- a colour editor for the 15 slots: hover to see where a slot is used, pick a colour,
  or select several slots and shift their hue, saturation and lightness together
- undo
- a note for the import step
- "Mark decided"

Colours are rounded to the 32 levels per channel the DS can show. The browser keeps a
working copy of the choices, but the real output is **`choices.json`**, saved from the
page into this folder.

It was tested headless in Chromium:
- Rendered pixels match the extracted PNGs exactly.
- Art and palette choices, the sliders, undo and the hex entry all work.
- Frame swapping, mark decided, reload restore, and file save and open round-trip
  exactly.
- Dark theme, 3x zoom and the female sheet all display correctly.
- The console shows no errors.

**`choices.json`, for part 4.** Each key is an Oxide species id, or `form-<donor
slot>` for a Hardlove form. Each value has these fields:
- `status` (`decided`, `draft` or `skipped`)
- `art` (`oxide`, `hardlove` or `base`)
- `swap_front` and `swap_back`
- `normal` and `shiny`, each holding `based_on`, `edited` and `colors`: 16 [r, g, b]
  triples in 5-bit values (0 to 31), slot 0 transparent
- `note`

The import rules are:
1. Take the sheets from `sources\<id>_<name>\<art>\`.
2. Swap the two 80-pixel halves where asked.
3. Treat a female sheet as a real variant only when it differs from its own male
   sheet. For a non-Oxide source it must also not be Platinum's unchanged female
   sheet; the base ROM left those behind.
4. Write the `.pal` files and the PNGs' embedded palettes from `colors` using the
   decomp's 5-bit to 8-bit rule, `c * 255 // 31`.
