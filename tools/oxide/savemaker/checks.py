"""In-game checks played from made saves, one emulator each, side by side.

    python3 -m tools.oxide.savemaker.checks [--sheets folder] [name ...]

A check makes its save, plays the ordinary ROM and returns a list of
(what was looked at, whether it held). `--sheets` keeps the screens it saw.
"""
import argparse
import json
import os
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor

from tools.oxide.encounters import battlelog, calc_trainers, savefile
from tools.oxide.savemaker import save as writer
from tools.oxide.savemaker.make import make
from tools.oxide.savemaker.play import Game

CHECKS = {}
VEILSTONE_GATE = "route_214_gate_to_veilstone_city"


def check(name, *saves):
    """Registers a check under `name`; `saves` are the arguments of make()."""
    def add(body):
        CHECKS[name] = (body, saves)
        return body
    return add


def header(name):
    with open("generated/map_headers.txt", encoding="utf-8") as f:
        return [line.strip() for line in f].index("MAP_HEADER_" + name.upper())


def talk(game, presses):
    for _ in range(presses):
        game.press("a", after=100)
        game.shot()


def walk(game, key, steps):
    for _ in range(steps):
        game.press(key, hold=16, after=4)


@check("ferry before HQ", ("candice", "snowpoint_city", 356, 246, "down"))
def ferry_before(game):
    talk(game, 8)
    return [("the sailor keeps you in Snowpoint", game.where()[0] == header("snowpoint_city")),
            ("no voyage is recorded", not game.flag("FLAG_SAILED_TO_BATTLE_ZONE"))]


@check("ferry after HQ", ("saturn 2", "snowpoint_city", 356, 246, "down"))
def ferry_after(game):
    talk(game, 32)
    return [("the ship reaches the Fight Area", game.where()[0] == header("fight_area")),
            ("the voyage is recorded", game.flag("FLAG_SAILED_TO_BATTLE_ZONE"))]


def gate(game, column, opens):
    walk(game, "down", 3)
    game.shot()
    if not opens:
        talk(game, 4)
    for _ in range(30):             # a man wanders the east column and can stand in the way
        walk(game, "down", 1)
        if game.where()[2] > 6:
            break
        game.run(60)
    game.shot()
    z = game.where()[2]
    return [(f"column {column}: " + ("the corridor is open" if opens else "the policeman stops you"), (z > 6) == opens)]


for _column in (4, 5, 6):
    for _stop, _opens in (("fantina", False), ("maylene", True)):
        check(f"Route 214 gate, column {_column}, after {_stop}", (_stop, VEILSTONE_GATE, _column, 4, "down"))(
            lambda game, column=_column, opens=_opens: gate(game, column, opens))


STRONG = [("SPECIES_GARCHOMP", ["MOVE_DRAGON_CLAW", "MOVE_EARTHQUAKE"])] * 3


@check("Abigail cannot be missed", ("maylene", "route_214", 718, 647, "down", "SPECIES_TURTWIG", 0, STRONG, 100))
def abigail(game):
    before = game.beaten("TRAINER_PSYCHIC_ABIGAIL")
    walk(game, "down", 16)
    game.shot()
    stopped = game.where()
    presses = 0
    while presses < 120 and not game.beaten("TRAINER_PSYCHIC_ABIGAIL"):
        game.press("a", after=100)
        presses += 1
        if presses % 6 == 0:
            game.shot()
    for _ in range(6):
        game.press("b", after=100)
    walk(game, "down", 6)
    game.shot()
    return [("she stops you on the straight way down", stopped[2] == 660 and not before),
            ("her fight is won and recorded", game.beaten("TRAINER_PSYCHIC_ABIGAIL")),
            ("the way is open afterwards", game.where()[2] > 660)]


KEEPER_LAST = "you. Go the rest of the way for them."
# The Lost Tower's graves: docs/oxide/lost-tower-keeper.md. Each of the lost is
# a species, its nickname, its level, the trainer it fell against, and that
# trainer's Pokemon by slot, where 7 is poison and the like. No trainer: the
# log has nothing on it. Out of order on purpose, since the stones go by level.
FALLEN = (
    ("SPECIES_STARAPTOR", "Biscuit", 44, "TRAINER_LEADER_ROARK", 0),
    ("SPECIES_GOLBAT", "Vlad", 30, None, None),
    ("SPECIES_LUXRAY", None, 20, "TRAINER_LEADER_GARDENIA", 7),
    ("SPECIES_GYARADOS", None, 31, None, None),
    ("SPECIES_BIBAREL", "Plank", 25, None, None),
    ("SPECIES_ROSERADE", None, 40, "TRAINER_LEADER_FANTINA", 2),
    ("SPECIES_GARDEVOIR", None, 35, None, None),
)


def crowd(count):
    """`count` of the lost, the last of them the highest level."""
    return (("SPECIES_STARAPTOR", "Biscuit", 60, None, None),) + tuple(
        ("SPECIES_BIBAREL", None, 5 + i // 2, None, None) for i in range(count - 1))


def bury(fallen):
    """Marks `fallen` as lost, one in the party and the rest in the boxes, with
    the battles they fell in."""
    def edit(made, level, trainer):
        ids = calc_trainers._tables(".")["ids"]
        names = savefile._tables()["species"]
        mons = [writer.pokemon(species, at, trainer, i, nickname=nickname, fallen=True)
                for i, (species, nickname, at, _, _) in enumerate(fallen)]
        alive = writer.pokemon("SPECIES_LUCARIO", level, trainer, 80)
        made.party([alive] + mons[:1])
        made.box([writer.pokemon("SPECIES_EEVEE", level, trainer, 81)] + mons[1:])
        for raw, (species, _, at, foe, slot) in zip(mons, fallen):
            if foe:
                with open(f"res/trainers/data/{foe[8:].lower()}.json", encoding="utf-8") as f:
                    team = json.load(f)["party"]
                made.battles.append({
                    "trainer_a": ids[foe], "turns": 5, "flags": battlelog.FLAG_WON, "split": 0,
                    "player": [names.index("SPECIES_LUCARIO"), names.index(species)], "player_pid8": [1, raw[0]],
                    "player_levels": [level, at], "opponents": [names.index(m["species"]) for m in team],
                    "opponent_levels": [m["level"] for m in team], "ko_of_opponent": [0] * len(team),
                    "ko_of_player": [battlelog.NONE, slot]})
    return edit


def tower(floor, x, z, fallen=()):
    """A save on that floor of the Lost Tower, facing up."""
    return ("maylene", f"route_209_lost_tower_{floor}f", x, z, "up", "SPECIES_TURTWIG", 0, None, None, 50000,
            bury(fallen))


def hear(game, lines, last, limit=12):
    """Reads a scene through to the message holding `last`, closes it, and
    returns which of `lines` were said, and whether the player can walk again.
    Each is looked for as its message stands, since the next writes over it."""
    heard = set()
    for _ in range(limit):
        game.press("a", after=100)
        game.shot()
        heard |= game.said((*lines, last))
        if last in heard:
            break
    game.press("a", after=100)
    before = game.where()
    moved = False
    for key in ("down", "left", "right"):
        walk(game, key, 2)
        moved = moved or game.where() != before
    return [(f"it says: {line}", line in heard) for line in (*lines, last)] + [
        ("the scene ends and lets the player go", moved)]


@check("the Lost Tower's keeper, nobody lost", tower(1, 7, 6))
def keeper_none(game):
    return hear(game, [], "May I never have to carve one.")


@check("the Lost Tower's keeper, one lost", tower(1, 7, 6, FALLEN[:1]))
def keeper_one(game):
    return hear(game, ["One of your own rests here."], KEEPER_LAST)


@check("the Lost Tower's keeper, seven lost", tower(1, 7, 6, FALLEN))
def keeper_seven(game):
    return hear(game, ["7 of your own rest here.", "The last stone is on floor 2."], KEEPER_LAST)


@check("the Lost Tower's graves, a blank stone", tower(1, 7, 10))
def grave_blank(game):
    return hear(game, [], "Nothing is carved on this stone.")


@check("the Lost Tower's graves, the lowest level on the first stone", tower(1, 7, 10, FALLEN))
def grave_first(game):
    return hear(game, ["LUXRAY, level 20.", "First met: Route 201.", "Fell in battle against"], "Leader Gardenia.")


@check("the Lost Tower's graves, the seventh on the second floor", tower(2, 13, 6, FALLEN))
def grave_seventh(game):
    return hear(game, ["Biscuit the STARAPTOR, level 44.", "Fell to the NACLSTACK of"], "Leader Roark.")


@check("the Lost Tower's graves, the stone that hides an item", tower(2, 10, 14, crowd(14)))
def grave_item(game):
    return hear(game, ["Biscuit the STARAPTOR, level 60."], "First met: Route 201.")


@check("the Lost Tower's graves, the first big tomb", tower(2, 8, 7, crowd(58)))
def grave_tomb(game):
    return hear(game, ["Biscuit the STARAPTOR, level 60."], "First met: Route 201.")


# Volkner's gym battle is a double against him alone (Ian, 2026-12-24). The
# road ends at Spear Pillar, so the save stands in his room with Cyrus beaten
# and the Sunyshore story unplayed: it shows his script, not the city's.
VOLKNER_ROOM = ("spear pillar", "sunyshore_city_gym_room_3", 11, 4, "up", "SPECIES_TURTWIG", 0)
VOLKNER_ONE_LINE = "Come back with two that can fight."
VOLKNER_OUT = "LANTURN and VIKAVOLT!"


@check("Volkner turns away a single Pokemon", VOLKNER_ROOM + (STRONG[:1], 100))
def volkner_one(game):
    heard = False
    for _ in range(8):
        game.press("a", after=100)
        game.shot()
        heard = heard or bool(game.said([VOLKNER_ONE_LINE]))
    return [("he asks for two that can fight", heard),
            ("no fight is recorded", not game.beaten("TRAINER_LEADER_VOLKNER")),
            ("you are still in his room", game.where()[0] == header("sunyshore_city_gym_room_3"))]


@check("Volkner fights as a double", VOLKNER_ROOM + (STRONG, 100))
def volkner_double(game):
    out = False
    for _ in range(40):
        game.press("a", after=100)
        game.shot()
        out = out or bool(game.said([VOLKNER_OUT]))
        if out:
            break
    game.run(600)
    game.shot()
    return [("he sends out Lanturn and Vikavolt together", out)]


def play(name, sheets):
    body, saves = CHECKS[name]
    try:
        with Game(make(*saves[0])[0]) as game:
            game.boot()
            game.shot()
            found = body(game)
            if sheets:
                game.sheet(os.path.join(sheets, name.replace(" ", "_").replace(",", "") + ".png"))
        return name, found
    except Exception:
        return name, [(traceback.format_exc(), False)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*", help="part of a check's name; none plays them all")
    ap.add_argument("--sheets")
    args = ap.parse_args()
    wanted = [n for n in CHECKS if not args.names or any(p.lower() in n.lower() for p in args.names)]
    if args.sheets:
        os.makedirs(args.sheets, exist_ok=True)
    bad = 0
    with ProcessPoolExecutor(max_workers=os.cpu_count(), max_tasks_per_child=1) as pool:
        for name, found in pool.map(play, wanted, [args.sheets] * len(wanted)):
            for what, held in found:
                bad += not held
                print(f"{'ok  ' if held else 'FAIL'}  {name}: {what}", flush=True)
    print("all passed" if not bad else f"{bad} failed")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
