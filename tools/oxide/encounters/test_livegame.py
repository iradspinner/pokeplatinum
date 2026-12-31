"""The running game's reader (livegame.py), on a main memory built here.

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_livegame

The save data is test_savefile's, laid into memory where a beacon points, with
its footers and checksums spoiled, since the game leaves them out of date
between saves. The field and battle structs are laid out as the game has them.
"""
import os
import struct
import sys
import tempfile

from . import battlelog
from . import livegame as L
from . import savefile as S
from . import test_savefile as T

SAVE, FIELD, BATTLE = 0x02280000, 0x022C0000, 0x022D0000
BEACON_AT, CONTEXT = 0x02100C40, 0x022E0000


def memory(save, battle_party=None, on_field=True, torn=False, trainers=(0, 246, 0, 0)):
    ram = bytearray(0x400000)

    def put(addr, fmt, *values):
        struct.pack_into("<" + fmt, ram, addr - L.RAM_BASE, *values)

    body, size = SAVE + 0x14, T.NORMAL_SIZE + T.BOX_SIZE_30
    data = bytearray(save[:size])
    for end in (T.NORMAL_SIZE, size):       # the footers as an unsaved game has them
        data[end - S.FOOTER_SIZE:end] = bytes(S.FOOTER_SIZE)
    if torn:
        data[S.PARTY_AT + 8 + 4] |= 1
    ram[body - L.RAM_BASE:body - L.RAM_BASE + size] = data
    log = body + size
    put(log, "4s6H", b"OBL1", 1, 58, 60, 0, 0, 0)
    boxes = body + T.NORMAL_SIZE
    put(BEACON_AT, "IIHH7IHH", 0x4E42584F, 0x4E42584F ^ 0xFFFFFFFF, 2, 0x2C, SAVE,
        body + S.PARTY_AT, boxes, log, CONTEXT if battle_party else 0, 0, 30, 22, 0)
    # A stray pointer to the save data, which must not pass for the field's.
    put(0x02200000, "I", SAVE)
    location, avatar, obj, manager = body + 0x9000, FIELD + 0x200, FIELD + 0x300, FIELD + 0x600
    put(location, "5i", 415, -1, 3, 10, 1)
    put(FIELD + L.FS_SAVE, "I", SAVE)
    put(FIELD + L.FS_LOCATION, "I", location)
    put(FIELD + L.FS_RUNNING, "I", int(on_field))
    put(FIELD + L.FS_AVATAR, "I", avatar)
    put(avatar + L.AVATAR_OBJECT, "I", obj)
    put(obj + L.OBJECT_FACING, "i", 3)
    put(obj + L.OBJECT_X, "3i", 7, 0, 12)
    put(obj + L.OBJECT_MANAGER, "I", manager)
    put(manager + L.MANAGER_FIELD, "I", FIELD)
    if battle_party:
        put(BATTLE + L.BS_CONTEXT, "I", CONTEXT)
        put(BATTLE + L.BS_MAX_BATTLERS, "i", 2)
        for i in range(4):
            party = BATTLE + 0x1000 * (i + 1)
            put(BATTLE + L.BS_PARTIES + 4 * i, "I", party)
            put(party, "ii", 6, 1)
            ram[party + 8 - L.RAM_BASE:party + 8 + len(battle_party) - L.RAM_BASE] = battle_party
        put(BATTLE + L.BS_TRAINERS, "4H", *trainers)
    return bytes(ram)


def reading(ram):
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(ram)
    try:
        return L.read(f.name)
    finally:
        os.unlink(f.name)


def main():
    results = []
    check = lambda what, ok: results.append((what, bool(ok)))
    chimchar = T.species_id("SPECIES_CHIMCHAR")
    mon = lambda level: T.record(0x12345678, chimchar, [T.move_id("MOVE_SCRATCH")],
                                 T.ability_id("ABILITY_BLAZE"), exp=300, party_level=level)
    save = T.make_save([mon(6)], {(30, 30): mon(6)[:S.BOX_RECORD]}, normal_counters=(2, 0),
                       box_size=T.BOX_SIZE_30, flags=(1500,))
    want = S.parse(save)

    live = reading(memory(save))
    got = S.parse(live["save_bytes"])
    check("the party, boxes and progress read as the save's own",
          all(got[k] == want[k] for k in ("party", "boxes", "progress", "box_count")))
    check("no build mismatch", not got["era"]["mismatches"])
    check("a flag set since the last save shows", S.flags_set(live["save_bytes"], [1499, 1500]) == {1500})
    check("the battle log's copy is valid", battlelog.copies(live["save_bytes"])[0]["valid"])
    check("the player's map, tile and facing", live["map"] == {
        "id": 415, "header": "MAP_HEADER_TWINLEAF_TOWN_PLAYER_HOUSE_2F", "x": 7, "z": 12,
        "facing": "east", "on_field": True, "event_running": False})
    check("no battle outside one", live["battle"] is None and not live["torn"])

    live = reading(memory(save, battle_party=mon(9), on_field=False))
    check("in battle, the map is the one left", live["map"]["x"] == 3 and not live["map"]["on_field"])
    check("in battle, the party is the battle's",
          [m["level"] for m in live["battle"]["player_party"]] == [9])
    check("in battle, the trainer's id", live["battle"]["trainer_ids"] == [246])

    met = lambda *four: reading(memory(save, battle_party=mon(9), trainers=four))["battle"]["trainer_ids"]
    check("a true double names its one trainer in both seats, and it reads as one", met(0, 320, 0, 320) == [320])
    check("the two of a tag battle are both read, and the partner is not", met(0, 528, 619, 407) == [528, 407])

    check("a record caught mid-update is reported", reading(memory(save, torn=True))["torn"])
    check("memory with no game in it reads as None", reading(bytes(0x400000)) is None)

    for what, ok in results:
        print(("ok    " if ok else "FAIL  ") + what)
    bad = sum(not ok for _w, ok in results)
    print(f"{len(results) - bad} of {len(results)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
