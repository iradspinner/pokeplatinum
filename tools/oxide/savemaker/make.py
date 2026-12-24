#!/usr/bin/env python3
"""Makes a save at a point in the story, ready to load on this build's ROM.

    python3 -m tools.oxide.savemaker.make --after "saturn 2" --map snowpoint_city --at 356,246 --face down out.sav

Give the save the ROM's own name with .sav to load it. The ROM has to come
from this same tree, because the save follows its layout.
"""
import argparse
import sys

from tools.oxide.encounters import savefile
from tools.oxide.savemaker import save as writer
from tools.oxide.savemaker import story

FACING = {"up": 0, "down": 1, "left": 2, "right": 3}
FINAL = {"SPECIES_TURTWIG": "SPECIES_TORTERRA", "SPECIES_SCORBUNNY": "SPECIES_CINDERACE", "SPECIES_PIPLUP": "SPECIES_EMPOLEON"}
FRIENDS = ["SPECIES_STARAPTOR", "SPECIES_GARCHOMP", "SPECIES_GYARADOS", "SPECIES_LUCARIO", "SPECIES_GARDEVOIR"]


def make(after, header, x, z, face="down", starter="SPECIES_TURTWIG", gender=0, party=None, level=None, money=50000,
         edit=None):
    """(the save's bytes, the world it came from). `party` lists species, or
    (species, moves) pairs; without a level they stand at the cap in force.
    `edit` is called with the Save, the level and the trainer before it is written."""
    world = story.replay(after, starter=starter, gender=gender)
    lay = savefile._vars_layout()
    split = lay["splits"][world.vars[lay["values"]["VAR_LEVEL_CAP_SPLIT"]]]
    level = level or lay["caps"][split]
    trainer = {"id": 25097 | 32454 << 16, "name": "Tester", "gender": gender, "met": 16}
    made = writer.Save()
    made.blank()
    made.story(world, trainer["name"], gender, trainer["id"], money)
    made.place(world.values["MAP_HEADER_" + header.upper()], x, z, FACING[face])
    members = [(m, None) if isinstance(m, str) else m for m in party or [FINAL[starter]] + FRIENDS]
    made.party([writer.pokemon(species, level, trainer, i, moves) for i, (species, moves) in enumerate(members)])
    if edit:
        edit(made, level, trainer)
    return made.write(), world


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out")
    ap.add_argument("--after", required=True, help="a stop of story.PATH: " + ", ".join(n for n, _ in story.PATH))
    ap.add_argument("--map", required=True, dest="header")
    ap.add_argument("--at", required=True, help="x,z")
    ap.add_argument("--face", choices=FACING, default="down")
    ap.add_argument("--starter", default="SPECIES_TURTWIG", choices=FINAL)
    ap.add_argument("--girl", action="store_true")
    args = ap.parse_args()
    x, z = map(int, args.at.split(","))
    data, _ = make(args.after, args.header, x, z, args.face, args.starter, int(args.girl))
    with open(args.out, "wb") as f:
        f.write(data)
    print(savefile.summary(savefile.read(args.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
