"""Wild Pokemon, met by walking to and fro in one spot until enough have come.

Each meeting is read out of the running battle, and the game then goes back to
the moment before the walk with another random seed, so the draws differ and
no battle has to be left.
"""
import os

from tools.oxide.encounters import livegame, savefile
from tools.oxide.savemaker import layout
from tools.oxide.savemaker.play import symbol
from tools.oxide.savemaker.save import species_data


def foe(game):
    """(species, gender) of the wild Pokemon in the battle being fought, or None."""
    ram = game.ram()
    beacon = livegame.beacon(ram)
    if not beacon or not beacon["context"]:
        return None
    at = beacon["context"]
    species, pv = (ram.get(at + layout.offsets()[f"BattleContext.battleMons[1].{f}"], k) for f, k in (("species", "H"), ("personality", "I")))
    if not species:
        return None
    name = savefile._tables()["species"][species]
    line = {"GENDER_RATIO_FEMALE_50": 127, "GENDER_RATIO_FEMALE_25": 63, "GENDER_RATIO_FEMALE_75": 191,
            "GENDER_RATIO_FEMALE_12_5": 31}.get(species_data(name)["gender_ratio"])
    return name, line and ("female" if pv & 0xFF < line else "male")


def meet(game, there, back, count, steps=400):
    """The wild Pokemon met over `count` walks. Fewer come back when the ground gives none."""
    state, met = os.path.join(game.folder, "before.dst"), []
    game.emu.savestate.save_file(state)
    for i in range(count):
        game.emu.savestate.load_file(state)
        game.emu.memory.write_long(symbol("sLCRNGState"), 0x41C64E6D * (i + 1) & 0xFFFFFFFF)        # nothing else moves it on the map
        for n in range(steps):
            if not game.step((there, back)[n % 2]) and not game.free():
                break
        for _ in range(60):
            if found := foe(game):
                met.append(found)
                break
            game.run(20)
        else:
            break
    return met
