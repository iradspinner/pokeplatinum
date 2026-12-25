"""The abilities and the move brought into the game on 2026-12-25, which nobody had used before."""
from engine import ABILITIES, mon
from harness import check, wall

HAZARDS = 1 << 2 | 1 << 10 | 1 << 7 | 1 << 11  # Spikes, Toxic Spikes, Stealth Rock, Sticky Web (condition.h)


def raised(number, title, species, ability, other, moves, plain, factor):
    """Each of `moves` gains `factor` from the ability, and `plain` gains nothing."""
    @check(number, title)
    def run(t):
        for move in [*moves, plain]:
            with_it, without = (t.average(mon(species, [move], level=60, ability=a), wall()) for a in (ability, other))
            want = 1 if move == plain else factor
            t.ratio(with_it, without, want - 0.08, want + 0.08, f"{move} with {ability}")


raised("strong jaw", "Strong Jaw raises biting moves", "huntail", "strong jaw", "water veil", ["bite", "ice fang"], "waterfall", 1.5)
raised("mega launcher", "Mega Launcher raises pulses and Octazooka", "octillery", "megalauncher", "suction cups", ["octazooka", "water pulse"], "ice beam", 1.5)
raised("punk rock", "Punk Rock raises its holder's sound moves", "chatot", "punk rock", "big pecks", ["chatter", "hyper voice"], "heat wave", 1.3)


@check("punk rock/hit", "Punk Rock halves the sound moves that hit it")
def punk_rock_hit(t):
    for move, want in (("hyper voice", 0.5), ("swift", 1)):
        user = mon("mew", [move], level=40)
        soft, plain = (t.average(user, mon("blissey", ["splash"], level=100, ability=a)) for a in ("punk rock", "natural cure"))
        t.ratio(soft, plain, want - 0.08, want + 0.08, f"{move} into Punk Rock")


def cinccino(*moves, **kw):
    return mon("cinccino", moves, level=60, ability="technician", **kw)


@check("tidy up", "Tidy Up clears both sides' hazards and the foe's Substitute, then raises Attack and Speed")
def tidy_up(t):
    r = t.fight(cinccino("tidy up", "stealth rock", "splash"), wall("spikes", "sticky web", "toxic spikes", "substitute"), [2, 3, 3, 3, 1, 3], [1, 2, 3, 4, 4])
    before, after = r.turns[3], r.turns[4]
    t.ok(before.sides[0] & HAZARDS and before.sides[1] & HAZARDS, f"hazards lie on both sides: {before.sides}")
    t.ok(not after.sides[0] & HAZARDS and not after.sides[1] & HAZARDS, f"and are gone after Tidy Up: {after.sides}")
    t.said(r, "substitute faded!", 5)
    t.said(r, "Tidying up is complete!", 5)
    t.ok(r.count("CINCCINO used Tidy Up", 5) == 1, "the move is announced once")
    t.ok((r.stage(0, "atk", 5), r.stage(0, "spe", 5)) == (1, 1), "Attack and Speed rise a stage")


@check("tidy up/own", "Tidy Up takes the user's own Substitute too")
def tidy_up_own(t):
    r = t.fight(cinccino("tidy up", "substitute"), wall(), [2, 1])
    t.said(r, "CINCCINO's substitute faded!", 2)


@check("tidy up/plain", "Tidy Up with nothing to clear only raises Attack and Speed")
def tidy_up_plain(t):
    r = t.fight(cinccino("tidy up"), wall(), [1])
    t.silent(r, "Tidying up is complete!")
    t.ok((r.stage(0, "atk"), r.stage(0, "spe")) == (1, 1), "Attack and Speed rise a stage")


@check("tidy up/limit", "Tidy Up still tidies with Attack and Speed at their limit")
def tidy_up_limit(t):
    user = mon("cinccino", ["belly drum", "splash", "tidy up"], level=60, ability="speed boost")
    r = t.fight(user, wall("spikes", "splash"), [1, 2, 2, 2, 2, 2, 3], [1, 2])
    t.ok((r.stage(0, "atk", 6), r.stage(0, "spe", 6)) == (6, 6), "both stats are at their limit")
    t.said(r, "Tidying up is complete!", 7)
    t.silent(r, "won't go any higher", 7)


@check("lightning rod/seaking", "Seaking's Lightning Rod takes an Electric move")
def seaking(t):
    r = t.fight(mon("seaking", ["splash"], level=50, ability="lightning rod"), mon("raichu", ["thunderbolt"], level=50), [1])
    t.ok(r.lost(0, 1) == 0, "Thunderbolt does nothing to it")


@check("skull bash", "Skull Bash strikes at once for 95 power and raises Defense")
def skull_bash(t):
    user = lambda move: mon("blastoise", [move], level=50, ability="torrent")
    r = t.fight(user("skull bash"), wall(), [1])
    t.silent(r, "tucked in its head!")
    t.ok(r.stage(0, "def", 1) == 1, "Defense rises a stage on the turn it is chosen")
    t.ratio(t.average(user("skull bash"), wall()), t.average(user("strength"), wall()), 95 / 80 - 0.08, 95 / 80 + 0.08, "against Strength's 80")


@check("barb barrage", "Barb Barrage doubles into a poisoned target")
def barb_barrage(t):
    user = mon("qwilfish", ["barb barrage", "toxic"], level=30)
    clean = t.fight(user, wall(), [1]).hit(1, 1, "BARB BARRAGE")
    r = t.fight(user, wall(), [2, 1])
    t.said(r, "badly poisoned", 1)
    t.ratio(r.hit(1, 2, "BARB BARRAGE") or 0, clean, 1.7, 2.35, "poisoned against not")
