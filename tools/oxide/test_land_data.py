#!/usr/bin/env python3
"""The land data check's own test, so a stray map edit provably fails the gate.

    python3 tools/oxide/test_land_data.py [--base ~/roms/base.nds]

Builds a copy of the base ROM in memory with one map chunk edited and runs
verify_narcs.check_land_data against the base ROM with a registry given
directly. The drawn cases put mapgrass.py's grass on Sandgem Town's lawn.
Writes nothing.
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ndspy.narc  # noqa: E402
import ndspy.rom  # noqa: E402

import mapgrass  # noqa: E402
import verify_narcs as vn  # noqa: E402

PATH = "fielddata/land_data/land_data.narc"
MEMBER, LX, LZ = 5, 12, 20  # a Route 201 chunk and a tile inside it
TOWN, LAWN = 7, [(x, z) for z in (15, 16) for x in range(14, 21)]  # Sandgem Town


def edited(rom, nb, change, member=MEMBER):
    """A copy of rom whose land data member has `change` applied."""
    copy = ndspy.rom.NintendoDSRom(rom.save())
    narc = ndspy.narc.NARC(copy.files[nb[PATH]])
    data = bytearray(narc.files[member])
    change(data)
    narc.files[member] = bytes(data)
    copy.files[nb[PATH]] = narc.save()
    return copy


def set_behaviour(value, tiles=((LX, LZ),)):
    def change(data):
        for lx, lz in tiles:
            o = 16 + (lz * 32 + lx) * 2
            v = struct.unpack_from("<H", data, o)[0]
            struct.pack_into("<H", data, o, (v & 0xFF00) | value)
    return change


def draw(entry):
    def change(data):
        data[:] = mapgrass.lay_member(bytes(data), entry)[0]
    return change


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=os.path.expanduser("~/roms/base.nds"))
    a = ap.parse_args()
    ref = ndspy.rom.NintendoDSRom.fromFile(a.base)
    nb = vn.walk(ref.filenames)
    member = f"map_data_{MEMBER:03d}"
    grass = {member: {"why": ["test"], "tiles": {f"{LX},{LZ}": {"from": "TILE_BEHAVIOR_NONE",
                                                                 "to": "TILE_BEHAVIOR_TALL_GRASS"}}}}
    with_grass = edited(ref, nb, set_behaviour(2))
    stray = edited(with_grass, nb, lambda d: d.__setitem__(len(d) - 1, d[-1] ^ 1))
    bare = {"why": ["test"], "tiles": {f"{x},{z}": {"from": "TILE_BEHAVIOR_NONE", "to": "TILE_BEHAVIOR_TALL_GRASS"}
                                        for x, z in LAWN}}
    town = {f"map_data_{TOWN:03d}": dict(bare, drawn={"height": 16})}
    entry = town[f"map_data_{TOWN:03d}"]
    fewer = dict(entry, tiles={k: v for k, v in entry["tiles"].items() if k != "14,15"})
    lawn = edited(ref, nb, set_behaviour(2, LAWN), TOWN)
    drawn = edited(lawn, nb, draw(entry), TOWN)
    cases = [
        ("an unchanged ROM with nothing registered passes", ref, {}, True),
        ("a registered tile set as registered passes", with_grass, grass, True),
        ("the same edit with nothing registered fails", with_grass, {}, False),
        ("a registered tile never applied fails", ref, grass, False),
        ("a byte changed outside the registered tile fails", stray, grass, False),
        ("grass drawn as registered passes", drawn, town, True),
        ("grass drawn on a map not registered as drawn fails", drawn, {f"map_data_{TOWN:03d}": bare}, False),
        ("grass registered as drawn and never drawn fails", lawn, town, False),
        ("grass drawn on one tile too few fails", edited(lawn, nb, draw(fewer), TOWN), town, False),
        ("a drawn map changed elsewhere in its model fails",
         edited(drawn, nb, lambda d: d.__setitem__(0x2000, d[0x2000] ^ 1), TOWN), town, False),
    ]
    failed = 0
    for name, built, reg, want in cases:
        got = vn.check_land_data(built, ref, nb, nb, reg)
        ok = got == want
        failed += not ok
        print(("ok     " if ok else "FAILED ") + name)
    print(f"{len(cases) - failed} passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
