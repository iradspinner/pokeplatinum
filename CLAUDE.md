# Platinum Oxide

This fork of pret/pokeplatinum is the source of truth for the Platinum Oxide
project: porting the engine expansions of Hardlove Gold (an hg-engine
HeartGold hack) into Pokemon Platinum by editing this decomp directly.

Start every session with `docs/oxide/tracker.md`, from the top to its
**Scheduled** heading: where things stand and what is next. Then list the
Scheduled entries' triggers with `grep -n '^- \*\*' docs/oxide/tracker.md`, and
read an entry whose trigger is the work in hand. The rest of the tracker is open
work by area: read the area you are working on.

Search `docs/oxide/findings-log.md` for the area before touching it, so a trap
already met is not met twice. Read `docs/oxide/design-doc.md` before work on the
engine, the base or donor ROM, or the project's scope, and not otherwise. Other
docs, and `docs/oxide/tracker-archive.md` (finished work), only as the tracker
points to them.

Ian's rulings are in `.claude/rules/`. `standing-rulings.md` always loads and
names the three subject files, which load only when a matching file is opened.

## Working rules

Each rule says why it exists and what would end it. Where no end is given, only
Ian's word ends it. When a reason no longer holds, tell him in the project chat;
never drop the rule yourself (Ian, 2026-12-26).

- **Work on a branch cut from `oxide`**, in a worktree when another session may
  be using the checkout, and never commit to `main`. Why: `main` is the
  untouched game, read with `git show main:<path>` wherever vanilla data is
  needed, since `res/` holds Oxide's. Ends if vanilla data is read from
  elsewhere.
- **Verify every data change** by rebuilding (`make rom`) and, where a reference
  exists, comparing the rebuilt NARC with `tools/oxide/verify_narcs.py`. Why: a
  ROM that builds can still hold the wrong data.
- **Edit `res/` JSON in its own style**, by hand or with the
  `tools/oxide/jsonstyle.py` helpers, and never reformat a file. Why: a reformat
  hides the real change and makes two branches conflict. Ends if every file gets
  one format.
- **Never delete, move or overwrite a base ROM**, in the project folder on G: or
  in `~/roms`. Why: every verify tool compares against them, and the base
  ROM can't be rebuilt (design doc, section 2). Ends when nothing is checked
  against them.
- **Leave a file that differs from the base ROM on purpose**, `scripts_common`
  first among them. The `bulk_*` tools keep the list. Why:
  regenerating one of them would bring back a freeze when a Repel is used. Ends
  when the `bulk_*` tools are retired.
- **Say when something is unknown, then open the file.** The ROM's bytes are the
  truth over what DSPRE shows. Why: DSPRE misreads widened fields, and a guess
  about the ROM gets taken for a fact.
- **New files live in the repo**: scripts in `tools/oxide/`, notes and generated
  tables in `docs/oxide/`. Why: a cloud thread's disk is wiped, and other threads
  can't see it.
- **Ask first** before anything expensive to redo or hard to reverse, and when
  the work turns on something only Ian can answer. Before a job that rewrites
  game data at scale, put its outcome to him in one plain sentence and wait for
  a yes. Why: a misread option once had 389 learnsets rewritten.
- **Stage files by name**, never `git add -A` or `git add .`. Why: a sweep
  commits stray files.
- **A commit message says why, and what was checked.** Why: it is where the next
  thread looks for the reason behind a change.
- **A commit that changes the game says how it changes difficulty**, in one line:
  "Difficulty: not material" or "Difficulty: material, <fights>" (the standing
  rulings say what counts). Any other commit leaves the line out. Why: fights
  were once re-read over changes that moved none. Ends once no fight is being
  tuned.
- **Update the tracker when open work changed**, in the same branch. A finished
  block moves word for word to the archive. Why: the tracker is the one place
  that says what is left, and it is read at every start.

The commit rules run as git hooks from `.githooks/`: a commit is refused if it
adds the scratch marker, or a dash or stock phrase in Markdown or the message,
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
ROM (`make testkit`) is built only when he asks for one (Ian, 2026-12-24),
since a landing's wait was growing by the day. His melonDS fork is built there
too, with `C:\Users\Ian\src\build-melonds.sh`. Open no pull request: it would
start a GitHub Actions build.

## Landing

`tools/oxide/merge-branch.sh <branch>`, run on the PC, merges a branch, builds
the merged tree, runs the gate, and pushes `oxide` only on a pass. The gate
runs the checks the change can reach, the scorer's own only when the scorer
changes (Ian, 2026-12-24); `--full` runs them all, as for the alpha ROM. The
`land-branch` skill has the steps, and `docs/oxide/restart-checks.md` shows
what a clean gate looks like.

A landing needs Ian's yes, unless the ROM comes out byte for byte the same (Ian,
2026-12-27). The game, rule files and his saves still ask.

## Cloud threads

A cloud thread clones `oxide`, builds ROMs (the first `make rom` fetches the
compiler, and spends about a minute retrying two downloads), and works on its
own branch. It never pushes to `oxide`.

- Run `git fetch --depth=1 origin main:main` before the encounter tools' tests,
  which read vanilla data from `main`.
- It has no base ROM, vanilla ROM, donor ROM or balance reference data, and
  skips the checks that need them (Ian, 2026-09-25). They run when the PC lands
  the branch. Ends if a cloud thread is given those files.
- Before engine work, build `origin/oxide` unchanged and compare its SHA-1 with
  the one the last landing printed. If they differ, move `build/` aside and
  build clean once before looking for a cause. Why: a fresh machine's first
  build has differed in code nobody touched.
- Make one commit per engine change or fix, and compare each ROM with the one
  before it (`tools/oxide/romdiff.py`). Why: a wrong byte is then traced to one
  change.
- Register every intended difference from the base ROM in the tool that checks
  it (`oxide-session` lists them), and say in the report what counts those
  checks should now show. Why: the thread can't run them, so the landing has to
  know what to expect.
- A job that turns out to need a change to the simulator, its AI or the scorer
  stops there and asks Ian in the project chat.
- Gate a branch with `bash tools/oxide/integrate.sh --verify-only --since
  origin/oxide`, the checks its landing will run. It lists what it skipped.
- Report failures first, then what was done and checked, then what waits on
  Ian. Why: he may read only the first lines.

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
  Its `testtrainer.py` prints the team Ian has on the Test Trainer, the one to
  read when he says to look at what it has now (`docs/oxide/line-tester.md`).
  Its `gameorder.py` answers who uses a Pokemon, a move or an item, what the
  player can have by a split or a place, and the whole game in play order.
  Its `fightweather.py` answers which weather or room a fight or a place has.
- `test_rulings.py` holds the data to Ian's rulings on every landing, and
  `weekly_check.py` gathers the weekly page's facts (`weekly-check`).
- `test_faults.py` checks the game's files for faults that show without playing,
  on every landing, and `nightly.py` plays what changed, in the cloud at night
  (`docs/oxide/nightly-play.md`).
- `live_watch.py` attaches to Ian's melonDS while he drives (`debug-live`).

All are under `tools/oxide/`. The reference ROMs are pinned on the PC:
`~/roms/base.nds` (the base ROM, also under its date), and
`~/roms/vanilla.nds`, a byte-exact Rev 1 build to reuse, never rebuild.
