"""Faults the self-playing kit has found, kept so that they stay fixed."""
import json

from engine import MOVES, ROOT, TRAINER, TRAINERS, mon
from harness import check, mew


@check("party moves", "A move that fails, and bad poison, leave the lead's own moves alone")
def party_moves(t):
    """0fcc4cf9: a script too long for its buffer wrote over the lead's battle data."""
    foe = mon("clefairy", ["splash", "toxic"], level=5, ability="magic guard")
    for what, foe_script in (("a Dragon move into a Fairy type", [1]), ("Toxic", [2])):
        r = t.fight(mew("dragon claw", "psychic", "surf", "recover", level=100, ability="no guard"), foe, [1, 2, 2], foe_script)
        t.ok(r.state == 4 and bool(r.final_party), "the battle ends")
        moves = r.final_party[0]["moves"] if r.final_party else ()
        names = [next(k[5:] for k, v in MOVES.items() if v == m) for m in moves]
        t.ok(names == ["DRAGON_CLAW", "PSYCHIC", "SURF", "RECOVER"], f"after {what}, Mew leaves with {', '.join(names)}")


def _long_named_trainers():
    """One trainer for each name too long for the vanilla name field, spare records left out.

    Pairs ("Al & Kay") fight only double battles, and their names are vanilla's own.
    """
    seen = {}
    for path in sorted((ROOT / "res/trainers/data").glob("*.json")):
        name = json.loads(path.read_text())["name"]
        if len(name) > 7 and "&" not in name and "dummy" not in path.stem:
            seen.setdefault(name, "TRAINER_" + path.stem.upper())
    return seen


def trainer_names(part, parts=8):
    """Split into parts so that they run side by side."""
    @check(f"trainer names/{part + 1}", "A long trainer name fits the battle's name field")
    def run(t):
        for name, trainer in list(_long_named_trainers().items())[part::parts]:
            r = t.runner.play([mew("splash")], [], [1], None, battle_type=TRAINER, trainers=(0, TRAINERS[trainer], 0, 0))
            t.fights.append(r)
            t.ok(not r.asserts and r.said(name + " sent out"), f"{name} ({trainer})")


for part in range(8):
    trainer_names(part)
