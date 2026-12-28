"""M8 D1 to D5: the dex data layer reads species, moves, sprites and the type
chart out of res/, says what changed from vanilla, indexes who learns what, and
feeds the vendored damage calculator Oxide's own numbers.

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_m8

Read-only. The point of the milestone is that the dex cannot drift from the
game, so these checks pin real values out of the tree rather than fixtures.
"""
import json
import os
import re
import sys
import tempfile

from . import dex
from . import model
from . import pokedex
from . import server


def check_species(results):
    root = model.repo_root()
    names = pokedex.species_list(root)
    # 493 natives plus the 159 Phase 4 added; SPECIES_NONE, EGG and BAD_EGG are
    # not species and are left out.
    results.append(("every species in the tree has a folder and a record",
                    len(names) == 653 and "SPECIES_NONE" not in names
                    and all(pokedex.load(root, n) for n in names[:40]),
                    f"{len(names)} species"))

    clefairy = pokedex.load(root, "SPECIES_CLEFAIRY")
    results.append(("a species reads its stats, its total and its name",
                    clefairy["bst"] == 323 and clefairy["stats"]["hp"] == 70
                    and clefairy["name"] == "Clefairy", f"bst {clefairy['bst']}"))

    gyarados = pokedex.load(root, "SPECIES_GYARADOS")
    results.append(("a dual type keeps its order, a single type is one type",
                    gyarados["types"] == ["WATER", "FLYING"]
                    and clefairy["types"] == ["FAIRY"],
                    f"{gyarados['types']}, {clefairy['types']}"))

    floette = pokedex.load(root, "SPECIES_FLOETTE")
    results.append(("the third ability slot is the hidden one, and NONE is not "
                    "an ability",
                    floette["hidden_ability"] == "SYMBIOSIS"
                    and floette["abilities"] == ["FLOWER_VEIL"]
                    and gyarados["abilities"] == ["INTIMIDATE"], ""))

    results.append(("evolutions carry their method and level",
                    pokedex.load(root, "SPECIES_LITTEN")["evolutions"]
                    == [{"method": "LEVEL", "level": 16, "item": None, "move": None,
                         "into": "SPECIES_TORRACAT", "partner": None, "form": False}], ""))
    # The result is the last species an entry names: Mantyke's party method
    # names Remoraid first, which the tool read as its evolution until
    # 2026-09-27, joining the two lines into one.
    mantyke = pokedex.load(root, "SPECIES_MANTYKE")["evolutions"]
    results.append(("an evolution that asks for a partner in the party evolves into its "
                    "result, with the partner named apart (Mantyke, Remoraid)",
                    {e["into"] for e in mantyke} == {"SPECIES_MANTINE"}
                    and any(e["partner"] == "SPECIES_REMORAID" for e in mantyke)
                    and dex.line_of(root, "SPECIES_REMORAID") != dex.line_of(root, "SPECIES_MANTYKE"),
                    str(mantyke)))
    # The page names the move an evolution asks for, and every way in: until
    # 2026-12-25 Tangrowth read "knowing a set move" and its level was left out.
    tangela = pokedex.load(root, "SPECIES_TANGELA")["evolutions"]
    results.append(("an evolution by a known move names it, beside the line's other way in",
                    sorted((e["level"] or 0, e["move"]) for e in tangela) == [(0, "ANCIENT_POWER"), (35, None)],
                    str(tangela)))
    # Feebas's Beauty of 170 is a condition, not a level; until 2026-09-27
    # every EVO_LEVEL number read as a level, and Milotic as reached at 170.
    feebas = pokedex.load(root, "SPECIES_FEEBAS")["evolutions"]
    from . import evolve
    results.append(("Feebas's Beauty condition is not a level: Milotic comes at 30, by its "
                    "level route",
                    all(e["level"] != 170 for e in feebas)
                    and evolve.evolutions(root, "SPECIES_FEEBAS") == [(30, "SPECIES_MILOTIC")]
                    and dex.final_by_level(root, "SPECIES_FEEBAS") == 30, str(feebas)))
    results.append(("the level-up learnset comes through",
                    pokedex.load(root, "SPECIES_LITTEN")["learnset"][0]
                    == [1, "MOVE_SCRATCH"], ""))


def check_delta(results):
    root = model.repo_root()
    # Clefairy is one of the twenty species Phase 4 element 1 retyped to Fairy,
    # and it lost Cute Charm in the same pass.
    d = pokedex.delta(root, "SPECIES_CLEFAIRY")
    results.append(("a retyped species reports the type it was and the type it is",
                    d and d["types"] == {"was": ["NORMAL"], "now": ["FAIRY"]},
                    str(d and d.get("types"))))
    results.append(("a species this project added reads as new, not as changed",
                    pokedex.delta(root, "SPECIES_SCORBUNNY") == {"new": True}, ""))
    # One of the seven natives that gained an evolution into a new species.
    d = pokedex.delta(root, "SPECIES_PRIMEAPE")
    results.append(("a native that gained an evolution reports it",
                    bool(d and d.get("evolutions")),
                    str((d or {}).get("evolutions"))))
    # Every native has a hidden ability since element 8 (357b3b855), which
    # vanilla has none of, so Ditto's numbers agree with vanilla and its delta
    # is that ability alone. The sample was Bulbasaur until the learnset
    # rewrite of 2026-10-06 changed its level-up list; Ditto learns only
    # Transform, which the rewrite leaves alone (Ian's approval, relayed by
    # the Overseer, to change the sample species only).
    unchanged = pokedex.delta(root, "SPECIES_DITTO")
    results.append(("a species whose numbers vanilla still agrees with reports only its "
                    "hidden ability",
                    unchanged == {"hidden_ability": "IMPOSTER"}, str(unchanged)))


def check_chart(results):
    root = model.repo_root()
    chart = pokedex.type_chart(root)
    types = {a for a, _ in chart} | {d for _, d in chart}
    results.append(("the chart is read out of the battle code, all eighteen types",
                    len(types) == 18 and "FAIRY" in types, f"{len(types)} types"))
    # Ghost and Dark hit Steel for neutral damage, as from Generation 6 on
    # (Ian, 2026-11-03, reversing his ruling of 2026-09-22 that Steel keep
    # its Generation 4 resistances to both), so this guards a decision.
    results.append(("Dark and Ghost hit Steel at neutral, as from Generation 6 on",
                    chart.get(("DARK", "STEEL"), 1.0) == 1.0
                    and chart.get(("GHOST", "STEEL"), 1.0) == 1.0,
                    f"dark {chart.get(('DARK', 'STEEL'))}, "
                    f"ghost {chart.get(('GHOST', 'STEEL'))}"))
    # Ice resists Water (Ian, 2026-11-03, the Ice proposal's first lever);
    # Flying and Ground still hit it as before.
    results.append(("Ice resists Water, and only Water among the new options",
                    chart.get(("WATER", "ICE")) == 0.5
                    and chart.get(("FLYING", "ICE"), 1.0) == 1.0
                    and chart.get(("GROUND", "ICE"), 1.0) == 1.0
                    and pokedex.effectiveness(chart, "WATER", ["WATER", "ICE"]) == 0.25,
                    f"water {chart.get(('WATER', 'ICE'))}"))
    results.append(("Fairy is complete: strong on three, weak to two, immune to "
                    "Dragon",
                    chart.get(("FAIRY", "DRAGON")) == 2.0
                    and chart.get(("FAIRY", "DARK")) == 2.0
                    and chart.get(("FAIRY", "FIGHTING")) == 2.0
                    and chart.get(("POISON", "FAIRY")) == 2.0
                    and chart.get(("STEEL", "FAIRY")) == 2.0
                    and chart.get(("DRAGON", "FAIRY")) == 0.0, ""))
    results.append(("effectiveness multiplies across both of a species' types",
                    pokedex.effectiveness(chart, "FIGHTING", ["STEEL", "FAIRY"]) == 1.0
                    and pokedex.effectiveness(chart, "GROUND", ["FIRE"]) == 2.0
                    and pokedex.effectiveness(chart, "ELECTRIC", ["GROUND"]) == 0.0,
                    ""))
    # The top bar's reference chart (Ian, 2026-12-25): the same table, whole,
    # in the order a chart is printed in, on the main page and on Live.
    table = server.type_table()
    ui = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")
    pages = [open(os.path.join(ui, f), encoding="utf-8").read() for f in ("index.html", "live.html")]
    results.append(("the top bar's type chart is the engine's table, and both pages carry its button",
                    table["types"] == list(server.TYPE_ORDER)
                    and sum(len(v) for v in table["chart"].values()) == len(chart)
                    and table["chart"]["FAIRY"].get("DRAGON") == 2.0
                    and table["chart"]["DRAGON"].get("FAIRY") == 0.0
                    and "STEEL" not in table["chart"]["GHOST"]
                    and os.path.exists(os.path.join(ui, "typechart.js"))
                    and all('src="typechart.js"' in p and 'id="typesbtn"' in p for p in pages),
                    f"{table['types']}"))
    # The top bar also links the trainer AI lookup, which the server serves
    # as the page ai_lookup.py writes (Ian asked where it was, 2026-12-25).
    body, kind = server.AI_LOOKUP.file("index.html")
    data, _ = server.AI_LOOKUP.file("data.json")
    results.append(("the top bar links the trainer AI lookup, served as its own tool writes it",
                    'id="goai" href="/ai/"' in pages[0]
                    and kind.startswith("text/html") and b"trainer AI" in (body or b"")
                    and data and json.loads(data)
                    and server.AI_LOOKUP.file("other")[0] is None,
                    f"{kind}: {str(body)[:200] if body is None else len(body)}"))


def check_moves_and_sprites(results):
    root = model.repo_root()
    moves = pokedex.moves(root)
    # Counted from the tree rather than written down: the branch that wrote
    # this check predates element 4's move import, which took 468 to 923.
    # A move is a folder with a data.json; `.shared` holds scripts, not a move.
    folders = [f for f in os.listdir(os.path.join(root, "res", "moves"))
               if os.path.isfile(os.path.join(root, "res", "moves", f, "data.json"))]
    results.append(("every move folder reads, and meson.build is not a move",
                    len(moves) == len(folders) and "MOVE_MESON.BUILD" not in moves,
                    f"{len(moves)} moves of {len(folders)} folders"))
    flamethrower = moves["MOVE_FLAMETHROWER"]
    results.append(("a move carries what a damage formula needs",
                    flamethrower["type"] == "FIRE" and flamethrower["power"] == 90
                    and flamethrower["class"] == "SPECIAL"
                    and flamethrower["accuracy"] == 100
                    and flamethrower["priority"] == 0, ""))
    sprites = pokedex.sprites(root, "SPECIES_CLEFAIRY")
    results.append(("a species finds its sprites and its icon",
                    "icon" in sprites and "male_front" in sprites
                    and sprites["icon"].startswith("res/pokemon/clefairy/"), ""))


def check_captures(results):
    caught = pokedex.captures()
    results.append(("the cross-link finds every species the tables actually hold",
                    len(caught) > 200 and "SPECIES_LITTEN" in caught,
                    f"{len(caught)} species"))
    litten = caught["SPECIES_LITTEN"][0]
    results.append(("an appearance names the area, its location, its split, its "
                    "share and its levels",
                    litten["area"] == "encounters_route_204_north"
                    and litten["location"] == "Route 204"
                    and litten["split"] == "Gardenia"
                    and abs(litten["share"] - 0.20) < 1e-9
                    and litten["level_min"] == 9, str(litten)))
    rods = [r for rows in caught.values() for r in rows if r["kind"] != "land"]
    results.append(("water tables are cross-linked too, with their level ranges",
                    rods and all(r["level_min"] is not None for r in rods),
                    f"{len(rods)} water appearances"))

    # D3 draws a party icon beside every slot, and the page finds it by
    # lowercasing the species constant rather than asking. That holds for all
    # 653 species today (Meloetta, 2026-09-27); this is what notices if a table ever names one it does
    # not hold for, which would be a broken image in the middle of a table.
    root = model.repo_root()
    iconless = [s for s in caught
                if "icon" not in pokedex.sprites(root, s)]
    results.append(("every species a table holds has an icon to draw beside it",
                    not iconless, f"no icon: {iconless[:4]}"))


def check_endpoints(results):
    out = server.dex_list()
    results.append(("the list endpoint returns one row per species, with the "
                    "vanilla comparison folded in",
                    out["count"] == 653
                    and any(r["new"] for r in out["rows"])
                    and any(r["changed"] for r in out["rows"]), f"{out['count']} rows"))
    detail = server.dex_detail("SPECIES_LITTEN")
    results.append(("the detail endpoint carries the record, the delta, the "
                    "sprites, the captures and the matchups",
                    detail["name"] == "Litten" and detail["delta"] == {"new": True}
                    and detail["sprites"] and detail["captures"]
                    and detail["matchups"]["WATER"] == 2.0, ""))
    results.append(("an unknown species is an error rather than a crash",
                    "error" in server.dex_detail("SPECIES_NOT_A_POKEMON"), ""))
    # Ian, 2026-10-13: the list is searchable by ability, the hidden one
    # included, and a species lists the moves only an earlier stage learns.
    drought = sorted(r["name"] for r in out["rows"] if "DROUGHT" in r["abilities"])
    results.append(("each list row carries its abilities, the hidden one included",
                    # Groudon's Drought is a regular slot; Torkoal's, Vulpix's and
                    # Ninetales's are hidden. Not the whole list, which grows
                    # with each team that takes Drought (Solrock, 2026-10-13).
                    {"Groudon", "Torkoal", "Vulpix", "Ninetales"} <= set(drought),
                    f"Drought: {drought}"))
    rose = server.dex_detail("SPECIES_ROSERADE")
    own = ({m["move"] for m in rose["learnset"]} | {m["move"] for m in rose["machine_moves"]}
           | {m["move"] for m in rose["tutor_moves"]})
    pre = rose["prevo_moves"]
    results.append(("a stone evolution lists its earlier stages' level-up moves that none of "
                    "its own lists hold, each with its stage and level",
                    pre and all(m["stage"] in ("Roselia", "Budew") and m["move"] not in own
                                and isinstance(m["level"], int) for m in pre)
                    and len({m["move"] for m in pre}) == len(pre)
                    and any(m["label"] == "Toxic Spikes" and m["stage"] == "Roselia" for m in pre),
                    f"{len(pre)} moves"))
    results.append(("a species with no earlier stage lists none",
                    server.dex_detail("SPECIES_BUDEW")["prevo_moves"] == []
                    and server.dex_detail("SPECIES_TORKOAL")["prevo_moves"] == [], ""))
    # Ian, 2026-10-15: an evolved species' egg tab holds its earlier stages'
    # egg moves, since a trainer's team may carry them, each credited to its stage.
    raptor = server.dex_detail("SPECIES_STARAPTOR")["egg_moves"]
    starly = server.dex_detail("SPECIES_STARLY")["egg_moves"]
    results.append(("an evolved species lists its first stage's egg moves, credited to that stage",
                    bool(raptor) and [m["move"] for m in raptor] == [m["move"] for m in starly]
                    and all(m.get("stage") == "Starly" for m in raptor)
                    and not any(m.get("stage") for m in starly), f"{len(raptor)} moves"))
    snorlax = server.dex_detail("SPECIES_SNORLAX")["egg_moves"]
    results.append(("a stage with its own egg list keeps it first and adds only the earlier "
                    "stage's moves it lacks",
                    snorlax and not snorlax[0].get("stage")
                    and len({m["move"] for m in snorlax}) == len(snorlax)
                    and all(m.get("stage") in (None, "Munchlax") for m in snorlax), f"{len(snorlax)} moves"))


def check_canon(results):
    """The second baseline: what a species really is, in its own generation.

    `main` answers that for the 493 natives and nothing for the 159 ported
    ones, which is why the dex read "new" and stopped. The canonical table
    covers all of them, and it has to be the upstream one: the vendored
    calculator ships whatever data it was last built with, which is a romhack's.
    """
    from . import canon
    root = model.repo_root()
    names = pokedex.species_list(root)
    results.append(("every species in the tree lands on a canonical name, which "
                    "is also the map the calculator will need",
                    not canon.unmatched(names),
                    f"unmatched {canon.unmatched(names)[:4]}"))
    results.append(("the awkward spellings are the ones the calculator uses",
                    canon.showdown_name("SPECIES_ALOLAN_NINETALES") == "Ninetales-Alola"
                    and canon.showdown_name("SPECIES_GYARADOS_M") == "Gyarados-Mega"
                    and canon.showdown_name("SPECIES_FARFETCHD") == "Farfetch’d"
                    and canon.showdown_name("SPECIES_JANGMO_O") == "Jangmo-o"
                    and canon.showdown_name("SPECIES_MR_MIME") == "Mr. Mime"
                    and canon.showdown_name("SPECIES_PORYGON_Z") == "Porygon-Z", ""))

    # The table that proved untrustworthy had Lopunny as Normal/Fighting, Arbok
    # as Dark/Poison and Lapras as Dragon/Water. If canon.json is ever
    # regenerated from the wrong species.js, this is what says so.
    table = canon.table()
    results.append(("the canonical table is canonical, not some romhack's",
                    table["Lopunny"]["types"] == ["Normal"]
                    and table["Arbok"]["types"] == ["Poison"]
                    and table["Lapras"]["types"] == ["Water", "Ice"]
                    and sum(table["Annihilape"]["stats"].values()) == 535,
                    f"lopunny {table['Lopunny']['types']}"))

    scorbunny = pokedex.load(root, "SPECIES_SCORBUNNY")
    results.append(("a ported species compares against its real self rather "
                    "than reading as new and stopping",
                    pokedex.delta(root, "SPECIES_SCORBUNNY") == {"new": True}
                    and canon.delta("SPECIES_SCORBUNNY", scorbunny) is not None
                    and not canon.delta("SPECIES_SCORBUNNY", scorbunny).get("stats"),
                    ""))
    # Ian's own buffs should read as buffs: the base ROM lifts a lot of weak
    # natives, and Alolan Ninetales came in 50 points above the real one.
    ninetales = pokedex.load(root, "SPECIES_ALOLAN_NINETALES")
    results.append(("a species this project moved reports how far it moved",
                    canon.delta("SPECIES_ALOLAN_NINETALES", ninetales)["bst"] == 50
                    and canon.delta("SPECIES_SLUGMA",
                                    pokedex.load(root, "SPECIES_SLUGMA"))["bst"] == 140,
                    ""))
    results.append(("the alternate-form records get a name rather than dashes",
                    ninetales["name"] == "Alolan Ninetales"
                    and pokedex.load(root, "SPECIES_LOPUNNY_M")["name"] == "Lopunny M",
                    ""))
    # A mega shares its base's line but is not a stage of it, and it is entered
    # twice, once for the day method and once for the night one.
    lopunny = server.dex_detail("SPECIES_LOPUNNY")
    results.append(("a mega is a forme, listed once, not two extra stages",
                    [m["label"] for m in lopunny["line"]] == ["Buneary", "Lopunny"]
                    and len(lopunny["formes"]) == 1
                    and not lopunny["evolutions"], ""))
    results.append(("a stage that merely looks like a form suffix is still a stage",
                    [m["label"] for m in server.dex_detail("SPECIES_PORYGON")["line"]]
                    == ["Porygon", "Porygon2", "Porygon-Z"], ""))


def check_weather_flag(results):
    """Build plan item 20: a weather ability in a regular slot is flagged in
    the dex and wherever a table or scripted source offers the species. The
    hidden slot is the Ability Patch's, so it is not flagged."""
    root = model.repo_root()
    rows = {r["species"]: r for r in server.dex_list()["rows"]}
    flagged = sorted(s for s, r in rows.items() if r["weather"])
    page = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "index.html"),
                encoding="utf-8").read()
    # Since Ian's ruling of 2026-09-29 moved the last obtainable lines' weather
    # to their hidden slots (Hippopotas, Snover, Psyduck, Larvitar's), only
    # legendaries the player never gets carry it in a regular slot.
    results.append(("a weather ability in a regular slot is flagged, a hidden one is not",
                    rows["SPECIES_GROUDON"]["weather"] == ["DROUGHT"]
                    and server.dex_detail("SPECIES_KYOGRE")["weather"] == ["DRIZZLE"]
                    and rows["SPECIES_HIPPOPOTAS"]["weather"] == []
                    and pokedex.load(root, "SPECIES_HIPPOPOTAS")["hidden_ability"] == "SAND_STREAM"
                    and rows["SPECIES_ALOLAN_NINETALES"]["weather"] == []
                    and pokedex.load(root, "SPECIES_ALOLAN_NINETALES")["hidden_ability"]
                    == "SNOW_WARNING"
                    and not rows["SPECIES_BULBASAUR"]["weather"],
                    f"{len(flagged)} species: {', '.join(flagged)}"))
    results.append(("the page shows the flag in the dex and on every source's species",
                    page.count("${weatherTag(") == 4 and 'data-f="weather"' in page,
                    ""))


def check_page(results):
    """D2's gate: every line the pick-list carries opens, and carries what the
    page draws. A species that half renders is worse than one that fails."""
    from . import dex
    root = model.repo_root()
    needed = ("name", "types", "stats", "bst", "abilities", "evolutions",
              "learnset", "sprites", "captures", "matchups", "line", "delta")
    # The two `cut` rows, Toxel and Toxtricity, are on the sheet and deliberately
    # not in the tree: their evolution depends on nature, which Generation 4 has
    # no method for. Everything else must be there.
    rows = [r for r in dex.pick_list(root) if r.get("status") != "cut"]
    constants = []
    for row in rows:
        try:
            constants.append(dex.constant_of(root, row["name"]))
        except Exception:
            constants.append(None)
    known = [c for c in constants if c]
    results.append(("every pick-list row but the two cut ones resolves to a "
                    "species in the tree",
                    len(known) == len(rows), f"{len(known)} of {len(rows)}"))

    broken, iconless = [], []
    for species in known:
        detail = server.dex_detail(species)
        if "error" in detail or any(k not in detail for k in needed):
            broken.append(species)
            continue
        if "icon" not in detail["sprites"]:
            iconless.append(species)
    results.append(("every one of them opens with everything the page draws",
                    not broken, f"broken {broken[:4]}"))
    results.append(("every one of them has a party icon to draw in the list",
                    not iconless, f"no icon: {iconless[:4]}"))

    # The list view draws an icon per row, so a row without a folder is a hole.
    rows = server.dex_list()["rows"]
    results.append(("every list row carries the folder its icon comes from",
                    all(r.get("folder") and r.get("name") and r.get("types")
                        for r in rows), ""))

    litten = server.dex_detail("SPECIES_LITTEN")
    members = {m["species"]: m for m in litten["line"]}
    # Fletchling's line, since Litten keeps only its Route 204 home now and
    # Torracat is met nowhere (the scarcity pass, 2026-09-26).
    fletch = {m["species"]: m for m in server.dex_detail("SPECIES_FLETCHLING")["line"]}
    results.append(("the line view answers where the other stages are met, which "
                    "is what the per-species index cannot",
                    "SPECIES_FLETCHINDER" in fletch
                    and fletch["SPECIES_FLETCHINDER"]["appearances"] > 0
                    and fletch["SPECIES_FLETCHINDER"]["folder"] == "fletchinder"
                    and "SPECIES_TORRACAT" in members, ""))
    results.append(("a learnset row carries the move's own numbers, not just its "
                    "name",
                    litten["learnset"][1]["type"] == "FIRE"
                    and litten["learnset"][1]["power"] == 40, ""))

    # Two views in one page means two of everything, and the first thing that
    # went wrong was an id used twice: both lists had `id="sortbar"`, the
    # tables view wires its buttons with the unscoped `#sortbar button`, and it
    # ran last, so the dex's four filters silently sorted the hidden tables
    # list instead. An id is unique or it is a class.
    page_path = os.path.join(root, "tools", "oxide", "encounters", "ui", "index.html")
    page = open(page_path, encoding="utf-8").read()
    ids = re.findall(r'id="([\w-]+)"', page)
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    results.append(("no id is used twice, now that one page holds two views",
                    not dupes, f"duplicated: {dupes}"))
    script = page[page.index("<script>"):]
    used = set(re.findall(r'\$\("#([\w-]+)"\)', script))
    results.append(("every id the script reaches for exists in the markup",
                    not (used - set(ids)), f"missing: {sorted(used - set(ids))}"))
    # Each view's controls are selected through its own section, so neither can
    # reach into the other even if a class is shared.
    results.append(("each list's buttons are wired through its own section",
                    '"#list .sortbar button"' in script
                    and '"#dexlist .sortbar button"' in script, ""))

    # The page has two views and shows one by toggling `hidden` on a <main>.
    # That attribute carries its own display:none, but any author display rule
    # outranks it, and main is display:grid here: the first cut drew both views
    # stacked. The rule that settles it is easy to lose in a refactor and no
    # endpoint test can see it, so it is pinned here.
    page = open(os.path.join(root, "tools", "oxide", "encounters", "ui",
                             "index.html"), encoding="utf-8").read()
    style = page[page.index("<style>"):page.index("</style>")]
    hides = [line for line in style.splitlines()
             if "[hidden]" in line and "display" in line and "none" in line]
    # One toggle per view, so every view the header offers can be hidden.
    # The count of views is not pinned: it failed the gate each time a tab
    # was added, though a new tab with its toggle is exactly right (Ian,
    # 2026-10-13).
    views = len(re.findall(r'<button data-view="', page))
    toggled = page.count(".hidden = view !==")
    results.append(("a hidden view is actually hidden, which `hidden` alone does "
                    "not manage against a styled display",
                    bool(hides) and views >= 1 and toggled == views,
                    f"{hides}, {toggled} toggles for {views} views"))

    # Ian's notes after D4: a species in a table opens its dex page, and Back
    # retraces the path. Both live only in the page, so the wiring is pinned:
    # the slot, water and "meets" icons link, the tables view catches their
    # click on the way down (before a water panel's own click can switch the
    # table), and every place is a history entry the popstate handler restores.
    results.append(("a species in the tables view opens the dex, and Back "
                    "retraces the path",
                    "icon(held, true)" in script and "icon(sl.species, true)" in script
                    and "icon(m.species, true)" in script
                    and '$("#mid").addEventListener("click"' in script
                    and "}, true);" in script
                    and 'id="back"' in page and "history.pushState" in script
                    and 'addEventListener("popstate"' in script, ""))

    # The sprites carry no alpha, so the server marks palette entry 0 clear.
    raw = open(os.path.join(root, "res", "pokemon", "clefairy",
                            "male_front.png"), "rb").read()
    once = server._transparent_background(raw)
    results.append(("a served sprite gets its transparent entry, and only once",
                    b"tRNS" not in raw and b"tRNS" in once
                    and server._transparent_background(once) == once, ""))


def check_qa_findings(results):
    """The QA pass of 2026-09-22 (docs/oxide/archive/qa-review-2026-09-22-encounter-m8.md)."""
    root = model.repo_root()
    names = lambda d: [m["label"] for m in d["line"]]
    # Finding 1: Nidoran's male constant ends in _M, which is not a mega.
    nido = server.dex_detail("SPECIES_NIDORAN_M")
    results.append(("Nidoran\u2642 is a species in its own line, not a mega",
                    nido["mega_of"] is None
                    and names(nido) == ["Nidoran\u2642", "Nidorino", "Nidoking"]
                    and server.dex_detail("SPECIES_GYARADOS_M")["mega_of"]
                    == "SPECIES_GYARADOS", ""))
    # Finding 2: a line reads from its first stage, not alphabetically.
    eevee = server.dex_detail("SPECIES_EEVEE")
    results.append(("a line is in stage order, and a branch is siblings at one stage",
                    names(server.dex_detail("SPECIES_LITTEN"))
                    == ["Litten", "Torracat", "Incineroar"]
                    and names(server.dex_detail("SPECIES_GYARADOS"))
                    == ["Magikarp", "Gyarados"]
                    and eevee["line"][0]["label"] == "Eevee"
                    and eevee["line"][0]["stage"] == 0
                    and len(eevee["line"]) > 2
                    and all(m["stage"] == 1 for m in eevee["line"][1:]),
                    f"Eevee's branch: {len(eevee['line']) - 1}"))
    # Finding 4: a species file touched while the server runs is read again.
    path = os.path.join(root, "res", "pokemon", "litten", "data.json")
    st = os.stat(path)
    pokedex.load(root, "SPECIES_LITTEN")
    before = pokedex._load.cache_info().misses
    try:
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
        pokedex.load(root, "SPECIES_LITTEN")
        reread = pokedex._load.cache_info().misses == before + 1
    finally:
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    results.append(("a species file changed while the server runs is read again",
                    reread, ""))


def check_moves_view(results):
    """D4: the move list, the move page and the reverse index."""
    root = model.repo_root()
    moves = pokedex.moves(root)
    results.append(("a move's id is its place in the enum, which is positional",
                    moves["MOVE_POUND"]["id"] == 1
                    and moves["MOVE_HONE_CLAWS"]["id"] == 471
                    and all(m["id"] is not None for m in moves.values()), ""))

    # Which effects are placeholders changes as element 4 writes scripts, so
    # nothing here pins a count: only what a placeholder can and cannot be.
    stubs = pokedex.stub_effects(root)
    ids = pokedex._effect_ids(root)
    results.append(("only an effect from the donor's range can be a placeholder, "
                    "and Platinum's own plain hit and Splash never are",
                    all(ids[e] >= pokedex.FIRST_DONOR_EFFECT for e in stubs)
                    and "HIT" not in stubs and "DO_NOTHING" not in stubs,
                    f"{len(stubs)} placeholder effects"))
    results.append(("a move is flagged exactly when its effect is a placeholder",
                    all(m["stub"] == (m["effect"] in stubs) for m in moves.values())
                    and not moves["MOVE_FLAMETHROWER"]["stub"]
                    and not moves["MOVE_FROST_BREATH"]["stub"],
                    f"{sum(m['stub'] for m in moves.values())} moves"))
    # Mighty Cleave's plain-hit script is right: Protect lets it through
    # because its record lacks the CAN_PROTECT flag (Ian, 2026-10-21).
    results.append(("Mighty Cleave is no placeholder, and its record lacks the Protect flag",
                    not moves["MOVE_MIGHTY_CLEAVE"]["stub"]
                    and "IGNORE_PROTECT" not in stubs
                    and "CAN_PROTECT" not in moves["MOVE_MIGHTY_CLEAVE"]["flags"],
                    f"stub {moves['MOVE_MIGHTY_CLEAVE']['stub']}"))

    vanilla = pokedex.vanilla_moves(root)
    d = lambda mv: pokedex.move_delta(moves[mv], vanilla.get(mv))
    results.append(("the vanilla baseline is every move main has, read in one go",
                    len(vanilla) == 468 and "MOVE_MOONBLAST" not in vanilla,
                    f"{len(vanilla)} moves"))
    # Charm is element 1's Fairy retype, with its PP cut to 3 by the Kaizo
    # move data (Ian, 2026-09-27); Tackle and Attack Order are the base ROM's
    # own edits, and Flamethrower is one of the 95 natives given the King's
    # Rock flag.
    results.append(("a move reports what changed from vanilla, field by field",
                    d("MOVE_CHARM") == {"type": {"was": "NORMAL", "now": "FAIRY"},
                                        "pp": {"was": 20, "now": 3}}
                    and d("MOVE_TACKLE") == {"power": {"was": 35, "now": 40},
                                             "accuracy": {"was": 95, "now": 100}}
                    and d("MOVE_ATTACK_ORDER")["effect"]["now"] == "POISON_HIT"
                    and d("MOVE_FLAMETHROWER")
                    == {"power": {"was": 95, "now": 90},
                        "flags": {"gained": ["TRIGGERS_KINGS_ROCK"], "lost": []}}
                    and d("MOVE_POUND") is None
                    and d("MOVE_MOONBLAST") == {"new": True}, ""))

    machines = pokedex.machines(root)
    # Vanilla's 92 TMs and 8 HMs, and the TMs past TM92 that the TM pass
    # adds (NUM_EXTRA_TMS in items.h, 2 on 2026-10-06), so the count follows
    # the list rather than a number written here.
    with open(os.path.join(root, "include", "constants", "items.h"), encoding="utf-8") as f:
        extra = int(re.search(r"#define NUM_EXTRA_TMS\s+(\d+)", f.read()).group(1))
    results.append(("every TM and HM names the move it teaches",
                    len(machines) == 100 + extra and machines["TM02"] == "MOVE_DRAGON_CLAW"
                    and machines["HM03"] == "MOVE_SURF", f"{len(machines)} machines, {extra} past TM92"))
    learnt = pokedex.learners(root)
    surf = {(r["species"], r["how"], r["machine"]) for r in learnt["MOVE_SURF"]}
    results.append(("the reverse index covers level-up, machines, tutors and eggs",
                    ("SPECIES_SQUIRTLE", "machine", "HM03") in surf
                    and {"species": "SPECIES_LITTEN", "how": "level", "level": 1,
                         "machine": None} in learnt["MOVE_SCRATCH"]
                    and any(r["how"] == "tutor" for r in learnt["MOVE_MUD_SLAP"])
                    and any(r["species"] == "SPECIES_GIBLE" and r["how"] == "egg"
                            for r in learnt["MOVE_OUTRAGE"]), ""))

    rows = server.move_list()["rows"]
    results.append(("the list is every move but NONE, with the comparison and the "
                    "learner count folded in",
                    len(rows) == len(moves) - 1
                    and [r["id"] for r in rows] == sorted(r["id"] for r in rows)
                    and any(r["new"] for r in rows) and any(r["changed"] for r in rows)
                    and next(r for r in rows if r["move"] == "MOVE_SURF")["learners"]
                    == len({s for s, _, _ in surf}), f"{len(rows)} rows"))

    detail = server.move_detail("surf")
    order = [pokedex.LEARN_KINDS.index(l["how"]) for l in detail["learners"]]
    wild = [l for l in detail["learners"] if l["first_split"]]
    results.append(("the move page names its machine and sorts who learns it by "
                    "how, then level",
                    detail["machine"] == "HM03" and order == sorted(order)
                    and wild and all(l["label"] and l["folder"] for l in wild), ""))
    scratch = [l["level"] for l in server.move_detail("MOVE_SCRATCH")["learners"]]
    results.append(("level-up learners come in level order",
                    scratch == sorted(scratch), ""))
    results.append(("an unknown move is an error rather than a crash",
                    "error" in server.move_detail("MOVE_NOT_A_MOVE"), ""))

    # Every move opens with what its page draws. Sampled, because each page
    # walks every species' learnset; one in twenty-five covers every range.
    needed = ("name", "type", "class", "id", "effect", "effect_id", "stub",
              "delta", "learners", "flags", "description")
    sample = [r["move"] for r in rows[::25]] + ["MOVE_HONE_CLAWS", "MOVE_CHARM"]
    broken = [mv for mv in sample
              if any(k not in server.move_detail(mv) for k in needed)]
    results.append(("a sample of moves across the whole range opens with "
                    "everything the page draws", not broken,
                    f"{len(sample)} opened, broken {broken[:4]}"))

    gible = server.dex_detail("SPECIES_GIBLE")
    garchomp = server.dex_detail("SPECIES_GARCHOMP")
    # Each carries its numbers too, for the moves rail's tabs (the redesign,
    # 2026-09-29).
    claw = garchomp["machine_moves"][0]
    results.append(("the species page lists its machine, tutor and egg moves, "
                    "each naming the move it opens, with its power and accuracy",
                    {k: claw.get(k) for k in ("machine", "move", "type", "label")} == {
                        "machine": "TM02", "move": "MOVE_DRAGON_CLAW",
                        "type": "DRAGON", "label": "Dragon Claw"}
                    and claw.get("power") and claw.get("accuracy")
                    and garchomp["tutor_moves"]
                    and all("power" in m for m in garchomp["tutor_moves"])
                    and any(m["move"] == "MOVE_OUTRAGE" for m in gible["egg_moves"]),
                    str(claw)))
    # Nine moves have a tutor (Ian, 2026-12-24). The tutor list says which of a
    # species' moves those are and where, and puts them first; the rest stays
    # listed, as the trainers' palette. A move's own page says the same.
    taught = pokedex.tutors(root)
    placed = [m for m in garchomp["tutor_moves"] if m["place"]]
    results.append(("the tutor list names the tutor's place for the moves a tutor teaches, "
                    "and keeps the rest as trainers only",
                    len(taught) == 9 and set(taught.values()) == {"Route 212", "Snowpoint City",
                                                                  "Survival Area"}
                    and placed and garchomp["tutor_moves"][:len(placed)] == placed
                    and all(taught.get(m["move"]) == m["place"] for m in garchomp["tutor_moves"])
                    and any(not m["place"] for m in garchomp["tutor_moves"])
                    and server.move_detail("MOVE_ICY_WIND")["tutor_place"] == "Route 212"
                    and server.move_detail("MOVE_MUD_SLAP")["tutor_place"] is None,
                    f"{taught}; {[(m['move'], m['place']) for m in garchomp['tutor_moves']]}"))


def check_calculator(results):
    """D5: the calculator's data comes from res/, carries this fork's chart,
    names everything the calculator can model, and loads nothing remote."""
    from . import calc_export
    root = model.repo_root()
    blob = calc_export.build()
    poks = blob["poks"]
    garchomp = poks.get("Garchomp", {})
    results.append(("every species is exported under the calculator's name, with "
                    "Oxide's numbers",
                    len(poks) == len(pokedex.species_list(root)) + len(calc_export.form_folders())
                    and garchomp.get("bs") == {"hp": 108, "at": 130, "df": 95,
                                               "sa": 85, "sd": 85, "sp": 102}
                    and poks["Clefairy"]["types"] == ["Fairy"]
                    and poks["Ninetales-Alola"]["types"] == ["Ice", "Fairy"]
                    # Gible's one regular ability and its hidden one: Rough Skin,
                    # with Sand Veil hidden since the buff review (Ian, 2026-09-29)
                    and poks["Gible"]["abilities"].get("0") == "Rough Skin"
                    and poks["Gible"]["abilities"].get("H") == "Sand Veil",
                    f"{len(poks)} species"))
    moves = blob["moves"]
    results.append(("moves carry Oxide's type, category and power, and a coded "
                    "power is left to the calculator",
                    moves["Charm"]["type"] == "Fairy"
                    and moves["Attack Order"]["basePower"] == 120
                    and moves["Dragon Breath"]["type"] == "Dragon"
                    and "basePower" not in moves["Grass Knot"], f"{len(moves)} moves"))
    # The engine's effect decides whether a move always lands a critical hit
    # (effect scripts 282 and 366): every other move is marked as not, so the
    # calculator's own Zippy Zap, Let's Go's always critical move, is the
    # plain hit of Oxide's effect script 316, and the page's loader takes
    # the mark from the blob (Ian approved the fix on 2026-10-20; until then
    # only the fight simulator's copy of the blob had it).
    init_js = open(os.path.join(root, "tools", "oxide", "encounters", "calc", "js", "initialize.js"),
                   encoding="utf-8").read()
    params = re.search(r"var optional_move_params = \[([^\]]*)\]", init_js)
    always = [n for n in ("Frost Breath", "Storm Throw", "Wicked Blow", "Flower Trick", "Surging Strikes")
              if n in moves]
    results.append(("Zippy Zap is no always critical move in the export, as Oxide's engine has it, "
                    "and the page's loader takes the mark",
                    moves.get("Zippy Zap", {}).get("willCrit") is False
                    and len(always) == 5 and not any("willCrit" in moves[n] for n in always)
                    and bool(params) and '"willCrit"' in params.group(1)
                    and "Object.assign(targetMove, source)" in init_js,
                    f"Zippy Zap {moves.get('Zippy Zap')}; always critical {always}"))
    # The D4 and D5 QA (2026-09-22), finding 5: each Z-move is a physical and
    # a special twin in Oxide and one entry in the calculator, and the special
    # used to replace the physical. Every move now has an entry of its own.
    named = sum(1 for m in pokedex.moves(root).values()
                if m["move"] != "MOVE_NONE" and m["name"] not in ("-", ""))
    results.append(("every move has its own entry, a Z-move's special twin under "
                    "a name of its own",
                    len(moves) == named
                    and moves["Breakneck Blitz"]["category"] == "Physical"
                    and moves["Breakneck Blitz (Special)"]["category"] == "Special"
                    and moves["Breakneck Blitz (Special)"]["basePower"] == 0,
                    f"{len(moves)} of {named}"))

    # The exported chart is the engine's: the later games' since 2026-11-03,
    # Ghost and Dark neutral on Steel (Ian), and Fairy complete.
    chart = blob["type_chart"]
    results.append(("the exported chart is this fork's, read from the engine",
                    chart["Dark"]["Steel"] == 1.0 and chart["Ghost"]["Steel"] == 1.0
                    and chart["Dragon"]["Fairy"] == 0.0
                    and chart["Fairy"]["Dragon"] == 2.0
                    and chart["Fighting"]["Fairy"] == 0.5
                    and chart["Water"]["Ice"] == 0.5, ""))

    report = calc_export.report()
    known = calc_export.calc_names()["moves"]
    results.append(("every ability and move lands on a name the calculator has "
                    "logic for, and every hand-listed alias exists there",
                    not report["unknown_abilities"] and not report["unknown_moves"]
                    and all(calc_export.clean(t) in known
                            for t in calc_export.ALIASES.values()),
                    f"unknown: {report['unknown_abilities'][:3]} {report['unknown_moves'][:3]}"))
    # The named example has to be a move element 4 has not done. Grassy Terrain
    # stays a stub until terrain is ported, which waits on Ian; Acrobatics was
    # the example until element 4 finished it.
    stubbed = {m["name"] for m in pokedex.moves(root).values() if m["stub"]}
    results.append(("the report names the moves modelled with an effect Oxide's "
                    "script does not have yet",
                    set(report["placeholder_effects"]) <= stubbed
                    and "Grassy Terrain" in report["placeholder_effects"],
                    f"{len(report['placeholder_effects'])} moves"))

    # A species edited while the server runs is in the next export. The file
    # is put back exactly as it was whatever happens.
    path = os.path.join(root, "res", "pokemon", "gible", "data.json")
    with open(path, encoding="utf-8") as f:
        original = f.read()
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(original.replace('"attack": 70,', '"attack": 71,', 1))
        edited = calc_export.build()["poks"]["Gible"]["bs"]["at"]
    finally:
        with open(path, "w", encoding="utf-8") as f:
            f.write(original)
    results.append(("an edited species regenerates in the export without a restart",
                    edited == 71
                    and calc_export.build()["poks"]["Gible"]["bs"]["at"] == 70,
                    f"edited attack read {edited}"))

    # Offline: nothing the calculator's page loads may leave the machine. A
    # link a person could click is allowed; a script, stylesheet or image
    # source is not.
    calc_dir = os.path.join(root, "tools", "oxide", "encounters", "calc")
    page = open(os.path.join(calc_dir, "index.html"), encoding="utf-8").read()
    loads = re.findall(r'<(?:script|link|img|iframe)\b[^>]*?(?:src|href)=["\']\s*([^"\']+)', page)
    remote = [u for u in loads if re.match(r"\s*(https?:)?//", u)]
    init = open(os.path.join(calc_dir, "js", "initialize.js"), encoding="utf-8").read()
    results.append(("the calculator's page loads nothing from the network, and its "
                    "data comes from this server",
                    loads and not remote and "api.npoint.io" not in init
                    and "const npoint = `/api/calc-data`" in init
                    and "googletagmanager" not in page,
                    f"{len(loads)} loads, remote {remote[:3]}"))

    svg = server.calc_sprite("front", "garchomp.gif") or b""
    results.append(("the calculator's sprites are Oxide's own, first frame only",
                    svg.startswith(b"<svg") and b'viewBox="0 0 80 80"' in svg
                    and server.calc_sprite("pokesprite", "ninetales-alola.png")
                    and server.calc_sprite("front", "notapokemon.gif") is None, ""))

    # The picker: Oxide's species and the forms picked by hand, not every
    # species Showdown knows. Forms with a record carry Oxide's numbers
    # (Rotom's appliances are Electric/Fire here, Deoxys-Attack has Magic
    # Guard). Arceus has a form for every Plate, Fairy among them since
    # element 7 gave the game its Pixie Plate (Ian approved the form on
    # 2026-10-20; until then there was no Arceus-Fairy).
    from . import canon
    picker = set(blob["picker"])
    forms = calc_export.form_folders()
    results.append(("the species picker offers Oxide's species and its hand-picked "
                    "forms, and nothing else",
                    picker == set(poks) and len(picker) == len(pokedex.species_list(root)) + len(forms)
                    and {"Rotom-Heat", "Giratina-Origin", "Shaymin-Sky", "Castform-Sunny",
                         "Cherrim-Sunshine", "Arceus-Fire", "Arceus-Fairy"} <= picker
                    and not {"Pikachu-Alola", "Burmy-Sandy"} & picker
                    and all(n in canon.table() for n in forms),
                    f"{len(picker)} names, {len(forms)} forms"))
    arceus = poks.get("Arceus", {})
    results.append(("an Arceus holding the Pixie Plate has its Fairy form, with Arceus's numbers",
                    (poks.get("Arceus-Fairy") or {}).get("types") == ["Fairy"]
                    and poks["Arceus-Fairy"]["bs"] == arceus.get("bs")
                    and forms.get("Arceus-Fairy") == ("SPECIES_ARCEUS", "fairy"),
                    str(poks.get("Arceus-Fairy"))[:120]))
    results.append(("a form with its own record carries Oxide's numbers for it",
                    poks["Rotom-Heat"]["types"] == ["Electric", "Fire"]
                    and poks["Rotom-Heat"]["bs"]["sp"] == 91
                    and poks["Deoxys-Attack"]["abilities"] == {"0": "Magic Guard"}
                    and poks["Castform-Rainy"]["types"] == ["Water"], ""))
    results.append(("every picked form has a sprite to draw",
                    all(server.calc_sprite("front", n.lower() + ".gif")
                        and server.calc_sprite("pokesprite", n.lower() + ".png")
                        for n in forms), ""))
    shared = open(os.path.join(calc_dir, "js", "shared_controls.js"), encoding="utf-8").read()

    # The skin is generated from upstream's stylesheets. If either changes
    # without a rerun, the calculator is drawn in stale colours.
    from . import make_calc_skin
    skin = open(make_calc_skin.OUT, encoding="utf-8").read()
    results.append(("the calculator's skin is current, loaded after upstream's "
                    "stylesheets, and follows the tool's toggle",
                    skin == make_calc_skin.build()
                    and not re.search(r"#[0-9a-fA-F]{6}\b", skin.split("*/", 1)[1])
                    and page.index("oxide-skin.css") > page.rindex("stylesheet\" href=\"./css/")
                    and '<script src="/theme.js">' in page, ""))

    # The Platinum Oxide profile's move lists and chart order are read from
    # the engine. If the engine's lists change without a rerun, the
    # calculator applies Sharpness or Sheer Force to the wrong moves.
    from . import make_calc_mechanics
    mech = open(os.path.join(root, make_calc_mechanics.OUT), encoding="utf-8").read()
    fresh = make_calc_mechanics.build(root)
    results.append(("the calculator's Oxide mechanics data is current and loaded "
                    "before the romhack profiles",
                    mech == make_calc_mechanics.render(fresh)
                    and "Night Slash" in fresh["slicing"] and "Frost Breath" in fresh["alwaysCrit"]
                    and page.index("profiles/platinum-oxide-data.js")
                    < page.index("profiles/platinum-oxide.js")
                    < page.index("romhacks/index.js"),
                    f"{len(fresh['slicing'])} slicing, {len(fresh['sheerForce'])} Sheer Force"))
    # Reckless follows the effect scripts that set its 1.2 (2026-10-07): the
    # reworked one-turn moves and Chloroblast, which the calculator's own
    # recoil flags miss, and not a move with no recoil or crash.
    helpers = open(os.path.join(root, "tools", "oxide", "encounters", "calc", "calc", "mechanics",
                                "romhacks", "helpers.js"), encoding="utf-8").read()
    gen4 = open(os.path.join(root, "tools", "oxide", "encounters", "calc", "calc", "mechanics",
                             "gen4.js"), encoding="utf-8").read()
    results.append(("Reckless raises exactly the moves whose effect scripts set it, and the "
                    "calculator asks the profile",
                    {"Hyper Beam", "Outrage", "Chloroblast", "Double-Edge", "Jump Kick"} <= set(fresh["reckless"])
                    and not {"Tackle", "Struggle", "Close Combat"} & set(fresh["reckless"])
                    and '"recklessMove"' in helpers and '"recklessMove"' in gen4,
                    f"{len(fresh['reckless'])} moves"))

    # Every patch is written down, so an upstream update knows what to redo.
    vendored = open(os.path.join(calc_dir, "VENDORED.md"), encoding="utf-8").read()
    results.append(("every patch to the vendored calculator is in its patch list",
                    all(f in vendored for f in ("js/initialize.js", "index.html",
                                                "js/oxide/title_to_backup_mappings.js",
                                                "js/vendor/oxide/", "oxide-skin.css",
                                                "js/shared_controls.js",
                                                "js/oxide/prefill_picker.js",
                                                "calc/mechanics/gen4.js",
                                                "calc/mechanics/util.js",
                                                "romhacks/helpers.js",
                                                "profiles/platinum-oxide.js",
                                                "js/oxide/menu.svg"))
                    and 'src="./js/oxide/menu.svg"' in page and "./img/menu.svg" not in page
                    and "npoint_data.picker" in shared
                    and 'src="./js/oxide/prefill_picker.js"' in page, ""))


def check_calc_mechanics(results):
    """The Platinum Oxide profile's rules, run through the calculator's own
    engine headless (the balance track's runner). Each case is compared with
    the same matchup without the ability, or pinned to a property the game's
    arithmetic has, so a stat change elsewhere does not break it."""
    import json
    import subprocess
    import tempfile
    from . import calc_export
    root = model.repo_root()
    runner = os.path.join(root, "tools", "oxide", "balance", "calc_headless.js")
    cases = {
        "sharp": ("Scyther", "Sharpness", "Bronzong", "", "Night Slash"),
        "blunt": ("Scyther", "Technician", "Bronzong", "", "Night Slash"),
        "jaw": ("Huntail", "Strong Jaw", "Bronzong", "", "Crunch"),
        "nojaw": ("Huntail", "Swift Swim", "Bronzong", "", "Crunch"),
        "cannon": ("Octillery", "Mega Launcher", "Bronzong", "", "Octazooka"),
        "nocannon": ("Octillery", "Suction Cups", "Bronzong", "", "Octazooka"),
        "punk": ("Chatot", "Punk Rock", "Garchomp", "", "Hyper Voice"),
        "nopunk": ("Chatot", "Big Pecks", "Garchomp", "", "Hyper Voice"),
        "deaf": ("Chatot", "Big Pecks", "Garchomp", "Punk Rock", "Hyper Voice"),
        "pixie": ("Sylveon", "Pixilate", "Garchomp", "", "Hyper Voice"),
        "plain": ("Sylveon", "Cute Charm", "Garchomp", "", "Hyper Voice"),
        "sap": ("Venusaur", "Overgrow", "Goodra", "Sap Sipper", "Energy Ball"),
        "psywave": ("Alakazam", "Synchronize", "Garchomp", "", "Psywave"),
        "fang": ("Raticate", "Guts", "Garchomp", "", "Super Fang"),
        "crit": ("Frosmoth", "Shield Dust", "Crawdaunt", "Hyper Cutter", "Frost Breath"),
        "armor": ("Frosmoth", "Shield Dust", "Crawdaunt", "Shell Armor", "Frost Breath"),
        "order": ("Tyranitar", "Sand Stream", "Gardevoir", "", "Crunch"),
        "order2": ("Machamp", "Guts", "Bronzor", "", "Cross Chop"),
        "sniper": ("Frosmoth", "Sniper", "Crawdaunt", "Hyper Cutter", "Frost Breath"),
        "normalize": ("Delcatty", "Normalize", "Blissey", "", "Tackle"),
        "tackle": ("Delcatty", "Cute Charm", "Blissey", "", "Tackle"),
        "rod": ("Pikachu", "Static", "Rhydon", "Lightning Rod", "Thunderbolt"),
        "drain": ("Vaporeon", "Water Absorb", "Gastrodon", "Storm Drain", "Surf"),
        "sturdy": ("Garchomp", "Rough Skin", "Geodude", "Sturdy", "Earthquake"),
        "focus": ("Lucario", "Inner Focus", "Gyarados", "Intimidate", "Close Combat"),
        "fast": ("Lucario", "Steadfast", "Gyarados", "Intimidate", "Close Combat"),
        "slowball": ("Pikachu", "Static", "Electrode", "", "Electro Ball"),
        "shock": ("Pikachu", "Static", "Electrode", "", "Thunder Shock"),
        "fastball": ("Pikachu", "Static", "Slowbro", "", "Electro Ball"),
        "discharge": ("Pikachu", "Static", "Slowbro", "", "Discharge"),
        "hardpress": ("Registeel", "Clear Body", "Blissey", "", "Hard Press"),
        "stored": ("Espeon", "Synchronize", "Blissey", "", "Stored Power"),
        "freezedry": ("Lapras", "Water Absorb", "Vaporeon", "", "Freeze-Dry"),
        "icebeam": ("Lapras", "Water Absorb", "Vaporeon", "", "Ice Beam"),
        "press": ("Hawlucha", "Limber", "Abomasnow", "", "Flying Press"),
        "cc": ("Hawlucha", "Limber", "Abomasnow", "", "Close Combat"),
        # Item 23 (2026-09-27): the engine's stat choosers.
        "foulweak": ("Chansey", "Natural Cure", "Machamp", "Guts", "Foul Play"),
        "foulstrong": ("Machamp", "Guts", "Machamp", "Guts", "Foul Play"),
        "foulboost": ("Chansey", "Natural Cure", "Machamp", "Guts", "Foul Play"),
        "bodypress": ("Bastiodon", "Soundproof", "Snorlax", "Thick Fat", "Body Press"),
        "pressatk": ("Bastiodon", "Soundproof", "Snorlax", "Thick Fat", "Body Press"),
        "pressdef": ("Bastiodon", "Soundproof", "Snorlax", "Thick Fat", "Body Press"),
        "psyshock": ("Alakazam", "Synchronize", "Blissey", "Natural Cure", "Psyshock"),
        "psychic": ("Alakazam", "Synchronize", "Blissey", "Natural Cure", "Psychic"),
        "sword": ("Gallade", "Steadfast", "Bastiodon", "Soundproof", "Sacred Sword"),
        "swordwall": ("Gallade", "Steadfast", "Bastiodon", "Soundproof", "Sacred Sword"),
        "lariat": ("Gallade", "Steadfast", "Bastiodon", "Soundproof", "Darkest Lariat"),
        "lariatwall": ("Gallade", "Steadfast", "Bastiodon", "Soundproof", "Darkest Lariat"),
        "breakwall": ("Gallade", "Steadfast", "Bastiodon", "Soundproof", "Brick Break"),
        "breakplain": ("Gallade", "Steadfast", "Bastiodon", "Soundproof", "Brick Break"),
        # Fury Cutter: three hits at 10, 20 and 30 (Ian, 2026-10-12; 30, 40
        # and 50 from the move reworks of 2026-10-06), against X-Scissor's
        # single 80.
        "cutter": ("Scyther", "Swarm", "Snorlax", "", "Fury Cutter"),
        "scissor": ("Scyther", "Swarm", "Snorlax", "", "X-Scissor"),
        # Zippy Zap is a plain hit in Oxide (effect script 316): into a Swift
        # Swim Kabuto it rolls as into a Battle Armor one, which no critical
        # hit reaches (Ian approved the fix on 2026-10-20).
        "zippy": ("Pikachu", "Static", "Kabuto", "Swift Swim", "Zippy Zap"),
        "zippyarmor": ("Pikachu", "Static", "Kabuto", "Battle Armor", "Zippy Zap"),
        # The Assault Vest and the Punching Glove (Ian, 2026-12-27).
        "vest": ("Alakazam", "Synchronize", "Snorlax", "", "Psychic"),
        "novest": ("Alakazam", "Synchronize", "Snorlax", "", "Psychic"),
        "vestshock": ("Alakazam", "Synchronize", "Snorlax", "", "Psyshock"),
        "novestshock": ("Alakazam", "Synchronize", "Snorlax", "", "Psyshock"),
        "vestrock": ("Alakazam", "Synchronize", "Cradily", "", "Psychic"),
        "novestrock": ("Alakazam", "Synchronize", "Cradily", "", "Psychic"),
        "glove": ("Machamp", "Guts", "Snorlax", "", "Ice Punch"),
        "noglove": ("Machamp", "Guts", "Snorlax", "", "Ice Punch"),
        "glovechop": ("Machamp", "Guts", "Snorlax", "", "Karate Chop"),
        "noglovechop": ("Machamp", "Guts", "Snorlax", "", "Karate Chop"),
        "glovefluffy": ("Machamp", "Guts", "Snorlax", "Fluffy", "Ice Punch"),
    }
    # The target's own stages: Foul Play reads them, and Sacred Sword,
    # Darkest Lariat and Brick Break meet a Bastiodon at +6 Defense.
    boosted = {"foulboost": {"atk": 2}, "swordwall": {"def": 6}, "lariatwall": {"def": 6},
               "breakwall": {"def": 6}}
    # The user's own stages: Body Press ignores its Attack and reads its Defense.
    att_boosted = {"pressatk": {"atk": 6}, "pressdef": {"def": 2}}
    jobs = {"pokemon": {}, "pairs": []}
    for key, (att, ability, dfn, dability, move) in cases.items():
        jobs["pokemon"]["a" + key] = {"species": att, "ability": ability, "level": 50}
        if key in att_boosted:
            jobs["pokemon"]["a" + key]["boosts"] = att_boosted[key]
        jobs["pokemon"]["d" + key] = {"species": dfn, "ability": dability or None, "level": 50}
        if key in boosted:
            jobs["pokemon"]["d" + key]["boosts"] = boosted[key]
        if key.startswith("vest"):
            jobs["pokemon"]["d" + key]["item"] = "Assault Vest"
        elif key.startswith("glove"):
            jobs["pokemon"]["a" + key]["item"] = "Punching Glove"
        jobs["pairs"].append(["a" + key, "d" + key, [move], "Sand" if key.endswith("vestrock") else None])
    with tempfile.TemporaryDirectory() as tmp:
        paths = [os.path.join(tmp, n) for n in ("blob.json", "jobs.json", "out.json")]
        for path, data in zip(paths, (calc_export.build(), jobs)):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
        run = subprocess.run(["node", runner] + paths, capture_output=True, text=True)
        out = json.load(open(paths[2])) if run.returncode == 0 else {"results": []}
    rolls = {}
    for key, row in zip(cases, out["results"]):
        rolls[key] = next(iter(row["moves"].values())).get("rolls") or [None]
    if len(rolls) < len(cases) or any(None in r for r in rolls.values()):
        results.append(("the calculator's Oxide profile runs", False, run.stderr[-200:]))
        return
    hp = out["pokemon"]["dfang"]["hp"]
    results.append(("the calculator applies Sharpness, Pixilate and Sap Sipper as "
                    "Oxide does",
                    rolls["sharp"][-1] >= rolls["blunt"][-1] * 14 // 10
                    and rolls["pixie"][0] > rolls["plain"][-1] and set(rolls["sap"]) == {0},
                    f"Night Slash {rolls['blunt'][-1]} to {rolls['sharp'][-1]}, "
                    f"Hyper Voice {rolls['plain'][-1]} to {rolls['pixie'][-1]}"))
    # The abilities nobody used before (Ian, 2026-12-25): Strong Jaw and Mega
    # Launcher add half, Mega Launcher to Octazooka as well, and Punk Rock
    # adds 30 per cent to its holder's sound moves and halves the ones it takes.
    def times(one, other):
        return rolls[one][-1] / rolls[other][-1]
    results.append(("the calculator applies Strong Jaw, Mega Launcher and Punk Rock as Oxide does",
                    1.4 < times("jaw", "nojaw") < 1.6 and 1.4 < times("cannon", "nocannon") < 1.6
                    and 1.2 < times("punk", "nopunk") < 1.4 and 0.45 < times("deaf", "nopunk") < 0.55,
                    f"{times('jaw', 'nojaw'):.2f}, {times('cannon', 'nocannon'):.2f}, "
                    f"{times('punk', 'nopunk'):.2f}, {times('deaf', 'nopunk'):.2f}"))
    # The Assault Vest raises its holder's Sp. Def by half, in sand as well,
    # and leaves its Defense alone, which Psyshock meets. The Punching Glove
    # adds a tenth to a punch and to nothing else, and its punch makes no
    # contact, so Fluffy does not halve it (Battler_MoveMakesContact).
    results.append(("the calculator counts the Assault Vest and the Punching Glove as Oxide's engine does",
                    all(0.63 < times(k, "no" + k) < 0.70 for k in ("vest", "vestrock"))
                    and rolls["vestshock"] == rolls["novestshock"] and 1.07 < times("glove", "noglove") < 1.13
                    and rolls["glovechop"] == rolls["noglovechop"] and rolls["glovefluffy"] == rolls["glove"],
                    f"Psychic {rolls['novest'][-1]} to {rolls['vest'][-1]}, in sand {rolls['novestrock'][-1]} to "
                    f"{rolls['vestrock'][-1]}; Ice Punch {rolls['noglove'][-1]} to {rolls['glove'][-1]}, "
                    f"{rolls['glovefluffy'][-1]} into Fluffy"))
    # Fury Cutter's three hits come to 60 power in all, three quarters of
    # X-Scissor's 80 (a single 10, a one-hit reading, would be an eighth),
    # and the profile's hook gives each hit its own: 10, 20, then 30 for
    # Fury Cutter, and 20, 30, then 40 for Triple Kick, which the totals
    # alone cannot tell apart from other splits (Ian, 2026-10-12).
    hook = subprocess.run(["node", "-e", (
        "const p = require(process.argv[1]).platinumOxideProfile;"
        "const f = p.hooks.moveBasePower[0];"
        "const run = (name, bp) => {"
        "  const move = {bp, hits: 3, named: (...n) => n.includes(name)};"
        "  return [0, 1, 2].map(h => {"
        "    const ctx = {move, state: {hitCount: h, originalBasePower: bp}, desc: {}};"
        "    return [f(ctx, bp), ctx.desc.moveBP]; }); };"
        "console.log(JSON.stringify([run('Fury Cutter', 10), run('Triple Kick', 20)]));"),
        os.path.join(root, "tools", "oxide", "encounters", "calc", "calc", "mechanics", "romhacks",
                     "profiles", "platinum-oxide.js")], capture_output=True, text=True)
    try:
        per_hit = json.loads(hook.stdout)
    except ValueError:
        per_hit = hook.stderr[-160:]
    ratio = rolls["cutter"][-1] / rolls["scissor"][-1]
    results.append(("Fury Cutter is three hits of 10, 20 and 30, and Triple Kick 20, 30 and 40, "
                    "in the calculator, as Oxide's engine has them",
                    0.65 <= ratio <= 0.85 and per_hit == [[[10, 60], [20, 60], [30, 60]],
                                                          [[20, 90], [30, 90], [40, 90]]],
                    f"{rolls['cutter'][-1]} against X-Scissor's {rolls['scissor'][-1]}; hits {per_hit}"))
    # Electro Ball's power is 40 when the user is the slower (Pikachu into
    # Electrode, as Thunder Shock), and 80 at twice the target's Speed
    # (Pikachu, 110, into Slowbro, 50, as Discharge); Hard
    # Press is at full power into a full-HP target, and Stored Power is 20
    # with no stages raised, so it hits far softer than either.
    results.append(("Psywave, Super Fang and the engine's computed powers do what "
                    "Oxide's engine does",
                    rolls["psywave"][0] == 25 and rolls["psywave"][-1] == 75
                    and set(rolls["fang"]) == {hp // 2}
                    and rolls["slowball"] == rolls["shock"] and rolls["fastball"] == rolls["discharge"]
                    and rolls["hardpress"][0] > 0 and 0 < rolls["stored"][-1],
                    f"Psywave {rolls['psywave'][0]} to {rolls['psywave'][-1]}, Electro Ball "
                    f"{rolls['slowball'][-1]} slower, {rolls['fastball'][-1]} at twice the Speed"))
    # Item 23 (2026-09-27): Oxide's engine gives Freeze-Dry and Flying Press
    # their type rules (cloud/element4-stat-choice). Freeze-Dry is super
    # effective on Vaporeon where Ice Beam is resisted, and Flying Press into
    # Abomasnow is four times effective where Close Combat is twice.
    results.append(("Freeze-Dry is super effective on Water and Flying Press is "
                    "Fighting and Flying at once, as Oxide's engine has them",
                    rolls["freezedry"][-1] > 2 * rolls["icebeam"][-1]
                    and rolls["press"][-1] > rolls["cc"][-1],
                    f"Freeze-Dry {rolls['freezedry'][-1]}, Ice Beam {rolls['icebeam'][-1]}; "
                    f"Flying Press {rolls['press'][-1]}, Close Combat {rolls['cc'][-1]}"))
    # Foul Play hits with the target's Attack: from Chansey or from Machamp
    # into the same Machamp it rolls the same, and the target's +2 raises
    # it. Body Press hits with the user's Defense: +6 Attack leaves it
    # alone and +2 Defense raises it. Psyshock hits Blissey's Defense, not
    # her Sp. Def, far past Psychic.
    results.append(("Foul Play, Body Press and Psyshock take the stat Oxide's engine "
                    "gives them",
                    rolls["foulweak"] == rolls["foulstrong"]
                    and rolls["foulboost"][-1] > rolls["foulweak"][-1]
                    and rolls["pressatk"] == rolls["bodypress"]
                    and rolls["pressdef"][-1] > rolls["bodypress"][-1]
                    and rolls["psyshock"][-1] > 3 * rolls["psychic"][-1],
                    f"Foul Play {rolls['foulweak'][-1]} and {rolls['foulstrong'][-1]}, "
                    f"{rolls['foulboost'][-1]} at +2; Body Press {rolls['bodypress'][-1]}, "
                    f"{rolls['pressatk'][-1]} at +6 Attack, {rolls['pressdef'][-1]} at +2 Defense; "
                    f"Psyshock {rolls['psyshock'][-1]}, "
                    f"Psychic {rolls['psychic'][-1]}"))
    # Sacred Sword and Darkest Lariat ignore the target's +6 Defense, where
    # Brick Break meets it.
    results.append(("Sacred Sword and Darkest Lariat ignore the target's stat stages",
                    rolls["swordwall"] == rolls["sword"] and rolls["lariatwall"] == rolls["lariat"]
                    and rolls["breakwall"][-1] < rolls["breakplain"][-1],
                    f"Sacred Sword {rolls['sword'][-1]} and {rolls['swordwall'][-1]} at +6; "
                    f"Brick Break {rolls['breakplain'][-1]} and {rolls['breakwall'][-1]}"))
    # Rage Fist is 50 plus 50 per hit its user has taken, to 350; the
    # calculator knows no hits taken, so it shows the engine's power before
    # the first, 50, from Oxide's record.
    blob_moves = calc_export.build()["moves"]
    results.append(("Rage Fist carries Oxide's power before any hit, 50",
                    blob_moves.get("Rage Fist", {}).get("basePower") == 50,
                    str(blob_moves.get("Rage Fist"))))
    # Frost Breath always lands a critical hit unless the target has Shell
    # Armor, and Oxide's critical hit is 1.5x, 2.25x for a Sniper (staples
    # survey). Crunch into Gardevoir applies Psychic's double before Fairy's
    # half, as the chart's rows come; the other way round every roll would be
    # even. (It was Crunch into Bronzor until Dark went neutral on Steel on
    # 2026-11-03.) Fighting's rows put Psychic's half before Steel's double,
    # so Cross Chop's rolls into Bronzor all are even.
    results.append(("the always-critical moves crit, and a dual type's factors "
                    "come in chart order",
                    rolls["armor"][-1] * 14 // 10 <= rolls["crit"][-1] <= rolls["armor"][-1] * 16 // 10
                    and rolls["armor"][-1] * 21 // 10 <= rolls["sniper"][-1] <= rolls["armor"][-1] * 24 // 10
                    and any(r % 2 for r in rolls["order"])
                    and not any(r % 2 for r in rolls["order2"]),
                    f"Frost Breath {rolls['armor'][-1]} to {rolls['crit'][-1]}, "
                    f"Crunch {rolls['order'][0]} to {rolls['order'][-1]}, "
                    f"Cross Chop {rolls['order2'][0]} to {rolls['order2'][-1]}"))
    results.append(("Zippy Zap rolls as a plain hit in the calculator, as Oxide's engine has it",
                    rolls["zippy"] == rolls["zippyarmor"],
                    f"into Swift Swim {rolls['zippy'][-1]}, into Battle Armor {rolls['zippyarmor'][-1]}"))
    # The staples rulings (2026-09-26) that change damage.
    geodude = out["pokemon"]["dsturdy"]["hp"]
    results.append(("the staples rulings: Normalize's fifth, Lightning Rod and Storm "
                    "Drain, Sturdy, and Inner Focus against Intimidate",
                    rolls["normalize"][-1] >= rolls["tackle"][-1] * 115 // 100
                    and set(rolls["rod"]) == {0} and set(rolls["drain"]) == {0}
                    and set(rolls["sturdy"]) == {geodude - 1}
                    and rolls["focus"][0] > rolls["fast"][-1],
                    f"Tackle {rolls['tackle'][-1]} to {rolls['normalize'][-1]}, "
                    f"Earthquake into Sturdy {rolls['sturdy'][-1]} of {geodude}"))


def check_trainer_sets(results):
    """Every trainer's party in the calculator, rebuilt as the game builds it
    in battle. The natures are the part nothing stores, so the roll is pinned
    against an independent source: upstream's data for vanilla Platinum,
    generated by hzla's own tools, agreed with this code on 1,872 of 1,873
    vanilla sets when checked on 2026-09-22. Three of them are pinned here."""
    from . import calc_export, calc_trainers as ct
    root = model.repo_root()
    # Vanilla Roark: trainer 246, class 62 (male), IV scale 50. Upstream has
    # Geodude Lax, Onix Bold and Cranidos Jolly.
    natures = [ct.NATURES[ct.personality(246, 62, False, sp, lv, 50, ratio) % 25]
               for sp, lv, ratio in ((74, 12, 127), (95, 12, 127), (408, 14, 31))]
    results.append(("the nature roll reproduces the game's, pinned against "
                    "upstream's vanilla data", natures == ["Lax", "Bold", "Jolly"],
                    str(natures)))
    # Vanilla Lopunny's learnset, walked the way BoxPokemon_SetDefaultMoves
    # walks it: at level 38 the last four it learned, in the order learned.
    lopunny = [(1, "MIRROR_COAT"), (1, "MAGIC_COAT"), (1, "SPLASH"), (1, "POUND"),
               (1, "DEFENSE_CURL"), (1, "FORESIGHT"), (6, "ENDURE"), (13, "RETURN"),
               (16, "QUICK_ATTACK"), (23, "JUMP_KICK"), (26, "BATON_PASS"),
               (33, "AGILITY"), (36, "DIZZY_PUNCH"), (43, "CHARM")]
    results.append(("a trainer Pokemon with no moves listed gets the game's "
                    "default moveset", ct.default_moves(lopunny, 38)
                    == ["JUMP_KICK", "BATON_PASS", "AGILITY", "DIZZY_PUNCH"]
                    and ct.default_moves([(1, "A"), (1, "A"), (5, "B")], 5) == ["A", "B"],
                    ""))
    # This fork's gender and ability requests share the personality's low
    # byte; slot 2 with no gender sets bit 0 and nothing else.
    results.append(("an ability-slot request sets personality bit 0, and a gender "
                    "request lands on that gender",
                    ct.low_byte(127, None, 2, 136) == 137
                    and ct.low_byte(127, None, 1, 136) == 136
                    and ct.gender_of(127, ct.low_byte(127, "male", 0, 120)) == "M"
                    and ct.gender_of(127, ct.low_byte(127, "female", 2, 136)) == "F", ""))

    # A named nature (Oxide) steps the rolled high part until it lands, and
    # leaves the low byte, which holds gender and ability, alone. The C that
    # does this (TrainerMon_Personality) was compiled on the host and agreed
    # with this on 20,000 random inputs on 2026-09-22.
    rolled = ct.personality(246, 62, False, 74, 12, 50, 127)
    named = [ct.personality(246, 62, False, 74, 12, 255, 127, nature=n) for n in range(25)]
    results.append(("a named nature always lands, keeping the gender and ability "
                    "byte", all(p % 25 == n and p & 0xFF == rolled & 0xFF
                                for n, p in enumerate(named))
                    and ct.personality(246, 62, False, 74, 12, 50, 127,
                                       nature=rolled % 25) == rolled, ""))
    # The importer leaves a re-tuned member's nature and IV scale alone, and
    # still sees any real difference from the base ROM.
    sys.path.insert(0, os.path.join(root, "tools", "oxide"))
    import import_base_rom as ib
    base = [{"species": "SPECIES_NOSEPASS", "level": 15, "iv_scale": 250}]
    tuned = [dict(base[0], iv_scale=255, nature="NATURE_ADAMANT")]
    results.append(("the base ROM importer treats a named nature and its IV scale "
                    "as Oxide's own",
                    not ib._party_differs(tuned, base)
                    and ib._party_differs([dict(tuned[0], level=16)], base)
                    and ib._party_differs([dict(base[0], iv_scale=255)], base)
                    and ib._keep_oxide_tuning(tuned, base)[0]["nature"] == "NATURE_ADAMANT",
                    ""))

    blob = calc_export.build()
    sets = blob["formatted_sets"]
    from . import alpha, calc_export, trainers
    # Every trainer the player can fight (trainers.fought), and the Test
    # Trainer: no rematch, and no empty slot.
    members = sum(len(trainers.load(root, stem).get("party") or [])
                  for stem in [*trainers.fought(root), ct.TEST_STEM])
    names = {n for by in sets.values() for n in by}
    parse = re.compile(r"\(Lvl\s+-?\d+\s+([^)]+)\)")
    first = {n for n in names if re.fullmatch(r"Lvl \d+ Leader Roark", n)}
    results.append(("every party member of every trainer the player can fight is a set, under a name "
                    "the calculator can parse, and no rematch is",
                    sum(len(v) for v in sets.values()) == members
                    and set(sets) <= set(blob["poks"])
                    and all(parse.search(f"X ({n})") for n in names)
                    and len(first) == 1 and not [n for n in names if "Rematch" in n],
                    f"{sum(len(v) for v in sets.values())} sets for {members} members"))
    # His ace's set carries what his file gives it: the level, the IVs from
    # the IV scale, the item, the first move and the AI flags as bits.
    flag_bits = trainers.detail(root, "leader_roark")["all_ai_flags"]
    bits = lambda flags: sum(1 << flag_bits.index(f) for f in flags)
    ace = trainers.load(root, "leader_roark")["party"][-1]
    roark = sets[dex.display_name(ace["species"])][next(iter(first))]
    results.append(("a set carries the level, IVs, item, moves and AI flags the "
                    "game gives it",
                    roark["level"] == ace["level"]
                    and roark["item"] == alpha._item_records(root)[ace["item"]][0]
                    and roark["ivs"]["sp"] == ace["iv_scale"] * 31 // 255
                    and roark["moves"][0] == calc_export.move_keys(root)[ace["moves"][0]]
                    and roark["ai"] == bits(trainers.load(root, "leader_roark")["ai_flags"]),
                    f"{dex.display_name(ace['species'])} {roark['nature']} {roark['ability']}"))
    # A held item the calculator has no name for is dropped from the set.
    # Today that is only Rare Candy, which does nothing in battle.
    import json as _json
    unnamed = set()
    for f in os.listdir(os.path.join(root, "res", "trainers", "data")):
        with open(os.path.join(root, "res", "trainers", "data", f), encoding="utf-8") as fh:
            for m in _json.load(fh).get("party") or []:
                if m.get("item") and m["item"] != "ITEM_NONE" and not ct._item_name(m["item"]):
                    unnamed.add(m["item"])
    results.append(("every item a trainer holds reaches the calculator, bar one "
                    "with no battle effect, and has an icon",
                    unnamed <= {"ITEM_RARE_CANDY"}
                    and server.calc_item_icon("sitrus_berry.png")
                    and server.calc_item_icon("choice_specs.png"),
                    f"unnamed {sorted(unnamed)}"))
    # Every trainer Pokemon in a form with a calculator name of its own sits
    # under that name, whichever trainers hold one (Volkner's Rotom-Mow did
    # until the Kaizo comb drafted his first team, 2026-10-07).
    from . import calc_trainers as ctr
    names_of = calc_export.form_folders_inverse()
    wanted, missing = 0, []
    for f in sorted(trainers.fought(root)):
        for m in trainers.load(root, f).get("party") or []:
            name = names_of.get((m["species"], ctr.FORM_FOLDERS.get((m["species"], m.get("form") or 0))))
            if name:
                wanted += 1
                if name not in sets:
                    missing.append(f"{f}: {name}")
    results.append(("a trainer's form keeps its form in the calculator",
                    wanted > 0 and not missing, f"{wanted} form Pokemon, missing {missing[:3]}"))

    # "ability": 3 (1832a346c) is "don't care" for the personality, then the
    # record's hidden ability, or the ordinary one when there is none; and a
    # form reads its own record (f801cc160). Roark's file with its first
    # member swapped, so the trainer's id and class are real.
    with open(os.path.join(root, "res", "trainers", "data", "leader_roark.json"),
              encoding="utf-8") as fh:
        roark_data = _json.load(fh)

    def first_set(**member):
        data = dict(roark_data, party=[dict(roark_data["party"][0], **member)])
        return ct.build_trainer(root, "leader_roark", data)[0][1]
    plain = first_set(species="SPECIES_PELIPPER", form=0, ability=0)
    hidden = first_set(species="SPECIES_PELIPPER", form=0, ability=3)
    pelipper = pokedex.load(root, "SPECIES_PELIPPER")
    results.append(("ability 3 gives the hidden ability and moves no other roll",
                    hidden["ability"] == calc_export.ability_name(pelipper["hidden_ability"])
                    and plain["ability"] != hidden["ability"]
                    and (hidden["personality"], hidden["nature"], hidden["gender"])
                    == (plain["personality"], plain["nature"], plain["gender"])
                    and ct.low_byte(127, None, 3, 136) == 136
                    and ct.low_byte(127, "female", 3, 136) == ct.low_byte(127, "female", 0, 136),
                    f"{plain['ability']} then {hidden['ability']}"))
    origin = first_set(species="SPECIES_GIRATINA", form=1, ability=0)
    origin_hidden = first_set(species="SPECIES_GIRATINA", form=1, ability=3)
    results.append(("a form takes its own record's ability, and ability 3 keeps it when "
                    "the form has no hidden one (Giratina Origin)",
                    origin["ability"] == origin_hidden["ability"] == "Levitate",
                    f"{origin['ability']}, {origin_hidden['ability']}"))


def check_fight_button(results):
    """Patch 22 (the line tester, 2026-10-21): the Fight button under the
    calculator's party sends the party's "My Box" sets and the right side's
    trainer, by the id its set carries, to /api/battle, and has the OxiDex
    page open the battle in its Battle tab. Its server side is
    test_linetester's; the click itself was checked in headless Chrome."""
    from . import calc_trainers as ct
    root = model.repo_root()
    calc_dir = os.path.join(root, "tools", "oxide", "encounters", "calc")
    page = open(os.path.join(calc_dir, "index.html"), encoding="utf-8").read()
    js = open(os.path.join(calc_dir, "js", "oxide", "fight_button.js"), encoding="utf-8").read()
    vendored = open(os.path.join(calc_dir, "VENDORED.md"), encoding="utf-8").read()
    oxidex = open(os.path.join(root, "tools", "oxide", "encounters", "ui", "index.html"), encoding="utf-8").read()
    server_src = open(os.path.join(root, "tools", "oxide", "encounters", "server.py"), encoding="utf-8").read()
    tag = 'src="./js/oxide/fight_button.js"'
    results.append(("the Fight button's script loads last, after the save bridge",
                    tag in page and page.index(tag) > page.index('src="./js/oxide/save_sync.js"')
                    and page.rindex("<script") == page.index("<script " + tag), ""))
    results.append(("the Fight button sends the party's My Box sets and the right side's trainer id to "
                    "/api/battle and opens the OxiDex's Battle tab",
                    all(s in js for s in ("currentParty", '["My Box"]', "#p2 .set-selector", "tr_id",
                                          '"/api/battle"', 'op: "new", source: "calc"', "ivs: s.ivs", "evs: s.evs",
                                          "window.parent.openBattle", "#battle/"))
                    and "async function openBattle(line, node, view)" in oxidex
                    and 'parts == ["api", "battle"]' in server_src
                    and "22. **`js/oxide/fight_button.js`" in vendored, ""))
    sets = ct.build_trainer(root, "leader_gardenia")
    results.append(("every set of a trainer carries the trainer's id, which the Fight button sends",
                    bool(sets) and len({e["tr_id"] for _sp, e in sets}) == 1, f"{len(sets)} sets"))


def check_dex_page(results):
    """The Dex page (Ian, 2026-12-22): each ability with what it does, and
    every move list drawn at once rather than behind tabs."""
    ludicolo = server.dex_detail("SPECIES_LUDICOLO")
    named = ludicolo["abilities"] + [ludicolo["hidden_ability"]]
    results.append(("a species' page says what each of its abilities does, the hidden one included",
                    set(ludicolo["ability_text"]) == set(named) and all(ludicolo["ability_text"].values()),
                    str(ludicolo["ability_text"])[:80]))
    page = open(os.path.join(model.repo_root(), "tools", "oxide", "encounters", "ui", "index.html"),
                encoding="utf-8").read()
    lists = page[page.index("const DEX_MOVE_LISTS"):page.index("async function showDexMove")]
    results.append(("the Dex draws all four move lists together",
                    all(k in lists for k in ("d.learnset", "d.machine_moves", "d.tutor_moves", "d.egg_moves",
                                             "d.prevo_moves", "DEX_MOVE_LISTS.map(card)"))
                    and "data-tab" not in lists, ""))


def check_line_moves(results):
    """The tags on a species' moves (Ian, 2026-12-22): what only this stage
    learns, and what it learns sooner than the next. Read back against the
    learnsets themselves, so a learnset pass never makes this stale."""
    root = model.repo_root()
    levels = lambda s: {mv: min(l for l, m in pokedex.load(root, s)["learnset"] if m == mv)
                        for _lv, mv in pokedex.load(root, s)["learnset"]}

    def learns(s):
        r = pokedex.load(root, s)
        return ({m for _l, m in r["learnset"]} | set(r["by_tutor"]) | set(r["egg_moves"])
                | {mv for tm, mv in pokedex.machines(root).items() if tm in r["by_tm"]})
    wrong, seen = [], set()
    for path in (("SQUIRTLE", "WARTORTLE", "BLASTOISE"), ("LOTAD", "LOMBRE", "LUDICOLO"),
                 ("PIDGEY", "PIDGEOTTO", "PIDGEOT")):
        path = ["SPECIES_" + s for s in path]
        for i, s in enumerate(path):
            own, notes = levels(s), pokedex.line_moves(root, s)
            for mv, n in notes.items():
                seen.add(n["kind"])
                later = [levels(x)[mv] for x in path[i + 1:] if mv in levels(x)]
                if n["kind"] == "early" and n["by"] != min(later) - (own[mv] or min(later) - n["by"]):
                    wrong.append((s, mv))
                if n["kind"] == "exclusive" and any(mv in learns(x) for x in path[i + 1:]):
                    wrong.append((s, mv))
            missed = [mv for mv in learns(s) - set(pokedex.load(root, s)["egg_moves"])
                      if not any(mv in learns(x) for x in path if x != s) and mv not in notes]
            wrong += [(s, mv) for mv in missed]
    results.append(("a species' exclusive and early moves agree with its line's learnsets",
                    not wrong and {"exclusive", "early", "sooner"} <= seen, f"{wrong[:3]}; kinds {sorted(seen)}"))
    eevee = pokedex.line_moves(root, "SPECIES_EEVEE")
    results.append(("a species alone in its line has no tags, and one that evolves by stone always holds off",
                    pokedex.line_moves(root, "SPECIES_MEW") == {} and eevee
                    and all(n["hold"] for n in eevee.values() if n["kind"] != "taught"), f"Eevee {len(eevee)}"))


def check_borrowed_box(results):
    """Patch 23 (the Battle tab's Open in Calc, 2026-12-22): a calculator
    opened with borrow=1 keeps its box in memory, so a reading's box never
    lands on the player's own. The page flow was checked in headless Chrome."""
    root = model.repo_root()
    calc_dir = os.path.join(root, "tools", "oxide", "encounters", "calc")

    def read(*parts):
        return open(os.path.join(calc_dir, *parts), encoding="utf-8").read()
    page, js = read("index.html"), read("js", "oxide", "borrowed_box.js")
    results.append(("the borrowed box's script loads before every other script",
                    page.index("<script") == page.index('<script src="./js/oxide/borrowed_box.js"'), ""))
    results.append(("a borrowed box writes only the colour scheme to the real storage, and Sync and the Fight "
                    "button leave it alone",
                    js.count("real.setItem") == 1 and "real.removeItem" not in js and "real.clear" not in js
                    and "window.oxideBorrowed" in read("js", "oxide", "save_sync.js")
                    and "window.oxideBorrowed" in read("js", "oxide", "fight_button.js")
                    and "23. **`js/oxide/borrowed_box.js`" in read("VENDORED.md"), ""))


def check_move_sources(results):
    """The Moves tab says where a TM comes from (the usability review,
    2026-12-23): the reward table's placement, its split and its copies, and
    a machine's learner is tagged with the split it can first have the move."""
    from . import progression
    src = server.machine_sources()
    placed = [ln.split("\t") for ln in open(os.path.join(model.repo_root(), "docs", "oxide", "reward-placements.tsv"),
                                             encoding="utf-8") if re.match(r"ITEM_(TM|HM)\d+\t", ln)]
    results.append(("every TM and HM the reward table places has a source in words, with its split and copies",
                    len(src) == len({r[0] for r in placed}) > 90
                    and all(v["words"] and v["split"] and v["copies"] >= 1 and "  " not in v["words"] for v in src.values()),
                    f"{len(src)} machines"))
    d = server.move_detail("MOVE_EARTHQUAKE")
    rank = progression.split_index(model.load_sidecar())
    late = [l for l in d["learners"] if l["how"] == "machine" and l["first_split"]
            and rank[l["move_split"]] < max(rank[l["first_split"]], rank[d["machine_source"]["split"]])]
    results.append(("a machine's learner is tagged no earlier than its own first split or the TM's",
                    d["machine_source"]["kind"] == "mart" and not late
                    and any(l["move_split"] != l["first_split"] for l in d["learners"] if l["how"] == "machine"), ""))


def check_calc_tidy(results):
    """Patch 24 (the usability review, 2026-12-23): the calculator posts
    nothing to upstream's server, and upstream's leftovers are hidden. The
    send was reproduced in headless Chromium before the patch, with outbound
    requests blocked, and is gone after it."""
    root = model.repo_root()
    calc_dir = os.path.join(root, "tools", "oxide", "encounters", "calc")

    def read(*parts):
        return open(os.path.join(calc_dir, *parts), encoding="utf-8").read()
    js = read("js", "analytics", "index.js")
    post = js[js.index("async function postSnapshotToSupabase"):]
    results.append(("the calculator's analytics holds no upstream project or key, and its post returns "
                    "before any fetch",
                    'SUPABASE_PROJECT_REF = "";' in js and 'SUPABASE_ANON_KEY = "";' in js and "eyJ" not in js
                    and "return {" in post[:post.index("fetch(")], ""))
    page, css, tidy = read("index.html"), read("js", "oxide", "tidy.css"), read("js", "oxide", "tidy.js")
    results.append(("the tidy sheet loads after the skin and the tidy script after upstream's own, and the "
                    "emulator icon asks for no picture",
                    page.index("./oxide-skin.css") < page.index("./js/oxide/tidy.css")
                    and page.index("./js/oxide/save_sync.js") < page.index('<script src="./js/oxide/tidy.js"')
                    and "img/desmume.png" not in page, ""))
    results.append(("the romhack browser, the Discord link and the analytics switch are hidden, and the lists "
                    "are cut to the game's own",
                    all(x in css for x in ("#open-romhack-modal", "#romhack-browser-modal", "a.pokeweb-link",
                                           "#toggle-analytics"))
                    and "backup_data.includes" in tidy and "o.selected" in tidy
                    and "24. **`js/oxide/tidy.css`" in read("VENDORED.md"), ""))


def check_calc_odds(results):
    """Patch 25 (2026-12-27): View % asks the OxiDex for the game's own AI's
    odds, and stays open while the page is changed. calcodds.py's answers are
    test_linetester's to check."""
    calc_dir = os.path.join(model.repo_root(), "tools", "oxide", "encounters", "calc")

    def read(*parts):
        return open(os.path.join(calc_dir, *parts), encoding="utf-8").read()
    page, js = read("index.html"), read("js", "oxide", "ai_odds.js")
    ui = read("js", "calc_ui", "move_ai_preview", "platinum_ai_preview_ui.js")
    refresh = ui[ui.index("function refresh()"):ui.index("function normalizeEnabledArg")]
    closing = ui[ui.index('"mousedown.moveAiPreview"'):]
    hand = "root.OxideAiOdds && root.OxideAiOdds.on()"
    results.append(("the Calc's View % hands over to the game's own AI before upstream's evaluator runs, and a "
                    "click elsewhere leaves it open",
                    hand in refresh and refresh.index(hand) < refresh.index("PlatinumMoveAiPreview.evaluate(")
                    and hand in closing and closing.index(hand) < closing.index("closePreview();"), ""))
    fields = ("weather", "gravity", "wonderroom", "magicroom", "reflect", "lightScreen", "auroraVeil", "tailwind",
              "leechSeed", "spikes")
    missing = [f for f in fields if not re.search(r'(id|name)="%s[LR]?"' % f, page) or f not in js]
    results.append(("its script and sheet are loaded, and every field it reads is on the page",
                    "./js/oxide/ai_odds.js" in page and "./js/oxide/ai_odds.css" in page and not missing
                    and 'op: "odds"' in js and "25. **`js/oxide/ai_odds.js`" in read("VENDORED.md"), f"{missing}"))


def main():
    results = []
    scratch = tempfile.TemporaryDirectory()          # never the Test Trainer Ian has
    os.environ["OXIDEX_TEST_TRAINER"] = os.path.join(scratch.name, "test-trainer.json")
    for check in (check_species, check_delta, check_chart, check_moves_and_sprites,
                  check_captures, check_endpoints, check_canon, check_page,
                  check_weather_flag, check_qa_findings, check_moves_view, check_calculator,
                  check_calc_mechanics, check_trainer_sets, check_fight_button,
                  check_borrowed_box, check_calc_tidy, check_move_sources, check_dex_page,
                  check_line_moves, check_calc_odds):
        check(results)
    width = max(len(l) for l, _, _ in results)
    failed = 0
    for label, ok, note in results:
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:{width}}  {note}")
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
