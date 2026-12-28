"""The boss readings kept up with the game, on Ian's PC (his pick, 2026-12-24:
"Quick check per patch, full overnight").

    python3 -m tools.oxide.balance.plwatch quick    # after a landing
    python3 -m tools.oxide.balance.plwatch night    # the timer's, at night
    python3 -m tools.oxide.balance.plwatch adopt RUN COMMIT [quick|whole]
    python3 -m tools.oxide.balance.plwatch install  # the timer, once

quick   reads every boss again on the landed game with the sixes of the last
        reading (plreread) and prints it before against after. merge-branch.sh
        starts it once it has pushed. A landing that cannot change a fight
        (gate_scope says what it reaches) reads nothing.
night   reads the whole game with new sixes (plgoal3), if a landing since the
        last whole reading could change a fight. It puts the readings in the
        difficulty store on a branch of their own, claude/reading-<commit>,
        with the table in docs/oxide/last-reading.md, and pushes that branch:
        the next landing takes it in.
adopt   makes a run made by hand the one the next is set against.

The readings run in a worktree of their own (~/pokeplatinum-reading), so
nobody's checkout is touched, one at a time and under a memory cap. What was
read when is in readings.json beside the runs.
"""
import argparse
import datetime
import fcntl
import json
import math
import os
import signal
import statistics
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
RUNS = os.path.expanduser("~/oxide-trials/goal3")           # plgoal3.OUT
TREE = os.path.expanduser("~/pokeplatinum-reading")
READER = "tools/oxide/balance/plreread.py"                  # what gate_scope is asked about
TABLE = "docs/oxide/last-reading.md"
STORE = "tools/oxide/balance/difficulty.json"
AT = "02:30"                                                # the timer's hour, by the PC's clock
QUIET = 90 * 60                                             # seconds without a line after which a reading is taken for stuck
MOVED = 0.10                                                # a change in the share won worth a line, new sixes and all
SWUNG = 0.30         # a change in the swing worth a mark: the dice alone move one of 46 bosses this far about one night in three
LEAGUE = False       # whether the League is read as one fight too: once its picker plays it well enough to trust (tracker)


# ---- what was read ---------------------------------------------------------------------------------------

def read_log(runs=None):
    """[{run, commit, kind "whole" or "quick", when, minutes}], oldest first."""
    path = os.path.join(runs or RUNS, "readings.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def note(row, runs=None):
    rows = read_log(runs) + [row]
    path = os.path.join(runs or RUNS, "readings.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=1)
    os.replace(path + ".part", path)


def due(kind, rows, tip, reaches):
    """(the reading this one is set against, why there is nothing to read):
    one of them is None. `reaches(a, b)` says whether what landed between two
    commits can change a fight."""
    then = [r for r in rows if kind == "quick" or r["kind"] == "whole"]
    if not then:
        return None, "no whole reading to start from: run plgoal3, then plwatch adopt"
    last = then[-1]
    if last["commit"] == tip:
        return None, f"{tip[:9]} is read already ({last['run']})"
    if not reaches(last["commit"], tip):
        return None, f"nothing landed since {last['run']} can change a fight"
    return last, None


def git(*args, at=ROOT):
    return subprocess.run(["git", "-C", at, *args], capture_output=True, text=True, check=True).stdout.strip()


def can_change(old, new):
    """Whether the files changed between two commits reach the boss readings:
    the game itself, or a tool file they use."""
    said = subprocess.run([sys.executable, os.path.join(ROOT, "tools/oxide/gate_scope.py"), old, "--to", new],
                          capture_output=True, text=True, check=True, cwd=ROOT).stdout
    return said.startswith(("full", "game")) or READER in said.splitlines()


# ---- reading -------------------------------------------------------------------------------------------------

def tree(commit):
    """The readings' own worktree, at this commit."""
    if not os.path.isdir(TREE):
        git("worktree", "add", "--detach", TREE, commit)
    git("checkout", "-q", "--force", "--detach", commit, at=TREE)


def reading(*args):
    """One of the readers in that worktree, under the cap: its output, shown
    as it comes."""
    return shown(["bash", os.path.join(ROOT, "tools/oxide/capped"), sys.executable, "-u", "-m", *args], TREE)


def shown(command, at, quiet=None):
    """(exit code, output) of a command, its output shown as it comes. One
    that prints nothing for `quiet` seconds is stopped with all it started,
    so a stuck reading never holds up the nights after it."""
    quiet = quiet or QUIET
    p = subprocess.Popen(command, cwd=at, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    out, heard, done = [], [time.time()], threading.Event()

    def listen():
        while not done.wait(min(30, quiet / 4)):
            if time.time() - heard[0] > quiet:
                print(f"no line for {quiet / 60:.0f} minutes, so it is stopped: {' '.join(command[-6:])}", flush=True)
                os.killpg(p.pid, signal.SIGKILL)
                return
    watch = threading.Thread(target=listen, daemon=True)
    watch.start()
    for line in p.stdout:
        heard[0] = time.time()
        print(line, end="", flush=True)
        out.append(line)
    code = p.wait()
    done.set()
    return code, "".join(out)


def predictability(boxes):
    """(swing, bad day) of a boss, from its fights at real odds on each box
    (Ian, 2026-12-27). The swing is the standard deviation of the Pokemon lost
    in a fight, a lost fight counting as all six. The bad day is the average
    of the worst tenth of fights. Each box is measured against its own
    average, so boxes of unlike strength don't read as an unsteady fight.
    (None, None) for a run that kept no fights one by one."""
    lost = [[faints if won else 6 for won, faints, *_worth in fights] for fights in boxes]
    if not lost or min(map(len, lost)) < 2:
        return None, None
    swing = statistics.mean(statistics.variance(f) for f in lost) ** 0.5
    return swing, statistics.mean(statistics.mean(sorted(f)[-math.ceil(len(f) / 10):]) for f in lost)


def each_boss(run, runs=None):
    """{boss: (its name, share won, Pokemon lost, swing, bad day)} of a run,
    over its boxes."""
    here, out = os.path.join(runs or RUNS, run), {}
    for slug in sorted(os.listdir(here)):
        got = []
        for box in sorted(os.listdir(os.path.join(here, slug))) if os.path.isdir(os.path.join(here, slug)) else []:
            path = os.path.join(here, slug, box, "result.json")
            if os.path.exists(path):
                with open(path, encoding="utf-8") as fh:
                    got.append(json.load(fh))
        if got:
            out[slug] = (got[0]["fight"], sum(r["real"]["won"] for r in got) / len(got),
                         sum(r["real"]["faints"] for r in got) / len(got),
                         *predictability([r["each"]["real"] if isinstance(r.get("each"), dict) else [] for r in got]))
    return out


def side_by_side(before, now, title):
    """The whole game's table, those that moved most first."""
    rows = []
    two = lambda x: "" if x is None else f"{x:.2f}"
    for slug, (name, won, lost, swing, bad) in now.items():
        old = before.get(slug) or (name, None, None, None, None)
        by = 0.0 if old[1] is None else won - old[1]
        swung = 0.0 if None in (swing, old[3]) else swing - old[3]
        rows.append((-abs(by), name, f"| {name} | {'not read' if old[1] is None else f'{old[1]:.0%}'} | {won:.0%} | "
                                     f"{two(old[2])} | {lost:.2f} | "
                                     f"{'' if abs(by) < MOVED else 'easier' if by > 0 else 'harder'} | "
                                     f"{two(old[3])} | {two(swing)} | {two(old[4])} | {two(bad)} | "
                                     f"{'' if abs(swung) < SWUNG else 'swingier' if swung > 0 else 'steadier'} |"))
    gone = [row[0] for slug, row in before.items() if slug not in now]
    return "\n".join([f"# {title}", "",
                      "Written by `plwatch night`. Each boss read on three rolled boxes with the best six the scorer "
                      f"finds. A boss is marked when its share won moved by {MOVED:.0%} or more; a new six moves it too.",
                      "", "Swing is how far a fight strays from its average: the standard deviation of the Pokemon lost, a "
                      "lost fight counting as six. A bad day is the average of the worst tenth of fights. A boss is marked "
                      f"when its swing moved by {SWUNG:.2f} or more, and a new six moves that too.",
                      "", "| Boss | Won before | Won now | Lost a fight before | Lost a fight now | | Swing before | Swing now "
                      "| Bad day before | Bad day now | |", "|---|---|---|---|---|---|---|---|---|---|---|",
                      *[line for _by, _name, line in sorted(rows)],
                      *([f"\nNo longer read: {', '.join(gone)}."] if gone else [])]) + "\n"


def quick(last, tip):
    run = f"quick-{tip[:9]}"
    tree(tip)
    code, _out = reading("tools.oxide.balance.plreread", "--was", last["run"], "--run", run)
    if LEAGUE and not code and os.path.isdir(os.path.join(RUNS, last["run"], "league")):
        reading("tools.oxide.balance.plleague", "--was", last["run"], "--run", run, "--procs", "12")
    return run, code


def night(last, tip):
    run = f"whole-{tip[:9]}"
    tree(tip)
    code, _out = reading("tools.oxide.balance.plgoal3", "--run", run, "--start", last["run"], "--procs", "8")       # one fight a box at once
    if code:
        return run, code
    # The League as one fight, which the bosses' own readings are not. If it
    # stops, the bosses are still stored.
    league = 1
    if LEAGUE:
        league, _out = reading("tools.oxide.balance.plleague", "--run", run, "--start", last["run"], "--procs", "12")
    text = side_by_side(each_boss(last["run"]), each_boss(run),
                        f"The bosses on {tip[:9]}, against {last['commit'][:9]} ({datetime.date.today().isoformat()})")
    code, _out = reading("tools.oxide.balance.plgoal3", "--run", run, "--store", "--commit", tip[:9])
    if not code and not league:
        code, _out = reading("tools.oxide.balance.plleague", "--run", run, "--store", "--commit", tip[:9])
    with open(os.path.join(TREE, TABLE), "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)
    if not code:
        publish(tip)
    return run, code


def publish(tip):
    """The store and the table on a branch of their own, for the next
    landing."""
    branch = f"claude/reading-{tip[:9]}"
    git("checkout", "-q", "-B", branch, at=TREE)
    git("add", STORE, TABLE, at=TREE)
    git("commit", "-q", "-m", f"The bosses read on {tip[:9]}\n\nThe night's whole reading (plwatch).\n\n"
        "Difficulty: not material", at=TREE)
    git("push", "-q", "--force", "-u", "origin", branch, at=TREE)     # its own branch, made anew each time
    git("checkout", "-q", "--detach", at=TREE)
    print(f"pushed {branch}")


def go(kind):
    os.makedirs(RUNS, exist_ok=True)
    with open(os.path.join(RUNS, "reading.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)                 # a second one waits, then looks again at what is due
        git("fetch", "-q", "origin", "oxide")
        tip = git("rev-parse", "origin/oxide")
        last, why = due(kind, read_log(), tip, can_change)
        if why:
            print(f"plwatch {kind}: {why}")
            return 0
        t0 = time.time()
        run, code = {"quick": quick, "night": night}[kind](last, tip)
        if code:
            print(f"plwatch {kind}: {run} stopped with {code}, so the next is still set against {last['run']}")
            return code
        note({"run": run, "commit": tip, "kind": "quick" if kind == "quick" else "whole",
              "when": datetime.datetime.now().isoformat(timespec="minutes"), "minutes": round((time.time() - t0) / 60, 1)})
        print(f"plwatch {kind}: {run} against {last['run']}, {(time.time() - t0) / 60:.1f} minutes")
    return 0


# ---- the timer -------------------------------------------------------------------------------------------------

def units():
    """{file: text} of the timer. A night the PC was off is made up for when
    WSL next starts."""
    return {"oxide-reading.service": "[Unit]\nDescription=Platinum Oxide: the whole game's bosses, read at night\n\n"
                                     f"[Service]\nType=oneshot\nWorkingDirectory={ROOT}\n"
                                     f"ExecStart={sys.executable} -m tools.oxide.balance.plwatch night\nNice=10\n",
            "oxide-reading.timer": "[Unit]\nDescription=Platinum Oxide: the nightly reading\n\n"
                                   f"[Timer]\nOnCalendar=*-*-* {AT}:00\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n"}


def install():
    here = os.path.expanduser("~/.config/systemd/user")
    os.makedirs(here, exist_ok=True)
    for name, text in units().items():
        with open(os.path.join(here, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    for args in (["daemon-reload"], ["enable", "--now", "oxide-reading.timer"]):
        subprocess.run(["systemctl", "--user", *args], check=True)
    print(subprocess.run(["systemctl", "--user", "list-timers", "oxide-reading.timer", "--no-pager"],
                         capture_output=True, text=True).stdout)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("what", choices=("quick", "night", "adopt", "install"))
    p.add_argument("run", nargs="?")
    p.add_argument("commit", nargs="?")
    p.add_argument("kind", nargs="?", choices=("quick", "whole"), default="whole")
    a = p.parse_args(argv)
    if a.what == "install":
        return install()
    if a.what == "adopt":
        if not (a.run and a.commit and os.path.isdir(os.path.join(RUNS, a.run))):
            raise SystemExit("adopt RUN COMMIT: a run in " + RUNS + " and the commit it read")
        return note({"run": a.run, "commit": git("rev-parse", a.commit), "kind": a.kind,
                     "when": datetime.datetime.now().isoformat(timespec="minutes"), "minutes": None})
    return go(a.what)


if __name__ == "__main__":
    sys.exit(main())
