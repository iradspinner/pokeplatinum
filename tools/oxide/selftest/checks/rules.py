"""Checks 11 to 28 and 34 to 47: the Modern rules menu and the reworked moves (docs/oxide/test-kit.md)."""
from checks.abilities import RATTATA, foe, lines, user
from engine import mon
from harness import check, mew, wall


# Check 11, the Modern rules menu.

@check("11/sturdy", "Sturdy as a Focus Sash")
def sturdy(t):
    r = t.fight(user("geodude", "sturdy", "splash"), foe("surf", species="vaporeon"), [1, 1])
    t.said(r, "GEODUDE endured the hit!", 1)
    t.ok(r.turns[0].mons[0]["hp"] == 1, "left at 1 HP")
    t.said(r, "GEODUDE fainted")


for ability, species, move, attacker in (("lightning rod", "raichu", "thunderbolt", "jolteon"), ("storm drain", "gastrodon", "surf", "vaporeon")):
    lines(f"11/{ability}", ability.title(), user(species, ability, "splash"), foe(move, species=attacker), [1] * 7,
          [f"{'Lightningrod' if species == 'raichu' else 'Storm Drain'} raised its Sp. Atk!", "useless!"])

for ability in ("inner focus", "own tempo", "oblivious", "scrappy"):
    lines(f"11/intimidate/{ability}", f"{ability.title()} blocks Intimidate", user("staraptor", "intimidate", "splash"), foe("splash", species="lucario", ability=ability), [1],
          [f"{ability.title()} suppressed STARAPTOR's Intimidate!"], ["Attack fell"])

lines("11/oblivious taunt", "Oblivious and Taunt", user("weavile", "pressure", "taunt"), foe("growl", species="slowbro", ability="oblivious"), [1, 1],
      ["Oblivious made Taunt ineffective!", "SLOWBRO used Growl"])


def sharp_eyes(ability, species):
    @check(f"11/{ability}", f"{ability.title()} ignores evasion and accuracy drops")
    def run(t):
        r = t.fight(user(species, ability, "tackle", "splash"), wall("double team", "sand attack"), [2, 2, 2, 1, 1, 1, 1, 1, 1], [1, 1, 1, 2])
        t.said(r, "prevents accuracy loss!")
        t.ok(all(r.hit(1, n, "Tackle") for n in range(4, 10)), "never misses past three Double Teams")


sharp_eyes("illuminate", "starmie")
sharp_eyes("keen eye", "staraptor")


@check("11/synchronize", "Synchronize passes on bad poison")
def synchronize(t):
    r = t.fight(user("espeon", "synchronize", "splash"), wall("toxic", "splash", ability="serene grace"), [1] * 4, [1, 1, 1, 2])
    t.said(r, "Synchronize poisoned the wild BLISSEY!")
    t.ok(r.turns[-1].mons[1]["status"] & 0x80, "Blissey is badly poisoned")


@check("11/leaf guard", "Leaf Guard and Rest")
def leaf_guard(t):
    r = t.fight(user("leafeon", "leaf guard", "sunny day", "rest", hp=60), foe("splash"), [1, 2])
    t.said(r, "stayed awake because of its Leaf Guard!", 2)
    r = t.fight(user("leafeon", "leaf guard", "sunny day", "rest", hp=60), foe("splash"), [2])
    t.said(r, "went to sleep!", 1)


@check("11/stench", "Stench, about one in ten")
def stench(t):
    r = [t.fight(user("skuntank", "stench", "scratch", level=60), mon("snorlax", ["splash"], level=100, ability="battle armor"), [1] * 20, seed=s) for s in range(1, 6)]
    seen = sum(x.count("flinched!") for x in r)
    t.ok(2 <= seen <= 22, f"{seen} flinches in 100 hits")


lines("11/soak", "Water Absorb takes Soak", user("lapras", "shell armor", "soak"), foe("splash", species="vaporeon", ability="water absorb"), [1], ["made Soak useless!"])
lines("11/magic guard", "Magic Guard can be fully paralysed", mon("clefable", ["splash"], ability="magic guard", status=0x40), foe("splash"), [1] * 16, ["is paralyzed! It can't move!"])
lines("11/liquid ooze", "Liquid Ooze and Dream Eater", user("gengar", "levitate", "dream eater"), mon("tentacruel", ["splash"], ability="liquid ooze", status=7, level=70), [1], ["sucked up the liquid ooze!"])


@check("11/simple", "Simple doubles stages")
def simple(t):
    r = t.fight(user("bibarel", "simple", "defense curl", "swords dance"), foe("splash", "growl"), [1, 2, 1], [1, 1, 2])
    t.said(r, "Defense sharply rose!", 1)
    t.said(r, "rose drastically!", 2)
    t.said(r, "Attack harshly fell!", 3)


@check("11/powder", "Grass types and powder")
def powder(t):
    r = t.fight(user("venusaur", "overgrow", "splash", "body slam", level=60), foe("spore", "stun spore", species="parasect", ability="effect spore", level=100), [1, 1] + [2] * 6, [1, 2, 1, 2])
    t.said(r, "doesn't affect VENUSAUR", 1)
    t.ok(r.said("doesn't affect VENUSAUR", 2) or r.said("missed", 2), "Stun Spore does nothing")
    t.ok(not any(turn.mons[0]["status"] for turn in r.turns), "Venusaur never takes a status")


@check("11/electric", "Electric types and paralysis")
def electric(t):
    r = t.fight(user("luxray", "rivalry", "splash"), foe("glare", "thunder wave", species="arbok"), [1, 1], [1, 2])
    t.said(r, "doesn't affect LUXRAY", 1)
    t.said(r, "doesn't affect LUXRAY", 2)


@check("11/ghosts", "Ghosts cannot be trapped")
def ghosts(t):
    r = t.fight([user("mismagius", "levitate", "splash"), mew("splash")], foe("mean look", "fire spin", species="umbreon"), [1, 1, 1, ("switch", 1)], [1, 2, 2, 2])
    t.said(r, "doesn't affect MISMAGIUS", 1)
    t.said(r, "Go! MEW!")


@check("11/critical hits", "Critical hit stages, and 1.5 times the damage")
def critical_hits(t):
    foe_ = mon("snorlax", ["splash"], level=100, ability="own tempo")
    r = t.fight(mew("focus energy", "slash", "recover"), foe_, [1] + [2] * 6)
    t.ok(r.count("critical hit") == 6, "every Slash after Focus Energy")
    crits = [r.hit(1, n, "Slash") for n in range(2, 8)]
    plain = t.average(mew("slash"), mon("snorlax", ["splash"], level=100, ability="battle armor"))
    t.ratio(sum(crits) / 6, plain, 1.35, 1.65, "a critical Slash")


@check("11/defog", "Defog clears both sides' hazards and the target's screens alone")
def defog(t):
    r = t.fight(mew("stealth rock", "reflect", "defog"), foe("spikes", "toxic spikes", "tackle", species="skarmory", level=40), [1, 2, 3, 3], [1, 2, 3])
    for name in ("Stealth Rock", "Spikes", "Toxic Spikes"):
        t.said(r, f"blew away {name}", 3)
    t.silent(r, "Reflect wore off", 3)


@check("11/rapid spin", "Rapid Spin's Speed rise and clearing")
def rapid_spin(t):
    r = t.fight(user("starmie", "natural cure", "splash", "rapid spin"), foe("spikes", species="skarmory"), [1, 2, 2], [1])
    t.said(r, "blew away Spikes", 2)
    t.said(r, "Speed rose!", 2)


@check("12", "Fury Cutter, Triple Kick, Roar and Whirlwind")
def native_moves(t):
    r = t.fight(mew("fury cutter"), wall(), [1, 1])
    h = r.hits(1, 1, "Fury Cutter")
    t.said(r, "Hit 3 time(s)!", 1)
    t.ok(len(h) == 3 and h[0] < h[1] < h[2], f"three rising hits: {h}")
    three = next((x for x in (t.fight(mew("triple kick"), wall(), [1], seed=s).hits(1, 1, "Triple Kick") for s in range(1, 8)) if len(x) == 3), [0, 0, 0])
    t.ok(three[0] < three[1] < three[2], f"Triple Kick rises: {three}")
    for name in ("roar", "whirlwind"):
        r = t.fight(mew("splash", name, level=100), foe("double team", level=20), [1, 1, 1, 1, 1, 1, 2])
        t.ok(r.state == 4, f"{name.title()} lands past six Double Teams")


# Checks 13 to 17, types and hail.

@check("13", "Fairy in the battle engine (its screens still need a look)")
def fairy(t):
    for species in ("clefairy", "ralts"):
        r = t.fight(mew("dragon claw", "sludge bomb", "iron head", ability="no guard"), foe("splash", species=species, level=100, ability="battle armor"), [1, 2, 3])
        t.said(r, "doesn't affect", 1)
        t.said(r, "super effective", 2)
        t.said(r, "super effective", 3)


@check("14", "Ghost and Dark hit Steel at neutral")
def steel(t):
    r = t.fight(mew("crunch", "darkest lariat", "shadow ball"), foe("splash", species="skarmory", level=100, ability="battle armor"), [1, 2, 3])
    t.silent(r, "effective")


@check("15", "Water is not very effective on Ice")
def water_on_ice(t):
    for species, line in (("snorunt", "not very effective"), ("glaceon", "not very effective"), ("mamoswine", None)):
        r = t.fight(mew("water pulse"), foe("splash", species=species, level=100, ability="battle armor"), [1])
        t.said(r, line) if line else t.silent(r, "effective")
    lapras = mon("lapras", ["splash"], level=100, ability="battle armor")
    r = t.fight(mew("water pulse", "swift", "soak"), lapras, [1, 1, 3, 1, 1])
    t.ratio(r.hit(1, 1, "Water Pulse") + r.hit(1, 2, "Water Pulse"), r.hit(1, 4, "Water Pulse") + r.hit(1, 5, "Water Pulse"), .42, .6, "a quarter into Lapras against a half once it is pure Water")


@check("16", "Hail does no damage and Ice Body still heals")
def hail(t):
    r = t.fight(mew("hail", "splash"), mon("walrein", ["splash"], ability="ice body", hp=50), [1, 2, 2, 2, 2])
    t.said(r, "It started to snow!", 1)
    t.said(r, "Snow continues to fall.", 2)
    t.said(r, "The snow stopped.", 5)
    t.ok(not any(r.lost(0, n) + r.lost(1, n) for n in range(1, 6)), "no one loses HP")
    t.ok(r.healed(1, 2), "Ice Body heals")
    r = t.fight(mew("splash"), foe("splash", species="abomasnow", ability="snow warning"), [1])
    t.said(r, "whipped up a snowstorm!")


@check("17", "Ice types take two thirds from physical hits in hail")
def hail_defense(t):
    for move, low, high in (("tackle", .6, .74), ("swift", .9, 1.1)):
        r = t.fight(mon("glaceon", ["hail", "splash"], level=100, ability="battle armor"), foe("splash", move, species="snorlax", level=80), [1, 2, 2, 2, 2, 2, 2, 2, 2, 2], [1] + [2] * 9)
        name = move.title()
        snow, clear = [r.hit(0, n, name) for n in range(2, 6)], [r.hit(0, n, name) for n in range(6, 11)]
        snow, clear = [h for h in snow if h], [h for h in clear if h]
        t.ratio(sum(snow) / len(snow), sum(clear) / len(clear), low, high, f"{name} in snow against clear")


@check("20", "Protect in a row")
def protect_in_a_row(t):
    for name in ("king's shield", "spiky shield"):
        first = second = third = 0
        for s in range(1, 11):
            r = t.fight(mew(name, level=100), foe("tackle", level=20), [1, 1, 1], seed=s)
            first += r.said("But it failed", 1)
            second += r.said("But it failed", 2)
            third += r.said("But it failed", 3)
        t.ok(first == 0 and 2 <= second <= 9, f"{name}: fails {first}, {second} and {third} times in 10 on its three turns")


@check("23", "The Kaizo move data")
def kaizo_moves(t):
    r = t.fight(mew("extreme speed", "minimize", level=80), wall("fake out", ability="own tempo"), [1, 1, 2])
    t.ok(r.before("BLISSEY used Fake Out", "MEW used", 2), "Fake Out goes before Extreme Speed")
    t.said(r, "But it failed", 2)
    t.said(r, "evasiveness sharply rose!", 3)
    t.ok(r.turns[0].mons[0]["pp"][1] == 3, f"Minimize has {r.turns[0].mons[0]['pp'][1]} PP")


@check("24", "Infiltrator through Substitute and Safeguard")
def infiltrator(t):
    bat = user("crobat", "infiltrator", "cross poison", "screech", "confuse ray", "toxic")
    r = t.fight(bat, mon("snorlax", ["substitute", "splash"], level=100, ability="own tempo"), [1, 2, 1, 4], [1, 2])
    t.silent(r, "substitute took", 3)
    t.ok(r.hit(1, 3, "Cross Poison"), "Cross Poison takes Snorlax's own HP")
    t.ok(r.stage(1, "def", 2) == -2, "Screech lowers its Defense")
    r = t.fight(bat, mon("snorlax", ["substitute", "splash"], level=100, ability="guts"), [2, 3], [1, 2])
    t.said(r, "became confused", 2)
    r = t.fight(bat, foe("safeguard", "splash"), [2, 4, 3], [1, 2])
    t.said(r, "badly poisoned", 2)
    t.said(r, "became confused", 3)


@check("26", "Infiltrator with Mimic and Psycho Shift")
def infiltrator_mimic(t):
    r = t.fight(user("crobat", "infiltrator", "splash", "psycho shift", "mimic", status=0x10), mon("snorlax", ["substitute", "splash"], level=100, ability="own tempo"), [1, 2, 3], [1, 2])
    t.said(r, "SNORLAX was burned", 2)
    r = t.fight(user("crobat", "infiltrator", "splash", "mimic"), mon("snorlax", ["substitute"], level=100, ability="own tempo"), [1, 2])
    t.said(r, "Substitute", 2)
    t.said(r, "learned", 2)


# Check 34, the move reworks, sets 71 to 84.

def recoils(number, moves, low, high):
    @check(number, ", ".join(m.title() for m in moves) + ": recoil, no lost turn")
    def run(t):
        for name in moves:
            r = t.fight(mew(name, ability="no guard", level=60), wall(), [1, 1])
            t.ratio(r.lost(0, 1), r.hit(1, 1, name), low, high, f"{name}'s recoil")
            t.ok(r.lost(1, 2), f"{name} again the next turn")


recoils("34/71", ("hyper beam", "giga impact", "rock wrecker", "roar of time"), .45, .55)
recoils("34/72", ("blast burn", "frenzy plant"), .3, .36)
recoils("34/72/cannon", ("hydro cannon",), .45, .55)
recoils("34/73", ("sky attack",), .3, .36)
recoils("34/79", ("thrash",), .3, .36)
recoils("34/79/outrage", ("outrage",), .45, .55)
recoils("34/80", ("raging fury",), .3, .36)


@check("34/74", "Dig and Dive strike at once")
def dig(t):
    for name in ("dig", "dive"):
        r = t.fight(mew(name), wall("tackle"), [1])
        t.ok(r.lost(1, 1) and r.lost(0, 1), f"{name} hits and is hit the same turn")


@check("34/75", "Two to five hits, and always five with Skill Link")
def multi_hits(t):
    for name in ("fury attack", "fury swipes", "spike cannon", "water shuriken"):
        counts = []
        for seed in (1, 2, 3):
            r = t.fight(mew(name, ability="no guard"), wall(), [1] * 6, seed=seed)
            counts += [len(r.hits(1, n, name)) for n in range(1, 7)]
        t.ok(all(2 <= c <= 5 for c in counts) and len(set(counts)) > 1, f"{name}: {counts}")
    for name in ("icicle spear", "rock blast", "spike cannon", "pin missile"):
        r = t.fight(mon("cloyster", [name], ability="skill link"), wall(), [1, 1])
        got = [r.count("Hit 5 time(s)!", n) or r.said("missed", n) for n in (1, 2)]
        t.ok(all(got), f"{name}: five with Skill Link")


@check("34/78", "Spite has 5 PP and drains")
def spite(t):
    r = t.fight(mew("splash", "spite"), foe("splash"), [1, 2])
    t.ok(r.turns[0].mons[0]["pp"][1] == 5, "5 PP")
    t.said(r, "It reduced the PP of")


@check("34/79/lock", "Petal Dance and Uproar strike once")
def petal_dance(t):
    r = t.fight(mew("petal dance", "uproar", "splash"), wall(ability="own tempo"), [1, 3, 2, 3])
    t.ok(r.lost(1, 1) and not r.lost(1, 2) and r.lost(1, 3) and not r.lost(1, 4), "no lock")
    t.silent(r, "MEW became confused")
    t.silent(r, "uproar!", 4)


@check("34/81", "Upper Hand")
def upper_hand(t):
    r = t.fight(mew("upper hand", ability="no guard"), foe("quick attack", "tackle", species="rattata", level=90, ability="run away"), [1, 1], [1, 2])
    t.said(r, "RATTATA flinched!", 1)
    t.said(r, "But it failed", 2)


@check("34/82", "Shell Trap")
def shell_trap(t):
    r = t.fight(mew("shell trap"), wall("tackle", "swift", level=50), [1, 1], [1, 2])
    t.ok(r.lost(1, 1), "strikes after a Tackle")
    t.said(r, "But it failed", 2)


@check("34/83", "Burning Jealousy")
def burning_jealousy(t):
    r = t.fight(mew("burning jealousy", level=40), foe("splash", "swords dance", species="ninjask", level=70), [1, 1], [1, 2])
    t.silent(r, "was burned", 1)
    t.said(r, "NINJASK was burned!", 2)


@check("34/84", "Bone Rush never misses")
def bone_rush(t):
    r = t.fight(mew("bone rush"), wall(), [1] * 9)
    t.ok(all(r.hits(1, n, "Bone Rush") for n in range(1, 10)), "nine of nine land")


@check("35", "Eerie Spell's drain")
def eerie_spell(t):
    r = t.fight(mew("eerie spell", level=60), wall("soft-boiled"), [1, 1, 1, 1])
    t.ok([r.count("by 3!", n) for n in (1, 2, 3)] == [1, 1, 0], "3, then 3")
    t.said(r, "by 1!", 3)
    t.said(r, "Struggle", 4)
    t.silent(r, "It reduced the PP", 4)


def shields(number, name, line, holder=None, attacker=None, *, stage=None):
    """A protecting move that answers contact and lets status moves through."""
    @check(number, f"{name.title()} answers contact and lets status moves through")
    def run(t):
        r = t.fight(holder or mew(name, "splash"), attacker or RATTATA, [1, 2, 1, 2], [1, 2, 4, 2])
        t.said(r, "protected itself!", 1)
        t.ok(r.before("protected itself!", line, 1), f'then "{line}"')
        if attacker is None:
            t.said(r, "Defense fell", 3)
        if stage:
            t.ok(r.stage(1, *stage[:1]) == stage[1], f"{stage[0]} at {stage[1]}")
    return run


shields("36", "burning bulwark", "RATTATA was burned!")
shields("39", "silk trap", "RATTATA's Speed fell!", stage=("spe", -1))
shields("40", "obstruct", "RATTATA's Defense harshly fell!", stage=("def", -2))
shields("41", "baneful bunker", "SKARMORY was poisoned!", user("salazzle", "corrosion", "baneful bunker", "splash"), foe("steel wing", "splash", species="skarmory"))
shields("42", "king's shield", "RATTATA's Attack fell!", stage=("atk", -1))


@check("36/swift", "Burning Bulwark burns once and never for a Swift")
def bulwark_swift(t):
    r = t.fight(mew("burning bulwark", "splash"), RATTATA, [1], [2])
    t.said(r, "protected itself!")
    t.silent(r, "was burned")


@check("37", "Dragon Tail drags after the hit is answered")
def dragon_tail_answered(t):
    bird = mon("skarmory", ["splash"], ability="rough skin", item="rocky helmet")
    for name in ("Dragon Tail", "Circle Throw"):
        r = t.fight(bird, foe(name.lower(), level=60, ability="no guard"), [1])
        t.said(r, "SKARMORY's Rough Skin hurt the wild CHANSEY!")
        t.said(r, "hurt by SKARMORY's Rocky Helmet!")
        t.ok(r.state == 4, f"then {name} ends the wild battle")
    r = t.fight(mew("dragon tail", level=80, ability="no guard"), [mon("skarmory", ["splash"], ability="rough skin", item="rocky helmet"), mon("shuckle", ["splash"])], [1], trainer=True)
    t.ok(r.before("Rough Skin hurt", "SHUCKLE was dragged out!"), "Rough Skin first in a trainer battle")
    t.ok(r.before("Rocky Helmet", "SHUCKLE was dragged out!"), "and the helmet")


@check("38", "Pickpocket does not steal before a drag")
def pickpocket_drag(t):
    foes = [mon("wobbuffet", ["splash"], ability="pickpocket"), mon("shuckle", ["splash"])]
    r = t.fight(mew("dragon tail", item="leftovers", level=60, ability="no guard"), foes, [1], trainer=True)
    t.said(r, "dragged out")
    t.silent(r, "stole")
    r = t.fight(mew("tackle", item="leftovers", level=60), foes, [1], trainer=True)
    t.said(r, "WOBBUFFET stole MEW's Leftovers!")
