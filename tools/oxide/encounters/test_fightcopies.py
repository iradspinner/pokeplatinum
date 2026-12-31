"""The box kept before each trainer battle (fightcopies.py), on made-up runs.

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_fightcopies

The readings are test_companion's, and every file goes to a temporary folder.
"""
import gzip
import json
import os
import shutil
import sys
import tempfile

from . import alpha
from . import battlelog as B
from . import fightcopies as F
from . import model
from . import savefile as S
from . import savewatch as W
from . import test_savefile as T
from .test_companion import Game, fight, mon, save


def main():
    results = []
    check = lambda what, ok: results.append((what, bool(ok)))
    tmp = tempfile.mkdtemp()
    os.environ.update(OXIDEX_COMPANION=os.path.join(tmp, "run.json"), OXIDEX_ITEMS=os.path.join(tmp, "items.json"),
                      OXIDE_ALPHA_DIR=tmp, OXIDEX_FIGHTS=tmp, OXIDEX_SETTINGS=os.path.join(tmp, "settings.json"))
    ids = alpha._trainer_ids(model.repo_root())
    roark, joey = ids["TRAINER_LEADER_ROARK"], ids["TRAINER_DUMMY_238"]
    species = T.species_id("SPECIES_STARLY")

    def record(trainer, turns=9):
        return {"trainer_a": trainer, "turns": turns, "player": [species] * 2, "player_pid8": [1, 2],
                "player_levels": [10, 10], "opponents": [T.species_id("SPECIES_LILEEP")], "opponent_levels": [15],
                "ko_of_opponent": [0], "ko_of_player": [B.NONE, 0]}

    def fresh():
        for name in ("run.json", "save-copies"):
            p = os.path.join(tmp, name)
            shutil.rmtree(p) if os.path.isdir(p) else os.path.exists(p) and os.remove(p)
        return Game()

    folder = F.folder_for(S.parse(save(), "a test"), None)
    copies, over = lambda: F.rows(folder), lambda: F.rows(folder, F.RESULTS)
    box = {(1, 1): mon(5)[:S.BOX_RECORD], (30, 1): mon(6)[:S.BOX_RECORD]}
    up, down = [mon(1), mon(2)], [mon(1), mon(2, hp=0)]

    # One fight from its first reading to the battle log.
    g = fresh()
    g.show(save(up, boxed=dict(box)))
    check("nothing is kept outside a battle", not copies())
    g.show(save(up, boxed=dict(box)), battle=fight([], up))
    check("nor for a wild one", not copies())
    v = g.show(save(up, boxed=dict(box)), battle=fight([roark], up))
    check("a trainer battle keeps the box as it opens", [(r["n"], r["key"], r["kind"], r["trainers"]) for r in copies()]
          == [(1, "roark", "boss", ["TRAINER_LEADER_ROARK"])])
    check("the copy is the save data before the fight, whole", F.read(folder, copies()[0]) == save(up, boxed=dict(box)))
    check("it says who was dead before it", copies()[0]["dead"] == [6])
    check("the page says the box is kept, and no more", v["kept"]["this"] and v["kept"]["live"]
          and set(v["kept"]) == {"live", "error", "this", "last"} and set(v["kept"]["last"]) == {"label", "at"})
    g.show(save(up, boxed=dict(box)), battle=fight([roark], down))
    g.show(save(down, boxed=dict(box)), battle=fight([roark], down))
    check("one copy a battle, also once the party has been written back", len(copies()) == 1)
    g.show(save(down, boxed=dict(box), log=[record(roark)]), battle=fight([roark], down))
    g.show(save(down, boxed=dict(box), log=[record(roark)]))
    check("its result goes beside it, with who came and who fell to whom",
          [(r["n"], r["battle"]["turns"], [p["now"]["personality"] for p in r["battle"]["player"]]) for r in over()]
          == [(1, 9, [1, 2])] and len(copies()) == 1)

    with gzip.open(os.path.join(folder, "0001-roark.turns.jsonl.gz"), "rt", encoding="utf-8") as f:
        lines = [json.loads(x) for x in f]
    check("the turns are kept, one line a change, without the party", [x["turn"] for x in lines] == [3]
          and "enemyActive" in lines[0] and not {"player_party", "trainer_ids"} & set(lines[0]))

    # The next fight, and the same trainer again.
    g.show(save(up, boxed=dict(box), log=[record(roark)]), battle=fight([joey], up))
    check("the next trainer is the next copy, with the last fight's dead", [(r["n"], r["dead"]) for r in copies()][1:]
          == [(2, [2, 6])])
    for _ in range(F.NEW_FIGHT):
        g.show(save(up, boxed=dict(box), log=[record(roark)]))
    g.show(save(up, boxed=dict(box), log=[record(roark)]), battle=fight([joey], up))
    check("a fight taken up again with the same box is the same copy", len(copies()) == 2)
    for _ in range(F.NEW_FIGHT):
        g.show(save(up, log=[record(roark)]))
    g.show(save(up, log=[record(roark)]), battle=fight([joey], up))
    check("with another box it is a copy of its own", len(copies()) == 3)

    # Two trainers at once, as at Spear Pillar.
    g = fresh()
    g.show(save(up), battle=fight([joey, roark], up))
    g.show(save(down, log=[dict(record(roark), trainer_b=joey)]), battle=fight([joey, roark], down))
    check("two trainers are one fight with both", [(r["n"], r["trainers"]) for r in copies()]
          == [(1, ["TRAINER_DUMMY_238", "TRAINER_LEADER_ROARK"])] and [r["n"] for r in over()] == [1])

    # What the live reading missed.
    g = fresh()
    g.show(save(up, boxed=dict(box)))
    g.show(save(down, log=[record(roark)]))
    check("a battle never seen is kept from the reading before the log grew",
          [(r["n"], r["key"], r["how"]) for r in copies()] == [(1, "roark", "the last reading before its end")]
          and F.read(folder, copies()[0]) == save(up, boxed=dict(box)) and [r["n"] for r in over()] == [1])
    g.show(save(up, log=[record(roark), record(joey, 3), record(joey, 4)]))
    check("of several battles at once only the first can have that box", [r["n"] for r in over()] == [1, 2, None]
          and len(copies()) == 2)
    g = fresh()
    g.show(save(down, log=[record(roark)]))
    check("a first reading makes no copy of a fight it knows nothing of", not copies() and [r["n"] for r in over()] == [None])
    g = fresh()
    g.show(save(up), battle=fight([roark], up), torn=True)
    check("a reading caught mid-update is not kept", not copies())
    g.show(save(up), battle=fight([roark], up))
    check("the next whole one is", len(copies()) == 1)

    # Where the copies go, and a folder that refuses them.
    g = fresh()
    here = os.path.join(tmp, "played")
    os.makedirs(here)
    W.WATCHER.state["path"] = os.path.join(here, "run.sav")
    g.show(save(up), battle=fight([roark], up))
    check("they go beside the watched save", not copies() and len(F.rows(os.path.join(
        here, "save-copies", os.path.basename(os.path.dirname(folder)), "fights"))) == 1)
    W.WATCHER.state["path"] = None
    with open(os.path.join(tmp, "save-copies"), "wb") as f:
        f.write(b"a file where the folder should be")
    g = Game()
    v = g.show(save(up), battle=fight([roark], up))
    check("a copy that cannot be made is said on the page, and the companion goes on",
          "not kept" in v["kept"]["error"] and v["battle"]["label"] == "Roark" and not v["error"])

    shutil.rmtree(tmp)
    for what, ok in results:
        print("ok   " if ok else "FAIL ", what)
    good = sum(ok for _w, ok in results)
    print(f"{good} of {len(results)} passed")
    return 0 if good == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
