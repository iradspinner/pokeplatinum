"""M4 acceptance: the server's endpoints, and that an edit stays local.

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_m4

Starts the server on a spare port, drives it over HTTP the way the page does,
and restores every file it touched. The gate is the design doc's: an edit made
through the UI lands in git diff at the right key with no other key touched.
"""
import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request

from . import analysis as A
from . import dex
from . import model
from . import server as srv

# The server listens on a port the system picks, set in main(), so two
# gates running at once never collide on a fixed one (Ian, 2026-10-13; the
# other server tests already did this).
BASE = None
AREA = "encounters_route_214"


def get(path):
    # A cold /api/alpha reads the census and every trainer, about 8 seconds.
    with urllib.request.urlopen(BASE + path, timeout=60) as r:
        return json.loads(r.read())


def post(path, body):
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        # The alpha export rebuilds the checklist, a few seconds cold.
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def git(*args):
    return subprocess.run(["git", *args], cwd=model.repo_root(),
                          capture_output=True, text=True).stdout


_SNAPSHOTS = {}


def snapshot(path):
    """Remember a file's text so writes can be measured against it and undone.
    Restoring with `git checkout --` would throw away every uncommitted change
    in the file, not just this suite's; in this shared checkout that reverted
    Route 214 and Route 205 south to stale tables more than once."""
    with open(os.path.join(model.repo_root(), path), encoding="utf-8") as f:
        _SNAPSHOTS[path] = f.read()


def restore(path):
    with open(os.path.join(model.repo_root(), path), "w",
              encoding="utf-8", newline="\n") as f:
        f.write(_SNAPSHOTS[path])


def changed_lines(path):
    """(added, removed) content lines for one file, headers excluded: against
    the snapshot when one was taken, else against HEAD."""
    if path in _SNAPSHOTS:
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                         encoding="utf-8", newline="\n") as f:
            f.write(_SNAPSHOTS[path])
            snap = f.name
        try:
            out = git("diff", "--no-index", "-U0", "--", snap,
                      os.path.join(model.repo_root(), path)).splitlines()
        finally:
            os.unlink(snap)
    else:
        out = git("diff", "-U0", "--", path).splitlines()
    add = [l for l in out if l.startswith("+") and not l.startswith("+++")]
    rem = [l for l in out if l.startswith("-") and not l.startswith("---")]
    return add, rem


def check_endpoints(results):
    areas = get("/api/areas")
    # Every area with a table of any kind: the live grass tables plus the
    # water-only areas (Twinleaf Town, Route 219 and the cities), which are
    # capture areas by their rods (Ian, 2026-09-21).
    # Less the unknown_5xx rooms, parked out of the browser tool (Ian, 2026-09-22).
    want = sum(1 for a in model.load_all()
               if (a.land_active or a.kinds_present()) and not srv.parked(a.name))
    # The scripted sources are rows of their own since 2026-09-26, keyed
    # "scripted:<id>", one per entry in scripted.json.
    from . import scripted
    tables = [r for r in areas["rows"] if not r["area"].startswith(scripted.KEY_PREFIX)]
    sources = len(areas["rows"]) - len(tables)
    results.append(("GET /api/areas returns every area with a table of any kind, and "
                    "every scripted source",
                    len(tables) == want and sources == len(scripted.load()),
                    f"{len(tables)} table rows, want {want}; {sources} scripted"))
    results.append(("areas carries game metrics and lint",
                    "game" in areas and "game_findings" in areas
                    and "thresholds" in areas, ""))
    sp = get("/api/species")["species"]
    results.append(("GET /api/species is the whole dex, labelled",
                    len(sp) > 400
                    and all("value" in r and "label" in r for r in sp)
                    and not any("." in r["value"] for r in sp),
                    f"{len(sp)} species"))
    d = get(f"/api/area/{AREA}")
    results.append(("GET /api/area has slots, rungs, merged, lint",
                    len(d["slots"]) == 12 and d["rungs"] and d["merged"]
                    and "findings" in d,
                    f"{len(d['rungs'])} rungs, {len(d['merged'])} species"))
    results.append(("rows carry play order and caught state",
                    all(k in areas["rows"][0] for k in
                        ("level_min", "level_med", "live_species",
                         "best_share", "holds", "split_rank", "order")), ""))
    # Play order groups by split, Post last, whatever the levels say.
    ranks = [r["split_rank"] for r in areas["rows"] if r["split_rank"] is not None]
    post = srv.progression.split_index(model.load_sidecar()).get("Post")
    results.append(("every split has a rank and Post ranks last",
                    len(ranks) == len(areas["rows"]) and max(ranks) == post, ""))


def check_display_names(results):
    """The page never shows a raw constant. Six names plus farfetchd need
    special handling; everything else title-cases."""
    labels = {r["value"]: r["label"] for r in get("/api/species")["species"]}
    want = {
        "SPECIES_GLALIE": "Glalie",
        "SPECIES_NIDORAN_F": "Nidoran♀",
        "SPECIES_NIDORAN_M": "Nidoran♂",
        "SPECIES_MR_MIME": "Mr. Mime",
        "SPECIES_MIME_JR": "Mime Jr.",
        "SPECIES_HO_OH": "Ho-Oh",
        "SPECIES_PORYGON_Z": "Porygon-Z",
        "SPECIES_FARFETCHD": "Farfetch'd",
        "SPECIES_PORYGON2": "Porygon2",
    }
    bad = {k: labels.get(k) for k, v in want.items() if labels.get(k) != v}
    results.append(("special-cased names are right", not bad, str(bad)))
    results.append(("no label leaks SPECIES_ or shouts",
                    not any("SPECIES_" in v or v.isupper()
                            for v in labels.values()), ""))
    d = get(f"/api/area/{AREA}")
    results.append(("area payload labels every species",
                    all("label" in s for s in d["slots"])
                    and all("label" in m for m in d["merged"])
                    and all("label" in p for r in d["rungs"] for p in r["pool"]),
                    ""))


def check_caught_is_global(results):
    """Ticking one species has to move every table that holds it, because the
    dupes clause is what makes a distant table worth walking to."""
    post("/api/caught", {"clear": True})
    before = {r["area"]: r for r in get("/api/areas")["rows"]}
    code, payload = post("/api/caught",
                         {"area": "encounters_route_201",
                          "species": "SPECIES_WOOLOO"})
    results.append(("caught write is recorded against its area",
                    code == 200
                    and payload["encounters"] == {"encounters_route_201":
                                                  "SPECIES_WOOLOO"},
                    f"HTTP {code}"))
    rows = {r["area"]: r for r in get("/api/areas")["rows"]}
    results.append(("the area list shows what was caught there",
                    rows["encounters_route_201"]["encounter_label"] == "Wooloo"
                    and rows["encounters_route_202"]["encounter_label"] is None,
                    ""))
    code, payload = post("/api/caught",
                         {"area": "encounters_route_201",
                          "species": "SPECIES_SHINX"})
    results.append(("a second tick on the same area replaces the first",
                    payload["encounters"] == {"encounters_route_201":
                                              "SPECIES_SHINX"}, ""))
    # Fletchling: a Route 201 line that sits in other tables' top rungs, so
    # owning it lifts a rarer line's odds there (Wooloo did, until the pick-list
    # grew on 2026-09-26 and the Starly and Bidoof lines took its slots).
    post("/api/caught", {"area": "encounters_route_201",
                         "species": "SPECIES_FLETCHLING"})
    after = {r["area"]: r for r in get("/api/areas")["rows"]}
    moved = [a for a in before
             if before[a]["live_species"] != after[a]["live_species"]]
    results.append(("one tick moves every table holding it",
                    len(moved) > 1, f"{len(moved)} tables"))
    # tables only: a scripted source's row has no rung to improve
    improved = [a for a in moved if not a.startswith("scripted:")
                and after[a]["best_share"] > before[a]["best_share"]]
    results.append(("removing owned mass lifts the odds elsewhere",
                    bool(improved),
                    f"{len(improved)} tables, e.g. "
                    f"{improved[0] if improved else '-'}"))

    d = get("/api/area/encounters_route_201")
    bidoof = [s for s in d["slots"] if s["species"] == "SPECIES_FLETCHLING"]
    results.append(("slots report caught state",
                    bidoof and all(s["caught"] for s in bidoof), ""))
    pool = d["rungs"][0]["pool"]
    live = [p for p in pool if not p["caught"]]
    total = sum(p["cond"] for p in live if p["cond"] is not None)
    results.append(("conditional odds renormalise over the uncaught",
                    abs(total - 1.0) < 1e-9, f"sum {total:.6f}"))
    results.append(("caught species carry no conditional share",
                    all(p["cond"] is None for p in pool if p["caught"]), ""))

    code, _ = post("/api/caught", {"area": "encounters_route_201",
                                   "species": "SPECIES_NOPE"})
    results.append(("unknown species refused", code == 400, f"HTTP {code}"))
    code, _ = post("/api/caught", {"species": "SPECIES_WOOLOO"})
    results.append(("a tick without an area is refused", code == 400,
                    f"HTTP {code}"))
    post("/api/caught", {"clear": True})
    results.append(("clear empties every encounter",
                    get("/api/caught")["encounters"] == {}, ""))


def check_rejections(results):
    """The page's datalist is a suggestion, not a constraint, so the server is
    the only thing standing between a typo and a broken build."""
    # /api alone, or a route missing the name it needs, is a 404, not a 500.
    codes = []
    for path in ("/api", "/api/area", "/api/sprite"):
        try:
            get(path)
            codes.append(200)
        except urllib.error.HTTPError as e:
            codes.append(e.code)
    results.append(("a bare /api or a route missing its name is a 404",
                    codes == [404, 404, 404], str(codes)))
    cases = [
        ("bad species refused", f"/api/area/{AREA}/slot",
         {"slot": 0, "species": "SPECIES_GIBEL"}, 400),
        ("bad level refused", f"/api/area/{AREA}/slot",
         {"slot": 0, "level": 999}, 400),
        ("bad slot refused", f"/api/area/{AREA}/slot",
         {"slot": 12, "level": 5}, 400),
        ("bad time index refused", f"/api/area/{AREA}/time",
         {"layer": "night", "index": 7, "species": "SPECIES_ABRA"}, 400),
        ("non-time layer refused", f"/api/area/{AREA}/time",
         {"layer": "radar", "index": 0, "species": "SPECIES_ABRA"}, 400),
    ]
    snapshot(f"{model.ENC_DIR}/{AREA}.json")
    for label, path, body, want in cases:
        code, payload = post(path, body)
        results.append((label, code == want,
                        f"HTTP {code} {payload.get('error', '')[:60]}"))
    add, rem = changed_lines(f"{model.ENC_DIR}/{AREA}.json")
    results.append(("a refused write changes nothing on disk",
                    not add and not rem, f"{len(add)} added, {len(rem)} removed"))


def check_edit_is_local(results):
    """The M4 gate itself."""
    path = f"{model.ENC_DIR}/{AREA}.json"
    snapshot(path)
    before = get(f"/api/area/{AREA}")
    try:
        code, out = post(f"/api/area/{AREA}/slot",
                         {"slot": 4, "level": before["slots"][4]["level_min"] + 1})
        results.append(("slot write accepted", code == 200 and out.get("changed"),
                        f"HTTP {code}"))
        add, rem = changed_lines(path)
        results.append(("one slot edit -> one line in git diff",
                        len(add) == 1 and len(rem) == 1,
                        f"+{len(add)} -{len(rem)}"))
        results.append(("the line that moved is the level",
                        bool(add) and '"level"' in add[0],
                        add[0].strip() if add else ""))

        code, _ = post(f"/api/area/{AREA}/time",
                       {"layer": "day", "index": 0, "species": "SPECIES_ABRA"})
        add, rem = changed_lines(path)
        results.append(("a day-layer write adds exactly one more line",
                        len(add) == 2 and len(rem) == 2,
                        f"+{len(add)} -{len(rem)}"))

        code, out = post(f"/api/area/{AREA}/rate", {"land_rate": 25})
        add, _ = changed_lines(path)
        results.append(("a land_rate write adds exactly one more line",
                        len(add) == 3, f"+{len(add)}"))
        results.append(("the response carries fresh metrics",
                        out["rate"] == 25 and "metrics" in out, ""))
    finally:
        restore(path)
    add, rem = changed_lines(path)
    results.append(("test restored the file", not add and not rem, ""))


def check_lines_dupe_out(results):
    """The dupes clause works on families, not species. Catching Shinx on
    Route 201 has to zero every Shinx-line entry everywhere."""
    post("/api/caught", {"clear": True})
    _, payload = post("/api/caught",
                      {"area": "encounters_route_201",
                       "species": "SPECIES_SHINX"})
    results.append(("catching one species owns its whole line",
                    set(payload["owned"]) == {"SPECIES_SHINX",
                                              "SPECIES_LUXIO",
                                              "SPECIES_LUXRAY"},
                    ", ".join(payload["owned"])))

    d = get("/api/area/encounters_route_202?kind=land")
    starly = [m for m in d["merged"] if m["species"] == "SPECIES_SHINX"][0]
    others = [m for m in d["merged"] if m["species"] != "SPECIES_SHINX"]
    results.append(("a caught species drops to zero",
                    starly["cond"] == 0, f"{starly['cond']}"))
    results.append(("everything else renormalises to 100%",
                    abs(sum(m["cond"] for m in others) - 1.0) < 1e-9,
                    f"{sum(m['cond'] for m in others) * 100:.4f}%"))
    results.append(("the rest actually rise",
                    all(m["cond"] > m["share"] for m in others), ""))
    results.append(("slot odds match the merged view",
                    abs(sum(s["odds"] for s in d["slots"]) - 1.0) < 1e-9, ""))

    # Every authored land table holds first stages only, so the evolved line
    # member to find is on a Super Rod table: Whiscash on Ravaged Path,
    # duped out by a Barboach caught on Route 203's Old Rod. (Gyarados in
    # Twinleaf's water until Magikarp was made scarce, 2026-09-26, then
    # Crawdaunt on Ravaged Path until its water was rewritten, 2026-12-25.)
    post("/api/caught", {"area": "encounters_route_203", "species": "SPECIES_BARBOACH"})
    n = get("/api/area/encounters_ravaged_path?kind=super_rod")
    staravia = [m for m in n["merged"] if m["species"] == "SPECIES_WHISCASH"]
    results.append(("an uncaught line member reads as duped",
                    bool(staravia) and staravia[0]["duped"]
                    and not staravia[0]["caught"]
                    and staravia[0]["cond"] == 0, ""))
    results.append(("a duped row says where and by what",
                    bool(staravia) and staravia[0]["caught_at"] == "Route 203"
                    and staravia[0]["via"] == "Barboach",
                    f"{staravia[0]['via'] if staravia else '-'}, "
                    f"{staravia[0]['caught_at'] if staravia else '-'}"))
    d201 = get("/api/area/encounters_route_201?kind=land")
    results.append(("the centre carries the area's encounter",
                    d201["encounter_label"] == "Shinx", ""))
    post("/api/caught", {"clear": True})


def check_plan_endpoint(results):
    """The planner over HTTP, the way the page calls it."""
    post("/api/caught", {"clear": True})
    # A species the table holds today, since the tables are redesigned.
    species = model.load_area("encounters_route_214").slots[0][0]
    d = get(f"/api/plan?area=encounters_route_214&species={species}&kind=land")
    results.append(("GET /api/plan returns a front with prose",
                    d.get("front") and len(d["lines"]) == len(d["front"]),
                    f"{len(d.get('front', []))} points"))
    results.append(("plan prose names species, not constants",
                    all("SPECIES_" not in s for s in d.get("lines", [])), ""))
    d2 = get("/api/plan?area=encounters_route_214&species=SPECIES_NOPE")
    results.append(("plan for an absent species has no front",
                    not d2.get("front"), ""))


def check_time_layers(results):
    """Day and night swap slots 2 and 3, so the list of what a player meets
    has to change with them rather than show the morning table all day."""
    area = next(a for a in model.load_all()
                if a.land_active and not srv.parked(a.name)
                and len(a.data.get("day") or []) == 2
                and len(a.data.get("night") or []) == 2
                and a.data["day"] != [a.slots[2][0], a.slots[3][0]])
    d = get(f"/api/area/{area.name}")
    ok, detail = True, []
    for layer in ("day", "night"):
        table = [(sp, lv, lv) for sp, lv in area.slots]
        for i, sp in enumerate(area.data[layer]):
            table[2 + i] = (sp, table[2 + i][1], table[2 + i][2])
        want = A.merged(table, A.LAND_RATES)
        got = {m["species"]: m["share"] for m in d["merged_layers"].get(layer, [])}
        ok &= got.keys() == want.keys() and all(
            abs(got[k] - want[k]) < 1e-9 for k in want)
        detail.append(f"{layer} {len(got)} species")
    results.append((f"day and night each get their own merged list ({area.name})",
                    ok, ", ".join(detail)))


def check_time_layer_catch(results):
    """A catch ticked on the Day tab is the day species, not the morning
    table's species in the same slot (Ian, 2026-09-30: Rookidee ticked on
    Route 201's Day table was recorded as Starly). The server gives each day
    and night species its own caught view, and the page ticks what the row
    holds."""
    # Route 201's day slot 2 is Rookidee over the morning's Starly, and its
    # night slot 3 is Kricketot over Blipbug. Sandgem Town's morning slot 2
    # is Starly under a day Pikipek, which Ian saw struck as a dupe.
    area, other = "encounters_route_201", "encounters_sandgem_town"
    a = model.load_area(area)
    for layer, i in (("day", 0), ("night", 1)):
        sp = a.data[layer][i]
        post("/api/caught", {"clear": True})
        post("/api/caught", {"area": area, "species": sp})
        d = get(f"/api/area/{area}")
        view = (d.get(f"{layer}_views") or [None, None])[i]
        morning = d["slots"][2 + i]
        row = next(r for r in get("/api/areas")["rows"] if r["area"] == area)
        o = get(f"/api/area/{other}")
        morning_there = [s for s in o["slots"] if s["species"] == morning["species"]]
        ok = (view is not None and view["species"] == sp and view["caught"]
              and morning["species"] != sp and not morning["caught"]
              and get("/api/caught")["encounters"] == {area: sp}
              and row["encounter"] == sp
              # the morning species is not struck elsewhere; the caught
              # line is, on the other table's own time layers too
              and all(not s["duped"] for s in morning_there)
              and all(v["duped"] for v in o["day_views"] + o["night_views"]
                      if dex.line_of(model.repo_root(), v["species"])
                      == dex.line_of(model.repo_root(), sp)))
        results.append((f"a {layer} species' catch reads as itself in the list and the dupes",
                        ok, f"{layer} {sp}, morning {morning['species']}"))
    post("/api/caught", {"clear": True})
    page = open(os.path.join(os.path.dirname(__file__), "ui", "index.html"),
                encoding="utf-8").read()
    results.append(("the slot row ticks the species it holds, and Reset caught redraws",
                    "setCaught(SEL, held," in page and "d.day_views" in page
                    and page.count("await reloadAfterCatch()") == 2, ""))


def check_alpha(results):
    """The alpha checklist (step 17) answers over HTTP, and the page has
    its view; test_alpha checks the counts."""
    d = get("/api/alpha")
    splits = [s["split"] for s in d.get("splits", [])]
    page = open(os.path.join(os.path.dirname(__file__), "ui", "index.html"),
                encoding="utf-8").read()
    results.append(("/api/alpha answers with every split, and the page has the Alpha view",
                    splits[:1] == ["Roark"] and "League" in splits and d["splits"][0]["zones"]
                    and 'data-view="alpha"' in page and 'id="alphamain"' in page,
                    f"{len(splits)} splits, {sum(len(s['zones']) for s in d['splits'])} zone visits"))


def check_alpha_notes(results):
    """The alpha checklist's notes over HTTP (stage B): the state answers,
    a note is saved and comes back stamped, a bad rating is a 400, and the
    export writes its two files. Under OXIDE_ALPHA_DIR, so Ian's notes are
    never touched."""
    import tempfile
    old = os.environ.get("OXIDE_ALPHA_DIR")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["OXIDE_ALPHA_DIR"] = tmp
        try:
            state = get("/api/alpha/state")
            code, saved = post("/api/alpha/feedback", {
                "key": "roark", "label": "Roark", "zone": "Oreburgh City", "split": "Roark",
                "fields": {"fought": True, "rating": 8, "note": "close"}})
            bad, _ = post("/api/alpha/feedback", {"key": "roark", "fields": {"rating": 0}})
            after = get("/api/alpha/state")["feedback"]["notes"].get("roark") or {}
            ecode, exported = post("/api/alpha/export", {})
            files = sorted(os.listdir(tmp))
        finally:
            if old is None:
                os.environ.pop("OXIDE_ALPHA_DIR", None)
            else:
                os.environ["OXIDE_ALPHA_DIR"] = old
    results.append(("the alpha notes: state, a stamped note, a refused rating, the export",
                    "feedback" in state and code == 200 and saved["entry"]["rating"] == 8
                    and saved["entry"]["stamp"]["zone"] == "Oreburgh City" and bad == 400
                    and after.get("note") == "close" and ecode == 200
                    and {"alpha-feedback.json", "alpha-notes.json", "alpha-notes.md"} <= set(files),
                    f"{code}, {bad}, {ecode}, {files}"))


def check_water_tables(results):
    """Surf and the three rods, with the fractional repel their level ranges
    require."""
    d = get("/api/area/encounters_route_205_south?kind=surf")
    results.append(("surf table loads with five slots",
                    len(d["slots"]) == 5 and d["ranged"],
                    f"rate {d['rate']}"))
    results.append(("all four water kinds are offered",
                    set(d["kinds"]) == {"land", "surf", "old_rod",
                                        "good_rod", "super_rod"},
                    ", ".join(d["kinds"])))
    results.append(("water slots carry a level range",
                    all("level_min" in s and "level_max" in s
                        for s in d["slots"]), ""))
    results.append(("lint does not run on water tables",
                    d["findings"] == [], "rules are calibrated on land"))
    # The page shows every water table under the one being edited.
    results.append(("the detail carries every water table in brief",
                    [w["kind"] for w in d["water"]] == [k for k in d["kinds"] if k != "land"]
                    and all(len(w["slots"]) == 5 and "odds" in w["slots"][0]
                            for w in d["water"]),
                    ", ".join(w["label"] for w in d["water"])))

    rates = A.SURF_RATES
    slots = [(s["species"], s["level_min"], s["level_max"]) for s in d["slots"]]
    base = A.merged(slots, rates)
    top = A.pool(slots, slots[0][2], rates)
    first = slots[0][0]
    results.append(("a mid-range lead shrinks a slot rather than cutting it",
                    0 < top.get(first, 0) < base[first],
                    f"{base[first]:.3f} -> {top.get(first, 0):.3f}"))

    path = f"{model.ENC_DIR}/encounters_route_205_south.json"
    snapshot(path)
    try:
        code, out = post("/api/area/encounters_route_205_south/slot",
                         {"kind": "surf", "slot": 0,
                          "level_max": d["slots"][0]["level_max"] + 1})
        add, rem = changed_lines(path)
        results.append(("a surf edit is one line at the right key",
                        code == 200 and len(add) == 1 and len(rem) == 1
                        and "level_max" in add[0],
                        add[0].strip() if add else f"HTTP {code}"))
    finally:
        restore(path)


def check_no_colour_literals(results):
    """Every colour lives in ui/theme.css as a token written once with
    light-dark(), so both themes come from the same place. A hex literal
    anywhere else is a colour one of the two themes never got, and it would
    break that theme quietly rather than loudly. The visual design asks for
    exactly this check."""
    import re
    ui = os.path.join(model.repo_root(), "tools", "oxide", "encounters", "ui")
    hex_colour = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b")
    found = {}
    for name in ("index.html", "theme.js"):
        with open(os.path.join(ui, name), encoding="utf-8") as f:
            hits = hex_colour.findall(f.read())
        if hits:
            found[name] = hits[:4]
    results.append(("index.html and theme.js hold no hex colour; theme.css owns them all",
                    not found, str(found)))


def check_dim_theme(results):
    """The Dim theme (Ian, 2026-09-28) keeps its text readable: read its
    values from theme.css and hold them to WCAG's 4.5:1 for text and the
    meaning colours on the panel and ground, 3:1 for faint, and 4.5:1 for ink
    on every type chip as Dim mixes it (the share of the type index.html's
    Dim chip rule blends into the panel, read from the page)."""
    import re
    ui = os.path.join(model.repo_root(), "tools", "oxide", "encounters", "ui")
    css = open(os.path.join(ui, "theme.css"), encoding="utf-8").read()
    block = re.search(r':root\[data-theme="dim"\]\s*\{(.*?)\}', css, re.S)
    dim = dict(re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})", block.group(1))) if block else {}
    types = dict(re.findall(r"--type-(\w+):\s*(#[0-9A-Fa-f]{6})", css))

    def lum(h):
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
        f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

    def ratio(a, b):
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    def mix(a, b, p):
        return "#" + "".join(f"{round(int(a[i:i + 2], 16) * p + int(b[i:i + 2], 16) * (1 - p)):02X}"
                             for i in (1, 3, 5))

    page = open(os.path.join(ui, "index.html"), encoding="utf-8").read()
    rule = re.search(r':root\[data-theme="dim"\] \.chip[^{]*\{\s*background: color-mix\(in srgb, '
                     r'var\(--t\) (\d+)%', page)
    chip_mix = int(rule.group(1)) / 100 if rule else 0.34
    short = [] if rule else ["no Dim chip rule in index.html"]
    if dim:
        for surface in ("panel", "ground"):
            for token, need in (("ink", 4.5), ("dim", 4.5), ("mass", 4.5), ("place-ink", 4.5),
                                ("act", 4.5), ("warn", 4.5), ("error", 4.5), ("faint", 3.0)):
                r = ratio(dim[token], dim[surface])
                if r < need:
                    short.append(f"{token} on {surface} {r:.1f}")
        for name, colour in types.items():
            r = ratio(dim["ink"], mix(colour, dim["panel"], chip_mix))
            if r < 4.5:
                short.append(f"ink on {name} {r:.1f}")
    js = open(os.path.join(ui, "theme.js"), encoding="utf-8").read()
    results.append(("the Dim theme is defined, pinnable, and keeps text at WCAG's ratios",
                    bool(dim) and not short and 'value === "dim"' in js
                    and 'setAttribute("data-theme", "dim")' in js, "; ".join(short) or
                    f"{len(dim)} tokens"))
    # The Dark theme too, since the redesign brightened its surfaces (Ian,
    # 2026-09-29): each light-dark() token's dark value, and the chip's dark
    # mix from the page's own rule.
    dark = {k: b for k, _, b in re.findall(
        r"--([\w-]+):\s*light-dark\((#[0-9A-Fa-f]{6}),\s*(#[0-9A-Fa-f]{6})\)", css)}
    dmix = re.search(r"\.chip \{[^}]*light-dark\(color-mix\(in srgb, var\(--t\) \d+%, var\(--panel\)\),\s*"
                     r"color-mix\(in srgb, var\(--t\) (\d+)%", page)
    dark_mix = int(dmix.group(1)) / 100 if dmix else 0.34
    dshort = []
    for surface in ("panel", "ground"):
        for token, need in (("ink", 4.5), ("dim", 4.5), ("mass", 4.5), ("place-ink", 4.5),
                            ("act", 4.5), ("warn", 4.5), ("error", 4.5), ("faint", 3.0)):
            r = ratio(dark[token], dark[surface])
            if r < need:
                dshort.append(f"{token} on {surface} {r:.1f}")
    for name, colour in types.items():
        r = ratio(dark["ink"], mix(colour, dark["panel"], dark_mix))
        if r < 4.5:
            dshort.append(f"ink on {name} {r:.1f}")
    results.append(("the Dark theme keeps text at WCAG's ratios on its surfaces and chips",
                    bool(dark) and bool(dmix) and not dshort,
                    "; ".join(dshort) or f"chips mix {dark_mix:.0%}"))


def check_team_sheet(results):
    """The Trainers tab's team sheet (the redesign, 2026-09-29) is paper in
    every theme, and a cell tinted by a type keeps its ink at WCAG's 4.5:1:
    the mix is read from the page's own rule and the colours from theme.css.
    The trainer sprites come from res/trainers/classes, one folder per class,
    and the AI flags sit in a fixed grid."""
    import re
    ui = os.path.join(model.repo_root(), "tools", "oxide", "encounters", "ui")
    css = open(os.path.join(ui, "theme.css"), encoding="utf-8").read()
    page = open(os.path.join(ui, "index.html"), encoding="utf-8").read()
    tok = dict(re.findall(r"--(sheet[\w-]*):\s*(#[0-9A-Fa-f]{6})", css))
    types = dict(re.findall(r"--type-(\w+):\s*(#[0-9A-Fa-f]{6})", css))
    m = re.search(r"\.sheet \.t \{[^}]*color-mix\(in srgb, var\(--t\) (\d+)%, var\(--sheet\)\)", page)

    def lum(h):
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
        f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

    def ratio(a, b):
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    def mix(a, b, p):
        return "#" + "".join(f"{round(int(a[i:i + 2], 16) * p + int(b[i:i + 2], 16) * (1 - p)):02X}"
                             for i in (1, 3, 5))

    short = []
    if m and tok:
        p = int(m.group(1)) / 100
        for name, colour in types.items():
            r = ratio(tok["sheet-ink"], mix(colour, tok["sheet"], p))
            if r < 4.5:
                short.append(f"ink on {name} {r:.1f}")
        for fg, bg in (("sheet-ink", "sheet"), ("sheet-faint", "sheet"), ("sheet-ink", "sheet-item"),
                       ("sheet-ink", "sheet-sub"), ("sheet-head-ink", "sheet-head")):
            if ratio(tok[fg], tok[bg]) < 4.5:
                short.append(f"{fg} on {bg} {ratio(tok[fg], tok[bg]):.1f}")
    results.append(("the team sheet's type tints and its paper keep text at WCAG's 4.5:1",
                    bool(m) and bool(tok) and not short, "; ".join(short) or f"{len(tok)} tokens"))
    flags = open(os.path.join(ui, "aiflags.js"), encoding="utf-8").read()
    classes = os.path.join(model.repo_root(), "res", "trainers", "classes")
    results.append(("trainer sprites come from res/trainers/classes, and the AI flags are a fixed grid",
                    os.path.isfile(os.path.join(classes, "leader_roark", "front.png"))
                    and "/api/trainer-sprite/" in page and "const AI_GRID = [" in flags and 'src="aiflags.js"' in page
                    and 'class="aigrid"' in page, ""))


def check_faces_and_switch(results):
    """The redesign (Ian, 2026-09-29): the three faces ship in ui/fonts with
    their OFL licences and nothing loads from the network, and the header's
    theme switch is four buttons, Dark, Dim, Light and Auto, that theme.js
    wires and marks."""
    import re
    ui = os.path.join(model.repo_root(), "tools", "oxide", "encounters", "ui")
    css = open(os.path.join(ui, "theme.css"), encoding="utf-8").read()
    page = open(os.path.join(ui, "index.html"), encoding="utf-8").read()
    js = open(os.path.join(ui, "theme.js"), encoding="utf-8").read()
    urls = re.findall(r"url\((fonts/[^)]+)\)", css)
    missing = [u for u in urls if not os.path.exists(os.path.join(ui, u))]
    families = set(re.findall(r'font-family: "([^"]+)"', css))
    licences = [f for f in os.listdir(os.path.join(ui, "fonts")) if f.startswith("OFL-")]
    remote = re.findall(r"(?:href|src)=\"https?://|url\(https?://|@import", css + page)
    results.append(("the three faces ship in ui/fonts with their licences, and the page "
                    "loads no font or stylesheet from the network",
                    families == {"Atkinson Hyperlegible", "JetBrains Mono", "Silkscreen"}
                    and len(urls) == 7 and not missing and len(licences) == 3 and not remote,
                    f"{sorted(families)}, missing {missing}, remote {remote[:2]}"))
    results.append(("the header's theme switch is Dark, Dim, Light and Auto, wired and marked "
                    "by theme.js",
                    all(f'data-theme-set="{k}"' in page for k in ("dark", "dim", "light", "auto"))
                    and "function set(value)" in js and "function mark()" in js
                    and "[data-theme-set]" in js, ""))


def main():
    global BASE
    httpd = srv.Server(("127.0.0.1", 0), srv.Handler)
    BASE = f"http://127.0.0.1:{httpd.server_address[1]}"
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    results = []
    try:
        for check in (check_endpoints, check_display_names,
                      check_caught_is_global, check_lines_dupe_out, check_plan_endpoint,
                      check_water_tables, check_time_layers, check_time_layer_catch, check_rejections,
                      check_edit_is_local, check_no_colour_literals, check_dim_theme,
                      check_faces_and_switch, check_team_sheet, check_alpha, check_alpha_notes):
            check(results)
    finally:
        httpd.shutdown()
    width = max(len(l) for l, _, _ in results)
    failed = 0
    for label, ok, note in results:
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:{width}}  {note}")
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
