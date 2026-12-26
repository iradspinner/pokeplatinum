"""U-turn, Volt Switch, Flip Turn and Parting Shot: what their hit sets off, and what the
Pokemon that comes in is taken to have done (Ian, 2026-12-26: "Fix all three")."""
from engine import mon
from harness import check

IN = mon("litten", ["splash"], ability="blaze")
HELMET = mon("snorlax", ["splash"], item="rocky helmet")


def pivot(t, user, foe, foe_script=None, bench=IN, turns=(1, 1), **kw):
    return t.fight([user, bench] if bench else user, foe, list(turns), foe_script, **kw)


def times(t, r, text, wanted):
    got = r.count(text)
    t.ok(got == wanted, f'shows "{text}" {wanted} times: {got}')


def pays(number, title, hurts, user, foe=HELMET, **kw):
    @check("u-turn/helmet " + number, title)
    def run(t):
        r = pivot(t, user, foe, **kw)
        times(t, r, "is hurt by", hurts)


pays("switch", "Rocky Helmet hurts a U-turn user that switches out", 1, mon("beedrill", ["u turn"]))
pays("alone", "Rocky Helmet hurts a U-turn user with no bench, once a hit", 2, mon("beedrill", ["u turn"]), bench=None)
pays("flip turn", "Rocky Helmet hurts a Flip Turn user", 1, mon("golduck", ["flip turn"]))
pays("volt switch", "Volt Switch makes no contact, so the helmet does nothing", 0, mon("jolteon", ["volt switch"]))
pays("magic guard", "Magic Guard keeps the helmet off a U-turn", 0, mon("clefable", ["u turn"], ability="magic guard"))
pays("knocked out", "A helmet holder knocked out by U-turn still hurts the user", 1, mon("beedrill", ["u turn"]),
     [mon("snorlax", ["splash"], hp=1, item="rocky helmet"), mon("snorlax", ["splash"])])


@check("u-turn/helmet foe", "The player's Rocky Helmet hurts a trainer's U-turn user")
def foe_pays(t):
    r = t.fight(HELMET, [mon("beedrill", ["u turn"]), IN], [1])
    t.said(r, "is hurt by")
    t.said(r, "sent out LITTEN")


@check("u-turn/helmet life orb", "Life Orb and Rocky Helmet both act on one U-turn")
def both_items(t):
    # The orb takes 14 of its 140 HP and the helmet 23, so 36 is not enough.
    for hp, falls in ((36, True), (38, False)):
        r = pivot(t, mon("beedrill", ["u turn"], item="life orb", hp=hp), HELMET)
        times(t, r, "is hurt by", 1)
        times(t, r, "BEEDRILL fainted!", int(falls))


@check("u-turn/helmet barbs", "Iron Barbs and Rocky Helmet both act on one U-turn")
def both_hurt(t):
    r = pivot(t, mon("beedrill", ["u turn"]), mon("ferrothorn", ["splash"], ability="iron barbs", item="rocky helmet"))
    times(t, r, "Rocky Helmet", 1)
    times(t, r, "Iron Barbs", 1)


@check("u-turn/helmet faint", "A U-turn user the helmet knocks out does not come back")
def faints(t):
    r = pivot(t, mon("beedrill", ["u turn"], hp=5), HELMET)
    times(t, r, "BEEDRILL fainted!", 1)
    t.silent(r, "went back to")


@check("u-turn/helmet substitute", "A Substitute's hit does not set off the helmet")
def substitute(t):
    r = pivot(t, mon("beedrill", ["splash", "u turn"]), mon("snorlax", ["substitute"], item="rocky helmet"), turns=(1, 2, 1))
    t.said(r, "went back to")
    t.silent(r, "is hurt by")


def once(number, title, line, foe, user=None):
    @check("u-turn/once " + number, title)
    def run(t):
        times(t, pivot(t, user or mon("beedrill", ["u turn"]), foe), line, 1)


once("weak armor", "Weak Armor goes off once for a U-turn", "lowered its Defense", mon("onix", ["splash"], ability="weak armor"))
once("weak armor faint", "Weak Armor goes off once when Life Orb takes the U-turn user", "lowered its Defense",
     mon("onix", ["splash"], ability="weak armor"), mon("beedrill", ["u turn"], item="life orb", hp=5))
once("rattled", "Rattled goes off once for a U-turn", "Rattled", mon("snorlax", ["splash"], ability="rattled"))
once("toxic debris", "Toxic Debris lays one layer for a U-turn", "Poison spikes were scattered", mon("glimmora", ["splash"], ability="toxic debris"))


def fails(number, title, move, move_in, foe_moves, shows, user, **kw):
    @check("u-turn/fresh " + number, title)
    def run(t):
        r = pivot(t, user, mon("snorlax", foe_moves), [1], bench=mon(move_in, ["splash", move]), **kw)
        t.said(r, move_in.upper() + "!")
        t.said(r, "But it failed!")
        t.silent(r, shows)


for foe_move, shows in (("encore", "received an encore"), ("disable", "was disabled")):
    for move, user, bench in (("u turn", "ninjask", "scizor"), ("volt switch", "jolteon", "magneton"), ("parting shot", "liepard", "purrloin")):
        fails(f"{foe_move} {move}", f"{foe_move.title()} fails on a Pokemon that {move.title()} has just brought in", move,
              bench, [foe_move], shows, mon(user, [move]), turns=(1,))


@check("u-turn/fresh choice", "Volt Switch does not lock the incoming Choice Scarf holder")
def choice(t):
    r = pivot(t, mon("jolteon", ["volt switch"]), mon("snorlax", ["splash"]),
              bench=mon("magneton", ["splash", "volt switch"], item="choice scarf"), turns=(1, 1))
    t.said(r, "MAGNETON used Splash!")


@check("u-turn/fresh later", "Encore still works on the incoming Pokemon once it has moved")
def later(t):
    r = pivot(t, mon("ninjask", ["u turn"]), mon("snorlax", ["splash", "encore"]), [1, 1, 2],
              bench=mon("scizor", ["splash", "u turn"]), turns=(1, 1, 1))
    t.said(r, "received an encore")


@check("u-turn/helmet double", "In a double battle the helmet hurts the U-turn user, not its partner")
def double(t):
    r = t.fight([mon("beedrill", ["u turn"]), mon("snorlax", ["splash"]), IN], [HELMET, HELMET], [(1, 1)], [1],
                doubles=True, trainer=True, ally_script=[1], foe2_script=[1])
    times(t, r, "BEEDRILL is hurt by", 1)
    times(t, r, "is hurt by", 1)
    t.said(r, "went back to")
