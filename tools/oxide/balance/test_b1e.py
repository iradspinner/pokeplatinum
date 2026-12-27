"""B1e acceptance, as far as it goes without Ian: required trainers.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_b1e

The plan's check has two halves. The story fights come out required: they
are started by scripts, which this model does not read, so they are
required by definition and not tested here. And a handful of route
trainers Ian knows to be avoidable come out avoidable: that list is his
to give (docs/oxide/archive/balance-plan-2026-12-21.md, open questions). Until then this
file checks the mechanics against cases traced by hand.
"""
import sys

from . import data
from . import pool
from . import required as R

# Totals at each trainer's first crossing, pinned so that a change to the
# maps, the table or the model shows up here. 36 required on 2026-09-23; 40
# since Test.nds became the base ROM (2026-09-25), whose moved trainers make
# one more required in Gardenia's split (the Valley Windworks building) and
# three more in Wake's (Routes 214 and 215). 50 since 2026-10-29, when ten
# trainers moved onto the story path for Ian's dozen mandatory fights a
# split, three in Fantina's and seven in Maylene's
# (docs/oxide/mandatory-fights.md); 52 once Black Belt Derek and Twins Teri
# and Tia joined them the same day, after Ian ruled that spinners are optional.
# 64 once Roark's split gained five and Gardenia's seven the same day
# (docs/oxide/archive/splits/mandatory-fights-early.md): twelve moved trainers, Hiker
# Daniel too, since a required verdict on a map's second crossing in a split
# now wins over an avoidable one on its first.
# 67 in Wake's split's pass (2026-10-31, docs/oxide/archive/splits/wake-split.md): Valor
# Lakefront is now a crossing, and Gentleman Jeremy and Socialite Reina,
# moved there from Route 212 North (off the path), read required, as does
# Fisherman Travis, moved from Route 212 South to Route 213's west neck.
# Route 213's three turners were already read required and now look one way.
# 68 once Ian approved three Route 214 changes the same day: PI Carlos, moved
# to the narrows south of the berry field, turns from avoidable to required;
# Psychics Abigail and Mitchell were read required and now look one way.
# Unchanged when unpushable boulders became walls (2026-10-31): Lake
# Verity's grunts 3 and 4 stay avoidable, since Surf takes the player round
# them by the lake's west edge, boulders or not. Unchanged again the same
# day when Ian's recollection that the water there cannot be reached was
# checked against the game's code, which allows it (check_lake_verity_surf).
# 70 once Ian ruled the same day that the pair count as mandatory on his
# honour rule, though Surf can pass them (required.HONOUR_REQUIRED): Candice's
# split gains the two, Officers Somnu and Moira, one double and so one fight.
# 77 in Byron's split's pass (2026-10-31, docs/oxide/archive/splits/byron-split.md):
# nine trainers moved or now look one way, which turns nine avoidable
# verdicts required (Ninja Boy Fabian on Route 210 South; Bird Keeper
# Brianna and Black Belt Adam on Route 210 North; Guitarist Tony and Sailor
# Skyler on Route 218; Iron Island B2F's two pairs). Veteran Brian was read
# required already and now looks one way. Ace Trainer Ernest and Zac and
# Jen look one way too; they read avoidable here, since the model gives the
# split Surf and the river walks round them, but the player meets them
# before Surf.
# 80 once Route 221 (to Pal Park's lobby) and Iron Island B1F's right room
# became crossings the same day: they read Swimmer Dillon, Collector Ivan
# and Picnicker Summer required and four more of Route 221's trainers
# (Vanessa, Cory, Jake and Shannon) avoidable, all seven left out before.
# 82 with Ian's answers of the same day: Ace Trainers Jake and Shannon move
# from Route 221's open shore to the two tiles before Pal Park's door, a
# pair facing each other, and both turn from avoidable to required.
# 83 once Route 219, from Sandgem to Route 220, became a crossing: it reads
# Swimmer Vincent required and Tubers Trenton and Mariel avoidable, all
# three left out before.
# 85 with both on oxide (2026-10-31): Byron's pass's +15 required and -5
# avoidable on top of Lake Verity's honour pair, +2 and -2.
# 90 in Candice's split's pass (2026-11-01, docs/oxide/archive/splits/candice-split.md):
# Lake Valor's Grunt 1, Skier Edward on Route 216, and Skier Shawn and Ninja
# Boy Ethan on Route 217 move to necks and turn from avoidable to required;
# Lake Verity's talking grunt becomes a trainer (free slot 131) at the
# lake's mouth, one more required. Black Belt Luke was read required
# already and now stands still, looking north.
# 95 since 2026-12-22, when the way to Stark Mountain became mandatory: its
# five crossings read Rodolfo, Dwayne, Graham and Griffin required, fixed in
# place that day, and Geneva, who turns and so counts as optional. The zone's
# other 29 trainers on that way read avoidable.
# 100 since the League's build (2026-12-22, docs/oxide/league-build.md):
# Fishermen Brett and Cole on Route 222, and Swimmers Colton and Paige, one
# eye-contact double, and Sailor Zachariah on Route 223, stand at necks and
# turn from avoidable to required.
# 102 since 2026-12-24: nobody climbs with Buck following, and the way round
# in Stark Mountain meets Drake and Jarrett, one eye-contact double (played).
# 121 on 2026-12-24: the nineteen new trainers for the Pokemon no trainer used
# (docs/oxide/unused-pokemon.md), with Oreburgh Mine B1F, Ravaged Path and
# Mt. Coronet 1F's south half added to the crossings to read four of them.
# 116 avoidable since 2026-12-25: Ace Trainer Deanna left Route 225 for Nima and
# Blaise, who ask first (docs/oxide/expiring-fights.md).
TOTALS = {"required": 121, "avoidable": 116, "never reached": 12}

# Their free slots.
NEW = {f"TRAINER_DUMMY_{n}" for n in (169, 238, 239, 241, 252, 253, 254, 255, 321, 375, 385, 402,
                                      449, 467, 468, 484, 485, 495, 502)}


def check_crossings_resolve(results):
    """Every crossing's two ends exist, and they connect when no trainer is
    in the way."""
    bad = []
    for split, header, src, dst in R.CROSSINGS:
        try:
            verdicts = R.crossing(split, header, src, dst)
        except (ValueError, StopIteration) as e:
            bad.append(f"{header}: {e}")
            continue
        if any(v == "no path" for _t, v in verdicts):
            bad.append(f"{header} ({split}): no path")
    results.append(("every crossing's ends exist and connect", not bad,
                    f"{len(R.CROSSINGS)} crossings" + (f"; {bad}" if bad else "")))


def check_sight_and_ledges(results):
    """Tristan on Route 202 looks south with a range of 5 and sees exactly
    the five tiles below him; a Route 202 ledge can be jumped down and not
    climbed."""
    f = R.Field("ROUTE_202", "Roark")
    tristan = next(t for t in f.trainers if t["script"] == "TRAINER_YOUNGSTER_TRISTAN")
    sight_ok = f.sight(tristan) == {(166, z) for z in range(814, 819)}
    down = (168, 824) in set(f.steps((168, 822)))
    up = (168, 822) in set(f.steps((168, 824)))
    results.append(("sight lines and ledges read as the game has them",
                    sight_ok and down and not up, f"sight {sight_ok}, down {down}, up {up}"))


def check_route_202(results):
    """Route 202, traced by hand on its collision map: coming north from
    Sandgem, the ledges send the player through the west grass, and each of
    the three trainers watches the only way on (Tristan's column, then
    Natalie's, then Logan's). Bug Catcher Joey and School Kid Milo, new on
    2026-12-24, stand on the same way (docs/oxide/unused-pokemon.md). All
    five are required."""
    got = {t["script"]: v for t, v in R.crossing("Roark", "ROUTE_202", "SANDGEM_TOWN",
                                                 "JUBILIFE_CITY")}
    ok = set(got.values()) == {"required"} and len(got) == 5
    results.append(("Route 202's five trainers are required", ok, str(got)))


def check_ian_examples(results):
    """Ian's own reading of the base ROM (2026-09-25): Route 203's five,
    Route 206's nine and Route 218's four trainers can all be walked around,
    and Route 202's three cannot. This is B1e's check against play. Route
    203's Sebastian and Madeline moved onto the story path on 2026-10-29
    (docs/oxide/archive/splits/mandatory-fights-early.md), so the check holds for its other
    three. Route 218's Tony and Skyler moved to its west neck in Byron's
    split's pass (2026-10-31, docs/oxide/archive/splits/byron-split.md), so it holds for
    its other two. The new trainers of 2026-12-24 (NEW) stand at necks on
    purpose, so they are left out here."""
    moved = {"TRAINER_YOUNGSTER_SEBASTIAN", "TRAINER_LASS_MADELINE",
             "TRAINER_GUITARIST_TONY", "TRAINER_SAILOR_SKYLER"} | NEW

    def verdicts(split, header):
        row = next(c for c in R.CROSSINGS if c[:2] == (split, header))
        return [v for t, v in R.crossing(*row) if t["script"] not in moved]
    got = {h: verdicts(s, h) for s, h in (("Roark", "ROUTE_203"), ("Fantina", "ROUTE_206"),
                                          ("Byron", "ROUTE_218"))}
    want = {"ROUTE_203": 3, "ROUTE_206": 9, "ROUTE_218": 2}
    ok = all(len(got[h]) == n and set(got[h]) == {"avoidable"} for h, n in want.items())
    results.append(("Ian's avoidable routes come out avoidable", ok,
                    ", ".join(f"{h} {len(v)} {sorted(set(v))}" for h, v in got.items())))


def check_gates(results):
    """Field moves and story gates hold trainers back until their split:
    Route 213's swimmers need Surf, which Wake's split lacks, and the
    Psyduck on Route 210 South keep the ninja boys out of reach until
    Byron's split."""
    def verdicts(split, header):
        row = next(c for c in R.CROSSINGS if c[:2] == (split, header))
        return {t["script"]: v for t, v in R.crossing(*row)}
    swim = verdicts("Wake", "ROUTE_213")
    before = verdicts("Maylene", "ROUTE_210_SOUTH")
    after = verdicts("Byron", "ROUTE_210_SOUTH")
    ninjas = [k for k in before if "NINJA_BOY" in k]
    ok = (swim["TRAINER_SWIMMER_MARY"] == "not reached"
          and all(before[k] == "not reached" for k in ninjas)
          and all(after[k] != "not reached" for k in ninjas) and len(ninjas) == 3)
    results.append(("Surf and the Psyduck gate the trainers behind them", ok,
                    f"Mary {swim['TRAINER_SWIMMER_MARY']}, ninja boys "
                    f"{[before[k] for k in ninjas]} then {[after[k] for k in ninjas]}"))


def check_late_visits(results):
    """The 22 later visits (required.late_visits; 16 until the Kaizo comb's
    levels, step 12, put six more teams in a later split than their map's;
    18 until Somnu and Moira at Lake Verity became a story fight): every one
    a crossing reaches lands in a split whose closing boss's ace covers its
    own, and the rest are off the story path. 18 are placed since Route 219
    became a crossing in Byron's split's pass (2026-10-31): Tubers Trenton
    and Mariel, at Byron's levels on a map Roark's split first opens, and
    Swimmer Vincent, moved there, all land under Byron's cap."""
    first = R.first_crossings()
    ox = data.oxide_trainers()
    aces = pool.closing_aces()
    placed, off, wrong = 0, 0, []
    for _split, tr_id in R.late_visits():
        hit = first.get(ox[tr_id]["constant"])
        if not hit:
            off += 1
            continue
        cap = aces[hit[0]]
        ace = max(m["level"] for m in ox[tr_id]["party"])
        placed += 1
        if ace > cap:
            wrong.append(ox[tr_id]["stem"])
    results.append(("the 22 later visits land under their split's cap", not wrong and placed == 18,
                    f"{placed} placed, {off} off the story path" + (f"; over cap {wrong}" if wrong else "")))


def check_gauntlet_sections(results):
    """The sections keep Ian's rulings: the built seven (src/gauntlet.c),
    Victory Road 1F halved as the code lists it with its 2F and B1F detours
    left out, and Mt. Coronet's bosses and hard officers out. Moved here from test_b6 when the first scoring system
    retired (2026-10-13). Ten until the Eterna building's 3F, with Officer
    Moira, left the gauntlets (Ian, 2026-10-31), and neither of its trainers
    may sit in a section. Nine until the Galactic HQ's four became the
    basement run and the tower (Ian, 2026-11-02), each of five trainers, and
    no named officer may sit in either. His 2 to 5 trainers a section is an
    estimate (Ian, 2026-12-26), so a section outside it is named and fails
    nothing; one with no trainer at all does."""
    from . import gauntlet
    sizes = {(area, s[0]): len(gauntlet.section_trainers(area, s))
             for area, sections in gauntlet.SECTIONS.items() for s in sections}
    coronet = {tr for s in gauntlet.SECTIONS["mt_coronet"]
               for tr in gauntlet.section_trainers("mt_coronet", s)}
    names = {tr: t["constant"] for tr, t in data.oxide_trainers().items()}
    vr = [{names[tr] for tr in gauntlet.section_trainers("victory_road", s)}
          for s in gauntlet.SECTIONS["victory_road"]]
    eterna = {names[tr] for s in gauntlet.SECTIONS["galactic_eterna"]
              for tr in gauntlet.section_trainers("galactic_eterna", s)}
    hq = {names[tr] for s in gauntlet.SECTIONS["galactic_hq"]
          for tr in gauntlet.section_trainers("galactic_hq", s)}
    officers = {names[tr] for tr, t in data.oxide_trainers().items() if t["name"].startswith("Officer ")}
    ok = (len(sizes) == 7 and all(sizes.values()) and not coronet & {520, 526, 834}
          and not hq & officers and sizes.get(("galactic_hq", "the basement run")) == 5
          and sizes.get(("galactic_hq", "the tower")) == 5
          and not eterna & {"TRAINER_SCIENTIST_TRAVON", "TRAINER_GALACTIC_GRUNT_TEAM_GALACTIC_ETERNA_BUILDING_3F"}
          and vr == [{"TRAINER_PSYCHIC_BRYCE", "TRAINER_BIRD_KEEPER_HANA", "TRAINER_ACE_TRAINER_MARIAH"},
                     {"TRAINER_BLACK_BELT_MILES", "TRAINER_DRAGON_TAMER_CLINTON", "TRAINER_VETERAN_EDGAR"}])
    noted = [f"{area}, {name}: {n}" for (area, name), n in sizes.items() if not 2 <= n <= 5]
    results.append(("gauntlet sections as Ian ruled them, bosses left out", ok,
                    f"{len(sizes)} sections" + (f"; outside his feel of 2 to 5 trainers: {noted}" if noted else "") if ok else f"{sizes}, Coronet {coronet}, 1F {vr}"))


def _gauntlet_code():
    """The built sections as src/gauntlet.c lists them: {section: {maps,
    ways in, ways back, trainers}}, its lines and its exits. Each way is
    (map, warp index, item, until), the item being the one whose holding
    makes a way back refuse and until the one whose holding lets it pass
    (None: no such test)."""
    import os
    import re
    text = open(os.path.join(data.ROOT, "src", "gauntlet.c"), encoding="utf-8").read()
    start = text.index("sGauntletSections[GAUNTLET_SECTION_COUNT]")
    body = text[text.index("= {", start) + 3:text.index("sGauntletLines[]")]
    hdr = lambda m: m.replace("MAP_HEADER_", "")
    warp = re.compile(r"\{\s*MAP_HEADER_(\w+),\s*(\d+),\s*ITEM_(\w+),\s*ITEM_(\w+)\s*\}")
    sections = {}
    for name, block in re.findall(r"\[(GAUNTLET_\w+)\]\s*=\s*\{(.*?)\n    \},", body, re.S):
        def field(key):
            m = re.search(r"\." + key + r"\s*=\s*\{(.*?)\}\s*,\s*\n", block, re.S)
            return m.group(1) if m else ""
        maps = [hdr(m) for m in re.findall(r"MAP_HEADER_\w+", field("maps")) if m != "MAP_HEADER_INVALID"]
        ways = {}
        for key in ("waysIn", "waysBack"):
            m = re.search(r"\." + key + r"\s*=\s*\{(.*?)END_WARPS", block, re.S)
            ways[key] = [(mp, int(i), None if it == "NONE" else "ITEM_" + it,
                          None if un == "NONE" else "ITEM_" + un)
                         for mp, i, it, un in warp.findall(m.group(1) if m else "")]
        trainers = re.findall(r"\{\s*(TRAINER_\w+),", block)
        sections[name] = {"maps": maps, "in": ways["waysIn"], "back": ways["waysBack"], "trainers": trainers}
    lines = re.findall(r"\{\s*MAP_HEADER_(\w+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*DIR_\w+,\s*(GAUNTLET_\w+)\s*\}",
                       text[text.index("sGauntletLines[]"):text.index("sGauntletExits[]")])
    exits = re.findall(r"\{\s*MAP_HEADER_(\w+),\s*(\d+),\s*(GAUNTLET_\w+)\s*\}",
                       text[text.index("sGauntletExits[]"):text.index("GetSectionVar")])
    return sections, lines, [(m, int(i), s) for m, i, s in exits]


# Sections whose every listed trainer must stand where the section opens, so
# that the player can always finish one from inside it: the Galactic HQ's
# basement run and its tower (Ian, 2026-11-02; section 6 alone earlier the
# same day).
WHOLE_LIST = {"GAUNTLET_GALACTIC_HQ_BASEMENT", "GAUNTLET_GALACTIC_HQ_TOWER"}


def check_gauntlet_no_trap(results):
    """No gauntlet section can shut the player in (the trap of 2026-11-02).
    From every way in, walking the section's maps on foot and through every
    warp that stays on them, with each way back the open section refuses
    taken as refused, the player must reach either a way off the section's
    maps or every trainer that closes it. Read twice, once holding the item
    a way back may name (its locked doors then open) and once without (the
    Galactic HQ's key doors shut). Section 6 failed this until it moved to
    3F's east stairs: with the Galactic Key held, 3F west's only stairs
    refused and two of its four trainers stood on the east side. The HQ's
    basement run refuses its way back only until the key is held, so it is
    read both ways too: without the key the five trainers must all be in
    reach, and with it the warehouse must be. The walk is
    tools/oxide/mapreach.py's, with objects other than key doors and
    bollards ignored."""
    import json
    import os
    sys.path.insert(0, os.path.join(data.ROOT, "tools", "oxide"))
    import mapreach
    sections, lines, exits = _gauntlet_code()
    events = {}

    def ev(m):
        if m not in events:
            fields = mapreach.maprender.header_fields("MAP_HEADER_" + m)
            path = os.path.join(data.ROOT, "res/field/events", fields["eventsArchiveID"] + ".json")
            events[m] = json.load(open(path, encoding="utf-8"))
        return events[m]

    walks = {}

    def walk(m, held, extra=()):
        key = (m, held, tuple(extra))
        if key not in walks:
            walls = list(extra)
            for o in ev(m)["object_events"]:
                g = o["graphics_id"]
                if "BOLLARD" in g or ("GALACTIC_HQ_DOOR" in g and not held):
                    walls.append((o["x"], o["z"]))
            walks[key] = mapreach.MapWalk("MAP_HEADER_" + m, walls)
        return walks[key]

    problems, read = [], 0
    for name, s in sections.items():
        if not s["maps"]:
            continue
        starts = [(m, i) for m, i, _it, _un in s["in"]]
        starts += [(m, ("tile", int(fx), int(fz))) for m, _nx, _nz, fx, fz, sec in lines if sec == name]
        line_walls = {m: [(int(nx), int(nz))] for m, nx, nz, _fx, _fz, sec in lines if sec == name}
        items = {item for _m, _i, it, un in s["back"] for item in (it, un) if item}
        for held in sorted({False, True} if items else {True}):
            refused = {(m, i) for m, i, it, un in s["back"]
                       if (it is None or held) and (un is None or not held)}
            def search(first, stop=True):
                """(the way off reached or None, trainers met, places entered);
                with stop False, the whole of the open section is walked."""
                seen, todo, met = {first}, [first], set()
                while todo:
                    m, x, z = todo.pop()
                    wk = walk(m, held, line_walls.get(m, ()))
                    tiles = wk.reach(x, z)
                    met |= {t for t, tx, tz in wk.trainers if wk.touches(tiles, tx, tz)}
                    for j, w in enumerate(ev(m)["warp_events"]):
                        if not wk.touches(tiles, w["x"], w["z"]) or (m, j) in refused:
                            continue
                        dest = w["dest_header_id"].replace("MAP_HEADER_", "")
                        if dest not in s["maps"] or (dest, w["dest_warp_id"], name) in exits:
                            if stop:
                                return f"{m} warp {j} to {dest}", met, seen
                            continue
                        dw = ev(dest)["warp_events"]
                        if w["dest_warp_id"] < len(dw):
                            nxt = (dest, dw[w["dest_warp_id"]]["x"], dw[w["dest_warp_id"]]["z"])
                            if nxt not in seen:
                                seen.add(nxt)
                                todo.append(nxt)
                return None, met, seen

            for start in starts:
                read += 1
                m0, w0 = start
                if isinstance(w0, tuple):
                    first = (m0, w0[1], w0[2])
                else:
                    wp = ev(m0)["warp_events"][w0]
                    first = (m0, wp["x"], wp["z"])
                # Every place the open section lets the player stand, not
                # only its way in: a ledge or a one-way warp could leave a
                # later pocket with neither a way off nor the trainers.
                _left, met_all, places = search(first, stop=False)
                if name in WHOLE_LIST and not set(s["trainers"]) <= met_all:
                    problems.append(f"{name} from {m0} {w0}: {sorted(set(s['trainers']) - met_all)} "
                                    "cannot be reached from its way in")
                for place in sorted(places):
                    left, met, _seen = search(place)
                    if left is None and not set(s["trainers"]) <= met:
                        problems.append(f"{name} from {m0} {w0}, at {place}"
                                        f"{' holding ' + '/'.join(items) if held and items else ''}: no way off, "
                                        f"and {sorted(set(s['trainers']) - met)} out of reach")
                        break
    results.append(("no gauntlet section can shut the player in", not problems and read > 0,
                    f"{read} ways in read" if not problems else "; ".join(problems)))


def _canalave_gym_floor():
    """The open tiles of Canalave Gym's ground floor, from the collision map
    the game reads there in place of the tiles' own bit
    (src/overlay008/gym_features.c, sCanalaveGymCollisionMaps[0])."""
    import os
    import re
    with open(os.path.join(data.ROOT, "src", "overlay008", "gym_features.c"), encoding="utf-8") as f:
        src = f.read()
    body = src[src.index("sCanalaveGymCollisionMaps"):]
    body = body[body.index("=") + 1:body.index("};")]
    floor = [int(v) for v in re.findall(r"\b[01]\b", body)][:32 * 32]
    return {(x, z) for z in range(32) for x in range(32) if not floor[z * 32 + x]}


def check_byron_order(results):
    """Byron's split runs Cyrus 1, Surf, the south and Pal Park, then Barry 5,
    then Iron Island and the gym, then the library (Ian, 2026-10-31). The
    south's three routes, from Sandgem to Pal Park's door, open with Surf
    and not before it. Barry's trigger across Canalave's bridge, which fights
    only once the Pal Park double is won and before that sends the player
    back, holds the sailor to Iron Island and the gym's door: with the
    trigger's tiles shut neither is reached from Route 218's gate, with them
    open both are. The island is walked from the boat to Riley's grunts on
    B2F, room by room, since the ferry is a script; inside the gym, the
    trigger across the row past the entrance (its coord event, which holds
    until Riley's tag battle is won) leaves the player nowhere to go but
    out; and Barry at the library door, who waits for the same battle,
    keeps the library shut."""
    from . import world
    south = [("SANDGEM_TOWN", "ROUTE_202", "ROUTE_219"), ("ROUTE_219", "SANDGEM_TOWN", "ROUTE_220"),
             ("ROUTE_220", "ROUTE_219", "ROUTE_221"), ("ROUTE_221", "ROUTE_220", "PAL_PARK_LOBBY")]

    def south_open(split):
        fields = [(R.Field(h, split), a, b) for h, a, b in south]
        return all(f.path(f.ends(a), f.ends(b)) for f, a, b in fields)
    canalave = R.Field("CANALAVE_CITY", "Byron")
    start = canalave.ends("ROUTE_218_GATE_TO_CANALAVE_CITY")
    gym_door = world.warps_to("CANALAVE_CITY", "CANALAVE_CITY_GYM")
    library = world.warps_to("CANALAVE_CITY", "CANALAVE_LIBRARY_1F")
    sailor = canalave.ends("@LOCALID_SAILOR_ELDRITCH")
    bridge = next(c for c in world.events("CANALAVE_CITY")["coord_events"]
                  if c["var"] == "VAR_CANALAVE_CITY_STATE" and c["value"] == 0)
    barry_5 = frozenset((bridge["x"] + i, bridge["z"] + j)
                        for i in range(bridge["width"]) for j in range(bridge["length"]))
    held = canalave.reach(start, barry_5)
    seen = canalave.reach(start)
    got = {"south before Surf": south_open("Wake"), "south with Surf": south_open("Byron"),
           "sailor before Barry 5": bool(held & sailor), "gym door before Barry 5": bool(held & gym_door),
           "sailor": bool(seen & sailor), "gym door": bool(seen & gym_door)}
    barry = next(o for o in world.events("CANALAVE_CITY")["object_events"]
                 if o["id"] == "LOCALID_RIVAL_LIBRARY")
    canalave.objects[(barry["x"], barry["z"])] = barry
    got["library past Barry"] = bool(canalave.reach(start) & library)

    # The island, floor by floor, from the boat's landing beside its sailor.
    walk = [("IRON_ISLAND", {(100, 502)}, world.warps_to("IRON_ISLAND", "IRON_ISLAND_1F")),
            ("IRON_ISLAND_1F", world.warps_to("IRON_ISLAND_1F", "IRON_ISLAND"),
             world.warps_to("IRON_ISLAND_1F", "IRON_ISLAND_B1F_RIGHT_ROOM")),
            ("IRON_ISLAND_B1F_RIGHT_ROOM", world.warps_to("IRON_ISLAND_B1F_RIGHT_ROOM", "IRON_ISLAND_1F"),
             world.warps_to("IRON_ISLAND_B1F_RIGHT_ROOM", "IRON_ISLAND_B2F_LEFT_ROOM")),
            ("IRON_ISLAND_B2F_LEFT_ROOM",
             world.warps_to("IRON_ISLAND_B2F_LEFT_ROOM", "IRON_ISLAND_B1F_RIGHT_ROOM"), {(21, 40), (21, 41)})]
    got["island to Riley's grunts"] = all(R.Field(h, "Byron").path(a, b) for h, a, b in walk)

    gym = next((c for c in world.events("CANALAVE_CITY_GYM")["coord_events"]
                if c["var"] == "VAR_MAP_LOCAL_0x00"), {"x": 0, "z": 0, "width": 0})
    trigger = {(gym["x"] + i, gym["z"]) for i in range(gym["width"])}
    floor = _canalave_gym_floor()
    entrance = {(w["x"], w["z"]) for w in world.events("CANALAVE_CITY_GYM")["warp_events"]}
    inside, frontier = set(entrance), list(entrance)
    while frontier:
        x, z = frontier.pop()
        for dx, dz in world.DIRS.values():
            n = (x + dx, z + dz)
            if n in floor and n not in trigger and n not in inside:
                inside.add(n)
                frontier.append(n)
    # Past the row the entrance opens onto, two rows north of the door.
    door_z = min(z for _x, z in entrance)
    got["gym past the entrance row"] = any(z < door_z - 1 for _x, z in inside)
    want = {"south before Surf": False, "south with Surf": True,
            "sailor before Barry 5": False, "gym door before Barry 5": False,
            "sailor": True, "gym door": True, "library past Barry": False,
            "island to Riley's grunts": True, "gym past the entrance row": False}
    results.append(("Byron's split runs the south, Barry 5, the island, the gym, then the library",
                    got == want,
                    ", ".join(f"{k} {v}" for k, v in got.items())))


def check_unpushable_boulders(results):
    """A Strength boulder the game cannot push stays a wall once Strength is
    held, and one it can push is taken as gone (2026-10-31). Lake Verity's
    boulder beside grunt 4, at (53,45), has solid tiles to its east and
    south and the grunt to its north, so no push moves it. The one beside
    grunt 3, at (46,45), can be pushed west onto the lake from the grass at
    (47,45), since water does not stop a boulder. Route 215's two, which
    close Dennis and Maya's corridor, cannot be pushed either."""
    verity = R.Field("LAKE_VERITY", "Candice")
    route_215 = R.Field("ROUTE_215", "League")

    def held(field, xz):
        o = field.objects.get(xz)
        return bool(o) and o["graphics_id"] == "OBJ_EVENT_GFX_STRENGTH_BOULDER"
    got = {"Verity (53,45)": held(verity, (53, 45)), "Verity (46,45)": held(verity, (46, 45)),
           "Route 215 (647,596)": held(route_215, (647, 596)),
           "Route 215 (647,599)": held(route_215, (647, 599))}
    want = {"Verity (53,45)": True, "Verity (46,45)": False,
            "Route 215 (647,596)": True, "Route 215 (647,599)": True}
    results.append(("a boulder that cannot be pushed stays a wall with Strength", got == want,
                    ", ".join(f"{k} {'wall' if v else 'gone'}" for k, v in got.items())))


def check_lake_verity_surf(results):
    """Lake Verity's grunts 3 and 4 read avoidable on Surf alone (2026-10-31).
    Ian recalled that the water round them cannot be reached and that a
    boulder cannot be pushed into water; the game's code allows both. Surf
    is offered when the faced tile is surfable, unless the player stands on
    a raised bridge (PlayerAvatar_CanUseSurf), and Oxide asks only for the
    Fen Badge and Celestic's story (field_control.c); no collision bit,
    tile side or height is read. The shore at (44,46) stands at height 16
    and the water at 8, under the 20 that stops a step
    (terrain_collision_manager.c, GetVerticalDirection), and the same holds
    at the landing, (48,43). A boulder's push refuses only the collision
    bit, a wall behaviour, a missing tile or an object (sub_02063E18). So
    the verdicts stand: with Surf both grunts are avoidable, boulder or no
    boulder, and without it both are required. If Ian wants the pair
    mandatory, the map must change."""
    def verdicts(field):
        start, goal = field.ends("VERITY_LAKEFRONT"), field.ends("@LOCALID_MARS")
        return {t["script"][-1]: "avoidable" if field.path(start, goal, frozenset(field.sight(t)))
                else "required" for t in field.trainers if t["script"][-1] in "34"}
    built = R.Field("LAKE_VERITY", "Candice")
    held = R.Field("LAKE_VERITY", "Candice")
    held.objects[(46, 45)] = {"graphics_id": "OBJ_EVENT_GFX_STRENGTH_BOULDER"}
    dry = R.Field("LAKE_VERITY", "Candice")
    dry.can = dry.can - {"surf"}
    got = {"with Surf": verdicts(built), "boulder held": verdicts(held), "no Surf": verdicts(dry)}
    ok = (set(got["with Surf"].values()) == {"avoidable"} and got["boulder held"] == got["with Surf"]
          and set(got["no Surf"].values()) == {"required"} and len(got["no Surf"]) == 2)
    results.append(("Lake Verity's grunts 3 and 4 hang on Surf alone", ok,
                    "; ".join(f"{k} {sorted(set(v.values()))}" for k, v in got.items())))


def check_totals(results):
    got = {"required": 0, "avoidable": 0}
    for c in R.summary().values():
        for k, v in c.items():
            got[k] = got.get(k, 0) + v
    got["never reached"] = len(R.never_reached())
    results.append(("totals match the pinned reading", got == TOTALS, str(got)))


def main():
    results = []
    for check in (check_crossings_resolve, check_sight_and_ledges, check_route_202, check_ian_examples,
                  check_gates, check_late_visits, check_gauntlet_sections, check_gauntlet_no_trap, check_byron_order,
                  check_unpushable_boulders, check_lake_verity_surf, check_totals):
        check(results)
    width = max(len(label) for label, _, _ in results)
    failed = 0
    for label, ok, note in results:
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:{width}}  {note}")
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
