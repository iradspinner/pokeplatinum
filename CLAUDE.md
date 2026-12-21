# Platinum Oxide

This fork of pret/pokeplatinum is the source of truth for the Platinum Oxide
project: porting the engine expansions of Hardlove Gold (an hg-engine
HeartGold hack) into Pokemon Platinum by editing this decomp directly.

Start every session by reading, in order:

1. `docs/oxide/design-doc.md`   what the project is, ground truth, scope, working rules
2. `docs/oxide/tracker.md`      open work, what is next, what waits on Ian
3. The `docs/oxide/phase*.md` notes and `docs/oxide/tracker-archive.md`
   (finished work) only as the tracker points you to them

Then say in one or two sentences what this session will do, and do it.

## Working rules (short form; the design doc has the full list)

- **Each change is judged for its effect on difficulty, by judgement** (Ian,
  2026-10-07: "this should dictate every single decision on every single
  agent"). Every landing commit says, in one line, "Difficulty: not
  material" or "Difficulty: material, <fights>". The whole ruling, with what
  counts as material and when readings happen, is the first entry of
  `.claude/rules/standing-rulings.md`.
- Work on `oxide` or a branch cut from it. Never commit to `main`; `main`
  tracks upstream pret.
- Every data change is verified by rebuilding (`make rom`; see Build) and,
  where a reference exists, comparing the rebuilt NARC to it with
  `tools/oxide/verify_narcs.py`.
- Edit `res/` JSON files with `tools/oxide/jsonstyle.py` helpers or by hand in
  the same style; never reformat whole files (the repo's formatting is not
  uniform and reformatting makes upstream merges painful).
- Ian's writing rules are in `~/.claude/CLAUDE.md`, which every session and
  subagent loads, and a hook refuses a dash or a banned phrase in Markdown and
  commit messages. Paste its "Hard rules" into any subagent brief (the brief
  template is in the `oxide-session` skill).
- Ask before doing anything expensive to redo or hard to reverse.
- An instruction to act on a later day, or once something happens, lives only
  in the tracker's Scheduled list, with why it exists and what would make it
  unneeded. A date is not an order: before acting on an entry, check its
  reason against today's state, and ask Ian if it no longer holds (Ian,
  2026-10-01). `tools/oxide/deferred_check.py`, run by the gate, refuses an
  entry without its reason, an entry past due, and a dated deferral anywhere
  else.
- When the permission check refuses an action a task needs, stop the task and
  tell Ian what was refused and why it was needed. Never work around it (Ian,
  2026-10-01).
- Update the tracker at the end of every session and commit it; a finished
  tracker block moves verbatim to `docs/oxide/tracker-archive.md`.
  If any `docs/oxide/*.md` file changed this session, also run
  `tools/oxide/sync-docs.sh` to mirror it to the project folder on the G:
  drive, which a separate chat surface works from. It runs only on `oxide`,
  so on any other branch the landing runs it.
- Never delete, move, or overwrite a base ROM in the project folder. Since
  2026-09-26 the base ROM is Ian's `Test.nds` of 2026-08-31, copied there as
  `Platinum Oxide base ROM 2026-08-31 (from Example ROM Test.nds).nds`; the
  earlier `Platinum Unlocked - Challenge - Adjusted v1.1.nds` stays as the
  record of 2026-08-11. The base ROM is what every verify tool compares the
  build against (design doc, rule 3).
- A few files deliberately no longer match the base ROM, `scripts_common`
  first among them. The `bulk_*` tools keep their own list of these and skip
  them; do not "fix" a mismatch the tracker or its archive says is intended.
- Stage files by name when committing, never `git add -A` or `git add .`;
  sessions share this checkout and a sweep commits another session's
  in-progress files under your message.
- All open work lives in `docs/oxide/tracker.md`, its first page the road to
  the alpha and what waits on Ian (Ian, 2026-10-13). The old track status
  homes (`balance-plan.md`, `encounter-tool-build-plan.md`,
  `trainer-scoring-handoff.md`) and `alpha-readiness.md` are reference now,
  and no session owns files. Ian runs the project from its project chat,
  which plans and keeps track (Ian, 2026-12-21, retiring the Oxide Overseer).
  Each piece of work has its own thread and its own branch, in a worktree when
  another session may be using the checkout. A thread on Ian's PC lands each
  branch on `oxide` with `tools/oxide/merge-branch.sh`, one at a time; the full
  gate, the base-ROM checks and the scorer's readings run there too. The fight
  simulator, its AI and the scorer still change only with Ian's approval.
- Do not "improve" a carried-over map, script or table while a faithful
  carry-over is being verified; `checkmap.py` compares against the base ROM.
  Cleanups (re-humanising generated scripts, unifying the clown gifts) are
  backlog items done afterwards, as their own commits.

## Skills

Project skills in `.claude/skills/` hold the procedures; the docs hold the
facts. Use them by name: `oxide-session` (start and end of every session),
`port-element` (any Phase 4 engine element), `author-table` (any encounter
table work), `carry-over-map` (scripts, events and text for one map),
`read-donor` (anything from the Hardlove ROM), `oxide-spreadsheets` (Ian's
design sheets on G:, with the synced `xlsx` skill for the mechanics),
`debug-live` (any in-game bug, with Ian driving melonDS), `cloud-job` (writing,
running or merging a cloud session's job), `ruling` (recording any decision of
Ian's everywhere it must be read), `playtest-day` (a session of in-game
checks from `docs/oxide/ingame-checklist.md`), `doc-links` (a clickable,
rendered link for any doc Ian is pointed at), `balance-rules` (Ian's
rulebook for any learnset, trainer, item or fight-scoring work),
`save-change` (anything that moves what the save stores) and `land-branch`
(landing a finished branch). In
`.claude/commands/`, `/integrate` merges every track into `oxide` and runs the
full verification gate, `/qa-pass <base>` reviews and re-checks a range of
commits and writes up the findings, and `/docs-pass` audits the docs, skills and
this file against the tree. In `.claude/agents/`, every helper's type: `big-review`
runs a docs pass, a QA pass or a risky merge's review at xhigh effort,
`worker` builds engine, AI, simulator, scorer and data changes on Opus at
high, `routine` does mechanical, fully specified jobs on Sonnet at medium,
and `lookup` answers a read-only lookup on Haiku (Ian, 2026-10-21; the
standing rulings).

A hook in `.claude/settings.json` refuses `git add -A` or `.`, launching an
emulator, and committing a file that carries the scratch marker
(`.claude/hooks/oxide_guard.py`); each refusal says which rule applies and
what to do instead. Cloud threads do not run that file's hooks, so git runs
the commit rules itself, everywhere: `.githooks/` refuses a commit that adds
the scratch marker, or a dash or banned phrase in Markdown or the message
(`commit_checks.py`), and runs the encounter linter on any commit that
touches the encounter tables or tool. A clone enables it once with
`git config core.hooksPath .githooks`; check that `git config core.hooksPath`
prints `.githooks` before the first commit of a cloud thread.

## Build

See `docs/oxide/setup-fork-and-wsl2.md`. `make` for a checked build of the
unmodified tree; `make rom` for an unchecked rebuild after edits. Output:
`build/pokeplatinum.us.nds`.

Builds run on this machine with no job limit, and a local ROM matched
GitHub's build of the same commit byte for byte for as long as that build
ran. Run any heavy or parallel
job under `tools/oxide/capped`, which stops it at a memory cap rather than
let it run WSL out of memory (the design doc's findings log has both
histories: the degraded CPU of 2026-09-22 and the WSL crash of 2026-10-02).

Hand Ian a ROM built here from a pushed commit as soon as the local gate
passes (Ian, 2026-10-06: waiting for GitHub's SHA-1 was a guard against the
old CPU; GitHub's build is retired, so a build that looks wrong is rebuilt
clean here), copied into
`~/oxide-playtest` as
`pokeplatinum-oxide-<commit>.nds` (the test kit, from `make testkit` on the
same tree, as `pokeplatinum-oxide-testkit-<commit>.nds`), the names his saves
follow.
**No GitHub Actions, for good** (Ian, 2026-10-01 for the private repos and
2026-10-28 for this one): every ROM is built here, the private ROM builder
and `fetch-rom` are retired, and Ian's melonDS fork is built on his PC with
MSYS2 (`C:\Users\Ian\src\build-melonds.sh`, since 2026-10-06). This public
repo's ROM build stopped when the account's free Actions ran out on
2026-10-07, and Ian retired it on 2026-10-28 ("local builds are enough"):
its workflow is disabled on GitHub and deleted here.

## Cloud sessions

A Claude Code cloud session (claude.ai/code, set up on 2026-09-25) works on a
fresh Ubuntu VM with four healthy cores, so it can build and run heavy
analysis without tying up this box. Its environment runs
`tools/oxide/cloud-setup.sh` and sets `OXIDE_CLOUD=1`, and `make rom` fetches
the compiler itself on first use.

Its checkout carries only its own branch, and the encounter tools read vanilla
data from `main`, so run `git fetch --depth=1 origin main:main` before their
tests (`integrate.sh` does it itself). Its environment must also allow
`wrapdb.mesonbuild.com`, where meson fetches two subproject patches. One
harmless oddity: a first build spends about a minute on retries, because the
session may reach only this repo on GitHub and two subproject downloads fall
back to mirrors. The environment passed its smoke test on 2026-09-25: a clean
build matched GitHub's SHA-1, and the gate had no failures.

It has no `~/.claude/`, so Ian's writing rules and the rulings kept in memory
are in `.claude/rules/` instead, and a repo copy of his style hook runs there.
It has none of the files outside the repo either: no base ROM, no vanilla
ROM, no donor ROM, no balance reference data. Ian ruled (2026-09-25) that
cloud sessions skip those checks. `integrate.sh` lists what it skipped under
one warning, and still checks the build, the encounter tables against their
JSON, and every test suite that needs no reference file. Anything that needs
the base ROM is checked locally after the work merges.

A cloud session works on its own branch, named `cloud/<track>-<topic>`, and
never pushes to `oxide`. It gates that branch with `bash tools/oxide/integrate.sh
--verify-only`, which checks any branch; `sync-docs.sh` runs with the landing.
It reports through the branch: its last commit message says what was done and
checked, failures first, and anything waiting on Ian. A thread on Ian's PC
reviews the branch, runs the base-ROM checks, and lands it. The `cloud-job`
skill holds the rules of a job from both ends, so a prompt can be short.

## Tools

`tools/oxide/import_base_rom.py` carries edits from Ian's earlier DSPRE-edited
ROM ("the base ROM") into `res/`. `tools/oxide/verify_narcs.py` proves a
rebuild reproduces a reference ROM's tables. `scriptdis.py` disassembles and
round-trips field scripts; `bulk_scripts.py`, `bulk_events.py` and
`bulk_text.py` regenerate whatever the build still gets wrong against the base
ROM (their `--dry-run` doubles as the check); `mapdiff.py` and `checkmap.py`
work one map at a time. `tools/oxide/encounters/` is the encounter tool, the Platinum OxiDex (OxiDex for short), with
its own tests and CLI (see its build plan). `tools/oxide/live_watch.py` attaches
to Ian's melonDS on Windows over its GDB stub while Ian drives the game; never
launch your own emulator (`docs/oxide/setup-fork-and-wsl2.md` part 5b, and the
`debug-live` skill). The base ROM itself lives outside the repo (see the design
doc for its path on Ian's machine); a copy is pinned at `~/roms/base.nds`,
with dated pins `~/roms/base-2026-08-31.nds` (the same file) and
`~/roms/base-2026-08-11.nds` (the base until 2026-09-26). A
byte-exact vanilla Rev 1 build (built once from `main`) is pinned at
`~/roms/vanilla.nds` for `import_base_rom.py --vanilla` and
`verify_narcs.py --ref`; don't rebuild it, reuse the pinned copy.
`tools/oxide/merge-branch.sh <branch>` lands one branch: merge, a local build
of the merged tree, the gate on that ROM, and a push only on a pass. The gate
runs only the checks the landing can reach (`tools/oxide/gate_scope.py` works
them out from the code; a change to the game's data, the engine or the gate
runs them all), and `--full` runs every check, as before the alpha ROM (Ian, 2026-10-13). `tools/oxide/sync-docs.sh` mirrors
`docs/oxide/` to the project folder, and a file it has no mapping for goes to
`notes/` with a warning. The full restart check-list, with what a clean gate
looks like, is `docs/oxide/restart-checks.md`.
