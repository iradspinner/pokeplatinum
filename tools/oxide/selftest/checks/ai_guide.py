"""The claims of docs/oxide/battle-ai/how-the-ai-plays.md, tried in the game.

The guide is what a player plans around, so a change to the trainer AI that
makes one of these fail changes the guide in the same commit.
"""
from checks.abilities import foe, user
from checks.trainer_ai import BASIC, EVAL, USUAL, scores
from engine import mon
from harness import check, mew, wall


def first(rows):
    return sorted({row[0] for row in rows})


@check("guide/knockout", "Guide: a knockout is worth 4, and 6 with a priority move")
def knockout(t):
    rows = scores(t, mew("splash", hp=1), foe("tackle", "quick attack", "splash"), ai=BASIC | EVAL, seeds=3)
    t.ok(rows and all(tuple(row[:3]) == (104, 106, 100) for row in rows), f"Tackle, Quick Attack, Splash score {rows[0][:3]}")


@check("guide/accuracy", "Guide: accuracy is never weighed")
def accuracy(t):
    rows = scores(t, wall(), foe("hydro pump", "surf", species="lapras", ability="shell armor"), ai=BASIC | EVAL, seeds=3)
    t.ok(rows and all(tuple(row[:2]) == (100, 99) for row in rows), f"Hydro Pump, Surf score {rows[0][:2]}")


@check("guide/survive", "Guide: Focus Sash is not seen, Sturdy is")
def survive(t):
    mach = foe("close combat", species="lucario", ability="inner focus", level=100)
    sash = scores(t, user("snorlax", "immunity", "splash", item="focus sash", level=20), mach, ai=BASIC | EVAL, seeds=3)
    sturdy = scores(t, user("aggron", "sturdy", "splash", level=20), mach, ai=BASIC | EVAL, seeds=3)
    t.ok(min(first(sash)) >= 104, f"into a Focus Sash the score is {first(sash)}, a knockout's")
    t.ok(max(first(sturdy)) <= 102, f"into Sturdy it is {first(sturdy)}, no knockout's")


@check("guide/substitute", "Guide: status moves are still aimed at a Substitute")
def substitute(t):
    r = t.fight(mew("substitute", "splash", level=100), foe("thunder wave", "splash"), [1, 2, 2, 2, 2, 2], trainer=True, ai_foe=True, ai=BASIC, seed=3)
    rows = [r.ai_scores(n)[0] for n in range(2, 7)]
    t.ok(rows and all(s == 100 for s in rows), f"Thunder Wave scores {rows} into the Substitute")


@check("guide/heal", "Guide: it heals when slower, almost never when faster")
def heal(t):
    hurt = foe("recover", "tackle", species="starmie", ability="natural cure", hp=40)
    faster = scores(t, mon("shuckle", ["splash"], level=50), hurt, seeds=8)
    slower = scores(t, mew("splash", level=100), hurt, seeds=8)
    t.ok(faster and max(first(faster)) <= 94, f"faster, Recover scores {first(faster)}")
    t.ok(slower and sum(row[0] >= 102 for row in slower) >= 5, f"slower, it scores {first(slower)}")


@check("guide/stay", "Guide: low HP alone never makes it switch")
def stay(t):
    def leaves(hp, move, seeds, turns):
        low = foe("quick attack", species="jolteon", ability="volt absorb", hp=hp, level=60)
        ghost = foe(move, species="gengar", ability="levitate", level=60)
        fights = [t.fight(wall("pound", level=70), [low, ghost], [1] * turns, trainer=True, ai_foe=True, ai=USUAL, seed=s) for s in range(1, seeds + 1)]
        t.ok(all(len(r.turns) == turns for r in fights), "both sides stand to the end")
        return sum(r.count("sent out GENGAR") for r in fights)
    n = leaves(45, "sludge bomb", 6, 2)
    t.ok(n == 0, f"a Jolteon at a quarter of its HP leaves in {n} of 6 fights")
    n = leaves(0, "focus blast", 8, 3)
    t.ok(2 <= n <= 8, f"for an immune teammate with a super-effective move, in {n} of 8")


@check("guide/replace", "Guide: after a faint, the best type with a super-effective move comes in")
def replace(t):
    lead = foe("splash", hp=1)
    strong = foe("body slam", species="snorlax", ability="immunity", level=70)
    grass = foe("vine whip", species="tangela", ability="chlorophyll", level=20)
    r = t.fight(user("quagsire", "damp", "earthquake", level=60), [lead, strong, grass], [1, 1], trainer=True, ai_foe=True, ai=USUAL)
    t.said(r, "sent out TANGELA")


@check("guide/ability", "Guide: an ability not shown yet is guessed")
def ability(t):
    quake = foe("earthquake", species="rampardos", ability="sheer force", level=20)
    rows = scores(t, user("bronzong", "heatproof", "splash", level=100), quake, ai=BASIC, seeds=16)
    t.ok(any(row[0] <= 90 for row in rows) and any(row[0] >= 98 for row in rows), f"Earthquake into Heatproof Bronzong scores {first(rows)} on turn 1")


@check("guide/thunder wave", "Guide: Thunder Wave can outscore a knockout on a type weak four times over")
def thunder_wave(t):
    pelipper = user("pelipper", "unburden", "splash", hp=1, level=60)
    rows = scores(t, pelipper, foe("thunder wave", "tackle", species="chansey"), seeds=8)
    t.ok(any(row[0] == 105 for row in rows) and all(row[1] == 104 for row in rows), f"Thunder Wave scores {first(rows)}, a knockout {rows[0][1]}")
