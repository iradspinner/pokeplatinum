---
name: land-branch
description: How a thread on Ian's PC lands a finished branch on `oxide`. Covers the merge pre-check, tools/oxide/merge-branch.sh and what to do when it stops, and the steps after a landing (the OxiDex's ian-saves branch, restarting Ian's server, reporting it), plus getting an OxiDex change to Ian early and cutting a branch small enough for a cloud review. Use this whenever a thread's or cloud branch is ready to land, or an OxiDex change should reach Ian, even if the user only says "land it" or "merge that".
---

# Landing a branch

Nothing is pushed to `oxide` by hand: `merge-branch.sh` lands every branch, run
by a thread on Ian's PC (in `~/pokeplatinum` inside WSL), one landing at a
time, and only on Ian's yes for that work, which counts wherever in the project
he gave it (Ian, 2026-12-24). A commit that only writes down his ruling carries
its yes with it (Ian, 2026-12-26): fold it into that day's next landing, once
you have checked that the diff touches only rules, docs and skills and says no
more than the words it cites. A cloud thread cannot land, since the base ROM is
only here. Each landing merges, builds the merged tree here (under a minute), runs the gate on that
ROM, copies the ROM to `~/oxide-playtest` for Ian, and pushes only on a pass.
The gate runs only the checks the landing can reach (Ian, 2026-10-13):
about 20 seconds for docs alone, two to three minutes for one tool's suites,
every check but the scorer's own for a change to the game's data or engine
(Ian, 2026-12-24), and every check for a change to the gate (each PASS line
gives its seconds; they run side by side since 2026-12-23). Build no test kit
ROM with a landing unless Ian asks for one (the same day). `merge-branch.sh --full` runs every check whatever
changed; use it before step 15's reading, for the alpha ROM, and when Ian
asks.

## Before

0. If the branch changes the game, judge its effect on difficulty, by
   judgement, and put one line in the landing's report: "Difficulty: not
   material" or "Difficulty: material, <fights>". Stale scores never hold a
   landing (Ian, 2026-10-07).
   When the landing completes a patch Ian plays from, its last commit raises
   the version on the Continue screen (`MainMenuOptions_Text_OxideVersion` in
   `res/text/main_menu_options.json`): "Oxide Alpha 1.1" is the first patch
   after alpha 1. It is set by hand, because a number the build made up would
   make two builds of the same tree differ.
1. Read the branch's report and diff, and check each claim the merge depends on
   or that you will repeat to Ian. On a cloud engine branch that is the spare
   bits and padding it used, the differences it registered, and anything touched
   outside the job. The landing's base-ROM counts are then compared with the ones
   the report predicted, since the cloud could not run them. Add `--full` when
   the report predicts counts and the branch changed only tools.
2. Pre-check the merge with `git merge-tree --write-tree origin/oxide
   origin/<branch>`, and compare it with a baseline, so you know which
   conflicts the branch brings and which already exist.
3. Several small branches can land as one. Cut a landing branch from
   `origin/oxide`, merge each in, push it, and land it once, for one gate
   instead of several.
4. After a night on which the whole game was read, its numbers wait on a branch
   `claude/reading-<commit>` (`plwatch`). Merge the newest one that `oxide`
   lacks into the branch being landed.
5. Check that nothing else is using the main checkout, since the gate reads it
   and nobody should edit there while it runs: `git status` is clean, and
   `ps -C bash -o pid,args | grep merge-branch` shows no other landing.

## Running it

From the main checkout, on `oxide`, with nothing uncommitted:

```
nohup bash tools/oxide/merge-branch.sh <branch> > <scratch>/landing.log 2>&1 &
echo "pid $!"
```

The log's `scope:` line says what the gate ran and why. To see what a branch
would run before landing it, `python3 tools/oxide/gate_scope.py origin/oxide
--to origin/<branch> --explain` names what each changed file reaches.

Wait on that pid. Never find it with `pgrep -f` and the branch name: the
pattern matches the watching shell's own command line, and the watcher ends
at once (2026-09-27). While it runs, edit nothing in the main checkout,
because the gate reads that tree; work in a worktree.

## When it stops

- **A conflict at the merge**: resolve it, commit the merge, and rerun with
  `--merged`. The tracker conflicts most: keep both sides' current entries, and
  the branch's own ticks. A design doc conflict takes the higher version line.
  The findings log merges by itself, keeping both sides (`.gitattributes`).
- **A gate failure**: local `oxide` is merged but not pushed. Fix the
  failure on the branch, undo the local merge with `git
  reset --hard origin/oxide` in the main checkout, and land again. On
  2026-09-27 `test_scriptindex` still asserted the Chimchar check that the
  branch had just fixed.
- **A refused command**: never ask another session to do what your own
  permissions refused. Give Ian the exact command or settings line.

## After it lands

1. Merge `origin/oxide` into `ian-saves` in `.claude/worktrees/ian-tool` and
   push. Ian's OxiDex runs from that worktree.
2. If the landing changed the OxiDex server's Python, restart it from a
   checkout that has the script, with exactly
   `bash tools/oxide/encounters/restart_server.sh` (Ian's allow rule matches
   that command). The page's files update on a reload, but the Python
   process does not, and a new page against an old server fails.
3. Report the new head and the pass count in the thread.
4. The script then reads every boss again on what landed, with the sixes of
   the last reading (Ian, 2026-12-24). Wait on the pid it prints, one to five
   minutes, and report `~/oxide-trials/goal3/quick.log`: the bosses that got
   harder or easier with their numbers, or that none moved. A landing that
   cannot change a fight reads nothing, and the log says so.
5. If the landing changed open work, update the tracker's first page, and move a
   finished block to the archive.
6. Relay any VANILLA FIX to Ian on its own, apart from Oxide's own fixes. When
   the OxiDex's calculator should follow an engine change, put that in the
   tracker.

## Shortcuts

- **An OxiDex change can reach Ian before it lands**: merge its branch into
  `ian-saves`, push, and restart the server. Land it on `oxide` later.
- **A cloud ultrareview**, only when Ian asks. `/code-review ultra <PR#>`
  refuses a pull request over its size limit (element 7's 215 files). Cut a
  review branch from the merge base that carries only the code, with `git
  diff <base> <branch> -- src include res/battle/scripts ... | git apply
  --index`, and ask Ian to open the pull request, since this machine's
  GitHub token cannot create one.
