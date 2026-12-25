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
# For walking checks: nothing lives through these, and nothing blocks them.
STRONG = [("SPECIES_MEWTWO", ["MOVE_ERUPTION", "MOVE_HEAT_WAVE", "MOVE_EARTH_POWER"], "ABILITY_MOLD_BREAKER")] * 3
FRIENDS = ["SPECIES_STARAPTOR", "SPECIES_GARCHOMP", "SPECIES_GYARADOS", "SPECIES_LUCARIO", "SPECIES_GARDEVOIR"]


def trainer_ids():
    with open("generated/trainers.txt", encoding="utf-8") as f:
        return [line.split("=")[0].strip() for line in f]


def make(after, header, x, z, face="down", starter="SPECIES_TURTWIG", gender=0, party=None, level=None, money=50000,
         edit=None, undo=(), bag=None, register=None, quick=False):
    """(the save's bytes, the world it came from). `party` lists species, or
    (species, moves, ability, hp, status, held item, the number of the
    place it was met); without a level they stand at the cap
    in force. "strong" is a party that wins any battle on the road. `undo`
    names trainers, badges and flags the road went through and the check wants
    back, or (var, flag or trainer, value). `quick` turns the battles' animations off and
    gives PP to spare. `bag` ({item: count}) replaces the bag; `register` puts an
    item on Y. `edit` is called with the Save, the level and the trainer before
    it is written."""
    world = story.replay(after, starter=starter, gender=gender)
    for back in undo:
        if isinstance(back, tuple) and back[0].startswith("FLAG_"):
            (world.flags.add if back[1] else world.flags.discard)(world.values[back[0]])
        elif isinstance(back, tuple) and back[0].startswith("TRAINER_"):
            (world.flags.add if back[1] else world.flags.discard)(world.trainer_flag(trainer_ids().index(back[0])))
        elif isinstance(back, tuple):
            world.vars[world.values[back[0]]] = world.values.get(back[1], back[1])
        elif back.startswith("BADGE_"):
            world.badges.discard(world.values.get(back, back))
        elif back.startswith("TRAINER_"):
            world.flags.discard(world.trainer_flag(trainer_ids().index(back)))
        else:
            world.flags.discard(world.values[back])
    world.arrive("MAP_HEADER_" + header.upper())            # what the map sets as the player walks in; loading does not
    if bag is not None:
        world.items = {savefile._tables()["items"].index(i): n for i, n in bag.items()}
    lay = savefile._vars_layout()
    split = lay["splits"][world.vars[lay["values"]["VAR_LEVEL_CAP_SPLIT"]]]
    level = level or lay["caps"][split]
    trainer = {"id": 25097 | 32454 << 16, "name": "Tester", "gender": gender, "met": 16}
    made = writer.Save()
    made.blank()
    made.story(world, trainer["name"], gender, trainer["id"], money)
    made.place(world.values["MAP_HEADER_" + header.upper()], x, z, FACING[face])
    pp = 60 if quick or party == "strong" else None
    if quick or party == "strong":
        made.word(writer.PLAYER, "PlayerSave.options", writer.OPTIONS | 1 << 7, "<H")       # no move animations
    if party == "strong":
        party, level = STRONG, 100
    if register:
        made.word(writer.BAG, "Bag.registeredItem", savefile._tables()["items"].index(register))
    members = [(m,) if isinstance(m, str) else m for m in ([FINAL[starter]] + FRIENDS if party is None else party)]
    made.party([writer.pokemon(m[0], level, trainer, i, *m[1:2], ability=m[2] if len(m) > 2 else None, pp=pp,
                               hp=m[3] if len(m) > 3 else None, status=m[4] if len(m) > 4 else 0, item=m[5] if len(m) > 5 else None,
                               met=m[6] if len(m) > 6 else None)
                for i, m in enumerate(members)])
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
