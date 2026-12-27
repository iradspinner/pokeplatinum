"""Whether the run is recorded (runrecords.py), on made-up runs.

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_runrecords

Every file goes to a temporary folder, and the sends to a repository there.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

from . import alpha
from . import model
from . import runrecords as R
from . import savecopies
from . import savewatch as W
from . import test_savefile as T
from .test_companion import Game, fight, mon, save
from . import battlelog as B


def main():
    results = []
    check = lambda what, ok: results.append((what, bool(ok)))
    tmp = tempfile.mkdtemp()
    recordings = os.path.join(tmp, "recordings")
    os.makedirs(recordings)
    os.environ.update(OXIDEX_COMPANION=os.path.join(tmp, "run.json"), OXIDEX_ITEMS=os.path.join(tmp, "items.json"),
                      OXIDE_ALPHA_DIR=tmp, OXIDEX_FIGHTS=tmp, OXIDEX_SETTINGS=os.path.join(tmp, "settings.json"),
                      OXIDEX_RECORDINGS=recordings)

    # The bar on the page.
    now, on = [0.0], [False]
    recorder = R.Recorder(look=lambda: on[0])
    alarm = R.Alarm(recorder, clock=lambda: now[0])
    def read(battle, box, error=None, at=0, running=False):
        now[0], on[0], recorder._at = at, running, float("-inf")
        return alarm.read(battle, box, error)["level"]
    check("no bar outside a trainer battle", read(False, False) is None)
    check("nor in a battle's first seconds, while the copy is made", read(True, False, at=10) is None)
    check("red once nothing is keeping the fight", read(True, False, at=10 + R.OPENING) == "red")
    check("red when the box is lost, though the recorder runs", read(True, False, at=30, running=True) == "red")
    check("amber when only the OxiDex keeps it", read(True, True, at=30) == "amber")
    check("none when both do", read(True, True, at=30, running=True) is None)
    check("red for a full disk", read(True, True, "the fight's turns were not kept: No space left", at=30, running=True) == "red")
    check("a new battle has its own first seconds", read(False, True, at=40) is None and read(True, False, at=41) is None)

    # The recorder is seen by its process or by a file it is writing.
    # Under a name of its own: Ian's may be running while his PC lands a branch.
    R.RECORDER = "record-under-test.py"
    check("no recorder is seen where none runs", not R._process() and not R.Recorder().running())
    script = os.path.join(tmp, R.RECORDER)
    with open(script, "w") as f:
        f.write("import time; time.sleep(60)\n")
    proc = subprocess.Popen([sys.executable, script])
    for _ in range(50):
        if R._process():
            break
        time.sleep(0.1)
    check("its process is seen", R._process())
    proc.kill()
    proc.wait()
    check("and seen to stop", not R._process())

    # A run: Roark seen from his first reading, Joey fought with the OxiDex closed.
    ids = alpha._trainer_ids(model.repo_root())
    roark, joey = ids["TRAINER_LEADER_ROARK"], ids["TRAINER_DUMMY_238"]
    species = T.species_id("SPECIES_STARLY")

    def record(trainer, turns=9):
        return {"trainer_a": trainer, "turns": turns, "player": [species] * 2, "player_pid8": [1, 2],
                "player_levels": [10, 10], "opponents": [T.species_id("SPECIES_LILEEP")], "opponent_levels": [15],
                "ko_of_opponent": [0], "ko_of_player": [B.NONE, 0]}
    played = os.path.join(tmp, "run.sav")
    W.WATCHER.state["path"] = played
    up = [mon(1), mon(2)]
    g = Game()
    g.show(save(up))
    g.c.run()["started"] = "2026-01-01T00:00:00"      # the run is older than this test
    count = lambda: R.facts(*g.c.recorded()[:4])
    check("a run with no battle has nothing to miss", R.line(count()).startswith("No trainer battle to record yet."))
    check("the companion's page carries the bar", g.show(save(up), battle=fight([roark], up))["records"]
          == {"level": None, "text": None})
    g.show(save(up, log=[record(roark)]))
    f = count()
    check("a battle seen from the start is whole", (f["battles"], f["box"], f["turns"], f["missed"]) == (1, 1, 1, []))
    check("its lack of a recording is said", "files match 0" in R.line(f))
    with open(os.path.join(recordings, "battle.jsonl"), "w") as h:
        h.write("{}\n")
    check("a recording that ended with it counts", count()["recorded"] == 1)
    g.show(save(up, log=[record(roark), record(joey, 3), record(joey, 4)]))
    os.remove(os.path.join(recordings, "battle.jsonl"))
    f = count()
    check("battles the OxiDex slept through are missed", (f["battles"], f["box"], f["late_box"], len(f["missed"])) == (3, 1, 1, 2))
    check("and named", R.line(f).startswith("1 of 3 battles recorded.") and "(no box or turns)" in R.line(f))
    gone = os.path.join(R.fightcopies.folder_for(g.c.sv.save, played), "0001-roark.sav.gz")
    os.rename(gone, gone + ".away")
    check("a copy that has gone is missed too", len(count()["missed"]) == 3)
    os.rename(gone + ".away", gone)

    # The save's own copy.
    check("a watched save that is not there is said", "gone" in R.line(count()))
    with open(played, "wb") as h:
        h.write(b"\xff" * 0x80000)
    check("a new game's blank file is said to hold no save, not to lack a copy", R.line(count()).endswith("with no save in it yet.")
          and "has no copy" not in R.line(count()))
    with open(played, "wb") as h:
        h.write(save(up))
    check("a save with no copy is said", "has no copy" in R.line(count()))
    with open(played, "rb") as h:
        savecopies.keep(h.read(), g.c.sv.save, played)
    check("and one with its copy is not", count()["save"]["copied"])

    # A run the OxiDex meets late.
    os.remove(os.path.join(tmp, "run.json"))
    h = Game()
    h.show(save(up, log=[record(roark), record(joey)]))
    f = R.facts(*h.c.recorded()[:4])
    check("battles from before it was watched are counted apart", (f["before"], f["battles"]) == (2, 0))

    # Keeping and sending the count.
    sent, fail, clock, playing = [], [False], [1_800_000_000.0], [True]

    def sender(body):
        if fail[0]:
            raise OSError("no network")
        sent.append(json.loads(body))
    keeper = R.Keeper(lambda: (*g.c.recorded()[:4], playing[0]), sender, clock=lambda: clock[0])
    check("the first count is sent", keeper.look() and sent[0]["counts"]["battles"] == 3)
    # The repo is public: numbers and a day only (Ian's side of it stays on his PC).
    f, body = count(), json.dumps(sent[0])
    who = {word for m in f["missed"] for word in re.findall(r"[A-Za-z]{3,}", m["who"])}
    check("what is sent names no trainer", f["missed"] and who and not any(w.lower() in body.lower() for w in who))
    check("and gives no hour of play", re.fullmatch(r"\d{4}-\d\d-\d\d", sent[0]["day"]) and not re.search(r"\d\d:\d\d|T\d\d", body))
    check("it holds a day, a sentence and counts, and nothing else", set(sent[0]) == {"day", "line", "counts"} and all(
        isinstance(v, int) or k == "lost" and all(isinstance(n, int) for n in v.values()) for k, v in sent[0]["counts"].items()))
    lost = [sum(w in m["what"] for m in f["missed"]) for w in ("box", "turns")]
    check("its sentence says how many were not whole", sum(lost) and f"Not whole: {len(f['missed'])} (" in sent[0]["line"]
          and all(f"no {w} for {k}" in sent[0]["line"] for w, k in zip(("box", "turns"), lost) if k))
    check("the names stay in the file on this machine", all(w in R.load()["line"] for w in who))
    check("and not again while nothing changes", not keeper.look())
    g.show(save(up, log=[record(roark), record(joey, 3), record(joey, 4), record(roark, 5)]))
    clock[0] += 60
    check("a change during play waits its turn", not keeper.look())
    playing[0], fail[0] = False, True
    check("once the game closes it goes at once, and a failure is kept", not keeper.look() and R.load()["error"] == "no network")
    fail[0] = False
    check("it is not tried again straight away", not keeper.look())
    clock[0] += R.RETRY_SECONDS
    check("but later it is, and the error goes", keeper.look() and R.load()["error"] is None and len(sent) == 2)
    check("a restart does not send it again", not R.Keeper(lambda: (*g.c.recorded()[:4], False), sender).look())
    check("nothing is counted before a run is seen", not R.Keeper(lambda: None, sender).look())

    # The send itself, to a repository of its own.
    git = lambda *a, at: subprocess.run(["git", "-C", at, *a], check=True, capture_output=True, text=True).stdout.strip()
    far, near = os.path.join(tmp, "far.git"), os.path.join(tmp, "near")
    subprocess.run(["git", "init", "-q", "--bare", far], check=True)
    subprocess.run(["git", "init", "-q", near], check=True)
    git("config", "user.name", "a test", at=near)
    git("config", "user.email", "test@example.com", at=near)
    git("remote", "add", "origin", far, at=near)
    root, model.repo_root = model.repo_root, lambda: near
    try:
        for n in (1, 2):
            R.send(json.dumps({"day": f"2026-12-2{n}", "n": n}))
    finally:
        model.repo_root = root
    check("it reaches its branch, each on top of the last", git("show", f"{R.BRANCH}:{R.FILE}", at=far) == json.dumps({"day": "2026-12-22", "n": 2})
          and git("rev-list", "--count", R.BRANCH, at=far) == "2")
    # Older versions of git print UTC as +00:00, newer ones as Z.
    check("a commit carries its day's midnight and no name of his", set(git("log", "--format=%an %ae %cn %ce %aI %cI", R.BRANCH, at=far).replace("+00:00", "Z").splitlines())
          == {"OxiDex oxidex@localhost OxiDex oxidex@localhost " + " ".join([f"2026-12-2{n}T00:00:00Z"] * 2) for n in (1, 2)})
    check("and leaves the checkout alone", os.listdir(near) == [".git"])

    W.WATCHER.state["path"] = None
    shutil.rmtree(tmp)
    for what, ok in results:
        print("ok   " if ok else "FAIL ", what)
    good = sum(ok for _w, ok in results)
    print(f"{good} of {len(results)} passed")
    return 0 if good == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
