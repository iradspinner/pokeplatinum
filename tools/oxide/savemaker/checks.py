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
# The keeper: docs/oxide/lost-tower-keeper.md. Each of the lost is a species, its
# nickname, the trainer it fell against, and that trainer's Pokemon by slot,
# where 7 is poison and the like. No trainer: the log has nothing on it.
KEEPER_FALLEN = (
    ("SPECIES_STARAPTOR", "Biscuit", "TRAINER_LEADER_ROARK", 0),
    ("SPECIES_LUXRAY", None, "TRAINER_LEADER_GARDENIA", 7),
    ("SPECIES_GOLBAT", "Vlad", None, None),
    ("SPECIES_GARDEVOIR", None, "TRAINER_RIVAL_ROUTE_209_TURTWIG", 1),
    ("SPECIES_GYARADOS", None, None, None),
    ("SPECIES_BIBAREL", "Plank", None, None),
    ("SPECIES_ROSERADE", None, "TRAINER_LEADER_FANTINA", 2),
)


def bury(count):
    """Marks the first `count` of KEEPER_FALLEN as lost, one in the party and
    the rest in the box, with the battles they fell in."""
    def edit(made, level, trainer):
        ids = calc_trainers._tables(".")["ids"]
        names = savefile._tables()["species"]
        mons = [writer.pokemon(species, level, trainer, i, nickname=nickname, fallen=True)
                for i, (species, nickname, _, _) in enumerate(KEEPER_FALLEN[:count])]
        alive = writer.pokemon("SPECIES_LUCARIO", level, trainer, 40)
        made.party([alive] + mons[:1])
        made.box([writer.pokemon("SPECIES_EEVEE", level, trainer, 41)] + mons[1:])
        for raw, (species, _, foe, slot) in zip(mons, KEEPER_FALLEN):
            if foe:
                with open(f"res/trainers/data/{foe[8:].lower()}.json", encoding="utf-8") as f:
                    team = json.load(f)["party"]
                made.battles.append({
                    "trainer_a": ids[foe], "turns": 5, "flags": battlelog.FLAG_WON, "split": 0,
                    "player": [names.index("SPECIES_LUCARIO"), names.index(species)], "player_pid8": [1, raw[0]],
                    "player_levels": [level, level], "opponents": [names.index(m["species"]) for m in team],
                    "opponent_levels": [m["level"] for m in team], "ko_of_opponent": [0] * len(team),
                    "ko_of_player": [battlelog.NONE, slot]})
    return edit


def keeper(count):
    return ("maylene", "route_209_lost_tower_1f", 7, 6, "up", "SPECIES_TURTWIG", 0, None, None, 50000, bury(count))


def hear(game, lines, last, limit=60):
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
    walk(game, "down", 2)
    game.shot()
    return [(f"he says: {line}", line in heard) for line in (*lines, last)] + [
        ("the scene ends and lets the player go", game.where() != before)]


@check("the Lost Tower's keeper, nobody lost", ("maylene", "route_209_lost_tower_1f", 7, 6, "up"))
def keeper_none(game):
    return hear(game, [], "May I never have to learn one.")


@check("the Lost Tower's keeper, one lost", keeper(1))
def keeper_one(game):
    return hear(game, ["One of your own rests here.", "Biscuit the STARAPTOR, level 44.", "First met: Route 201.",
                       "It fell to the NACLSTACK of", "Leader Roark."], KEEPER_LAST)


@check("the Lost Tower's keeper, seven lost", keeper(7))
def keeper_seven(game):
    return hear(game, ["7 of your own rest here.", "Biscuit the STARAPTOR, level 44.", "LUXRAY, level 44.",
                       "It fell in the battle against", "Leader Gardenia.", "Vlad the GOLBAT, level 44.",
                       "It fell to the PRIMEAPE of", "GYARADOS, level 44.", "Plank the BIBAREL, level 44.", "Shall I go on?",
                       "ROSERADE, level 44.", "Leader Fantina."], KEEPER_LAST)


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
