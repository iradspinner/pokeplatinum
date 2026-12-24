"""B3: the player's side at each split.

    PYTHONPATH=. python3 -m tools.oxide.balance.pool [split]

For each split, every species the player can own by its end, each at the
split's cap with average IVs (15), no EVs (Oxide gives none from battling)
and a neutral nature, holding the best attacking item the player can have by
then and knowing every damaging move it can know by then. That is the plan's
"player's side": what a nuzlocke could bring, not what one run does bring.

Where each piece comes from:

- Species. The encounter tables the game rolls, each counted from its own
  split (the encounter design's), for land, the day and night slots, and
  water, which also waits for the rod or for Surf. A land table with
  land_rate 0, or a water kind with no rate, is never rolled and is skipped. Honey trees have one table per badge
  count, and each table's species count from its own split (Gardenia's,
  where the first Honey is, for the first). The scripted sources are
  docs/oxide/pokemon-sources.csv (starters, gifts, trades, statics, fossils,
  roamers), each at its location's split, and left out when its level is
  above that split's cap; then the encounter tool's scripted sources for
  species that file places nowhere, at the tool's split (the fossils, and
  Acuity Cavern's legendary draw). Swarms, the Poke Radar, the GBA slots and the
  Trophy Garden dailies are never used (Ian, 2026-09-21), and the Great
  Marsh lookout's daily Pokemon are cut (Ian, 2026-09-30), so they are not
  sources. Then every evolution reachable at the cap: one that needs an
  item (a stone, or an item held on level-up) from the split that item is
  first in reach, a wild Pokemon's held item included; the rest by the
  encounter tool's own rule (evolve.py), a level, or its judged level for
  friendship and the like.
- Moves. Ian's capture rule (2026-09-27): caught as itself or as an
  earlier stage at a level it is found at, a Pokemon knows its four moves at
  capture, then what each stage learns by level-up up to the cap, a later
  stage from the level it evolves at. Waiting to evolve is allowed, so each
  stage's moves run to the cap. A move only the relearner could teach (one
  below the catch level, or an evolved stage's level-1 list) is left out.
  Then the TMs and HMs the player has by then (B1d's item map) and the
  tutors whose house is reachable by then. Egg moves are left out.
- The item. The strongest general damage item the split offers, among the
  Choice items, Life Orb, Expert Belt, the type boosters and plates, and
  Muscle Band and Wise Glasses (best_item says how it picks).
- The ability is the species' first.

The caps are the closing bosses' aces in the tree, as B2 reads them
(Maylene 39, the League 78).
"""
import collections
import csv
import functools
import json
import os
import re
import sys

from ..encounters import audit, calc_export, calc_trainers, canon, evolve, model, pokedex, progression, scripted
from . import data, splits

SPLITS = [s for s in splits.SPLITS if s != "Post"]   # post-game has no cap
AVERAGE_IV = 15
CLOSING = {"Roark": "roark", "Gardenia": "gardenia", "Fantina": "fantina",
           "Maylene": "maylene", "Wake": "wake", "Byron": "byron",
           "Candice": "candice", "HQ": "cyrus_2", "Galactic": "cyrus_3", "Volkner": "volkner", "Barry": "barry_6",
           "League": "cynthia"}
LAND_KEYS = ("land_encounters", "day", "night")
HONEY_SPLIT = "Gardenia"
SOURCES = os.path.join(data.ROOT, "docs", "oxide", "pokemon-sources.csv")
TUTOR_MAPS = {"TUTOR_LOCATION_ROUTE_212": "ROUTE_212_HOUSE",
              "TUTOR_LOCATION_SNOWPOINT_CITY": "SNOWPOINT_CITY_EAST_HOUSE",
              "TUTOR_LOCATION_SURVIVAL_AREA": "SURVIVAL_AREA_NORTH_HOUSE"}

# Held items that raise damage, by calculator name. A type booster and its
# plate do the same in Generation 4, so either counts.
TYPE_ITEMS = {
    "Normal": ["Silk Scarf"], "Fighting": ["Black Belt", "Fist Plate"],
    "Flying": ["Sharp Beak", "Sky Plate"], "Poison": ["Poison Barb", "Toxic Plate"],
    "Ground": ["Soft Sand", "Earth Plate"], "Rock": ["Hard Stone", "Stone Plate", "Rock Incense"],
    "Bug": ["Silver Powder", "Insect Plate"], "Ghost": ["Spell Tag", "Spooky Plate"],
    "Steel": ["Metal Coat", "Iron Plate"], "Fire": ["Charcoal", "Flame Plate"],
    "Water": ["Mystic Water", "Splash Plate", "Sea Incense", "Wave Incense"],
    "Grass": ["Miracle Seed", "Meadow Plate", "Rose Incense"],
    "Electric": ["Magnet", "Zap Plate"], "Psychic": ["Twisted Spoon", "Mind Plate", "Odd Incense"],
    "Ice": ["Never-Melt Ice", "Icicle Plate"], "Dragon": ["Dragon Fang", "Draco Plate"],
    "Dark": ["Black Glasses", "Dread Plate"],
}


def split_index(split):
    return SPLITS.index(split) if split in SPLITS else len(SPLITS)


def later(*names):
    """The latest of some splits, or None if any is unknown."""
    if any(n not in SPLITS for n in names):
        return None
    return max(names, key=split_index)


@functools.lru_cache(maxsize=None)
def caps():
    """{split: cap}, Ian's caps as fights.json records them. They were each
    split's closing boss's ace until the Galactic split (2026-09-25) set
    Galactic at 64 and raised Volkner to 68 ahead of the trainers."""
    return {s: c for s, c in data.fights()["caps"].items() if not s.startswith("_")}


def closing_aces():
    """{split: the ace level of its closing boss in the tree}."""
    by_key = {f["key"]: f for f in data.fights()["fights"]}
    out = {}
    for split, key in CLOSING.items():
        parties = [t["party"] for t in data.fight_trainers("oxide", by_key[key])]
        out[split] = max(m["level"] for p in parties for m in p)
    return out


@functools.lru_cache(maxsize=None)
def _location_splits():
    """{location name: its earliest split} over every map with that name."""
    out = {}
    for header in splits.headers():
        name, split = splits.location_name(header), splits.map_split(header)[0]
        if name and split in SPLITS:
            if name not in out or split_index(split) < split_index(out[name]):
                out[name] = split
    return out


def _source_level(text):
    """A scripted source's level: a number, the low end of a range ("10-14"),
    or 1 when the level is the traded Pokemon's own and so can be low."""
    lo = text.split("-")[0].strip()
    return int(lo) if lo.isdigit() else 1


@functools.lru_cache(maxsize=None)
def catches():
    """{species constant: [(split, level, how)]}: every place each species is
    caught or received before any evolution, and the level it comes at
    there. Only tables the game rolls count: a land table with land_rate 0,
    or a water kind with no rate, carries slots the game never reaches."""
    sidecar = model.load_sidecar() or {}
    area_split = progression.split_of(sidecar)
    entries = sidecar.get("areas") or {}
    out = collections.defaultdict(list)

    def offer(species, split, level, how):
        if split in SPLITS:
            out[species].append((split, level, how))

    for area in model.load_all():
        split = area_split.get(area.name)
        if not split:
            continue
        if area.land_active:
            slots = area.slots
            for sp, lv in slots:
                offer(sp, split, lv, "wild")
            # The day and night species take the third and fourth slots' levels.
            for key in ("day", "night"):
                for j, sp in enumerate(area.data.get(key) or []):
                    if sp and sp != "SPECIES_NONE":
                        offer(sp, split, slots[2 + min(j, 1)][1], "wild")
        water = (entries.get(area.name) or {}).get("water_split") or split
        for kind in ("surf", "old_rod", "good_rod", "super_rod"):
            if not area.kind_rate(kind):
                continue
            arrives = later(water, progression.rod_split(sidecar, kind))
            for sp, lo, _hi in area.kind_slots(kind):
                if sp != "SPECIES_NONE":
                    offer(sp, arrives, lo, kind)
    # Honey trees: one table per badge count, each opening in the split the
    # encounter design gives it. A table from before the split tables (the
    # vanilla format) has no split and opens with the first Honey, in
    # Gardenia's.
    for table in model.honey_tree_tables():
        for key in (*model.HONEY_TREE_KEYS, "rare"):
            for sp in table.get(key) or []:
                offer(sp, table.get("split") or HONEY_SPLIT, table.get("level_min") or 1, "honey")
    locs = _location_splits()
    cap = caps()
    from_file = set()
    with open(SOURCES, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["method"].startswith("great marsh daily"):
                continue
            split = locs.get(row["location"])
            level = _source_level(row["level"])
            if split and cap.get(split) and level <= cap[split]:
                offer(row["species"], split, level, row["method"])
                from_file.add(row["species"])
    for species, split, level, how in _tool_sources():
        if species not in from_file:
            offer(species, split, level, how)
    return dict(out)


def _tool_sources():
    """[(species, split, level, kind)] for the encounter tool's scripted
    sources (scripted.json), which carry the split the encounter design
    gives each. The sources file places some of them nowhere: the Mining
    Museum's fossils sit in Roark's split, under their level, and Fullmoon
    Island is post-game. The tool has the three fossils left in the game in
    Fantina's split, and Acuity Cavern's legendary, one of Articuno,
    Cresselia or Pheromosa drawn at a new game, at level 50 in Volkner's.
    Every species a run can draw counts, as every catch does here. A draw
    held back (the roamer's since 2026-09-27), a source only planned and
    not yet scripted (Thorton's starter gift was one until 2026-10-31), and
    eggs, which the sources file already gives, do not."""
    live = {d["species"] for d in audit.pool_draws(data.ROOT)}
    out = []
    for src in scripted.load(data.ROOT):
        if src["kind"] == "egg" or src.get("planned") or src.get("split") not in SPLITS \
                or not isinstance(src.get("level"), int):
            continue
        for species in src.get("pool") or []:
            if src["pick"] != "legendary_pool" or species in live:
                out.append((species, src["split"], src["level"], src["kind"]))
    return out


@functools.lru_cache(maxsize=None)
def caught():
    """{species constant: (split, how)}: the first split each species can be
    caught or received in, before any evolution."""
    first = {}
    for sp, rows in catches().items():
        for split, _level, how in rows:
            if sp not in first or split_index(split) < split_index(first[sp][0]):
                first[sp] = (split, how)
    return first


@functools.lru_cache(maxsize=None)
def pre_evolutions():
    """{species: [its earlier stages]}, from every species' evolutions."""
    parent = {}
    for sp in pokedex.species_list(data.ROOT):
        for _need, _item, target in evolutions(sp):
            parent.setdefault(target, sp)
    out = {}
    for sp in pokedex.species_list(data.ROOT):
        chain, cur = [], parent.get(sp)
        while cur and cur not in chain and cur != sp:
            chain.append(cur)
            cur = parent.get(cur)
        out[sp] = chain
    return out


@functools.lru_cache(maxsize=None)
def evolution_items_first():
    """{item constant: the first split the player can have it in}, for the
    items an evolution needs: the player's own items, and a wild Pokemon's
    held item from the split its holder is first caught in, since a catch or
    Thief takes it (Seadra's Dragon Scale, Clamperl's Deep Sea Scale)."""
    first = dict(_items_first())
    # A place evolution's stand-in item: the first split any of its maps opens in.
    for method, headers in place_maps().items():
        reached = [splits.map_split(h)[0] for h in headers if h in splits.headers()]
        reached = [s for s in reached if s in SPLITS]
        if reached:
            first[place_item(method)] = min(reached, key=split_index)
    for sp, (split, _how) in caught().items():
        rec = pokedex.load(data.ROOT, sp) or {}
        for item in (rec.get("held_items") or {}).values():
            if not item or item == "ITEM_NONE" or split not in SPLITS:
                continue
            if item not in first or split_index(split) < split_index(first[item]):
                first[item] = split
    return first


@functools.lru_cache(maxsize=None)
def place_maps():
    """{place evolution method: [map header]}: the engine's own table of the
    maps where a level-up evolves by place (src/map_header.c), the Moss Rock
    in Eterna Forest, the Ice Rock on Route 217 and Mt. Coronet's field."""
    with open(os.path.join(data.ROOT, "src", "map_header.c"), encoding="utf-8") as f:
        text = f.read()
    body = text[text.index("mapEvolutionMethods[]"):]
    body = body[:body.index("};")]
    names = re.findall(r"MAP_HEADER_(\w+)\s*,\s*EVO_(\w+)", body)
    out = collections.defaultdict(list)
    for header, method in names:
        out[method].append(header)
    return dict(out)


def place_item(method):
    """The stand-in item a place evolution is read as: the place, reached."""
    return "PLACE_" + method.replace("LEVEL_", "")


@functools.lru_cache(maxsize=None)
def known_move_levels(species):
    """{target: the level the stage first learns the move its evolution
    needs}, by its own level-up list from level 2 (an evolved stage never
    learns its level-1 entries, so Piloswine's AncientPower 1 does not
    count; its 33 does)."""
    raw = pokedex._read(data.ROOT, f"res/pokemon/{pokedex.folder_of(species)}/data.json") or {}
    lst = (raw.get("learnset") or {}).get("by_level") or []
    out = {}
    for entry in raw.get("evolutions") or []:
        if entry and entry[0] == "EVO_LEVEL_KNOW_MOVE":
            mv = next((x for x in entry if isinstance(x, str) and x.startswith("MOVE_")), None)
            into = [x for x in entry if isinstance(x, str) and x.startswith("SPECIES_")]
            levels = [lv for lv, m in lst if m == mv and lv >= 2]
            if into and levels:
                out[into[-1]] = min(levels)
    return out


@functools.lru_cache(maxsize=None)
def evolutions(species):
    """[(level, item, target)] out of one stage for the player's side: an
    evolution that needs an item (a stone, or a held item on level-up) takes
    none of the encounter tool's judged level, only the item, since the player
    can use it at any level once it is in reach. One by place (the Moss Rock,
    the Ice Rock, Mt. Coronet's field) is read the same way, its place as the
    item; one that needs a known move comes the level after the stage learns
    it by level-up (2026-10-06: Leafeon at the Moss Rock once Bebe's Eevee
    arrives at 20, Sylveon once Eevee knows Charm, not the judged 30 and 32).
    The rest keep the encounter tool's rule (evolve.py), whose judged levels
    place wild stages."""
    items = {}
    for evo in (pokedex.load(data.ROOT, species) or {}).get("evolutions", []):
        if evo["item"] and evo["into"]:
            items.setdefault(evo["into"], "ITEM_" + evo["item"])
        elif evo["into"] and evo["method"] in place_maps():
            items.setdefault(evo["into"], place_item(evo["method"]))
    know = known_move_levels(species)
    out = [(1 if target in items else know[target] + 1 if target in know else need,
            items.get(target), target)
           for need, target in evolve.evolutions(data.ROOT, species)]
    # The encounter tool keeps only a stage's level evolutions when it has
    # any, which is right for placing wild stages; the player can use the
    # item as well (Kirlia's Dawn Stone to Gallade, Wooper's Poison Barb to
    # Clodsire, Goomy's Metal Coat to Hisuian Sliggoo).
    seen = {target for _n, _i, target in out}
    for target, item in items.items():
        if target not in seen and not target.startswith(species + "_"):
            out.append((1, item, target))
    return out


def reachable(level, item, split):
    """Whether an evolution is open by a split's end: its item in reach, or
    its level at or under the cap."""
    if item:
        first = evolution_items_first().get(item)
        return first is not None and split_index(first) <= split_index(split)
    return level <= caps()[split]


@functools.lru_cache(maxsize=None)
def species_by_split():
    """{split: {species constant: how}}: everything owned by each split's end,
    evolutions reached at its cap included. A stone evolution is owned from
    the split its stone is first in reach (the stone plan's placements)."""
    first = caught()
    out = {}
    for split in SPLITS:
        have = {sp: how for sp, (s, how) in first.items() if split_index(s) <= split_index(split)}
        todo = list(have)
        while todo:
            sp = todo.pop()
            for need, item, target in evolutions(sp):
                if reachable(need, item, split) and target not in have:
                    have[target] = "evolved"
                    todo.append(target)
        out[split] = have
    return out


@functools.lru_cache(maxsize=None)
def _items_first():
    """{item constant: the first split the player can hold it in}: balls and
    hidden items, gifts, marts (a TM sold once from its badge count's split),
    and the items a trainer gives straight after the win (the TM pass)."""
    first = {}
    rows = ([(s, it) for s, _m, it, _how in splits.items()]
            + [(s, it) for s, _m, it in splits.gifts()]
            + [(s, it) for s, _t, it in splits.marts()]
            + [(s, it) for s, _t, it in splits.trainer_rewards()])
    for split, item in rows:
        if item and split in SPLITS:
            if item not in first or split_index(split) < split_index(first[item]):
                first[item] = split
    return first


@functools.lru_cache(maxsize=None)
def items_by_split():
    """{split: {calculator item name}} held by the end of each split."""
    first = _items_first()
    out = {}
    for split in SPLITS:
        names = {calc_trainers._item_name(it) for it, s in first.items()
                 if split_index(s) <= split_index(split)}
        out[split] = {n for n in names if n}
    return out


@functools.lru_cache(maxsize=None)
def _tutor_splits():
    """{move constant: the first split one of its tutors is reachable in}."""
    with open(os.path.join(data.ROOT, "res", "pokemon", "move_tutors.json"), encoding="utf-8") as f:
        rows = json.load(f)
    out = {}
    for row in rows:
        if row["location"] not in TUTOR_MAPS:
            continue  # TUTOR_LOCATION_NONE: on the species' lists, taught by nobody
        split = splits.map_split(TUTOR_MAPS[row["location"]])[0]
        if split in SPLITS and (row["move"] not in out
                                or split_index(split) < split_index(out[row["move"]])):
            out[row["move"]] = split
    return out


@functools.lru_cache(maxsize=None)
def _move_names():
    """{MOVE_ constant: the name the calculator's data uses}."""
    out = {}
    for rec in pokedex.moves(data.ROOT).values():
        if rec["move"] != "MOVE_NONE" and rec["name"] not in ("-", ""):
            out[rec["move"]] = calc_export.move_name(rec) or rec["name"]
    return out


def _learnset(species):
    return (pokedex.load(data.ROOT, species) or {}).get("learnset", [])


def level_up_moves(species, split):
    """The level-up moves the species can know by the end of the split, by
    Ian's capture rule (the module's "Moves"): over every catch of it or of
    an earlier stage by then, the four it knows at capture and what each
    stage learns afterwards up to the cap."""
    cap = caps()[split]
    chain = list(reversed(pre_evolutions().get(species, []))) + [species]
    out = set()
    for i, start in enumerate(chain):
        for s, level, _how in catches().get(start, []):
            if split_index(s) > split_index(split) or level > cap:
                continue
            out |= set(calc_trainers.default_moves(_learnset(start), level))
            out |= {mv for lv, mv in _learnset(start) if level < lv <= cap}
            now = level
            for before, stage in zip(chain[i:], chain[i + 1:]):
                # An item evolution can come at once; a level one comes at
                # its level, or at the next level-up when caught past it. A
                # stage the side owns at the cap is taken to evolve there.
                ats = [now if item else max(need, now + 1)
                       for need, item, into in evolutions(before)
                       if into == stage and reachable(need, item, split)]
                if not ats:
                    break
                now = min(min(ats), cap)
                out |= {mv for lv, mv in _learnset(stage) if max(now, 2) <= lv <= cap}
    return out


def moves_at(species, split):
    """Every move constant the species can know by the end of the split: its
    level-up moves by the capture rule, the TMs and HMs the player has by
    then, and the tutors reachable by then."""
    tms = {m: s for m, s in ((it.replace("ITEM_", ""), s) for it, s in _items_first().items())
           if m.startswith(("TM", "HM"))}
    machines = pokedex.machines(data.ROOT)
    tutors = _tutor_splits()
    out = level_up_moves(species, split)
    rec = pokedex.load(data.ROOT, species)
    if rec:
        for machine in rec["by_tm"]:
            if machine in tms and split_index(tms[machine]) <= split_index(split) and machine in machines:
                out.add(machines[machine])
        for mv in rec["by_tutor"]:
            if mv in tutors and split_index(tutors[mv]) <= split_index(split):
                out.add(mv)
    return out


def best_item(stats, move_types, items):
    """The one held item that raises this Pokemon's damage most, of those
    the split offers: a Choice item for its stronger attacking side (x1.5),
    else Life Orb (x1.3), else a booster for its best STAB type or Expert
    Belt (x1.2), else Muscle Band or Wise Glasses (x1.1). `move_types` is
    [(type, category, power)] of its damaging moves, strongest first."""
    physical = stats["at"] >= stats["sa"]
    choice = "Choice Band" if physical else "Choice Specs"
    if choice in items:
        return choice
    if "Life Orb" in items:
        return "Life Orb"
    for t, _cat, _bp in move_types:
        for it in TYPE_ITEMS.get(t, []):
            if it in items:
                return it
    if "Expert Belt" in items:
        return "Expert Belt"
    small = "Muscle Band" if physical else "Wise Glasses"
    return small if small in items else None


# Moves whose listed damage cannot be relied on in a straight exchange: they
# need a status, a hit taken or a berry first, work only on the first turn,
# or do something other than damage. Left out on both sides.
UNRELIABLE = {"Dream Eater", "Focus Punch", "Fake Out", "First Impression", "Snore",
              "Last Resort", "Belch", "Synchronoise", "Spit Up", "Natural Gift", "Fling",
              "Future Sight", "Doom Desire", "Counter", "Mirror Coat", "Metal Burst",
              "Bide", "Endeavor", "Final Gambit", "Present", "Beat Up", "Sky Drop",
              "Shell Trap", "Upper Hand", "Spite", "Magnitude",
              "Sheer Cold", "Fissure", "Guillotine", "Horn Drill"}
# Hidden Power's type and power come from the IVs, and the pool's are all 15,
# which would make every one a 70-power Dark move; a real one is a lottery.
PLAYER_ONLY_EXCLUDED = {"Hidden Power"}
# Moves that knock the user out. A boss's Explosion still ends a nuzlocke
# Pokemon, so it counts against the player; the player's is no answer.
SACRIFICE = {"Explosion", "Self-Destruct", "Selfdestruct", "Memento", "Misty Explosion"}
CONDITIONAL = UNRELIABLE | SACRIFICE | PLAYER_ONLY_EXCLUDED


def damaging_moves(names, blob, keep=2):
    """The damaging moves worth trying, strongest two per type and category
    (plus any whose power the calculator works out, such as Low Kick), from
    a list of calculator move names. Fewer candidates keep the run short;
    the third-strongest move of one type never beats the first."""
    by_kind = collections.defaultdict(list)
    variable = []
    for n in names:
        rec = blob["moves"].get(n)
        if not rec or rec.get("category") == "Status" or n in CONDITIONAL:
            continue
        bp = rec.get("basePower", rec.get("bp")) or 0
        if bp <= 1:
            variable.append(n)
        else:
            by_kind[(rec["type"], rec["category"])].append((bp, n))
    out = []
    for kind, rows in by_kind.items():
        out += [n for _bp, n in sorted(rows, reverse=True)[:keep]]
    return sorted(out) + sorted(variable)


def pool(split, blob):
    """[{species, name, level, ability, item, nature, ivs, evs, moves, how}]."""
    cap = caps()[split]
    items = items_by_split()[split]
    names = _move_names()
    out = []
    for sp, how in sorted(species_by_split()[split].items()):
        name = canon.showdown_name(sp)
        if not name or name not in blob["poks"]:
            continue
        rec = pokedex.load(data.ROOT, sp)
        moves = damaging_moves(sorted({names[m] for m in moves_at(sp, split) if m in names}), blob)
        stats = blob["poks"][name]["bs"]
        kinds = sorted(((blob["moves"][m]["type"], blob["moves"][m]["category"],
                         blob["moves"][m].get("basePower") or 0) for m in moves),
                       key=lambda k: -k[2] * (1.5 if k[0] in blob["poks"][name]["types"] else 1))
        abilities = blob["poks"][name].get("abilities") or {}
        iv = {k: AVERAGE_IV for k in ("hp", "at", "df", "sa", "sd", "sp")}
        out.append({
            "species": name, "constant": sp, "how": how, "level": cap,
            "ability": abilities.get("0"), "item": best_item(stats, kinds, items),
            "nature": "Hardy", "ivs": iv, "evs": {k: 0 for k in iv}, "moves": moves,
        })
    return out


# ---- what the player can own at all, and its wild catches -------------------
# These lived in the first scoring system (b6.py) and the retired wild
# moveset study (learnwild.py) until 2026-10-13; they moved here unchanged.

# Ian's rulings of 2026-09-27. Terrain is not ported: the four Terrain moves
# say "But nothing happened!" (and the four Surge abilities and Seed Sower
# do nothing), so the passes take them out of everything the player can get
# (the moves that only read terrain, Ice Spinner, Terrain Pulse and the
# rest, are plain hits and stay). The move-pool survey cuts eight more from
# every learnset, and Splash and Teleport, whose species get a real move;
# Steel Roller stays, its effect to be written.
DEAD_MOVES = {"MOVE_ELECTRIC_TERRAIN", "MOVE_GRASSY_TERRAIN", "MOVE_MISTY_TERRAIN",
              "MOVE_PSYCHIC_TERRAIN", "MOVE_TELEKINESIS", "MOVE_ALLY_SWITCH",
              "MOVE_TOPSY_TURVY", "MOVE_FLOWER_SHIELD", "MOVE_FAIRY_LOCK", "MOVE_AROMATIC_MIST",
              "MOVE_MAGNETIC_FLUX", "MOVE_SPEED_SWAP", "MOVE_SPLASH", "MOVE_TELEPORT"}


def obtainable():
    """Every species the player can come to own at all: the player's side at
    the League; every scripted source, whatever its level (the side leaves
    out one above its location's cap, such as a roamer); and the drawn
    thirds of the legendary pool (availability-plan.json: not the reserve,
    and not a third whose cavern is kept empty); with what each evolves
    into."""
    out = set(species_by_split()[SPLITS[-1]])
    with open(SOURCES, encoding="utf-8") as f:
        out |= {row["species"] for row in csv.DictReader(f)}
    path = os.path.join(data.ROOT, "docs", "oxide", "encounters", "availability-plan.json")
    with open(path, encoding="utf-8") as f:
        drawn = json.load(f).get("pool", {})
    empty = " ".join(drawn.get("empty") or []).lower()
    for third, species in (drawn.get("thirds") or {}).items():
        if third != "reserve" and third not in empty:
            out |= set(species)
    todo = list(out)
    while todo:
        for _need, target in evolve.evolutions(data.ROOT, todo.pop()):
            if target not in out:
                out.add(target)
                todo.append(target)
    return out


def wild_encounters():
    """Every slot of Oxide's wild tables, in the encounter design's splits:
    [{"area", "split", "kind", "species", "lo", "hi"}], water arriving when
    its rod or Surf does."""
    sidecar = model.load_sidecar() or {}
    area_split = progression.split_of(sidecar)
    entries = sidecar.get("areas") or {}
    out = []
    for area in model.load_all():
        split = area_split.get(area.name)
        if not split:
            continue
        if area.land_active:
            slots = area.slots
            for sp, lv in slots:
                out.append({"area": area.name, "split": split, "kind": "land", "species": sp,
                            "lo": lv, "hi": lv})
            for kind in ("day", "night"):
                for j, sp in enumerate(area.data.get(kind) or []):
                    if sp and sp != "SPECIES_NONE" and j < 2:
                        lv = slots[2 + j][1]
                        out.append({"area": area.name, "split": split, "kind": kind,
                                    "species": sp, "lo": lv, "hi": lv})
        water = (entries.get(area.name) or {}).get("water_split") or split
        for kind in ("surf", "old_rod", "good_rod", "super_rod"):
            if not area.kind_rate(kind):
                continue
            arrives = later(water, progression.rod_split(sidecar, kind))
            if not arrives:
                continue
            for sp, lo, hi in area.kind_slots(kind):
                if sp != "SPECIES_NONE":
                    out.append({"area": area.name, "split": arrives, "kind": kind,
                                "species": sp, "lo": lo, "hi": hi})
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    blob = calc_export.build()
    for split in (argv or SPLITS):
        p = pool(split, blob)
        by_how = collections.Counter(m["how"] for m in p)
        print(f"{split:9} cap {caps()[split]:>2}: {len(p)} species "
              f"({', '.join(f'{n} {h}' for h, n in by_how.most_common())}); "
              f"items {len(items_by_split()[split])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
