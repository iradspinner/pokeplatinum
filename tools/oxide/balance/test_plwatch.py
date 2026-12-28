"""The readings that follow the landings (plwatch): when one is due, what it
is set against, and what a night leaves behind. The readers themselves are
stand-ins here.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_plwatch
"""
import json
import os
import subprocess
import sys
import tempfile
import time

from . import pldifficulty, plgoal3, plwatch as pw

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"  {'ok  ' if ok else 'FAIL'}  {name:78} {detail}", flush=True)


def when_due():
    rows = [{"run": "whole-a", "commit": "a", "kind": "whole"}, {"run": "quick-b", "commit": "b", "kind": "quick"}]
    asked = []

    def reaches(old, new):
        asked.append((old, new))
        return True
    check("a quick re-read is set against the last reading of either kind",
          pw.due("quick", rows, "c", reaches)[0]["run"] == "quick-b" and asked == [("b", "c")])
    check("a night's reading looks at everything since the last whole one",
          pw.due("night", rows, "c", reaches)[0]["run"] == "whole-a" and asked[-1] == ("a", "c"))
    check("a night with quick re-reads behind it still reads the whole game", pw.due("night", rows, "b", reaches)[0])
    check("nothing is read twice", pw.due("quick", rows, "b", reaches)[0] is None)
    check("a landing that cannot change a fight reads nothing",
          pw.due("quick", rows, "c", lambda *_a: False)[0] is None and pw.due("night", rows, "c", lambda *_a: False)[0] is None)
    check("with no whole reading there is nothing to start from", pw.due("quick", [], "c", reaches)[0] is None)


def what_reaches():
    """On this repo's own history and files."""
    tip = pw.git("rev-parse", "HEAD")
    check("no change, nothing reached", not pw.can_change(tip, tip))
    was = pw.git("log", "-1", "--format=%H", "--", "res/trainers/data")
    check("a change to a trainer's team can change a fight", pw.can_change(was + "~1", was))
    check("the reader the scope is asked about is there, and so is the store",
          os.path.exists(os.path.join(pw.ROOT, pw.READER)) and os.path.join(pw.ROOT, pw.STORE) == pldifficulty.PATH)
    check("the runs are where the readers keep them", pw.RUNS == plgoal3.OUT)


def a_result(runs, run, slug, box, name, won, lost, fights=None):
    here = os.path.join(runs, run, slug, f"box{box}")
    os.makedirs(here)
    with open(os.path.join(here, "result.json"), "w", encoding="utf-8") as fh:
        json.dump({"fight": name, "real": {"won": won, "faints": lost},
                   **({"each": {"real": fights, "unlucky": []}} if fights else {})}, fh)


def how_far_it_strays():
    """The swing and the bad day (Ian, 2026-12-27)."""
    steady, wild = [[True, 1, 1.0]] * 20, [[True, 0, 1.0], [True, 2, 1.0]] * 10
    check("a fight that always costs one has no swing, and its bad day is one", pw.predictability([steady]) == (0, 1))
    swing, bad = pw.predictability([wild])
    check("one that costs none or two has the same average and a swing", abs(swing - (20 / 19) ** 0.5) < 1e-9 and bad == 2)
    swing, bad = pw.predictability([[[True, 0, 1.0]] * 19 + [[False, 3, 0.0]]])
    check("a lost fight counts as all six, among the worst tenth", abs(swing - 1.8 ** 0.5) < 1e-9 and bad == 3, f"{swing:.3f}")
    check("boxes of unlike strength are not a swing", pw.predictability([steady, [[True, 3, 1.0]] * 20]) == (0, 2))
    check("a run without its fights one by one has neither",
          pw.predictability([[]]) == pw.predictability([]) == pw.predictability([steady, []]) == (None, None))


def a_night(home):
    """The whole of `night`, on a small repo with an origin of its own."""
    sh = lambda *a, at=home: subprocess.run(a, cwd=at, check=True, capture_output=True, text=True).stdout.strip()
    sh("git", "init", "-q", "--bare", "origin")
    sh("git", "init", "-q", "-b", "oxide", "repo")
    repo, runs = os.path.join(home, "repo"), os.path.join(home, "runs")
    for k, v in (("user.name", "test"), ("user.email", "test@example.com")):
        sh("git", "config", k, v, at=repo)
    for path, text in ((pw.STORE, "{}\n"), ("docs/oxide/a.md", "x\n")):
        os.makedirs(os.path.dirname(os.path.join(repo, path)), exist_ok=True)
        with open(os.path.join(repo, path), "w") as fh:
            fh.write(text)
    sh("git", "add", ".", at=repo)
    sh("git", "commit", "-q", "-m", "first", at=repo)
    sh("git", "remote", "add", "origin", os.path.join(home, "origin"), at=repo)
    sh("git", "push", "-q", "origin", "oxide", at=repo)
    first = sh("git", "rev-parse", "HEAD", at=repo)
    a_result(runs, "whole-old", "roark", 1, "Roark", 1.0, 1.0)
    a_result(runs, "whole-old", "gone_1", 1, "Gone 1", 1.0, 1.0)
    a_result(runs, "whole-old", "gardenia", 1, "Gardenia", 1.0, 1.0, [[True, 1, 1.0]] * 20)
    pw.note({"run": "whole-old", "commit": first, "kind": "whole"}, runs)
    with open(os.path.join(repo, pw.STORE), "a") as fh:
        fh.write("\n")
    sh("git", "commit", "-qam", "second", at=repo)
    sh("git", "push", "-q", "origin", "oxide", at=repo)
    tip, ran = sh("git", "rev-parse", "HEAD", at=repo), []

    def reading(*args):
        ran.append(args)
        run = args[args.index("--run") + 1]
        if "--store" in args:
            with open(os.path.join(pw.TREE, pw.STORE), "w") as fh:
                fh.write('{"read": true}\n')
        elif "plleague" in args[0]:
            a_result(runs, run, "league", 1, "The League", 0.3, 5.0)
        else:
            a_result(runs, run, "roark", 1, "Roark", 0.75, 2.0)
            a_result(runs, run, "roark", 2, "Roark", 0.85, 1.0)
            a_result(runs, run, "gardenia", 1, "Gardenia", 1.0, 1.0, [[True, 0, 1.0], [True, 2, 1.0]] * 10)
        return 0, ""
    kept = pw.ROOT, pw.RUNS, pw.TREE, pw.reading, pw.can_change, pw.git, pw.LEAGUE
    pw.LEAGUE = True
    git = pw.git
    pw.ROOT, pw.RUNS, pw.TREE = repo, runs, os.path.join(home, "tree")
    pw.reading, pw.can_change, pw.git = reading, lambda *_a: True, lambda *a, at=repo: git(*a, at=at)
    try:
        code = pw.go("night")
        again = pw.go("night")
    finally:
        pw.ROOT, pw.RUNS, pw.TREE, pw.reading, pw.can_change, pw.git, pw.LEAGUE = kept
    branch = f"claude/reading-{tip[:9]}"
    table = sh("git", "show", f"{branch}:{pw.TABLE}", at=os.path.join(home, "origin"))
    check("a night reads the whole game and stores it, once",
          code == again == 0 and pw.read_log(runs)[-1]["commit"] == tip
          and [(a[0].split(".")[-1], "--store" in a) for a in ran]
          == [("plgoal3", False), ("plleague", False), ("plgoal3", True), ("plleague", True)])
    check("its table has each boss before and now over its boxes, the movers named",
          "| Roark | 100% | 80% | 1.00 | 1.50 | harder |  |  |  |  |  |" in table and "No longer read: Gone 1." in table
          and "| The League | not read | 30% |  | 5.00 |  |  |  |  |  |  |" in table)
    check("a boss with the same average and a wider spread is marked as swingier",
          "| Gardenia | 100% | 100% | 1.00 | 1.00 |  | 0.00 | 1.03 | 1.00 | 2.00 | swingier |" in table)
    check("only the store and the table are on its branch, which oxide does not have",
          sh("git", "diff", "--name-only", tip, branch, at=os.path.join(home, "origin")).split() == [pw.TABLE, pw.STORE]
          and sh("git", "rev-parse", "oxide", at=os.path.join(home, "origin")) == tip)


def a_stuck_one():
    """A reading that says nothing more is stopped, with the workers it
    started: the League's froze for an hour and a half on 2026-12-25."""
    t = time.time()
    code, out = pw.shown(["bash", "-c", "echo begun; sleep 60 & sleep 60; echo ended"], ".", quiet=1)
    check("a reading gone silent is stopped with all it started", code != 0 and out == "begun\n" and time.time() - t < 20)
    code, out = pw.shown(["bash", "-c", "for i in 1 2 3 4; do echo $i; sleep 0.5; done"], ".", quiet=1.5)
    check("one that goes on speaking is left to finish", code == 0 and out == "1\n2\n3\n4\n")


def the_timer():
    u = pw.units()
    check("the timer runs the night's reading, and makes up for a night the PC was off",
          "plwatch night" in u["oxide-reading.service"] and "Persistent=true" in u["oxide-reading.timer"])


if __name__ == "__main__":
    when_due()
    what_reaches()
    how_far_it_strays()
    with tempfile.TemporaryDirectory() as home:
        a_night(home)
    a_stuck_one()
    the_timer()
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed")
    sys.exit(0 if all(RESULTS) else 1)
