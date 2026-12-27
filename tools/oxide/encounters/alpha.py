"""The alpha checklist (alpha readiness step 17; Ian, 2026-10-06): every zone
of the game in walking order, split by split, with what the player meets
there, for Ian to work through in the alpha run.

    PYTHONPATH=. python3 -m tools.oxide.encounters.alpha [--split Roark]

Ian's words: "when I get to Route 202, I should fight x mandatory trainers,
y optional trainers with z rewards, x hidden items, etc." A zone is a place
name as the game shows it on the map popup (every room of a town or a cave
counts under its name), and it appears once in each split it has something
in. Everything is read from the tree when the page loads, so the page
follows the later steps (the reward placements, the combed teams) with no
hand edits:

  trainers     the story bosses (tools/oxide/balance/fights.json) and every
               ordinary trainer the balance census places today
               (required.placements), with its role, reward and gauntlet
               section (docs/oxide/trainer-roles.tsv); each one's team from
               res/trainers/data. One is mandatory when the order of the
               story fights (run-order.json) lists it, as on the Live page
  pickups      item balls and hidden items, with the split the census's
               reach opens each in and the field move that opens it
  gifts        items an NPC script gives
  rewards      the reward table's placements (docs/oxide/reward-placements.tsv):
               a trainer's reward on its row, a ball or gift matched to the
               place it replaces, the shop and Game Corner TMs with their
               badge counts
  wild         the zone's encounter tables and scripted captures
  checks       the in-game checklist's items that belong to the zone

Read-only: nothing here writes the tree.
"""
import argparse
import collections
import csv
import functools
import io
import json
import os
import re

from . import dex, locations, model, scripted, trainers
from ..balance import data as bdata
from ..balance import required
from ..balance import splits as bsplits

SPLITS = list(bsplits.SPLITS)
TABLES = {"roles": "docs/oxide/trainer-roles.tsv",
          "rewards": "docs/oxide/reward-placements.tsv",
          "tms": "docs/oxide/tm-list.tsv"}
CHECKLIST = os.path.join("docs", "oxide", "ingame-checklist.md")
CHECK_ZONES = os.path.join("docs", "oxide", "encounters", "alpha-check-zones.json")
FIGHTS = os.path.join("tools", "oxide", "balance", "fights.json")
# The story fights in play order, each with what the game sets on its win.
RUN_ORDER = "docs/oxide/encounters/run-order.json"
HIDDEN_ITEM_SCRIPT = 8000

# Places the encounter sidecar gives no walking position, since they hold no
# wild table: each follows the place named, in that order where several
# follow one. A test fails on any zone with content and no position.
ZONE_AFTER = {
    "Trainers’ School": "Jubilife City",
    "Oreburgh City": "Oreburgh Gate",
    "Floaroma Meadow": "Floaroma Town",
    "Flower Shop": "Floaroma Town",
    "T.G. Eterna Bldg": "Eterna City",
    "Cycle Shop": "Eterna City",
    "Hearthome City": "Route 208",
    "Café": "Route 210",
    "Pokémon Day Care": "Solaceon Town",
    "Veilstone City": "Route 215",
    "Veilstone Store": "Veilstone City",
    "Game Corner": "Veilstone City",
    "Galactic HQ": "Veilstone City",
    "Pokémon Mansion": "Route 212",
    "Grand Lake": "Valor Lakefront",
    "Restaurant": "Valor Lakefront",
    "Valor Cavern": "Lake Valor",
    "Ironworks Hall": "Fuego Ironworks",
    "Fight Area": "Snowpoint City",
    "Survival Area": "Route 225",
    "Spear Pillar": "Mt. Coronet",
    "Distortion World": "Spear Pillar",
    "Battleground": "Route 225",
    "Battle Park": "Fight Area",
    "Fullmoon Island": "Canalave City",
    # Pal Park's lobby holds Byron's partner double (Ian, 2026-10-31) at the
    # end of Route 221.
    "Pal Park": "Route 221",
    "Mining Museum": "Oreburgh City",
    "Acuity Cavern": "Lake Acuity",
    "Iron Ruins": "Iron Island",
    "Iceberg Ruins": "Route 217",
    "Rock Peak Ruins": "Route 228",
}


# ---- sources -------------------------------------------------------------

def _tsv_text(root, rel):
    """(text, where): the working tree's copy, or (None, None)."""
    path = os.path.join(root, rel)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read(), "working tree"
    return None, None


@functools.lru_cache(maxsize=None)
def tables(root):
    """{name: (rows, where)} for the three balance tables, comment lines
    dropped. A table found nowhere is ([], None)."""
    out = {}
    for name, rel in TABLES.items():
        text, where = _tsv_text(root, rel)
        rows = list(csv.DictReader(io.StringIO("".join(
            l for l in (text or "").splitlines(True) if not l.startswith("#"))), delimiter="\t"))
        out[name] = (rows, where)
    return out


def _bare(header):
    return header[len("MAP_HEADER_"):] if header and header.startswith("MAP_HEADER_") else header


@functools.lru_cache(maxsize=None)
def run_order(root):
    """run-order.json's fights as one list, in play order, each with its
    split."""
    with open(os.path.join(root, RUN_ORDER), encoding="utf-8") as f:
        return [dict(x, split=s["split"]) for s in json.load(f)["splits"] for x in s["fights"]]


@functools.lru_cache(maxsize=None)
def mandatory(root):
    """The row keys of the fights the story makes the player take: a boss's
    key or a trainer's constant. run-order.json is the one home of that (it
    follows Ian's rule that a trainer who spins or walks is optional, and it
    covers the dungeons required.py cannot walk), so trainer-roles.tsv's
    "required" is not read here."""
    return frozenset(k for x in run_order(root) if not x.get("optional")
                     for k in ([x["boss"]] if "boss" in x else x["trainers"]))


@functools.lru_cache(maxsize=None)
def ordinary(root):
    """[row] for every trainer who is not a story boss, as trainer-roles.tsv
    has it (role, section, reward, reading), under the split the census gives
    today. A trainer the file has yet to hear of is added with no role. So are
    the partners the player also fights (Cheryl, Mira, Buck), whom the
    census leaves out as partners; their Battleground rematches are not.
    Nor is anyone the player can never meet (met_nowhere)."""
    with open(os.path.join(root, FIGHTS), encoding="utf-8") as f:
        bosses = {c for x in json.load(f)["fights"] for c in x["trainers"]}
    known = bdata.oxide_trainers()
    split = {known[i]["constant"]: p["split"] for i, p in required.placements().items()}
    maps = bsplits.trainer_maps()
    for i, t in known.items():
        if (t["stem"].startswith(required.PARTNER_STEMS) and "battleground" not in t["stem"]
                and t["party"] and maps.get(i)):
            split.setdefault(t["constant"], bsplits.trainer_split(i))
    rows = [dict(r, split=split.get(r["trainer_id"], r["split"])) for r in tables(root)["roles"][0]]
    listed = {r["trainer_id"] for r in rows}
    rows += [{"trainer_id": c, "split": s, "trainer": _trainer_name(root, c)}
             for c, s in sorted(split.items()) if c not in listed]
    nowhere = met_nowhere(root)
    return [r for r in rows if r["trainer_id"] not in bosses and r["split"] in SPLITS and r["trainer_id"] not in nowhere]


@functools.lru_cache(maxsize=None)
def met_nowhere(root):
    """The constants of the trainers no map the player can enter puts in a
    battle. The census still places three of them (2026-12-26): Camper Drew and
    Picnicker Cheyenne stand in Diamond and Pearl's Hearthome Gym, which no
    door leads to, and Beauty Lindsay is only named by Gardenia's script. It is
    left as it is, since the scorer's stored numbers rest on it."""
    from ..balance import gates
    maps = bsplits.trainer_maps()
    return frozenset(c for c, i in _trainer_ids(root).items()
                     if not any(gates.reachable_map(h) for h in maps.get(i, ())))


def zone_of(header):
    """The place name the game shows for a map header (with or without its
    prefix), or None."""
    try:
        return bsplits.location_name(_bare(header))
    except KeyError:
        return None


@functools.lru_cache(maxsize=None)
def _trainer_ids(root):
    from . import calc_trainers
    return calc_trainers._tables(root)["ids"]


def _stem(constant):
    return constant[len("TRAINER_"):].lower()


def _earliest_map(maps):
    return min(maps, key=lambda h: (SPLITS.index(bsplits.map_split(h)[0])
                                    if bsplits.map_split(h)[0] in SPLITS else len(SPLITS), h))


def trainer_map(root, constant):
    """The map a trainer is fought on: its sight trainer's or the script
    that battles it, the earliest by split; else a map whose script names
    it; else None."""
    tr = _trainer_ids(root).get(constant)
    if tr is None:
        return None
    for maps in (bsplits.trainer_maps().get(tr), bsplits.trainer_mentions().get(tr)):
        if maps:
            return "MAP_HEADER_" + _earliest_map(maps)
    return None


def team(root, constant):
    """[{species, label, level, item}] as the trainer's file has it."""
    try:
        data = trainers.load(root, _stem(constant))
    except (KeyError, FileNotFoundError):
        return []
    out = []
    for m in data.get("party") or []:
        sp = m.get("species")
        out.append({"species": sp, "label": dex.display_name(sp) if sp else "?",
                    "level": m.get("level"), "item": m.get("item")})
    return out


# Which player meets which version of a fight kept once per starter. The
# rival's constant names the player's starter (scripts_route_201.s:
# GetPlayerStarterSpecies, then TRAINER_RIVAL_ROUTE_201_TURTWIG for a
# Turtwig), Scorbunny holding Chimchar's slot in Oxide. Lucas and Dawn bring
# the starter weak to the player's (scripts_victory_road_1f.s: a Turtwig
# player meets Dawn's Empoleon), Dawn for a boy and Lucas for a girl.
RIVAL_SLOT_STARTER = {"TURTWIG": "SPECIES_TURTWIG", "CHIMCHAR": "SPECIES_SCORBUNNY",
                      "PIPLUP": "SPECIES_PIPLUP"}
COUNTERPART_LINE_STARTER = {"SPECIES_PIPLUP": "SPECIES_TURTWIG", "SPECIES_TURTWIG": "SPECIES_SCORBUNNY",
                            "SPECIES_CHIMCHAR": "SPECIES_PIPLUP"}
COUNTERPART_PLAYER_GENDER = {"Dawn": "male", "Lucas": "female"}


def version_for(root, constant, tag):
    """{"starter", "gender"}: the player a version of a fight is for, or
    None in a tag fight, whose teams are two opponents rather than versions."""
    if tag:
        return None
    last = constant.rsplit("_", 1)[-1]
    if last in RIVAL_SLOT_STARTER:
        return {"starter": RIVAL_SLOT_STARTER[last], "gender": None}
    try:
        who = trainers.load(root, _stem(constant)).get("name") or ""
    except (KeyError, FileNotFoundError):
        return None
    lines = {dex.line_of(root, m["species"]) for m in team(root, constant) if m["species"]}
    starter = next((s for base, s in COUNTERPART_LINE_STARTER.items()
                    if dex.line_of(root, base) in lines), None)
    return {"starter": starter, "gender": COUNTERPART_PLAYER_GENDER.get(who)}


@functools.lru_cache(maxsize=2)
def hidden_teams(root):
    """{trainer constant: its team's name} for a fight with hidden teams
    (fights.json's "hidden"): each save file meets one of them, and the
    player cannot tell which until the fight shows it (Cyrus 3)."""
    with open(os.path.join(root, FIGHTS), encoding="utf-8") as f:
        return {c: name for x in json.load(f)["fights"] for c, name in x.get("hidden", {}).items()}


def _variant_label(root, constant, tag):
    """What tells one of a fight's teams from the others: in a tag fight,
    the trainer ("Commander Mars"); in a fight kept once per starter, the
    player it is for ("if you chose Turtwig", "Dawn, if you chose Turtwig");
    in a fight with hidden teams, the team's name ("hidden team: Blades")."""
    if tag:
        return _trainer_name(root, constant)
    if constant in hidden_teams(root):
        return f"hidden team: {hidden_teams(root)[constant]}"
    who = version_for(root, constant, tag) or {}
    chose = f"if you chose {dex.display_name(who['starter'])}" if who.get("starter") else constant
    try:
        name = trainers.load(root, _stem(constant)).get("name") or ""
    except (KeyError, FileNotFoundError):
        name = ""
    return chose if constant.rsplit("_", 1)[-1] in RIVAL_SLOT_STARTER else f"{name}, {chose}"


def _trainer_name(root, constant):
    try:
        data = trainers.load(root, _stem(constant))
    except (KeyError, FileNotFoundError):
        return constant
    cls = (data.get("class") or "").replace("TRAINER_CLASS_", "").replace("_", " ").title()
    name = data.get("name") or ""
    # A named class already holds the name ("Commander Mars", "Leader Volkner").
    if name and name.lower() in cls.lower().split():
        return cls
    return f"{cls} {name}".strip() or constant


@functools.lru_cache(maxsize=None)
def _item_records(root):
    """{item constant: (its name, the move a TM or HM teaches)} from
    res/items/data, whose file names are the constants in lower case."""
    base = os.path.join(root, "res", "items", "data")
    out = {}
    for f in os.listdir(base):
        if f.endswith(".json"):
            with open(os.path.join(base, f), encoding="utf-8") as fh:
                d = json.load(fh)
            out["ITEM_" + f[:-5].upper()] = (d.get("name"), d.get("teachesMove"))
    return out


def item_label(root, item, tm_moves=None, moves=None):
    """An item as the game names it, a TM or HM with its move ("TM39 Rock
    Tomb"). `tm_moves` ({"TM39": MOVE_X}, the TM list's numbering) wins over
    the tree's for a reward-table TM, since the table and the list are drawn
    up together and the tree takes their numbering only when step 10 lands."""
    if not item:
        return None
    from . import pokedex
    name, move = _item_records(root).get(item, (None, None))
    m = re.fullmatch(r"ITEM_((?:TM|HM)\d+)", item)
    if m and tm_moves and tm_moves.get(m.group(1)):
        move = tm_moves[m.group(1)]
    name = name or item[len("ITEM_"):].replace("_", " ").title()
    if move:
        rec = (moves if moves is not None else pokedex.moves(root)).get(move)
        name += " " + (rec["name"] if rec else move[len("MOVE_"):].replace("_", " ").title())
    return name


# ---- the in-game checklist ------------------------------------------------

_TITLE = re.compile(r"\*\*(.+?)\*\*")


LIVE = "**(live)**"


def checklist_items(root):
    """[{key, title, done, live, section, text}] for every box in the
    checklist. An item's key is its bold title, else its first eight words
    ("(live)", which marks a check an agent reads over the GDB stub, is not a
    title), so a wording change later in the item keeps its mapping; a key
    met twice gets its count after it."""
    with open(os.path.join(root, CHECKLIST), encoding="utf-8") as f:
        text = f.read()
    out, section, seen = [], "", collections.Counter()
    nxt = re.compile(r"^(- \[|#)", re.M)
    for m in re.finditer(r"^## (.+)$|^- \[( |x)\] ", text, re.M):
        if m.group(1):
            section = m.group(1).strip()
            continue
        end = nxt.search(text, m.end())
        body = " ".join(text[m.end(): end.start() if end else len(text)].split())
        live = body.startswith(LIVE)
        if live:
            body = body[len(LIVE):].strip()
        title = _TITLE.match(body)
        key = title.group(1).strip() if title else " ".join(body.split()[:8])
        seen[key] += 1
        if seen[key] > 1:
            key = f"{key} ({seen[key]})"
        first, rest = first_sentence(body)
        out.append({"key": key, "done": m.group(2) == "x", "live": live,
                    "section": section, "text": body, "first": first, "rest": rest})
    return out


# A full stop that ends a sentence: after a word that is not one of the
# checklist's abbreviations, and before a capital, a backtick, a bracket or
# the end. "Lv. 16", "vs. Roark" and "e.g." do not end one.
_ABBREV = ("Lv", "vs", "e.g", "i.e", "Mt", "No", "St", "Dr", "Mr", "Jr")
_END = re.compile(r"([.!?])(\*\*)?(?=\s+[A-Z`(\[*\"]|\s*$)")


def first_sentence(text):
    """(the item's whole first sentence, the rest), Markdown left in."""
    for m in _END.finditer(text):
        word = re.search(r"([\w.]+)$", text[:m.start()])
        if word and word.group(1).lower() in {a.lower() for a in _ABBREV}:
            continue
        cut = m.end()
        return text[:cut].strip(), text[cut:].strip()
    return text.strip(), ""


@functools.lru_cache(maxsize=None)
def _check_overrides(root):
    path = os.path.join(root, CHECK_ZONES)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return {k: v for k, v in json.load(f)["overrides"].items() if not k.startswith("_")}


ANYWHERE = ("anywhere", None)


def check_names(first_split, trainer_places):
    """{a name a checklist item may use: (zone, split)}: every zone's own
    name and a town's or city's bare name ("Sandgem") at the zone's first
    split, and every trainer's and boss's name ("Camper Zackary",
    "Volkner") at the trainer's own zone and split."""
    out = {}
    for z, s in first_split.items():
        out[z] = (z, s)
        for tail in (" Town", " City"):
            if z.endswith(tail):
                out.setdefault(z[: -len(tail)], (z, s))
    for name, place in trainer_places.items():
        out.setdefault(name, place)
    return out


def check_zone(item, names, overrides, first_split):
    """(zone, split) for a checklist item: the override file's (a zone, or
    "zone|split" for a later visit), else the place of the first name the
    item's text uses (the longer name wins at one place, so "Route 210" is
    not read as "Route 21"), else ANYWHERE."""
    if item["key"] in overrides:
        zone, _bar, split = overrides[item["key"]].partition("|")
        return (zone, split or first_split.get(zone)) if zone != "anywhere" else ANYWHERE
    # One pattern of every name, longest first, so the leftmost match is the
    # first name the text uses and, at one place, the longest.
    pattern = names.get("\0pattern")
    if pattern is None:
        pattern = re.compile(r"(?<![\w])(" + "|".join(
            re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")(?![\w])")
        names["\0pattern"] = pattern
    hit = pattern.search(item["text"])
    return names[hit.group(1)] if hit else ANYWHERE


# ---- building the page ----------------------------------------------------

def _wild(root):
    """[(split, zone, row)] for every encounter table a header uses, under
    its land split, or its water split when it has no grass."""
    sc = (model.load_sidecar() or {}).get("areas") or {}
    names = locations.label_names(root)
    out = []
    for a in model.load_all():
        uses = locations.header_uses(root).get(a.name)
        if not uses:
            continue
        e = sc.get(a.name) or {}
        split = e.get("split") if a.land_active else (e.get("water_split") or e.get("split"))
        if split not in SPLITS:
            continue
        zone = names.get(uses[0][1], uses[0][1])
        species = []
        for k in ("land", *[k for k in a.kinds_present() if k != "land"]):
            for sp, *_ in (a.kind_slots(k) if k != "land" or a.land_active else []):
                if sp not in species:
                    species.append(sp)
        out.append((split, zone, {"area": a.name, "label": _area_label(a.name),
                                  "kinds": a.kinds_present() if not a.land_active
                                  else ["land"] + [k for k in a.kinds_present() if k != "land"],
                                  "species": [dex.display_name(s) for s in species],
                                  "species_ids": species}))
    return out


@functools.lru_cache(maxsize=None)
def _script_headers():
    """{script file stem: the first map header that runs it}."""
    out = {}
    for h, fields in sorted(bsplits.headers().items()):
        stem = fields.get("scriptsArchiveID")
        if stem:
            out.setdefault(stem, h)
    return out


def scripted_zone(s):
    """Where a scripted capture is handed over: the zone of the map whose
    script gives it (Cynthia's egg is Eterna City's, though it counts where
    it hatches), else its capture area, else its label."""
    stem = ((s.get("from") or {}).get("file") or "")
    header = _script_headers().get(stem[:-2] if stem.endswith(".s") else stem)
    return (zone_of(header) if header else None) or s.get("capture_area") or s.get("label")


def _area_label(name):
    from . import server
    return server._area_label(name)


def build(root=None):
    """The whole checklist: {"splits": [{split, cap, zones: [...]}],
    "sources": {...}, "unplaced": [...]}. Each zone holds trainers,
    gauntlets, pickups, gifts, shop, wild, scripted and checks."""
    root = root or model.repo_root()
    tabs = tables(root)
    roles_from = tabs["roles"][1]
    must = mandatory(root)
    tm_moves = {r["tm"]: r["move"] for r in tabs["tms"][0] if r.get("tm")}
    # The move table once per build: each label would otherwise check every
    # move file for a change.
    from . import pokedex
    all_moves = pokedex.moves(root)
    tree_label = functools.partial(item_label, root, moves=all_moves)
    table_label = functools.partial(item_label, root, tm_moves=tm_moves, moves=all_moves)
    rewards, rewards_from = tabs["rewards"]
    caps = trainers.caps()
    zones = collections.defaultdict(lambda: collections.defaultdict(list))   # (split, zone) -> kind -> rows
    unplaced = []

    def put(split, zone, kind, row):
        if split not in SPLITS or not zone:
            unplaced.append({"kind": kind, "split": split, "zone": zone, "row": row})
            return
        zones[(split, zone)][kind].append(row)

    # Trainer rewards from the reward table, by trainer.
    reward_of = collections.defaultdict(list)
    for r in rewards:
        if r.get("kind") == "trainer" and r.get("trainer_id"):
            reward_of[r["trainer_id"]].append({"item": r["reward"], "label": table_label(r["reward"]),
                                               "copies": int(r.get("copies") or 1)})

    # The story bosses, one row a fight; a rival fight's three starter
    # variants are one row, each variant's team kept.
    with open(os.path.join(root, FIGHTS), encoding="utf-8") as f:
        fights = json.load(f)["fights"]
    for fight in fights:
        consts = [c for c in fight["trainers"] if c in _trainer_ids(root)]
        if not consts:
            continue
        header = next((h for h in (trainer_map(root, c) for c in consts) if h), None)
        put(fight["split"], zone_of(header), "trainers", {
            "key": fight["key"], "name": fight["label"], "kind": "boss",
            "required": fight["key"] in must,
            "constants": consts, "map": header, "tag": bool(fight.get("tag")),
            "teams": [{"constant": c, "team": team(root, c),
                       "label": _variant_label(root, c, bool(fight.get("tag"))),
                       "for": version_for(root, c, bool(fight.get("tag")))} for c in consts],
            "rewards": [x for c in consts for x in reward_of.get(c, [])], "rated": True})

    # Every ordinary trainer the census places.
    for r in ordinary(root):
        c = r["trainer_id"]
        header = r.get("map") or trainer_map(root, c)
        role = r.get("role") or "none"
        # A trainer the table plans and the main track has yet to create
        # (step 10's Game Corner challenger) has no file and no team yet.
        planned = not os.path.exists(trainers.path_of(root, _stem(c)))
        name = r.get("trainer") or ""
        if planned or not name or name.startswith("new"):
            name = c[len("TRAINER_"):].replace("_", " ").title() if planned else _trainer_name(root, c)
        put(r["split"], zone_of(header), "trainers", {
            "key": c, "name": name, "planned": planned,
            "kind": "gauntlet" if role == "gauntlet" else "trainer",
            "required": c in must, "constants": [c], "map": header,
            "section": r.get("section") or None, "role": role,
            "teams": [{"constant": c, "team": team(root, c)}],
            "rewards": reward_of.get(c, []), "rated": role == "gauntlet",
            "reading": r.get("reading") or None})

    # Balls and hidden items, each with its pickup flag.
    flags = bsplits.flag_values()
    for key, (row, maps) in bsplits.pickups().items():
        split, header, item, how, needs = row
        if needs == "closed map":
            continue   # on a map no usable warp leads into: nothing to pick up
        if how == "hidden":
            flag = flags["HIDDEN_ITEM_FLAGS_START"] + key - HIDDEN_ITEM_SCRIPT
            flag_name = None
        else:
            flag_name = key if isinstance(key, str) else None
            flag = flags.get(flag_name) if flag_name else None
        put(split, zone_of(header), "pickups", {
            "item": item, "label": tree_label(item), "how": how, "needs": needs,
            "map": "MAP_HEADER_" + header,
            "flag": flag, "flag_name": flag_name, "placed": None})

    # Items NPC scripts give. A gift the census gives no split cannot be
    # had (a closed map, or a line no path reaches; splits.gifts).
    for split, header, item in bsplits.gifts():
        if split is None:
            continue
        put(split, zone_of(header), "gifts", {"item": item, "label": tree_label(item),
                                              "map": "MAP_HEADER_" + header, "placed": None})

    # The reward table: balls and gifts matched to the place they replace
    # (or, once step 10 has placed them, to the place that holds them),
    # shop and Game Corner TMs listed with their badge counts.
    for r in rewards:
        kind = r.get("kind")
        if kind == "trainer":
            continue
        zone, split = zone_of(r.get("map")), r.get("split")
        reward = {"item": r["reward"], "label": table_label(r["reward"]), "copies": int(r.get("copies") or 1),
                  "badges": int(r["badges"]) if (r.get("badges") or "").isdigit() else None,
                  "replaces": r.get("replaces") or None, "note": r.get("note") or ""}
        if kind in ("mart", "prize"):
            # A slot the table drops (ITEM_NONE: the Game Corner's held-item
            # prizes, Ian, 2026-10-06) sells nothing, so nothing is listed.
            if r["reward"] != "ITEM_NONE":
                put(split, zone, "shop", dict(reward, kind=kind))
            continue
        # A hidden item is a pickup like a ball (Pastoria's Ability Capsule,
        # 2026-10-13); only a gift an NPC script gives goes with the gifts.
        bucket = "pickups" if kind in ("ball", "hidden") else "gifts"
        rows = [x for z in [zones.get((s, zone)) for s in SPLITS] if z for x in z[bucket]
                if x["map"] == r.get("map") and x["placed"] is None]
        hit = next((x for x in rows if x["item"] == r["reward"]), None) \
            or next((x for x in rows if x["item"] == r.get("replaces")), None)
        if hit:
            hit["placed"] = reward
        else:
            put(split, zone, bucket, {"item": None, "label": None, "how": kind, "needs": None, "map": r.get("map"),
                                      "flag": None, "flag_name": None, "placed": reward})

    for split, zone, row in _wild(root):
        put(split, zone, "wild", row)
    for s in scripted.load(root):
        put(s.get("split"), scripted_zone(s), "scripted", {
            "label": s["label"], "kind": s["kind"], "pool": [dex.display_name(x) for x in s["pool"]],
            "pool_ids": list(s["pool"]),
            "level": s.get("level"), "planned": bool(s.get("planned"))})

    # The checklist's items, by zone; "anywhere" sits before the first split.
    first_split = {}
    for s, z in sorted(zones, key=lambda k: SPLITS.index(k[0])):
        first_split.setdefault(z, s)
    trainer_places = {}
    for (s, z), kinds in sorted(zones.items(), key=lambda kv: SPLITS.index(kv[0][0])):
        for t in kinds.get("trainers", []):
            trainer_places.setdefault(t["name"], (z, s))
    names = check_names(first_split, trainer_places)
    overrides = _check_overrides(root)
    anywhere = []
    for item in checklist_items(root):
        z, s = check_zone(item, names, overrides, first_split)
        item = dict(item, zone=z, split=s)
        if (s, z) not in zones:
            anywhere.append(item)
            continue
        zones[(s, z)]["checks"].append(item)

    order = zone_order(root)
    out = []
    for split in SPLITS:
        zs = [z for s, z in zones if s == split]
        zs.sort(key=lambda z: (order.get(z, 1e9), z))
        out.append({"split": split, "cap": caps.get(split),
                    "zones": [dict(_zone_view(z, zones[(split, z)]), order=order.get(z)) for z in zs]})
    return {"splits": out, "anywhere": anywhere, "unplaced": unplaced,
            "sources": {"roles": roles_from, "rewards": rewards_from}}


def tick_targets(root):
    """What the save can tick, under the page's own keys: {"trainers": {row
    key: [flag ids]}, "pickups": [flag ids]}. A trainer's flag is
    TRAINER_DEFEATED_FLAGS_START plus its id; a fight kept once per starter
    is beaten when any of its variants is."""
    from . import savefile
    start = savefile._vars_layout()["values"]["TRAINER_DEFEATED_FLAGS_START"]
    ids = _trainer_ids(root)
    with open(os.path.join(root, FIGHTS), encoding="utf-8") as f:
        fights = json.load(f)["fights"]
    out = {}
    for fight in fights:
        consts = [c for c in fight["trainers"] if c in ids]
        if consts:
            out[fight["key"]] = [start + ids[c] for c in consts]
    for r in ordinary(root):
        c = r["trainer_id"]
        if c in ids:
            out[c] = [start + ids[c]]
    flags = bsplits.flag_values()
    pickups = []
    for key, (row, _maps) in bsplits.pickups().items():
        if row[3] == "hidden":
            pickups.append(flags["HIDDEN_ITEM_FLAGS_START"] + key - HIDDEN_ITEM_SCRIPT)
        elif isinstance(key, str) and key in flags:
            pickups.append(flags[key])
    return {"trainers": out, "pickups": pickups}


def win_markers(root):
    """{row key: what the game sets on the win}, from run-order.json, for the
    battles a map's script starts: the game sets a trainer's own flag only
    when the player walked into their sight, so a gym leader's never is
    (findings log, 2026-12-22)."""
    return {key: x["won"] for x in run_order(root) if x.get("won")
            for key in ([x["boss"]] if "boss" in x else x["trainers"])}


def ticks(root, data):
    """{"trainers": {row key: beaten}, "pickups": {flag id: picked up}} from
    a save's bytes. A trainer is beaten by their own flag or by the sign
    their fight's script leaves."""
    from . import savefile
    want = tick_targets(root)
    every = {n for nums in want["trainers"].values() for n in nums} | set(want["pickups"])
    got, won = savefile.flags_set(data, every), savefile.markers_set(data, win_markers(root))
    return {"trainers": {k: k in won or any(n in got for n in nums) for k, nums in want["trainers"].items()},
            "pickups": {str(n): n in got for n in want["pickups"]}}


def _zone_view(zone, kinds):
    trainers_ = kinds.get("trainers", [])
    return {
        "zone": zone,
        "trainers": [t for t in trainers_ if t["kind"] != "gauntlet"],
        "gauntlets": _sections(t for t in trainers_ if t["kind"] == "gauntlet"),
        "pickups": kinds.get("pickups", []),
        "gifts": kinds.get("gifts", []),
        "shop": kinds.get("shop", []),
        "wild": kinds.get("wild", []),
        "scripted": kinds.get("scripted", []),
        "checks": kinds.get("checks", []),
        "counts": counts(kinds),
    }


def _sections(rows):
    by = collections.OrderedDict()
    for t in rows:
        by.setdefault(t.get("section") or "?", []).append(t)
    return [{"section": k, "trainers": v} for k, v in by.items()]


def counts(kinds):
    """What a zone's header line says: the numbers Ian checks off."""
    tr = kinds.get("trainers", [])
    pk = kinds.get("pickups", [])
    return {
        "mandatory": sum(1 for t in tr if t["required"] and t["kind"] != "gauntlet"),
        "optional": sum(1 for t in tr if not t["required"] and t["kind"] != "gauntlet"),
        "rewards": sum(1 for t in tr if t["rewards"]),
        "gauntlet": sum(1 for t in tr if t["kind"] == "gauntlet"),
        "balls": sum(1 for p in pk if p["how"] == "ball"),
        "hidden": sum(1 for p in pk if p["how"] == "hidden"),
        "gifts": len(kinds.get("gifts", [])),
        "shop": len(kinds.get("shop", [])),
        "wild": len(kinds.get("wild", [])),
        "checks": len(kinds.get("checks", [])),
    }


@functools.lru_cache(maxsize=None)
def zone_order(root):
    """{zone: position}: the earliest sidecar order among the zone's tables,
    and for a place with no table, just after the place ZONE_AFTER names."""
    sc = (model.load_sidecar() or {}).get("areas") or {}
    names = locations.label_names(root)
    out = {}
    for stem, uses in locations.header_uses(root).items():
        o = (sc.get(stem) or {}).get("order")
        if o is None:
            continue
        for _h, lab in uses:
            z = names.get(lab, lab)
            out[z] = min(out.get(z, o), o)
    pending = dict(ZONE_AFTER)
    for _ in range(len(pending) + 1):
        for z, after in list(pending.items()):
            if after in out:
                n = sum(1 for x, a in ZONE_AFTER.items() if a == after and x in out and x != after)
                out[z] = out[after] + 0.01 * (n + 1)
                del pending[z]
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--split")
    args = p.parse_args(argv)
    data = build()
    for s in data["splits"]:
        if args.split and s["split"] != args.split:
            continue
        print(f"== {s['split']} (cap {s['cap']})")
        for z in s["zones"]:
            c = z["counts"]
            print(f"  {z['zone']:24} {c['mandatory']} mandatory, {c['optional']} optional "
                  f"({c['rewards']} rewards), {c['gauntlet']} gauntlet, {c['balls']} balls, "
                  f"{c['hidden']} hidden, {c['gifts']} gifts, {c['shop']} shop, "
                  f"{c['wild']} tables, {c['checks']} checks")
    print(f"unplaced: {len(data['unplaced'])}; anywhere checks: {len(data['anywhere'])}; "
          f"sources {data['sources']}")


if __name__ == "__main__":
    main()
