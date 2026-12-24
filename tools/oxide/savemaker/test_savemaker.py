"""The save maker's own checks: python3 -m tools.oxide.savemaker.test_savemaker

Needs a built tree. The save is read back with the OxiDex's save reader, which
was written against real saves, not with anything the maker shares.
"""
import struct
import sys

from tools.oxide.encounters import savefile
from tools.oxide.savemaker import layout, make, story


def main():
    bad = 0

    def check(what, ok, detail=""):
        nonlocal bad
        bad += not ok
        print(("ok    " if ok else "FAIL  ") + what + (f": {detail}" if detail and not ok else ""))

    fights = story.markers()
    for starter in make.FINAL:
        world = story.replay(story.PATH[-1][0], starter=starter)
        shown = [world.shows(m) for _, _, m in fights]
        last = max(i for i, s in enumerate(shown) if s)
        missing = [name for (_, name, _), s in zip(fights[:last], shown) if not s]
        check(f"the replay wins every story fight on its road ({starter})", not missing, missing)
    data, world = make.make("saturn 2", "snowpoint_city", 356, 246)
    save = savefile.parse(data)
    check("the save's blocks are this build's size", not save["era"]["mismatches"], save["era"]["mismatches"])
    check("the party reads back clean", len(save["party"]) == 6 and not any(m["problems"] for m in save["party"]))
    check("the badges and the level cap are the story's",
          save["progress"]["badges"] == 7 and save["progress"]["split"]["name"] == "Galactic", save["progress"])
    lay = savefile._vars_layout()
    club = lay["values"]["FLAG_COMMUNICATION_CLUB_ACCESSIBLE"]
    want = {f for f in world.flags | {club} if 0 < f < lay["num_flags"]}
    got = savefile.flags_set(data, range(1, lay["num_flags"]))
    got = {n for n, on in got.items() if on} if isinstance(got, dict) else set(got)
    check("every flag reads back", got == want, sorted(got ^ want)[:10])
    where, _ = layout.entries()
    start = where[6][1] + layout.offsets()["FieldOverworldState.special"]
    check("the player stands where asked", struct.unpack_from("<iiiii", data, start)
          == (world.values["MAP_HEADER_SNOWPOINT_CITY"], -1, 356, 246, 1))
    print("all passed" if not bad else f"{bad} failed")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
