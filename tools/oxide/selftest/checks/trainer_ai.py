"""Checks 45 to 53, 73, 74, 80, 106 to 120 and 155: the trainer AI, read from its scores and choices.

Where the checklist names a trainer whose team has changed since, the check
builds the matchup it described, with that trainer's AI flags.
"""
from checks.abilities import foe, user
from engine import mon
from harness import check, mew, wall

BASIC, EVAL, EXPERT, SETUP, RISKY, EXTREMES, CHECK_HP, WEATHER = 1, 2, 4, 8, 16, 32, 256, 512
USUAL = BASIC | EVAL | EXPERT


def scores(t, player, foes, script=(1,), ai=USUAL, seeds=6, turn=1, **kw):
    """The AI's four move scores on a turn, one row a seed."""
    rows = [t.fight(player, foes, list(script), trainer=True, ai_foe=True, ai=ai, seed=s, **kw).ai_scores(turn) for s in range(1, seeds + 1)]
    return [row for row in rows if row]


def mean(rows, move):
    return sum(row[move - 1] for row in rows) / len(rows)


BULKY = dict(level=100, ability="battle armor")


@check("45", "A Corrosion holder uses Toxic on a Steel type")
def corrosion_toxic(t):
    steel = mon("skarmory", ["splash"], **BULKY)
    a = scores(t, steel, user("salazzle", "corrosion", "toxic", "splash"))
    b = scores(t, steel, user("salazzle", "oblivious", "toxic", "splash"))
    t.ok(mean(a, 1) >= mean(b, 1) + 8, f"Toxic scores {mean(a, 1):.1f} with Corrosion and {mean(b, 1):.1f} without")


@check("46", "Knock Off on the first turn out")
def knock_off(t):
    foes = foe("knock off", "shadow claw", species="sableye", ability="keen eye")
    a = scores(t, mew("splash", item="leftovers", **BULKY), foes, ai=EXPERT, seeds=12)
    b = scores(t, mew("splash", **BULKY), foes, ai=EXPERT, seeds=12)
    raised = sum(row[0] > 100 for row in a)
    t.ok(raised >= 5, f"favoured on {raised} of {len(a)} first turns against a held item")
    t.ok(not any(row[0] > 100 for row in b), "never against a Pokemon holding nothing")


def prefers(number, title, player, foes, wanted, turns=4, seeds=4, least=.7, **kw):
    @check(number, title)
    def run(t):
        used = asked = 0
        for s in range(1, seeds + 1):
            r = t.fight(player, foes, [1] * turns, trainer=True, ai_foe=True, ai=USUAL, seed=s, **kw)
            used += r.count(f"used {wanted}")
            asked += len(r.turns)
        t.ok(used >= least * asked, f"{wanted} on {used} of {asked} turns")


prefers("49", "The AI counts a multi-hit move's expected hits", mon("snorlax", ["splash"], **BULKY),
        foe("razor leaf", "bullet seed", species="breloom", ability="effect spore"), "Bullet Seed")
# Barry's Chimchar also has Leer, which ties with its best attack while nothing can be knocked out.
prefers("50", "The AI counts both hits of Double Kick", mon("snorlax", ["splash"], **BULKY),
        foe("ember", "double kick", "scratch", species="chimchar", ability="blaze", level=11), "Double Kick")
prefers("50/ambipom", "The AI counts both hits of Double Hit", mon("snorlax", ["splash"], **BULKY),
        foe("swift", "double hit", species="ambipom", ability="run away"), "Double Hit")


@check("53", "The new moves in Setup First Turn and Check HP")
def other_flags(t):
    for name in ("hone claws", "coil", "cotton guard", "autotomize", "noble roar", "tearful look", "aurora veil"):
        rows = scores(t, wall(), foe(name, "tackle", species="snorlax", ability="own tempo"), ai=SETUP, seeds=8)
        up = sum(row[0] == row[1] + 2 for row in rows)
        t.ok(2 <= up <= 8, f"{name} gets +2 on {up} of {len(rows)} first turns")
    hurt = {**foe("coil", "tackle", species="snorlax", ability="own tempo", level=60), "hp": 100}
    rows = scores(t, wall(), hurt, ai=CHECK_HP, seeds=8)
    down = sum(row[0] == row[1] - 2 for row in rows)
    t.ok(down >= 4, f"Coil loses 2 on {down} of {len(rows)} turns at low HP")


def switches(number, title, player, foes, bench, low, high):
    """How often the AI brings in a teammate that absorbs the attack it just took."""
    @check(number, title)
    def run(t):
        n = 10
        seen = sum(t.fight(player, foes, [1, 1], trainer=True, ai_foe=True, ai=USUAL, seed=s).said(f"sent out {bench}", 2) for s in range(1, n + 1))
        t.ok(low <= seen <= high, f"switches to {bench} in {seen} of {n}")


switches("73", "The absorber switch to Lightning Rod", user("snorlax", "thick fat", "thunder shock", level=20),
         [foe("spark", "quick attack", species="plusle", ability="plus", level=40), foe("spark", species="electrike", ability="lightning rod", level=40)], "ELECTRIKE", 2, 9)
switches("119", "The absorber switch to Dry Skin (VANILLA FIX)", user("clamperl", "shell armor", "water gun", level=80),
         [foe("headbutt", "bite", species="kangaskhan", ability="scrappy", level=40), foe("spore", species="parasect", ability="dry skin", level=40)], "PARASECT", 2, 9)
# In both, the player is the slower one: a Pokemon's own move clears the record of what last hit it.


@check("74", "Rapid Spin scores 2 higher while seeded")
def rapid_spin_seeded(t):
    # The faster Pineco spins before the seed lands, so it is still seeded when it next chooses.
    pineco = foe("rapid spin", "tackle", species="pineco", ability="overcoat", level=100)
    seeder = mon("snorlax", ["leech seed", "splash"], ability="battle armor", level=60)
    a = scores(t, seeder, pineco, (1, 2, 2), ai=EXPERT, seeds=8, turn=2)
    b = scores(t, seeder, pineco, (2, 2, 2), ai=EXPERT, seeds=8, turn=2)
    t.ok(1.2 <= mean(a, 1) - mean(b, 1) <= 2.8, f"{mean(a, 1):.1f} seeded, {mean(b, 1):.1f} not")


@check("80", "A trainer's hidden ability: the Eterna building's Snover")
def hidden_ability(t):
    r = t.fight(mew("splash", level=60), [], [1], trainer="TRAINER_GALACTIC_GRUNT_TEAM_GALACTIC_ETERNA_BUILDING_3F", ai_foe=True)
    t.said(r, "SNOVER")
    t.said(r, "whipped up a snowstorm!")


@check("106", "The Weather flag raises Sunny Day alone")
def weather_flag(t):
    rows = scores(t, wall(), foe("sunny day", "solar beam", "sludge bomb", "sleep powder", species="victreebel", ability="chlorophyll"), ai=WEATHER, seeds=4)
    t.ok(all(row[0] == 105 and row[1:] == (100, 100, 100) for row in rows), f"scores {rows[0]}")


@check("108", "The AI's fixes of 2026-09-30")
def ai_fixes(t):
    bounce = user("espeon", "magic bounce", "splash", level=100)
    r = [t.fight(bounce, foe("toxic", "thunder wave", species="snorlax", ability="immunity", level=60), [1, 1], trainer=True, ai_foe=True, ai=USUAL, seed=s) for s in range(1, 5)]
    t.ok(all(x.ai_scores(2)[1] <= x.ai_scores(1)[1] - 8 for x in r if x.said("bounced", 1)), f"status moves drop once Magic Bounce shows: {r[0].ai_scores(1)} then {r[0].ai_scores(2)}")
    for ability, open_ in (("infiltrator", True), ("inner focus", False)):
        # An Infiltrator's Toxic can land on turn 1, and a poisoned target is refused for that instead: the Lum Berry cures it.
        fights = [t.fight(mew("safeguard", "splash", ability="pressure", item="lum berry", level=100), foe("toxic", "tackle", species="crobat", ability=ability, level=60), [1, 2], trainer=True, ai_foe=True, ai=BASIC, seed=s) for s in range(1, 7)]
        rows = [x.ai_scores(2) for x in fights]
        t.ok(rows and all((row[0] >= 98) == open_ for row in rows), f"Toxic into Safeguard scores {[row[0] for row in rows]} with {ability}")
    for item, open_ in (("ability shield", False), (0, True)):
        rows = [x.ai_scores(2) for x in (t.fight(mon("bronzong", ["splash"], ability="levitate", item=item, level=100), foe("earthquake", "tackle", species="rampardos", ability="mold breaker"), [1, 1], trainer=True, ai_foe=True, ai=BASIC, seed=s) for s in (1, 2))]
        t.ok((rows[0][0] >= 98) == open_, f"Mold Breaker's Earthquake into Levitate holding {item or 'nothing'} scores {rows[0][0]}")


def trick_room(number, title, trainer):
    @check(number, title)
    def run(t):
        r = t.fight(mew("splash", "trick room", level=100), [], [1, 1, 1, 1, 2, 1, 1], trainer=trainer, ai_foe=True)
        t.said(r, "The dimensions became distorted!")
        t.silent(r, "returned to normal")
        t.said(r, "But it failed", 5)
        slow = t.runner and [r.before("foe's", "MEW used", n) for n in range(1, 5)]
        t.ok(any(slow), "a slower foe moves before Mew")


trick_room("117", "Saturn at Galactic HQ: a Trick Room that never ends", "TRAINER_COMMANDER_SATURN_GALACTIC_HQ")
trick_room("155", "Thorton: a Trick Room that never ends", "TRAINER_DUMMY_077")


@check("118", "The AI avoids Electric moves into Lightning Rod")
def lightning_rod(t):
    foes = foe("thunderbolt", "thunder wave", "shadow ball", species="jolteon", ability="volt absorb")
    r = t.fight(user("raichu", "lightning rod", "splash", level=100), foes, [1] * 6, trainer=True, ai_foe=True, ai=BASIC)
    rows = [r.ai_scores(n) for n in range(1, 7)]
    t.ok(any(row[0] <= 90 for row in rows), f"Thunderbolt, turn by turn: {[row[0] for row in rows]}")
    t.ok(any(row[1] <= 90 for row in rows), f"Thunder Wave: {[row[1] for row in rows]}")


@check("120", "Hyper Voice is never aimed at Soundproof (VANILLA FIX)")
def soundproof(t):
    exploud = foe("hyper voice", "flamethrower", "focus blast", "ice beam", species="exploud", ability="scrappy")
    r = t.fight(user("loudred", "soundproof", "splash", level=100), exploud, [1] * 8, trainer=True, ai_foe=True, ai=USUAL)
    t.ok(r.count("used Hyper Voice") <= 1, f"Hyper Voice {r.count('used Hyper Voice')} times in {len(r.turns)} turns into Soundproof")


@check("taunt", "The AI never aims Taunt at a Pokemon already taunted (VANILLA FIX)")
def taunt(t):
    # Taunt runs out in 3 to 5 turns, so a long fight sees it land more than once.
    liepard = foe("taunt", "fake tears", "scratch", species="liepard", ability="limber")
    used = landed = 0
    for s in range(1, 5):
        r = t.fight(wall("pound", level=60), liepard, [1] * 14, trainer=True, ai_foe=True, ai=USUAL, seed=s)
        used += r.count("used Taunt")
        landed += r.count("fell for the taunt!")
    t.ok(landed >= 5, f"Taunt still lands, {landed} times in 4 fights")
    t.ok(used == landed, f"{used - landed} of {used} Taunts failed")
    rows = [t.fight(wall("pound", level=60), foe("taunt", species="liepard", ability="limber"), [1, 1], trainer=True, ai_foe=True, ai=BASIC, seed=s) for s in (1, 2)]
    scores_ = [(r.ai_scores(1)[0], r.ai_scores(2)[0]) for r in rows]
    t.ok(all(a == 100 and b == 90 for a, b in scores_), f"scores {scores_[0][0]}, then {scores_[0][1]} once taunted")


@check("drench", "The AI aims Venom Drench only at a poisoned Pokemon")
def venom_drench(t):
    toxapex = foe("venom drench", "liquidation", species="toxapex", ability="regenerator", level=60)
    for name, status, want in (("healthy", 0, 90), ("burned", 16, 90), ("poisoned", 8, 100), ("badly poisoned", 128, 100)):
        rows = [t.fight(wall("pound", level=100, status=status), toxapex, [1], trainer=True, ai_foe=True, ai=BASIC, seed=s).ai_scores(1)[0] for s in (1, 2)]
        t.ok(rows == [want, want], f"{name} target, Venom Drench scores {rows[0]}")
    used = 0
    for s in range(1, 5):
        r = t.fight(wall("pound", level=100), toxapex, [1] * 8, trainer=True, ai_foe=True, ai=USUAL, seed=s)
        used += r.count("used Venom Drench")
    t.ok(used == 0, f"used {used} times in 4 fights against a healthy target")


@check("ownhit", "The AI never brings in a counter to its own partner's move (VANILLA FIX)")
def own_partner_hit(t):
    # Raichu moves first, then its partner's Discharge hits it. The benched Ground type is immune
    # to that and hits the partner hard, which is what vanilla took for a reason to switch.
    raichu = foe("quick attack", species="raichu", ability="lightning rod", level=60)
    lanturn = foe("discharge", species="lanturn", ability="illuminate", level=60)
    ground = foe("earthquake", species="donphan", ability="sturdy", level=60)
    out = fed = 0
    for s in range(1, 9):
        r = t.fight([wall(level=80), wall(level=80)], [raichu, lanturn, ground], [1, 1, 1], ally_script=[1, 1, 1], trainer=True, doubles=True, ai_foe=True, ai=USUAL, seed=s)
        fed += sum(r.said("RAICHU's Lightning", n) for n in (1, 2, 3))
        out += r.count("sent out DONPHAN")
    t.ok(fed >= 8, f"Discharge reaches Raichu {fed} times in 8 fights")
    t.ok(out == 0, f"Raichu is pulled out in {out} of 8 fights")
    # A foe's Electric hit still brings the counter in.
    n = sum(t.fight(user("ampharos", "static", "thunderbolt", level=40), [foe("quick attack", species="raichu", ability="static", level=60), ground], [1, 1], trainer=True, ai_foe=True, ai=USUAL, seed=s).said("sent out DONPHAN", 2) for s in range(1, 9))
    t.ok(2 <= n <= 7, f"a foe's Thunderbolt brings Donphan in, {n} of 8")


def wasted(t, foes, move, player=None, turns=8, seeds=3, fails=("But it failed!",), script=(1,)):
    """(times a trainer used the move, times the next line said it failed)."""
    used = failed = 0
    for s in range(1, seeds + 1):
        r = t.fight(player or wall("pound", level=60), foes, (list(script) * turns)[:turns], trainer=True, ai_foe=True, ai=USUAL, seed=s)
        lines = r.messages
        for i, line in enumerate(lines):
            if line.endswith(f"used {move}!") and line.startswith("The foe"):
                used += 1
                failed += any(f in x for x in lines[i + 1:i + 2] for f in fails)
    return used, failed


@check("waste", "The AI no longer repeats a move that cannot work (Ian, 2026-12-25)")
def waste(t):
    # Each fails on the ROM before that day's change. The second move ties with the first, so
    # a trainer that did not look would fail with it about half the time.
    for move, foes, fails in (
            ("Wish", foe("wish", "air cutter", species="togekiss", ability="serene grace"), ("But it failed!",)),
            ("Teeter Dance", foe("teeter dance", "psybeam", species="spinda", ability="own tempo"), ("is already confused",)),
            ("Yawn", foe("yawn", "water gun", species="slowbro", ability="oblivious"), ("But it failed!",)),
            ("Burn Up", foe("burn up", "ember", species="arcanine", ability="intimidate", level=40), ("But it failed!",))):
        used, failed = wasted(t, foes, move, fails=fails)
        t.ok(used >= 3 and failed == 0, f"{move}: {failed} of {used} failed")
    klefki = foe("imprison", "splash", species="klefki", ability="prankster")
    used, failed = wasted(t, klefki, "Imprison")
    t.ok(used == 0, f"Imprison used {used} times on a Pokemon that shares no move")
    used, failed = wasted(t, klefki, "Imprison", player=wall("pound", "splash", level=60))
    t.ok(used >= 3 and failed == 0, f"and {used} times on one that does, {failed} failed")


@check("trick", "A trainer's Trick swaps items, and the player's comes back after the battle (Ian, 2026-12-25)")
def trainers_trick(t):
    from engine import ITEMS
    own = ITEMS["ITEM_LEFTOVERS"]
    kecleon = foe("trick", "shadow sneak", species="kecleon", ability="color change", level=40, item="flame orb")
    strong = user("milotic", "marvel scale", "splash", "surf", level=80, item="leftovers")
    r = t.fight(strong, kecleon, [1, 2, 2, 2], trainer=True, ai_foe=True, ai=USUAL)
    t.ok(r.count("used Trick") == 1 and r.count("MILOTIC obtained one Flame Orb"), "Kecleon hands over its Flame Orb, once")
    t.ok(r.count("MILOTIC got a burn") == 1, "which burns Milotic")
    held = [p["item"] for p in r.final_party if p["battler"] == 0]
    t.ok(held[:1] == [own], "and after a win Milotic holds its Leftovers again")
    # A loss closes the battle without Pickup's step, where the win gives the item back.
    sweeper = foe("trick", "earthquake", species="claydol", ability="levitate", level=100, item="iron ball")
    r = t.fight(user("magikarp", "swift swim", "splash", level=100, item="leftovers"), sweeper, [1] * 6, trainer=True, ai_foe=True, ai=USUAL)
    held = [p["item"] for p in r.final_party if p["battler"] == 0]
    t.ok(r.count("MAGIKARP obtained one Iron Ball") == 1 and held[:1] == [own], "after a loss too")
    # The player still cannot take a trainer's item (Ian, 2026-12-22), nor a wild Pokemon the player's.
    r = t.fight(user("alakazam", "synchronize", "trick", item="iron ball"), wall(item="leftovers"), [1], trainer=True)
    t.ok(r.count("But it failed!") == 1, "the player's Trick on a trainer still fails")
    r = t.fight(user("milotic", "marvel scale", "splash", item="leftovers"), foe("trick", species="kecleon", ability="color change", item="flame orb"), [1])
    t.ok(r.count("But it failed!") == 1, "and so does a wild Pokemon's")
