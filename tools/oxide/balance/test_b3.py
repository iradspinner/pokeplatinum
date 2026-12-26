"""The calculator runner, the player's side and the census's flag numbers.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_b3

Runs one Node process for a handful of matchups through the runner every
fight reading uses (calc.py). The plan's check is that damage agrees with
the calculator's page and with Ian's in-game roll; the second waits on Ian
(encounter build plan, M8). The first scoring system's own rules and stored
scores, which this file also checked, were retired with it on 2026-10-13.
"""
import json
import os
import re
import sys
import tempfile

from ..encounters import calc_export
from . import calc, pool, splits

# The calculator's six base stat keys.
STATS = ("hp", "at", "df", "sa", "sd", "sp")

# The five matchups D5 checked on the calculator (level 50, every IV 31, no
# EVs, a neutral nature), and the range it shows for each since the encounter
# track's Oxide profile applies a dual type's two factors in the game's order
# (Crunch into Bronzor 43 to 51, as Ian's in-game roll gave, where it was 42
# to 50). Since Ghost and Dark hit Steel at neutral (Ian, 2026-11-03), Crunch
# meets only Bronzor's Psychic type and does exactly twice that, 86 to 102:
# the engine applies the Psychic row and no longer halves for the Steel one.
D5 = [("Garchomp", "Clefairy", "Earthquake", (126, 148)),
      ("Garchomp", "Clefairy", "Dragon Claw", (0, 0)),
      ("Machamp", "Bronzor", "Crunch", (86, 102)),
      ("Machamp", "Bronzor", "Cross Chop", (80, 96)),
      ("Machamp", "Clefairy", "Cross Chop", (63, 74))]
# Ian's caps: the Level Caps sheet, with HQ 60, Galactic 65 and Volkner 68
# from his Battle Zone rulings of 2026-09-25.
CAPS = {"Roark": 16, "Gardenia": 26, "Fantina": 33, "Maylene": 39, "Wake": 44,
        "Byron": 53, "Candice": 56, "HQ": 60, "Galactic": 65, "Volkner": 68, "Barry": 71, "League": 78}


def _run(blob, jobs):
    with tempfile.TemporaryDirectory(prefix="oxide-b3-test-") as tmp:
        path = os.path.join(tmp, "blob.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(blob, f)
        return calc.run_node(path, jobs)


def check_damage(results, blob):
    """The headless engine gives D5's numbers, and Hidden Power follows the IVs."""
    iv = {k: 31 for k in ("hp", "at", "df", "sa", "sd", "sp")}
    ev = {k: 0 for k in iv}
    names = sorted({a for a, _, _, _ in D5} | {d for _, d, _, _ in D5})
    jobs = {"pokemon": {n: {"species": n, "level": 50, "nature": "Hardy", "ivs": iv, "evs": ev}
                        for n in names},
            "pairs": [[a, d, [m], None] for a, d, m, _ in D5]}
    jobs["pokemon"]["low"] = dict(jobs["pokemon"]["Machamp"], ivs={k: 30 for k in iv})
    jobs["pokemon"]["Gengar"] = dict(jobs["pokemon"]["Machamp"], species="Gengar")
    jobs["pairs"].append(["Machamp", "Gengar", ["Hidden Power"], None])
    jobs["pairs"].append(["low", "Gengar", ["Hidden Power"], None])
    out = _run(blob, jobs)
    got = [(r["a"], r["d"], m, (v["rolls"][0], v["rolls"][-1]))
           for r in out["results"][:len(D5)] for m, v in r["moves"].items()]
    want = [(a, d, m, rng) for a, d, m, rng in D5]
    results.append(("the headless engine gives D5's five ranges", got == want,
                    "; ".join(f"{m} into {d} {lo}-{hi}" for _a, d, m, (lo, hi) in got)))
    # Every IV 31 makes a Dark Hidden Power, which hits Gengar hard; every
    # IV 30 a Fighting one, which cannot touch a Ghost.
    dark = out["results"][len(D5)]["moves"]["Hidden Power"]["rolls"]
    fighting = out["results"][len(D5) + 1]["moves"]["Hidden Power"]["rolls"]
    results.append(("Hidden Power takes its type from the IVs",
                    dark[0] > 0 and fighting[-1] == 0,
                    f"IVs 31 into Gengar {dark[0]}-{dark[-1]}, IVs 30 {fighting[0]}-{fighting[-1]}"))


def check_eviolite(results, blob):
    """The Eviolite works by the engine's rule, on any species that can still
    evolve: an old one (Lileep), one added after Generation 4 (Naclstack),
    and not on a final stage (Garganacl)."""
    iv = {k: 31 for k in ("hp", "at", "df", "sa", "sd", "sp")}
    ev = {k: 0 for k in iv}
    mon = lambda sp, item=None: {"species": sp, "level": 50, "nature": "Hardy", "ivs": iv, "evs": ev, "item": item}
    defenders = ("Lileep", "Naclstack", "Garganacl")
    pk = {"att": mon("Barboach")}
    for sp in defenders:
        pk[sp + "+"] = mon(sp, "Eviolite")
        pk[sp] = mon(sp)
    out = _run(blob, {"pokemon": pk, "pairs": [["att", d, ["Mud Bomb", "Tackle"], None] for d in pk if d != "att"]})
    top = {r["d"]: {m: v["rolls"][-1] for m, v in r["moves"].items()} for r in out["results"]}
    ok = all(top[sp + "+"][m] < top[sp][m] for sp in ("Lileep", "Naclstack") for m in ("Mud Bomb", "Tackle")) \
        and top["Garganacl+"] == top["Garganacl"]
    results.append(("the Eviolite cuts damage to a species that can still evolve, of any generation", ok,
                    "; ".join(f"{sp} {top[sp + '+']} with, {top[sp]} without" for sp in defenders)))


def check_ref_overrides(results, blob):
    """A Pokemon may bring its own species and move data (the runner's
    species_data and move_data; the simulator passes Magnitude's rolled
    powers this way). Oxide's own data passed that way changes nothing; a move the engine has
    never heard of, given Earthquake's data, hits exactly as Earthquake does;
    twice the power does more; and a Clefairy given the Flying type takes
    nothing from it."""
    iv = {k: 31 for k in ("hp", "at", "df", "sa", "sd", "sp")}
    ev = {k: 0 for k in iv}
    base = {"level": 50, "nature": "Hardy", "ivs": iv, "evs": ev}
    chomp, clef = blob["poks"]["Garchomp"], blob["poks"]["Clefairy"]
    own = {"bs": {k: chomp["bs"][k] for k in STATS}, "types": chomp["types"]}
    quake = {"type": "Ground", "category": "Physical", "basePower": 100, "priority": 0}
    jobs = {"pokemon": {
        "chomp": dict(base, species="Garchomp"),
        "own": dict(base, species="Garchomp", species_data=own,
                    move_data={"Test Quake": quake, "Earthquake": dict(quake, basePower=200)}),
        "clef": dict(base, species="Clefairy"),
        "bird": dict(base, species="Clefairy",
                     species_data={"bs": {k: clef["bs"][k] for k in STATS}, "types": ["Flying"]}),
    }, "pairs": [["chomp", "clef", ["Earthquake"], None],
                 ["own", "clef", ["Test Quake", "Earthquake"], None],
                 ["chomp", "bird", ["Earthquake"], None]]}
    out = _run(blob, jobs)
    plain, own_row, bird = (r["moves"] for r in out["results"])
    ok = (own_row["Test Quake"]["rolls"] == plain["Earthquake"]["rolls"]
          and own_row["Earthquake"]["rolls"][0] > plain["Earthquake"]["rolls"][-1]
          and bird["Earthquake"]["rolls"][-1] == 0)
    results.append(("a Pokemon's own species and move data are used", ok,
                    f"Earthquake {plain['Earthquake']['rolls'][0]}-{plain['Earthquake']['rolls'][-1]}, "
                    f"at 200 power {own_row['Earthquake']['rolls'][0]}, "
                    f"into a Flying Clefairy {bird['Earthquake']['rolls'][-1]}"))


def check_remembering(results, blob):
    """A process that asks calc to remember gets the same answers, and is
    not told anything twice: a second question that shares Pokemon and moves
    with the first, one of them under another key, one with a move's own
    record, one with an item more."""
    iv = {k: 31 for k in STATS}
    mon = lambda sp, **more: dict({"species": sp, "level": 50, "nature": "Hardy", "ivs": iv, "evs": {k: 0 for k in iv}}, **more)
    pk = {"a": mon("Garchomp"), "b": mon("Machamp"), "c": mon("Clefairy"), "d": mon("Bronzor"),
          "a2": mon("Garchomp", label="spare"), "a3": mon("Garchomp", item="Soft Sand"),
          "a4": mon("Garchomp", move_data={"Earthquake": {"type": "Ground", "category": "Physical", "basePower": 40}})}
    first = {"pokemon": pk, "pairs": [["a", "c", ["Earthquake", "Crunch"], None], ["b", "d", ["Crunch"], "Rain"]]}
    second = {"pokemon": pk, "pairs": [["a2", "c", ["Crunch"], None], ["a", "c", ["Earthquake", "Dragon Claw"], None],
                                       ["a3", "c", ["Earthquake"], None], ["a4", "c", ["Earthquake", "Crunch"], None],
                                       ["b", "d", ["Crunch"], "Rain"], ["b", "d", ["Crunch"], None]]}
    want, asked, really = [_run(blob, q) for q in (first, second)], [], calc._run_all
    calc.remember()
    calc._run_all = lambda path, jobs: asked.append(jobs["pairs"]) or really(path, jobs)
    try:
        got = [_run(blob, q) for q in (first, second, second)]
    finally:
        calc._run_all = really
        calc.remember(False)
    same = all((g["pokemon"], g["results"]) == (w["pokemon"], w["results"]) and list(g["pokemon"]) == list(w["pokemon"])
               for g, w in zip(got, want + want[1:]))
    # By what the calculator reads, a2 is a: its Crunch is known.
    fresh = [["a", "c", ["Dragon Claw"], None], ["a3", "c", ["Earthquake"], None], ["a4", "c", ["Earthquake"], None],
             ["b", "d", ["Crunch"], None]]
    results.append(("a process that remembers gets the same answers and asks nothing twice",
                    same and len(asked) == 2 and asked[1] == fresh, f"asked {asked[1:]}"))
    with open(calc.RUNNER, encoding="utf-8") as f:
        text = f.read()
    read = {n for n in re.findall(r"\bp\.([a-z_]+)", text)} - {"max", "stats", "types"}       # the calculator's own
    results.append(("what is remembered goes by everything the runner reads of a Pokemon", read == set(calc.READS),
                    ", ".join(sorted(read ^ set(calc.READS)))))


def check_steel_neutral(results, blob):
    """Ghost and Dark hit Steel for neutral damage through the calculator,
    as from Generation 6 on (Ian, 2026-11-03). Gengar's Shadow Ball and
    Dark Pulse into Registeel give the same rolls as into a Registeel the
    runner is told is a Water type, a type neither move is strong or weak
    against, so the Steel type changes nothing."""
    iv = {k: 31 for k in ("hp", "at", "df", "sa", "sd", "sp")}
    ev = {k: 0 for k in iv}
    base = {"level": 50, "nature": "Hardy", "ivs": iv, "evs": ev}
    reg = blob["poks"]["Registeel"]
    jobs = {"pokemon": {
        "gengar": dict(base, species="Gengar"),
        "steel": dict(base, species="Registeel"),
        "water": dict(base, species="Registeel",
                      species_data={"bs": {k: reg["bs"][k] for k in STATS}, "types": ["Water"]}),
    }, "pairs": [["gengar", "steel", ["Shadow Ball", "Dark Pulse"], None],
                 ["gengar", "water", ["Shadow Ball", "Dark Pulse"], None]]}
    out = _run(blob, jobs)
    steel, water = (r["moves"] for r in out["results"])
    ok = reg["types"] == ["Steel"] and all(
        steel[m]["rolls"] == water[m]["rolls"] and steel[m]["rolls"][0] > 0 for m in ("Shadow Ball", "Dark Pulse"))
    results.append(("Shadow Ball and Dark Pulse hit a pure Steel type at neutral (the later chart)", ok,
                    "; ".join(f"{m} into Registeel {steel[m]['rolls'][0]}-{steel[m]['rolls'][-1]}, "
                              f"into a Water one {water[m]['rolls'][0]}-{water[m]['rolls'][-1]}"
                              for m in ("Shadow Ball", "Dark Pulse"))))


def check_ice_resists_water(results, blob):
    """Water hits Ice for half through the calculator (Ian, 2026-11-03, the
    Ice proposal's first lever). Vaporeon's Surf and Hydro Pump into
    Glaceon give the same rolls as into a Glaceon the runner is told is a
    Grass type, which Water already hits for half."""
    iv = {k: 31 for k in ("hp", "at", "df", "sa", "sd", "sp")}
    ev = {k: 0 for k in iv}
    base = {"level": 50, "nature": "Hardy", "ivs": iv, "evs": ev}
    gla = blob["poks"]["Glaceon"]
    jobs = {"pokemon": {
        "vaporeon": dict(base, species="Vaporeon"),
        "ice": dict(base, species="Glaceon"),
        "grass": dict(base, species="Glaceon",
                      species_data={"bs": {k: gla["bs"][k] for k in STATS}, "types": ["Grass"]}),
    }, "pairs": [["vaporeon", "ice", ["Surf", "Hydro Pump"], None],
                 ["vaporeon", "grass", ["Surf", "Hydro Pump"], None]]}
    out = _run(blob, jobs)
    ice, grass = (r["moves"] for r in out["results"])
    ok = gla["types"] == ["Ice"] and all(
        ice[m]["rolls"] == grass[m]["rolls"] and ice[m]["rolls"][0] > 0 for m in ("Surf", "Hydro Pump"))
    results.append(("Surf and Hydro Pump hit a pure Ice type for half (Ice resists Water)", ok,
                    "; ".join(f"{m} into Glaceon {ice[m]['rolls'][0]}-{ice[m]['rolls'][-1]}, "
                              f"into a Grass one {grass[m]['rolls'][0]}-{grass[m]['rolls'][-1]}"
                              for m in ("Surf", "Hydro Pump"))))


def check_snow_defense(results, blob):
    """Snow in place of hail (Ian, 2026-11-03, the Ice proposal's second
    lever): in hail an Ice type takes physical hits on one and a half times
    its Defense, as an Ice type in the later games' snow does, and nothing
    else changes. Lucario's Close Combat into Glaceon in hail gives the
    same rolls as into a Glaceon at +1 Defense in clear weather (both floor
    the stat at 1.5 times), and less than into a plain Glaceon; Aura Sphere,
    a special move, gives the same rolls in hail as out of it, and so does
    Close Combat into Snorlax, which is not an Ice type."""
    iv = {k: 31 for k in ("hp", "at", "df", "sa", "sd", "sp")}
    ev = {k: 0 for k in iv}
    base = {"level": 50, "nature": "Hardy", "ivs": iv, "evs": ev}
    moves = ["Close Combat", "Aura Sphere"]
    jobs = {"pokemon": {
        "lucario": dict(base, species="Lucario"),
        "glaceon": dict(base, species="Glaceon"),
        "glaceon+1": dict(base, species="Glaceon", boosts={"def": 1}),
        "snorlax": dict(base, species="Snorlax"),
    }, "pairs": [["lucario", "glaceon", moves, "Hail"],
                 ["lucario", "glaceon", moves, None],
                 ["lucario", "glaceon+1", moves, None],
                 ["lucario", "snorlax", moves, "Hail"],
                 ["lucario", "snorlax", moves, None]]}
    out = _run(blob, jobs)
    hail, clear, plus1, lax_hail, lax_clear = (
        {m: r["moves"][m]["rolls"] for m in moves} for r in out["results"])
    cc, aura = "Close Combat", "Aura Sphere"
    ok = (hail[cc] == plus1[cc] and hail[cc][-1] < clear[cc][-1]
          and hail[aura] == clear[aura] and lax_hail == lax_clear)
    results.append(("in hail an Ice type takes physical hits on 1.5 times its Defense (snow)", ok,
                    f"Close Combat into Glaceon in hail {hail[cc][0]}-{hail[cc][-1]}, "
                    f"clear {clear[cc][0]}-{clear[cc][-1]}, at +1 Defense {plus1[cc][0]}-{plus1[cc][-1]}; "
                    f"Aura Sphere in hail {hail[aura][0]}-{hail[aura][-1]}, clear {clear[aura][0]}-{clear[aura][-1]}; "
                    f"Snorlax unchanged {lax_hail == lax_clear}"))


def check_engine(results):
    """The engine is the page's: the same files, in the page's order."""
    import subprocess
    listing = subprocess.run(
        ["node", "-e", "console.log(JSON.stringify(require(process.argv[1]).engineFiles()))",
         os.path.join(os.path.dirname(os.path.abspath(__file__)), "calc_headless.js")],
        check=True, capture_output=True, text=True).stdout
    files = json.loads(listing)
    ok = (files[0] == "calc/util.js" and files[-1] == "calc/index.js"
          and files.count("calc/data/evos.js") == 2 and "calc/mechanics/gen4.js" in files)
    results.append(("the engine files are the page's, in its order", ok, f"{len(files)} files"))


def check_pool(results, blob):
    """The player's side grows split by split, at each split's cap."""
    # The caps are Ian's, and no closing boss may sit above its split's cap.
    # Galactic's (Cyrus 3) and Volkner's aces are below theirs until the
    # trainer pass raises them.
    aces = pool.closing_aces()
    over = {s: aces[s] for s in CAPS if aces[s] > CAPS[s]}
    ok_caps = pool.caps() == CAPS and not over
    results.append(("the caps are Ian's, and no closing boss is above its cap", ok_caps,
                    f"closing aces {aces}" + (f"; over: {over}" if over else "")))
    sizes, grows, bad = {}, True, []
    before = set()
    for split in pool.SPLITS:
        side = pool.pool(split, blob)
        names = {m["species"] for m in side}
        grows &= before <= names
        before = names
        sizes[split] = len(side)
        for m in side:
            if m["level"] != CAPS[split]:
                bad.append(f"{m['species']} at {m['level']}")
            for mv in m["moves"]:
                rec = blob["moves"][mv]
                if rec.get("category") == "Status" or mv in pool.CONDITIONAL:
                    bad.append(f"{m['species']} {mv}")
    results.append(("no species leaves the side, and every one is at the cap with "
                    "damaging moves only", grows and not bad,
                    ", ".join(f"{s} {n}" for s, n in sizes.items()) if not bad else str(bad[:5])))
    roark = {m["species"] for m in pool.pool("Roark", blob)}
    starters = {"Turtwig", "Piplup", "Scorbunny"}
    results.append(("the three starters are in Roark's split", starters <= roark,
                    str(sorted(starters - roark))))
    # The stone plan: the Leaf Stone is in Floaroma Meadow's upper half, behind
    # Surf (Byron's split, corrected on 2026-12-22), the Thunder Stone first in the Solaceon Ruins (Maylene's); a stone
    # evolution joins the side where its stone does, not at a judged level.
    have = pool.species_by_split()
    cases = [("SPECIES_SHIFTRY", "Wake", False), ("SPECIES_SHIFTRY", "Byron", True),
             ("SPECIES_RAICHU", "Fantina", False),
             ("SPECIES_RAICHU", "Maylene", True)]
    wrong = [f"{sp} {'missing from' if want else 'already in'} {s}"
             for sp, s, want in cases if (sp in have[s]) != want]
    results.append(("stone evolutions join the side where their stone is first in reach",
                    not wrong, ", ".join(wrong)))
    # The encounter tool's scripted sources the sources file places nowhere:
    # the fossils in Fantina's split, and Acuity Cavern's draw in Volkner's.
    cases = [("SPECIES_CRANIDOS", "Gardenia", False), ("SPECIES_CRANIDOS", "Fantina", True),
             ("SPECIES_LILEEP", "Fantina", True), ("SPECIES_CRESSELIA", "Galactic", False),
             ("SPECIES_CRESSELIA", "Volkner", True), ("SPECIES_PHEROMOSA", "Volkner", True)]
    wrong = [f"{sp} {'missing from' if want else 'already in'} {s}"
             for sp, s, want in cases if (sp in have[s]) != want]
    results.append(("the fossils and the Acuity Cavern draw join where the encounter tool has them",
                    not wrong, ", ".join(wrong)))


def check_flag_numbers(results):
    """The split map numbers the tree's own flag list rather than reading a
    shared build header: every hidden item's flag has a number of its own,
    inside HIDDEN_ITEM_FLAGS_START to HIDDEN_ITEM_FLAGS_END."""
    flags = splits.flag_values()
    start, end = flags["HIDDEN_ITEM_FLAGS_START"], flags["HIDDEN_ITEM_FLAGS_END"]
    used = [flag for _item, flag in
            splits._HIDDEN.findall(splits._read("include", "data", "field", "hidden_items.h"))]
    missing = [flag for flag in used if flag not in flags]
    values = [flags[flag] for flag in used if flag in flags]
    ok = (not missing and len(set(values)) == len(values)
          and all(start <= v <= end for v in values))
    results.append(("hidden-item flags numbered from the tree's own list", ok,
                    f"{len(values)} flags in {start} to {end}" if ok
                    else f"missing {missing[:3]}, {len(values) - len(set(values))} shared"))


def check_exact_types(results, blob):
    """A Pokemon may bring exact types (species_data with exact_types, the
    fight simulator's Roost and Protean twins), which the runner builds on an
    alias of its species: the engine's deep merge of overrides would keep a
    second type under one. A Pelipper typed Water alone takes Earthquake
    and half Thunderbolt's damage; typed Water without the mark it stays
    Water and Flying, as before."""
    iv = {k: 31 for k in ("hp", "at", "df", "sp", "sa", "sd")}
    ev = {k: 0 for k in iv}
    base = {"level": 50, "nature": "Hardy", "ivs": iv, "evs": ev}
    pel = blob["poks"]["Pelipper"]
    own = {"bs": {k: pel["bs"][k] for k in STATS}, "types": ["Water"]}
    jobs = {"pokemon": {
        "dig": dict(base, species="Diglett"), "pika": dict(base, species="Pikachu"),
        "pel": dict(base, species="Pelipper"),
        "water": dict(base, species="Pelipper", species_data=dict(own, exact_types=True)),
        "merged": dict(base, species="Pelipper", species_data=own),
    }, "pairs": [[a, d, [m], None] for d in ("pel", "water", "merged")
                 for a, m in (("dig", "Earthquake"), ("pika", "Thunderbolt"))]}
    out = _run(blob, jobs)
    top = {(r["a"], r["d"]): r["moves"][next(iter(r["moves"]))]["rolls"][-1] for r in out["results"]}
    ok = (top[("dig", "pel")] == 0 and top[("dig", "water")] > 0 and top[("dig", "merged")] == 0
          and abs(2 * top[("pika", "water")] - top[("pika", "pel")]) <= 2
          and out["pokemon"]["water"]["types"] == ["Water"])
    results.append(("a Pokemon with exact types is rowed on those types alone", ok,
                    f"Earthquake (Water and Flying, Water alone, unmarked) {top[('dig', 'pel')]}, "
                    f"{top[('dig', 'water')]}, {top[('dig', 'merged')]}; Thunderbolt {top[('pika', 'pel')]}, "
                    f"{top[('pika', 'water')]}; the alias's types {out['pokemon']['water']['types']}"))


def check_batching(results, blob):
    """A job too big for one Node process (its answer past V8's longest
    string, Ace Trainer Alyssa's blind draw of 2026-11-02) is run in batches
    of its pairs, and the batches' joined answer is the one process's, byte
    for byte. A small job stands in for a big one by lowering the batch
    size: one Pokemon holds the Eviolite and one has exact types, so each
    batch's engine set-up is checked too, and the weathers and Pokemon
    recur across batches."""
    iv = {k: 31 for k in ("hp", "at", "df", "sp", "sa", "sd")}
    ev = {k: 0 for k in iv}
    base = {"level": 50, "nature": "Hardy", "ivs": iv, "evs": ev}
    pel = blob["poks"]["Pelipper"]
    pokemon = {
        "chomp": dict(base, species="Garchomp"), "champ": dict(base, species="Machamp"),
        "nacl": dict(base, species="Naclstack", item="Eviolite"), "zor": dict(base, species="Bronzor"),
        "water": dict(base, species="Pelipper", species_data={
            "bs": {k: pel["bs"][k] for k in STATS}, "types": ["Water"], "exact_types": True}),
    }
    moves = {"chomp": ["Earthquake", "Dragon Claw", "Stone Edge"], "champ": ["Cross Chop", "Crunch"],
             "nacl": ["Rock Slide"], "zor": ["Psychic", "Gyro Ball"], "water": ["Surf", "Hurricane"]}
    pairs = [[a, d, moves[a], w] for w in (None, "Rain", "Sand") for a in pokemon for d in pokemon if a != d]
    jobs = {"pokemon": pokemon, "pairs": pairs}
    calls = []
    real = calc.subprocess.Popen

    def counted(*args, **kw):
        calls.append(args)
        return real(*args, **kw)

    saved = getattr(calc, "BATCH_MOVES", None)
    calc.subprocess.Popen = counted
    try:
        whole = _run(blob, jobs)
        one = len(calls)
        calc.BATCH_MOVES = 7
        split = _run(blob, jobs)
        runs = len(calls) - one
        # A process that remembers may split a job over the cores it owns.
        least, calc.LEAST_MOVES, calc.BATCH_MOVES = calc.LEAST_MOVES, 5, saved
        calc.remember(side=3)
        beside = _run(blob, jobs)
        calc.remember(False)
        calc.LEAST_MOVES = least
    finally:
        calc.subprocess.Popen = real
        calc.remember(False)
        if saved is None:
            del calc.BATCH_MOVES
        else:
            calc.BATCH_MOVES = saved
    side = len(calls) - one - runs
    for out in (whole, split, beside):
        out.pop("seconds", None)
    same = json.dumps(whole) == json.dumps(split)
    results.append(("a big job runs in batches whose joined answer is one process's", one == 1 and runs > 1 and same,
                    f"{len(pairs)} pairs: one process, then {runs} batches of at most 7 moves; "
                    f"answers {'identical' if same else 'differ'}"))
    same = whole == beside and list(whole["pokemon"]) == list(beside["pokemon"])
    results.append(("a job split over idle cores gets one process's answer", side == 3 and same,
                    f"{side} processes side by side; answers {'identical' if same else 'differ'}"))


def main():
    results = []
    blob = calc_export.build()
    check_engine(results)
    check_damage(results, blob)
    check_remembering(results, blob)
    check_steel_neutral(results, blob)
    check_ice_resists_water(results, blob)
    check_snow_defense(results, blob)
    check_eviolite(results, blob)
    check_ref_overrides(results, blob)
    check_exact_types(results, blob)
    check_batching(results, blob)
    check_pool(results, blob)
    check_flag_numbers(results)
    width = max(len(label) for label, _, _ in results)
    failed = 0
    for label, ok, note in results:
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:{width}}  {note}")
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
