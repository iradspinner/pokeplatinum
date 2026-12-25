# Platinum Oxide

This fork of pret/pokeplatinum is the source of truth for the Platinum Oxide
project: porting the engine expansions of Hardlove Gold (an hg-engine
HeartGold hack) into Pokemon Platinum by editing this decomp directly.

Start every session by reading:

1. `docs/oxide/design-doc.md`: what the project is, ground truth, scope,
   working rules.
2. `docs/oxide/tracker.md`, from the top to its **Scheduled** heading: where
   things stand, what is next, what waits on Ian. Then list the Scheduled
   entries' triggers with `grep -n '^- \*\*' docs/oxide/tracker.md`, and read
   an entry whose trigger is the work in hand. The rest of the tracker is open
   work by area: read the area you are working on.

Search `docs/oxide/findings-log.md` for the area before touching it. Other
docs, and `docs/oxide/tracker-archive.md` (finished work), only as the tracker
points to them. Then say in one or two sentences what this session will do,
and do it.

Ian's rulings are in `.claude/rules/`. `standing-rulings.md` always loads and
names the three subject files, which load only when a matching file is opened.

## Working rules (short form; the design doc has the full list)

- Work on a branch cut from `oxide`, in a worktree when another session may be
  using the checkout. Never commit to `main`, which tracks upstream pret.
- Verify every data change by rebuilding (`make rom`) and, where a reference
  exists, comparing the rebuilt NARC with `tools/oxide/verify_narcs.py`.
- Edit `res/` JSON with the `tools/oxide/jsonstyle.py` helpers, or by hand in
  the same style. Never reformat a whole file: the repo's formatting is not
  uniform, and reformatting makes upstream merges painful.
- Never delete, move or overwrite a base ROM, in the project folder on G: or in
  `~/roms`. Every verify tool compares against them (design doc, rule 3).
- Some files deliberately no longer match the base ROM, `scripts_common` first
  among them. The `bulk_*` tools keep the list. Do not "fix" a mismatch the
  tracker or its archive says is intended.
- Do not improve a carried-over map, script or table while its faithful
  carry-over is being verified. Cleanups are their own commits afterwards.
- Stage files by name, never `git add -A` or `git add .`: sessions share a
  checkout, and a sweep commits another session's half-written files.
- Ask before doing anything expensive to redo or hard to reverse.
- Every landing commit says, in one line, "Difficulty: not material" or
  "Difficulty: material, <fights>" (the standing rulings say what counts).
- Update the tracker at the end of every session and commit it. A finished
  block moves verbatim to the archive.

The commit rules run as git hooks from `.githooks/`: a commit is refused if it
adds the scratch marker, or a dash or banned phrase in Markdown or the message,
or breaks the encounter linter. Before a clone's first commit, check that `git
config core.hooksPath` prints `.githooks`, and set it if not. On the PC,
`.claude/settings.json` hooks also refuse `git add -A` and launching an
emulator.

## Build

`make rom` rebuilds after edits; `make` is the checked build of the unmodified
tree. The output is `build/pokeplatinum.us.nds`. Once is
enough after any edit: it makes the second pass that text needs by itself.
Setup is in `docs/oxide/setup-fork-and-wsl2.md`.

On the PC, run any heavy or parallel job under `tools/oxide/capped`, which
stops it at a memory cap instead of letting it take WSL down.

A ROM for Ian is built on his PC from a pushed commit, once the local gate
passes, and copied to `~/oxide-playtest` as
`pokeplatinum-oxide-<commit>.nds`, the name his saves follow. The test kit's
ROM (`make testkit`) is built only when he asks for one (Ian, 2026-12-24). His
melonDS fork is built there too, with
`C:\Users\Ian\src\build-melonds.sh`. Open no pull request: it would start a
GitHub Actions build.

## Landing

`tools/oxide/merge-branch.sh <branch>`, run on the PC, merges a branch, builds
the merged tree, runs the gate, and pushes `oxide` only on a pass. The gate
runs the checks the change can reach, the scorer's own only when the scorer
changes (Ian, 2026-12-24); `--full` runs them all, as for the alpha ROM. The
`land-branch` skill has the steps, and `docs/oxide/restart-checks.md` shows
what a clean gate looks like.

## Cloud threads

A cloud thread clones `oxide`, builds ROMs (the first `make rom` fetches the
compiler, and spends about a minute retrying two downloads), and works on its
own branch. It never pushes to `oxide`.

- Run `git fetch --depth=1 origin main:main` before the encounter tools' tests,
  which read vanilla data from `main`.
- It has no base ROM, vanilla ROM, donor ROM or balance reference data, and
  skips the checks that need them (Ian, 2026-09-25). They run when the PC lands
  the branch.
- After a battle change, play it with the self-playing test kit
  (`docs/oxide/self-test.md`), and a story, event or item change from a made
  save (`docs/oxide/save-maker.md`). No other emulator is allowed.
- Gate a branch with `bash tools/oxide/integrate.sh --verify-only --since
  origin/oxide`, the checks its landing will run. It lists what it skipped.
- Report failures first, then what was done and checked, then what waits on
  Ian.

## Tools and skills

The skills in `.claude/skills/` hold the procedures and the docs hold the
facts; each skill's description says when to use it. Helpers' types are in
`.claude/agents/`.

- `import_base_rom.py` carries edits from Ian's DSPRE-edited base ROM into
  `res/`, and `verify_narcs.py` proves a rebuild reproduces a reference ROM's
  tables.
- `scriptdis.py` disassembles and round-trips field scripts. `bulk_scripts.py`,
  `bulk_events.py` and `bulk_text.py` regenerate what the build gets wrong
  against the base ROM; their `--dry-run` is the check. `mapdiff.py` and
  `checkmap.py` work one map at a time.
- `encounters/` is the encounter tool, the Platinum OxiDex (OxiDex for short).
  Its `gameorder.py` answers who uses a Pokemon, a move or an item, what the
  player can have by a split or a place, and the whole game in play order.
- `test_rulings.py` holds the data to Ian's rulings on every landing, and
  `weekly_check.py` gathers the weekly page's facts (`weekly-check`).
- `live_watch.py` attaches to Ian's melonDS while he drives (`debug-live`).

All are under `tools/oxide/`. The reference ROMs are pinned on the PC:
`~/roms/base.nds` (the base ROM, also under its date), and
`~/roms/vanilla.nds`, a byte-exact Rev 1 build to reuse, never rebuild.
