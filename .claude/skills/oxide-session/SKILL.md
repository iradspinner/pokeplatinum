---
name: oxide-session
description: Start-of-session and end-of-session protocol for the Platinum Oxide project (the pokeplatinum fork on branch oxide). Use this at the start of every session in this repo before doing anything else, and again before ending a session or handing work back to Ian, whether or not the user mentions it. Also use it whenever a session is about to commit, push, update the tracker, or record a finding, because it says where each kind of fact lives.
---

# Oxide session protocol

This project runs several Claude sessions in parallel on one branch, and the
docs drifted apart badly the first day that happened: a resume hash fifteen
commits stale, three files disagreeing on status, three merge conflicts in one
tracker. The rules below exist so that does not recur. They are short because
the facts they point at live in the docs, not here.

## Starting

1. Read `docs/oxide/design-doc.md` in full, then `docs/oxide/tracker.md`. The
   design doc is facts and rules; the tracker is status. Neither carries a commit
   hash on purpose.
2. Run `git status` and `git log -1`. The tree should be clean and `HEAD` is the
   resume point. If the tree is dirty, another session is mid-work in this
   checkout: do not touch its files and say so. Then run
   `python3 tools/oxide/deferred_check.py` and read the tracker's Scheduled
   list. An entry that is due is checked against today's state before it is
   done: if its "Why:" no longer holds, or its "Unneeded if:" has come true,
   ask Ian instead of acting. A date is not an order; on 2026-10-01 a dated
   note had two workflows switched back on that the new CPU had made
   unnecessary.
3. All open work lives in `docs/oxide/tracker.md` (Ian, 2026-10-13): read
   its first page, add your items there and tick them there. The old track
   docs (`encounter-tool-build-plan.md`, `balance-plan.md`,
   `trainer-scoring-handoff.md`) are reference for how those tools work, and
   no session owns files.
4. On a worktree branch, run `git merge oxide` before anything else, resolve
   any conflict in your own files, and run your own suites. A branch cut before
   a change on `oxide` otherwise finds out only at the integration gate: the
   encounter branch's `test_m8` still expected 468 moves when `oxide` had 923.
5. Say in one or two sentences what this session will do, then do it.
6. Do the work on a branch of your own, in a worktree (`EnterWorktree` or `git
   worktree add`) whenever another session may be using the checkout, and push
   it when its tests are green. A thread on Ian's PC lands it on `oxide` with
   `tools/oxide/merge-branch.sh`, which builds the merged tree there and runs
   the gate on that ROM (the `land-branch` skill). That can be this thread, if
   it runs on the PC.

## While working

- Never reformat a whole `res/` JSON file. Edit it through
  `tools/oxide/jsonstyle.py`, the tool that owns it (the OxiDex for encounter
  tables), or by hand in the file's own style. Upstream merges depend on it.
- Never delete, move or overwrite a base ROM (the pins in `~/roms/` and the
  originals on G:) or the pinned vanilla build (`~/roms/vanilla.nds`). Every
  verify tool compares against them.
- A change to any table the base ROM also has must be declared as intended
  divergence in the register of the tool that checks it, or the integration
  gate fails. The registers: in `tools/oxide/verify_narcs.py`, `DIVERGED`
  (species and move records) and its siblings `DIVERGED_MEMBERS`,
  `PERSONAL_ABILITIES_DIVERGED`, `MAP_HEADERS_DIVERGED` and `CONTENT_ARCHIVES`;
  in `tools/oxide/import_base_rom.py`, `AUTHORED` (encounters),
  `MOVES_DIVERGED`, `TRAINERS_DIVERGED` (with `trainers_diverged.json`) and
  `TEXT_BANKS_SKIPPED`; and `DIVERGED` in `tools/oxide/bulk_scripts.py` and
  `tools/oxide/bulk_events.py`.
- A change that moves anything in the save file gets a row in
  `docs/oxide/save-layout.md`. Saves made before it will not read correctly and
  Ian needs to know to start a new game. The trigger is not "did I edit a save
  struct" but "does anything sized by a constant I changed end up in the save":
  the dex flags grow with `NATIONAL_DEX_COUNT`, and Easy Chat word ids (stored
  in mail) shift whenever a text bank of names grows. Both have been missed.
- Do not "improve" something while a faithful carry-over of it is being
  verified. Cleanups are their own commits afterwards.
- Ian's writing rules are in `~/.claude/CLAUDE.md`, which every session and
  subagent loads. A hook refuses a dash or a banned phrase in Markdown and in
  commit messages; the rest is on you.
- Run any heavy or parallel job (a planner reading, a rescore, a worker pool)
  under `tools/oxide/capped`, which stops the job at a memory cap instead of
  letting it run WSL out of memory. On 2026-10-02 a 30-process planner run did
  that, WSL crashed, and every session on the machine died. Size a worker pool
  by the memory each worker needs, not only by the core count.
- In a session started inside a worktree, edit files with the Edit and Write
  tools and run plain commands; do not feed a script to Python or the shell as
  inline text (a heredoc or `python3 -c`). Claude Code's worktree guard refuses
  any command it cannot prove keeps git inside the worktree, and inline text
  that merely mentions git, or is long enough to be "too complex", trips it.
  The guard stays: it keeps a worktree session's git off the shared main
  checkout, where every branch lands (Ian, 2026-10-02).

## Ending

Run these in order; skipping one is how the next session starts confused.

1. **Tracker.** Tick what finished, then move each finished block verbatim to
   `docs/oxide/tracker-archive.md` under the same heading, leaving a one-line
   pointer, so the tracker holds open work only (`integrate.sh` warns past
   9,000 words). A trap still in force goes in a skill or the findings log
   first, because the archive is read only when pointed at. Add what changes
   what happens next, keep the "Where things stand" block true for `HEAD`, and
   keep entries short, pointing at the file that holds the detail. Anything
   to be done on a later day or once something happens goes in the Scheduled
   list with its "Why:" and "Unneeded if:". If this session changed something
   an entry rests on (hardware, a ruling, a dropped feature), update every
   entry, doc and memory resting on it in the same commit.
2. **Findings.** A durable fact learned this session (a correction, a defect, a
   measurement, a format detail) goes in the design doc's section 8 findings log,
   dated, and the design doc's version and date at the top are bumped. Status
   does not go there.
3. **Waiting on Ian.** Anything only he can answer goes in the tracker's
   "Waiting on Ian" list, and anything only he can test in
   `docs/oxide/ingame-checklist.md`. A commit message that says "blocked on
   Ian" without an entry is a gap.
4. **Mirror.** `bash tools/oxide/sync-docs.sh` if any file under `docs/oxide/`
   changed. A new file it has no mapping for goes to `notes/` with a gate
   warning; add a mapping when it belongs elsewhere.
   It runs only on `oxide` and refuses on any other branch, so a track branch
   adds the mapping and leaves the run to `merge-branch.sh`.
5. **Commit and push** your branch (only a landing pushes `oxide`). Stage
   files by name, never `git add -A` or `git add .`: sessions share this checkout, and a sweep
   commits another session's half-written files under your message (it has
   happened). Commit messages explain why and record what was verified; the
   attribution trailer is in the session's system reminder.
6. **Report** to Ian in a few sentences: what landed, what was verified and how,
   what is waiting on him. Lead with anything that failed. A report doc, a
   reading or a plan meant for him opens with a one-page summary: the outcome,
   his action items, the next steps and how long each takes (Ian, 2026-10-06);
   the detail goes below it, since he does not read long docs in full.

## Verification, the short list

The full restart check-list is `docs/oxide/restart-checks.md`, and
`bash tools/oxide/integrate.sh --verify-only` builds the ROM and runs all of
it without merging anything (`--rom <ROM>` checks a ROM built already). The minimum before calling a data or engine change
done is a built ROM plus the verify tool that covers what changed, and the
emulator test written into `docs/oxide/ingame-checklist.md` for Ian.

Emulator work is the `debug-live` skill: Ian runs melonDS on Windows and
drives, and the agent attaches over the GDB stub and reads. Never launch your
own emulator.

## Handing a task to a subagent

Delegate a task to a background general-purpose agent when it can run in
parallel with other work, or when it is a long read (a catalogue, a survey, a
batch of tables) whose detail this session does not need to hold; Ian has made
that a standing preference. Do the rest inline. A subagent runs on the same
model as this session unless its agent type in `.claude/agents` says
otherwise (`big-review` at xhigh effort for a docs pass, a QA pass or a risky
merge's review, and `lookup` on Haiku for read-only lookups; Ian,
2026-10-21), and it starts cold. Keep here anything that needs judgment
across the project and the report itself, since a subagent's report never
reaches Ian. The brief has to carry everything:

```
Repo ~/pokeplatinum, branch <oxide, or the worktree to work in>. Invoke the
<skill> skill first. Skip CLAUDE.md's start-of-session reading list (the
design doc and the tracker, about 20,000 words) unless this brief names a
part of them: everything the task needs is here.

Task: <what to produce and why, in a paragraph>.

Already there: <tools, files and earlier results to build on, with paths>.

Rules that bite: stage files by name; never reformat a res/ JSON file (edit
through jsonstyle.py, the tool that owns it, or by hand in its style); never
launch an emulator; edit only <files or directories>.

Write to: <paths>. <Commit on the worktree branch / leave uncommitted>.

Done means: <the check that must pass, and its command>.

Report: failures and anything unverified first, then what changed with paths,
then what was checked and how. Under <N> words.

<paste the "Hard rules" section of ~/.claude/CLAUDE.md here>

Each change is judged for its effect on difficulty, by judgement: a change
that doesn't materially move a fight stales nothing and waits on no rescore
(the standing rulings' first entry).
```

Read the result before relaying it: rerun its check, look at the diff, and
say in the report what you did not verify.
