---
name: cloud-job
description: How Platinum Oxide runs a job in a Claude Code cloud session, from both ends. For the project chat, how to write the short brief that starts the job; for a thread on Ian's PC, how to review and merge the branch that comes back. For the cloud session itself, the rules of the job, from branch name to the report commit. Use this whenever a session is about to hand work to the cloud, is itself a cloud session (OXIDE_CLOUD=1) starting a job, or has a cloud/* branch to review or merge, even if the user just says "give me the cloud prompt" or "the cloud branch is back".
---

# A cloud job, end to end

Cloud sessions run on four-core VMs apart from this machine, so they take long
jobs (engine changes that need many builds) without tying it up. They cannot see the base
ROM, the vanilla ROM, the donor ROM or the balance references, so they cannot
land their own work. The job has three parts: a short brief the project chat
writes (Ian can also paste it into claude.ai/code himself), the job itself
under the rules below, and the review and merge by a thread on Ian's PC, which
runs the checks the cloud skipped.

## 1. The brief (project chat)

The prompt stays short because this skill carries the rules:

```
Use the cloud-job skill. Job: <what to do, naming the tracker entry and Ian's
rulings by date, and anything to leave alone>. Branch: cloud/<track>-<topic>,
cut from origin/oxide.
```

Before a job that rewrites game data at scale (learnsets, trainers, tables,
move data), put its outcome to Ian in one plain sentence ("this replaces 389
level-up lists with ...") and wait for a yes; the prompt is written from
that sentence, not from a recorded option. Write into the prompt the
pitfalls its source docs already name: levels past the League cap, a
reference hack's own changes to a move it teaches, dead-weight moves.

Name every exclusion Ian made, since the session cannot ask. Suggest the
model with it: Opus 5.5 at Medium for a data pass or a small engine fix, at
High for anything touching the type chart, turn order, or many abilities at
once. Record the job in the tracker, and start a
watcher for the branch's report commit (a `git ls-remote` loop every five
minutes that stops on a commit subject containing "report").

Two jobs can run at once when they touch different files. Two that both edit
`battle_lib.c` or the effect scripts go one after the other.

## 2. The job (cloud session)

Setup: read CLAUDE.md, `docs/oxide/design-doc.md` and `docs/oxide/tracker.md`;
run `git fetch --depth=1 origin main:main` before the encounter tests; the
first `make rom` fetches the compiler. Build `origin/oxide` once before
changing anything and note its SHA-1: it should match the SHA-1 the
last landing printed for that commit, which the brief carries
(GitHub's build is retired, 2026-10-28), and a match shows the VM's
toolchain is sound. If it does not, move `build/` aside and build clean
once more before looking for a cause: a VM's first build has differed in
untouched library code and matched on the second (findings log,
2026-09-27).

Rules that bite:

- Work only on the named `cloud/` branch. Never push to `oxide`.
- One commit per rule, move or fix. Build each and compare it with the
  previous commit's ROM using `tools/oxide/romdiff.py`; the `port-element`
  skill says when its explain step has to be run by hand.
- Give each change a test-kit entry where the kit can show it
  (`docs/oxide/test-kit.md`), and build `make testkit` to confirm the
  ordinary ROM did not change. A field menu holds 28 entries; page a menu
  before it grows past that.
- Register every intended difference from the base ROM in the tool that
  checks it (the `oxide-session` skill lists the registers), so the
  landing's base-ROM checks stay green. Say in the report the counts those
  checks should now show.
- Engine work follows the `port-element` skill's battle engine traps: new
  battle state goes in spare bits or padding, never a new field (it lists
  which bits are taken), and a computed power keeps table power 1, never 0.
- A fix to a bug that is also in vanilla Platinum is its own commit with
  "VANILLA FIX" in the subject.
- No session owns files (Ian, 2026-10-13), but the fight simulator, its AI
  and the scorer change only with Ian's approval: a job that needs to change
  them stops and asks in the report. Ian answers in the project.
- In-game checks go in `docs/oxide/ingame-checklist.md`, in the section
  where a playtest day meets them. Questions go under the tracker's "Waiting
  on Ian". Tick the job's own tracker item. Keep the tracker under 9,000
  words by moving finished blocks to the archive verbatim.

Gate with `bash tools/oxide/integrate.sh --verify-only`. The sync-docs
failure is expected off `oxide`; the base-ROM and balance checks are skipped
by Ian's ruling.

The last commit is the report, and its message says, in this order: failures
and anything unverified first; each commit and what it does; how each was
checked, with ROM hashes; what the landing must run (the skipped checks and
their expected counts, sync-docs); what waits on Ian. Nothing has been seen
in game from a cloud session, and the report says so.

## 3. The review and merge (a thread on Ian's PC)

1. Read the report and the diff. Check each claim the merge depends on: the
   bits and padding used, the divergence registrations, anything touched
   outside the job.
2. Run `tools/oxide/merge-branch.sh cloud/<track>-<topic>`. It merges,
   builds the merged tree here, runs the gate on that ROM, and pushes only
   on a pass. The gate runs every check the branch can reach, which is all
   of them for engine or data work; add `--full` when the report predicts
   base-ROM counts and the branch changed only tools. On a conflict it stops;
   resolve by hand, commit, and rerun with `--merged`.
   - The tracker conflicts most. Keep both sides' current entries, take the
     job's ticks, and trim back under 9,000 words.
   - A design doc conflict takes the higher version line and keeps both
     findings-log entries.
3. Compare the gate's base-ROM counts with the ones the report predicted.
4. After the merge:
   - Relay any VANILLA FIX to Ian on its own, apart from Oxide's own fixes.
   - When the OxiDex's calculator should follow the engine, put it in the
     tracker.
   - Judge the change's effect on difficulty, by judgement (standing
     rulings, first entry): a material change names its fights for the
     next milestone reading; nothing waits on a rescore to merge.
   - Build the test-kit ROM (`make testkit`) if the job added kit entries,
     and update the tracker.
