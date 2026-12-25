# The Platinum OxiDex (the encounter tool): a build plan

> **Reference since 2026-10-13.** Open work for the encounter tool lives in the tracker's first page and its open work (`docs/oxide/tracker.md`; Ian made it the one home of open work). This doc keeps how the encounter tool works and its history; its own lists of next steps are no longer kept up to date.

> **The team builder's score was retired on 2026-10-13** with the first scoring system (Ian's decision that day): the instant estimate, the full score on request, the threat and answers bars and the Trainers tab's old fight scale left the OxiDex, and `teamscore.py` with them. The tab shows the fight scorer's difficulty number alone. Item 28's account of the score below is how it was.

Written 2026-09-20, from `docs/oxide/encounter-tool-design.md` (v1.0) and the
measurements in `docs/oxide/encounter-design-survey.md`, both of which are now
repo-tracked rather than living only in the project folder's `Claude outputs`.

The design doc says *what* the tool is and *why* each number in it is the number
it is. It does not say in what order to build it, what the repo already provides,
or which of its claims survive contact with the files on disk. This does.

**First, the rule over every decision (Ian, 2026-10-07): each change is
judged for its effect on difficulty, by judgement.** The standing rulings
and CLAUDE.md have it in full. For this track it means three things. A
change to the tool itself (a tab, a check, the layout) moves no fight and
stales nothing. A change to an encounter table names the fights it moves,
if any, in its landing commit ("Difficulty: not material" or "Difficulty:
material, <fights>"). And the Trainers tab shows a stale difficulty reading
as stale, struck through with its reason, and never lets one block
anything.

> **Cut to what still explains a tool on 2026-12-21** (the cleanup Ian approved). The full page, with every dated reading, finished step and answer, is [`archive/encounter-tool-build-plan-2026-12-21.md`](archive/encounter-tool-build-plan-2026-12-21.md).

## Resuming cold

For a session that has none of the conversation this came out of.

**Where the work is.** On `oxide`, merged there 2026-09-20. If
`git log --oneline | grep "Encounter tool M1"` finds nothing, you are on a branch
that predates the merge and none of the files below exist.

When this was written the encounter track owned `tools/oxide/encounters/`,
`res/field/encounters/` and the three `encounter-*.md` docs and kept one
paragraph in `tracker.md`. Since 2026-10-13 no session owns files, and the
tool's open work is in the tracker with the rest.

**One thing from the other track that lands here.** The base ROM's custom script
command, long unidentified, turned out to be a *Repel prompt*: "Repel's effect
wore off, use another one?", offering Repel / Super Repel / Max Repel and setting
the step counter to 100/150/250. Ian added a feature specifically to make repelling
less tedious, which is direct evidence for how central repel manipulation is to the
game he wants — and it makes the manip loop this tool is built around materially
cheaper to actually play. Worth remembering when weighing R3's uplift threshold:
the cost side of a manip is lower in this ROM than in vanilla.

**Read in this order.** The tracker for what to do next, and this file for how
the tool works. Then
`docs/oxide/encounter-tool-design.md` sections 1, 2 and 6 for the model — section 1
is the game's actual repel behaviour and is the part that must not be paraphrased
from memory. `docs/oxide/encounter-design-survey.md` only when a number in the
design doc needs its provenance.

**Run the existing work first, to confirm the ground is solid:**

```
cd ~/pokeplatinum
PYTHONPATH=. python3 -m tools.oxide.encounters.test_m1     # expect 13/13
PYTHONPATH=. python3 -m tools.oxide.encounters.test_m2     # expect 23/23, ~1 min
PYTHONPATH=. python3 -m tools.oxide.encounters.test_m3     # expect 25/25
PYTHONPATH=. python3 -m tools.oxide.encounters.cli --ref main report
PYTHONPATH=. python3 -m tools.oxide.encounters.cli report
PYTHONPATH=. python3 -m tools.oxide.encounters.cli --ref main lint --ignore R12   # 0 errors (R12 prices Oxide's sources, so vanilla fails it)
PYTHONPATH=. python3 -m tools.oxide.encounters.cli lint              # 0 errors; warnings are aspirational or rulings
PYTHONPATH=. python3 -m tools.oxide.encounters.test_m4     # expect 62/62
PYTHONPATH=. python3 -m tools.oxide.encounters.test_m5     # expect 15/15
PYTHONPATH=. python3 -m tools.oxide.encounters.cli plan encounters_route_214 growlithe
PYTHONPATH=. python3 -m tools.oxide.encounters.test_m6     # expect 19/19
PYTHONPATH=. python3 -m tools.oxide.encounters.test_m8     # expect 127/127, the dex, moves, calculator and trainer sets
PYTHONPATH=. python3 -m tools.oxide.encounters.test_step0  # expect 35/35
PYTHONPATH=. python3 -m tools.oxide.encounters.test_step1  # expect 23/23
PYTHONPATH=. python3 -m tools.oxide.encounters.test_step2  # expect 19/19
PYTHONPATH=. python3 -m tools.oxide.encounters.test_step3  # expect 36/36
PYTHONPATH=. python3 -m tools.oxide.encounters.test_step5  # expect 25/25
PYTHONPATH=. python3 -m tools.oxide.encounters.test_sim    # expect 19/19, the Box sim
PYTHONPATH=. python3 -m tools.oxide.encounters.test_likelihood # expect 12/12, the Likelihood tab, ~40 s
PYTHONPATH=. python3 -m tools.oxide.encounters.test_trainers   # expect 46/46; the save check needs the packer built (make rom), and the last check a quiet checkout
PYTHONPATH=. python3 -m tools.oxide.encounters.test_coverage   # expect 30/30, the Trainers tab's type coverage tables (coverage.py)
PYTHONPATH=. python3 -m tools.oxide.encounters.test_saves      # expect 5/5
PYTHONPATH=. python3 -m tools.oxide.encounters.test_savefile   # expect 18/18
PYTHONPATH=. python3 -m tools.oxide.encounters.test_savewatch  # expect 8/8
PYTHONPATH=. python3 -m tools.oxide.encounters.test_battlelog  # expect 26/26
PYTHONPATH=. python3 -m tools.oxide.encounters.test_livegame   # expect 11/11, the running game's reader
PYTHONPATH=. python3 -m tools.oxide.encounters.test_companion  # expect 61/61, the run companion (/live.html), ~1 minute
PYTHONPATH=. python3 -m tools.oxide.encounters.test_docview    # expect 16/16
PYTHONPATH=. python3 -m tools.oxide.encounters.test_alpha      # expect 34/34, the Alpha tab and the play-order commands
PYTHONPATH=. python3 -m tools.oxide.encounters.test_areaitems  # expect 11/11, the Tables tab's items, ~30 s
PYTHONPATH=. python3 -m tools.oxide.encounters.test_linetester # expect 25/25, the Battle tab's line tester
PYTHONPATH=. python3 -m tools.oxide.encounters.calc_export # what the calculator cannot model
PYTHONPATH=. python3 -m tools.oxide.encounters.cli generate --band early --dry-run
python3 tools/oxide/verify_narcs.py --built build/pokeplatinum.us.nds --encounters --source   # M7, after make rom
PYTHONPATH=. python3 -m tools.oxide.encounters.server      # the UI, localhost:8765 (--port for a second checkout)
```

The `--source` line is the one that closes the loop: it needs a built ROM and no
reference ROM, and it must read "all 190 tables match their source JSON" (the
counts above are as of 2026-10-21). It is the
only check here that looks at what the game actually runs.

The `plan` line is the whole design in one command: it should take Growlithe from
3% to 100% by naming five earlier routes to catch on first.

The two reports are the heart of it. The first is vanilla and should read median
HHI 0.275, spread 2.48x, 71 signatures. The second is the tables the authoring
pass wrote, under Ian's level caps, and on 2026-09-23 it read median HHI 0.169,
spread 1.96x, 11 signatures, top slot 25% (on 2026-10-21, after the later
table work: 0.184, 1.87x, 54 signatures, top slot 25%): flat by design, since the cap replaced
the old concentration arc (design doc 2.5). `main` holds vanilla, and every "does
this match vanilla" check reads `--ref main`. What the second report read before
the pass, and what that proved, is in the archive under M2.

**What exists.** `tools/oxide/encounters/` has `model.py` (loading and slot-level
writing), `analysis.py` (all of section 6's maths, pure functions), `lint.py`
(section 7's rules, every threshold read from the sidecar), `dex.py` (species
names and evolution lines from `res/pokemon/`), `planner.py` (the dupe-out planner,
pure apart from its one loader), `generate.py` (the levels-only generator, pure),
`cli.py` (`areas`, `show`, `set`, `roundtrip`, `sidecar-init`, `report`, `lint`,
`plan`, `generate`), `server.py` plus `ui/index.html` for the browser editor, and
`test_m1.py` through `test_m6.py`. The sidecar is `docs/oxide/encounters/design.json`,
which holds every threshold; the per-playthrough caught record is
`docs/oxide/encounters/caught.json`, gitignored. The modules added since (`audit`, `layout`,
`progression`, `tiers`, `availability`, `locations`, `evolve`, `pokedex`,
`canon`, `calc_export`, `calc_trainers`, `make_calc_skin` and the `test_step*`
suites) are described where they landed, in the archive.

**Where it stands (2026-09-23).** The tool is complete: M1 to M7, and M8's dex,
moves and damage calculator, are done. The authoring pass has written every wild,
water and scripted source from the pick-list, and the tree builds with every table
matching its JSON. Open work is in the tracker; "What was open" below is the
list as this doc last kept it, for its history. The finished
milestones and steps, with what each one found, moved verbatim to
`docs/oxide/archive/encounter-tool-build-plan-archive.md`, and a one-line pointer stands
where each used to be. The rules still in force from them are in the `author-table`
skill and in "Standing rules" below. The pass's own plan and decisions are
`docs/oxide/encounter-authoring-plan.md`.

**Before running the generator for real**, use `--dry-run` first and read M6's
"one consequence" in the archive: the generator only proposes ladders that obey
R1, so a table whose ladder breaks R1 will change, and it may pay less than it did.

**Three decisions already taken**, so they do not need rediscovering. Writes go
through `jsonstyle.replace_value` on file text and never re-serialise a whole file.
The design doc's R1 is amended as its section 7 records (v1.1), accepted by
Ian and implemented in M3. And the doc's thresholds are sorted into *descriptive*
(vanilla must pass; if it fails, the threshold is wrong) and *aspirational*
(deliberately beyond vanilla) — the tags live in `lint.py` and the reasoning is in
M3's outcome. Do not "fix" a rule vanilla fails until checking which kind it is.

## The short version

Seven milestones, each ending at a check that can fail. M1-M3 are the engine and
are worth building even if the UI never happens, because the CLI alone answers
the question "is this set of tables any good". M4 is the UI. M5-M7 are the
generator, and they are the part most likely to be cut or deferred.

| | Milestone | Ships | Gate |
|---|---|---|---|
| M1 | Round-trip I/O ✔ | `model.py`, `cli.py` skeleton | 185 files load and save with a zero-byte diff — **passed** |
| M2 | Analysis engine ✔ | `analysis.py`, `cli report` | Monte-Carlo agreement on repel; survey numbers reproduced — **passed** |
| M3 | Linter ✔ | `lint.py`, `cli lint` | Vanilla passes the rules calibrated on vanilla — **passed** |
| M4 | UI ✔ | `server.py`, `ui/index.html` | Edit in the browser lands as the right one-key git diff — **passed** |
| M5 | Dupe-out planner ✔ | `planner.py`, `cli plan`, `/api/plan` | One hand-verified multi-step plan — **passed** |
| M6 | Generator, levels-only ✔ | `generate.py`, `cli generate` | A generated band clears R1/R2/R6 and reaches the R3 aim — **passed** |
| M7 | ROM verification ✔ | `verify_narcs.py --source` | Built ROM's NARC matches the source JSON — **passed, 183/183, 21,045 fields** |

## Standing rules

The authoring rules (splits, caps, width, the evolution pass, the no-leak rule
and the whole-game gate) are in the `author-table` skill. These are about the tool
itself.

- Ian's server runs from `.claude/worktrees/ian-tool` on `ian-saves`
  (item 31). Never switch that worktree's branch. When the Overseer merges
  oxide into `ian-saves`, restart the server there (the project's 3.13
  venv, detached), and bring along nothing but its code: his caught list
  lives in that checkout.

- The Trainers tab writes `res/trainers/data/` for real. Try a change to
  its save path on a scratch copy first: `trainers.save` takes a folder and
  a registry, and a test server started with `OXIDE_TRAINERS_DIR` and
  `OXIDE_TRAINERS_REGISTRY` reads and writes only those. Every save then
  keeps the importer's dry run at every count 0, because it registers the
  trainer in `tools/oxide/trainers_diverged.json`.
- A save runs the packer in `build/tools/dataproc/`. When `trainerproc.c`
  changes, rebuild it (`ninja -C build -j2 tools/dataproc/trainerproc`); a
  stale one judges by the old rules, and the save's message says so.

- Run the suites one at a time. `test_step0` rewrites shared files under a
  restore, and every test restores by writing back the text it saved, never by
  `git checkout --`, which once reverted Route 214's uncommitted table.
- A new way of authoring a table (a new sidecar key, a new file kind) extends
  `authored_encounters()` in `tools/oxide/import_base_rom.py` and `test_step0`'s
  mirror of it in the same commit, or the importer's dry run reverts the table
  (design doc findings log, 2026-09-21).
- Every checkout and worktree has its own copy of the server and all want port
  8765; the header names the checkout it reads, and `--port` runs a second one.
- A trainer Pokemon names its nature with `"nature": "NATURE_ADAMANT"` (any of
  the 25), which frees its IV scale to go to 255; a member without the field
  rolls exactly as before. The packer fails the build on anything else, since
  the game would loop forever building a party with a 26th nature (item 3).
  How it works and how it was checked are in the archive under M8.
- The vendored calculator is a clean upstream copy plus the patches listed in
  `calc/VENDORED.md`; after an update, re-apply them and rerun
  `make_calc_skin.py`, and `test_m8` fails until both are done.

### Maylene's cap: 38 in the tables, 39 in Ian's sheet (known, waiting)

A known mismatch, written down on Ian's ruling of 2026-09-22. Every table in
Maylene's split was designed against a level cap of 38, the figure from his
second review (above). His Level Caps sheet says 39, and the balance track
found the difference (question 5 in `docs/oxide/balance-plan.md`). Ian settled
it in the sheet's favour, but ruled **not to change the tables now**: the
balance track is redesigning the whole cap curve first and taking it to him.
Until those final caps land, the tables stay as designed at 38. Then they
re-run `cli evolve` once against the final caps (the evolution stages are the
only part of a table that depends on a cap), with the suites and the source
check after it, rather than moving for 39 now and again later. Since then the
engine has capped Maylene's split at 39 (`sLevelCaps` in `src/system_vars.c`),
the cap redesign was moved to after alpha 1 (Ian, 2026-10-06), and the
sidecar still says 38; the tracker's Encounters entry carries the rerun.

Two later entries are done and archived in `archive/encounter-tool-build-plan-archive.md`: Ian's notes on the Tables view (2026-09-22) and the QA pass before the merge (2026-09-22).

