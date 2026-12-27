"""Made-up moments of a run for looking at OxiDex Live without the game.

    PYTHONPATH=. python3 -m tools.oxide.encounters.live_sample OUT_DIR

Writes one JSON file a moment, each what /api/live answers at that point: a
new run in Twinleaf Town, a full team walking Iron Island before Byron, the
same team four turns into Byron, and Cyrus's two hidden teams, the most the
page ever has to hold. The saves are test_companion's, so the views come from
the same code the real page uses. Every file the run would write goes to a
scratch folder, so nothing touches a real run.
"""
import json
import os
import struct
import sys
import tempfile

from . import battlelog as B
from . import companion as C
from . import model
from . import pokedex
from . import savefile as S
from . import test_companion as TC
from . import test_savefile as T

ROOT = model.repo_root()
TEAM = ["EMPOLEON", "LUXRAY", "ROSERADE", "GYARADOS", "LUCARIO", "WEAVILE"]
BOX = ["STARAPTOR", "BIBAREL", "KRICKETUNE", "ABRA", "GEODUDE", "ZUBAT", "PONYTA", "FLOATZEL", "HAUNTER", "DRIFBLIM",
       "BRONZOR", "GASTRODON", "MACHOKE", "SKORUPI", "CROAGUNK", "SNEASEL", "RHYHORN", "MAGNETON", "TANGELA", "CHANSEY",
       "HOUNDOOM", "SWABLU", "TROPIUS", "CLEFAIRY"]
FELL = {"KRICKETUNE", "GEODUDE", "PONYTA", "MACHOKE"}


def record(pid, name, level, hp=None, boxed=False):
    """A Pokemon at this level with the last four moves its species learns by
    then, and `hp` percent of its health left."""
    species = f"SPECIES_{name}"
    with open(os.path.join(ROOT, "res", "pokemon", pokedex.load(ROOT, species)["folder"], "data.json"), encoding="utf-8") as f:
        data = json.load(f)
    moves = [m for at, m in data["learnset"]["by_level"] if at <= level]
    moves = list(dict.fromkeys(reversed(moves)))[:4]
    ability = next(a for a in data["abilities"] if a != "ABILITY_NONE")
    exp = S._tables()["exp"][data["exp_rate"].replace("EXP_RATE_", "").lower()][level]
    raw = bytearray(T.record(pid, T.species_id(species), [T.move_id(m) for m in moves], T.ability_id(ability), exp=exp,
                             party_level=level, met=S._tables()["places"].index("Route 201")))
    if boxed:
        return bytes(raw[:S.BOX_RECORD])
    top = (2 * data["base_stats"]["hp"] + 31) * level // 100 + level + 10
    stats = bytearray(S._decode(bytes(raw[S.BOX_RECORD:]), pid))
    struct.pack_into("<HH", stats, 6, top if hp is None else top * hp // 100, top)
    raw[S.BOX_RECORD:] = S._decode(bytes(stats), pid)
    return bytes(raw)


def moments():
    folder = tempfile.mkdtemp()
    os.environ.update(OXIDEX_COMPANION=os.path.join(folder, "run.json"), OXIDEX_ITEMS=os.path.join(folder, "items.json"),
                      OXIDE_ALPHA_DIR=folder, OXIDEX_FIGHTS=folder)
    ids = C.alpha._trainer_ids(ROOT)
    items, checks = C.areaitems.build(), C.checks_index()

    def game():
        g = TC.Game()
        g.c._items, g.c._checks = items, checks
        return g

    start = TC.save([record(1, "PIPLUP", 6)], variables={"VAR_FOLLOWER_RIVAL_STATE": 2})
    yield "start", game().show(start, header="TWINLEAF_TOWN")

    os.path.exists(C.run_path()) and os.remove(C.run_path())
    boxed = {(1 + i // 30, 1 + i % 30): record(100 + i, n, 20 + i % 19, boxed=True) for i, n in enumerate(BOX)}
    pick = lambda n: T.species_id(f"SPECIES_{n}")
    won = lambda who, foes, by, turns, fell=None: {
        "trainer_a": ids[who], "turns": turns, "player": [pick(n) for n in TEAM], "player_pid8": list(range(1, 7)),
        "player_levels": [38] * 6, "opponents": [pick(n) for n in foes], "opponent_levels": [39] * len(foes),
        "ko_of_opponent": by, "ko_of_player": [fell if fell is not None and i == 4 else B.NONE for i in range(6)]}
    log = [won("TRAINER_LEADER_WAKE", ["GYARADOS", "QUAGSIRE", "FLOATZEL"], [1, 2, 1], 14),
           won("TRAINER_LEADER_MAYLENE", ["MEDITITE", "MACHOKE", "LUCARIO"], [3, 3, 0], 11)]
    split = C.SPLITS.index("Byron")
    team = [record(i + 1, n, 43 - i % 3) for i, n in enumerate(TEAM)]
    hurt = [record(i + 1, n, 43 - i % 3, hp) for i, (n, hp) in enumerate(zip(TEAM, (64, 100, 31, 100, 0, 100)))]
    flags = TC.beaten(*(c for f in C.order() if f["split"] == "Byron" and f["key"] != "byron" for c in f["constants"]))
    late = dict(split=split, badges=0x1F, boxed=boxed, log=log)
    g = game()
    yield "walking", g.show(TC.save(team, flags=flags, **late), header="IRON_ISLAND_B1F_LEFT_ROOM")
    byron = TC.fight([ids["TRAINER_LEADER_BYRON"]], hurt)
    lead = C.team("TRAINER_LEADER_BYRON")["members"][1]
    byron.update(turn=4, enemyActive=[{"species": T.species_id(lead["species"]), "level": lead["level"], "currentHp": 71, "maxHp": 128}])
    yield "battle", g.show(TC.save(hurt, flags=flags, **late), header="CANALAVE_CITY_GYM", battle=byron)

    cyrus = next(f for f in C.order() if f["key"] == "cyrus_3")
    before = C.order()[:C.order().index(cyrus)]
    done = TC.beaten(*(c for f in before for c in f["constants"]))
    yield "two-teams", game().show(TC.save(team, split=C.SPLITS.index(cyrus["split"]), badges=0x7F, boxed=boxed, log=log, flags=done),
                                   header="DISTORTION_WORLD_1F")


def main(argv=None):
    out = (argv or sys.argv[1:])[0]
    os.makedirs(out, exist_ok=True)
    for name, view in moments():
        with open(os.path.join(out, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(view, f, ensure_ascii=False, indent=1)
        print(name, view["next"] and view["next"]["label"], "|", (view["place"] or {}).get("name"), "|", len(view["team"]), len(view["box"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
