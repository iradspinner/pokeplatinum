#!/usr/bin/env bash
# Land one finished branch on `oxide`: merge it, build the merged tree here,
# run the gate on that ROM, and push only if the gate passes. Platinum Oxide
# project. A thread on Ian's PC runs it for each branch it lands, one at a time,
# after reading the branch's report (the `land-branch` skill has the review that
# comes first).
#
# Steps, stopping at the first failure with nothing pushed to `oxide`:
#   1. On `oxide` with no uncommitted changes to tracked files; fetch, and
#      fast-forward onto origin/oxide if it moved.
#   2. Merge the branch. A conflict stops here: resolve it, commit the merge,
#      and rerun with --merged. The tracker conflicts most; keep both sides'
#      current entries (the `land-branch` skill says how).
#   3. integrate.sh --verify-only --since origin/oxide: `make rom`, then the
#      checks this landing can reach (Ian, 2026-10-13). origin/oxide is the tip
#      before the landing, since step 1 fast-forwarded onto it and --merged
#      leaves it there, so the scope is everything the push would add. A change
#      to the game's data or engine still runs every check; --full runs them
#      all whatever changed, for step 15's reading and the alpha ROM. Any
#      failure stops here. The ROM is copied to
#      ~/oxide-playtest/pokeplatinum-oxide-<commit>.nds, the name Ian's saves
#      follow.
#   4. Push `oxide`. GitHub's free build of the public
#      repo then prints the ROM's SHA-1, which should match the copy.
#   5. Start the quick re-read of every boss (plwatch quick), if the landing
#      can change a fight and no pause is on ($RUNS/paused).
#   6. Write how long the landing took on it, as a git note (refs/notes/landings),
#      which the weekly check reads, so a gate that grows is seen early (Ian,
#      2026-12-26). No commit changes, so the ROM keeps its name.
# From 2026-09-23 to 2026-09-29 the build ran on GitHub, because the old CPU
# could not build. The new CPU builds the same ROM byte for byte, and GitHub
# Actions in the private repos are off for good (Ian, 2026-10-01).
#
# Usage:
#   tools/oxide/merge-branch.sh <branch>             # origin/<branch>, or any commit
#   tools/oxide/merge-branch.sh --merged             # the merge is already committed
#   tools/oxide/merge-branch.sh --no-push <branch>   # stop after the gate
#   tools/oxide/merge-branch.sh --full <branch>      # every check, whatever changed
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO"

MERGED=0; PUSH=1; BRANCH=""; SCOPE=(--since origin/oxide)
while [ $# -gt 0 ]; do
    case "$1" in
        --merged) MERGED=1 ;;
        --no-push) PUSH=0 ;;
        --full) SCOPE=(--full) ;;
        -h|--help) sed -n '/^set -uo/q;2,$p' "$0"; exit 0 ;;
        -*) echo "merge-branch: unknown option $1" >&2; exit 2 ;;
        *) BRANCH="$1" ;;
    esac
    shift
done

die() { echo "merge-branch: $*" >&2; exit 1; }
say() { echo "merge-branch: $*"; }

# One landing at a time. A second one in this checkout would merge its files
# under the first one's running checks (2026-12-24). The lock goes with this
# process, so a landing that dies leaves nothing to clean up.
exec 9>"$(git rev-parse --path-format=absolute --git-common-dir)/oxide-landing.lock"
flock -n 9 || die "another landing is running here; wait for it to end, then run this again"

[ "$(git rev-parse --abbrev-ref HEAD)" = "oxide" ] || die "not on oxide"
[ -z "$(git status --porcelain --untracked-files=no)" ] || die "uncommitted changes to tracked files; commit or stash them first"

git fetch -q origin || die "git fetch failed"

if [ $MERGED -eq 0 ]; then
    [ -n "$BRANCH" ] || die "name a branch, or pass --merged"
    # Take the remote branch when there is one, since tracks and cloud sessions
    # push there; otherwise accept a local branch or a commit.
    if git rev-parse --verify -q "origin/$BRANCH^{commit}" >/dev/null; then
        REF="origin/$BRANCH"
    elif git rev-parse --verify -q "$BRANCH^{commit}" >/dev/null; then
        REF="$BRANCH"
    else
        die "no branch or commit called $BRANCH"
    fi
    if ! git merge-base --is-ancestor origin/oxide HEAD; then
        git merge -q --ff-only origin/oxide || die "oxide has diverged from origin/oxide; sort that out first"
    fi
    # A merge committed here but never pushed belongs to a landing that has not
    # finished, and this one would push it too.
    git merge-base --is-ancestor HEAD origin/oxide \
        || die "oxide here holds commits that were never pushed (git log origin/oxide..oxide); finish that landing first"
    if git merge-base --is-ancestor "$REF" HEAD; then
        say "$REF is already in oxide; nothing to merge"
        exit 0
    fi
    say "merging $REF ($(git rev-parse --short=9 "$REF"))"
    if ! git merge --no-edit "$REF" >/dev/null 2>&1; then
        echo "merge-branch: conflicts, resolve them, commit, then rerun with --merged:" >&2
        git diff --name-only --diff-filter=U | sed 's/^/  /' >&2
        exit 1
    fi
fi

HEAD_SHORT="$(git rev-parse --short=9 HEAD)"
LOG="$(mktemp "${TMPDIR:-/tmp}/merge-branch-$HEAD_SHORT.XXXX.log")"
say "building $HEAD_SHORT here and running the gate (log: $LOG)"
GATE_START=$SECONDS
bash tools/oxide/integrate.sh --verify-only "${SCOPE[@]}" >"$LOG" 2>&1 9>&-; GATE_RC=$?
GATE_SECONDS=$((SECONDS - GATE_START))
grep -E '^(FAIL|WARN)|^scope:|every count|^passed:|^failed:|^not needed:' "$LOG"
[ $GATE_RC -eq 0 ] || die "the gate failed (log above); oxide is merged locally but not pushed"
ROM="$HOME/oxide-playtest/pokeplatinum-oxide-$HEAD_SHORT.nds"
mkdir -p "$(dirname "$ROM")" && cp build/pokeplatinum.us.nds "$ROM" \
    && sha1sum "$ROM" | cut -d' ' -f1 > "${ROM%.nds}.sha1" \
    && say "ROM for Ian: $ROM (SHA-1 $(cat "${ROM%.nds}.sha1"))"

if [ $PUSH -eq 0 ]; then
    say "gate passed; --no-push given, so oxide is not pushed"
    exit 0
fi
git push -q origin oxide || die "could not push oxide"
say "pushed oxide at $(git rev-parse --short=9 HEAD)"

# How long it took. Losing a note loses one line of the weekly page, so nothing
# here can fail a landing that is already pushed.
KIND="$(sed -n 's/^scope: \(everything but\|everything\|[0-9]* files changed\).*/\1/p' "$LOG" | head -n 1)"
case "$KIND" in "everything but") KIND="game" ;; everything) KIND="full" ;; *) KIND="tools" ;; esac
NOTE="landing: $SECONDS s, gate and build $GATE_SECONDS s, $(sed -n 's/^passed: *//p' "$LOG") checks, $KIND"
git fetch -q origin +refs/notes/landings:refs/notes/landings 2>/dev/null
git notes --ref=landings add -f -m "$NOTE" HEAD && git push -q origin refs/notes/landings \
    && say "$NOTE" || say "the landing's time was not noted: $NOTE"

# The bosses on what just landed, before against after, in the background
# (Ian, 2026-12-24). It works in a worktree of its own, reads nothing when the
# landing cannot change a fight, and never holds a landing up.
RUNS="$HOME/oxide-trials/goal3"
if [ -f "$RUNS/paused" ]; then
    # Ian's pause (2026-12-27). The file says why, and deleting it ends the pause.
    say "the bosses are not read again, a pause is on: $(head -n 1 "$RUNS/paused")"
elif [ -f "$RUNS/readings.json" ]; then
    nohup python3 -m tools.oxide.balance.plwatch quick >"$RUNS/quick.log" 2>&1 9>&- &
    say "reading the bosses again (pid $!); the table comes in $RUNS/quick.log"
fi
