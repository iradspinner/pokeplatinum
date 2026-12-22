"""Check 7: the move sets the test kit hands out (docs/oxide/test-kit.md, "The move sets")."""
from engine import mon
from harness import check, mew, wall

SKARMORY = dict(ability="keen eye")


@check("7/23", "Dragon Tail drags, Parting Shot lowers and switches")
def dragon_tail(t):
    r = t.fight(mew("dragon tail", level=20), [wall(), mon("shuckle", ["splash"])], [1], trainer=True)
    t.said(r, "SHUCKLE was dragged out!")
    r = t.fight(mew("circle throw", level=100), wall(), [1, 1])
    t.ok(r.state == 4, "Circle Throw ends a wild battle")
    r = t.fight([mew("parting shot"), mon("shuckle", ["splash"])], wall(), [1])
    t.said(r, "Attack fell")
    t.said(r, "Sp. Atk fell")
    t.said(r, "Go! SHUCKLE!")


@check("7/24", "Laser Focus gives one critical hit, Lock-On never misses")
def laser_focus(t):
    foe = mon("shuckle", ["splash"])
    r = t.fight(mew("laser focus", "tackle", "lock-on", "zap cannon"), foe, [1, 2, 3, 4, 3, 4, 3, 4, 3, 4])
    t.said(r, "critical hit", 2)
    t.ok(all(r.hit(1, n, "Zap Cannon") for n in (4, 6, 8, 10)), "every Zap Cannon after a Lock-On lands")


@check("7/25", "Ingrain holds against Whirlwind once Aqua Ring is up")
def ingrain(t):
    r = t.fight(mew("ingrain", "aqua ring", "splash"), mon("lugia", ["splash", "whirlwind"], level=2), [1, 2, 3, 3], [1, 1, 2, 2])
    t.said(r, "anchored", 3)
    t.said(r, "anchored", 4)


@check("7/26", "Smack Down and Thousand Arrows ground a Flying type")
def smack_down(t):
    foe = mon("skarmory", ["splash"], level=100, **SKARMORY)
    r = t.fight(mew("smack down", "earthquake", "thousand arrows"), foe, [2, 1, 2])
    t.said(r, "doesn't affect", 1)
    t.said(r, "fell straight down", 2)
    t.ok(r.hit(1, 3, "Earthquake"), "Earthquake hits once it is grounded")
    r = t.fight(mew("smack down", "earthquake", "thousand arrows"), foe, [3, 2])
    t.ok(r.hit(1, 1, "Thousand Arrows"), "Thousand Arrows hits a Flying type")
    t.ok(r.hit(1, 2, "Earthquake"), "and grounds it")


@check("7/27", "Sticky Web: laid once, slows a switch-in, blown away by Defog")
def sticky_web(t):
    foes = [mon("shuckle", ["splash"]), mon("chansey", ["splash"])]
    r = t.fight(mew("sticky web", "splash", "defog"), foes, [1, 1, 2, 3, 2], [1, 1, ("switch", 1), 1, ("switch", 0)], trainer=True)
    t.said(r, "sticky web", 1)
    t.said(r, "But it failed", 2)
    t.said(r, "caught in a sticky web", 3)
    t.said(r, "Speed fell", 3)
    t.said(r, "blew away Sticky Web", 4)
    t.silent(r, "caught in", 5)


@check("7/28", "After You, and its failure when the target is already next")
def after_you(t):
    r = t.fight(mew("after you", "trick room", "tackle"), mon("shuckle", ["splash"]), [1, 2, 1])
    t.said(r, "took the kind offer", 1)
    t.said(r, "But it failed", 3)


@check("7/29", "Aurora Veil needs hail, halves damage and lasts five turns")
def aurora_veil(t):
    foe = mon("snorlax", ["body slam"], ability="own tempo")
    r = t.fight(mew("aurora veil", "hail", "splash", level=80, ability="battle armor"), foe, [1, 2, 1, 1, 3, 3, 3, 3])
    t.said(r, "But it failed", 1)
    t.said(r, "raised your team's Defense", 3)
    t.said(r, "But it failed", 4)
    t.said(r, "wore off", 7)
    t.ratio(sum(r.hit(0, n, "Body Slam") for n in (4, 5, 6)), sum(r.hit(0, n, "Body Slam") for n in (1, 2, 8)), .4, .6, "Body Slam behind the veil")


@check("7/30", "The four side guards")
def guards(t):
    for name, foe_move in (("wide guard", "bubble"), ("quick guard", "fake out"), ("mat block", "tackle"), ("crafty shield", "growl")):
        r = t.fight(mew(name, "splash"), mon("chansey", [foe_move, "tackle"]), [1])
        t.said(r, "protected your team")
        t.said(r, "protected MEW")
        t.ok(r.lost(0, 1) == 0, f"{name} stops {foe_move}")
    r = t.fight(mew("wide guard", "splash"), mon("chansey", ["tackle"]), [1])
    t.ok(r.lost(0, 1) > 0, "Wide Guard lets Tackle through")
    r = t.fight(mew("mat block", "splash"), mon("chansey", ["tackle"]), [2, 1])
    t.said(r, "But it failed", 2)


@check("7/31", "Belch needs a Berry eaten")
def belch(t):
    r = t.fight(mew("belch", "belly drum", "splash", item="sitrus berry", hp=170), wall(), [2, 1])
    t.ok(r.hit(1, 2, "Belch"), "Belch lands once the Berry is gone")
    r = t.fight(mew("belch", "splash", item="sitrus berry"), wall(), [1, 2])
    t.said(r, "can't possibly belch")


@check("7/32", "Electro Ball by Speed ratio")
def electro_ball(t):
    slow, even = wall(ivs=0), mon("mew", ["splash"], level=70, ability="battle armor")
    for foe, low, high, what in ((mon("shuckle", ["splash"], ability="battle armor"), 1.4, 1.9, "four times as fast, 150 against 90"),):
        t.ratio(t.average(mew("electro ball"), foe, 3), t.average(mew("thunderbolt"), foe, 3), low, high, what)
    t.ratio(t.average(mew("electro ball"), even, 3), t.average(mew("thunderbolt"), even, 3), .35, .75, "slower than the foe, 40 against 90")


@check("7/33", "Stored Power and Power Trip by stages")
def stored_power(t):
    # A foe weak to it, so that the damage is large enough to compare.
    foe = mon("hariyama", ["splash"], level=100, ability="battle armor")
    r = t.fight(mew("stored power", "power trip", "agility", "iron defense"), foe, [1, 1, 3, 1, 1, 4, 1, 1])
    plain = r.hit(1, 1, "Stored Power") + r.hit(1, 2, "Stored Power")
    t.ratio(r.hit(1, 4, "Stored Power") + r.hit(1, 5, "Stored Power"), plain, 2.5, 3.5, "Stored Power after two stages")
    t.ratio(r.hit(1, 7, "Stored Power") + r.hit(1, 8, "Stored Power"), plain, 4.2, 5.8, "Stored Power after four stages")


@check("7/34", "Retaliate doubles the turn after a teammate faints")
def retaliate(t):
    r = t.fight([mon("jirachi", ["memento"]), mew("retaliate")], wall(), [1, 1, 1])
    t.ratio(r.hit(1, 2, "Retaliate"), r.hit(1, 3, "Retaliate"), 1.6, 2.4, "first against second")


@check("7/35", "Echoed Voice grows, and a break resets it")
def echoed_voice(t):
    r = t.fight(mew("echoed voice", "splash"), wall(), [1, 1, 1, 1, 1, 2, 1])
    h = [r.hit(1, n, "Echoed Voice") for n in range(1, 8)]
    for n in range(1, 5):
        t.ratio(h[n], h[0], (n + 1) * .8, (n + 1) * 1.22, f"use {n + 1} against the first")
    t.ratio(h[6], h[0], .8, 1.22, "after a turn of Splash")


@check("7/36", "Stomping Tantrum and Temper Flare double after a failure")
def stomping_tantrum(t):
    r = t.fight(mew("stomping tantrum", "temper flare", "snore", "recover"), wall(), [3, 1, 1, 3, 2, 2])
    t.said(r, "But it failed", 1)
    t.ratio(r.hit(1, 2, "Stomping Tantrum"), r.hit(1, 3, "Stomping Tantrum"), 1.6, 2.4, "Stomping Tantrum")
    t.ratio(r.hit(1, 5, "Temper Flare"), r.hit(1, 6, "Temper Flare"), 1.6, 2.4, "Temper Flare")


@check("7/38", "Hard Press falls with the target's HP")
def hard_press(t):
    foe = wall()
    full = t.average(mew("hard press"), foe, 1)
    half = t.average(mew("hard press"), wall(hp=foe_hp(t, foe) // 2), 1)
    slam = t.average(mew("body slam"), foe, 3)
    t.ratio(full, slam, 1.02, 1.35, "at full HP, 100 against Body Slam's 85")
    t.ratio(half, full, .4, .62, "at half HP against full")


def foe_hp(t, foe):
    return t.fight(mew("splash"), foe, [1]).turns[0].mons[1]["max_hp"]


@check("7/40", "Lash Out doubles when Mew's stats fell that turn")
def lash_out(t):
    foe = wall("tail whip", "splash", ability="prankster")
    r = t.fight(mew("lash out"), foe, [1, 1, 1, 1], [1, 2, 1, 2])
    t.ratio(r.hit(1, 1, "Lash Out") + r.hit(1, 3, "Lash Out"), r.hit(1, 2, "Lash Out") + r.hit(1, 4, "Lash Out"), 1.7, 2.3, "after a drop")


@check("7/41", "Grav Apple under Gravity")
def grav_apple(t):
    r = t.fight(mew("grav apple", "gravity"), wall(ability="clear body"), [1, 1, 2, 1, 1])
    t.said(r, "Gravity intensified")
    t.ratio(r.hit(1, 4, "Grav Apple") + r.hit(1, 5, "Grav Apple"), r.hit(1, 1, "Grav Apple") + r.hit(1, 2, "Grav Apple"), 1.3, 1.7, "in Gravity")


@check("7/42", "Foul Play uses the foe's Attack")
def foul_play(t):
    r = t.fight(mew("foul play", "swords dance"), wall("splash", "swords dance"), [1, 1, 2, 1, 1, 1, 1, 1], [1, 1, 1, 1, 1, 2, 1, 1])
    a, b, c = (r.hit(1, n, "Foul Play") + r.hit(1, n + 1, "Foul Play") for n in (1, 4, 7))
    t.ratio(b, a, .8, 1.22, "after Mew's own Swords Dance")
    t.ratio(c, a, 1.6, 2.4, "after the foe's Swords Dance")


@check("7/43", "Body Press uses Defense")
def body_press(t):
    r = t.fight(mew("body press", "iron defense", "swords dance"), mon("shuckle", ["splash"], level=100, ability="battle armor"), [1, 1, 3, 1, 1, 2, 1, 1])
    a, b, c = (r.hit(1, n, "Body Press") + r.hit(1, n + 1, "Body Press") for n in (1, 4, 7))
    t.ratio(b, a, .75, 1.3, "after Swords Dance")
    t.ratio(c, a, 1.6, 2.5, "after Iron Defense")


@check("7/44", "Psyshock hits Defense")
def psyshock(t):
    r = t.fight(mew("psyshock", "psychic"), wall("splash", "calm mind"), [1, 2, 1, 2], [1, 2, 2, 1])
    t.ok(r.hit(1, 1, "Psyshock") > 1.5 * r.hit(1, 2, "Psychic"), "Psyshock beats Psychic into Blissey")
    t.ratio(r.hit(1, 3, "Psyshock"), r.hit(1, 1, "Psyshock"), .8, 1.22, "Psyshock after a Calm Mind")


@check("7/45", "Sacred Sword and Darkest Lariat ignore the foe's stages")
def sacred_sword(t):
    foe = mon("snorlax", ["iron defense", "double team"], level=100, ability="battle armor")
    r = t.fight(mew("sacred sword", "darkest lariat", "crunch"), foe, [1, 2, 3, 1, 2, 3], [1, 1, 2, 2, 2, 1])
    for name, turns in (("Sacred Sword", (1, 4)), ("Darkest Lariat", (2, 5))):
        h = [r.hit(1, n, name) for n in turns]
        t.ok(all(h), f"{name} never misses")
        t.ratio(min(h), max(h), .8, 1, f"{name}'s weakest against its strongest")


@check("7/46", "Freeze-Dry and Flying Press by type")
def freeze_dry(t):
    foe = mon("poliwrath", ["splash"], level=100, ability="battle armor")
    r = t.fight(mew("freeze-dry", "ice beam", "flying press", "close combat"), foe, [1, 2, 3, 4])
    t.said(r, "super effective", 1)
    t.said(r, "not very effective", 2)
    t.said(r, "super effective", 3)
    t.silent(r, "effective", 4)
    foe = mon("probopass", ["splash"], level=100, ability="battle armor")
    r = t.fight(mew("flying press", "close combat"), foe, [1, 2])
    t.silent(r, "effective", 1)
    t.said(r, "super effective", 2)


@check("7/48", "Rage Fist gains 50 a hit and keeps it through a switch")
def rage_fist(t):
    foe = mon("registeel", ["double kick", "splash"], ability="battle armor", level=60, ivs=0)
    team = [mew("rage fist", "splash", level=60), mon("shuckle", ["splash"])]
    r = t.fight(team, foe, [1, 1, ("switch", 1), ("switch", 0), 1], [1, 2, 2, 2, 2])
    t.ratio(r.hit(1, 2, "Rage Fist"), r.hit(1, 1, "Rage Fist"), 2.4, 3.6, "after two hits, 150 against 50")
    t.ratio(r.hit(1, 5, "Rage Fist"), r.hit(1, 1, "Rage Fist"), 2.4, 3.6, "after switching out and back")


@check("7/49", "Transform copies the whole ability")
def transform(t):
    r = t.fight(mew("transform", "splash"), mon("rattata", ["tackle"], ability="toxic debris"), [1, 1])
    t.said(r, "Poison spikes were scattered")


@check("7/51", "Shore Up heals half in sun or rain, two thirds in sand")
def shore_up(t):
    for weather, low, high in (("sunny day", .48, .52), ("rain dance", .48, .52), ("sandstorm", .64, .69)):
        r = t.fight(mew("shore up", weather, hp=60, level=100), mon("chansey", ["splash"]), [2, 1])
        t.ratio(r.healed(0, 2), r.turns[0].mons[0]["max_hp"], low, high, f"after {weather}")


@check("7/52", "Meteor Beam charges, or hits at once with a Power Herb")
def meteor_beam(t):
    r = t.fight(mew("meteor beam"), wall(), [1])
    t.said(r, "overflowing with space power", 1)
    t.said(r, "Sp. Atk rose", 1)
    t.ok(not r.lost(1, 1) and r.lost(1, 2), "hits on the second turn")
    r = t.fight(mew("meteor beam", item="power herb"), wall(), [1])
    t.said(r, "Power Herb", 1)
    t.ok(r.lost(1, 1), "hits on the first turn with the herb")


@check("7/56", "Nature's Madness halves HP and gets past Taunt")
def natures_madness(t):
    r = t.fight(mew("nature's madness", "splash"), wall("taunt"), [2, 1])
    t.ratio(r.lost(1, 2), r.turns[0].mons[1]["max_hp"], .49, .51, "HP taken")


@check("7/57", "Scale Shot lowers Defense and raises Speed")
def scale_shot(t):
    r = t.fight(mew("scale shot"), wall(), [1, 1])
    t.said(r, "MEW's Defense fell")
    t.said(r, "MEW's Speed rose")
    t.ok((r.stage(0, "def"), r.stage(0, "spe")) == (-2, 2), "one stage of each a use")


@check("7/60", "Salt Cure takes an eighth, a quarter from a Water type")
def salt_cure(t):
    r = t.fight(mew("salt cure", "splash", "soak"), wall(), [1, 2, 3, 2])
    t.said(r, "is being salt cured", 1)
    top = r.turns[0].mons[1]["max_hp"]
    t.ratio(r.lost(1, 2), top, .12, .13, "each turn")
    t.ratio(r.lost(1, 4), top, .24, .26, "after Soak")


@check("7/61", "Octolock lowers both defences each turn")
def octolock(t):
    r = t.fight(mew("octolock", "splash"), wall(ability="serene grace"), [1, 2, 1])
    t.said(r, "can no longer escape because of Octolock", 1)
    t.ok((r.stage(1, "def"), r.stage(1, "spd")) == (-3, -3), "three turns, three stages of each")
    t.said(r, "But it failed", 3)


@check("7/62", "Magic Room stops Leftovers for five turns")
def magic_room(t):
    r = t.fight(mew("magic room", "splash", item="leftovers", hp=20), wall(), [2, 1, 2, 2, 2, 2, 2])
    t.ok(r.healed(0, 1), "Leftovers heals before")
    t.ok(not any(r.healed(0, n) for n in range(2, 6)), "and not while the room is up")
    t.said(r, "Magic Room wore off", 6)
    t.ok(r.healed(0, 7), "and heals again after")


@check("7/63", "Teatime feeds a Liechi Berry at full HP")
def teatime(t):
    r = t.fight(mew("teatime", item="liechi berry"), wall(), [1, 1])
    t.said(r, "It's teatime", 1)
    t.ok(r.stage(0, "atk") == 1, "Attack rises a stage")
    t.said(r, "But it failed", 2)


@check("7/64", "Core Enforcer suppresses a target that has moved")
def core_enforcer(t):
    r = t.fight(mew("core enforcer", "thunderbolt"), mon("jolteon", ["splash"], level=70, ability="volt absorb"), [2, 1, 2])
    t.ok(not r.lost(1, 1), "Volt Absorb takes the first Thunderbolt")
    t.said(r, "ability was suppressed", 2)
    t.ok(r.lost(1, 3), "the second hurts")


@check("7/65", "Beak Blast burns a contact move only")
def beak_blast(t):
    r = t.fight(mew("beak blast"), wall("swift", "tackle", level=50), [1, 1], [1, 2])
    t.said(r, "heating up its beak", 1)
    t.silent(r, "was burned", 1)
    t.said(r, "was burned", 2)


@check("7/66", "Sky Drop lifts a foe that then cannot act")
def sky_drop(t):
    r = t.fight(mew("sky drop"), wall("tackle", level=50), [1])
    t.said(r, "into the sky", 1)
    t.silent(r, "used Tackle", 1)
    t.ok(r.lost(1, 2), "the drop hits on the second turn")
    t.said(r, "used Tackle", 2)


@check("7/67", "Sky Drop does not affect a Flying type")
def sky_drop_flying(t):
    r = t.fight(mew("sky drop"), mon("skarmory", ["splash"], **SKARMORY), [1])
    t.said(r, "into the sky", 1)
    t.said(r, "doesn't affect", 2)


@check("7/69", "Lunar Blessing heals a quarter and cures")
def lunar_blessing(t):
    r = t.fight(mew("lunar blessing", ability="pressure"), wall("splash", "thunder wave", "seismic toss", level=60), [1, 1, 1, 1], [1, 2, 3, 1])
    t.said(r, "But it failed", 1)
    t.said(r, "status returned to normal")
    t.said(r, "regained health")


@check("7/70", "Throat Chop stops sound moves for two turns")
def throat_chop(t):
    r = t.fight(mew("hyper voice", "protect", "splash", level=70), mon("ninjask", ["throat chop", "splash"]), [1, 1, 3, 1], [1, 2, 2, 2])
    t.said(r, "can't use HYPER VOICE because of THROAT CHOP", 1)
    t.ok(not r.lost(1, 2), "Hyper Voice cannot be chosen the next turn")
    t.ok(r.lost(1, 3), "and can again after")
