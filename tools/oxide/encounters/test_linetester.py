"""The line tester (docs/oxide/line-tester.md): checks 2, 3 and 6 of its
version 1, and what they rest on.

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_linetester

Check 2: the page's AI odds are plplan.ai_distribution's, mixed over the
turn's Quick Claw rolls, in every position of a test line (Quick Claws
included). Check 3: the page's overview of a turn is the simulator's own
enumeration (turn_outcomes), and following an outcome plays an exact roll
inside its band, the one picked, the band's worst or one drawn, never the
band's stand-in. Check 6: a pinned check plays as pinned and the rest are
drawn at their real odds. Beside them: every check is labelled with its
Pokemon and move, the pass-throughs change nothing the planner finds, a
saved line reloads to the same tree, and a trainer read from a branch is
the trainer the tree has. The test line is Ian's Gardenia six of
2026-10-13 against Gardenia, built from records so that it does not hang on
where the encounter tables put each catch. Lines go to a folder of their
own, removed at the end. About a minute.
"""
import collections
import json
import math
import os
import random
import shutil
import sys
import tempfile
from unittest import mock

from ..balance import fightsim as fs
from ..balance import kept_boxes
from ..balance import perfectline
from ..balance import plplan
from ..balance import plteam
from . import calcodds
from . import linetester as lt

SIX = [("SPECIES_TSAREENA", ["Razor Leaf", "Rapid Spin", "Double Kick", "Taunt"]),
       ("SPECIES_CARBINK", ["Reflect", "Ancient Power", "Draining Kiss", "Rock Throw"]),
       ("SPECIES_NUZLEAF", ["Fake Out", "Silver Wind", "Snarl", "Bullet Seed"]),
       ("SPECIES_GOLBAT", ["Dual Wingbeat", "Leech Life", "Bite", "Poison Sting"]),
       ("SPECIES_BRELOOM", ["Bullet Seed", "Mach Punch", "Headbutt", "Leech Seed"]),
       ("SPECIES_CORVISQUIRE", ["Dual Wingbeat", "Drill Peck", "Steel Wing", "Taunt"])]


# The six's held items, pinned so the seeded test line does not move when
# the item census does. They are the scorer's own items for Gardenia's split
# before 2026-10-22, when the census stopped counting the unused Oreburgh
# house's Hard Stone: with the census's new items the line no longer
# reached a paralysis or a confusion roll, which the label check needs. The
# test is of the line tester, so an item the census no longer gives there
# does no harm.
HELD = ["Miracle Seed", "Hard Stone", None, "Sitrus Berry", "Sitrus Berry", "Sitrus Berry"]


def setup():
    """Ian's six at a reading's level 26, Hardy, IVs of 15, each species'
    first ability, and the held items above."""
    blob = fs.calc.blob()["poks"]
    recs = []
    for const, moves in SIX:
        name = plteam.species_name(const)
        recs.append(plteam.record(const, 26, "Hardy", blob[name]["abilities"]["0"], 15, moves))
    return {"source": "records", "fight": "gardenia", "variant": 0, "records": recs,
            "moves": [m for _c, m in SIX], "held": list(HELD), "lead": 0, "level": 26, "label": "test line"}


def menu_actions(line, nid):
    v = lt.menu(line.node(nid).b)
    return ([["move", m["name"]] for m in v["moves"] if m["ok"]]
            + [["switch", s["index"]] for s in v["switches"]])


def play(line, nid, action, pins, seed, rng):
    """Line.play, choosing any replacement it asks for at random."""
    pins = dict(pins)
    while True:
        out = line.play(nid, action, pins, seed)
        if "needs" not in out:
            return out["node"]
        pins[out["needs"]["key"]] = rng.choice(out["needs"]["options"])["index"]


def build_line(rng):
    """The test line: random actions from the menu for six turns, then a
    position set by hand with a Quick Claw on every Pokemon, played on with
    random actions for fourteen turns, so the AI's odds are mixed over four
    rolls in most of its positions; and two branches from the start set by
    hand, a confused Pokemon at +2 Attack and a paralysed one, each using
    its moves."""
    line = lt.Line(setup(), name="test-line")
    nid = 0
    for _t in range(6):
        nid = play(line, nid, rng.choice(menu_actions(line, nid)), {}, rng.randrange(1 << 30), rng)
    b = line.node(nid).b
    claws = {"item": "Quick Claw"}
    edits = {"player": {"mons": {str(i): claws for i in range(len(b.p.mons))}},
             "trainer": {"mons": {str(i): claws for i in range(len(b.b.mons))}}}
    nid = line.set_position(nid, edits)["node"]
    for _t in range(14):
        if lt.finished(line.node(nid).b):
            break
        nid = play(line, nid, rng.choice(menu_actions(line, nid)), {}, rng.randrange(1 << 30), rng)
    # Two branches from the start set by hand, as Ian's Gardenia questions
    # were: Nuzleaf confused at +2 Attack, in front of Solrock, which it
    # outspeeds and whose Zen Headbutt cannot touch it, so it acts while
    # confused; and a paralysed Breloom; each played on for three turns.
    for edits in ({"player": {"active": 2, "mons": {"2": {"confused": 4, "stages": {"atk": 2}}}}},
                  {"player": {"active": 4, "mons": {"4": {"status": "par"}}}}):
        nid = line.set_position(0, edits)["node"]
        for _t in range(3):
            if lt.finished(line.node(nid).b):
                break
            moves = [a for a in menu_actions(line, nid) if a[0] == "move"]
            nid = play(line, nid, rng.choice(moves), {}, rng.randrange(1 << 30), rng)
    return line


def check_ai_odds(results, line):
    """Check 2: in every position, the odds the page shows are
    ai_distribution's at each Quick Claw roll, mixed by that roll's
    chance."""
    bad, mixed, positions = [], 0, 0
    for nid, n in line.nodes.items():
        b = n.b
        if lt.finished(b):
            continue
        positions += 1
        v = line.view(nid)
        shown = dict(v["ai"]["odds"])
        want = collections.defaultdict(float)
        cases = plplan.quick_outcomes(b)
        for (quick, pq), case in zip(cases, v["ai"]["by_quick"]):
            c = plplan.clone(b)
            c.quick = quick
            dist = [(lt.ai_label(c, a), p) for a, p in plplan.ai_distribution(c)]
            for lab, p in dist:
                want[lab] += pq * p
            if case["quick"] != quick or abs(case["p"] - pq) > 1e-12 or \
                    {k: round(p, 12) for k, p in case["odds"]} != {k: round(p, 12) for k, p in dist}:
                bad.append((nid, "case", quick))
        mixed += len(cases) > 1
        if shown.keys() != want.keys() or any(abs(shown[k] - want[k]) > 1e-12 for k in want) \
                or abs(sum(shown.values()) - 1) > 1e-9:
            bad.append((nid, shown, dict(want)))
    results.append(("check 2: the page's AI odds are ai_distribution's mixed over the Quick Claw rolls, "
                    "in every position of the test line",
                    not bad and positions >= 15 and mixed >= 8,
                    f"{positions} positions, {mixed} with Quick Claw rolls to mix; differences {bad[:2]}"))


def check_overview(results, line):
    """Check 3, first half: each overview is turn_outcomes' own merged
    positions, with their chances, for every Quick Claw roll and AI choice,
    for every action in the menu of every position."""
    bad, compared, actions = [], 0, 0
    for nid, n in line.nodes.items():
        b = n.b
        if lt.finished(b):
            continue
        for action in menu_actions(line, nid):
            actions += 1
            lines = line.overview(nid, action)
            key = lt._mix(line.name, nid, "overview")
            got = collections.defaultdict(dict)
            for ln in lines:
                k = (tuple(sorted(ln["quick"].items())), ln["ai"])
                got[k][ln["out"]["merge"]] = (round(ln["p"], 12), round(ln["chance"], 12), lt.fingerprint(ln["out"]["c"]))
            want = collections.defaultdict(dict)
            a = lt.resolve_action(b, action)
            for quick, pq in plplan.quick_outcomes(b):
                c0 = plplan.clone(b)
                c0.quick = quick
                for aa, pa in plplan.ai_distribution(c0):
                    k = (tuple(sorted(quick.items())), lt.ai_label(c0, aa))
                    for c, p in plplan.turn_outcomes(c0, a, aa, key):
                        want[k][plplan.merge_key(c)] = (round(p, 12), round(pq * pa * p, 12), lt.fingerprint(c))
                    compared += 1
            total = sum(ln["chance"] for ln in lines)
            if got != want or abs(total - 1) > 1e-9:
                bad.append((nid, action))
            view = line.overview_view(nid, action)
            if [round(o["chance"], 12) for o in view] != [round(ln["chance"], 12) for ln in lines]:
                bad.append((nid, action, "view"))
    results.append(("check 3: the overview of every action in every position is turn_outcomes' own "
                    "enumeration, each outcome's chance its Quick Claw roll's times the AI's odds times its own",
                    not bad and compared >= 150, f"{actions} actions, {compared} enumerations compared; "
                                                 f"differences {bad[:3]}"))


def _band_events(ln):
    d = ln["out"]["dice"]
    for rec in d.notes:
        if rec["method"] == "roll" and rec["event"] is not None and "groups" in (rec.get("rolls") or {}):
            band = rec["rolls"]["groups"][d.picked[rec["event"]]]
            yield rec, band


def check_follow(results, line, rng):
    """Check 3, second half: following an outcome plays an exact roll inside
    its band (the one picked, the band's worst for Ian, or one drawn), lands
    in that outcome with its chance, and where the roll's damage differs from
    the band's stand-in the position does too."""
    cases = bad = exact = 0
    notes = []
    for nid in list(line.nodes):
        b = line.node(nid).b
        if lt.finished(b):
            continue
        for action in menu_actions(line, nid)[:4]:
            for i, ln in enumerate(line.overview(nid, action)):
                bands = list(_band_events(ln))
                if not bands or len(bands) > 1:
                    continue
                rec, band = bands[0]
                dmg = rec["rolls"]["dmg"]
                if len({dmg[r] for r in band}) < 2:
                    continue
                victim = rec["rolls"]["victim"]
                worst = (max if victim == "p" else min)(band, key=lambda r: (dmg[r], r))
                stand_in = band[len(band) // 2]
                pick = next((r for r in band if dmg[r] != dmg[stand_in]), band[0])
                for mode, rolls, want in (("worst", {}, worst), ("draw", {}, None), ("worst", {rec["key"]: pick}, pick)):
                    out = line.follow(nid, action, i, mode, rolls, seed=rng.randrange(1 << 30))
                    while "needs" in out:
                        pins = dict(out["pins"], **{out["needs"]["key"]: out["needs"]["options"][0]["index"]})
                        out = line.play(nid, action, pins, out["seed"], followed=out["followed"])
                    node = line.node(out["node"])
                    cases += 1
                    played = next((ch for ch in node.checks if ch["key"] == rec["key"]), None)
                    ok = (played is not None and played["outcome"] in band and played["how"] == "pinned"
                          and (want is None or played["outcome"] == want)
                          and node.outcome == i and abs(node.chance - ln["chance"]) < 1e-12)
                    # The stand-in's position is the overview's: where only this
                    # hit moved the victim's HP there, it moves it by the exact
                    # roll's damage here.
                    if ok and played is not None:
                        r = played["outcome"]
                        side0 = b.p if victim == "p" else b.b
                        rep = ln["out"]["c"]
                        idx = next(j for j, m in enumerate(side0.mons) if m.species == rec["rolls"]["victim_name"]
                                   and m is side0.cur())
                        before = side0.mons[idx].hp
                        rep_hp = (rep.p if victim == "p" else rep.b).mons[idx].hp
                        new_hp = (node.b.p if victim == "p" else node.b.b).mons[idx].hp
                        if before - rep_hp == min(before, dmg[stand_in]):
                            ok = before - new_hp == min(before, dmg[r])
                            if dmg[r] != dmg[stand_in]:
                                exact += 1
                    if not ok:
                        bad += 1
                        notes.append((nid, action, i, mode, played and played["outcome"], want))
                if cases >= 45:
                    break
            if cases >= 45:
                break
        if cases >= 45:
            break
    results.append(("check 3: following an outcome plays an exact roll in its band (picked, the worst for "
                    "Ian, or drawn), lands in that outcome, and never plays the band's stand-in",
                    not bad and cases >= 30 and exact >= 10,
                    f"{cases} follows, {exact} with a roll whose damage differs from the stand-in's; "
                    f"failures {notes[:3]}"))


def _tally(line, nid, action, pins, runs, seed0):
    """Each check's outcomes over many plays of one turn, by run_turn as
    Line.play runs it: ({key: Counter of outcomes}, {key: (odds, label)},
    {key: Counter of the AI's choices by name})."""
    counts = collections.defaultdict(collections.Counter)
    named = collections.defaultdict(collections.Counter)
    odds = {}
    b = line.node(nid).b
    pins = dict(pins, **{"replace|p#0": 1, "replace|p#1": 2})
    for s in range(runs):
        _c, p = lt.run_turn(b, action, pins, seed0 + s)
        for ch in p.checks:
            if ch["kind"] == "replacement":
                continue
            counts[ch["key"]][ch["outcome"]] += 1
            if ch["kind"] == "ai":
                named[ch["key"]][ch["value"]] += 1
            odds.setdefault(ch["key"], (ch["probs"], ch["label"]))
    return counts, odds, named


def _at_odds(counts, odds, runs_min=200):
    """The checks whose outcomes stray from their odds: each outcome's count
    within 4.5 standard deviations of its expectation (and a chi-square under
    its 99.99th percentile for a sixteen-way roll)."""
    off = []
    for key, c in counts.items():
        n = sum(c.values())
        probs, label = odds[key]
        if n < runs_min:
            continue
        if len(probs) >= 8:
            chi = sum((c.get(i, 0) - n * p) ** 2 / (n * p) for i, p in enumerate(probs) if p > 0)
            if chi > 45:          # 15 degrees of freedom: 99.99th percentile about 44.3
                off.append((label, round(chi, 1)))
            continue
        for i, p in enumerate(probs):
            sd = math.sqrt(n * p * (1 - p)) or 1
            if abs(c.get(i, 0) - n * p) > 4.5 * sd + 1:
                off.append((label, i, c.get(i, 0), round(n * p, 1)))
    return off


def check_pins(results, line):
    """Check 6: a turn played many times with nothing pinned draws each
    check at its odds; with a critical hit, a damage roll or the AI's move
    pinned, that check never varies and the others still do."""
    action = ["move", "Razor Leaf"]
    counts, odds, named = _tally(line, 0, action, {}, 3000, 1)
    off = _at_odds(counts, odds)
    tested = [odds[k][1] for k, c in counts.items() if sum(c.values()) >= 200]
    results.append(("check 6: with nothing pinned, each check of a turn played 3000 times comes up at its odds",
                    not off and len(tested) >= 4, f"{len(tested)} checks tested: {tested}; off {off[:3]}"))
    crit = next(k for k in counts if k.startswith("p0|Razor Leaf|move|good:crit"))
    roll = next(k for k in counts if k.startswith("p0|Razor Leaf|move|roll"))
    report, ok = [], True
    for name, pins, key in (("a critical hit", {crit: 1}, crit), ("a damage roll", {roll: 3}, roll),
                            ("the AI's move", {"ai|choice#0": "Zen Headbutt"}, "ai|choice#0")):
        c, o, nm = _tally(line, 0, action, pins, 400, 50000)
        # A check that some plays do not make (no damage roll where a critical
        # hit knocks out with every roll) is held if it never varies where made.
        made = sum(c[key].values())
        if key == "ai|choice#0":
            held = dict(nm[key]) == {"Zen Headbutt": 400}
        else:
            held = set(c[key]) == {pins[key]} and made >= 300
        varying = [o[k][1] for k in c if k != key and len(c[k]) > 1]
        ok = ok and held and len(varying) >= 1
        report.append(f"{name}: {'held' if held else 'VARIED'} in the {made} plays that made it, "
                      f"still varying: {varying}")
    results.append(("check 6: a pinned critical hit, damage roll or AI move never varies over 400 plays, while "
                    "the turn's other checks still do", ok, "; ".join(report)))


def check_hits_apart(results, line):
    """Each hit of a move that hits several times rolls its own damage when
    a turn is played, as the game does (Ian, 2026-10-21): over 600 plays of
    Breloom's Bullet Seed into Cherrim, every hit that lands is a roll
    check of its own, the hits' rolls differ as often as independent rolls
    do, and each roll comes up at its odds. A pin on one hit holds that hit
    alone; a pin on the move's rolls (its key ending "#*") holds every hit.
    The overview keeps one roll a band, as turn_outcomes does (check 3)."""
    nid = line.set_position(0, {"player": {"active": 4}, "trainer": {"active": 1}})["node"]
    b = line.node(nid).b
    action = ["move", "Bullet Seed"]
    sig = "p4|Bullet Seed|move|roll:"
    pins = {"replace|p#0": 0, "replace|p#1": 1}

    def hit_rolls(extra, seed):
        _c, p = lt.run_turn(b, action, dict(pins, **extra), seed)
        return [ch["outcome"] for ch in p.checks if ch["key"].startswith(sig)]
    runs = [hit_rolls({}, 70000 + s) for s in range(600)]
    several = [r for r in runs if len(r) >= 2]
    differ = sum(len(set(r)) > 1 for r in several)
    counts = collections.Counter(x for r in runs for x in r)
    n = sum(counts.values())
    chi = sum((counts.get(i, 0) - n / 16) ** 2 / (n / 16) for i in range(16)) if n else 999
    # Two independent rolls of 16 differ 15 times in 16; three or more, more often still.
    ok = len(several) >= 400 and differ >= 0.85 * len(several) and chi <= 45
    one = [hit_rolls({sig + "#1": 5}, 80000 + s) for s in range(200)]
    held_one = all(r[1] == 5 for r in one if len(r) >= 2) and len({r[0] for r in one if r}) > 4
    every = [hit_rolls({sig + "#*": 5}, 90000 + s) for s in range(200)]
    held_all = all(set(r) == {5} for r in every if r) and sum(1 for r in every if len(r) >= 2) >= 100
    results.append(("each hit of a move of several hits rolls its own damage in play, at its odds; a pin holds "
                    "one hit, or every hit with #*", ok and held_one and held_all,
                    f"{len(several)} of 600 plays with several hits, their rolls differing in {differ}; chi-square "
                    f"{chi:.1f} over {n} rolls; one hit pinned held: {held_one}; every hit pinned held: {held_all}"))


def check_labels(results, line):
    """Every check of every turn in the line names its Pokemon, and its
    move where it belongs to one; a check of the field says so."""
    bad, seen, kinds = [], 0, set()
    for n in line.nodes.values():
        b = line.nodes[n.parent].b if n.parent is not None else n.b
        mons = {m.key: m for m in b.p.mons + b.b.mons + n.b.p.mons + n.b.b.mons}
        moves = {mv.name for m in mons.values() for mv in m.moves}
        for ch in n.checks:
            seen += 1
            kinds.add(ch["kind"])
            label = ch.get("label") or ""
            who = ch.get("who")
            if not label:
                bad.append(("empty", ch["key"]))
                continue
            if who in mons:
                if mons[who].species not in label:
                    bad.append((ch["key"], label))
                parts = ch["key"].split("|")
                if len(parts) >= 3 and parts[1] in moves and parts[1] not in label:
                    bad.append((ch["key"], label))
            elif not label.startswith(("Speed tie", "End of turn", "This turn")):
                bad.append((ch["key"], label))
    results.append(("every check of the test line is labelled with its Pokemon, and its move where it has one",
                    not bad and seen >= 60 and {"paralysis", "confusion", "confusion roll"} <= kinds, f"{seen} checks of {len(kinds)} kinds ({', '.join(sorted(kinds))}); "
                                            f"unlabelled {bad[:3]}"))


def check_pass_through(results, line):
    """The wrappers that label the checks change nothing the planner finds:
    turn_outcomes gives the same positions with them and without."""
    same, tried = True, 0
    for nid in list(line.nodes)[:6]:
        b = line.node(nid).b
        if lt.finished(b):
            continue
        for action in menu_actions(line, nid)[:3]:
            a = lt.resolve_action(b, action)
            c0 = plplan.clone(b)
            c0.quick = {}
            aa = plplan.ai_distribution(c0)[0][0]
            lt.uninstall()
            try:
                without = [(plplan.merge_key(c), p, lt.fingerprint(c)) for c, p in plplan.turn_outcomes(c0, a, aa, 5)]
            finally:
                lt.install()
            with_ = [(plplan.merge_key(c), p, lt.fingerprint(c)) for c, p in plplan.turn_outcomes(c0, a, aa, 5)]
            same = same and without == with_
            tried += 1
    results.append(("the labelling pass-throughs change nothing turn_outcomes finds", same and tried >= 10,
                    f"{tried} turns"))


def check_reload(results, line):
    """A saved line reloads to the same tree: every position replayed from
    its checks' recorded outcomes is the position saved."""
    path = line.save()
    again, diffs = lt.load(path)
    same = len(again.nodes) == len(line.nodes) and all(
        lt.fingerprint(again.nodes[k].b) == lt.fingerprint(line.nodes[k].b) for k in line.nodes)
    text = again.transcript()
    results.append(("a saved line reloads to the same tree, and exports as a transcript",
                    not diffs and same and text.count("turn ") >= 10,
                    f"{len(line.nodes)} positions, differences {diffs[:2]}"))


def check_calc_route(results, line):
    """What the calculator's Fight button sends becomes the same battle: its
    sets as records keeping their IVs and EVs, against the fight its trainer
    id names, a rival's id naming its own variant."""
    from ..balance import data as bdata
    blob = fs.calc.blob()["poks"]
    held = [m.item for m in line.node(0).b.p.mons]
    party = []
    for (const, moves), item in zip(SIX, held):
        name = plteam.species_name(const)
        party.append({"species": name, "level": 26, "nature": "Hardy", "ability": blob[name]["abilities"]["0"],
                      "item": item, "moves": moves, "ivs": {k: 15 for k in ("hp", "at", "df", "sa", "sd", "sp")},
                      "evs": {k: 0 for k in ("hp", "at", "df", "sa", "sd", "sp")}})
    gardenia = next(f for f in bdata.fights()["fights"] if f["key"] == "gardenia")
    s = lt.setup_from_calc({"party": party, "trainer": {"tr_id": gardenia["tr_ids"][0]}})
    calc_line = lt.Line(s, name="test-calc")
    a, b = calc_line.node(0).b, line.node(0).b
    same = all((x.species, x.maxhp, x.stats, x.ability, x.item, [m.name for m in x.moves])
               == (y.species, y.maxhp, y.stats, y.ability, y.item, [m.name for m in y.moves])
               for x, y in zip(a.p.mons + a.b.mons, b.p.mons + b.b.mons))
    rivals = [f for f in bdata.fights()["fights"] if len(f["tr_ids"]) > 1]
    variants = all(lt.fight_of_trainer(t) == (f["key"], i) for f in rivals[:4] for i, t in enumerate(f["tr_ids"]))
    results.append(("the calculator's party and trainer id make the same battle as the records, and a rival's id "
                    "names its own variant", same and s["fight"] == "gardenia" and variants and len(rivals) >= 2,
                    f"{len(rivals)} fights with variants"))


def check_calc_odds(results, line):
    """The Calc tab's View % (calcodds.py): at the opening of the test line it
    gives the Battle tab's own odds, and it moves with what the page changes.
    Gardenia's Solrock against a Golbat pins what upstream's evaluator never
    read: a spent move, HP and Speed."""
    from ..balance import data as bdata
    gardenia = next(f for f in bdata.fights()["fights"] if f["key"] == "gardenia")
    b = line.node(0).b
    me, foe = b.p.cur(), b.b.cur()
    ev = {k: 0 for k in ("hp", "at", "df", "sa", "sd", "sp")}
    party = lt.setup_from_calc({"party": [{"species": me.species, "level": me.level, "nature": "Hardy",
                                          "ability": me.ability, "item": me.item, "moves": [m.name for m in me.moves],
                                          "ivs": {k: 15 for k in ev}, "evs": ev}],
                                "trainer": {"tr_id": gardenia["tr_ids"][0]}})["records"]
    lead = calcodds._fight(gardenia["tr_ids"][0])["party"][b.b.active]
    names = {"atk": "at", "def": "df", "spa": "sa", "spd": "sd", "spe": "sp"}
    stages = [{names[k]: v for k, v in m.stages.items() if k in names} for m in (me, foe)]
    page = {"trainer": {"tr_id": gardenia["tr_ids"][0], "sub_index": b.b.active},
            "foe": dict(lead, hp=foe.hp, boosts=stages[1]), "player": dict(party[0], hp=me.hp, boosts=stages[0]),
            "field": {"weather": b.weather or ""}, "first_turn": True, "bench": len(b.p.mons) - 1}
    here = calcodds.odds(page)
    shown = {m["move"]: m["p"] for m in here["moves"]}
    shown.update(here["other"])
    want, _parts = lt.ai_odds(b)
    same = all(abs(shown.get(k, 0) - want.get(k, 0)) < 1e-9 for k in set(shown) | set(want))
    results.append(("the Calc tab's View % gives the Battle tab's odds for the same position", same,
                    f"{shown}, {want}" if not same else f"{foe.species} against {me.species}"))

    fight = calcodds._fight(gardenia["tr_ids"][0])["party"]
    slot = next(i for i, m in enumerate(fight) if m["species"] == "Solrock")
    base = {"trainer": {"tr_id": gardenia["tr_ids"][0], "sub_index": slot}, "foe": dict(fight[slot]),
            "player": {"species": "Golbat", "level": 26, "ability": "Inner Focus",
                       "moves": ["Wing Attack", "Bite", "Confuse Ray", "Absorb"]},
            "field": {"weather": "Sun"}, "first_turn": True}

    def ask(**kw):
        return {m["move"]: m["p"] for m in calcodds.odds(dict(base, **kw))["moves"]}
    plain, spent = ask(), ask(spent=["Stealth Rock"])
    hurt = ask(player=dict(base["player"], hp=30))
    fast = ask(foe=dict(base["foe"], boosts={"sp": 2}))
    results.append(("View % moves with a spent move, the player's HP and the trainer's Speed",
                    plain["Stealth Rock"] > 0 and spent["Stealth Rock"] == 0 and hurt != plain and fast != plain
                    and abs(sum(spent.values()) - 1) < 1e-9, f"{plain}"))
    double = next(i for i, t in bdata.oxide_trainers().items() if t.get("battle_type") == "Doubles" and len(t["party"]) > 1)
    try:
        calcodds.odds(dict(base, trainer={"tr_id": double, "sub_index": 0}))
        refused = ""
    except lt.Refused as exc:
        refused = str(exc)
    results.append(("View % says it leaves out double battles", "double battle" in refused, refused))


def check_branch(results):
    """A trainer read from a branch with git show: here the tree's own
    commit, so the fight must come out as the tree's own."""
    recs = setup()["records"]
    here = lt.prepare_fight("gardenia", recs)
    there = lt.prepare_fight("gardenia", recs, branch="HEAD")
    keys = here["variants"][0][0]
    same = keys == there["variants"][0][0] and all(
        here["st"]["pokemon"][k] == there["st"]["pokemon"][k] and here["st"]["moves"][k] == there["st"]["moves"][k]
        for k in keys) and here["variants"][0][1] == there["variants"][0][1]
    results.append(("a trainer read from a branch (here HEAD) comes out as the tree's own",
                    same, f"{len(keys)} Pokemon"))


def check_test_trainer(results):
    """The Test Trainer (testtrainer.py) in a fight's place: the battle takes
    its team as it stands and keeps it, so a later edit changes only the next
    battle; the calculator's Fight button finds the place by itself."""
    from . import calc_trainers as ct, testtrainer
    root = lt.bdata.ROOT
    testtrainer.copy(root, "leader_gardenia")
    recs, TEST = setup()["records"], ct.TEST_BRANCH
    here = lt.prepare_fight("gardenia", recs)
    there = lt.prepare_fight("gardenia", recs, TEST, lt.test_team(TEST))
    species = lambda line: [m.species for m in line.node(0).b.b.mons]
    results.append(("the Test Trainer on a copy of Gardenia's team fights as Gardenia does",
                    here["variants"][0][1] == there["variants"][0][1] and all(
                        here["st"]["pokemon"][a] == there["st"]["pokemon"][b]
                        for a, b in zip(here["variants"][0][0], there["variants"][0][0])), ""))
    team = testtrainer.state(root)["data"]
    team["party"] = team["party"][:2]
    testtrainer.save(root, team)
    party = [{"species": r["species"], "level": r["level"], "nature": r["nature"], "ability": r["ability"],
              "moves": r["moves"], "ivs": r["ivs"], "evs": r["evs"]} for r in recs]
    made = lt.setup_from_calc({"party": party, "trainer": {"tr_id": ct.TEST_ID}})
    line = lt.Line(made, name="test-trainer")
    team["party"] = team["party"][:1]
    testtrainer.save(root, team)
    replayed = lt.Line(json.loads(json.dumps(line.setup)), name="test-trainer-again")
    fresh = lt.Line(dict(line.setup, test_team=lt.test_team(TEST)), name="test-trainer-fresh")
    results.append(("a battle keeps the team it began with, and the next one takes the edit",
                    made["fight"] == "gardenia" and len(species(line)) == 2 and species(replayed) == species(line)
                    and len(species(fresh)) == 1, f"{species(line)} then {species(fresh)}"))
    testtrainer.save(root, dict(team, party=team["party"] * 2, double_battle=True))
    try:
        lt.test_team(TEST)
        doubles = "played"
    except lt.Refused as exc:
        doubles = str(exc)
    results.append(("a double battle is refused with its reason", "singles only" in doubles, doubles))


def check_full_box(results):
    """A blind trial's box is the reading's catches with what the reading
    leaves out: every stone and held-item evolution in reach by the split,
    TMs and tutors, and none that come later. Cyrus 2's box 2 is the one Ian
    found short."""
    old, new = lt.reading_box("cyrus_2", 2), lt.full_box("cyrus_2", 2)
    split = new["split"]
    late = [f"{r['label']}: {it}" for r in new["records"] for it in r["evolved_with"]
            if not lt.bpool.reachable(0, it, split)]
    late += [f"{r['label']}: {why}" for r in new["records"] for why in r["how_moves"].values()
             if why.startswith(("TM", "HM")) and not lt.copies(split)["ITEM_" + why]]
    lost = []
    for r in old["records"]:
        mine = [n for n in new["records"] if n["catch"] == r["catch"]]
        if not mine or set(r["moves"]) - set().union(*(n["moves"] for n in mine)):
            lost.append(r["label"])
    stages = {r["label"] for r in new["records"] if not r["held"]}
    held = {r["label"] for r in new["records"] if r["held"]}
    want = {"Ludicolo", "Nidoking", "Shiftry", "Florges", "Togekiss", "Honchkrow", "Steelix"}
    results.append(("a blind trial's box adds the evolutions, TMs and tutors in reach and loses no catch or move",
                    not late and not lost and want <= stages and not {"Lombre", "Onix", "Murkrow"} & stages
                    and {"Lombre", "Onix", "Murkrow"} <= held
                    and any(w == "tutor" for r in new["records"] for w in r["how_moves"].values()),
                    f"{len(new['records'])} Pokemon; late {late[:3]}; lost {lost[:3]}; missing {sorted(want - stages)}"))
    # Each catch has the ability it rolled (Ian, 2026-12-25), the same one in
    # the reading's box and in the blind trial's.
    rolled = {(r["catch"], r["species"]): r["ability"] for r in old["records"]}
    other = [r["label"] for r in new["records"] if rolled.get((r["catch"], r["species"]), r["ability"]) != r["ability"]]
    second = [r["label"] for r in new["records"] if r["ability"] != fs.calc.blob()["poks"][r["species"]]["abilities"]["0"]]
    results.append(("both boxes give a catch the ability it rolled", not other and len(second) > 10,
                    f"{len(second)} of {len(new['records'])} with their second; {other[:3]}"))
    # And the nature and IVs it rolled (Ian, 2026-12-30), which the kept boxes
    # leave out.
    lt._BOXES.clear(), lt._FULL.clear()
    with mock.patch.object(lt.plgoal3, "ROLLS", True):
        mine, full = lt.reading_box("cyrus_2", 2), lt.full_box("cyrus_2", 2)
        view = lt.box_view(mine)["members"]
    lt._BOXES.clear(), lt._FULL.clear()
    born = {(r["catch"], r["caught"]): (r["nature"], r["ivs"]) for r in mine["records"]}      # a trade shares its place's
    off = [r["label"] for r in full["records"] if born[r["catch"], r["caught"]] != (r["nature"], r["ivs"])]
    results.append(("both boxes, and the page, give a catch the nature and IVs it rolled",
                    not off and len({n for n, _ivs in born.values()}) > 10 and [(m["nature"], m["ivs"]) for m in view] == list(born.values()),
                    f"{len(born)} catches; {off[:3]}"))
    # One Shiny Stone too many warns; two forms of one catch are refused.
    shiny = [r["label"] for r in new["records"] if "ITEM_SHINY_STONE" in r["evolved_with"]]
    n = lt.copies(split)["ITEM_SHINY_STONE"]
    recs = [r for r in new["records"] if r["label"] in shiny]
    warned = lt.party_warnings((recs * 3)[:n + 1], [[]] * (n + 1), split)
    by_catch = collections.defaultdict(list)
    for r in new["records"]:
        by_catch[r["catch"]].append(r["label"])
    two = next(v[:2] for v in by_catch.values() if len(v) > 1)
    try:
        lt.setup_from_reading({"slug": "cyrus_2", "seed": 2, "six": two, "blind": True})
        both = True
    except lt.Refused:
        both = False
    # Ian, 2026-12-24: a Sinistea can wait for the Leaf Stone, so the box has it
    # beside its Polteageist, with no Dusk Stone spent and no Polteageist move.
    tea = {r["label"]: r for r in lt.full_box("maylene", 3)["records"] if r["label"] in ("Sinistea", "Polteageist")}
    results.append(("a blind box offers a Pokemon held back before it evolves",
                    len(tea) == 2 and tea["Sinistea"]["catch"] == tea["Polteageist"]["catch"]
                    and tea["Sinistea"]["held"] and not tea["Polteageist"]["held"] and not tea["Sinistea"]["evolved_with"]
                    and not any("Polteageist" in w for w in tea["Sinistea"]["how_moves"].values()), f"{sorted(tea)}"))
    results.append(("a blind party warns past the stones there are, and takes one form of a catch",
                    bool(warned) and not both and not lt.party_warnings(recs[:1], [[]], split), f"{warned}; {two} refused: {not both}"))


def check_trade(results):
    """A trade that costs a Pokemon (Ian, 2026-12-25): Cynthia's box 2 offers
    Meloetta for its Finneon, in both kinds of box, and a party holding both
    sides, or Meloetta and Route 226's own catch, is refused."""
    said = {}
    for blind in (False, True):
        box = lt.box_view((lt.full_box if blind else lt.reading_box)("cynthia", 2))
        mel = next((m for m in box["members"] if m["species"] == "Meloetta"), None)
        for area in ("Route 218", "Route 226"):
            other = next(m["label"] for m in box["members"] if m["area"] == area and m is not mel)
            for six in ([mel["label"], other], [other, mel["label"]]):
                try:
                    lt.setup_from_reading({"slug": "cynthia", "seed": 2, "six": six, "blind": blind})
                except lt.Refused as exc:
                    said[blind, area, six[0] == other] = str(exc)
    alone = lt.setup_from_reading({"slug": "cynthia", "seed": 2, "six": ["Meloetta"], "blind": True})
    lt.build(alone)
    results.append(("Meloetta is offered for box 2's Finneon, and a party takes one side of the trade",
                    len(said) == 8 and mel["gives"] == {"species": "Finneon", "area": "Route 218"}
                    and mel["how"]["Relic Song"] == "in the trade" and list(mel["how"])[0] == "Relic Song",
                    "; ".join(sorted(set(said.values())))))


def check_capsules(results):
    """An Ability Capsule in the setup (Ian's Battle tab, 2026-12-29): each
    Pokemon can take its other regular ability, the battle and its reload
    field it, and a party with more swapped than the run has Capsules by then
    is warned about, never refused."""
    w, off = lt.Worker(), []
    for blind in (False, True):
        box = w.handle({"op": "box", "slug": "wake", "seed": 1, "blind": blind})
        for m in box["members"]:
            has = fs.calc.blob()["poks"][m["species"]]["abilities"]
            two = {has["0"], has.get("1") or has["0"]}
            barred = m["other"] is None and two - {m["ability"]} <= set(fs.NO_WEATHER_ABILITY)
            if not (barred or {m["ability"], m["other"]} == two) or not all(
                    box["abilities"].get(a) for a in (m["ability"], m["other"]) if a):
                off.append(m["label"])
    two, one, catches = [], next(m for m in box["members"] if not m["other"]), set()
    for m in box["members"]:
        if m["other"] and m["catch"] not in catches | {one["catch"]} and not m["gives"]:
            catches.add(m["catch"])
            two.append(m)
    results.append(("the setup screen gives each Pokemon's other regular ability, what both do, and the Capsules there are",
                    not off and len(two) > 10 and box["capsules"] == 1
                    and w.handle({"op": "box", "slug": "gardenia", "seed": 1})["capsules"] == 0,
                    f"{len(two)} catches of {len(box['members'])} Pokemon have two; wrong: {off[:3]}"))
    a, b = two[:2]
    req = {"op": "new", "source": "reading", "slug": "wake", "seed": 1, "six": [a["label"], b["label"], one["label"]],
           "blind": True}
    said, fields = {}, {}
    for swapped in ((), (a["label"],), (a["label"], b["label"])):
        out = w.handle(dict(req, swapped=swapped))
        line, diffs = lt.load(out["line"])
        fields[len(swapped)] = [m.ability for m in w.lines[out["line"]].node(0).b.p.mons]
        if diffs or [m.ability for m in line.node(0).b.p.mons] != fields[len(swapped)]:
            fields[len(swapped)] = f"reloads differently: {diffs}"
        said[len(swapped)] = [x for x in out["view"]["warnings"]["rules"] if "bility" in x]
    results.append(("a swapped Pokemon fights with its other ability, and the line reloads with it",
                    fields == {0: [a["ability"], b["ability"], one["ability"]], 1: [a["other"], b["ability"], one["ability"]],
                               2: [a["other"], b["other"], one["ability"]]}, str(fields)))
    early = w.handle({"op": "box", "slug": "gardenia", "seed": 1})
    first = next(m for m in early["members"] if m["other"])
    none = w.handle({"op": "party", "slug": "gardenia", "seed": 1, "six": [first["label"]], "swapped": [first["label"]]})
    results.append(("one more swapped than the Capsules there are is warned about, and a Pokemon with one ability is refused",
                    said[0] == said[1] == [] and said[2] == [f"Ability Capsule: {a['label']}, {b['label']} need 2, and there is 1 "
                                                             "by Wake's split"]
                    and none == {"refused": None, "warnings": [f"Ability Capsule: {first['label']} needs 1, and there are none "
                                                               "by Gardenia's split"]}
                    and refused(w, dict(req, swapped=[one["label"]])), f"{said[2]}; {none['warnings']}"))
    # The scorer's own six, which name a swap and a member without its TMs.
    others = {"Steelix": "Solid Rock", "Seaking": "Lightning Rod", "Umbreon": None}
    names = {"Steelix (Solid Rock by Capsule)": ("Steelix", True), "Steelix (Sturdy by Capsule)": None,
             "Seaking (Lightning Rod by Capsule) (spare TMs)": ("Seaking", True), "Umbreon (spare TMs)": ("Umbreon", False),
             "Umbreon": ("Umbreon", False), "Umbreon (Eevee held to 40)": None}
    kept, lt.READINGS = lt.READINGS, tempfile.mkdtemp(prefix="oxide-readings-test-")
    try:
        at = os.path.join(lt.READINGS, "some-run", "argo_1", "box3")
        os.makedirs(at)
        six = ["Steelix (Solid Rock by Capsule)", "Umbreon (spare TMs)"]
        with open(os.path.join(at, "result.json"), "w") as fh:
            json.dump({"run": "some-run", "winner": six, "moves": {x: [x[:7]] for x in six}, "items": {six[0]: "Leftovers"},
                       "chosen": [{"area": "Iron Island", "caught": "SPECIES_ONIX"},
                                  {"area": "Eterna City", "caught": "SPECIES_EEVEE"}]}, fh)
        recs = [{"label": "Steelix", "other": "Solid Rock", "area": "Iron Island", "caught": "SPECIES_ONIX"},
                {"label": "Umbreon", "other": None, "area": "Eterna City", "caught": "SPECIES_EEVEE"}]
        got = lt.latest_reading("argo_1", 3, recs)
        gone = lt.latest_reading("argo_1", 3, [dict(recs[0], other="Sturdy"), recs[1]])
        moved = lt.latest_reading("argo_1", 3, [dict(recs[0], area="Oreburgh Mine"), recs[1]])
        # what a quick re-read leaves: a six with a Pokemon gone, and one with a move gone
        fewer = lt.latest_reading("argo_1", 3, recs + [{"label": "Carbink", "other": None, "area": "Oreburgh Mine",
                                                        "caught": "SPECIES_CARBINK"}])
        with open(os.path.join(at, "result.json")) as fh:
            whole = json.load(fh)
        with open(os.path.join(at, "result.json"), "w") as fh:
            json.dump(dict(whole, lost=["Steelix's Curse"]), fh)
        less = lt.latest_reading("argo_1", 3, recs)
    finally:
        shutil.rmtree(lt.READINGS)
        lt.READINGS = kept
    results.append(("the scorer's six comes with the Capsules it spent, and only to the box whose catches they are",
                    {n: lt.boxed(n, others) for n in names} == names and gone is None and moved is None and got["six"] == ["Steelix", "Umbreon"]
                    and fewer is None and less is None
                    and got["swapped"] == ["Steelix"] and got["items"] == {"Steelix": "Leftovers"}
                    and got["moves"] == {"Steelix": ["Steelix"], "Umbreon": ["Umbreon"]}, str(got)))


def check_spent_item(results):
    """The item a Pokemon evolved holding is gone (src/evolution.c), so a
    Lopunny-Mega that took the only Fist Plate is not handed it to hold, and
    holding it by hand is warned about."""
    req = {"slug": "cyrus_2", "seed": 2, "six": ["Lopunny-Mega", "Florges"], "blind": True}
    me = lt.Line(lt.setup_from_reading(req)).nodes[0].b.p.mons[0]
    by_hand = lt.setup_from_reading(dict(req, items={"Lopunny-Mega": "Fist Plate"}))["party_warnings"]
    results.append(("an item an evolution used up is not held as well", me.item != "Fist Plate" and len(by_hand) == 1,
                    f"holds {me.item}; by hand: {by_hand}"))


def check_item_list(results):
    """A party picked by hand is offered every held item the player can have
    by the split, not only what the scorer hands out: at Gardenia it was
    three kinds of nineteen (Ian, 2026-12-29). Each is held and the battle
    opens; what the simulator can't play for it is warned about."""
    from . import helditems as h
    gardenia = lt.reading_box("gardenia", 1)
    offered = {x["name"] for x in gardenia["item_list"]}
    asked = {"Eviolite", "Absorb Bulb", "Quick Claw", "Bright Powder", "Focus Band", "Oran Berry", "Lum Berry",
             "Cheri Berry", "Sitrus Berry", "Magnet", "Draco Plate"}
    idle = {"Soothe Bell", "Everstone", "Exp. Share"} & offered
    results.append(("Gardenia's list holds the items the player can have by then, and none that does nothing in a battle",
                    asked <= offered and not idle, f"{len(offered)} kinds; missing {sorted(asked - offered)}, idle {sorted(idle)}"))
    short = [f"{s}: {sorted(set(h.scorers(s)) - set(h.stock(s)))}" for s in lt.bpool.SPLITS if set(h.scorers(s)) - set(h.stock(s))]
    fewer = [f"{b}: {i}" for a, b in zip(lt.bpool.SPLITS, lt.bpool.SPLITS[1:]) for i, n in h.stock(a).items() if h.stock(b).get(i, 0) < n]
    results.append(("every split's list holds all the scorer hands out, and never loses an item", not short and not fewer,
                    f"{[len(h.stock(s)) for s in lt.bpool.SPLITS]} kinds; {short} {fewer}"))
    six = [r["label"] for r in {r["catch"]: r for r in gardenia["records"] if not r.get("gives")}.values()][:6]
    bad, names = [], sorted(offered)
    for i in range(0, len(names), 6):
        held = dict(zip(six, names[i:i + 6]))
        setup = lt.setup_from_reading({"slug": "gardenia", "seed": 1, "six": six, "items": held})
        b = lt.build(setup)[4]
        bad += [f"{m.species} holds {m.item}, not {it}" for m, it in zip(b.p.mons, held.values()) if m.item != it]
        bad += [w for w in lt.rule_warnings(setup, b, gardenia["split"], gardenia["level"]) if any(it in w for it in held.values())]
        told = " ".join(lt.gap_warnings(b))
        bad += [f"{it}: warned {it in told}" for it in held.values() if (it in told) != (it in h.UNPLAYED)]
    results.append(("each of them is held when it is picked, with a warning only where the simulator leaves it out", not bad, str(bad)))
    over = lt.setup_from_reading({"slug": "gardenia", "seed": 1, "six": six[:2], "items": dict.fromkeys(six[:2], "Eviolite")})
    late = lt.setup_from_reading({"slug": "gardenia", "seed": 1, "six": six[:1], "items": {six[0]: "Leftovers"}})
    said = [[w for w in lt.rule_warnings(s, lt.build(s)[4], "Gardenia", gardenia["level"]) if it in w]
            for s, it in ((over, "Eviolite"), (late, "Leftovers"))]
    results.append(("two of the one Eviolite, or an item from a later split, is warned about", all(len(w) == 1 for w in said), str(said)))
    from ..balance import data as bdata
    zero = {k: 0 for k in ("hp", "at", "df", "sa", "sd", "sp")}
    fight = next(f for f in bdata.fights()["fights"] if f["key"] == "gardenia")
    b = lt.build(lt.setup_from_calc({"party": [{"species": "Machoke", "level": 22, "nature": "Hardy", "ability": "Guts", "item": it,
                                                "moves": ["Fling", "Natural Gift"], "ivs": {k: 15 for k in zero}, "evs": zero}
                                               for it in ("Quick Claw", "Oran Berry", "Sitrus Berry", "Magnet")],
                                     "trainer": {"tr_id": fight["tr_ids"][0]}}))[4]
    told = {m.item: lt.unrowed_throws(b, m) for m in b.p.mons}
    foe, wrong = b.b.mons[0], []
    for m in b.p.mons:
        deals = {r["move"] for r in lt.damage_rows(b, m, foe) if r["rolls"][-1] > 0}
        wrong += [f"{m.item}: {mv}" for mv in told[m.item] if mv in deals]
    results.append(("Fling and Natural Gift are warned about with an item their damage has no row for",
                    told == {"Quick Claw": ["Fling"], "Oran Berry": ["Fling", "Natural Gift"], "Sitrus Berry": [], "Magnet": []}
                    and not wrong, f"{told} {wrong}"))


def check_weights(results):
    """A Macho Brace halves its holder's Speed and no one else's, and a blind
    box offers it without a warning. Saturn 2's Trick Room turns on it."""
    box = lt.full_box("saturn_2", 2)
    six = [r["label"] for r in box["records"] if not r["held"]][:2]
    req = {"slug": "saturn_2", "seed": 2, "six": six, "blind": True}
    plain = lt.build(lt.setup_from_reading(dict(req, items={})))[4]
    setup = lt.setup_from_reading(dict(req, items={six[0]: "Macho Brace"}))
    lt.build(setup)          # twice, so a kept Speed table would halve twice
    heavy = lt.build(setup)[4]
    was, now = [[b.speed(m) for m in b.p.mons] for b in (plain, heavy)]
    warned = [w for w in lt.rule_warnings(setup, heavy, box["split"], box["level"]) if "Macho Brace" in w]
    results.append(("a Macho Brace halves its holder's Speed alone, and a blind box offers it",
                    now == [was[0] // 2, was[1]] and box["items"].get("Macho Brace") == 1 and not warned
                    and lt.reading_box("saturn_2", 2)["items"].get("Macho Brace") == 1,
                    f"{was} to {now}; warned {warned}"))


def check_hidden_and_level(results):
    """A boss with two hidden teams is offered once for each, and the battle
    fields the one picked. A boss that sets no cap of its own is met at the
    split's."""
    listed = {f["slug"]: f for f in lt.reading_fights() if f["slug"].startswith("cyrus_3")}
    met = {}
    for slug in listed:
        box = lt.full_box(slug, 1)
        six = [box["records"][0]["label"]]
        b = lt.Line(lt.setup_from_reading({"slug": slug, "seed": 1, "six": six, "blind": True}),
                    name=f"hidden-{len(met)}").node(0).b
        met[slug] = ({m.species for m in b.b.mons}, {f["species"] for f in lt.team_view(slug, 1)["foes"]})
    try:
        lt.reading_box("cyrus_3:neither", 1)
        unknown = True
    except lt.Refused:
        unknown = False
    results.append(("each of Cyrus 3's hidden teams is a fight of its own, and the battle fields the one picked",
                    list(listed) == ["cyrus_3", "cyrus_3:minds"] and len({f["stems"][0] for f in listed.values()}) == 2
                    and all(a == b for a, b in met.values())
                    and "Dialga" in met["cyrus_3"][0] and "Palkia" in met["cyrus_3:minds"][0] and not unknown,
                    ", ".join(f["name"] for f in listed.values())))
    at = {s: lt.reading_box(s, 1)["level"] for s in ("mars_3", "jupiter_2", "galactic_grunt_mt_coronet_5f_1", "galactic_grunt_mt_coronet_5f_2",
                                                "galactic_grunt_mt_coronet_6f", "dummy_834", "saturn_2")}
    caps = lt.bpool.caps()
    results.append(("Mars 3, Jupiter 2 and Mt. Coronet's officers are met at the split's cap, and Saturn 2 keeps his level",
                    at.pop("saturn_2") == caps["HQ"] and set(at.values()) == {caps["Galactic"]}, str(at)))


def check_setup_screen(results):
    """What choosing a team shows is what the battle then plays: the stats on
    both sides are the simulator's own, every move offered has its facts, a
    branch's team is that branch's, and a party is checked before it starts."""
    w = lt.Worker()
    box = w.handle({"op": "box", "slug": "cyrus_2", "seed": 2, "blind": True})
    team = w.handle({"op": "team", "slug": "cyrus_2", "seed": 2})
    six, catches = [], set()
    for m in box["members"]:
        if m["catch"] not in catches and len(six) < 6:
            catches.add(m["catch"])
            six.append(m)
    req = {"slug": "cyrus_2", "seed": 2, "six": [m["label"] for m in six], "blind": True}
    b = lt.Line(lt.setup_from_reading(req), name="setup-screen").node(0).b
    key = {"at": "atk", "df": "def", "sa": "spa", "sd": "spd", "sp": "spe"}
    off = [m["species"] for m, mon in list(zip(six, b.p.mons)) + list(zip(team["foes"], b.b.mons))
           if m["stats"]["hp"] != mon.maxhp or any(m["stats"][k] != mon.stats[v] for k, v in key.items())]
    results.append(("the setup screen's stats, for the box and the trainer, are the battle's own",
                    not off and len(six) == 6 and len(team["foes"]) == len(b.b.mons), f"differ: {off}"))
    bare = [n for m in box["members"] for n in m["pool"] if not (box["moves"].get(n) or {}).get("type")]
    results.append(("the setup screen names its scorer's six nowhere in a blind trial, and has every move's facts",
                    box["reading"] is None and "records" not in box and not bare, f"{len(box['moves'])} moves; {bare[:3]}"))
    head = w.handle({"op": "team", "slug": "cyrus_2", "seed": 2, "branch": "HEAD"})
    bad = refused(w, {"op": "team", "slug": "cyrus_2", "seed": 2, "branch": "no-such-branch"})
    results.append(("the trainer's team is read from a named branch, and a branch that is not there is refused",
                    head["foes"] == team["foes"] and head["branch"] == "HEAD" and bad, ""))
    forms = {}
    for m in box["members"]:
        forms.setdefault(m["catch"], []).append(m["label"])
    two = next(v[:2] for v in forms.values() if len(v) > 1)
    no = w.handle({"op": "party", "slug": "cyrus_2", "seed": 2, "six": two, "blind": True})
    yes = w.handle(dict(req, op="party"))
    stems = {f["slug"]: f["stems"] for f in lt.reading_fights()}
    results.append(("a party is checked before the fight starts, and each fight names its trainers' files",
                    bool(no["refused"]) and yes["refused"] is None and team["stem"] in stems["cyrus_2"]
                    and all(stems.values()), str(no["refused"])))


def check_rising_damage(results):
    """A rising move's damage row is all three of its hits: Triple Axel read
    33 to 39 for Ian on 2026-12-22, its first kick alone."""
    s = setup()
    s["records"][0]["moves"] = s["moves"][0] = ["Triple Axel", "Taunt"]
    b = lt.Line(s).nodes[0].b
    me, foe = b.p.cur(), b.b.cur()
    row = lt.damage_rows(b, me, foe)[0]
    whole = b.rolls(me, foe, me.moves[0])
    results.append(("a rising move's damage row adds all three hits", row["rolls"] == [int(x) for x in whole]
                    and row["note"] == "all 3 hits", f"{row['rolls'][0]}-{row['rolls'][-1]}, {row['note']}"))


# The moves whose damage hangs on the battle's state, each with a state that
# doubles its power (None: nothing does, and its damage is set outright).
STATE_MOVES = [
    ("Infernal Parade", "the target burned", lambda u, t: setattr(t, "status", "brn")),
    ("Hex", "the target paralysed", lambda u, t: setattr(t, "status", "par")),
    ("Venoshock", "the target poisoned", lambda u, t: setattr(t, "status", "psn")),
    ("Barb Barrage", "the target badly poisoned", lambda u, t: setattr(t, "status", "tox")),
    ("Wake-Up Slap", "the target asleep", lambda u, t: (setattr(t, "status", "slp"), setattr(t, "sleep", 2))),
    ("Smelling Salts", "the target paralysed", lambda u, t: setattr(t, "status", "par")),
    ("Facade", "its user poisoned", lambda u, t: setattr(u, "status", "psn")),
    ("Brine", "the target at half its HP", lambda u, t: setattr(t, "hp", t.maxhp // 2)),
    ("Acrobatics", "its user holding nothing", lambda u, t: setattr(u, "item", None)),
    ("Stomp", "the target minimized", lambda u, t: setattr(t, "minimized", True)),
    ("Night Shade", None, None), ("Sonic Boom", None, None), ("Dragon Rage", None, None), ("Beat Up", None, None)]


class TopRoll(perfectline.RunDice):
    """Every hit lands at its top roll and nothing by chance happens."""

    def bad(self, kind, p):
        return p >= 1

    def good(self, p, kind=None):
        return kind != "crit" and p >= 0.5

    def roll(self, top):
        return 15

    def pick_weighted(self, items, weights):
        return items[0]


def check_table_states(results):
    """The damage table shows what the turn deals as things stand: Ian burned
    Hesperid's Sudowoodo on 2026-12-27 and Infernal Parade's damage did not
    move, though the turn doubled it. Each move of STATE_MOVES plain, in the
    state that doubles it, and with both sides' stages up; then the moves the
    turn itself decides, whose second figure is what the turn deals."""
    names = [m for m, _w, _f in STATE_MOVES] + ["Payback", "Revenge", "Assurance", "Bolt Beak", "Pursuit", "Lash Out"]
    s = setup()
    s["records"][0]["moves"] = names
    s["moves"][0] = None
    root = lt.Line(s).nodes[0].b

    def turn(change, name, first=True):
        """(the table's row, the damage the turn deals) with the state set."""
        b = perfectline.clone_battle(root)
        u, t = b.p.cur(), b.b.cur()
        u.moves, u.item = [fs.move(n) for n in names], "Leftovers"
        u.pp = {m.name: 10 for m in u.moves}
        t.item, t.maxhp, t.hp = None, 2000, 2000
        t.types = ["Water"]                      # nothing here is immune to it, a Ghost move included
        if change:
            change(u, t)
        mv = u.moves[names.index(name)]
        row = next(r for r in lt.damage_rows(b, u, t) if r["move"] == mv.name)
        b.rng = random.Random(1)
        b.dice, before = TopRoll(b.rng), t.hp
        fs.keep_time(u, mv)                      # as the turn does before the move
        perfectline.attack(b, u, mv, t, first)
        return row, before - t.hp

    def raised(u, t):
        for m in (u, t):
            m.stages.update({"atk": 1, "def": 2, "spa": 1, "spd": 2})
    bad = []
    for name, when, state in STATE_MOVES:
        row, dealt = turn(None, name)
        if row["rolls"][-1] != dealt or not dealt:
            bad.append(f"{name}: {row['rolls'][-1]}, the turn deals {dealt}")
        for words, change in ((when, state), ("stages up", raised)):
            if change:
                got, hit = turn(change, name)
                if got["rolls"][-1] != hit or (words == when and not hit > dealt):
                    bad.append(f"{name}, {words}: {got['rolls'][-1]}, the turn deals {hit}")
    results.append(("the damage table doubles a move as the turn does, and leaves set damage alone", not bad, "; ".join(bad[:3])))

    # A Metronome: the third use of a move in a row hits a fifth harder.
    bad = []
    for name, _when, _state in STATE_MOVES:
        def held(u, t, count=1, last=name):
            u.item, u.beat, u.beat_move = "Metronome", count, last
        row, dealt = turn(held, name)
        other, plain = turn(lambda u, t: held(u, t, last="Growl"), name)
        fifth = 1 if fs.move(name).effect in fs.OWN_DAMAGE else 1.2
        if row["rolls"][-1] != dealt or other["rolls"][-1] != plain or dealt != int(plain * fifth) \
                or ("20% more from the Metronome" in row["note"]) != (fifth > 1):
            bad.append(f"{name}: {row['rolls'][-1]} {row['note']}, the turn deals {dealt}, {plain} after another move")
    results.append(("the damage table counts the Metronome as the next use of the move would", not bad, "; ".join(bad[:3])))

    bad = []
    hurt = {"Revenge": lambda u, t: setattr(u, "hit_this_turn", ("Physical", 5)),
            "Assurance": lambda u, t: setattr(t, "hurt_this_turn", True),
            "Pursuit": lambda u, t: setattr(u, "pursuing", True),
            "Lash Out": lambda u, t: setattr(u, "stat_fell", True)}
    for name in ("Payback", "Revenge", "Assurance", "Bolt Beak", "Pursuit", "Lash Out"):
        row, _hit = turn(None, name)
        _row, dealt = turn(hurt.get(name), name, first=name != "Payback")
        if (row["later"] or {"rolls": [0]})["rolls"][-1] != dealt or row["rolls"][-1] * 2 < dealt - 1:
            bad.append(f"{name}: {row['later']}, the turn deals {dealt}")
    results.append(("a move the turn decides shows its doubled damage and when", not bad, "; ".join(bad[:3])))


def check_held_items(results):
    """What the player's Pokemon really hold counts in the Battle tab's
    damage (Ian approved the fix on 2026-12-27; an Eviolite holder was shown
    taking half as much again as it does): each item's rows are the
    calculator's own with that item, both ways against Gardenia's team. Once
    a resist Berry is eaten the hit is whole again, and the trainer's AI,
    which knows no resist Berry, never halved it. An Assault Vest's holder
    is offered no status move."""
    from ..balance import calc
    from ..balance import data as bdata
    gardenia = next(f for f in bdata.fights()["fights"] if f["key"] == "gardenia")
    zero = {k: 0 for k in ("hp", "at", "df", "sa", "sd", "sp")}
    party = [("Machoke", "Guts", ["Fire Punch", "Karate Chop"]), ("Quagsire", "Unaware", ["Ice Beam", "Mud Shot", "Yawn"]),
             ("Pikachu", "Static", ["Thunderbolt", "Quick Attack"])]

    def battle(items, fight=gardenia):
        return lt.build(lt.setup_from_calc({
            "party": [{"species": sp, "level": 22, "nature": "Hardy", "ability": ab, "item": it, "moves": mv,
                       "ivs": {k: 15 for k in zero}, "evs": zero} for (sp, ab, mv), it in zip(party, items)],
            "trainer": {"tr_id": fight["tr_ids"][0]}}))
    bad, changed = [], set()
    for items in (["Eviolite", "Rindo Berry", "Light Ball"], ["Expert Belt", "Eviolite", "Wise Glasses"],
                  ["Muscle Band", "Coba Berry", "Charcoal"], ["Punching Glove", "Assault Vest", None]):
        st, _team, _keys, _flags, b, _split = battle(items)
        st0 = battle([None] * 3)[0]
        w = b.weather or ""
        hits = [(m, f, a, d, mv) for m in b.p.mons for f in b.b.mons for a, d in ((m, f), (f, m))
                for mv in a.moves if mv.damaging() and mv.power > 1 and b.rolls(a, d, mv)]
        pokemon = {k: v for k, v in st["pokemon"].items()}
        for m, it in zip(b.p.mons, items):
            pokemon[m.key] = dict(st0["pokemon"][m.key], item=it)
            pokemon[m.key + "#none"] = dict(st0["pokemon"][m.key], item=None)
        want = {}
        for tail in ("", "#none"):
            pairs = collections.defaultdict(set)
            for m, _f, a, d, mv in hits:
                pairs[tuple(x.key + (tail if x is m else "") for x in (a, d))].add(mv.name)
            for r in calc.run_node(calc.blob_path(), {"pokemon": pokemon, "pairs": [[*k, sorted(v), w]
                                                                                    for k, v in pairs.items()]})["results"]:
                for name, v in r["moves"].items():
                    want[(r["a"], r["d"], name)] = (v.get("rolls") or [0])[-1]
        for m, _f, a, d, mv in hits:
            it = items[b.p.mons.index(m)]
            keyed, bare = ((a.key, d.key, mv.name), tuple(x.key + ("#none" if x is m else "") for x in (a, d)) + (mv.name,))
            if want.get(keyed) is None or fs.row_hits(a, mv) > 1:
                continue
            if it == "Charcoal":
                continue                     # a booster is the battle's to add (booster_fifth), not the row's
            shown = b.rolls(a, d, mv)[-1]
            if want[keyed] != want[bare]:
                changed.add(it)
            if shown != want[keyed]:
                bad.append(f"{it}: {a.species}'s {mv.name} into {d.species} {shown}, the calculator {want[keyed]}")
        if items[1] == "Rindo Berry":
            eats, leaf = b.p.mons[1], next((f, mv) for f in b.b.mons for mv in f.moves if mv.type == "Grass" and mv.power > 1)
            foe, mv = leaf
            held, seen = b.damage(foe, eats, mv, roll=15), b.damage(foe, eats, mv, roll=15, ai_view=True)
            eats.item = None
            gone = b.damage(foe, eats, mv, roll=15)
            if not (abs(held * 2 - gone) <= 2 and abs(seen - gone) <= 2):
                bad.append(f"Rindo Berry: {held} held, {gone} eaten, {seen} as the AI reckons it")
        if items[1] == "Assault Vest":
            b.p.active = 1
            why = {m["name"]: m["why"] for m in lt.menu(b)["moves"]}
            if why != {"Ice Beam": None, "Mud Shot": None, "Yawn": "Assault Vest"}:
                bad.append(f"Assault Vest: the menu offers {why}")
    # Mars's Purugly has Knock Off: the Eviolite gone, the hit is the bare Machoke's.
    mars = next(f for f in bdata.fights()["fights"] if f["key"] == "mars_1")
    hit = {}
    for it in ("Eviolite", None):
        b = battle([it, None, None], mars)[4]
        m, foe = b.p.mons[0], next(f for f in b.b.mons if f.species == "Purugly")
        mv = next(x for x in foe.moves if x.name == "Knock Off")
        hit[it] = b.damage(foe, m, mv, roll=15)
        if it:
            m.item = None
            fs.mark_unheld(b, m)
            hit["lost"] = b.damage(foe, m, mv, roll=15)
    if not hit["Eviolite"] < hit["lost"] == hit[None]:
        bad.append(f"Knock Off into an Eviolite holder: {hit}")
    results.append(("an item the player's Pokemon really hold counts in the damage, as the calculator has it",
                    not bad and len(changed) >= 8, "; ".join(bad[:2]) or f"{sorted(changed)}"))


def refused(worker, req):
    try:
        worker.handle(req)
    except lt.Refused:
        return True
    return False


def check_account(results, line):
    """The turn screen's "Last turn" (Ian, 2026-12-23): every played turn's
    account names the player's action, and lists each Pokemon whose HP the
    turn moved, once, with the HP before and after, and no other."""
    bad, turns = [], 0
    for nid, n in line.nodes.items():
        if n.kind != "turn":
            if line.view(nid)["account"] is not None:
                bad.append(f"node {nid}: an account without a turn")
            continue
        turns += 1
        before, acc = line.nodes[n.parent].b, line.view(nid)["account"]
        moved = {(who, m1.species): (m0.hp, m1.hp)
                 for who, s0, s1 in (("p", before.p, n.b.p), ("b", before.b, n.b.b))
                 for m0, m1 in zip(s0.mons, s1.mons) if m0.hp != m1.hp}
        told = {(x["side"], x["species"]): (x["before"], x["after"]) for x in acc["hp"]}
        if told != moved or len(acc["hp"]) != len(moved):
            bad.append(f"node {nid}: HP told {told}, moved {moved}")
        if any(x["fainted"] != (x["after"] <= 0) for x in acc["hp"]):
            bad.append(f"node {nid}: a faint told wrongly")
        what = lt.action_text(before, n.action)
        if (what[len("switch to "):] if n.action[0] == "switch" else what) not in acc["you"]:
            bad.append(f"node {nid}: {acc['you']!r} does not name {what}")
    rows = line.tree_view()["nodes"]
    named = sum(1 for r in rows if r["kind"] == "turn" and r["ai"])
    results.append(("every turn's account names the action and each HP the turn moved, and no other",
                    not bad and turns > 10, "; ".join(bad[:2]) or f"{turns} turns, {named} with the trainer's action named"))


def check_blind(results):
    """A blind trial (docs/oxide/line-tester.md) sends the page no scorer's
    six and no AI odds, plays only from its newest position with nothing
    pinned, and says so in its file, so that it can be graded later."""
    w = lt.Worker()
    box = w.handle({"op": "box", "slug": "gardenia", "seed": 1, "blind": True})
    line = lt.Line(dict(setup(), blind=True))
    line.save()
    w.lines[line.name] = line
    rng = random.Random(7)
    leaks, stops, nid, view = [], 0, 0, line.view(0)
    while True:
        for ch in view["checks"]:
            if ch["kind"] in ("ai", "replacement") and (ch.get("probs") or len(ch["options"]) != 1):
                leaks.append(f"node {nid}: {ch['kind']}")
        if ("ai" in view or "scores" in view or view["chance"] is not None or view["tree"]["summary"] is not None
                or any(r["chance"] is not None or r["path"] is not None for r in view["tree"]["nodes"])):
            leaks.append(f"node {nid}: odds")
        if view["finished"]:
            break
        action = rng.choice(menu_actions(line, nid))
        out = w.handle({"op": "play", "line": line.name, "node": nid, "action": action})
        while "needs" in out:
            stops += 1
            # The stop carries the position as it stands: the Pokemon in
            # front has fainted, and the account so far says so.
            now = out["needs"].get("now") or {}
            front = now and now["player"]["mons"][now["player"]["active"]]
            if not front or front["hp"] > 0 or not any(x["side"] == "p" and x["fainted"] and x["species"] == front["species"]
                                                       for x in now["account"]["hp"]):
                leaks.append(f"node {nid}: the stop does not show the faint")
            req = {"op": "play", "line": line.name, "node": nid, "action": action}
            if not refused(w, req):
                leaks.append(f"node {nid}: played again without choosing who comes in")
            pick = rng.choice(out["needs"]["options"])["index"]
            out = w.handle(dict(req, pins={out["needs"]["key"]: pick}))
        nid, view = out["node"], out["view"]
    results.append(("a blind trial shows no scorer's six and no AI odds, to the end of its fight",
                    box["reading"] is None and not leaks and nid > 2, "; ".join(leaks[:3]) or f"{nid} turns, {stops} replacements"))
    line = lt.Line(dict(setup(), blind=True), name="blind-rules")
    w.lines[line.name] = line
    act = menu_actions(line, 0)[0]
    base = {"line": line.name, "node": 0, "action": act}
    held = [refused(w, dict(base, op=op)) for op in ("checks", "overview", "follow", "set", "transcript")]
    held.append(refused(w, dict(base, op="play", pins={"ai|choice#0": 0})))
    w.handle(dict(base, op="play"))
    held.append(refused(w, dict(base, op="play")))
    again = w.handle({"op": "open", "line": line.name})
    results.append(("a blind trial refuses odds, pins, hand-set positions and going back, and reopens at its newest turn",
                    all(held) and again["view"]["blind"] and again["view"]["node"] == 1 and not again["diffs"],
                    f"{sum(held)} of {len(held)} refused"))


@kept_boxes.used()      # the checks name Pokemon in the scorer's boxes
def main():
    folder = tempfile.mkdtemp(prefix="oxide-lines-test-")
    lt.LINES = folder
    os.environ["OXIDEX_TEST_TRAINER"] = os.path.join(folder, "test-trainer.json")
    lt.install()
    results = []
    try:
        rng = random.Random(20261021)
        line = build_line(rng)
        check_ai_odds(results, line)
        check_overview(results, line)
        check_follow(results, line, rng)
        check_pins(results, line)
        check_hits_apart(results, line)
        check_labels(results, line)
        check_pass_through(results, line)
        check_reload(results, line)
        check_calc_route(results, line)
        check_calc_odds(results, line)
        check_account(results, line)
        check_branch(results)
        check_test_trainer(results)
        check_blind(results)
        check_full_box(results)
        check_weights(results)
        check_hidden_and_level(results)
        check_setup_screen(results)
        check_rising_damage(results)
        check_table_states(results)
        check_held_items(results)
        check_spent_item(results)
        check_item_list(results)
        check_capsules(results)
        check_trade(results)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    width = max(len(label) for label, _ok, _note in results)
    failed = 0
    for label, ok, note in results:
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:{width}}  {note}")
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
