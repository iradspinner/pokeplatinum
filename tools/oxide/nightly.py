#!/usr/bin/env python3
"""Play what changed since the last night, in the cloud (docs/oxide/nightly-play.md).

    python3 tools/oxide/nightly.py start --since COMMIT --out FOLDER   # in the background
    python3 tools/oxide/nightly.py wait --out FOLDER                   # up to nine minutes, again until it says done
    python3 tools/oxide/nightly.py plan --since COMMIT                 # what it would do, and nothing else

Ian asked for it on 2026-12-26: a scheduled cloud thread runs it at 4 am, and
nothing of it runs on his PC. When the game has not changed since COMMIT it
does nothing. When it has, it builds the ROM and the battle kit, and then:

    kit      every check of the self-playing battle kit
    teams    each trainer whose team changed, fought to the end
    scorer   the scorer's own checks, which a landing of game data skips
    items    held items nobody has checked in the simulator (simulator_items.py)
    roads    trainers who can shut a road (walls.py)
    saves    every check from a made save

A check that fails in the kit or from a save is played once more alone, since
one can fail for want of time on a busy machine. FOLDER/result.json then holds
{commit, since, at, minutes, steps}, each step with "ok", "fails" and "left"
(what it did not get to). A step that runs out of time is not a pass.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import gate_scope  # noqa: E402

PY = sys.executable
GATE = "tools/oxide/integrate.sh"           # its list of the scorer's suites is the only one
CORES = os.cpu_count() or 4
# Changes outside the game that change what is played.
PLAYED = ("tools/oxide/selftest/", "tools/oxide/savemaker/")


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True, check=True).stdout


def changed(since):
    """(why the night has something to play or None, the trainers whose files changed)"""
    paths, verdicts = gate_scope.scope(since, "HEAD")
    game = [p for p in paths if verdicts[p][0] == "game"]
    tools = [p for p in paths if p.startswith(PLAYED)]
    teams = sorted("TRAINER_" + os.path.basename(p)[:-5].upper() for p in game
                   if p.startswith("res/trainers/data/") and os.path.exists(os.path.join(ROOT, p)))
    why = f"{len(game)} files of the game changed" if game else f"{len(tools)} files of the test players changed" if tools else None
    return why, teams


def scorer_suites():
    with open(os.path.join(ROOT, GATE), encoding="utf-8") as f:
        found = re.search(r"for t in (test_difficulty [^;]*); do", f.read())
    return [t for t in found[1].split() if gate_scope.SCORER_OWN.fullmatch(f"{gate_scope.SCORER}{t}.py")]


class Night:
    def __init__(self, out, since):
        self.out, self.began = out, time.time()
        os.makedirs(out, exist_ok=True)
        self.result = {"commit": git("rev-parse", "HEAD").strip(), "since": since, "done": False, "minutes": 0, "steps": []}

    def save(self):
        self.result.update(at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                           minutes=round((time.time() - self.began) / 60, 1))
        path = os.path.join(self.out, "result.json")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.result, f, indent=1, ensure_ascii=False)
        os.replace(path + ".tmp", path)

    def run(self, name, command, minutes):
        """(exit code or None when it ran out of time, its output)"""
        log = os.path.join(self.out, name + ".log")
        with open(log, "wb") as f:
            proc = subprocess.Popen(command, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, start_new_session=True,
                                    env=dict(os.environ, PYTHONPATH="."))
            try:
                code = proc.wait(minutes * 60)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, 9)
                proc.wait()
                code = None
        with open(log, encoding="utf-8", errors="replace") as f:
            return code, f.read()

    def note(self, name, began, fails, left=None, says=""):
        self.result["steps"].append({"name": name, "ok": not fails and not left, "says": says, "fails": fails,
                                     "left": left, "minutes": round((time.time() - began) / 60, 1)})
        self.save()

    def step(self, name, command, minutes, failed, again=None, total=None):
        """One step: `failed` reads the names that failed from its output, and
        `again` gives the command that plays those alone."""
        t = time.time()
        code, text = self.run(name, command, minutes)
        fails, says = list(dict.fromkeys(failed(text))), (total.findall(text) or [""])[-1] if total else ""
        if fails and again and code is not None:
            _code, second = self.run(name + "-again", again(fails), 10)
            still = list(dict.fromkeys(failed(second)))
            if len(still) < len(fails):
                says += f"; {len(fails) - len(still)} failed once and then passed alone"
            fails = still
        elif code and not fails:
            fails = [f"stopped with {code}: " + " ".join(text.strip().splitlines()[-1:])[:200]]
        self.note(name, t, fails, None if code is not None else f"ran out of its {minutes} minutes", says)
        return not fails

    def play(self, teams):
        self.items()
        build = self.step("build", ["make", "rom"], 12, lambda t: [])
        kit = self.step("build the kit", ["make", "selftest"], 12, lambda t: [])
        kit_failed = lambda t: re.findall(r"^FAIL +[\d.]+s  (\S+)", t, re.M)
        if kit:
            run = [PY, "tools/oxide/selftest/run.py", "-j", str(CORES)]
            self.step("kit", run, 25, kit_failed, lambda names: run + names, re.compile(r"^(\d+ of \d+ passed)", re.M))
            if teams:
                self.step("teams", [PY, "tools/oxide/selftest/teams.py", "-j", str(CORES), "--out", os.path.join(self.out, "teams"), *teams],
                          40, lambda t: re.findall(r"^FAIL +[\d.]+s  (.+)$", t, re.M), None, re.compile(r"^(\d+ of \d+ teams passed)", re.M))
        self.scorer()
        if build:
            self.roads()
            saves = [PY, "-m", "tools.oxide.savemaker.checks", "--jobs", str(CORES)]
            self.step("saves", saves, 70, lambda t: re.findall(r"^FAIL  (.+?): ", t, re.M), lambda names: saves + names)
        self.result["done"] = True
        self.save()

    def scorer(self):
        """Side by side, one a core: each is a process of its own."""
        t, waiting, running, fails, late = time.time(), scorer_suites(), {}, [], []
        ran = len(waiting)
        while waiting or running:
            while waiting and len(running) < CORES:
                name = waiting.pop(0)
                log = open(os.path.join(self.out, name + ".log"), "wb")
                running[name] = subprocess.Popen([PY, "-m", f"tools.oxide.balance.{name}"], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                                 env=dict(os.environ, PYTHONPATH="."), start_new_session=True)
                log.close()
            time.sleep(1)
            for name, proc in list(running.items()):
                if proc.poll() is None and time.time() - t > 20 * 60:
                    os.killpg(proc.pid, 9)
                    late.append(name)
                    del running[name]
                elif proc.poll() is not None:
                    with open(os.path.join(self.out, name + ".log"), encoding="utf-8", errors="replace") as f:
                        text = f.read()
                    if proc.returncode or "passed" not in text:
                        fails.append(name)
                    del running[name]
        self.note("scorer", t, sorted(fails), f"ran out of time: {', '.join(late)}" if late else None, f"{ran - len(fails) - len(late)} of {ran} suites passed")

    def items(self):
        self.step("items", [PY, "tools/oxide/simulator_items.py"], 1, lambda t: re.findall(r"^FAIL  (.+)$", t, re.M), None,
                  re.compile(r"^(\d+ of \d+ kinds of held item checked)", re.M))

    def roads(self):
        self.step("roads", [PY, "-m", "tools.oxide.savemaker.walls"], 5, lambda t: re.findall(r"^FAIL +(.+)$", t, re.M))


def summary(result, was=None):
    """The night in a few lines; `was` is the last night's result, so that a
    fault that stood then is told apart from a new one."""
    old = {(s["name"], f) for s in (was or {}).get("steps", ()) for f in s["fails"]}
    lines = [f"{'done' if result['done'] else 'still running'}: {result['commit'][:9]} since {result['since'][:9]}, {result['minutes']} minutes"]
    for s in result["steps"]:
        lines.append(f"  {'ok  ' if s['ok'] else 'FAIL'}  {s['name']} ({s['minutes']} min) {s['says']}" + (f", {s['left']}" if s["left"] else ""))
        lines += [f"          {'still' if (s['name'], f) in old else 'NEW'}  {f}" for f in s["fails"]]
    return "\n".join(lines)


def prepare():
    """What a fresh cloud clone lacks."""
    if subprocess.run([PY, "-c", "import desmume"], capture_output=True).returncode:
        subprocess.run([PY, "-m", "pip", "install", "-q", "--break-system-packages", "py-desmume==0.0.9"], check=True)
    if subprocess.run(["git", "-C", ROOT, "rev-parse", "-q", "--verify", "main"], capture_output=True).returncode:
        git("fetch", "-q", "--depth=1", "origin", "main:main")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=("plan", "start", "run", "wait"))
    ap.add_argument("--since", help="the commit the last night played")
    ap.add_argument("--out", default="/tmp/nightly")
    ap.add_argument("--was", help="the last night's result.json, to tell new faults from old")
    ap.add_argument("--minutes", type=float, default=9)
    args = ap.parse_args(argv)
    path = os.path.join(args.out, "result.json")
    if args.what == "wait":
        end = time.time() + args.minutes * 60
        while True:
            result = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None
            if result and result["done"] or time.time() > end:
                break
            time.sleep(5)
        was = json.load(open(args.was, encoding="utf-8")) if args.was and os.path.exists(args.was) else None
        print(summary(result, was) if result else "nothing has finished yet")
        return 0 if result and result["done"] else 3
    if not args.since:
        ap.error("--since is needed")
    if subprocess.run(["git", "-C", ROOT, "cat-file", "-e", args.since + "^{commit}"], capture_output=True).returncode:
        git("fetch", "-q", "--depth=1", "origin", args.since)
    why, teams = changed(args.since)
    if not why:
        print("quiet: the game has not changed, so there is nothing to play")
        return 0
    print(f"{why}; {len(teams)} trainers' teams to fight; the scorer's {len(scorer_suites())} suites")
    if args.what == "plan":
        return 0
    if args.what == "start":
        prepare()
        if os.path.exists(path):
            os.remove(path)
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "night.log"), "wb") as log:
            subprocess.Popen([PY, os.path.abspath(__file__), "run", "--since", args.since, "--out", args.out], cwd=ROOT,
                             stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        print("started; now: python3 tools/oxide/nightly.py wait --out " + args.out)
        return 0
    Night(args.out, args.since).play(teams)
    return 0


if __name__ == "__main__":
    sys.exit(main())
