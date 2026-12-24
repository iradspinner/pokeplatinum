"""Checks 8 to 10: the Abilities menu (docs/oxide/test-kit.md, "The ability entries")."""
from engine import mon
from harness import check, mew, wall

RATTATA = mon("rattata", ["tackle", "swift", "growl", "tail whip"], level=30, ability="guts")


def lines(number, title, user, foe, script, shows=(), hides=(), foe_script=None, **kw):
    """A check that only reads messages: each of `shows` appears, none of `hides`."""
    @check(number, title)
    def run(t):
        r = t.fight(user, foe, script, foe_script, **kw)
        for text in shows:
            t.said(r, text)
        for text in hides:
            t.silent(r, text)


def foe(*moves, species="chansey", **kw):
    return mon(species, moves, **{"level": 50, "ability": "serene grace", **kw})


def user(species, ability, *moves, **kw):
    return mon(species, moves, ability=ability, **kw)


WEAK = mon("magikarp", ["splash"], level=5)
lines("8/beast boost", "Beast Boost", user("kartana", "beast boost", "leaf blade"), WEAK, [1], ["KARTANA's Beast Boost raised its Attack!"])
lines("8/soul heart", "Soul Heart", user("magearna", "soul heart", "flash cannon"), WEAK, [1], ["MAGEARNA's Soul-Heart raised its Sp. Atk!"])
lines("8/sap sipper", "Sap Sipper", user("goodra", "sap sipper", "splash"), foe("vine whip", species="bellsprout"), [1] * 7,
      ["Sap Sipper raised its Attack!", "made Vine Whip useless!"])
lines("8/bulletproof", "Bulletproof", user("kommo-o", "bulletproof", "splash"), foe("egg bomb"), [1], ["Bulletproof blocks Egg Bomb!"])


@check("8/overcoat", "Overcoat")
def overcoat(t):
    r = t.fight(user("mandibuzz", "overcoat", "sandstorm", "splash"), foe("spore", species="paras"), [1, 2])
    t.said(r, "Overcoat blocks Spore!")
    t.said(r, "PARAS is buffeted")
    t.silent(r, "MANDIBUZZ is buffeted")


lines("8/purifying salt", "Purifying Salt", user("garganacl", "purifying salt", "splash", "rest", hp=50), foe("will-o-wisp", species="gengar"), [1, 1, 1, 2],
      ["Purifying Salt prevents burns!", "stayed awake because of its Purifying Salt!"])
lines("8/corrosion", "Corrosion", user("salazzle", "corrosion", "toxic", "splash"), foe("splash", species="skarmory"), [1, 1, 1],
      ["SKARMORY was badly poisoned!"])
lines("8/corrosion/gas", "Corrosion with Poison Gas", user("salazzle", "corrosion", "poison gas"), foe("splash", species="skarmory"), [1, 1, 1],
      ["SKARMORY was poisoned!"])
lines("8/competitive", "Competitive", user("gothitelle", "competitive", "splash"), foe("growl"), [1], ["Attack fell!", "Competitive sharply raised its Sp. Atk!"])
lines("8/defiant", "Defiant", user("zapdos", "defiant", "splash", "close combat"), foe("tail whip"), [1], ["Defiant sharply raised its Attack!"])
lines("8/defiant/own", "Defiant ignores its own drops", user("zapdos", "defiant", "close combat"), wall(), [1], ["Defense fell"], ["Defiant"])
lines("8/big pecks", "Big Pecks", user("mandibuzz", "big pecks", "splash"), foe("tail whip"), [1], ["Big Pecks prevents Defense loss!"])
lines("8/flower veil", "Flower Veil", user("tsareena", "flower veil", "splash"), foe("growl"), [1], ["surrounded itself with a veil of petals!"], ["Attack fell"])


@check("8/contrary", "Contrary")
def contrary(t):
    r = t.fight(user("serperior", "contrary", "coil", "leaf storm"), wall(), [1, 2])
    t.ok((r.stage(0, "atk", 1), r.stage(0, "def", 1), r.stage(0, "acc", 1)) == (-1, -1, -1), "Coil lowers Attack, Defense and accuracy")
    t.said(r, "Sp. Atk sharply rose!", 2)


@check("8/mirror armor", "Mirror Armor")
def mirror_armor(t):
    r = t.fight(user("corviknight", "mirror armor", "splash"), foe("growl"), [1])
    t.ok((r.stage(0, "atk"), r.stage(1, "atk")) == (0, -1), "the drop lands on Chansey, not Corviknight")


@check("8/prankster", "Prankster")
def prankster(t):
    dark = foe("splash", species="weavile", ability="pressure", level=60)
    r = t.fight(user("klefki", "prankster", "thunder wave", "spikes", "foul play", "swagger"), dark, [1, 2, 3, 4])
    t.said(r, "doesn't affect", 1)
    t.ok(r.before("KLEFKI used Spikes", "WEAVILE used", 2), "Spikes goes first")
    t.silent(r, "But it failed", 2)
    t.ok(r.before("WEAVILE used", "KLEFKI used Foul Play", 3), "Foul Play goes second")
    t.said(r, "doesn't affect", 4)


@check("8/gale wings", "Gale Wings")
def gale_wings(t):
    fast = foe("splash", species="jolteon", level=100, ability="battle armor")
    r = t.fight(user("talonflame", "gale wings", "brave bird", "flare blitz"), fast, [1, 1])
    t.ok(r.before("TALONFLAME used", "JOLTEON used", 1), "first at full HP")
    t.ok(r.before("JOLTEON used", "TALONFLAME used", 2), "second once hurt")


lines("8/queenly majesty", "Queenly Majesty", user("tsareena", "queenly majesty", "splash"), foe("quick attack", species="rattata"), [1],
      ["TSAREENA's Queenly Majesty prevents the wild RATTATA from using Quick Attack!"])


@check("8/iron barbs", "Iron Barbs")
def iron_barbs(t):
    r = t.fight(user("ferrothorn", "iron barbs", "splash"), RATTATA, [1])
    t.said(r, "Iron Barbs hurt the wild RATTATA!")
    t.ratio(r.lost(1, 1), r.turns[0].mons[1]["max_hp"], .1, .14, "HP lost, an eighth")


lines("8/weak armor", "Weak Armor", user("crustle", "weak armor", "splash"), RATTATA, [1], ["Weak Armor lowered its Defense!", "Weak Armor sharply raised its Speed!"])


@check("8/cursed body", "Cursed Body, about three in ten")
def cursed_body(t):
    seen = sum(t.fight(user("jellicent", "cursed body", "splash"), foe("bite", species="rattata", level=20), [1], seed=s).said("was disabled!") for s in range(1, 13))
    t.ok(1 <= seen <= 8, f"disables {seen} times in 12")


lines("8/water compaction", "Water Compaction", user("palossand", "water compaction", "splash"), foe("water gun", species="psyduck", level=20), [1],
      ["WaterCompaction sharply raised its Defense!"])


@check("8/toxic debris", "Toxic Debris, two layers")
def toxic_debris(t):
    r = t.fight(user("glimmora", "toxic debris", "splash"), RATTATA, [1, 1, 1])
    t.ok([r.count("Poison spikes were scattered", n) for n in (1, 2, 3)] == [1, 1, 0], "once on each of the first two Tackles")


@check("8/berserk", "Berserk")
def berserk(t):
    r = t.fight(user("moltres", "berserk", "splash", level=70), foe("rock slide", species="rhydon", level=40, ability="reckless"), [1] * 5)
    t.ok(r.count("Berserk raised its Sp. Atk!") == 1, "once, on the hit that takes it to half")


lines("8/gooey", "Gooey", user("goodra", "gooey", "splash"), RATTATA, [1], ["Gooey cuts the wild RATTATA's Speed!"])


@check("8/mummy", "Mummy")
def mummy(t):
    r = t.fight(user("cofagrigus", "mummy", "splash"), foe("bite", species="rattata", level=20), [1, 1])
    t.ok([r.count("RATTATA acquired Mummy!", n) for n in (1, 2)] == [1, 0], "on the first contact alone")


lines("8/wandering spirit", "Wandering Spirit", user("runerigus", "wandering spirit", "splash"), foe("bite", species="rattata", level=20, ability="guts"), [1],
      ["RUNERIGUS swapped abilities with its target!"])


@check("8/entrainment", "Entrainment")
def entrainment(t):
    r = t.fight(user("leavanny", "swarm", "entrainment"), foe("splash", species="rattata", ability="guts"), [1, 1])
    t.said(r, "RATTATA acquired Swarm!", 1)
    t.said(r, "But it failed", 2)


@check("8/ability list", "Disguise cannot be passed, copied, swapped or suppressed")
def ability_list(t):
    r = t.fight(user("leavanny", "swarm", "entrainment", "skill swap", "role play", "gastro acid"), foe("splash", species="rattata", ability="disguise"), [1, 2, 3, 4])
    for n in (1, 2, 3, 4):
        t.said(r, "But it failed", n)


def halves(number, title, holder, plain, attacker, low, high):
    """A check of an ability that changes the damage its holder takes, against a plain ability."""
    @check(number, title)
    def run(t):
        t.ratio(t.average(holder, attacker, side=0), t.average(plain, attacker, side=0), low, high, "damage taken with it against without")


def pair(species, ability, **kw):
    kw = {"level": 100, **kw}
    return mon(species, ["splash"], ability=ability, **kw), mon(species, ["splash"], ability="battle armor", **kw)


EMBER, SWIFT = foe("ember", species="eevee"), foe("swift", species="porygon", level=60)
halves("8/fluffy", "Fluffy halves contact", *pair("dubwool", "fluffy"), foe("tackle", species="eevee"), .4, .62)
halves("8/fluffy/fire", "Fluffy doubles Fire", *pair("dubwool", "fluffy"), EMBER, 1.7, 2.4)
halves("8/ice scales", "Ice Scales halves special hits", *pair("frosmoth", "ice scales"), SWIFT, .4, .62)
halves("8/ice scales/physical", "Ice Scales leaves physical hits alone", *pair("frosmoth", "ice scales"), foe("tackle", species="porygon", level=60), .8, 1.25)
# Glaceon with no ability named, so it fights with the one its own data gives it (Ian, 2026-12-24).
GLACEON = mon("glaceon", ["splash"], level=100), mon("glaceon", ["splash"], level=100, ability="battle armor")
halves("8/ice scales/glaceon", "Glaceon's own ability is Ice Scales", *GLACEON, SWIFT, .4, .62)
halves("8/ice scales/glaceon/physical", "Glaceon takes physical hits in full", *GLACEON, foe("tackle", species="porygon", level=60), .8, 1.25)
lines("8/water bubble", "Water Bubble", user("araquanid", "water bubble", "splash"), foe("will-o-wisp", species="gengar"), [1, 1, 1], ["Water Bubble prevents burns!"])


@check("8/merciless", "Merciless")
def merciless(t):
    r = t.fight(user("toxapex", "merciless", "scald"), wall(status=8, ability="serene grace"), [1, 1, 1])
    t.ok(r.count("critical hit") == 3, "every Scald into a poisoned foe is critical")


lines("8/long reach", "Long Reach", user("decidueye", "long reach", "leaf blade"), foe("splash", species="ferrothorn", ability="iron barbs"), [1], (), ["Iron Barbs"])


@check("8/pixilate", "Pixilate")
def pixilate(t):
    r = t.fight(user("sylveon", "pixilate", "hyper voice", "quick attack"), foe("splash", species="misdreavus", ability="battle armor", level=100), [1, 2])
    t.ok(r.lost(1, 1) and r.lost(1, 2), "Normal moves hit a Ghost type")


@check("8/liquid voice", "Liquid Voice")
def liquid_voice(t):
    r = t.fight(user("primarina", "liquid voice", "hyper voice"), foe("splash", species="vaporeon", ability="water absorb"), [1])
    t.ok(not r.lost(1, 1), "Water Absorb takes Hyper Voice")
    t.said(r, "Water Absorb")


@check("9", "Sheer Force with a Life Orb")
def sheer_force(t):
    r = t.fight(user("toucannon", "sheer force", "flame charge", "bullet seed", "brave bird", item="life orb"), wall(), [1, 2, 3])
    t.silent(r, "Speed rose", 1)
    t.ok(not r.lost(0, 1), "Flame Charge costs nothing")
    top = r.turns[0].mons[0]["max_hp"]
    t.ratio(r.lost(0, 2), top, .09, .11, "Bullet Seed costs a tenth")
    t.ok(r.lost(0, 3) > top * .15, "Brave Bird costs its recoil and the orb's")


YVELTAL = foe("dark pulse", species="yveltal", ability="dark aura")
lines("8/auras", "The auras announce themselves", [mew("splash"), user("xerneas", "fairy aura", "splash")], YVELTAL, [("switch", 1)],
      ["YVELTAL is radiating a dark aura!", "XERNEAS is radiating a fairy aura!"])


@check("8/aura break", "Aura Break")
def aura_break(t):
    r = t.fight(user("zygarde 10", "aura break", "splash"), YVELTAL, [1])
    t.said(r, "reversed all other Pok\u00e9mon's auras!")
    halved = t.average(user("zygarde 10", "aura break", "splash", level=100), YVELTAL, side=0)
    raised = t.average(user("zygarde 10", "battle armor", "splash", level=100), YVELTAL, side=0)
    t.ratio(halved, raised, .48, .65, "Dark Pulse, 0.75 times against 1.33")


@check("8/unnerve", "Unnerve stops a foe's Berry")
def unnerve(t):
    berry = foe("splash", item="sitrus berry", level=60)
    r = t.fight(user("galvantula", "unnerve", "seismic toss", level=100), berry, [1, 1])
    t.said(r, "too nervous to eat Berries!")
    t.silent(r, "Sitrus")
    r = t.fight(user("galvantula", "swarm", "seismic toss", level=100), berry, [1, 1, 1])
    t.said(r, "Sitrus")


@check("8/screen cleaner", "Screen Cleaner")
def screen_cleaner(t):
    r = t.fight([mew("splash"), user("mr rime", "screen cleaner", "splash")], foe("reflect", "splash"), [1, ("switch", 1)], [1, 2])
    t.said(r, "All screens on the field were cleansed!", 2)


@check("8/regenerator", "Regenerator")
def regenerator(t):
    r = t.fight([user("toxapex", "regenerator", "splash", hp=20), mew("splash")], wall(), [("switch", 1), ("switch", 0)])
    m = r.turns[1].mons[0]
    t.ratio(m["hp"] - 20, m["max_hp"], .32, .34, "HP back, a third")


lines("8/pastel veil", "Pastel Veil", user("rapidash", "pastel veil", "splash"), foe("toxic", species="grimer"), [1, 1], ["Pastel Veil prevents poisoning!"])
lines("8/sweet veil", "Sweet Veil", user("tsareena", "sweet veil", "splash"), foe("sing", species="jigglypuff"), [1] * 5, ["stayed awake because of its Sweet Veil!"])
lines("8/harvest", "Harvest", user("arboliva", "harvest", "substitute", "splash", item="sitrus berry", hp=100), foe("splash", species="rattata"), [1, 2, 2, 2, 2, 2, 2],
      ["harvested one Sitrus Berry!"])


def proteans(number, species, ability):
    @check(number, f"{ability.title()}, once until it switches")
    def run(t):
        r = t.fight([user(species, ability, "water pulse", "splash", "ice beam"), mew("splash")], wall(), [1, 3, ("switch", 1), ("switch", 0), 3])
        t.said(r, "made it the Water type!", 1)
        t.silent(r, "made it the", 2)
        t.said(r, "made it the Ice type!", 5)


proteans("8/protean", "greninja", "protean")
proteans("8/libero", "cinderace", "libero")


@check("8/infiltrator", "Infiltrator through Mist")
def infiltrator_mist(t):
    r = t.fight(user("chandelure", "infiltrator", "fake tears", "splash"), foe("mist", "splash"), [2, 1], [1, 2])
    t.said(r, "Sp. Def harshly fell!", 2)


@check("8/neutralizing gas", "Neutralizing Gas and Pressure")
def neutralizing_gas(t):
    team = [mew("tackle", "splash"), user("weezing", "neutralizing gas", "sludge bomb")]
    r = t.fight(team, wall(ability="pressure"), [1, ("switch", 1), 1, ("switch", 0), 1])
    t.said(r, "exerting its Pressure!", 1)
    t.said(r, "Neutralizing gas filled the area!", 2)
    before, after = r.turns[1].mons[0]["pp"][0], r.turns[2].mons[0]["pp"][0]
    t.ok(before - after == 1, "Sludge Bomb costs 1 PP in the gas")
    t.said(r, "effects of the neutralizing gas wore off!", 4)
    t.said(r, "exerting its Pressure!", 4)
    before, after = r.turns[3].mons[0]["pp"][0], r.turns[4].mons[0]["pp"][0]
    t.ok(before - after == 2, "Tackle costs 2 PP once it is gone")


# The hidden abilities, the menu's third page.

@check("10/analytic", "Analytic")
def analytic(t):
    target = mon("snorlax", ["quick attack", "splash"], level=100, ability="battle armor")
    r = t.fight(target, foe("thunderbolt", species="magnezone", level=100, ability="analytic"), [1, 2, 1, 2])
    order = [r.before("SNORLAX used", "MAGNEZONE used", n) for n in (1, 2, 3, 4)]
    t.ok(order[0] and order[2], "Magnezone moves last after Quick Attack")
    t.ratio(r.hit(0, 1, "Thunderbolt") + r.hit(0, 3, "Thunderbolt"), r.hit(0, 2, "Thunderbolt") + r.hit(0, 4, "Thunderbolt"), 1.1, 1.5, "moving last")


def boosted(number, title, holder, status, low, high):
    @check(number, title)
    def run(t):
        target = mon("snorlax", ["splash"], level=100, ability="battle armor")
        t.ratio(t.average(target, {**holder, "status": status}, side=0), t.average(target, holder, side=0), low, high, "with the status against without")


boosted("10/flare boost", "Flare Boost", foe("swift", species="drifblim", ability="flare boost"), 0x10, 1.35, 1.65)
boosted("10/toxic boost", "Toxic Boost", foe("mega punch", species="zangoose", ability="toxic boost"), 0x8, 1.35, 1.65)


def weights(number, title, species, ability, target, low, high):
    @check(number, title)
    def run(t):
        r = t.fight(mon(target, ["splash"], level=100, ability="battle armor"), foe("heavy slam", "iron head", species=species, ability=ability), [1] * 6, [1, 2, 1, 2, 1, 2])
        t.ratio(sum(r.hit(0, n, "Heavy Slam") for n in (1, 3, 5)), sum(r.hit(0, n, "Iron Head") for n in (2, 4, 6)), low, high, "Heavy Slam against Iron Head")


weights("10/heavy metal", "Heavy Metal", "aggron", "heavy metal", "machamp", 1.3, 1.7)
weights("10/light metal", "Light Metal", "metagross", "light metal", "garchomp", .6, .9)
lines("10/justified", "Justified", user("lucario", "justified", "splash"), foe("bite", species="poochyena", level=20), [1], ["LUCARIO's Justified raised its Attack!"])
lines("10/magic bounce", "Magic Bounce", user("espeon", "magic bounce", "splash"), foe("toxic"), [1, 1, 1], ["ESPEON bounced the Toxic back!", "CHANSEY was badly poisoned!"])


@check("10/moody", "Moody")
def moody(t):
    r = t.fight(user("bibarel", "moody", "splash"), foe("splash"), [1] * 6)
    for n in range(1, 7):
        t.ok(r.said("Moody sharply raised its", n) and r.said("Moody lowered its", n), f"both lines on turn {n}")
    t.ok((r.stage(0, "acc"), r.stage(0, "eva")) == (0, 0), "never accuracy or evasion")


lines("10/moxie", "Moxie", user("honchkrow", "moxie", "night slash"), WEAK, [1], ["HONCHKROW's Moxie raised its Attack!"])


@check("10/multiscale", "Multiscale")
def multiscale(t):
    r = t.fight(user("dragonite", "multiscale", "splash", "roost", level=80), foe("rock throw", species="graveler", level=30), [1, 1, 1, 1])
    first, rest = r.hit(0, 1, "Rock Throw"), [r.hit(0, n, "Rock Throw") for n in (2, 3, 4)]
    rest = [h for h in rest if h]
    t.ratio(first, sum(rest) / len(rest), .4, .62, "the hit at full HP")


@check("10/pickpocket", "Pickpocket, and the item back after the battle")
def pickpocket(t):
    r = t.fight(user("snorlax", "own tempo", "tackle", "earthquake", item="leftovers", level=80), foe("splash", species="sneasel", ability="pickpocket", level=60), [1, 2, 2, 2, 2])
    t.said(r, "SNEASEL stole SNORLAX's Leftovers!", 1)


@check("10/poison touch", "Poison Touch, about three in ten, contact alone")
def poison_touch(t):
    seen = sum(t.fight(user("toxicroak", "poison touch", "drain punch"), wall(), [1, 1], seed=s).said("Poison Touch") for s in range(1, 9))
    t.ok(1 <= seen <= 8, f"poisons in {seen} of 8 two-turn fights")
    seen = sum(t.fight(user("toxicroak", "poison touch", "vacuum wave"), wall(), [1, 1, 1], seed=s).said("Poison Touch") for s in range(1, 5))
    t.ok(seen == 0, "never with Vacuum Wave")


lines("10/rattled", "Rattled", user("dunsparce", "rattled", "splash"), foe("bite", species="poochyena", level=20), [1], ["DUNSPARCE's Rattled raised its Speed!"])
lines("10/rattled/intimidate", "Rattled answers Intimidate", user("dunsparce", "rattled", "splash"),
      [mon("magikarp", ["splash"]), mon("gyarados", ["splash"], ability="intimidate")], [1], ["Rattled raised its Speed!"], (), [("switch", 1)], trainer=True)


@check("10/sand force", "Sand Force")
def sand_force(t):
    r = t.fight(user("shellos", "sand force", "sandstorm", "earth power"), wall(), [2, 2, 1, 2, 2])
    t.silent(r, "SHELLOS is buffeted")
    t.said(r, "BLISSEY is buffeted")
    t.ratio(r.hit(1, 4, "Earth Power") + r.hit(1, 5, "Earth Power"), r.hit(1, 1, "Earth Power") + r.hit(1, 2, "Earth Power"), 1.15, 1.45, "Earth Power in the sand")


@check("10/sand rush", "Sand Rush")
def sand_rush(t):
    r = t.fight(user("sandslash", "sand rush", "sandstorm", "splash"), foe("growl", species="charizard", ability="blaze"), [2, 1, 2])
    t.ok(r.before("CHARIZARD used", "SANDSLASH used", 1), "Charizard first before the sand")
    t.ok(r.before("SANDSLASH used", "CHARIZARD used", 3), "Sandslash first in it")
    t.silent(r, "SANDSLASH is buffeted")


@check("10/wonder skin", "Wonder Skin, about half")
def wonder_skin(t):
    # The game's status moves have few PP, so three of each a fight.
    missed = 0
    for seed in range(1, 6):
        r = t.fight(user("delcatty", "wonder skin", "splash"), foe("leer", "growl"), [1] * 6, [1, 2] * 3, seed=seed)
        missed += r.count("avoided the attack") + r.count("attack missed")
    t.ok(8 <= missed <= 22, f"{missed} of 30 miss")


@check("10/friend guard", "Friend Guard, in a double battle")
def friend_guard(t):
    def taken(ability):
        r = t.fight([mon("snorlax", ["splash"], level=100, ability="battle armor"), mon("clefairy", ["splash"], level=100, ability=ability)],
                    [mon("rattata", ["tackle"], level=60, ability="run away"), mon("magikarp", ["splash"])], [1] * 5,
                    [(1, 0)], doubles=True, ally_script=[1] * 5, foe2_script=[1] * 5)
        got = [h for h in (r.hit(0, n, "Tackle") for n in range(1, 6)) if h]
        return sum(got) / len(got)
    t.ratio(taken("friend guard"), taken("magic guard"), .68, .82, "damage beside it")


@check("10/speed boost", "Speed Boost: every turn's end but the one it came in on, a knockout's turn too")
def speed_boost(t):
    boost, rose = user("yanmega", "speed boost", "bug bite", "splash", level=60), "Speed Boost raised its Speed!"
    foes = [mon("magikarp", ["splash"], level=5, ability="damp"), wall()]
    r = t.fight([mew("splash"), boost], foes, [("switch", 1), 1, 2], trainer=True)
    t.silent(r, rose, 1)
    t.said(r, "MAGIKARP fainted", 2)
    t.said(r, rose, 2)
    t.said(r, rose, 3)
    r = t.fight(boost, wall(), [2, 2])
    t.said(r, rose, 1)
