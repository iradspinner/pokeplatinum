"""The sealed predictions from the box before a fight (plbox.py), on a
made-up box at Roark. The search itself is stubbed: plfastpick has its own
tests, and one search takes minutes.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_plbox
"""
import json
import os
import shutil
import sys
import tempfile

from . import plbox as X
from ..encounters import alpha, battlelog, fightcopies, model, savefile
from ..encounters import test_companion as C
from ..encounters import test_savefile as T

PARTY = ["SPECIES_TURTWIG", "SPECIES_STARLY", "SPECIES_SHINX", "SPECIES_GEODUDE", "SPECIES_ZUBAT", "SPECIES_ABRA"]
BOXED = ["SPECIES_MACHOP", "SPECIES_BUDEW", "SPECIES_PSYDUCK", "SPECIES_BIDOOF"]


def mon(pid, species, moves=("MOVE_TACKLE",), item=0):
    level = 13
    return T.record(pid, T.species_id(species), [T.move_id(m) for m in moves], T.ability_id("ABILITY_KEEN_EYE"),
                    exp=level ** 3, party_level=level, met=savefile._tables()["places"].index("Route 201"),
                    **({"item": item} if item else {}))


def refused(call, *a):
    try:
        call(*a)
    except SystemExit:
        return True
    return False


def main():
    results = []
    check = lambda what, ok: results.append((what, bool(ok)))
    tmp = tempfile.mkdtemp()
    os.environ.update(OXIDEX_COMPANION=os.path.join(tmp, "run.json"), OXIDEX_ITEMS=os.path.join(tmp, "items.json"),
                      OXIDE_ALPHA_DIR=tmp, OXIDEX_FIGHTS=tmp, OXIDEX_SETTINGS=os.path.join(tmp, "settings.json"))
    ids = alpha._trainer_ids(model.repo_root())
    roark, joey = ids["TRAINER_LEADER_ROARK"], ids["TRAINER_DUMMY_238"]
    tm = "ITEM_TM39"
    taught = next(m for m, it in X._tms().items() if it == tm)
    taught_id = next(c for c, n in X.plteam.move_names().items() if n == taught)
    boxed = {(1, i + 1): mon(200 + i, s)[:savefile.BOX_RECORD] for i, s in enumerate(BOXED[:3])}
    boxed[30, 1] = mon(203, BOXED[3])[:savefile.BOX_RECORD]         # the graveyard
    before = [mon(100 + i, s) for i, s in enumerate(PARTY)]
    now = [mon(100, PARTY[0], ("MOVE_TACKLE", taught_id))] + before[1:]
    record = {"trainer_a": roark, "turns": 9, "player": [T.species_id(s) for s in PARTY],
              "player_pid8": [100 + i for i in range(6)], "player_levels": [13] * 6,
              "opponents": [T.species_id("SPECIES_LILEEP")], "opponent_levels": [15], "ko_of_opponent": [0],
              "ko_of_player": [battlelog.NONE, 0] + [battlelog.NONE] * 4}
    g = C.Game()
    g.show(C.save(before, boxed=dict(boxed), bag=[(tm, 1)]), battle=C.fight([joey], before))
    for _ in range(fightcopies.NEW_FIGHT):
        g.show(C.save(now, boxed=dict(boxed)))
    g.show(C.save(now, boxed=dict(boxed)), battle=C.fight([roark], now))
    folder = fightcopies.folder_for(savefile.parse(C.save(now), "a test"), None)
    row = X._row(folder, 2)

    had = X.pile(folder, row)
    check("party and boxes are one pile, by the Pokedex, without the dead",
          [m["species"] for m in had["mons"]] == sorted(PARTY + BOXED[:3], key=T.species_id))
    check("a TM taught since the last fight is back in the bag, and its move forgotten",
          had["given_back"] == [["Turtwig", taught]] and had["bag"][tm] == 1
          and next(m for m in had["mons"] if m["species"] == PARTY[0])["moves"] == ["Tackle"])
    said = X.brief(folder, 2)
    check("the brief has the whole box at the fight's level, and no word of the party",
          len({r["is"] for r in said["box"]}) == 9 and said["level"] == 16
          and not {"party", "slot", "held"} & {k for r in said["box"] for k in r})
    check("each Pokemon keeps its own nature", len({r["nature"] for r in said["box"]}) > 3)
    g.show(C.save(now, boxed=dict(boxed), log=[record]))
    check("the brief is the same once the result is there", X.brief(folder, 2) == said)

    check("a guess outside the box is refused", refused(X.guess, folder, 2, ["Garchomp"], None))
    check("nothing opens before both predictions are sealed", refused(X.opened, folder, 2))
    asked = []

    def searched(s, _procs, again=None, **_how):
        if again:
            st, keys, _foes, _flags = again([(s["keys"][0], None), (s["keys"][0], "Eviolite")])
            asked.extend(st["pokemon"][k].get("holds") for k in keys)
        return {"winner": ["Staravia", "Kadabra", "Geodude", "Machop", "Budew", "Psyduck"], "lead": "Geodude", "moves": {}, "items": {},
                "real": {"won": 1, "faints": 1}, "unlucky": {"won": 1, "faints": 2}, "minutes": 0, "read": len(s["keys"])}
    X._searched = searched
    X.best(folder, 2)
    check("the scorer's line may hold anything in the bag the simulator plays (Ian, 2026-12-29)",
          X.stock({"ITEM_EVIOLITE": 1, "ITEM_LEPPA_BERRY": 3, "ITEM_POTION": 2, "ITEM_ORAN_BERRY": 4})["every"]
          == {"Eviolite": 1, "Oran Berry": 4} and asked == [None, "Eviolite"])
    X.guess(folder, 2, ["Staravia", "Luxio", "Geodude", "Kadabra", "Zubat", "Turtwig"], "Geodude", "a test")
    out = X.opened(folder, 2)
    check("what he brought is set beside both, a line counting once at any stage",
          (out["same_as_best"], out["same_as_guess"], [b["is"] for b in out["brought"]][:2], out["fell"])
          == (3, 6, ["Turtwig", "Starly"], ["Starly"]))
    check("his own six is read with the moves it had", out["his_line_read"]["read"] >= 6)
    check("no prediction can be changed once it is open", refused(X.guess, folder, 2, ["Staravia"], None)
          and refused(X.best, folder, 2))
    with open(X._path(folder, row, "guess"), encoding="utf-8") as fh:
        check("a sealed file says when it was made", json.load(fh)["sealed"] <= out["guess"]["sealed"])
    double = next(f for f in X.plwhole.fights() if not f["single"] and f["role"] == "boss")
    names = [t["constant"] for t in X.goal.trainers_of(double["row"])]
    check("a double battle is left to be judged by hand",
          refused(X.ready, folder, dict(row, trainers=names, label=double["name"])))

    shutil.rmtree(tmp)
    for what, ok in results:
        print("ok   " if ok else "FAIL ", what)
    good = sum(ok for _w, ok in results)
    print(f"{good}/{len(results)} passed")
    return 0 if good == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
