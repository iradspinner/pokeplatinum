#!/usr/bin/env python3
"""Gather what the weekly project check reads (Ian, 2026-12-24).

Platinum Oxide project. The `weekly-check` skill has the whole procedure and
the page it ends in; this script does the part a machine can, and judges
nothing. For the days since --since it prints:

  - dropped: open items (`- [ ]`) that left the tracker and that no doc,
    rule or skill still mentions, in words close to theirs;
  - put back: values under res/ that a landing changed back to one they had
    before, which is how an old copy overwrites an agreed change;
  - scheduled: every entry of the tracker's Scheduled list, since the gate
    flags only those with a date;
  - branches: pushed branches with work that never landed, and their age;
  - landings: how long each took, from the notes merge-branch.sh leaves, with
    the middle time of each kind this period and the one before it;
  - known breaks: how many rulings the data still breaks (test_rulings.py);
  - rules: every working rule with its reason and what would end it, so the
    page can name one that has run its course (Ian, 2026-12-26).

    python3 tools/oxide/weekly_check.py                     # the last 7 days
    python3 tools/oxide/weekly_check.py --since 2026-12-17

It needs the full history: `git fetch --unshallow origin` first in a cloud
clone (about 20 seconds). Writes nothing. A few seconds.
"""
import argparse
import collections
import datetime
import glob
import json
import os
import re
import statistics
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRACKER = "docs/oxide/tracker.md"
DATA = ["res/pokemon", "res/moves", "res/items", "res/trainers/data", "res/field/encounters"]
NONE = "0" * 40


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True, errors="replace",
                          check=True).stdout


def blobs(names):
    """{object name: bytes} for many objects through one git process."""
    names = sorted(set(names))
    raw = subprocess.run(["git", "-C", ROOT, "cat-file", "--batch"], input="\n".join(names).encode(),
                         capture_output=True, check=True).stdout
    out, i = {}, 0
    for name in names:
        j = raw.index(b"\n", i)
        head = raw[i:j].decode().split()
        if head[1] == "missing":
            i = j + 1
            continue
        size = int(head[2])
        out[name] = raw[j + 1:j + 1 + size]
        i = j + 2 + size
    return out


def words(text):
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", text.lower())).split()


def runs(text, n=6):
    w = words(text)
    return [" ".join(w[i:i + n]) for i in range(max(1, len(w) - n + 1))]


def dropped(ref, since):
    """[(last seen, item)] for open tracker items gone since `since`, where
    under a quarter of their six-word runs stand in any doc today."""
    today = set()
    for path in glob.glob(os.path.join(ROOT, "docs/oxide/**/*.md"), recursive=True) + \
            glob.glob(os.path.join(ROOT, ".claude/**/*.md"), recursive=True) + [os.path.join(ROOT, "CLAUDE.md")]:
        with open(path, encoding="utf-8", errors="replace") as f:
            today.update(runs(f.read()))
    commits = [ln.split() for ln in git("log", "--format=%H %cs", f"--since={since}", ref, "--", TRACKER).splitlines()]
    # The version the period started from counts too.
    first = git("log", "-1", "--format=%H %cs", f"--until={since}", ref, "--", TRACKER).split()
    commits += [first] if first else []
    seen = {}
    text = blobs(f"{c}:{TRACKER}" for c, _ in commits)
    for c, day in reversed(commits):
        for line in text.get(f"{c}:{TRACKER}", b"").decode("utf-8", "replace").splitlines():
            m = re.match(r"\s*- \[ \] (.*)", line)
            if m:
                seen[" ".join(words(m.group(1)))[:60]] = (day, m.group(1))
    out = []
    for day, item in seen.values():
        parts = runs(item)
        if sum(p in today for p in parts) < len(parts) / 4:
            out.append((day, item))
    return sorted(out)


def flat(value, path=""):
    """Every value in a JSON file as (path, value), with a list of plain
    values as a set, and a level-up list by its move."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from flat(v, f"{path}/{k}")
    elif isinstance(value, list) and path.endswith("/by_level"):
        levels = collections.defaultdict(list)
        for level, move in value:
            levels[move].append(level)
        for move, at in levels.items():
            yield f"{path}/{move}", tuple(at)
    elif isinstance(value, list):
        yield path, json.dumps(value, sort_keys=True)
    else:
        yield path, value


def put_back(ref, since):
    """[(file, key, [(value, commit, day)])] for values that landed since
    `since` and had been the file's value before some other one."""
    log = git("log", "--first-parent", "-m", "--reverse", "--raw", "--no-renames", "--no-abbrev",
              "--format=@%H %cs", ref, "--", *DATA)
    versions, commit = collections.defaultdict(list), None
    for line in log.splitlines():
        if line.startswith("@"):
            commit = (line[1:10], line.split()[1])
        elif line.startswith(":") and line.endswith(".json"):
            meta, path = line.split("\t", 1)
            old, new = meta.split()[2:4]
            if not versions[path] and old != NONE:
                versions[path].append((old, ("before", "")))
            versions[path].append((new, commit))
    recent = {p: v for p, v in versions.items() if len(v) > 2 and v[-1][1][1] >= since}
    text = blobs(b for v in recent.values() for b, _ in v if b != NONE)
    out = []
    for path, history in recent.items():
        states = []
        for blob, (c, day) in history:
            try:
                states.append((dict(flat(json.loads(text[blob]))) if blob in text else {}, c, day))
            except ValueError:
                continue
        for key in set().union(*(s for s, _, _ in states)):
            seq = []
            for state, c, day in states:
                if not seq or seq[-1][0] != state.get(key):
                    seq.append((state.get(key), c, day))
            if len(seq) > 2 and seq[-1][2] >= since and seq[-1][0] in [s[0] for s in seq[:-2]]:
                out.append((path, key, seq))
    return sorted(out, key=lambda r: r[:2])


def scheduled():
    with open(os.path.join(ROOT, TRACKER), encoding="utf-8") as f:
        text = f.read()
    text = text[text.index("**Scheduled**"):]
    return re.findall(r"^- (\*\*.*)$", text[:text.index("\n## ")], re.M)


def unlanded(ref):
    """[(day, branch, commits ahead)] for pushed branches not in `ref`, less
    two that never land: ian-saves, which Ian's own OxiDex runs from, and
    run-records, where it puts its count of the run's battles."""
    out = []
    for line in git("for-each-ref", "--format=%(committerdate:short) %(refname:short)", "refs/remotes/origin").splitlines():
        day, branch = line.split(" ", 1)
        if branch in ("origin", "origin/HEAD", "origin/main", "origin/ian-saves", "origin/claude/run-records", ref):
            continue
        ahead = int(git("rev-list", "--count", f"{ref}..{branch}"))
        if ahead:
            out.append((day, branch, ahead))
    return sorted(out)


def landings(ref):
    """[(day, commit, kind, seconds)] oldest first, from refs/notes/landings."""
    subprocess.run(["git", "-C", ROOT, "fetch", "-q", "origin", "+refs/notes/landings:refs/notes/landings"], capture_output=True)
    out = []
    for block in git("log", "--first-parent", "--reverse", "--notes=refs/notes/landings", "--format=%h %cs%x09%N%x00", ref).split("\0"):
        m = re.match(r"\s*(\w+) (\S+)\tlanding: (\d+) s.*, (\w+)\s*$", block)
        if m:
            out.append((m[2], m[1], m[4], int(m[3])))
    return out


def rules():
    """[(file, rule, why, ends)] for the working rules: each bullet under a
    heading of CLAUDE.md or the standing rulings that opens in bold or gives a
    reason or an end. A rule that gives no reason, or no end, has None there."""
    out = []
    for path in ("CLAUDE.md", ".claude/rules/standing-rulings.md"):
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            body = f.read().partition("\n## ")[2]
        for item in re.findall(r"^- (.*(?:\n  .*)*)", body, re.M):
            item = " ".join(item.split())
            why = re.search(r"\bWhy: (.*?)(?= Ends | Look |$)", item)
            ends = re.search(r"\b((?:Ends|Look (?:at|again)) .*)$", item)
            if item.startswith("**"):
                name = item[2:].split("**")[0].rstrip(".,:")
            elif why or ends:
                name = " ".join(item.split()[:12])
            else:
                continue
            out.append((path, name, why and why.group(1), ends and ends.group(1)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Gather what the weekly project check reads.")
    ap.add_argument("--since", default=(datetime.date.today() - datetime.timedelta(days=7)).isoformat())
    ap.add_argument("--ref", default="origin/oxide")
    args = ap.parse_args(argv)
    if git("rev-parse", "--is-shallow-repository").strip() == "true":
        print("weekly_check: this clone is shallow; run `git fetch --unshallow origin` first", file=sys.stderr)
        return 2

    rows = dropped(args.ref, args.since)
    print(f"== dropped: {len(rows)} open items left the tracker since {args.since} with little trace ==")
    for day, item in rows:
        print(f"  last seen {day}: {item[:300]}")
    rows = put_back(args.ref, args.since)
    print(f"\n== put back: {len(rows)} values returned to an earlier one ==")
    for path, key, seq in rows:
        print(f"  {path} {key}: " + ", then ".join(f"{str(v)[:70]} ({c} {d})".replace(" )", ")") for v, c, d in seq[-4:]))
    rows = scheduled()
    print(f"\n== scheduled: {len(rows)} entries; read each trigger, only dated ones are flagged by the gate ==")
    for entry in rows:
        print(f"  {entry[:200]}")
    rows = unlanded(args.ref)
    print(f"\n== branches: {len(rows)} with work that is not on {args.ref} ==")
    for day, branch, ahead in rows:
        print(f"  {day} {branch}, {ahead} commits")
    rows = landings(args.ref)
    now, earlier = [r for r in rows if r[0] >= args.since], [r for r in rows if r[0] < args.since]
    print(f"\n== landings: {len(now)} timed since {args.since} ==")
    for day, commit, kind, seconds in now:
        print(f"  {day} {commit} {kind}: {seconds / 60:.1f} minutes")
    for kind in sorted({r[2] for r in now}):
        took = [statistics.median([s for _, _, k, s in part if k == kind] or [0]) / 60 for part in (now, earlier)]
        print(f"  {kind}, the middle one: {took[0]:.1f} minutes" + (f", {took[1]:.1f} before" if took[1] else ""))
    with open(os.path.join(ROOT, "tools/oxide/rulings_known.tsv"), encoding="utf-8") as f:
        known = collections.Counter(ln.split("\t")[0] for ln in f if ln.strip() and not ln.startswith("#"))
    print(f"\n== known breaks of Ian's rulings: {sum(known.values())} ==")
    for rule, n in known.items():
        print(f"  {rule}: {n}")
    rows = rules()
    print(f"\n== rules: {len(rows)}; does each reason still hold, and has an end come? ==")
    for path, rule, why, ends in rows:
        print(f"  {path}, {rule}\n    why: {why or 'NOT GIVEN'}\n    end: {ends or 'on Ian\'s word'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
