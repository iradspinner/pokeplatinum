"""Whether the run is being recorded, checked while Ian plays and afterwards.

Ian asked for it on 2026-12-26 ("Let's add 1, 3, and 4"): a battle nobody
recorded cannot be had back, and the recorder and the copies can each stop
without a sign. Two things come of it:

- `alarm`, for OxiDex Live: a red bar when a trainer battle is on and nothing
  is keeping it, an amber one when only the OxiDex is.
- `facts`, the count of the run's battles against what was kept of each, and
  whether the last save has its copy. The morning report says it in one line.

The count is made from files, so it needs no fixed hour and nothing left on
overnight. The OxiDex makes it while it is open, and whatever was fought with
it closed is counted when it next starts, from the battle log in the save. The
morning report runs in the cloud, where these files are out of reach, so the
count goes to a branch of its own, claude/run-records, as run-records.json. It
is sent once the game has closed, or after an hour of play, and only when it has
changed. A send that fails is tried again. The report reads `day` to say how old
it is.

The repo is public, so `public` builds what is sent from numbers and a day
alone: no trainer's name, no hour of play, nothing of the box or the fights, and
the commit carries the day's midnight and no name of his. Which fights were not
kept, and when they were, stays in the file on his PC, which the command below
prints.

    python3 -m tools.oxide.encounters.runrecords      # the last count, as text

What is kept of a battle, and by whom:

    box     the box as the battle opened (fightcopies.py)
    turns   what was on the field, read once a second (fightcopies.py)
    record  the battle recorder's own file, several readings a second. It is
            started by hand and lives outside the repo, so all that is asked
            of it is whether it runs, and whether it wrote a file as the
            battle ended.
"""
import datetime
import json
import os
import subprocess
import sys
import threading
import time

from . import fightcopies
from . import model
from . import savecopies
from . import savewatch

BRANCH, FILE = "claude/run-records", "run-records.json"
RECORDER = "record.py"
OPENING = 6                 # seconds a battle may run before the lack of a copy counts
FRESH = 20                  # a recording written to this lately is being written now
NEAR = 90                   # seconds between a battle's end in the log and its recording's last write
LOOK_SECONDS, SEND_SECONDS, RETRY_SECONDS = 60, 60 * 60, 10 * 60
MISSED_SHOWN = 10


def recordings():
    return os.environ.get("OXIDEX_RECORDINGS") or os.path.expanduser("~/oxide-playtest/battle-recordings")


def kept_path():
    """Where the last count and the last one sent are kept: beside the
    OxiDex's settings, outside the repo."""
    return os.path.join(os.path.dirname(savewatch.settings_path()), FILE)


# -- the recorder ---------------------------------------------------------------------

def _written():
    """When each recording was last written to. The recorder makes one file a battle."""
    out = []
    try:
        for entry in os.scandir(recordings()):
            if entry.is_file() and not entry.name.endswith((".py", ".md", ".log")):
                out.append(entry.stat().st_mtime)
    except OSError:
        pass
    return out


def _process():
    """Whether a process of this machine is running the recorder."""
    for pid in filter(str.isdigit, os.listdir("/proc") if os.path.isdir("/proc") else ()):
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = f.read().decode("utf-8", "replace").split("\0")
        except OSError:
            continue
        if any(os.path.basename(a) == RECORDER for a in args[:4]):
            return True
    return False


class Recorder:
    """Asked once a second by the page, so the answer is kept for a few."""

    def __init__(self, look=lambda: _process() or any(time.time() - t < FRESH for t in _written())):
        self._look, self._at, self._on = look, float("-inf"), False

    def running(self):
        if time.monotonic() - self._at > 5:
            self._on, self._at = self._look(), time.monotonic()
        return self._on


# -- while a battle is on ---------------------------------------------------------------

class Alarm:
    """What the page's bar says, from whether a trainer battle is on, whether
    the OxiDex has its box, and whether the recorder runs."""

    def __init__(self, recorder=None, clock=time.monotonic):
        self.recorder, self._clock, self._since = recorder or Recorder(), clock, None

    def read(self, in_battle, box_kept, error):
        """{"level": "red", "amber" or None, "text"}"""
        if not in_battle:
            self._since = None
            return {"level": None, "text": None}
        now = self._clock()
        self._since = now if self._since is None else self._since
        if now - self._since < OPENING:
            return {"level": None, "text": None}
        running = self.recorder.running()
        if not box_kept and not running:
            return {"level": "red", "text": "Nothing is recording this fight." + (f" {error}." if error else "")}
        if not box_kept:
            return {"level": "red", "text": "Your box from before this fight was not kept. The battle recorder is running."
                    + (f" {error}." if error else "")}
        if error:
            return {"level": "red", "text": f"{error[:1].upper()}{error[1:]}."}
        if not running:
            return {"level": "amber", "text": "The battle recorder is not running. The OxiDex is keeping this fight, once a second."}
        return {"level": None, "text": None}


# -- the count --------------------------------------------------------------------------

def _seconds(stamp):
    return datetime.datetime.fromisoformat(stamp).timestamp()


def _save_copy(save, path):
    """{"written", "copied", "blank"} for the save file as it stands, or None
    with no save watched. A blank one is a new game's, never saved to, so there
    is nothing in it to copy."""
    if not path:
        return None
    try:
        written = datetime.datetime.fromtimestamp(os.path.getmtime(path))
        every = os.listdir(os.path.join(os.path.dirname(fightcopies.folder_for(save, path)), savecopies.EVERY))
    except FileNotFoundError:
        if not os.path.exists(path):
            return {"written": None, "copied": False, "blank": False}
        every = []
    copied = any(name.startswith(f"{written:%Y%m%d-%H%M%S}-") for name in every)
    return {"written": written.isoformat(timespec="seconds"), "copied": copied, "blank": not copied and _blank(path)}


def _blank(path):
    """Whether every byte is 0xFF, as on a chip nothing was written to."""
    with open(path, "rb") as f:
        data = f.read()
    return data.count(b"\xff") == len(data)


def facts(save, run, path, names):
    """The run's battles against what was kept of them. `save` is a parsed
    save of the run, `run` the companion's notes on it, `path` the watched
    save, and `names` gives a battle's trainers.

    A battle already in the log when the OxiDex first saw the run could not
    have been kept, so it is counted apart, as `before`."""
    folder = fightcopies.folder_for(save, path)
    has = set(os.listdir(folder)) if os.path.isdir(folder) else set()
    copies = {r["n"]: r for r in fightcopies.rows(folder)}
    result = {r["battle"].get("id"): r for r in fightcopies.rows(folder, fightcopies.RESULTS)}
    written, started = _written(), _seconds(run["started"])
    out = {"started": run["started"], "before": 0, "battles": 0, "box": 0, "late_box": 0, "turns": 0,
           "recorded": 0, "missed": [], "last_battle": None}
    for b in run["battles"]:
        noted = _seconds(b["noted"])
        if noted <= started + 5:
            out["before"] += 1
            continue
        out["battles"] += 1
        out["last_battle"] = b["noted"]
        row = copies.get((result.get(b["id"]) or {}).get("n"))
        box = bool(row and row["file"] in has)
        opened = box and row["how"] == "as the battle opened"
        turns = opened and row["file"].replace(".sav.gz", ".turns.jsonl.gz") in has
        recorded = any(abs(t - noted) <= NEAR for t in written)
        out["box"] += opened
        out["late_box"] += box and not opened
        out["turns"] += turns
        out["recorded"] += recorded
        if not opened or not (turns or recorded):
            what = [w for w, ok in (("box", opened), ("turns", turns or recorded)) if not ok]
            out["missed"].append({"who": names(b), "noted": b["noted"], "what": what})
    out["save"] = _save_copy(save, path)
    return out


def line(f, named=True):
    """The count in a sentence or two, with the fights not kept by name or,
    for the public file, by number."""
    n, said = f["battles"], []
    if not n:
        said.append("No trainer battle to record yet.")
    else:
        full = n - len(f["missed"])
        said.append(f"{full} of {n} battles recorded." if n > 1 else "The one battle was recorded." if full
                    else "The one battle was not recorded whole.")
        if f["recorded"] < n:
            said.append(f"The battle recorder's files match {f['recorded']} of them.")
    if f["missed"] and not named:
        lost = _lost(f)
        said.append(f"Not whole: {len(f['missed'])} (" + ", ".join(f"no {w} for {k}" for w, k in lost.items() if k) + "). Their names are on the PC.")
    elif f["missed"]:
        shown = f["missed"][-MISSED_SHOWN:]
        said.append("Not whole: " + "; ".join(f"{m['who']} (no {' or '.join(m['what'])})" for m in shown)
                    + (f"; and {len(f['missed']) - len(shown)} earlier" if len(f["missed"]) > len(shown) else "") + ".")
    if f["before"]:
        said.append(f"{f['before']} more were fought before the OxiDex first saw this run.")
    s = f["save"]
    if s is None:
        said.append("No save file is watched, so no save is copied.")
    elif not s["written"]:
        said.append("The watched save file is gone.")
    elif s["blank"]:
        said.append("The watched file is a new game's, with no save in it yet.")
    elif not s["copied"]:
        said.append("The last save has no copy.")
    return " ".join(said)


def _lost(f):
    return {w: sum(w in m["what"] for m in f["missed"]) for w in ("box", "turns")}


def public(f, now):
    """What is sent, and all of it. Each value is picked by name, so a new fact
    stays on the PC until someone adds it here."""
    save = f["save"]
    return {"day": f"{datetime.datetime.fromtimestamp(now):%Y-%m-%d}", "line": line(f, named=False),
            "counts": {**{k: f[k] for k in ("before", "battles", "box", "late_box", "turns", "recorded")},
                       "missed": len(f["missed"]), "lost": _lost(f), "save_copied": bool(save and save["copied"]),
                       "save_blank": bool(save and save["blank"])}}


# -- keeping and sending it ----------------------------------------------------------------

def load():
    """{"facts", "at", "sent", "error"}, or {} before the first count."""
    try:
        with open(kept_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _store(row):
    path = kept_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(row, f, indent=1, ensure_ascii=False)
        f.write("\n")
    os.replace(path + ".tmp", path)


def _git(*args, given=None, env=None):
    done = subprocess.run(["git", "-C", model.repo_root(), *args], input=given, capture_output=True, text=True,
                          timeout=60, env=dict(os.environ, GIT_TERMINAL_PROMPT="0", **(env or {})))
    if done.returncode:
        raise OSError((done.stderr.strip().splitlines() or [f"git {args[0]} failed"])[-1])
    return done.stdout.strip()


def send(body, branch=BRANCH, file=FILE, message="The run's records, counted (runrecords.py)", day=None):
    """Puts the count on its branch, on top of the last one, touching no
    checkout: the commit is made from the file alone, and dated by its day.
    The Test Trainer's team goes to a branch of its own the same way
    (testtrainer.py)."""
    midnight = (day or json.loads(body)["day"]) + "T00:00:00+0000"
    who = {f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER")
           for key, value in (("NAME", "OxiDex"), ("EMAIL", "oxidex@localhost"), ("DATE", midnight))}
    tip = _git("ls-remote", "origin", f"refs/heads/{branch}").split("\t")[0]
    if tip:
        _git("fetch", "-q", "--depth=1", "origin", tip)
    blob = _git("hash-object", "-w", "--stdin", given=body)
    tree = _git("mktree", given=f"100644 blob {blob}\t{file}\n")
    commit = _git("commit-tree", tree, *(("-p", tip) if tip else ()), "-m", message, env=who)
    _git("push", "-q", "origin", f"{commit}:refs/heads/{branch}")


class Keeper:
    """Counts once a minute from the companion's last reading, and sends the
    count when it has changed."""

    def __init__(self, read, sender=send, clock=time.time):
        self._read, self._send, self._clock = read, sender, clock
        self._tried = float("-inf")
        self._thread = None

    def look(self):
        """One count. True when it was sent."""
        got = self._read()              # (save, run, watched path, names, whether the game runs), or None
        if got is None:
            return False
        save, run, path, names, playing = got
        count, kept, now = facts(save, run, path, names), load(), self._clock()
        row = {"at": datetime.datetime.fromtimestamp(now).isoformat(timespec="seconds"), "line": line(count),
               "facts": count, "sent": kept.get("sent"), "error": kept.get("error")}
        done = False
        due = SEND_SECONDS if playing else RETRY_SECONDS if row["error"] else 0
        out = public(count, now)
        if count["battles"] and row["sent"] != out["counts"] and now - self._tried >= due:
            self._tried = now
            try:
                self._send(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
                row.update(sent=out["counts"], error=None)
                done = True
            except (OSError, subprocess.SubprocessError) as exc:
                row["error"] = str(exc)
        _store(row)
        return done

    def _loop(self):
        while True:
            time.sleep(LOOK_SECONDS)
            try:
                self.look()
            except Exception as exc:        # a bad count must not end the watch
                print(f"the run's records were not counted: {type(exc).__name__}: {exc}")

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, daemon=True, name="runrecords")
            self._thread.start()
        return self


def main():
    row = load()
    if not row:
        print("No count yet: the OxiDex makes one a minute after it has seen the run.")
        return 1
    print(f"{row['at']}: {row['line']}")
    if row["error"]:
        print(f"The count was not sent: {row['error']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
