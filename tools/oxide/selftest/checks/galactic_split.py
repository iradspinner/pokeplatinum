"""The last Galactic split's boss teams (docs/oxide/galactic-split-plan.md)."""
from harness import check, mew
from engine import DOUBLES, TRAINER, TRAINERS, mon

MARS, JUPITER = "TRAINER_COMMANDER_MARS_SPEAR_PILLAR", "TRAINER_COMMANDER_JUPITER_SPEAR_PILLAR"
TWO_TRAINERS = 8  # BATTLE_TYPE_2vs2: each foe brings a party of their own


@check("gas/slaking", "Slaking attacks every turn while his partner's gas stands, and loafs once it falls")
def gas_and_truant(t):
    slaking = mon("slaking", ["body slam"], ability="truant", level=30)
    weezing = mon("galarian weezing", ["splash"], ability="neutralizing gas", level=100)
    target = mon("steelix", ["splash"], level=100, ability="battle armor")
    r = t.fight([target, target], [slaking, weezing], [1] * 4, [1] * 4, doubles=True, trainer=True, ally_script=[1] * 4, foe2_script=[1] * 4)
    t.silent(r, "loafing around")
    t.ok(r.count("Slaking used Body Slam") == 4, f"Slaking attacks on all four turns: {r.count('Slaking used Body Slam')}")

    # With the gas knocked out on the first turn, Truant is back.
    frail = mon("galarian weezing", ["splash"], ability="neutralizing gas", level=1)
    r = t.fight([mew("psychic", "splash", level=100), target], [slaking, frail], [(1, 3), 2, 2, 2, 2], [1] * 5, doubles=True, trainer=True,
                ally_script=[1] * 5, foe2_script=[1] * 5)
    t.said(r, "loafing around")
    t.ok(r.count("loafing around") == 2, f"he loafs every other turn after it: {r.count('loafing around')}")


@check("gas/teams", "Mars leads Slaking and Jupiter leads Weezing at Spear Pillar, each with their own party")
def spear_pillar(t):
    tank = mon("steelix", ["splash"], level=100, ability="battle armor")
    r = t.runner.play([tank], [], [1] * 5, battle_type=TRAINER | DOUBLES | TWO_TRAINERS | 64, ally=[tank],
                      ally_script=[1] * 5, trainers=(0, TRAINERS[MARS], TRAINERS["TRAINER_RIVAL_SPEAR_PILLAR_TURTWIG"], TRAINERS[JUPITER]))
    t.fights.append(r)
    t.said(r, "Slaking")
    t.said(r, "Weezing")
    t.silent(r, "loafing around")
    t.ok(not r.asserts and not r.timed_out, "the battle runs its five turns")


@check("stark/mars", "Mars at Stark Mountain opens with Persian's Fake Out")
def mars(t):
    r = t.fight(mon("milotic", ["splash"], level=100), [], [1] * 3, ai_foe=True, trainer="TRAINER_COMMANDER_MARS_STARK_MOUNTAIN")
    t.said(r, "Persian used Fake Out", 1)


@check("stark/jupiter", "Jupiter at Stark Mountain: Claydol sets up, and Hawlucha's White Herb doubles its Speed")
def jupiter(t):
    r = t.fight(mon("milotic", ["splash"], level=100), [], [1] * 4, ai_foe=True, trainer="TRAINER_COMMANDER_JUPITER_STARK_MOUNTAIN")
    t.ok(r.said("Claydol used Stealth Rock") or r.said("Claydol used Reflect"), "Claydol lays rocks or a screen")
    # Crobat is the faster until Close Combat's drops spend the White Herb.
    r = t.fight(mon("crobat", ["splash"], level=70),
                mon("hawlucha", ["close combat"], level=59, ability="unburden", item="white herb", nature="jolly"), [1] * 2)
    t.ok(r.before("Crobat used", "Hawlucha used", 1), "Crobat moves first on turn 1")
    t.ok(r.before("Hawlucha used", "Crobat used", 2), "Hawlucha moves first on turn 2, its herb spent")
