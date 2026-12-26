"""The Test Trainer: one trainer who is not in the game, whose team Ian edits
to try an idea out (Ian, 2026-12-26: "hey, check out the team that it's got
right now. Let's see if we can fit this, or is this idea going anywhere").

    python3 -m tools.oxide.encounters.testtrainer            # the team it has now, as text
    python3 -m tools.oxide.encounters.testtrainer --json     # the same, as its file holds it

It is edited at the top of the Trainers tab, in the same sheet as any trainer,
and kept after every edit that has no error, so whoever reads it has the team
on the screen. It stands in the place of a trainer of the game, whose split,
cap, weather and box it is tried under. The calculator lists it among the
opponents, and the Battle tab fights it wherever a branch could be chosen
(calc_trainers.TEST_BRANCH).

Nothing of it is in the tree: the team is in test-trainer.json, beside the
OxiDex's settings on Ian's PC. A thread in the cloud can't read that, so his
copy of the OxiDex sends the team to a branch of its own, claude/test-trainer,
once it has been left alone for a minute (Keeper), and this command reads the
branch where there is no file.
"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time

from . import alpha
from . import calc_trainers
from . import fightweather
from . import model
from . import runrecords
from . import savewatch
from . import trainers
from .calc_trainers import TEST_STEM as STEM

FILE, BRANCH = "test-trainer.json", "claude/test-trainer"
FIRST = "leader_roark"          # whose team it holds until Ian gives it another
ABILITY_SLOTS = {0: 1, 1: 2}    # a personality's last bit, and the slot it picks
LOOK_SECONDS, STILL_SECONDS, RETRY_SECONDS = 15, 60, 10 * 60
LOCK = threading.Lock()


def path():
    return os.environ.get("OXIDEX_TEST_TRAINER") or os.path.join(os.path.dirname(savewatch.settings_path()), FILE)


def _team_of(root, stem):
    """A trainer's file with everything the game would roll written down: the
    nature, the ability slot and the default moves. The Test Trainer's own id
    would roll others."""
    data = trainers.load(root, stem)
    party = []
    for m, shown in zip(data.get("party") or [], trainers.detail(root, stem)["members"]):
        built = shown["built"]
        slot = m.get("ability") or (ABILITY_SLOTS[built["personality"] & 1] if shown["abilities"]["2"] else 1)
        item = m.get("item") if built["item"] or isinstance(m.get("item"), str) else None
        moves = [mv for mv in m.get("moves") or shown["default_move_ids"] if mv != "MOVE_NONE"]
        party.append(dict(m, nature="NATURE_" + built["nature"].upper(), ability=slot, moves=moves,
                          item=item or "ITEM_NONE"))
    return dict(data, party=party)


def _first(root):
    return {"place": FIRST, "data": _team_of(root, FIRST), "before": None}


def state(root=None):
    """{"place": the stem it stands in for, "data": the team as a trainer
    file has it, "before": the place and team the last copy replaced}."""
    root = root or model.repo_root()
    try:
        with open(path(), encoding="utf-8") as f:
            kept = json.load(f)
        return dict(kept, place=kept["place"] if kept["place"] in trainers.fought(root) else FIRST)
    except FileNotFoundError:
        return _first(root)


def _keep(kept):
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    with open(path() + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(kept, f, indent=1, ensure_ascii=False)
        f.write("\n")
    os.replace(path() + ".tmp", path())


def facts(root):
    """What its page shows besides the team: whom it stands in for, and
    whether a copy can be taken back."""
    kept = state(root)
    place = next(r for r in trainers.listed(root) if r["stem"] == kept["place"])
    before = kept.get("before")
    return {"place": kept["place"], "place_label": place["label"], "place_version": place["version"],
            "place_split": place["split"],
            "before": before and [m["species"] for m in before["data"]["party"]]}


def save(root, data):
    """Keep an edited team. Refused with its findings on a lint error, and
    the last good team stays."""
    findings = trainers.lint(root, data)
    if any(f["severity"] == "error" for f in findings):
        raise trainers.SaveRefused("the team has an error, so the last good one is kept", findings)
    with LOCK:
        _keep(dict(state(root), data=data))
    return findings


def copy(root, stem):
    """Take a trainer's team and its place. The team that was here is held
    until the next copy, so that one press loses nothing."""
    if stem not in trainers.fought(root):
        raise KeyError(stem)
    with LOCK:
        old = state(root)
        _keep({"place": stem, "data": _team_of(root, stem), "before": {k: old[k] for k in ("place", "data")}})


def stand_in(root, stem):
    if stem not in trainers.fought(root):
        raise KeyError(stem)
    with LOCK:
        _keep(dict(state(root), place=stem))


def take_back(root):
    """The team the last copy replaced, back; the two change places."""
    with LOCK:
        old = state(root)
        if old.get("before"):
            _keep(dict(old["before"], before={k: old[k] for k in ("place", "data")}))


def text(root, kept=None):
    """The team in words, for a chat or a thread."""
    kept = kept or state(root)
    data = kept["data"]
    place = next(r for r in trainers.summary(root) if r["stem"] == kept["place"])
    flags = ", ".join(f[len("AI_FLAG_"):].replace("_", " ").capitalize() for f in data.get("ai_flags") or []) or "none"
    out = [f"Test Trainer, in the place of {place['label']}" + (f" ({place['version']})" if place["version"] else "")
           + f": {place['split']}'s split, cap {place['cap']}, {'double' if data.get('double_battle') else 'single'} battle",
           f"AI flags: {flags}",
           f"Opens in: {fightweather.text(fightweather.trainer(root, STEM, data, kept['place'])) or 'no weather or room'}"]
    for m, (species, s) in zip(data["party"], calc_trainers.build_trainer(root, STEM, data)):
        out.append(f"{species} {s['level']} @ {alpha.item_label(root, m['item']) if s.get('item') else 'nothing'}, {s['ability']}, {s['nature']}, "
                   f"IVs {s['ivs']['hp']}: {', '.join(s['moves'])}")
    return "\n".join(out)


# -- where a cloud thread can read it ------------------------------------------------------

def public(kept):
    return json.dumps({k: kept[k] for k in ("place", "data")}, indent=1, ensure_ascii=False) + "\n"


def send(body):
    """Sends the team, unless the branch already has it (a restart asks again)."""
    last = fetched()
    if last and public(last) == body:
        return
    runrecords.send(body, BRANCH, FILE, "The Test Trainer's team (testtrainer.py)", time.strftime("%Y-%m-%d"))


def fetched():
    """The team as it was last sent, or None."""
    git = ["git", "-C", model.repo_root()]
    if subprocess.run([*git, "fetch", "-q", "--depth=1", "origin", BRANCH], capture_output=True).returncode:
        return None
    done = subprocess.run([*git, "show", f"FETCH_HEAD:{FILE}"], capture_output=True, encoding="utf-8")
    return json.loads(done.stdout) if done.returncode == 0 else None


class Keeper:
    """Sends the team once it has been left alone for a minute and is not the
    one last sent. Only Ian's own copy runs it (server.main)."""

    def __init__(self, sender=send, clock=time.time):
        self._send, self._clock = sender, clock
        self._sent, self._tried = None, float("-inf")

    def look(self):
        """True when the team was sent."""
        try:
            still = self._clock() - os.path.getmtime(path())
            with open(path(), encoding="utf-8") as f:
                body = public(json.load(f))
        except FileNotFoundError:
            return False
        if body == self._sent or still < STILL_SECONDS or self._clock() - self._tried < RETRY_SECONDS:
            return False
        try:
            self._send(body)
        except (OSError, subprocess.SubprocessError) as exc:
            self._tried = self._clock()
            print(f"the Test Trainer's team was not sent: {exc}")
            return False
        self._sent, self._tried = body, float("-inf")
        return True

    def _loop(self):
        while True:
            time.sleep(LOOK_SECONDS)
            try:
                self.look()
            except Exception as exc:        # one bad look must not end the watch
                print(f"the Test Trainer's team was not sent: {type(exc).__name__}: {exc}")

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="testtrainer").start()
        return self


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true", help="the team as its file holds it")
    args = ap.parse_args(argv)
    root = model.repo_root()
    kept = state(root) if os.path.exists(path()) else fetched()
    if kept is None:
        print("The Test Trainer has no team yet: it is edited at the top of the OxiDex's Trainers tab.")
        return 1
    print(public(kept) if args.json else text(root, kept))
    return 0


if __name__ == "__main__":
    sys.exit(main())
