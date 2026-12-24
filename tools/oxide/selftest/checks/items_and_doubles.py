"""Checks 22, 29 to 33, 48, 62, 99 and 109: held items, forms and double battles."""
from checks.abilities import foe, halves, lines, user
from engine import mon
from harness import check, mew, wall


@check("22", "Mew's Berry works, and is back after the battle")
def items_restored(t):
    r = t.fight(mew("belly drum", "earthquake", item="sitrus berry", hp=170, level=100), foe("splash", level=5), [1, 2])
    t.said(r, "Sitrus Berry", 1)
    t.ok(r.state == 4, "the battle ends")


# Check 29, the Element 7 items, each beside a Pokemon holding nothing.

def held(number, title, species, item, attacker, low, high):
    halves(number, title, mon(species, ["splash"], level=100, item=item, ability="battle armor"), mon(species, ["splash"], level=100, ability="battle armor"), attacker, low, high)


held("29/eviolite", "Eviolite", "chansey", "eviolite", foe("karate chop", species="machamp", level=40), .6, .74)
held("29/assault vest", "Assault Vest", "mew", "assault vest", foe("ice beam", species="blissey", level=100), .6, .74)
lines("29/assault vest/status", "Assault Vest bars status moves", mew("swords dance", "tackle", item="assault vest"), wall(), [1, 2], ["Assault Vest prevent"], ["Attack sharply rose"])


def boosts(number, title, species, ability, move, item, low, high):
    @check(number, title)
    def run(t):
        t.ratio(t.average(mon(species, [move], ability=ability, item=item), wall(), turns=8), t.average(mon(species, [move], ability=ability), wall(), turns=8), low, high, f"{move} with it against without")


boosts("29/punching glove", "Punching Glove", "hitmonchan", "keen eye", "mach punch", "punching glove", 1.03, 1.18)
boosts("29/fairy feather", "Fairy Feather", "clefable", "magic guard", "moonblast", "fairy feather", 1.12, 1.28)
boosts("29/pixie plate", "Pixie Plate", "clefable", "magic guard", "moonblast", "pixie plate", 1.12, 1.28)


@check("29/punching glove/contact", "Punching Glove avoids Iron Barbs, but not for a kick")
def glove_contact(t):
    r = t.fight(user("hitmonchan", "keen eye", "mach punch", "close combat", item="punching glove"), mon("ferrothorn", ["splash"], ability="iron barbs", level=100), [1, 2])
    t.silent(r, "Iron Barbs", 1)
    t.said(r, "Iron Barbs", 2)


@check("29/ring target", "Ring Target")
def ring_target(t):
    quake = foe("earthquake", species="dugtrio", level=30)
    r = t.fight(mon("skarmory", ["splash"], level=100, item="ring target", ability="keen eye"), quake, [1])
    t.said(r, "super effective")
    r = t.fight(mon("skarmory", ["splash"], level=100, ability="keen eye"), quake, [1])
    t.said(r, "doesn't affect SKARMORY")


@check("29/safety goggles", "Safety Goggles")
def goggles(t):
    r = t.fight(mon("snorlax", ["sandstorm", "splash"], item="safety goggles", ability="thick fat"), foe("spore", species="parasect"), [1, 2])
    t.said(r, "protected by its Safety Goggles")
    t.silent(r, "SNORLAX is buffeted")


@check("29/covert cloak", "Covert Cloak")
def cloak(t):
    for item, paralysed in (("covert cloak", False), (0, True)):
        r = t.fight(mon("snorlax", ["splash"], item=item, ability="thick fat", level=80), foe("nuzzle", species="jolteon"), [1])
        t.ok(bool(r.turns[-1].mons[0]["status"] & 0x40) == paralysed, f"paralysed is {paralysed} holding {item or 'nothing'}")


@check("29/clear amulet", "Clear Amulet")
def amulet(t):
    r = t.fight([mew("splash", "swords dance"), mew("splash", item="clear amulet")], foe("sticky web", "growl", level=30), [1, ("switch", 1), 1], [1, 2])
    t.said(r, "caught in a sticky web")
    t.said(r, "Clear Amulet prevents stat loss!", 2)
    t.ok((r.stage(0, "spe"), r.stage(0, "atk")) == (0, 0), "no stat falls")


@check("29/ability shield", "Ability Shield")
def ability_shield(t):
    driller = foe("earthquake", "worry seed", ability="mold breaker", level=40)
    r = t.fight(mon("bronzong", ["splash"], item="ability shield", ability="levitate"), driller, [1, 1], [1, 2])
    t.said(r, "has Mold Breaker!")
    t.said(r, "BRONZONG makes Ground moves miss by using Levitate!", 1)
    t.said(r, "But it failed", 2)
    r = t.fight(mon("bronzong", ["splash"], ability="levitate"), driller, [1, 1], [1, 2])
    t.said(r, "super effective", 1)
    t.said(r, "acquired Insomnia", 2)


def reacts(number, title, species, item, attacker, line, stat=None):
    """An item used up by a hit, on the first turn alone."""
    @check(number, title)
    def run(t):
        r = t.fight(mon(species, ["splash"], item=item, level=80, ability="battle armor"), attacker, [1, 1])
        t.said(r, line, 1)
        t.silent(r, line, 2)
        if stat:
            t.ok(r.stage(0, *stat[:1]) == stat[1], f"{stat[0]} at {stat[1]}")
        t.ok(r.turns[-1].mons[0]["item"] == 0, "and the item is gone")


reacts("29/absorb bulb", "Absorb Bulb", "chansey", "absorb bulb", foe("water gun", species="psyduck"), "Absorb Bulb raised CHANSEY's Sp. Atk!", ("spa", 1))
reacts("29/cell battery", "Cell Battery", "chansey", "cell battery", foe("thunder shock", species="pikachu"), "Cell Battery raised CHANSEY's Attack!", ("atk", 1))
reacts("29/weakness policy", "Weakness Policy", "snorlax", "weakness policy", foe("karate chop", species="machamp"), "Weakness Policy sharply raised SNORLAX's Attack!", ("spa", 2))
reacts("29/roseli berry", "Roseli Berry", "dragonite", "roseli berry", foe("moonblast", species="clefable"), "Roseli Berry weakened Moonblast's power!")
lines("29/rocky helmet", "Rocky Helmet", mon("skarmory", ["splash"], item="rocky helmet", ability="keen eye"), foe("tackle", species="rattata"), [1], ["RATTATA is hurt by SKARMORY's Rocky Helmet!"])
lines("29/mirror herb", "Mirror Herb", mew("splash", item="mirror herb"), foe("swords dance"), [1], ["MEW's Mirror Herb copied its foe's stat changes!"])
lines("29/eject button", "Eject Button", [mon("chansey", ["splash"], item="eject button"), mew("splash")], foe("tackle", species="rattata"), [1], ["CHANSEY is switched out with the Eject Button!", "Go! MEW!"])
lines("29/red card", "Red Card does nothing in a wild battle", mon("chansey", ["splash"], item="red card"), foe("tackle", species="rattata"), [1, 1], (), ["Red Card", "dragged out"])
lines("29/contrary", "Contrary turns the Weakness Policy round", mon("snorlax", ["splash"], item="weakness policy", ability="contrary", level=80), foe("karate chop", species="machamp"), [1], ["SNORLAX's Attack harshly fell!"])


@check("29/air balloon", "Air Balloon")
def air_balloon(t):
    r = t.fight(mon("snorlax", ["splash"], item="air balloon", level=100, ability="thick fat"), foe("earthquake", "scratch", species="dugtrio"), [1, 1, 1], [1, 2, 1])
    t.said(r, "floats in the air with its Air Balloon!")
    t.said(r, "doesn't affect SNORLAX", 1)
    t.said(r, "Air Balloon popped!", 2)
    t.ok(r.lost(0, 3), "Earthquake hits after that")


@check("29/binding band", "Binding Band")
def binding_band(t):
    for item, low, high in (("binding band", .16, .175), (0, .12, .13)):
        r = t.fight(mew("wrap", "splash", item=item, ability="no guard"), wall(), [1, 2])
        t.ratio(r.lost(1, 2), r.turns[0].mons[1]["max_hp"], low, high, f"HP a turn holding {item or 'nothing'}")


@check("29/loaded dice", "Loaded Dice")
def loaded_dice(t):
    r = t.fight(mew("bullet seed", item="loaded dice"), wall(), [1] * 5)
    counts = [len(r.hits(1, n, "Bullet Seed")) for n in range(1, 6)]
    t.ok(all(c in (4, 5) for c in counts), f"hits {counts}")


# Check 30, a foe's own items.

@check("30", "A foe's Red Card, Eject Button, Air Balloon, Rocky Helmet and Weakness Policy")
def foes_items(t):
    team, bench = [mew("tackle", level=30), mon("shuckle", ["splash"])], mon("snorlax", ["splash"], level=60)
    r = t.fight(team, [wall(item="red card"), bench], [1], trainer=True)
    t.said(r, "SHUCKLE was dragged out!")
    r = t.fight(team, [wall(item="eject button"), bench], [1], trainer=True)
    t.said(r, "switched out with the Eject Button!")
    t.said(r, "sent out SNORLAX")
    r = t.fight(mew("earthquake", "tackle", level=30), [wall(item="air balloon"), bench], [1, 2, 1], trainer=True)
    t.said(r, "doesn't affect", 1)
    t.said(r, "popped", 2)
    t.ok(r.lost(1, 3), "Earthquake hits once it has popped")
    r = t.fight(mew("tackle"), [wall(item="rocky helmet"), bench], [1], trainer=True)
    t.said(r, "MEW is hurt by the foe's BLISSEY's Rocky Helmet!")
    r = t.fight(mew("brick break", level=30), [wall(item="weakness policy"), bench], [1], trainer=True)
    t.said(r, "Weakness Policy sharply raised")


def double(t, left, right, foe1, foe2, script, ally_script, foe_script=None, foe2_script=None, **kw):
    n = len(script)
    return t.fight([left, right], [foe1, foe2], script, foe_script or [1] * n, doubles=True, trainer=True, ally_script=ally_script, foe2_script=foe2_script or [1] * n, **kw)


@check("30/doubles", "Ability Shield and Covert Cloak in a double battle")
def shield_doubles(t):
    r = double(t, mew("nuzzle"), mew("splash"), wall(item="covert cloak"), wall(), [(1, 1), (1, 3)], [1, 1])
    t.ok(not r.turns[-1].mons[1]["status"] and r.turns[-1].mons[3]["status"] & 0x40, "Nuzzle paralyses only the one without a cloak")
    r = double(t, mew("worry seed"), mew("splash"), wall(item="ability shield"), wall(), [(1, 1), (1, 3)], [1, 1])
    t.said(r, "But it failed", 1)
    t.said(r, "acquired Insomnia", 2)


@check("33", "Meloetta's forms")
def meloetta(t):
    r = t.fight([mon("meloetta", ["relic song", "splash"], ability="serene grace"), mew("splash")], wall(), [1, 1, 1, ("switch", 1), ("switch", 0)])
    forms = [r.turns[n].mons[0]["form"] for n in (0, 1, 2, 4)]
    t.ok(forms == [1, 0, 1, 0], f"form after each song and after switching back: {forms}")
    t.said(r, "transformed!", 1)


@check("47", "Judgment with the Pixie Plate")
def judgment(t):
    dragon = mon("dragonite", ["splash"], level=100, ability="battle armor")
    r = t.fight(mon("arceus", ["judgment"], item="pixie plate"), dragon, [1])
    t.said(r, "super effective")
    r = t.fight(mon("arceus", ["judgment"]), dragon, [1])
    t.silent(r, "effective")


@check("48", "Petal Dance hits both foes")
def petal_dance_doubles(t):
    r = double(t, mew("petal dance"), mew("splash"), wall(), wall(), [1], [1])
    t.ok(r.lost(1, 1) and r.lost(3, 1), "both lose HP")


@check("62", "The Kaizo move data in normal play")
def kaizo_play(t):
    r = double(t, mew("cotton spore", "bulk up", "screech", ability="no guard"), mew("splash"), wall(ability="serene grace"), wall(ability="serene grace"), [1], [1])
    t.ok(r.stage(1, "spe") < 0 and r.stage(3, "spe") < 0, "Cotton Spore slows both foes")
    t.ok(tuple(r.turns[0].mons[0]["pp"][1:3]) == (3, 5), f"Bulk Up and Screech PP: {r.turns[0].mons[0]['pp'][1:3]}")
    def crits(move):
        return sum(t.fight(mew(move, "splash"), wall(ability="serene grace"), [1] * 12, seed=s).count("critical hit") for s in range(1, 5))
    for keen, plain in (("drill peck", "peck"), ("dragon claw", "scratch")):
        a, b = crits(keen), crits(plain)
        t.ok(a > b, f"{keen} {a} critical hits in 48, {plain} {b}")


@check("99", "Pastel Veil cures a partner, Unnerve stops a resist Berry")
def pastel_veil(t):
    r = t.fight([mew("splash", level=60), mew("splash", level=60, status=8), mon("galarian rapidash", ["splash"], ability="pastel veil")], [wall(), wall()], [("switch", 2)], [1],
                doubles=True, trainer=True, ally_script=[1], foe2_script=[1])
    t.said(r, "was cured of its poisoning!")
    for ability, eaten in (("unnerve", False), ("swarm", True)):
        r = t.fight(mon("scizor", ["splash"], item="occa berry", level=100, ability="swarm"), foe("ember", species="galvantula", ability=ability), [1])
        t.ok(r.said("Occa Berry") == eaten, f"the Occa Berry is {'eaten' if eaten else 'kept'} against {ability}")


@check("109", "Flame Burst, Teatime and Core Enforcer in a double battle")
def doubles_moves(t):
    r = double(t, mew("flame burst"), mew("splash"), wall(), wall(), [(1, 1)], [1])
    t.said(r, "The bursting flame hit")
    t.ratio(r.lost(3, 1), r.turns[0].mons[3]["max_hp"], .055, .07, "the partner's loss, a sixteenth")
    r = double(t, mew("teatime", item="liechi berry"), mew("splash", item="liechi berry"), wall(item="liechi berry"), wall(item="liechi berry"), [1], [1])
    t.ok([r.stage(b, "atk") for b in range(4)] == [1] * 4, "Teatime feeds all four")
    r = double(t, mew("core enforcer", level=100), mew("splash"), wall(ability="pressure", level=60), wall(ability="pressure", level=60), [1], [1])
    t.silent(r, "ability was suppressed")


def hazards(t, entering, item, hazard_moves=("stealth rock", "spikes", "toxic spikes", "sticky web"), **kw):
    """Lays every hazard on the foe's side, then its lead faints and `entering` comes in."""
    n = len(hazard_moves)
    lead = mon("blissey", ["splash", "memento"], level=100, ability="battle armor")
    foe = [lead, mon(*entering, level=100, **({"item": item} if item else {}), **kw)]
    return t.fight(mew(*hazard_moves, level=60), foe, [*range(1, n + 1), 1, 1], foe_script=[1] * n + [2, 1], trainer=True)


@check("boots", "Heavy-Duty Boots keep every entry hazard off the holder")
def heavy_duty_boots(t):
    HURT = ("Pointed stones dug into", "is hurt by the spikes!", "caught in a sticky web", "was badly poisoned", "was poisoned")
    grounded, bee, poison = ("snorlax", ["splash"]), ("vespiquen", ["splash"]), ("arbok", ["splash"])

    r = hazards(t, grounded, None, ability="thick fat")
    for text in HURT[:3] + ("poisoned",):
        t.said(r, text)
    r = hazards(t, grounded, "heavy duty boots", ability="thick fat")
    t.said(r, "sent out SNORLAX")
    for text in HURT:
        t.silent(r, text)

    # Stealth Rock takes half of Vespiquen's HP without them, and nothing with them.
    r = hazards(t, bee, None, ability="tinted lens")
    t.said(r, HURT[0])
    r = hazards(t, bee, "heavy duty boots", ability="tinted lens")
    t.said(r, "sent out VESPIQUEN")
    for text in HURT:
        t.silent(r, text)

    # A Poison type on the ground still soaks up the Toxic Spikes.
    r = hazards(t, poison, "heavy duty boots", ability="intimidate")
    t.said(r, "The poison spikes disappeared")
    for text in HURT:
        t.silent(r, text)

    # Magic Guard skips the damage but not the web; the boots stop that too.
    r = hazards(t, ("clefable", ["splash"]), None, ability="magic guard")
    t.said(r, HURT[2])
    r = hazards(t, ("clefable", ["splash"]), "heavy duty boots", ability="magic guard")
    t.silent(r, HURT[2])

    # Embargo and Klutz switch the item off, as they do any other.
    r = hazards(t, grounded, "heavy duty boots", ability="klutz")
    for text in HURT[:3]:
        t.said(r, text)

    # The player's side, on an ordinary switch.
    foe = mew("stealth rock", "spikes", "toxic spikes", "sticky web", level=60)
    for item in (None, "heavy duty boots"):
        r = t.fight([wall("splash"), mon("snorlax", ["splash"], level=100, ability="thick fat", **({"item": item} if item else {}))], foe,
                    [1, 1, 1, 1, ("switch", 1), 1], foe_script=[1, 2, 3, 4, 1, 1], trainer=True)
        for text in HURT[:3]:
            (t.silent if item else t.said)(r, text)
