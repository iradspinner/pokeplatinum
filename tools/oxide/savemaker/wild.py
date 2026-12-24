"""Wild Pokemon, met by walking to and fro in one spot until enough have come.

Each meeting is read out of the running battle, and the game then goes back to
the moment before the walk with another random seed, so the draws differ and
no battle has to be left.
"""
import os
import random

from tools.oxide.encounters import livegame, savefile
from tools.oxide.savemaker import layout
from tools.oxide.savemaker.play import symbol
from tools.oxide.savemaker.save import species_data


ROD_OUT, BITE = 0xA0, 2         # MapObject.unk_A0 of the player, and its value while a fish pulls


def sex(name, personality):
    line = {"GENDER_RATIO_FEMALE_50": 127, "GENDER_RATIO_FEMALE_25": 63, "GENDER_RATIO_FEMALE_75": 191,
            "GENDER_RATIO_FEMALE_12_5": 31}.get(species_data(name)["gender_ratio"])
    return line and ("female" if personality & 0xFF < line else "male")


def form(game):
    """The form of the wild Pokemon out there, once it has come out."""
    game.run(120)
    ram = game.ram()
    at = layout.offsets()["BattleContext.battleMons[1].type2"] + 1          # formNum, five bits right after it
    return ram.get(livegame.beacon(ram)["context"] + at, "B") & 31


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
    return name, sex(name, pv)


def meet(game, there, back, count, steps=400):
    """The wild Pokemon met over `count` walks. Fewer come back when the ground gives none."""
    state, met = os.path.join(game.folder, "before.dst"), []
    game.emu.savestate.save_file(state)
    for i in range(count):
        game.emu.savestate.load_file(state)
        game.emu.memory.write_long(symbol("sLCRNGState"), random.Random(i).getrandbits(32))        # nothing else moves it on the map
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


def fish(game, count, look=foe):
    """What `count` casts of the rod on Y bring, None where nothing bites."""
    state, met = os.path.join(game.folder, "before.dst"), []
    game.emu.savestate.save_file(state)
    for i in range(count):
        game.emu.savestate.load_file(state)
        game.emu.memory.write_long(symbol("sLCRNGState"), random.Random(i).getrandbits(32))
        game.press("y", after=30)
        for _ in range(200):
            if game.player(ROD_OUT) == BITE:
                break
            game.run(2)
        game.press("a", after=20)
        for _ in range(60):
            if game.free() or foe(game):
                break
            game.press("a", after=20)
        met.append(look(game) if foe(game) else None)
    return met


def catch(game):
    """Throws the bag's first ball (a Master Ball) at the wild Pokemon out there, and names it nothing."""
    for _ in range(40):
        game.run(30)
        game.listen()
        if game.said("What will"):
            break
    game.run(60)
    for tap in ((40, 170), (190, 40), (60, 40), (100, 170)):        # Bag, Poke Balls, the ball, Use
        game.touch(*tap)
        game.run(120)
        game.shot()
    for _ in range(60):
        if game.settle(30):
            break
        game.press("b" if game.said("nickname") or not game.said("added to the") else "a", after=40)       # A leaves the Pokedex page
        game.listen()
        game.shot() if _ % 6 == 0 else None


def find(game, species, there, back, tries=60, start=0):
    """Walks until that species comes, and stays in the battle. True when it did."""
    state = os.path.join(game.folder, "before.dst")
    game.emu.savestate.save_file(state)
    for i in range(start, start + tries):
        game.emu.savestate.load_file(state)
        game.emu.memory.write_long(symbol("sLCRNGState"), random.Random(i).getrandbits(32))
        for n in range(200):
            if not game.step((there, back)[n % 2]) and not game.free():
                break
        for _ in range(60):
            if found := foe(game):
                break
            game.run(20)
        if found and species in (None, found[0]):
            game.run(300)
            return True
    return False
