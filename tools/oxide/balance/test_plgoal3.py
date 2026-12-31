"""Goal 3's driver (plgoal3): the fights it reads, the team each box's
starter meets, the levels rule of Ian's answers of 2026-10-07, the boxes
and their cut at a fight's place, and the pooling into the store's shape.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_plgoal3
"""
import collections
import contextlib
import io
import itertools
import json
import os
import random
import sys
import tempfile

import numpy as np

from . import fightsim as fs, kept_boxes, plfastpick as pick, plgoal3 as g, plteam as pt, pool


def old_score_sixes(M, size=6, depth=0.3, hole=2.0):
    """plteam.score_sixes as it was before 2026-10-20, every six held at once."""
    n = M.shape[0]
    combos = np.array(list(itertools.combinations(range(n), min(size, n))))
    out = []
    for lo in range(0, len(combos), 50000):
        c = combos[lo:lo + 50000]
        m = M[c]
        top = np.sort(m, axis=1)
        best, second = top[:, -1, :], top[:, -2, :] if m.shape[1] > 1 else np.zeros_like(top[:, -1, :])
        s = (np.clip(best, -3, 3) + depth * np.clip(second, 0, 3)).sum(1) - hole * (best <= 0).sum(1)
        out += list(zip(s.tolist(), [tuple(x) for x in c.tolist()]))
    out.sort(key=lambda t: -t[0])
    return out


def use_of(rec, f, lvl):
    """A reading's use of this member at fight f (plgoal3.uses' form)."""
    return g.uses({"pokemon": {"p0": rec}}, ["p0"], f, lvl)[0]


def real_box_checks(by):
    """The box a player really has (Ian, 2026-12-22): stones, held items, TMs
    and tutors in reach by the split, a use of the catch binding its later
    ones, and no six that needs more copies than the run has."""
    out, pt = [], g.plteam
    hq, wake, byron, fan = by["cyrus_2"], by["wake"], by["byron"], by["fantina"]
    catch = lambda sp, area="A": g.Catch(sp, None, None, area)
    ends = lambda recs: sorted(r["species"] for r in recs)
    one = lambda sp, f, lvl, hist=None: g.box([catch(sp)], f, lvl, 1, hist)["records"]
    plain = lambda recs: [r for r in recs if not r["held"] and not r["swapped"]]

    # A held item and a stone, each only once the run can have it.
    lop = {f["slug"]: plain(one("SPECIES_BUNEARY", f, lvl)) for f, lvl in ((fan, 33), (hq, 60))}
    out.append(("a Buneary evolves twice by HQ, the Fist Plate used up, and its moves name their TMs and tutors",
                ends(lop["cyrus_2"]) == ["Lopunny-Mega"] and lop["cyrus_2"][0]["evolved_with"] == ["ITEM_FIST_PLATE"]
                and all(it.startswith(("ITEM_TM", "ITEM_HM")) or it == g.TUTOR + m for m, it in lop["cyrus_2"][0]["by_machine"].items())
                and lop["cyrus_2"][0]["by_machine"] and ends(lop["fantina"]) != ["Lopunny-Mega"],
                f"{ends(lop['fantina'])} at Fantina, {ends(lop['cyrus_2'])} at Cyrus 2"))
    leaf = [ends(plain(one("SPECIES_SEEDOT", f, lvl))) for f, lvl in ((wake, 44), (byron, 50))]
    out.append(("Floaroma Meadow's Leaf Stone makes a Shiftry from Byron's split, when Surf opens, not before",
                leaf == [["Nuzleaf"], ["Shiftry"]], str(leaf)))

    # Two ways to evolve are two versions, and an earlier fight's use binds.
    keep, fs_gender = g.fs.rolled_gender, "M"
    g.fs.rolled_gender = lambda sp, tag: fs_gender
    try:
        two = plain(one("SPECIES_RALTS", hq, 60))
        gal = next((r for r in two if r["species"] == "Gallade"), None)
        used = lambda r, f, lvl: {"fight": f["slug"], "area": "A", "caught": r["caught"], "species": r["constant"],
                                  "label": r["label"], "hold": {}, "held": False, "level": lvl, "split": f["split"],
                                  "take": r["take"], "places": sorted(g.places(f)), "path": r["path"]}
        later = plain(one("SPECIES_RALTS", hq, 60, {"A": [used(next(
            r for r in plain(one("SPECIES_RALTS", byron, 50)) if r["species"] == "Gallade"), byron, 50)]})) if gal else []
    finally:
        g.fs.rolled_gender = keep
    out.append(("a Ralts comes as Gardevoir and as Gallade, one catch", ends(two) == ["Gallade", "Gardevoir"]
                and len({r["catch"] for r in two}) == 1, str(ends(two))))
    out.append(("a Ralts used as Gallade at Byron is Gallade at Cyrus 2", ends(later) == ["Gallade"], str(ends(later))))
    was = plain(one("SPECIES_BUNEARY", fan, 33))[0]
    now = plain(one("SPECIES_BUNEARY", hq, 60, {"A": [used(was, fan, 33)]}))
    out.append(("a Lopunny used before the Fist Plate can still use it later", ends(now) == ["Lopunny-Mega"], str(ends(now))))

    # Two catches that want one Fist Plate: a six takes it once.
    pair = g.box([catch("SPECIES_BUNEARY", "A"), catch("SPECIES_BUNEARY", "B")], hq, 60, 1)["records"]
    pair = plain(pair)
    st = {"pokemon": {f"p{i}": r for i, r in enumerate(pair)}, "copies": {"ITEM_FIST_PLATE": 1},
          "moves": {f"p{i}": ["Dizzy Punch"] for i in range(len(pair))}}
    ks = list(st["pokemon"])
    M = np.array([[3.0, 3.0] if r["evolved_with"] else [1.0, 1.0] for r in pair])
    six = pt.Slots(st, ks, M).team(ks)
    out.append(("two catches that want the one Fist Plate share it out, one evolved and one not",
                ends(st["pokemon"][k] for k in six) == ["Lopunny", "Lopunny-Mega"], str(ends(st["pokemon"][k] for k in six))))

    # And one TM: the second member plays without it.
    a = {"species": "A", "catch": "A", "by_machine": {"Earthquake": "ITEM_TM26"}}
    tm = {"pokemon": {"a": a, "b": dict(a, species="B", catch="B"), "b2": dict(a, species="B", catch="B", spare=True, label="B2")},
          "copies": {"ITEM_TM26": 1}, "moves": {"a": ["Earthquake"], "b": ["Earthquake"], "b2": ["Tackle"]}}
    got = pt.Slots(tm, ["a", "b", "b2"], np.array([[3.0], [3.0], [2.0]])).team(["a", "b"])
    out.append(("a TM the run has once goes to one member of a six", got == ("a", "b2"), str(got)))

    # The plate an evolution took is not held as well.
    tb = {"boosters": {"Fighting": "Fist Plate"}, "Leftovers": 0, "Sitrus Berry": 0, "copies": {"Fist Plate": 1}}
    held = {"item_stock": tb, "info": {"p": {"stats": {"hp": 1}, "types": ["Fighting"]}}, "moves": {"p": ["Close Combat"]},
            "pokemon": {"p": {"evolved_with": ["ITEM_FIST_PLATE"]}}}
    kept = {"evolved": g.fs.assign_items(held, ["p"])["p"],
            "not": g.fs.assign_items(dict(held, pokemon={"p": {}}), ["p"])["p"]}
    out.append(("an item an evolution used up is not handed out to hold", kept == {"evolved": None, "not": "Fist Plate"},
                str(kept)))
    return out


def hold_rule_checks(by):
    """Which holds count (Ian, 2026-10-21): by the Pokemon and the move, never
    a power threshold. His three examples are offered, a status move, a
    pivot and a coverage move, and the learnset rules' floor stays: a hold
    of one to four levels past the evolution is no delay."""
    out = []

    def held(b):
        return [(r["label"], r["moves"]) for r in b["records"] if r["held"]]

    def offers(b, label, move):
        # "gained": what the line evolved on time never learns by level (a
        # tutor or a TM may still teach it, since 2026-12-22).
        return any(r["held"] and r["label"] == label and move in r["gained"] for r in b["records"])

    for sp, split, area, fight, lvl, label, move in (
            ("SPECIES_FLETCHLING", "Roark", "Route 202", "gardenia", 26, "Fletchinder (Fletchling held to 25)",
             "Will-O-Wisp"),
            ("SPECIES_POPPLIO", "Gardenia", "Popplio's trade", "byron", 53, "Primarina (Popplio held to 51)",
             "Flip Turn"),
            ("SPECIES_VENONAT", "Fantina", "Venonat's place", "maylene", 39, "Venomoth (Venonat held to 37)",
             "Zen Headbutt")):
        b = g.box([g.Catch(sp, split, 1, area)], by[fight], lvl, 1)
        out.append((f"Ian's example: {label} is offered for {move} at {by[fight]['name']}", offers(b, label, move),
                    str([lab for lab, _m in held(b)])))
    # Roost: Fletchling learns it at 20, four levels past its evolution at 16,
    # and Fletchinder only at 22, so at 21 it is a hold the floor turns down.
    fletchling = [g.Catch("SPECIES_FLETCHLING", "Roark", 1, "Route 202")]
    b = g.box(fletchling, by["gardenia"], 21, 1)
    hm, pt.HOLD_MIN = pt.HOLD_MIN, 4
    try:
        low = g.box(fletchling, by["gardenia"], 21, 1)
    finally:
        pt.HOLD_MIN = hm
    out.append(("a hold of one to four levels past the evolution is no delay (Fletchling for Roost at 21)",
                held(b) == [] and offers(low, "Fletchinder (Fletchling held to 20)", "Roost"),
                f"floor 5: {[lab for lab, _m in held(b)]}; floor 4: {[lab for lab, _m in held(low)]}"))
    return out


def holds_checks(by):
    """Held-back versions (Ian, 2026-10-15): the delays a box offers, rules
    A and B on hand-built cases, the play order the seeds read in, and the
    team search never taking two versions of one catch."""
    out = []
    starly = [g.Catch("SPECIES_STARLY", "Roark", 1, "Route 201")]
    may, fan, wake = by["maylene"], by["fantina"], by["wake"]

    def held(b):
        return [r["label"] for r in b["records"] if r["held"]]

    def rec(b, label):
        return next(r for r in b["records"] if r["label"] == label)

    # The delay: only a Starly held back has Brave Bird by Maylene's split.
    # Held to 33 it brings Agility, which a Staraptor learns only at 41.
    b = g.box(starly, may, 39, 1)
    bb = rec(b, "Staraptor (Starly held to 37)") if "Staraptor (Starly held to 37)" in held(b) else {"moves": []}
    out.append(("a Starly is offered held back at Maylene, for Agility and for Brave Bird",
                held(b) == ["Staraptor (Starly held to 33)", "Staraptor (Starly held to 37)"]
                and "Brave Bird" in bb["moves"] and "Brave Bird" not in b["records"][0]["moves"]
                and "Agility" in rec(b, "Staraptor (Starly held to 33)")["moves"]
                and "Agility" not in b["records"][0]["moves"]
                and len({r["catch"] for r in b["records"]}) == 1, str(held(b))))
    out.append(("no hold is offered where it brings nothing by the fight (Mars 1 at 19)",
                held(g.box(starly, by["mars_1"], 19, 1)) == [], str(held(g.box(starly, by["mars_1"], 19, 1)))))
    # Of two holds that bring the same moves, the shorter: Staravia held to
    # 43 (9 levels past 34) before Starly held to 37 (23 past 14) at Wake.
    out.append(("of holds bringing the same moves the shortest is offered",
                held(g.box(starly, wake, 44, 1)) == ["Staraptor (Staravia held to 43)"],
                str(held(g.box(starly, wake, 44, 1)))))
    hm, pt.HOLD_MIN = pt.HOLD_MIN, 30
    try:
        short = held(g.box(starly, may, 39, 1))
    finally:
        pt.HOLD_MIN = hm
    out.append(("a wait under HOLD_MIN levels past the evolution is no delay", short == [], str(short)))
    out.append(("an Ace Trainer's box (holds off) offers none", held(g.box(starly, may, 39, 1, holds=False)) == [],
                "on time only"))

    # Rule A: a catch used evolved at an earlier fight is not offered held
    # back later, and the hold is listed, not modelled.
    on_time = g.box(starly, fan, 33, 1)["records"][0]
    hist = {"Route 201": [use_of(on_time, fan, 33)]}
    b = g.box(starly, may, 39, 1, hist)
    out.append(("rule A: Starly used as a Staravia at Fantina is not offered held back at Maylene",
                held(b) == [] and [(h["label"], h["used_at"], h["used_as"]) for h in b["ruled_out"]]
                == [("Staraptor (Starly held to 33)", "fantina", "Staravia"),
                    ("Staraptor (Starly held to 37)", "fantina", "Staravia")],
                f"{held(b)}; ruled out {[(h['label'], h['used_at']) for h in b['ruled_out']]}"))
    # Used before it could evolve, it is no evolved form: the hold stays open.
    young = g.box(starly, by["barry_2"], 11, 1)["records"][0]
    b = g.box(starly, may, 39, 1, {"Route 201": [use_of(young, by["barry_2"], 11)]})
    out.append(("rule A: a Starly used at level 11, before it evolves, can still be held back later",
                held(b) == ["Staraptor (Starly held to 33)", "Staraptor (Starly held to 37)"]
                and not b["ruled_out"], str(held(b))))
    # Used on time at Fantina as a Staravia, it may still be held as a
    # Staravia: Staravia held to 43 keeps Fantina's form at 33.
    b = g.box(starly, wake, 44, 1, hist)
    out.append(("rule A: a hold that keeps the earlier fight's form stays open (Staravia to 43 after Fantina)",
                held(b) == ["Staraptor (Staravia held to 43)"], str(held(b))))

    # Rule B: a hold used at one fight carries to the next.
    held_rec = rec(g.box(starly, may, 39, 1), "Staraptor (Starly held to 37)")
    b = g.box(starly, wake, 44, 1, {"Route 201": [use_of(held_rec, may, 39)]})
    recs = b["records"]
    out.append(("rule B: a Starly held to 37 at Maylene is the same Staraptor at Wake, never on time",
                [(r["label"], r["held"], r["hold"]) for r in recs]
                == [("Staraptor (Starly held to 37)", False, {"SPECIES_STARLY": 37})]
                and "Brave Bird" in recs[0]["moves"],
                str([(r["label"], r["held"]) for r in recs])))

    # The history a box is built from: the seed's earlier readings' chosen,
    # in play order, and none of a later fight or another seed.
    with tempfile.TemporaryDirectory() as tmp:
        keep, g.OUT = g.OUT, tmp
        try:
            for slug, seed, area in (("fantina", 1, "A"), ("wake", 1, "B"), ("fantina", 2, "C")):
                os.makedirs(g.box_dir("t", slug, seed))
                with open(os.path.join(g.box_dir("t", slug, seed), "result.json"), "w") as fh:
                    json.dump({"chosen": [{"area": area, "caught": "x"}]}, fh)
            hist, src = g.history("t", 1, "maylene")
        finally:
            g.OUT = keep
    out.append(("a box's history is its seed's earlier readings' choices", (sorted(hist), src) == (["A"], ["fantina"]),
                f"{sorted(hist)} from {src}"))

    # The order the seeds read in: the story path, each officer before the
    # commander of its place, every fight of a split before its closing one.
    order = g.play_order()
    at = {s: i for i, s in enumerate(order)}
    story = [x["key"] for x in g.data.fights()["fights"] if x["key"] in at]
    coronet = [s for s in order if s.startswith("galactic_grunt_mt_coronet") or s == "dummy_834"]
    ok = (story == sorted(story, key=at.get) and at["galactic_grunt_valley_windworks_3"] < at["mars_1"]
          and at["galactic_grunt_team_galactic_eterna_building_3f"] < at["jupiter_1"] < at["lucas_dawn_2"]
          and all(at[s] < at["cyrus_3"] for s in coronet) and len(order) == len(g.fights())
          and all(at[f["slug"]] < at[pool.CLOSING[f["split"]]] for f in g.fights()
                  if not f["story"] and pool.CLOSING[f["split"]] in at))
    out.append(("the play order: the story path, officers before their commanders and their split's close", ok,
                " > ".join(order[:8]) + " ..."))
    # The scheduler: a box waits on its seed's earlier bosses and, for a
    # later box, its fight's first box, whose networks it reuses.
    todo = g.jobs(None, ("boss", "ace"), g.SEEDS)
    w = g.waits_on(("maylene", 2), todo)
    ace = next(f["slug"] for f in g.fights() if f["kind"] == g.ACE and f["split"] == "Maylene")
    wa = g.waits_on((ace, 2), todo)
    out.append(("a box waits on its seed's earlier bosses and its fight's first box",
                ("fantina", 2) in w and ("maylene", 1) in w and ("fantina", 1) not in w
                and not any(by[s]["kind"] == g.ACE for s, _b in w) and (ace, 1) not in wa,
                f"{len(w)} for Maylene box 2"))

    # The screen, drawn up a block at a time, gives the list the old one
    # gave; and a box without held versions (Gardenia's box 1 with its
    # holds left off) is screened exactly as the old screen did.
    rng = np.random.default_rng(7)
    M = np.clip(np.round(rng.normal(size=(12, 5)) * 2) / 2, -3, 3)   # half hits, so ties are many
    whole = pt.score_sixes(M)
    out.append(("the six screen gives the old screen's list, and its head with keep",
                whole == old_score_sixes(M) and pt.score_sixes(M, keep=40) == whole[:40], f"{len(whole)} sixes"))
    s = g.setup("t", "gardenia", 1)
    recs = g.box(s["caught"], s["f"], s["lvl"], 1, holds=False)["records"]
    st, keys, boss_keys, _fl = g.fight_state(s["key"], recs, s["stock"], s["v"], "gardenia")
    sixes, scores, Mg, _moves = pt.screen(st, keys, boss_keys)
    kept = []
    for sc, idx in old_score_sixes(Mg):
        if all(len(set(idx) - set(j)) >= 2 for _s, j in kept):
            kept.append((sc, idx))
        if len(kept) >= 20:
            break
    out.append(("a box without held versions is screened as before",
                not any(r["held"] for r in recs) and [[keys[i] for i in j] for _s, j in kept] == sixes
                and np.allclose([sc for sc, _j in kept], scores), f"{len(sixes)} top sixes of {len(keys)} members"))
    return out


def stubbed_read(run, slug, seed, screen_held, win_held=True):
    """read_box on a real box with the team search and the full reading
    stubbed, in a scratch output folder: (its result, the searches it ran).
    The stub's winner takes the box's held-back versions first, or none, as
    `win_held` says; its screen shows held versions in a top six or not, as
    `screen_held` says; the first reading wins 90% of its fights, any later
    one 70%."""
    calls = []

    def search(fight, key, recs, stock, out_dir, procs=None, prepared=None, model=None, **_kw):
        st, keys, _bk, _fl = prepared
        held = [k for k in keys if st["pokemon"][k].get("held")]
        names = {k: pt.member_name(st["pokemon"][k]) for k in keys}

        def six(ranked):
            """The first six of `ranked`, one version a catch."""
            out, seen = [], set()
            for k in ranked:
                if st["pokemon"][k]["catch"] not in seen and len(out) < 6:
                    out.append(k)
                    seen.add(st["pokemon"][k]["catch"])
            return out

        win = six(held + [k for k in keys if k not in held]) if win_held else six([k for k in keys if k not in held])
        top = six(held + [k for k in keys if k not in held]) if screen_held else six([k for k in keys if k not in held])
        calls.append({"fight": fight, "held": len(held), "model": model})
        return {"winner_keys": win, "winner": [names[k] for k in win], "screen": [[names[k] for k in top]],
                "model": model or "networks-x"}

    def full_reading(st, boss_keys, flags, team, cfg, procs=None, **_kw):
        won = 0.9 if len(calls) == 1 else 0.7
        side = {"fights": 75, "won": won, "faints": 1.0, "clean": 0.5}
        return side, dict(side, fights=25), [(True, 1, False, [("Shinx", "Foe")])] * 75

    keep = g.OUT, g.plteam.search, g.plteam.full_reading, g.web_report
    with tempfile.TemporaryDirectory() as tmp:
        # The web report reads fights of its own where a six carries the
        # web; web_checks tests it, so here it is stubbed too.
        g.OUT, g.plteam.search, g.plteam.full_reading, g.web_report = (tmp, search, full_reading,
                                                                       lambda *_a, **_k: {"carried_by": []})
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                r = g.read_box(run, slug, seed, 1, old=True)
        finally:
            g.OUT, g.plteam.search, g.plteam.full_reading, g.web_report = keep
    return r, calls


def paired_checks():
    """The paired reading (Ian, 2026-10-15, narrowed on 2026-10-21) on Lucas
    and Dawn 2's box 1, whose box offers Luxray (Shinx held to 29) among
    others: read again without the held-back versions only where the
    reading's chosen six uses one, whatever the screen's top sixes hold."""
    out = []
    r, calls = stubbed_read("t", "lucas_dawn_2", 1, False, True)
    pair = r.get("without_holds") or {}
    out.append(("a box whose chosen six uses a held version is read again without holds, both kept",
                "Luxray (Shinx held to 29)" in r["held_used"] and not r["held_in_screen"] and r["real"]["won"] == 0.9
                and pair.get("real", {}).get("won") == 0.7 and [c["held"] for c in calls] == [len(r["offered"]), 0]
                and calls[1]["model"] == "networks-x" and "Luxray (Shinx held to 29)" not in pair.get("winner", []),
                f"with {r['real']['won']:.0%}, without {pair.get('real', {}).get('won', 0):.0%}; searches "
                f"{[(c['fight'].rsplit('-', 2)[-1], c['held']) for c in calls]}"))
    out.append(("the reading's chosen six keeps its held-back member for the seed's later fights",
                "Luxray (Shinx held to 29)" in r["held_used"]
                and any(u["hold"] == {"SPECIES_SHINX": 29} and u["held"] for u in r["chosen"]),
                f"{len(r['chosen'])} chosen"))
    table = g.paired_table({"lucas_dawn_2": [r]}, {f["slug"]: f for f in g.fights()})
    out.append(("the summary puts both readings side by side, with the chosen six's held versions",
                any(t.startswith("| Lucas and Dawn 2 | 1 | 90%, 1.00 | 70%, 1.00 | ") and "Luxray (Shinx held to 29)" in t
                    for t in table) and any("chosen six" in t for t in table),
                table[-1] if table else "no table"))
    r, calls = stubbed_read("t", "lucas_dawn_2", 1, True, False)
    out.append(("a box whose chosen six uses none is read once, though its screen's top sixes hold some",
                "without_holds" not in r and len(calls) == 1 and r["held_in_screen"] and not r["held_used"],
                f"{len(calls)} search; {len(r['held_in_screen'])} held versions in the screen's top sixes"))
    return out


def web_checks():
    """The Sticky Web report (Ian, 2026-10-15): on a hand-built six whose
    Ariados carries the web, the fights it was laid in, the wins each way,
    and the check without it (stubbed) with its strongest other attack in
    its place; and, on a real Roark fight at a small budget, that keeping
    the moves chosen in each fight changes no fight's outcome."""
    out = []
    st = {"moves": {"p0": ["Sticky Web", "Bug Bite", "Poison Jab", "Shadow Sneak"], "p1": ["Tackle"]},
          "pokemon": {"p0": {"species": "Ariados", "moves": ["Sticky Web", "Bug Bite", "Poison Jab", "Shadow Sneak"]},
                      "p1": {"species": "Bidoof", "moves": ["Tackle"]}}}
    recs = [{"moves": ["Sticky Web", "Bug Bite", "Poison Jab", "Shadow Sneak", "Megahorn", "Night Shade"]},
            {"moves": ["Tackle"]}]
    real, unl = pt.Tally(), pt.Tally()
    for i in range(10):
        laid = i < 4
        real.add(("p0", "p1"), laid or i % 2 == 0, 1, False, [], ["Bug Bite"] + (["Sticky Web"] if laid else []))
    unl.add(("p0", "p1"), False, 2, False, [], ["Sticky Web"])
    seen = {}

    def read(st_, boss_keys, flags, teams, fights, cfg, procs=None, **_kw):
        seen["moves"] = list(st_["moves"]["p0"])
        t = pt.Tally()
        for i in range(fights):
            t.add(tuple(teams[0]), i % 2 == 0, 2, False, [])
        return t

    keep, g.plteam.read = g.plteam.read, read
    try:
        w = g.web_report(st, [], {}, ["p0", "p1"], [real, unl], recs, real.numbers(("p0", "p1")), 1, check=10)
    finally:
        g.plteam.read = keep
    out.append(("the reading reports the web's carriers, the fights it was laid in and the wins each way",
                w["carried_by"] == ["Ariados"] and w["real"] == {"fights": 10, "laid": 4, "won_laid": 4,
                                                                  "won_not_laid": 3}
                and w["unlucky"]["laid"] == 1, str({k: w[k] for k in ("carried_by", "real")})))
    out.append(("where the six carries it, it is read again without it, which says whether the wins lean on it",
                seen["moves"] == ["Bug Bite", "Poison Jab", "Shadow Sneak", "Megahorn"]
                and w["without"]["swapped"] == {"Ariados": "Megahorn"} and w["without"]["won"] == 0.5
                and w["leans"] and st["moves"]["p0"][0] == "Sticky Web",
                f"won {real.numbers(('p0', 'p1'))['won']:.0%} with it, {w['without']['won']:.0%} without"))
    w = g.web_report(st, [], {}, ["p1"], [real, unl], recs, real.numbers(("p0", "p1")), 1)
    out.append(("a six without it says so and reads nothing more", w == {"carried_by": []}, str(w)))

    # Keeping the chosen moves changes no fight's outcome.
    f = next(x for x in g.fights() if x["slug"] == "roark")
    recs = g.records(g.cut(g.roll("Roark", 1), f), f, 16, 1)
    key, v, _t = g.met(f, recs[0]["constant"])
    st, keys, boss_keys, flags = g.fight_state(key, recs, g.fs.player_items("Roark"), v, "roark")
    # Two members, so that the fights are short (they lose to Roark fast).
    team, cfg = keys[:2], {"budget": 2}
    pick = ("won", "deaths", "faints", "turns")
    plain = g.plteam.plplan.play(st, team, boss_keys, flags, 0, 5, cfg, "real")
    kept = g.plteam.plplan.play(st, team, boss_keys, flags, 0, 5, cfg, "real", record=[])
    with contextlib.redirect_stdout(io.StringIO()):
        t = pt.read(st, boss_keys, flags, [team], 1, cfg, procs=1, used=True)
    out.append(("keeping the moves chosen in each fight changes no fight's outcome",
                {k: plain[k] for k in pick} == {k: kept[k] for k in pick} and len(t.chose[tuple(team)]) == 1
                and t.chose[tuple(team)][0], f"{plain['turns']} turns; chose {t.chose[tuple(team)][0]}"))
    return out


ELEKID_LINE = {"SPECIES_ELEKID", "SPECIES_ELECTABUZZ", "SPECIES_ELECTIVIRE"}


def held_back_checks(by):
    """No box at the fights after Veilstone holds the Elekid line. From
    2026-10-21 the scorer held the Veilstone Elekid out of every box while
    Ian decided its gift's future; on 2026-11-02 he removed the gift from
    the game, so no source gives the line and HELD_BACK is empty."""
    found = []
    for slug in ("maylene", "wake", "byron"):
        f = by[slug]
        for s in g.SEEDS + ((g.PLANNED,) if slug in g.PLANNED_FIGHTS else ()):
            box = g.cut(g.roll(f["split"], s), f)
            found += [f"{slug} seed {s}: {c.species}" for c in box if c.species in ELEKID_LINE]
    return [("no box at Maylene, Wake or Byron offers the Elekid line, whose gift is gone",
             not found and not g.pboxes.HELD_BACK,
             "; ".join(found[:4]) or "the scorer's boxes, and the planned box at Maylene and Wake")]


def trade_checks(by):
    """The trades that cost a Pokemon (Ian, 2026-12-25, who missed Meloetta
    against Cynthia): offered where the run holds what the trader asks for,
    adding no roll, and never one side of a trade beside the other, in a six
    or across a seed's fights."""
    out, name = [], lambda c: c.species[len("SPECIES_"):].title()
    runs = {s: g.run_from(s) for s in range(1, 41)}
    index = {s: i for i, s in enumerate(pool.SPLITS)}
    seen, bad = set(), []
    for s, run in runs.items():
        for i, c in enumerate(run):
            if not c.gives:
                continue
            seen.add((name(c), name(c.gives)))
            before = [x for x in run[:i] if not x.gives]
            here = g.by_then(index[c.split], c.place)
            if c.gives not in before or (c.gives.falls is not None and c.gives.falls < here) \
                    or g.plrun.line(c.species) in {g.plrun.line(x.species) for x in before}:
                bad.append(f"run {s} {name(c)}")
    out.append(("a run is offered a trade where it holds, alive, what the trader asks for: Chatot, Suicune, Meloetta",
                not bad and seen == {("Chatot", "Tentacool"), ("Suicune", "Snover"), ("Meloetta", "Finneon")},
                "; ".join(bad[:4]) or str(sorted(seen))))

    # The first run with Meloetta stands in for a box: what it caught where
    # it got the Finneon and where it met the trader, and its starter.
    seed = next(s for s, run in runs.items() if s not in g.SEEDS and any(name(c) == "Meloetta" for c in run))
    whole = g.roll("League", seed)
    g.pboxes.TRADES = False
    try:
        plain = g.roll("League", seed)
    finally:
        g.pboxes.TRADES = True
    out.append(("with the trades off the rest of the box is untouched",
                plain == tuple(c for c in whole if not c.gives) and len(whole) > len(plain), f"{len(plain)} catches"))

    f = by["cynthia"]
    trade = next(c for c in whole if name(c) == "Meloetta")
    pond, met = trade.gives.area, trade.area
    caught = [c for c in whole if c.area in (pond, met) and (c == trade or not c.gives) or c.split is None]
    make = lambda hist=None: g.box(caught, f, 78, seed, hist)["records"]
    recs = make()
    mel = next(r for r in recs if r["species"] == "Meloetta")
    first = {area: next(r for r in recs if r["area"] == area and r is not mel) for area in (pond, met)}
    out.append(("Meloetta comes at the Finneon's level with Relic Song, and shares the place's catch",
                mel["caught_level"] == first[pond]["caught_level"] and mel["moves"][0] == "Relic Song"
                and mel["catch"] == first[met]["catch"] and mel["gives"] == {"species": "Finneon", "area": pond},
                f"run {seed}, level {mel['caught_level']}, {mel['moves'][:4]}"))

    # Whatever the margins say, a six takes one side.
    keys = [f"p{i}" for i in range(len(recs))]
    st = {"pokemon": dict(zip(keys, recs)), "moves": {k: r["moves"] for k, r in zip(keys, recs)},
          "copies": {it: 99 for r in recs for it in [*r["evolved_with"], *r["by_machine"].values()]}}
    st["copies"].update({it: 1 for r in recs for it in r["spends"]})
    M = np.array([[3.0, 3.0] if r is mel else [2.0, 1.0] for r in recs])
    six = [st["pokemon"][k] for k in pt.Slots(st, keys, M).team(keys)]
    alone = [k for k in keys if st["pokemon"][k]["area"] != pond]
    without = [st["pokemon"][k] for k in pt.Slots(st, alone, M[[keys.index(k) for k in alone]]).team(alone)]
    both = [pt.spends(st, keys[recs.index(r)]) for r in (mel, first[pond])]
    out.append(("no six holds Meloetta and the Finneon, or its place's own catch",
                mel not in six and mel in without and len(without) == 2 and pt.overspent(st, both) == 1,
                f"{[r['species'] for r in six]}, and without the Finneon {[r['species'] for r in without]}"))

    used = lambda r, slug, lvl: {r["area"]: [use_of(r, by[slug], lvl)]}
    early = g.box([caught[0], trade.gives], by["mars_1"], 19, seed)["records"]
    small = next(r for r in early if r["species"] == "Finneon")
    has = lambda hist: {r["species"] for r in make(hist)}
    lum, own = first[pond], first[met]
    got = [("Meloetta" in has(h), lum["species"] in has(h), own["species"] in has(h)) for h in
           (used(small, "mars_1", 19), used(lum, "cyrus_3", 65), used(own, "cyrus_3", 65), used(mel, "cyrus_3", 65))]
    out.append(("a seed's earlier fight binds the trade: an unevolved Finneon leaves it open, either side used settles it",
                got == [(True, True, True), (False, True, True), (False, True, True), (True, False, False)], str(got)))
    return out


def ability_checks(by):
    """A catch's regular ability is rolled, and an Ability Capsule swaps it
    (Ian's yes, 2026-12-25). Until then every Pokemon in a box had its first."""
    out, blob = [], fs.calc.blob()["poks"]
    box = lambda slug, seed, lvl, hist=None, **how: g.box(g.cut(g.roll(by[slug]["split"], seed), by[slug]), by[slug], lvl, seed, hist, **how)["records"]
    late = {s: box("aaron", s, 72, holds=False) for s in g.SEEDS}
    two = [r for recs in late.values() for r in recs if r["other"]]
    second = sum(r["ability"] == blob[r["species"]]["abilities"]["1"] for r in two)
    out.append(("a catch with two regular abilities has either about as often", 0.4 < second / len(two) < 0.6,
                f"the second in {second} of {len(two)}"))
    odd = [r["species"] for recs in late.values() for r in recs
           if r["ability"] not in [blob[r["species"]]["abilities"].get(n) for n in "01"]
           or (r["ability"] in fs.NO_WEATHER_ABILITY and r["other"])]
    out.append(("never a hidden one", not odd, str(odd)))
    was = fs.calc.blob
    fs.calc.blob = lambda: {"poks": {"Stormy": {"abilities": {"0": "Levitate", "1": "Drizzle", "H": "Static"}}}}
    got = [g.regular("Stormy", n) for n in (0, 1)]
    fs.calc.blob = was
    out.append(("nor one that sets weather, rolled or by a Capsule", got == [("Levitate", None)] * 2, str(got)))

    early = {r["catch"]: r["slot"] for r in box("roark", 1, 15, holds=False)}
    now = {r["catch"]: r["slot"] for r in late[1]}
    out.append(("it is rolled once a run: the same slot at Roark and at Aaron, evolved or not",
                all(now[c] == n for c, n in early.items() if c in now) and len(set(early.values())) == 2, f"{len(early)} catches"))
    g.ROLLED = False
    try:
        plain = box("aaron", 1, 72)
    finally:
        g.ROLLED = True
    whole = box("aaron", 1, 72)
    bare = lambda recs: [{k: v for k, v in r.items() if k not in ("ability", "other", "slot", "left")} for r in recs]
    out.append(("switched off, the box is the one from before: the first abilities, no Capsule, the rest the same",
                all(r["ability"] == blob[r["species"]]["abilities"]["0"] for r in plain)
                and bare(plain) == bare([r for r in whole if not r["swapped"]]), f"{len(plain)} and {len(whole)} members"))

    swaps = lambda recs: [r for r in recs if r["swapped"]]
    before, wake = box("maylene", 1, 38), box("wake", 1, 42)
    out.append(("no Capsule before Wake's split, and from then each member also comes with its other ability",
                not swaps(before) and len(swaps(wake)) == sum(bool(r["other"]) and not r["swapped"] for r in wake) > 10
                and all(r["ability"] != r["other"] for r in swaps(wake)), f"{len(swaps(before))} and {len(swaps(wake))}"))
    over = {}
    for slug, recs in (("wake", wake), ("aaron", whole)):
        first = {r["catch"]: r for r in reversed(swaps(recs)) if not r["evolved_with"] and set(r["spends"]) <= set(r["left"])}
        st = {"pokemon": dict(enumerate(first.values())), "moves": {n: [] for n in range(len(first))}}
        st["copies"] = dict(recs[0]["left"])
        over[slug] = [pt.overspent(st, [pt.spends(st, n) for n in range(k)]) for k in (1, 2, 3, 4)]
    out.append(("a six swaps no more than the run has: one at Wake, three at the League",
                over == {"wake": [0, 1, 2, 3], "aaron": [0, 0, 0, 1]}, str(over)))
    st, keys, _bk, _fl = g.fight_state(g.met(by["wake"], "SPECIES_TURTWIG")[0], wake[:3] + swaps(wake)[:3], fs.player_items("Wake"),
                                       g.met(by["wake"], "SPECIES_TURTWIG")[1], "wake", "Wake")
    out.append(("the fight counts the Capsules the run has", st["copies"][g.CAPSULE] == 1, str(st["copies"][g.CAPSULE])))

    s = swaps(wake)[0]
    own = next(r for r in wake if r["catch"] == s["catch"] and not r["swapped"] and r["hold"] == s["hold"])
    then = {}
    for r in (s, own):
        hist = {r["area"]: [use_of(r, by["wake"], 42)]}
        then[r["ability"]] = [(x["ability"], x["swapped"], g.CAPSULE in x["spends"]) for x in box("candice", 1, 53, hist)
                              if x["catch"] == s["catch"] and not x["held"] and x["take"] == s["take"]]
    out.append(("a swap lasts for the seed's later fights and is paid for, and a member used as it was may be swapped yet",
                then == {s["ability"]: [(s["ability"], True, False)], own["ability"]: [(own["ability"], False, False), (s["ability"], True, True)]},
                str(then)))

    # Turning an ability round is weighed by play, like the items.
    pair = {"a": own, "b": s, "c": wake[1]}
    st = {"pokemon": pair, "moves": {k: r["moves"] for k, r in pair.items()}, "copies": {g.CAPSULE: 1}}
    six = pick.Setup(("a", "c"), (tuple(own["moves"][:4]), tuple(wake[1]["moves"][:4])), (None, None), 0)
    back = six._replace(team=("b", "c"))
    none = dict(st, copies={g.CAPSULE: 0})
    out.append(("the tuning tries a member with its other ability while a Capsule is left, and without it",
                pick._ability_changes(st, six) == [back] and pick._ability_changes(st, back) == [six]
                and pick._ability_changes(none, six) == [], ""))
    return out


def left_alone_checks(by):
    """A move the player doesn't teach though the game still has it (Ian,
    2026-12-29, on Metagross's Shift Gear)."""
    out, f = [], by["flint"]
    moves = lambda seed: {(r["catch"], r["label"]): r["moves"] for r in g.records(g.cut(g.roll(f["split"], seed), f), f, 78, seed)}
    for seed in range(1, 40):
        now = moves(seed)
        if any(label == "Metagross" for _c, label in now):
            break
    was, g.NOT_TAUGHT = g.NOT_TAUGHT, {}
    try:
        then = moves(seed)
    finally:
        g.NOT_TAUGHT = was
    differ = [(k, [m for m in then[k] if m not in now[k]]) for k in then if then[k] != now[k]]
    out.append(("Metagross is offered without Shift Gear, and nothing else changes", now.keys() == then.keys() and bool(differ)
                and all(k[1] == "Metagross" and gone == ["Shift Gear"] for k, gone in differ), str(differ)))
    return out


def once_a_run_checks(by):
    """Ability Capsules and tutors' moves count over the whole run (Ian's
    card, 2026-12-28). Until then every fight had the run's whole stock again:
    over one run's sixes 12, 13 and 7 Pokemon were swapped with three
    Capsules, and a tutor's move, taught once a run, cost nothing at all."""
    out = []
    lvl = {"wake": 42, "candice": 53, "cyrus_2": 60, "barry_6": 70}
    make = lambda slug, hist=None, also=(), later=None: g.box(
        g.cut(g.roll(by[slug]["split"], 1), by[slug]), by[slug], lvl[slug], 1, hist, also=also, later=later)["records"]
    group = lambda us: {a: [u for u in us if u["area"] == a] for a in {u["area"] for u in us}}
    new = lambda recs: {r["catch"] for r in recs if r["swapped"] and g.CAPSULE in r["spends"]}
    paid = lambda recs: {r["catch"] for r in recs if r["swapped"] and not r["spends"]}
    wake = make("wake")
    alive = sorted(new(wake) & new(make("barry_6")))
    a, b, c, d = [next(r for r in wake if r["catch"] == x and r["swapped"] and not r["held"]) for x in alive[:4]]
    at = [r["catch"] for r in (a, b, c, d)]
    use = lambda r, slug: use_of(r, by[slug], lvl[slug])

    def left(slug, us, **how):
        recs = make(slug, group(us), **how)
        return len(new(recs)), paid(recs), recs[0]["left"][g.CAPSULE]
    one, two = [use(a, "wake")], [use(a, "wake"), use(b, "wake")]
    got = [left("candice", one), left("cyrus_2", one)[1:], left("cyrus_2", two), left("barry_6", two)[1:]]
    out.append(("the run's Capsules are not handed out again: one owned and spent at Wake leaves none at Candice, two at Cyrus 2 "
                "leave none, and Barry 6 brings one more",
                got == [(0, {at[0]}, 0), ({at[0]}, 1), (0, set(at[:2]), 0), (set(at[:2]), 1)], str(got)))
    recs = make("barry_6", group(two))
    six = [collections.Counter(next(r for r in recs if r["catch"] == x and r["swapped"])["spends"]) for x in at[:2] + sorted(new(recs))[:2]]
    out.append(("so a six there takes the two it has, and one new",
                [pt.overspent({"copies": recs[0]["left"]}, six[:n]) > 0 for n in (2, 3, 4)] == [False, False, True], str(six)))

    # Starting from an earlier run: what its later sixes swapped is kept for them.
    offers = lambda later, **how: new(make("wake", later=group(later), **how))
    mine = [offers([use(b, "candice")]), offers([use(b, "cyrus_2")]), offers([use(b, "cyrus_2"), use(c, "cyrus_2")]),
            offers([use(x, "cyrus_2") for x in (b, c, d)]), offers([use(b, "candice")], also=[use(a, "wake")])]
    out.append(("a Capsule a later six of the last run needs goes to no one else, one this fight's six had can",
                mine[0] == {at[1]} and mine[1] == mine[4] == new(wake) and mine[2] == set(at[1:3])
                and len(mine[3]) == 2 and mine[3] < set(at[1:]),
                str([len(x) for x in mine])))

    tutor = lambda r, m: (r.get("by_machine") or {}).get(m) == g.TUTOR + m
    m = "Icy Wind"
    can = [r for r in wake if tutor(r, m)]
    st, *_ = g.fight_state(g.met(by["wake"], "SPECIES_TURTWIG")[0], can[:2], fs.player_items("Wake"),
                           g.met(by["wake"], "SPECIES_TURTWIG")[1], "wake", "Wake")
    st["moves"] = {k: [m] for k in st["moves"]}
    over = [pt.overspent(st, [pt.spends(st, k) for k in ks]) for ks in (["p0"], ["p0", "p1"])]
    out.append(("one six has a tutor's move once", over == [0, 1] and len({r["catch"] for r in can}) > 1, str(over)))
    who = can[0]
    then = g.used_at(who, by["wake"], lvl["wake"], [m, "Tackle"])
    after = make("candice", {who["area"]: [then]})
    later = make("wake", later={who["area"]: [dict(then, fight="candice", split="Candice")]})
    knows = lambda recs: {r["catch"] for r in recs if m in r["moves"]}
    levels = {r["catch"] for r in wake + after if m in r["moves"] and not tutor(r, m) and m not in r["tutored"]
              and m not in r["by_machine"]}
    out.append(("once taught it stays that catch's, free from then on, and nobody else learns it",
                then["tutored"] == [m] and knows(after) - levels == {who["catch"]} and not any(tutor(r, m) for r in after)
                and g.used_at(next(r for r in after if r["catch"] == who["catch"]), by["candice"], 53, ["Tackle"])["tutored"] == [m],
                f"{sorted(knows(after) - levels)}, by level {sorted(levels)}"))
    out.append(("and one a later six of the last run needs is kept for it",
                {r["catch"] for r in later if tutor(r, m)} == {who["catch"]}, str({r["catch"] for r in later if tutor(r, m)})))
    return out


def held_item_checks(by):
    """A six may hold anything the run has by then, Berries too (Ian, card,
    2026-12-29). Until then the readings handed out a type booster of each
    type, Leftovers, Sitrus Berries and the Macho Brace, and nothing else."""
    out = []
    short = {s: collections.Counter({**{it: 1 for it in fs.player_items(s)["boosters"].values()},
                                     **{it: n for it, n in fs.player_items(s).items() if n and it != "boosters"}}) for s in g.pool.SPLITS}
    full = {s: g.run_items(s)["every"] for s in g.pool.SPLITS}
    out.append(("a run can hold all the scorer's rule hands out and more, and nothing the simulator does not play",
                all(n <= full[s].get(it, 0) for s in short for it, n in short[s].items())
                and len(full["Gardenia"]) > 15 and len(full["League"]) > 120
                and "Leppa Berry" not in full["League"] and full["Gardenia"].get("Eviolite", 0) <= full["League"]["Eviolite"] == 1,
                f"{len(full['Gardenia'])} kinds at Gardenia, {len(full['League'])} at the League"))

    f = by["candice"]
    key, v, _t = g.met(f, "SPECIES_TURTWIG")
    recs = g.box(g.cut(g.roll("Candice", 1), f), f, 53, 1)["records"]
    grows = next(r for r in recs if g.calc.can_evolve().get(r["species"]) and not r["swapped"])
    weak = next(r for r in recs if r["catch"] != grows["catch"] and not r["swapped"]
                and fs.effectiveness(g.calc.blob(), "Rock", g.calc.blob()["poks"][r["species"]]["types"]) > 1)
    some = [r for r in recs if r["catch"] in (grows["catch"], weak["catch"])]
    stock = dict(g.run_items("Candice"), every={"Eviolite": 1, "Charti Berry": 1, "Occa Berry": 1, "Sitrus Berry": 99, "Leftovers": 1,
                                                "Magnet": 1, "Zap Plate": 1})
    make = lambda rs: g.fight_state(key, rs, stock, v, "candice", "Candice")
    st, keys, bk, _fl = make(some)
    types = {fs.move(m).type for e in bk for m in st["moves"][e] if fs.move(m).damaging()}
    if "Rock" not in types:
        st["moves"][bk[0]] = [*st["moves"][bk[0]], "Rock Slide"]
    at = lambda r: next(k for k, x in st["pokemon"].items() if "#" not in k and x.get("catch") == r["catch"]
                        and x["path"] == r["path"] and bool(x["swapped"]) == bool(r["swapped"]))
    pair = pick.Setup((at(grows), at(weak)), (tuple(grows["moves"][:4]), tuple(weak["moves"][:4])), ("Sitrus Berry", None), 0)
    asked = []

    def again(wants):
        asked.extend(wants)
        return make([dict(some[keys.index(k)], holds=it) for k, it in wants])
    new, bk2, _fl2, [six] = pick.fitted(st, bk, [pair], again)
    same = all(st["rows"][w, pair.team[0], d]["moves"] == r["moves"] for (w, a, d), r in new["rows"].items()
               if a == six.team[0] and d in bk)
    out.append(("a six's members are rowed again for each item only their rows can count, and as before without one",
                bk2 == bk and same and {(pair.team[0], "Eviolite"), (pair.team[1], "Charti Berry")} <= set(asked)
                and ("Fire" in types or not any(it == "Occa Berry" for _k, it in asked)), str(sorted({it for _k, it in asked if it}))))
    wears = pick.wear(new, six, ("Eviolite", "Leftovers"))
    e = bk[0]
    w = next(w for w, a, d in new["rows"] if (a, d) == (e, six.team[0]))
    hits = lambda k: {m: sum(r["rolls"]) for m, r in new["rows"][w, e, k]["moves"].items() if "rolls" in r}
    bare, shield = hits(six.team[0]), hits(wears.team[0])
    out.append(("an Eviolite's holder stands under rows that take a third less, and goes back without it",
                wears.team[0] != six.team[0] and wears.team[1] == six.team[1] and pick.wear(new, wears, six.held) == six
                and any(bare.values()) and all(0.6 < shield[m] / bare[m] < 0.75 for m in bare if bare[m] > 200),
                f"{bare} against {shield}"))
    hands = pick._hands(new, six, pick.in_stock(new["item_stock"], [new["pokemon"][k] for k in six.team]))
    out.append(("the tuning weighs each on whom it can help, under the key its rows are at",
                hands[0]["Eviolite"] == (wears.team[0], "Eviolite") and hands[0]["Leftovers"] == (six.team[0], "Leftovers")
                and {"Leftovers", "Sitrus Berry", "Charti Berry"} <= set(hands[1])
                and ("Eviolite" in hands[1]) == g.calc.can_evolve().get(weak["species"], False), str([sorted(h) for h in hands])))
    other = pick.plteam.twin(new, wears.team[0])
    if other:
        out.append(("its other ability comes with the same item on", new["pokemon"][other].get("holds") == "Eviolite", ""))

    # One of each: two Electric attackers take the Magnet and the Zap Plate,
    # a third goes without, and a booster evolved with is gone.
    zap = {"split": "Candice", "pokemon": {k: {} for k in "abc"}, "item_stock": {"every": {"Magnet": 1, "Zap Plate": 1}}}
    three = pick.Setup(tuple("abc"), (("Thunderbolt",),) * 3, ("Magnet", None, None), 0)
    given = lambda st, *worth: pick.weigh_items(st, three, lambda hands: [[[0.0] + [w] * (len(h) - 1) for w, h in zip(worth, hands)]] * 2)[1].held
    spent = dict(zap, pokemon={"a": {"evolved_with": ["ITEM_MAGNET"]}, "b": {}, "c": {}})
    got = [given(zap, 0.3, 0.2, 0.1), given(zap, 0.1, 0.2, 0.3), given(spent, 0.1, 0.2, 0.3)]
    out.append(("every booster of a type is there to hold, once each, less one spent evolving",
                got == [("Magnet", "Zap Plate", None), (None, "Magnet", "Zap Plate"), (None, None, "Zap Plate")]
                and not pick.has_items(spent, three) and pick.has_items(zap, three), str(got)))
    return out


def planned_checks():
    """The planned-box sample (Ian, 2026-10-15): the option adds the planning
    player's box to the four sample fights only, read in play order like a
    seed; its catches keep the planner's waits; it reads as any box does,
    and the summary shows it beside the random boxes, outside their pool."""
    out = []
    todo = g.jobs(None, ("boss",), g.SEEDS, True)
    planned = [slug for slug, s in todo if s == g.PLANNED]
    w = g.waits_on(("gardenia", g.PLANNED), todo)
    out.append(("the option adds the planned box to Mars 1, Gardenia, Maylene and Wake, read in play order",
                planned == list(g.PLANNED_FIGHTS) and ("mars_1", g.PLANNED) in w and ("gardenia", 1) in w
                and not any(s == g.PLANNED for _x, s in g.jobs(None, ("boss",), g.SEEDS))
                and g.box_dir("t", "wake", g.PLANNED).endswith("boxplanned"), f"{planned}; Gardenia waits on {w}"))
    plan = g.planned("Gardenia")
    waited = [c for c in plan[1:] if c.place is None]
    by = {f["slug"]: f for f in g.fights()}
    mars, gard = g.cut(plan, by["mars_1"]), g.cut(plan, by["gardenia"])
    out.append(("the planned box keeps the planner's waits: a catch it came back for is made at its split's end",
                plan[0].split is None and waited and all(c.split == "Gardenia" for c in waited)
                and not set(waited) & set(mars) and set(waited) <= set(gard) and len(gard) == len(plan),
                f"{len(plan)} catches, {len(waited)} waited for: {', '.join(c.area for c in waited)}"))
    r, calls = stubbed_read("t", "mars_1", g.PLANNED, False, False)
    out.append(("a planned box reads as any box does", r["seed"] == g.PLANNED and len(calls) == 1
                and len({x.rsplit(" (", 1)[1] for x in r["box"]}) == len(mars) and r["chosen"],
                f"{len(r['box'])} members, starter {r['starter']}"))
    with tempfile.TemporaryDirectory() as tmp:
        keep, g.OUT = g.OUT, tmp
        try:
            for seed, res in ((1, dict(r, seed=1, real=dict(r["real"], won=0.5))), (g.PLANNED, r)):
                os.makedirs(g.box_dir("t", "mars_1", seed))
                with open(os.path.join(g.box_dir("t", "mars_1", seed), "result.json"), "w") as fh:
                    json.dump(res, fh)
            pooled = g.results("t")
            table = g.planned_table("t", by)
        finally:
            g.OUT = keep
    out.append(("the summary shows the planned box beside the random boxes, which alone are pooled",
                [x["seed"] for x in pooled["mars_1"]] == [1]
                and any(t.startswith("| Mars 1 |") and "| 90% |" in t and "| 50% |" in t for t in table),
                table[-1] if table else "no table"))
    return out


def screen_score(M, rows):
    """The screen's score of one six (plteam.score_sixes' reckoning), from
    its members' rows of the margin table."""
    top = np.sort(M[rows], axis=0)
    return float((np.clip(top[-1], -3, 3) + 0.3 * np.clip(top[-2], 0, 3)).sum() - 2.0 * (top[-1] <= 0).sum())


def search_checks():
    """A catch's versions share one slot (Ian, 2026-10-21): on Maylene's box
    1 (41 catches, each held version beside its catch), the fights stubbed,
    the screen's top sixes differ from one another in two catches or more,
    and every six the screen, the race and the loop read takes one version
    of each of its catches, the one that gives that six the screen's best
    score. On a box of seven catches, one with a held version, the race
    counts seven sixes, not thirteen."""
    out = []
    s = g.setup("t", "maylene", 1)
    recs = s["built"]["records"]
    st, keys, boss_keys, flags = g.fight_state(s["key"], recs, s["stock"], s["v"], "maylene")
    sixes, _scores, M, _moves = pt.screen(st, keys, boss_keys)
    pos = {k: i for i, k in enumerate(keys)}
    catch = {k: st["pokemon"][k]["catch"] for k in keys}
    versions = {}
    for k in keys:
        versions.setdefault(catch[k], []).append(k)
    seen = []
    rng = __import__("random").Random(3)

    def read(st_, bk, fl, teams, fights, cfg, luck="real", seed0=0, procs=None, tally=None, used=False):
        tally = tally or pt.Tally()
        for t in teams:
            seen.append(tuple(t))
            for _i in range(fights):
                tally.add(tuple(t), rng.random() < 0.6, rng.randrange(3), False,
                          [(st_["pokemon"][t[0]]["species"], st_["pokemon"][bk[0]]["species"])])
        return tally

    keep, pt.read = pt.read, read
    try:
        _cands, po, _w = pt.race(st, keys, boss_keys, flags, sixes, {}, rounds=2, log=lambda *_a: None)
        best = max(po.rows, key=po.score)
        pt.improve(st, keys, boss_keys, flags, M, best, po, check=2, log=lambda *_a: None)
    finally:
        pt.read = keep

    def best_of(team):
        return max(screen_score(M, [pos[k] for k in c]) for c in itertools.product(*(versions[catch[k]] for k in team)))

    teams = list(dict.fromkeys([tuple(t) for t in sixes] + seen))
    two = [t for t in teams if len({catch[k] for k in t}) < len(t)]
    worse = [t for t in teams if screen_score(M, [pos[k] for k in t]) < best_of(t) - 1e-9]
    close = [(a, b) for a, b in itertools.combinations(sixes, 2)
             if len({catch[k] for k in a} - {catch[k] for k in b}) < 2]
    held = sum(any(st["pokemon"][k]["held"] for k in t) for t in teams)
    out.append(("every six the screen, the race and the loop read takes its catches' best versions for it",
                not two and not worse and held > 0 and len(teams) > 16,
                f"{len(teams)} sixes, {held} with a held version; {len(worse)} not at their best versions, "
                f"{len(two)} with two of one catch"))
    out.append(("the screen's top sixes differ from one another in two catches or more", not close,
                f"{len(close)} pairs of its {len(sixes)} top sixes share five catches"))

    # Holds do not multiply the sixes: seven catches, one with a held
    # version, make seven sixes.
    ks = [f"p{i}" for i in range(8)]
    small = {"pokemon": {k: {"catch": "A" if k in ("p0", "p1") else k, "held": k == "p1", "species": "Bidoof"}
                         for k in ks}}
    m = np.clip(np.round(np.random.default_rng(5).normal(size=(8, 4)) * 2) / 2, -3, 3)
    try:
        sl = pt.Slots(small, ks, m)
        got = (len(sl.slots), pt.round_size(sl.slots, 100), pt.spread_room(sl.slots, []))
        team = sl.team(["p0", "p2", "p3", "p4", "p5", "p6"])
        best_ok = screen_score(m, [ks.index(k) for k in team]) >= max(
            screen_score(m, [ks.index(v), 2, 3, 4, 5, 6]) for v in ("p0", "p1")) - 1e-9
    except AttributeError as e:
        got, best_ok = str(e), False
    out.append(("a catch's versions share one slot: seven catches, one held version, make seven sixes",
                got == (7, (6, 7), 5) and best_ok, str(got)))
    out.append(quick_versions())
    out += [earlier_player(), a_story_changed()]
    return out


def quick_versions():
    """A six's best versions are found all at once, and are those a weighing
    of the combinations one by one finds: the fewest items over what the run
    has, then the best score, then the first drawn up. One by one, the
    screen of a big box took nine minutes (Cynthia, 2026-12-25)."""
    dice, wrong, seen = np.random.default_rng(7), 0, 0
    for trial in range(40):
        size, ks, mons = int(dice.integers(1, 7)), [], {}
        for c in range(size):
            for v in range(int(dice.integers(1, 5))):
                ks.append(f"p{len(ks)}")
                mons[ks[-1]] = {"catch": f"c{c}", "held": v > 0, "species": "Bidoof",
                                "evolved_with": [it for it in ("STONE", "CAPSULE", "TM") if dice.random() < 0.3]}
        st = {"pokemon": mons, "copies": {"STONE": 1, "CAPSULE": 0, "TM": 2} if trial % 4 else None}
        m = np.round(dice.normal(size=(len(ks), 5)) * 2) / 2
        sl = pt.Slots(st, ks, m)
        plain = lambda six: (-pt.overspent(st, [pt.spends(st, k) for k in six]),
                             float(pt.score_rows(m[[ks.index(k) for k in six]])))
        want = max(itertools.product(*(sl.cands[s] for s in sl.slots)), key=plain)      # the first of the best
        really, asked = pt.overspent, []
        pt.overspent = lambda *a: asked.append(a) or really(*a)
        try:
            score, six = sl.best(sl.slots)
        finally:
            pt.overspent = really
        wrong += (score, six) != (plain(want)[1], tuple(sorted(want, key=ks.index)))
        seen += len(asked)
    return ("a six's best versions are weighed all at once, and are the ones a weighing one by one finds",
            not wrong and not seen, f"{wrong} of 40 differ; {seen} combinations weighed one by one")


def earlier_player():
    """A search starts from the player the last run left for the box, its six
    found again in the box as it is now, where the box and the run's items
    still allow it. A Capsule or a tutor's move that has gone to another catch
    since, or that the six had twice, does not lose it the six."""
    from . import plfastpick as pick
    rec = lambda area, label, **more: dict({"area": area, "label": label, "caught": "SPECIES_X", "hold": {}, "take": {},
                                            "swapped": False, "evolved_with": [], "by_machine": {"Toxic": "ITEM_TM06"}}, **more)
    recs = [rec("Route 203", "B"), rec("Route 202", "A"), rec("Route 202", "A held", hold={"SPECIES_X": 40}),
            rec("Route 203", "B (spare TMs)")]
    keys = [f"p{i}" for i in range(4)]
    st = {"pokemon": dict(zip(keys, recs)), "moves": {k: ["Tackle", "Toxic", "Roost"] for k in keys},
          "copies": {"ITEM_TM06": 1}, "item_stock": {"boosters": {}, "Leftovers": 1, "Sitrus Berry": 0, "Macho Brace": 0}}
    six = pick.Setup(("p7", "p9"), (("Tackle",), ("Toxic", "Roost")), (None, "Leftovers"), 1)
    was = {"how": g.FAST, "chosen": [dict(g.use(r), label=r["label"]) for r in recs[2:]], "foes": ["a", "b"], "tuned": [], "worth": 0.9, "practice": []}
    more = dict(was, chosen=[dict(was["chosen"][0], path=1), dict(was["chosen"][1], path=2, swapped=True)])
    two = dict(more, chosen=[dict(u, swapped=True) for u in more["chosen"]])
    taught = six._replace(moves=(("Tackle",), ("Toxic", "Roost", "Superpower")))
    paths = [dict(r, path=n, other="Other") for r, n in zip(recs, (3, 4, 1, 2))]
    no_tm, no_roost = dict(st, copies={"ITEM_TM06": 0}), dict(st, moves=dict(st["moves"], p0=["Toxic"], p3=["Toxic"]))
    with tempfile.TemporaryDirectory() as tmp:
        keep, g.OUT = g.OUT, tmp
        try:
            for run, r, left in (("last", was, six), ("old", dict(was, how=g.OLD), six), ("spent", more, taught),
                                 ("twice", two, six._replace(moves=(("Tackle", "Superpower"), ("Roost", "Superpower"))))):
                at = g.box_dir(run, "wake", 1)
                os.makedirs(at)
                pick.save_player(os.path.join(at, "player.npz"), {"setup": left, "weights": [], "hints": {}})
                with open(os.path.join(at, "result.json"), "w") as fh:
                    json.dump(r, fh)
            got = g.earlier("last", "wake", 1, st, keys, recs, 2)
            # Its six stands in the order it was practised in, though the box
            # lists it otherwise (a member whose ability was swapped in tuning).
            turned = g.earlier("last", "wake", 1, st, keys[2:] + keys[:2], recs[2:] + recs[:2], 2)
            spent = g.earlier("spent", "wake", 1, st, keys, paths, 2)
            # Both had the tutor's Superpower and a Capsule, with one of each.
            both = [dict(r, by_machine={"Toxic": "ITEM_TM06", "Superpower": g.TUTOR + "Superpower"},
                         left={g.CAPSULE: 1, g.TUTOR + "Superpower": 1}) for r in paths]
            both += [dict(r, swapped=True, spends=[g.CAPSULE]) for r in both[2:]]
            know = {f"p{i}": ["Tackle", "Toxic", "Roost", "Superpower"] for i in range(6)}
            twice = g.earlier("twice", "wake", 1, dict(st, moves=know, pokemon=dict(zip(know, both)), copies=dict(
                st["copies"], **both[0]["left"])), list(know), both, 2)
            none = [g.earlier(run, "wake", seed, s, keys, recs, foes) for run, seed, s, foes in
                    (("last", 2, st, 2), ("last", 1, no_tm, 2), ("last", 1, no_roost, 2), ("last", 1, st, 3), ("old", 1, st, 2))]
        finally:
            g.OUT = keep
    return ("a search starts from the last run's player, and from none the box can't field any more",
            got["setup"] == six._replace(team=("p2", "p3")) and got["worth"] == 0.9 and none == [None] * 5
            and turned and turned["setup"].team == ("p2", "p3") and spent
            and spent["setup"] == six._replace(team=("p2", "p3"))
            and twice and twice["setup"] == six._replace(team=("p4", "p3"), moves=(("Tackle", "Superpower"), ("Roost",))),
            f"{spent and spent['setup']}, {twice and twice['setup']}, {got['setup'].team}, {turned and turned['setup'].team}, {none}")


def a_story_changed(seed=3, dice=3, last="cyrus_1"):
    """One run picks sixes at random in play order, held-back and swapped
    members and tutors' moves among them, never more than the run has. A
    second starts from it and picks others for half its fights. The first
    run's six for every fight still to come has to stay in the second's box,
    or that fight would read worse with nothing changed in the game
    (2026-12-27: 47 of 138 boxes lost it). On these dice Cyrus 1 loses its
    six unless the Capsules it needs are kept for it (plgoal3.purse)."""
    rng = random.Random(dice)
    boss = {f["slug"] for f in g.fights() if f["kind"] != g.ACE}
    order = [s for s in g.play_order() if s in boss]
    order = order[:order.index(last) + 1]

    def six_of(recs):
        odd = [r for r in recs if r["held"] or r["swapped"] or r["take"]]
        out, spent = [], collections.Counter()
        for r in rng.sample(odd, min(3, len(odd))) + rng.sample(recs, len(recs)):
            can = [m for m, it in r["by_machine"].items() if it == g.TUTOR + m and not spent[it]]
            four = can[:1] if rng.random() < 0.3 else []
            cost = collections.Counter([it for it in r["spends"] if it in r["left"]] + [g.TUTOR + m for m in four])
            if len(out) < 6 and r["catch"] not in {x["catch"] for x, _f in out} and all(
                    n + spent[it] <= r["left"][it] for it, n in cost.items()):
                out.append((r, four))
                spent += cost
        return out

    def story(run, start=None):
        kept, lost = 0, []
        for slug in order:
            s = g.setup(run, slug, seed, spares=False, start=start)
            recs, was = s["built"]["records"], []
            if start:
                with open(os.path.join(g.box_dir(start, slug, seed), "result.json")) as fh:
                    was = [next(((r, u["tutored"]) for r in recs if g.same_mon(r, u) and set(u["tutored"]) <= set(r["moves"])), None)
                           for u in json.load(fh)["chosen"]]
                    if None not in was:
                        cost = collections.Counter(it for r, four in was for it in
                                                   [x for x in r["spends"] if x in r["left"]] + [r["by_machine"][m] for m in four if m in r["by_machine"]])
                        was = was if all(n <= recs[0]["left"][it] for it, n in cost.items()) else [None]
                if None in was:
                    lost.append(slug)
            keep = was and None not in was and rng.random() < 0.5
            kept += bool(keep)
            at = g.box_dir(run, slug, seed)
            os.makedirs(at)
            with open(os.path.join(at, "result.json"), "w") as fh:
                json.dump({"chosen": [g.used_at(r, s["f"], s["lvl"], four) for r, four in (was if keep else six_of(recs))]}, fh)
        return kept, lost
    with tempfile.TemporaryDirectory() as tmp:
        keep_out, g.OUT = g.OUT, tmp
        try:
            story("before")
            kept, lost = story("after", "before")
        finally:
            g.OUT = keep_out
    return ("a better six for one fight never costs a later one the six it had", not lost and 0 < kept < len(order),
            f"{len(order)} fights, {kept} sixes kept, lost at {lost or 'none'}")


def playoff_checks():
    """The play-off (Ian, 2026-10-21, his option 1) on Gardenia's box 1,
    whose Will-O-Wisp Fletchinder, Swagger Luxio and Yawn Bibarel the screen
    drops as dominated, the fights stubbed. A race finalist is played with
    every other version of each member, one swap at a time, on the fights
    the race read it on; a swap scoring better by the race's tally is kept;
    where two win, their combination is played and kept if it holds. A held
    version plays with the moves its hold brings. A box without held
    versions plays no swap."""
    out = []
    s = g.setup("t", "gardenia", 1)
    recs = s["built"]["records"]
    st, keys, bk, fl = g.fight_state(s["key"], recs, s["stock"], s["v"], "gardenia")
    sixes, _sc, M, _mv = pt.screen(st, keys, bk)
    sl = pt.Slots(st, keys, M)
    key = {pt.member_name(st["pokemon"][k]): k for k in keys}
    wanted = {"Fletchinder (Fletchling held to 25)": "Will-O-Wisp", "Luxio (Shinx held to 25)": "Swagger",
              "Bibarel (Bidoof held to 25)": "Yawn"}
    held = [key[n] for n in wanted]
    dominated = all(k not in sl.cands[sl.slot_of[k]] for k in held)
    on_time = [sl.slot_of[k] for k in held]
    fin = tuple(sorted(on_time + [k for k in sixes[0] if sl.slot_of[k] not in on_time][:3], key=keys.index))
    played, moves = [], {}

    def play_jobs(st_, bk_, fl_, jobs, procs=None, tally=None):
        t = tally or pt.Tally()
        for team, seed, _cfg, luck, _used in jobs:
            names = {pt.member_name(st_["pokemon"][k]) for k in team}
            for k in team:
                moves[pt.member_name(st_["pokemon"][k])] = list(st_["moves"][k])
            fletch, bib = "Fletchinder (Fletchling held to 25)" in names, "Bibarel (Bidoof held to 25)" in names
            won = fletch or (bib and seed % 10 < 8) or seed % 10 < 5
            t.add(team, won, 0 if fletch and bib else 1, False, [], fight=(seed, luck))
            played.append((team, seed))
        return t

    keep = getattr(pt, "play_jobs", None)
    pt.play_jobs = play_jobs
    screen_four = {k: list(st["moves"][k]) for k in keys}
    left = None
    try:
        race = pt.Tally()
        for i in range(10):
            race.add(fin, i < 5, 1, False, [], fight=(100 + i, "real"))
        finalists, record = pt.playoff(st, bk, fl, [fin], race, {}, sl, log=lambda *_a: None)
        # Fix 3 (Ian, 2026-10-21): a version the play-off tried and did not
        # keep goes back to the screen's four.
        left = {pt.member_name(st["pokemon"][k]): st["moves"][k] for k in keys
                if k not in finalists[0] and st["moves"][k] != screen_four[k]}
        names = [pt.member_name(st["pokemon"][k]) for k in finalists[0]]
        none = pt.playoff(st, bk, fl, [fin], race, {}, pt.Slots({"pokemon": {k: dict(st["pokemon"][k], catch=k)
                                                                              for k in keys}}, keys, M),
                          log=lambda *_a: None)[0]
    except (AttributeError, TypeError) as e:
        names, record, none = [str(e)], [], None
    finally:
        pt.play_jobs = keep
    tried = {t for t, _s in played}
    swapped_in = {pt.member_name(st["pokemon"][k]) for t in tried for k in t} & set(wanted)
    out.append(("the play-off plays every held version of a finalist's members, the screen's dominated ones too",
                dominated and swapped_in == set(wanted) and all(s_ >= 100 and s_ < 110 for _t, s_ in played),
                f"dominated in the screen: {dominated}; swapped in {sorted(swapped_in)}; {len(tried)} sixes played"))
    out.append(("a held version plays with the move its hold brings",
                all(mv in moves.get(n, []) for n, mv in wanted.items()), str({n: moves.get(n) for n in wanted})))
    out.append(("two winning swaps are played together and kept where the combination holds",
                "Fletchinder (Fletchling held to 25)" in names and "Bibarel (Bidoof held to 25)" in names
                and "Luxio" in names and record and record[0].get("combined"), str(names)))
    out.append(("a box without held versions plays no swap", none == [fin] and len(played) == len(tried) * 10,
                str(none)))
    out.append(("on Gardenia's box 1 every version the play-off did not keep has the screen's four again",
                left == {}, str(left)))
    return out


def hold_move_checks():
    """The play-off's fix 1 (Ian, 2026-10-21): the box records which move each
    hold is for, the one its held stage learns at the hold's level, and the
    play-off's four put that move in, then the hold's other moves, never over
    the first two picks or a pick the hold itself brought. On Maylene's box 1
    the screen's picks for Sharpedo (Carvanha held to 38) already carry Take
    Down, which the old four overwrote with Agility; on her box 2 Liepard
    (Purrloin held to 36) gains three moves and the old four took the first
    two by name, leaving out Sucker Punch."""
    out = []
    for seed, label, move in ((1, "Sharpedo (Carvanha held to 38)", "Take Down"),
                              (2, "Liepard (Purrloin held to 36)", "Sucker Punch")):
        s = g.setup("t", "maylene", seed)
        st, keys, bk, _fl = g.fight_state(s["key"], s["built"]["records"], s["stock"], s["v"], "maylene")
        pt.screen(st, keys, bk)
        k = next(k for k in keys if pt.member_name(st["pokemon"][k]) == label)
        picks = list(st["moves"][k])
        four = pt.with_gain(st, k)
        brought = [m for m in picks[2:] if m in st["pokemon"][k]["gained"]]
        out.append((f"the play-off plays {label} with {move}, the move its hold is for",
                    st["pokemon"][k].get("hold_for") == [move] and move in four and four[:2] == picks[:2]
                    and all(m in four for m in brought),
                    f"for {st['pokemon'][k].get('hold_for')}; picks {picks}; plays {four}"))
    return out


def playoff_fix_checks():
    """The play-off's fixes 2 and 3 (Ian, 2026-10-21), on a made-up box with
    the fights stubbed. Two finalists share a catch whose held version gains
    three moves. A swap leading its finalist by one fight in 30 (3.3 points,
    under the race's tolerance) is luck and not kept; one leading by 5 fights
    in 30 is kept. After the play-off every version outside a kept six has
    the screen's four again, and the version tried for both finalists plays
    the same four both times."""
    out = []
    ks = [f"p{i}" for i in range(10)]
    catch = {"p1": "p0", "p3": "p2", "p9": "p8"}
    held = {"p1": (["Cut", "Pound", "Tackle", "Scratch"], ["Bite", "Growl", "Leer"], ["Leer"]),
            "p3": (["Cut", "Pound", "Tackle", "Scratch"], ["Bite"], ["Bite"]),
            "p9": (["Cut", "Pound", "Tackle", "Scratch"], ["Bite"], ["Bite"])}
    st = {"pokemon": {}, "moves": {}}
    for k in ks:
        picks, gained, why = held.get(k, (["Cut", "Pound", "Tackle", "Scratch"], [], []))
        st["pokemon"][k] = {"species": f"Mon{k}", "catch": catch.get(k, k), "held": k in held, "gained": gained,
                            "hold": {"X": 30} if k in held else {}, "label": f"Mon{k} (held)" if k in held else None,
                            "moves": list(picks)}
        if why:
            st["pokemon"][k]["hold_for"] = why
        st["moves"][k] = list(picks)
    screen = {k: list(v) for k, v in st["moves"].items()}
    sl = pt.Slots(st, ks)
    fin1 = ("p0", "p2", "p4", "p5", "p6", "p7")
    fin2 = ("p0", "p4", "p5", "p6", "p7", "p8")
    played = {}

    def play_jobs(st_, bk_, fl_, jobs, procs=None, tally=None):
        t = tally or pt.Tally()
        for team, seed, _cfg, luck, _used in jobs:
            if "p1" in team:
                played.setdefault(team, list(st_["moves"]["p1"]))
            wins = 16 if "p3" in team else 20 if "p9" in team else 15
            t.add(team, seed < wins, 1, False, [], fight=(seed, luck))
        return t

    race = pt.Tally()
    for fin in (fin1, fin2):
        for seed in range(30):
            race.add(fin, seed < 15, 1, False, [], fight=(seed, "real"))
    keep = pt.play_jobs
    pt.play_jobs = play_jobs
    try:
        after, _rec = pt.playoff(st, [], {}, [fin1, fin2], race, {}, sl, log=lambda *_a: None)
    finally:
        pt.play_jobs = keep
    out.append(("a swap leading its finalist by 3.3 points, under the tolerance, is not kept",
                fin1 in after and not any("p3" in t for t in after), str(after)))
    out.append(("a swap leading its finalist by more than the tolerance is kept",
                any("p9" in t for t in after), str(after)))
    kept = {k for t in after for k in t}
    left = {k: st["moves"][k] for k in ks if k not in kept and st["moves"][k] != screen[k]}
    out.append(("after the play-off every version outside a kept six has the screen's four", not left, str(left)))
    fours = list(played.values())
    out.append(("a version tried for two finalists plays the same four both times",
                len(fours) == 2 and fours[0] == fours[1] and "Leer" in fours[0], str(fours)))
    return out


def playoff_gap_checks():
    """The play-off's gap of 2026-10-21 (Ian: "Fix it now"), on a made-up box
    with the fights stubbed. Finalist 1 keeps a swap to p1, a held version
    whose hold brings Leer, so p1 keeps the play-off's four. Finalist 2
    carries p1 as a member, and the race read it with p1 on the screen's
    four. Every swap of finalist 2 must play p1 with that same four, or it
    is compared against a baseline that played other moves. The stub makes
    Leer worth seven fights in 30, so that a swap of finalist 2 playing p1
    with Leer leads its baseline by Leer alone, and today is kept for it."""
    out = []
    ks = [f"p{i}" for i in range(10)]
    catch = {"p1": "p0", "p9": "p8"}
    held = {"p1": (["Cut", "Pound", "Tackle", "Scratch"], ["Leer"], ["Leer"]),
            "p9": (["Cut", "Pound", "Tackle", "Scratch"], ["Bite"], ["Bite"])}
    st = {"pokemon": {}, "moves": {}}
    for k in ks:
        picks, gained, why = held.get(k, (["Cut", "Pound", "Tackle", "Scratch"], [], []))
        st["pokemon"][k] = {"species": f"Mon{k}", "catch": catch.get(k, k), "held": k in held, "gained": gained,
                            "hold": {"X": 30} if k in held else {}, "label": f"Mon{k} (held)" if k in held else None,
                            "moves": list(picks)}
        if why:
            st["pokemon"][k]["hold_for"] = why
        st["moves"][k] = list(picks)
    screen = {k: list(v) for k, v in st["moves"].items()}
    sl = pt.Slots(st, ks)
    fin1 = ("p0", "p2", "p3", "p4", "p5", "p6")
    fin2 = ("p1", "p4", "p5", "p6", "p7", "p8")
    # p1's moves in every fight of a six that carries it: the race's and each swap's.
    p1_moves = {}

    def play_jobs(st_, bk_, fl_, jobs, procs=None, tally=None):
        t = tally or pt.Tally()
        for team, seed, _cfg, luck, _used in jobs:
            leer = "p1" in team and "Leer" in st_["moves"]["p1"]
            if "p1" in team:
                p1_moves.setdefault(team, list(st_["moves"]["p1"]))
            t.add(team, seed < (22 if leer else 15), 1, False, [], fight=(seed, luck))
        return t

    keep = pt.play_jobs
    pt.play_jobs = play_jobs
    try:
        # The race, played by the same stub on the screen's fours.
        race = pt.play_jobs(st, [], {}, [(fin, seed, {}, "real", False) for fin in (fin1, fin2) for seed in range(30)])
        baseline = p1_moves[fin2]
        after, rec = pt.playoff(st, [], {}, [fin1, fin2], race, {}, sl, log=lambda *_a: None)
    finally:
        pt.play_jobs = keep
    gain = pt.with_gain(st, "p1", screen["p1"])
    # Finalist 2's swaps that keep p1: the sixes with p7, which finalist 1 lacks.
    swaps2 = {t: m for t, m in p1_moves.items() if t != fin2 and "p7" in t}
    out.append(("finalist 1 keeps its swap to the held p1, which keeps the play-off's four",
                after[0] == tuple(sorted(("p1",) + fin1[1:], key=ks.index)) and st["moves"]["p1"] == gain,
                f"{after[0]}; p1 plays {st['moves']['p1']}"))
    out.append(("every swap of finalist 2 plays p1 with the four its race baseline played",
                swaps2 and all(m == baseline for m in swaps2.values()),
                f"baseline {baseline}; swaps {sorted(swaps2.items())}"))
    out.append(("no swap of finalist 2 is kept for the moves its baseline lacked",
                fin2 in after and len(after) == 2, f"{after}; swap scores {rec[1]['swaps'] if len(rec) > 1 else rec}"))
    kept = {k for t in after for k in t}
    left = {k: st["moves"][k] for k in ks if k not in kept and st["moves"][k] != screen[k]}
    out.append(("after it every version outside a kept six has the screen's four", not left, str(left)))
    return out


def on_time_checks():
    """The screen's fix 4 (Ian, 2026-10-21): the on-time version of a catch is
    never dropped as dominated, so where a held version is better against
    one enemy only and another member already answers it, the six scores
    the same either way and takes the version on time; where the held
    version raises the six's score, it is taken. On Wake's box 2 no top six
    takes a held version whose catch on time scores the same in its place
    (Cinderace held as Raboot to 44 was in 12 such sixes)."""
    out = []
    ks = [f"q{i}" for i in range(7)]
    small = {"pokemon": {k: {"catch": "A" if k in ("q0", "q1") else k, "held": k == "q1", "species": "Bidoof"}
                         for k in ks}}
    rest = [[0.0, 3.0], [0.5, 0.5], [0.5, 0.5], [0.5, 0.5], [0.5, 0.5]]
    tie = pt.Slots(small, ks, np.array([[2.0, 0.0], [2.0, 0.5]] + rest))
    gain = pt.Slots(small, ks, np.array([[2.0, 0.0], [2.0, 1.0]] + rest))
    six = ["q0", "q2", "q3", "q4", "q5", "q6"]
    out.append(("a held version equal in the six gives way to the catch on time, a better one is taken",
                "q0" in tie.team(six) and "q1" in gain.team(six), f"tie {tie.team(six)}; gain {gain.team(six)}"))

    s = g.setup("t", "wake", 2)
    st, keys, bk, _fl = g.fight_state(s["key"], s["built"]["records"], s["stock"], s["v"], "wake")
    sixes, scores, M, _mv = pt.screen(st, keys, bk)
    sl = pt.Slots(st, keys, M)
    on_time = {sl.slot_of[k]: next(v for v in sl.versions[sl.slot_of[k]] if not st["pokemon"][v]["held"])
               for k in keys}
    equal = []
    for t, sc in zip(sixes, scores):
        for k in t:
            if st["pokemon"][k]["held"]:
                alt = [on_time[sl.slot_of[k]] if x == k else x for x in t]
                if float(pt.score_rows(M[[sl.pos[x] for x in alt]])) >= sc - 1e-9:
                    equal.append(pt.member_name(st["pokemon"][k]))
    out.append(("Wake's box 2: no top six takes a held version its catch on time equals",
                not equal, f"{len(equal)} such: {sorted(set(equal))}"))
    return out


def main():
    results = []
    rows = g.fights()
    bosses = [f for f in rows if f["kind"] != g.ACE]
    aces = [f for f in rows if f["kind"] == g.ACE]
    results.append(("goal 3 reads its 88 single battles: 46 bosses and 42 Ace Trainers",
                    (len(bosses), len(aces)) == (46, 42), f"{len(bosses)} bosses, {len(aces)} Ace Trainers"))
    both = {f["slug"]: f["single"] for f in g.all_rows() if f["slug"] in ("marley", "riley_buck")}
    results.append(("Marley's own fight is one of them, and the battle beside Marley is not",
                    both == {"marley": True, "riley_buck": False}, str(both)))

    # The team each starter meets: Barry's slots by the player's starter
    # (Scorbunny meets the _CHIMCHAR slot), Lucas and Dawn's by the
    # counterpart's line (it carries the starter weak to the player's).
    by = {f["slug"]: f for f in rows}
    got = {sp: g.met(by["barry_2"], sp)[2]["constant"].rsplit("_", 1)[-1]
           for sp in ("SPECIES_TURTWIG", "SPECIES_SCORBUNNY", "SPECIES_PIPLUP", "SPECIES_CHIMCHAR")}
    results.append(("a rival meets each starter with its own slot, Scorbunny's the _CHIMCHAR one",
                    got == {"SPECIES_TURTWIG": "TURTWIG", "SPECIES_SCORBUNNY": "CHIMCHAR", "SPECIES_PIPLUP": "PIPLUP",
                            "SPECIES_CHIMCHAR": "CHIMCHAR"}, str(got)))
    lines = {"SPECIES_TURTWIG": "Prinplup", "SPECIES_SCORBUNNY": "Grotle", "SPECIES_PIPLUP": "Monferno"}
    got = {sp: [m["species"] for m in g.met(by["lucas_dawn_2"], sp)[2]["party"]] for sp in lines}
    results.append(("Lucas and Dawn meet each starter with the line weak to it",
                    all(lines[sp] in party for sp, party in got.items()), str(got)))

    # The levels rule.
    bad = []
    for f in rows:
        _k, _v, t = g.met(f, "SPECIES_TURTWIG")
        lvl, cap = g.level(f, t), pool.caps()[f["split"]]
        if g.closes(f):
            want = fs.fight_cap(f["split"], f["story"])
        elif f["slug"] in ("mars_3", "jupiter_2", "dummy_834", "charon", "marley") or f["slug"].startswith("galactic_grunt_mt_coronet"):
            # No cap of their own (Ian, 2026-12-22; Charon since 2026-12-24, Marley since the 25th).
            want = cap
        elif f["kind"] != g.ACE:
            want = min(g.ace([t]), cap)
        else:
            want = None
        if (want is not None and lvl != want) or lvl > cap:
            bad.append(f"{f['slug']} {lvl} (want {want}, cap {cap})")
    results.append(("closing fights at the cap, the Elite Four at their aces, other bosses at their ace, "
                    "Mars 3, Jupiter 2, Mt. Coronet's officers, Charon and Marley at the cap",
                    not bad, "; ".join(bad[:5]) or f"{len(rows)} fights"))
    e4 = {k: g.level(by[k], g.met(by[k], "SPECIES_TURTWIG")[2]) for k in ("aaron", "lucian", "cynthia")}
    results.append(("the Elite Four's levels are their aces", e4 == {"aaron": 72, "lucian": 75, "cynthia": 78},
                    str(e4)))
    falls = []
    for f in aces:
        lvl = g.level(f, g.met(f, "SPECIES_TURTWIG")[2])
        i = pool.SPLITS.index(f["split"])
        if i and lvl < pool.caps()[pool.SPLITS[i - 1]]:
            falls.append(f"{f['slug']} {lvl}")
    results.append(("no Ace Trainer is read below the split before's cap", not falls, ", ".join(falls) or "none"))

    # Places: a revisited zone takes its split's start, or its split's own
    # area of that name.
    p = {k: g.place(k) for k in ("mars_2", "saturn_2", "mars_1", "galactic_grunt_mt_coronet_6f")}
    results.append(("a fight in a revisited zone takes its split's start or own area of that name",
                    p["mars_2"] == g.START and p["saturn_2"] == g.START and p["mars_1"] not in (None, g.START)
                    and p["galactic_grunt_mt_coronet_6f"] >= min(o for o, _n in g.own_areas("Galactic")), str(p)))

    # Counted with everyone alive, since some fall on the way from the one to the other.
    g.DEATHS = False
    try:
        size = {k: len(g.cut(g.roll(by[k]["split"], 1), by[k])) for k in ("dahlia", "maylene", "argenta", "byron")}
    finally:
        g.DEATHS = True
    results.append(("a fight just past its split's last catches has them all (Dahlia, Argenta)",
                    size["dahlia"] == size["maylene"] and size["argenta"] == size["byron"], str(size)))

    # The boxes.
    starters = [g.roll("Gardenia", s)[0].species for s in g.SEEDS]
    pool_ = g.pboxes.context("Gardenia")["starter_src"]["pool"]
    results.append(("box k's starter is the k-th in turn", starters == [pool_[(s - 1) % 3] for s in g.SEEDS],
                    str(starters)))
    whole = g.roll("Gardenia", 1)
    mars, gardenia = g.cut(whole, by["mars_1"]), g.cut(whole, by["gardenia"])
    rank = g.pboxes.context("Gardenia")["rank"]
    obeys = all(c.split is None or rank[c.split] < rank["Gardenia"] or (c.place is not None and c.place <= 20)
                for c in mars)
    n = {k: g.moment(by[k]) for k in ("mars_1", "gardenia")}
    fell = {k: {c for c in whole if c.falls is not None and c.falls < at} for k, at in n.items()}
    spun = {k: {c for c in whole if c.came is not None and c.came >= at} for k, at in n.items()}
    results.append(("Mars 1's box is Gardenia's cut at Valley Windworks, each less those who had fallen",
                    set(gardenia) == set(whole) - fell["gardenia"] - spun["gardenia"] and obeys
                    and 3 <= len(fell["mars_1"]) <= len(fell["gardenia"]) <= 6 and not fell["mars_1"] & set(mars)
                    and (whole[0] in mars or whole[0] in fell["mars_1"]),
                    f"{len(mars)} of {len(whole)}: {', '.join(c.species[8:].title() for c in mars)}"))
    recs = g.records(mars, by["mars_1"], 19, 1)
    results.append(("a box's members stand at the fight's level, each with a gender and a move pool",
                    all(r["level"] == 19 and "gender" in r and r["moves"] for r in recs),
                    ", ".join(f"{r['species']} {r['gender']}" for r in recs)))

    # One run per seed (Ian, 2026-10-15): every fight of a seed draws on the
    # same catches, so an area gives one Pokemon all game. Until then
    # Gardenia's and Maylene's seed 1 agreed on 17 of 25 areas' catches.
    clash = []
    for s in g.SEEDS:
        seen = {}
        for f in rows:
            for c in g.cut(g.roll(f["split"], s), f):
                at = (c.area, bool(c.gives))      # a trade is offered beside its place's own catch
                if seen.setdefault(at, c.species) != c.species:
                    clash.append(f"seed {s} {c.area}: {seen[at]} and {c.species} ({f['slug']})")
    results.append(("a seed's catches agree across all its fights", not clash, "; ".join(clash[:3]) or
                    f"{len(rows)} fights on seeds {', '.join(map(str, g.SEEDS))}"))
    at = {k: g.moment(by[k]) for k in ("gardenia", "maylene")}
    fell = {c.area for c in g.run_of(1) if c.falls is not None and at["gardenia"] <= c.falls < at["maylene"]}
    gard = {c.area: c.species for c in g.cut(g.roll("Gardenia", 1), by["gardenia"])}
    may = {c.area: c.species for c in g.cut(g.roll("Maylene", 1), by["maylene"])}
    agree = sum(may.get(a) == sp for a, sp in gard.items())
    results.append(("Gardenia's and Maylene's seed 1 agree on every area Gardenia's box has, but for those who fell between",
                    agree == len(set(gard) - fell) and set(gard) - fell <= set(may), f"{agree} of {len(gard)}"))
    # One catch a place, as soon as anything there can be caught, so with
    # nobody fallen the box sizes over 20 runs hold the measure of 2026-10-15.
    # The fallen come off as they fall, and the spins' Pokemon come in (Ian, 2026-12-29).
    want = {"roark": 17.0, "mars_1": 21.0, "gardenia": 25.0, "jupiter_1": 27.0, "fantina": 34.0,
            "maylene": 41.0, "wake": 51.0}
    sizes = lambda: {k: round(sum(len(g.cut(g.roll(by[k]["split"], s), by[k])) for s in range(1, 21)) / 20, 1)
                     for k in want}
    living, g.DEATHS = sizes(), False
    try:
        got = sizes()
    finally:
        g.DEATHS = True
    results.append(("one run per seed keeps the box sizes over 20 seeds, everyone alive", got == want, str(got)))
    def moved(k):
        n, fates = g.moment(by[k]), [(g.run_of(s), by[k]) for s in range(1, 21)]
        made = lambda c: c.came is None and g.made(c.split, c.place, pool.split_index(by[k]["split"]), g.place(k), g.closes(by[k]))
        gone = sum(made(c) and c.falls is not None and c.falls < n for run, _f in fates for c in run)
        spun = sum(c.came is not None and c.came < n and (c.falls is None or c.falls >= n) for run, _f in fates for c in run)
        return (spun - gone) / 20
    off = {k: round(living[k] - n - moved(k), 1) for k, n in want.items()}
    results.append(("and is short of those who had fallen, but for those the spins brought",
                    all(abs(x) <= 0.1 for x in off.values()) and living["wake"] < got["wake"] - 12, str(living)))

    results += trade_checks(by)
    results += held_back_checks(by)
    # Checks that name a Pokemon in a box read the runs kept for the tests.
    with kept_boxes.used():
        results += real_box_checks(by)
        results += hold_rule_checks(by)
        results += holds_checks(by)
        results += search_checks()
        results += paired_checks()
        results += web_checks()
        results += planned_checks()
        results += ability_checks(by)
        results += left_alone_checks(by)
        results += once_a_run_checks(by)
        results += held_item_checks(by)
        results += playoff_checks()
        results += hold_move_checks()
        results += playoff_fix_checks()
        results += playoff_gap_checks()
        results += on_time_checks()

    got = {k: sorted(g.places(by[k])) for k in ("mars_1", "gardenia", "jupiter_1", "fantina", "candice")}
    # Mt. Coronet 1F North Room 1, off Route 211, is the first magnetic map.
    want = {"mars_1": [], "gardenia": ["LEVEL_MAGNETIC_FIELD", "LEVEL_MOSS_ROCK"],
            "jupiter_1": ["LEVEL_MAGNETIC_FIELD", "LEVEL_MOSS_ROCK"],
            "fantina": ["LEVEL_MAGNETIC_FIELD", "LEVEL_MOSS_ROCK"],
            "candice": ["LEVEL_ICE_ROCK", "LEVEL_MAGNETIC_FIELD", "LEVEL_MOSS_ROCK"]}
    results.append(("the place evolutions open where the walk reaches the engine's maps for them", got == want,
                    str(got)))

    # Evolutions that ask more than a level: personality, gender, stats.
    pt = g.plteam
    evo = {"Wurmple": {pt.chain("SPECIES_WURMPLE", 5, 20, coin=c)[-1][0] for c in (0, 1)},
           "Burmy": {pt.chain("SPECIES_BURMY", 10, 30, gender=s)[-1][0] for s in ("F", "M")},
           "Tyrogue": pt.chain("SPECIES_TYROGUE", 10, 30)[-1][0],
           "Nincada": pt.chain("SPECIES_NINCADA", 10, 30)[-1][0],
           "Eevee at the Moss Rock": pt.chain("SPECIES_EEVEE", 20, 21, places={"LEVEL_MOSS_ROCK"})[-1][0]}
    ok = (evo["Wurmple"] == {"SPECIES_BEAUTIFLY", "SPECIES_DUSTOX"} and evo["Burmy"] == {"SPECIES_WORMADAM",
          "SPECIES_MOTHIM"} and evo["Tyrogue"].startswith("SPECIES_HITMON") and evo["Nincada"] == "SPECIES_NINJASK"
          and evo["Eevee at the Moss Rock"] == "SPECIES_LEAFEON")
    results.append(("a box member takes its personality's, gender's, stats' and place's evolutions", ok, str(evo)))

    # One pair of networks per boss: a later box reuses the first box's.
    import json, os, tempfile
    with tempfile.TemporaryDirectory() as tmp:
        out, g.OUT = g.OUT, tmp
        try:
            os.makedirs(g.box_dir("t", "roark", g.SEEDS[0]))
            with open(os.path.join(g.box_dir("t", "roark", g.SEEDS[0]), "result.json"), "w") as fh:
                json.dump({"model": "team-x-s1+team-x-s2"}, fh)
            got = (g.first_box_model("t", "roark", g.SEEDS[0]), g.first_box_model("t", "roark", g.SEEDS[1]),
                   g.first_box_model("t", "gardenia", g.SEEDS[1]))
        finally:
            g.OUT = out
    results.append(("a boss's later boxes reuse its first box's networks, the first trains its own",
                    got == (None, "team-x-s1+team-x-s2", None), str(got)))

    # A small box: the race and the labels take what sixes it has.
    ks = [f"p{i}" for i in range(7)]
    got = (pt.round_size(ks, 16), pt.round_size(ks[:5], 16), pt.round_size([f"p{i}" for i in range(20)], 16),
           pt.spread_room(ks, [1]), pt.spread_room(ks, [1, 2, 3, 4, 5]), pt.spread_room(ks[:6], []))
    results.append(("a small box's race draws only the sixes it has, and the labels as many",
                    got == ((6, 7), (5, 1), (6, 16), 5, 2, 0), str(got)))

    # Each catch's own nature and IVs (Ian, 2026-12-30), at every fight and in
    # every version; plrun's test has the dice.
    seen, wrong = collections.defaultdict(set), []
    for slug in ("gardenia", "saturn_2", "cynthia"):
        f = by[slug]
        for x in g.box(g.cut(g.roll(f["split"], 1), f), f, 50, 1)["records"]:
            seen[x["area"], x["caught"]].add((x["nature"], tuple(x["ivs"].values())))
            wrong += [x["label"]] * ((x["nature"], x["ivs"]) != g.born(1, x["area"], x["caught"]))
    results.append(("a catch keeps the nature and IVs it rolled, at every fight and however it evolves",
                    not wrong and all(len(v) == 1 for v in seen.values()) and len({n for v in seen.values() for n, _i in v}) > 10,
                    f"{len(seen)} catches {wrong[:3]}"))
    with g.neutral():
        plain = {(x["nature"], *x["ivs"].values()) for x in g.records(g.cut(g.roll("Roark", 1), f), f, 50, 1)}
    results.append(("switched off, every Pokemon is neutral with IVs of 15", plain == {("Hardy",) + (15,) * 6} and g.ROLLS,
                    str(plain)))

    # Pooling and the store's key.
    side = g.pool_side([{"won": 1.0, "clean": 1.0, "faints": 0.0, "fights": 15},
                        {"won": 0.5, "clean": 0.0, "faints": 2.0, "fights": 5}])
    results.append(("readings pool weighted by their fights", side == {"won": 0.875, "clean": 0.75, "faints": 0.5,
                                                                      "fights": 20}, str(side)))
    keys = (g.store_key(by["roark"], "TRAINER_LEADER_ROARK"), g.store_key(by["barry_2"], "TRAINER_RIVAL_ROUTE_203_PIPLUP"))
    results.append(("the store's key is the constant, or the story key of a fight with several",
                    keys == ("TRAINER_LEADER_ROARK", "barry_2"), str(keys)))

    width = max(len(r[0]) for r in results)
    failed = 0
    for label, ok, note in results:
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:{width}}  {note}")
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
