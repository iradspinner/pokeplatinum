# Platinum Oxide: Hardlove Gold engine-expansion integration into Pokemon Platinum

Design document, v0.67 (2026-12-21). This file is written for Claude to work from. Read it in full at the start of every session, then the tracker's first page, then act. Facts and rules live here; status lives in the tracker, the one home of open work since 2026-10-13, and the former status homes (`encounter-tool-build-plan.md`, `balance-plan.md`, `trainer-scoring-handoff.md`) are reference.

## 1. What this project is

Port the engine-expansion elements of Hardlove Gold (a HeartGold hack, v0.6.9) into Pokemon Platinum, built from the pokeplatinum decomp (section 4), keeping the edits Ian made earlier to a DSPRE-edited Platinum ROM (the base ROM, section 2).

Two reasons, in Ian's words: to find out whether it can be done at all, and to work inside a game he knows far better than HeartGold.

This is a hobby project. No QA gate, no release schedule. The bar is "works in an emulator and Ian is happy with it."

## 2. Ground truth

Everything in this section is verified from the files, not assumed. Update it when something changes.

### Working folder

`G:\PokeROMs\Rokemon RomHack Creation Hub\Hardlove Gold-Platinum Oxide Integration Project`

| Item | What it is |
|---|---|
| `Platinum Oxide base ROM 2026-08-31 (from Example ROM Test.nds).nds` | **The base ROM since 2026-09-26** (SHA-1 375c2cf4), a copy of Ian's `Example ROM\Test.nds`, saved 2026-08-31: his DSPRE work through the end of August. Pinned at `~/roms/base.nds`. See the findings log, 2026-09-26. |
| `Platinum Unlocked - Challenge - Adjusted v1.1.nds` | The base ROM until 2026-09-26 (SHA-1 865a7c9a, a DSPRE export of 2026-08-11), kept unchanged as the record of that state and pinned at `~/roms/base-2026-08-11.nds`. 128 MB. Gamecode CPUE, rom_version 1 (US Rev 1). The "Unlocked" and "Challenge - Adjusted" tags are from older hand edits by Ian and have no bearing on this project; the only thing that matters is that this is not vanilla Platinum, so never assume a vanilla byte layout or vanilla values without checking the file. |
| `Platinum Unlocked - DSPRE contents\` | DSPRE extraction of the base ROM of 2026-08-11 (its `config.yaml` is dated that day), so it predates the current base; the tools read `~/roms/base.nds` directly. `files\` is the NDS filesystem (NARCs), `unpacked\` is DSPRE's exploded per-record working data, `arm9\` and `arm9_overlays\` are the code. |
| `Platinum Unlocked - DSPRE contents\Platinum Oxide VSMaker2 Data\` | A VSMaker2 extraction (arm9.bin, overlays, data, unpacked). Trainer-editing tool data. A stale second extraction of the base ROM (2026-08-04), not read by DSPRE; do not source tables from it. |
| `Hardlove Gold NDS (0.6.9).nds` | The donor ROM. 192 MB. Gamecode IPKE. This is a copy; the playable original lives in `G:\PokeROMs\HeartGold Roms`. Writing to this copy is allowed (for example to test a theory about where something lives), but it stays the donor, not a deliverable. |
| `Hardlove Gold NDS (0.6.9)_DSPRE_contents\` | DSPRE extraction of the donor. Same layout. Also a copy; writable. |

Everything in this folder is a copy. Ian has confirmed (2026-09-15) that any file here, including the Hardlove ROM and its DSPRE contents, may be modified. The originals in the hub folder and in `HeartGold Roms` are untouched by this project.

Since approach C (section 4) the source of truth is the repo `iradspinner/pokeplatinum`, branch `oxide`, checked out at `~/pokeplatinum` in WSL2. The working folder is reference input (the ROMs and their extractions) plus mirror copies of the docs, written by `tools/oxide/sync-docs.sh`.

**Files outside the repo that the tools need**: `~/roms/base.nds` (the base ROM) and `~/roms/hardlove.nds` (the donor), copies of the ROMs in the working folder; and `~/roms/vanilla.nds`, a byte-exact Rev 1 build made once from `main` (SHA-1 0862ec35, the retail ROM's), which a build of `main` reproduces. Also `~/hg-engine`, a sparse 30MB clone of the reference implementation (`data/battle_scripts`, `src`, `include`, `armips/data`), added 2026-09-22 for element 4's effect scripts: `convert_battle_scripts.py` exits without it (or `HG_ENGINE` pointing at another checkout), so re-clone it if it goes. And `~/roms/balance-refs/` (2026-09-22), the balance track's reference data: the reference hacks' calculator data and Ian's Run & Bun sheet, with a `MANIFEST.txt` of SHA-256 sums, read by the balance track's `test_b1`. If the base ROM or the donor goes missing, copy it again from the working folder on the G: drive (the paths are above); the balance data's sources are in the balance plan's "Reference data" section.

### Size of the gap, by the numbers

| Data | Platinum base | Hardlove donor |
|---|---|---|
| personalPokeData (species records, 44 bytes) | 508 files (`0000`..`0507`, vanilla Gen 4 count) | 1476 files (`0000`..`1475`) |
| moveData (16 bytes each) | 471 files (`0000`..`0470`, vanilla + 4 spares) | 924 files (`0000`..`0923`) |
| Ability IDs observed | vanilla, 1 byte, max 123 | up to 318, stored as u16 |
| Types | vanilla 17 | expanded (Fairy at minimum) |

Hardlove's personal struct is hg-engine's `SpeciesData`, not Platinum's, and its index for Gen 5+ species is National Dex number + 50. Every donor layout is recorded in `docs/oxide/donor-tables.md` and `donor-move-tables.md`, read out of the ROM itself, and read through `tools/oxide/donor.py` (the `read-donor` skill); those are the reference for reading donor records.

### Filesystem layout differences (from `path_order.txt`)

Platinum keeps its data under named paths (`/poketool/personal`, `/poketool/waza`, `/fielddata/encountdata`, `/msgdata`, `/battle`, `/wazaeffect`, and so on). HeartGold (and therefore Hardlove) collapses almost everything into `/a/0/x/y` numbered NARCs. Nothing can be copied across by path name; every table has to be matched by content and purpose, then converted.

Platinum's extraction also carries `encounterExtended`, `tradeData`, `trainerParty`, `trainerTextTable`, `pokemonSpriteOffsets`, `pokeHeight` and `battleBg/battleObj` folders that the Hardlove extraction does not, and Hardlove's has `interiorBuildingModels`. Some of that is a DSPRE-version difference rather than a game difference; confirm before relying on it.

### How hg-engine (and therefore Hardlove) is put together

hg-engine is a patch kit applied to a vanilla US HeartGold ROM, not a rebuilt game. Compiled C goes into new overlays 129..151 (129 is loaded at boot as a permanent arm9 extension); ~1,370 lines of hook/repoint/byte-replacement lists and ~3,200 lines of armips patches edit the vanilla arm9 and overlays at fixed addresses; ~40 NARCs are regenerated from source data. Hardlove's extraction shows exactly this (overlays 129..151 at hg-engine's load addresses, hg-engine's species and move numbering). Full detail: `docs/oxide/phase1-hg-engine-survey.md`.

Consequence: none of hg-engine's addresses exist in Platinum. Porting means re-targeting the same design onto Platinum's binaries (or rebuilding from Platinum's decomp), not copying files.

### Tooling already built (Hardlove side)

`romtool\hardlove.py` in the hub folder is an older HeartGold-shaped reader with a proven NARC round trip. The repo does not use it: `tools/oxide/import_base_rom.py` has its own NDS and NARC readers for the Platinum side, and `tools/oxide/donor.py` reads the donor (the `read-donor` skill).

## 3. Scope

Ian's broad strokes: the type expansion, pokedex expansion, move expansion, ability expansion, and "various other smaller engine changes" are wanted. The list below was settled with Ian on 2026-09-20; a change to it is his call, not decided unilaterally.

Working scope table. Status values: `wanted`, `maybe`, `out`, `undecided`.

| Element | Status | Notes |
|---|---|---|
| Type expansion (Fairy, type chart) | wanted | Done in element 1. Fairy is added to Generation 4's chart. Ghost and Dark hit Steel for neutral damage, as from Generation 6 on (Ian, 2026-11-03, reversing his ruling of 2026-09-22 that Steel keep both resistances), so the chart is the later games'. Ice resists Water, so Water hits Ice for half (Ian, 2026-11-03, the Ice proposal's first lever), the one entry that differs from the later games' |
| Pokedex / species-slot expansion | wanted | Hardlove goes to 1476 slots including forms, megas, regionals |
| Move expansion (924 move records) | wanted | Includes move effects, animations, text |
| Ability expansion (u16 IDs to 318+) | wanted | Includes ability effects in the battle engine, not only the table |
| Battle AI updates | wanted | Platinum's own trainer AI (in `src/battle/trainer_ai/`) is the baseline, updated to know the new moves and abilities and with all eleven ds-pokemon-hacking battle_edits fixes applied (Ian confirmed applying the full list, 2026-09-15; see tracker Phase 4). Hardlove's AI is **not** ported. References Ian uses: lhearachel's Gen 4 AI gist (ff61af1f58c84c96592b0b8184dba096), pokemow.com/Gen4/TrainerAI/ and its switching page |
| Other engine changes | **decided 2026-09-20** | Ian answered all ten Phase 4 questions; the record is `docs/oxide/phase4-engine-change-answers.md` and the list is reproduced below. Forms use `(form << 11) \| species` encoding in encounter and trainer records |
| Hidden abilities | wanted | Full mechanic: a third ability slot per species, the script flag that lets chosen encounters roll it, and Ability Patch as the player-facing route. The base ROM's 228 duplicated second slots stay as they are for now |
| Items | wanted, curated subset | Not the 2,687-record table. New items go into Platinum's free slots, chosen by category; see the answers file for the in and out lists. Gems, Megas, extra balls, Gen 7-8 held items and new evolution items are all out |
| Evolution records | wanted | Nine slots per species, up from seven, because Eevee's seven are full and Sylveon makes eight. The 17 unreachable trade entries the base ROM left behind are stripped too (element 8). Hardlove's 19 extra evolution **methods** are not ported; the pick-list only uses methods Platinum already has |
| Save format | breaks freely | PKHeX compatibility is explicitly not a goal. 30 PC boxes, expanded dex flags, expanded bag. Fresh saves only |
| Mega Evolution | out | Gyarados M and Lopunny M are ordinary permanent evolutions, triggered by level-up holding an item entered as methods 18 and 19. No stones, no battle UI |
| Terrain | out | Not ported (Ian, 2026-09-27): the Terrain moves, Steel Roller, Ice Spinner, the Surge abilities and Seed Sower stay dead, and the balance passes clear them from every obtainable line |
| Experience formula | out | Platinum's flat Gen 4 formula stays; the base ROM's trainer curve was tuned against it |
| Learnset format | wanted | Widened to (u16 level, u16 move). Forced: Platinum packs both into one u16 and caps the move id at 511, and there are 924 moves |
| Quality-of-life toggles | mixed | In: always-set battle mode, single-use items restored after battle, always national dex, script-driven level caps (soft since 2026-10-29: the cap no longer stops experience, and the player honours it; `rulings-detail.md`), a lowered friendship evolution threshold (superseded by the replacement of the friendship evolutions in Phase 5, per the tracker), fast text. Out: 60 fps outside battle (dropped 2026-09-29, a double-speed hack that crashed; `src/main.c`), transparent textboxes, capture experience, critical capture, static HP bar, and wild double battles (dropped by Ian, 2026-09-29). **A faster HP bar replaces the static-bar toggle** and is a base-ROM carry-over, not a new feature |
| Followers | deferred | Out of Phase 4. The species port's overworld sprite import should still cover every species so it stays possible |
| Physical/special split | n/a | Platinum already has it |

Content that rides along with the engine (Ian, 2026-09-15). This is the minimum; more may be added later.

| Content | Status | Notes |
|---|---|---|
| New species' base data | wanted, subset | Not every Hardlove species comes over. Ian will cut the chaff; the port needs a species pick-list he can edit, and the tooling must handle a sparse selection rather than a 1:1 copy of all 1476 slots |
| New moves | wanted, all | Including the move's battle script, sprites and animations, not only the 16-byte data record |
| New abilities | wanted, all | Every ability Hardlove has, effects included |
| Hardlove's randomized types, stat changes, encounter tables, trainers, story edits | out | The Platinum base keeps its own content |

## 4. Approach: DECIDED. Approach C, build from the pokeplatinum decomp (Ian, 2026-09-15)

The project's ROM is built from source in Ian's fork of `pret/pokeplatinum`. Claude edits the source tree, commits and pushes from the WSL2 checkout or a cloud session, the ROM is built locally (`CLAUDE.md`, Build), and Ian plays the result (setup in `docs/oxide/setup-fork-and-wsl2.md`). hg-engine's source is the reference implementation for each feature; Hardlove's tables are the content source. The base ROM (section 2) is a reference for re-creating Ian's earlier edits, not the thing being patched; its inventory is `docs/oxide/phase3-base-rom-inventory.md`, and Phase 3 (the tracker and its archive) records how each of those edits was carried over.

### How this was decided

Phase 1 (2026-09-15) established that every scoped element is code plus data: type, ability, move and species expansion each depend on hooks and byte patches into HeartGold's arm9 and battle overlay, plus regenerated NARCs, so nothing in scope is achievable at the data layer alone (`docs/oxide/phase1-hg-engine-survey.md` sections 1 and 3). That ruled out approach A (data-layer only, DSPRE and scripts). Phase 2 compared the remaining two, (B) re-targeting the hg-engine patch kit onto Platinum from plat-engine's skeleton and (C) building from the pokeplatinum decomp (the comparison is `docs/oxide/phase2-approach-breakdown.md` in git history), and recommended C after verifying that the decomp is 100% C, builds a byte-matching Rev 1 ROM in about 8 minutes, and is actively maintained. Ian approved C the same day.

The facts that carried the decision, kept here because they still shape Phase 4: hg-engine is a patch kit over vanilla HeartGold, so its addresses are useless in Platinum and only its design and C carry over; plat-engine is the same patch-kit design for Platinum, dormant since 2023 and roughly 10% along, useful only as a second address reference; pokeplatinum is the address oracle and the source base, and no public decomp-based Platinum hack has done a dex, type or ability expansion, so that part is new ground.

## 5. Working rules for Claude

These are standing instructions. Follow them every session.

1. Work on branch `oxide`. Never commit to `main`; `main` tracks upstream pret and is the vanilla reference (`git show main:<path>`).
2. Everything in the working folder is a copy and may be modified, the Hardlove ROM and its extraction included. Still, keep the donor recognizably the donor: if an experiment changes it, say so and note it in the findings log, so a later comparison against it is not silently comparing against an altered file. Nothing outside the working folder is touched by this project.
3. Never delete, move, or overwrite a base ROM in the working folder (the current one, `Platinum Oxide base ROM 2026-08-31 (from Example ROM Test.nds).nds`, and the earlier `Platinum Unlocked - Challenge - Adjusted v1.1.nds`) or the dated pins `~/roms/base-2026-08-31.nds` and `~/roms/base-2026-08-11.nds`. `~/roms/base.nds` is the pin every verify tool reads, and it changes only when Ian changes the base ROM, as he did on 2026-09-26: the old pin is kept under its date first, and the swap lands with the carry-over against the new one, so no gate compares `oxide` against a base it has not been carried over from. The pinned `~/roms/vanilla.nds` is the vanilla reference for `import_base_rom.py --vanilla` and `verify_narcs.py --ref`; don't rebuild it per session.
4. Raw bytes are the source of truth. DSPRE's interpretation of a record, especially abilities and anything with a widened field, may be wrong for expanded data. Several base-ROM differences turned out to be DSPRE re-saves rather than edits; the tracker records the evidence for each.
5. Every data change is verified by rebuilding (`make rom`) and comparing the result against the reference ROM with the tools in `tools/oxide/`. Never rebuild a file's contents from a tool result that might be truncated. Read the file, modify, write. Edit `res/` JSON through `jsonstyle.py` or by hand in the same style; never reformat whole files.
6. New files live in the repo: scripts in `tools/oxide/`, notes and generated tables in `docs/oxide/`. The working folder receives mirrors from `sync-docs.sh`, never originals. Notes written on the chat surface land in the working folder's `notes\` and are brought into `docs/oxide/` when they matter to the work.
7. When something is unknown, say it is unknown. Do not fill the gap with an assumption about what the ROM contains; open the file.
8. Ian's writing rules are in `.claude/rules/writing.md`, which every session loads. Follow them.
9. Ask up front when a task branches on something only Ian can answer. He would rather be asked than watch a wrong guess get built.
10. Update the tracker at the end of every session. Update this document when a fact in section 2 changes or a decision in section 3 or 4 is made, and bump the version and date at the top. If any file under `docs/oxide/` changed this session, run `tools/oxide/sync-docs.sh`.
11. One home for open work, the tracker (Ian, 2026-10-13). It holds open work only, finished blocks moving verbatim to `docs/oxide/tracker-archive.md`; the former status homes (`encounter-tool-build-plan.md`, `balance-plan.md` and the scoring track's docs) are reference, for how their tools work and why, and no session owns files. A fact is written in one place and pointed at from the others. Ian runs the project from its project chat, which plans and keeps track (Ian, 2026-12-21). Each piece of work has its own thread and branch, and a thread on Ian's PC lands it on `oxide` with `tools/oxide/merge-branch.sh`, which pushes only when the gate passes.
12. Do not "improve" a carried-over map, script or table while a faithful carry-over is being verified; `checkmap.py` and the bulk tools compare against the base ROM. Cleanups are backlog items done afterwards as their own commits, so the faithful copy and the improvement are separable in the history.

## 6. Session protocol

The start-of-session and end-of-session steps are the `oxide-session` skill in `.claude/skills/`; the short form is in `CLAUDE.md`.

If the working folder on G: cannot be reached, everything needed to build and verify is in the repo and `~/roms/`; only `sync-docs.sh` is affected, and it says so and exits cleanly.

## 7. Open questions for Ian

Answered questions live with their answer in sections 2 to 5 and the files they point at.

None at the moment.

## 8. Findings log

It is a file of its own since 2026-12-21, `docs/oxide/findings-log.md`: durable facts found during work, dated, newest last. Search it for the area a task touches before starting.
