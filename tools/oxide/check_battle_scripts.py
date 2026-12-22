#!/usr/bin/env python3
"""Checks that every built battle script fits the buffer the engine loads it into.

BattleSystem_LoadScript copies a script into BattleContext.battleScript, which
holds BATTLE_SCRIPT_SIZE_MAX words, and the lead Pokemon's battle data comes
straight after it. A longer script overwrites that Pokemon's species, stats and
moves. The engine's own assert says so only during a link, so nothing shows in
an ordinary game.
"""
import argparse
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def member_sizes(path):
    data = path.read_bytes()
    count = struct.unpack_from("<I", data, 0x18)[0]
    for i in range(count):
        start, end = struct.unpack_from("<II", data, 0x1C + 8 * i)
        yield end - start


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=ROOT / "build")
    args = parser.parse_args()
    header = (ROOT / "include/constants/battle.h").read_text()
    limit = 4 * int(re.search(r"#define BATTLE_SCRIPT_SIZE_MAX\s+(\d+)", header)[1])
    names = (ROOT / "res/battle/scripts/subscripts/sub_seq.order").read_text().split()
    checked, bad = 0, []
    for narc in ("sub_seq", "be_seq", "waza_seq"):
        for i, size in enumerate(member_sizes(args.build / f"res/battle/scripts/{narc}.narc")):
            checked += 1
            if size >= limit:
                bad.append(f"{names[i] if narc == 'sub_seq' else f'{narc} {i}'}: {size} bytes")
    for line in bad:
        print(f"too long, the limit is under {limit}: {line}")
    print(f"{checked} battle scripts checked, " + (f"{len(bad)} FAILED" if bad else "passed"))
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
