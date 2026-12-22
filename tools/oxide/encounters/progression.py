"""The progression order: every encounter area in the order a player meets
it. Authoring plan decision 6.

This is the agent's default, from Sinnoh's actual route sequence as the plan
outlines it, written into the sidecar once by `cli order-init`. After that
the sidecar is the source and Ian corrects it there; this list is only what
the sidecar started from and is not consulted again.

Areas with several files (Mt Coronet, Victory Road, Turnback Cave) take
consecutive integers in floor order. Places the outline names that have no
encounter file (Sandgem, Jubilife, Oreburgh, Floaroma, Hearthome, Solaceon,
Veilstone, Snowpoint, Spear Pillar, Survival Area) are simply absent. Three
groups the outline does not name are placed by their levels and access: the
Old Chateau after Eterna Forest, Snowpoint Temple after the League, and the
twenty-five `unknown_533` to `unknown_557` files (level 45-48, five species
each, following Turnback Cave in the NARC) last, as the plan's "post-game
lake rooms". Route 207 has one file and sits at its first mention, Route 224
after Victory Road's post-game rooms, and the Ruin Maniac's cave with Maniac
Tunnel.
"""

DEFAULT_ORDER = [
    # Twinleaf to Oreburgh
    "twinleaf_town",
    "route_201",
    "verity_lakefront",
    "lake_verity",
    "lake_verity_low_water",
    "route_202",
    "route_203",
    "oreburgh_gate_1f",
    "oreburgh_gate_b1f",
    "route_207",
    "oreburgh_mine_b1f",
    "oreburgh_mine_b2f",
    # to Floaroma and Eterna
    "route_204_south",
    "ravaged_path",
    "route_204_north",
    "route_205_south",
    "valley_windworks_outside",
    "route_205_north",
    "eterna_forest",
    "old_chateau",
    "old_chateau_dining_area",
    "old_chateau_side_rooms",
    "old_chateau_corridor",
    "old_chateau_back_west_room",
    "old_chateau_back_middle_west_room",
    "old_chateau_back_middle_room",
    "old_chateau_back_middle_east_room",
    "old_chateau_back_east_room",
    "eterna_city",
    "route_211_west",
    "mt_coronet_1f_north_room_1",
    # the bike road to Hearthome
    "route_206",
    "wayward_cave_1f",
    "wayward_cave_b1f",
    "route_208",
    "mt_coronet_1f_south",
    "route_209",
    "route_209_lost_tower_1f",
    "route_209_lost_tower_2f",
    "route_209_lost_tower_3f",
    "route_209_lost_tower_4f",
    "route_209_lost_tower_5f",
    # Solaceon and the ruins
    "solaceon_ruins_room_1_northwest_dead_end",
    "solaceon_ruins_room_1_southeast_dead_end",
    "solaceon_ruins_room_2",
    "solaceon_ruins_room_2_northeast_dead_end",
    "solaceon_ruins_room_2_southeast_dead_end",
    "solaceon_ruins_room_3",
    "solaceon_ruins_room_3_northwest_dead_end",
    "solaceon_ruins_room_3_southwest_dead_end",
    "solaceon_ruins_room_4",
    "solaceon_ruins_room_4_southeast_dead_end",
    "solaceon_ruins_room_5",
    "solaceon_ruins_room_5_southeast_deadend",
    "solaceon_ruins_room_5_southwest_dead_end",
    "solaceon_ruins_room_6",
    "solaceon_ruins_room_6_northwest_dead_end",
    "solaceon_ruins_room_6_southeast_dead_end",
    "solaceon_ruins_room_7",
    "solaceon_ruins_maniac_tunnel_room",
    # Veilstone and the south-east
    "route_210_south",
    "route_215",
    "route_214",
    "maniac_tunnel",
    "ruin_maniac_cave_short",
    "ruin_maniac_cave_long",
    "valor_lakefront",
    "route_213",
    "pastoria_city",
    "great_marsh_1",
    "great_marsh_2",
    "great_marsh_3",
    "great_marsh_4",
    "great_marsh_5",
    "great_marsh_6",
    "route_212_north",
    "route_212_south",
    "trophy_garden",
    # Celestic and the west
    "route_210_north",
    "route_211_east",
    "celestic_town",
    "fuego_ironworks_outside",
    "route_218",
    "canalave_city",
    "iron_island",
    "iron_island_1f",
    "iron_island_b1f_left_room",
    "iron_island_b1f_right_room",
    "iron_island_b2f_right_room",
    "iron_island_b2f_left_room",
    "iron_island_b3f",
    "route_219",
    "route_220",
    "route_221",
    "lake_valor",
    # the north
    "route_216",
    "route_217",
    "acuity_lakefront",
    "lake_acuity",
    # Mt Coronet, the climb
    "mt_coronet_1f_tunnel_room",
    "mt_coronet_1f_north_room_2",
    "mt_coronet_b1f",
    "mt_coronet_2f",
    "mt_coronet_3f",
    "mt_coronet_outside_south",
    "mt_coronet_4f_rooms_1_and_2",
    "mt_coronet_4f_room_3",
    "mt_coronet_outside_north",
    "mt_coronet_5f",
    "mt_coronet_6f",
    # Sendoff Spring and Turnback Cave
    "sendoff_spring",
    "turnback_cave_entrance",
    "turnback_cave_pillar_1_room_1",
    "turnback_cave_pillar_1_room_2",
    "turnback_cave_pillar_1_room_3",
    "turnback_cave_pillar_1_room_4",
    "turnback_cave_pillar_1_room_5",
    "turnback_cave_pillar_1_room_6",
    "turnback_cave_pillar_2_room_1",
    "turnback_cave_pillar_2_room_2",
    "turnback_cave_pillar_2_room_3",
    "turnback_cave_pillar_2_room_4",
    "turnback_cave_pillar_2_room_5",
    "turnback_cave_pillar_2_room_6",
    "turnback_cave_pillar_3_room_1",
    "turnback_cave_pillar_3_room_2",
    "turnback_cave_pillar_3_room_3",
    "turnback_cave_pillar_3_room_4",
    "turnback_cave_pillar_3_room_5",
    "turnback_cave_pillar_3_room_6",
    "turnback_cave_pillar_room",
    "turnback_cave_giratina_room",
    # Sunyshore and the League
    "route_222",
    "sunyshore_city",
    "route_223",
    "victory_road_1f",
    "victory_road_2f",
    "victory_road_b1f",
    "victory_road_1f_room_1",
    "victory_road_1f_room_2",
    "victory_road_1f_room_3",
    "route_224",
    "pokemon_league",
    # post-game
    "snowpoint_temple_1f",
    "snowpoint_temple_b1f",
    "snowpoint_temple_b2f",
    "snowpoint_temple_b3f",
    "snowpoint_temple_b4f",
    "snowpoint_temple_b5f",
    "route_225",
    "route_226",
    "route_227",
    "stark_mountain_outside",
    "stark_mountain_room_1",
    "stark_mountain_room_2",
    "route_228",
    "route_229",
    "resort_area",
    "route_230",
    # the two species-only sources, kept in the same sequence
    "honey_tree",
    "great_marsh_lookout",
] + [f"unknown_{n}" for n in range(533, 558)]


def default_order():
    """{area file name: 1-based position}."""
    return {f"encounters_{stem}": i + 1 for i, stem in enumerate(DEFAULT_ORDER)}


def write_order(sidecar, names, order=None):
    """Put `order` on every area entry, adding minimal entries for areas the
    sidecar has none for (the twelve land_rate 0 files and the two species-
    only files), so that every one of the 185 carries a position. Returns
    the names in `names` that the order does not cover."""
    order = order or default_order()
    areas = sidecar.setdefault("areas", {})
    missing = []
    for name in names:
        if name not in order:
            missing.append(name)
            continue
        entry = areas.setdefault(name, {
            "archetype": None, "band": None, "intent": "", "locked": [],
            "base_level": None})
        entry["order"] = order[name]
    return missing


def sorted_by_order(sidecar, names):
    """`names` in sidecar order, with any area lacking one at the end."""
    areas = (sidecar or {}).get("areas") or {}
    return sorted(names, key=lambda n: (areas.get(n, {}).get("order") is None,
                                        areas.get(n, {}).get("order") or 0, n))


# -- gym splits -------------------------------------------------------------
#
# Ian's progression unit (2026-09-21): the game is played in splits between
# gym battles, each with a hard level cap, and what a table is worth depends
# on the split it is reachable in. The rods arrive by split, so a fishing
# table is an early capture wherever its water is. The first two splits are
# his (Roark: up to the Coal Badge; Gardenia: Rock Smash, Floaroma, the
# forest, Eterna, Route 211 west and Mt. Coronet's first room, no bike). The
# rest are this module's reading of the route sequence and are provisional
# until he corrects them in the sidecar. The caps are his.

# Between Candice and Volkner sit two Galactic splits (Ian, 2026-09-26). HQ is
# the Galactic Warehouse and Galactic HQ in Veilstone, closing on Cyrus 2 and
# Saturn 2; it has no wild tables. Galactic is the Battle Zone, opened before
# the League, the Mt. Coronet climb, Spear Pillar and the Distortion World,
# closing on Cyrus 3.
# Barry sits between Volkner and the League (Ian, 2026-09-27): after the last
# badge the engine caps levels at 71 for every fight up to the Elite Four,
# Victory Road and the areas the story reaches after Volkner among them, and
# at 78 inside it. The Elite Four has no wild tables, so the League split has
# none now.
SPLITS = ["Roark", "Gardenia", "Fantina", "Maylene", "Wake", "Byron",
          "Candice", "HQ", "Galactic", "Volkner", "Barry", "League", "Post"]
# Ian's hard level caps per split (2026-09-21; Volkner's 68 on 2026-09-25; HQ
# 60 and Galactic 65 on 2026-09-26; Barry's 71 on 2026-09-27); post-game has
# none.
DEFAULT_CAPS = {"Roark": 16, "Gardenia": 26, "Fantina": 33, "Maylene": 38,
                "Wake": 44, "Byron": 53, "Candice": 56, "HQ": 60, "Galactic": 65,
                "Volkner": 68, "Barry": 71, "League": 78, "Post": None}
RODS = {"old_rod": "Roark", "good_rod": "Maylene", "super_rod": "Candice",
        # Surf is the HM from Celestic Town, after Wake
        "surf": "Byron"}

# An area whose water is reachable before its grass: Route 218's fishing
# spot is a step west of Jubilife, its grass across the water by Canalave.
# `water_split` on the entry is the split its water counts from.
WATER_SPLITS = {"route_218": "Roark"}

_SPLIT_STEMS = {
    "Roark": [
        "twinleaf_town", "verity_lakefront", "route_201", "lake_verity",
        "lake_verity_low_water", "route_202", "route_203", "oreburgh_gate_1f",
        "oreburgh_gate_b1f", "route_207", "oreburgh_mine_b1f", "oreburgh_mine_b2f",
        "route_204_south", "route_219",
        # Reachable before Roark's badge (Ian, 2026-09-22). Its Old Rod was
        # already counted here; the whole area is now.
        "ravaged_path",
    ],
    "Gardenia": [
        "route_204_north", "route_205_south",
        "valley_windworks_outside", "route_205_north", "eterna_forest",
        "eterna_city", "route_211_west", "mt_coronet_1f_north_room_1",
    ],
    "Fantina": [
        "old_chateau", "old_chateau_dining_area", "old_chateau_side_rooms",
        "old_chateau_corridor", "old_chateau_back_west_room",
        "old_chateau_back_middle_west_room", "old_chateau_back_middle_room",
        "old_chateau_back_middle_east_room", "old_chateau_back_east_room",
        "route_206", "wayward_cave_1f", "wayward_cave_b1f", "route_208",
        "mt_coronet_1f_south",
    ],
    "Maylene": [
        "route_209", "route_209_lost_tower_1f", "route_209_lost_tower_2f",
        "route_209_lost_tower_3f", "route_209_lost_tower_4f", "route_209_lost_tower_5f",
        "solaceon_ruins_room_1_northwest_dead_end", "solaceon_ruins_room_1_southeast_dead_end",
        "solaceon_ruins_room_2", "solaceon_ruins_room_2_northeast_dead_end",
        "solaceon_ruins_room_2_southeast_dead_end", "solaceon_ruins_room_3",
        "solaceon_ruins_room_3_northwest_dead_end", "solaceon_ruins_room_3_southwest_dead_end",
        "solaceon_ruins_room_4", "solaceon_ruins_room_4_southeast_dead_end",
        "solaceon_ruins_room_5", "solaceon_ruins_room_5_southeast_deadend",
        "solaceon_ruins_room_5_southwest_dead_end", "solaceon_ruins_room_6",
        "solaceon_ruins_room_6_northwest_dead_end", "solaceon_ruins_room_6_southeast_dead_end",
        "solaceon_ruins_room_7", "solaceon_ruins_maniac_tunnel_room",
        "route_210_south", "route_215",
    ],
    "Wake": [
        "route_214", "maniac_tunnel", "ruin_maniac_cave_short", "ruin_maniac_cave_long",
        "valor_lakefront", "route_213", "pastoria_city", "great_marsh_1", "great_marsh_2",
        "great_marsh_3", "great_marsh_4", "great_marsh_5", "great_marsh_6",
        "route_212_north", "route_212_south", "trophy_garden",
    ],
    "Byron": [
        "route_210_north", "route_211_east", "celestic_town", "fuego_ironworks_outside",
        "route_218", "canalave_city", "iron_island", "iron_island_1f", "iron_island_b1f_left_room",
        "iron_island_b1f_right_room", "iron_island_b2f_right_room",
        "iron_island_b2f_left_room", "iron_island_b3f", "route_220", "route_221",
    ],
    # Lake Acuity's table is first met in HQ's split: Rock Climb opens the
    # lake, and it works on the Icicle Badge, Candice's own (Ian, 2026-11-01;
    # docs/oxide/archive/splits/candice-split-map.md, question 8).
    "Candice": ["route_216", "route_217", "acuity_lakefront", "snowpoint_city"],
    # Mt. Coronet 2F's Rock Climb rooms open with the Icicle Badge too, so
    # its table is first met in HQ's split (Ian, 2026-11-02;
    # docs/oxide/hq-split-map.md, question 8).
    "HQ": ["lake_acuity", "mt_coronet_2f"],
    "Galactic": [
        "route_225", "route_226", "route_227", "stark_mountain_outside",
        "stark_mountain_room_1", "stark_mountain_room_2", "route_228", "route_229",
        "resort_area", "route_230",
        "mt_coronet_1f_tunnel_room", "mt_coronet_1f_north_room_2", "mt_coronet_b1f",
        "mt_coronet_3f", "mt_coronet_outside_south",
        "mt_coronet_4f_rooms_1_and_2", "mt_coronet_4f_room_3", "mt_coronet_outside_north",
        "mt_coronet_5f", "mt_coronet_6f",
    ],
    # The full Lake Valor's table is first met in Volkner's split: the lake
    # drains in Byron's, after the library, and refills only after the
    # Distortion World (Ian, 2026-10-31; docs/oxide/archive/splits/byron-split-map.md).
    "Volkner": ["route_222", "sunyshore_city", "lake_valor"],
    "Barry": [
        "route_223", "victory_road_1f", "victory_road_2f", "victory_road_b1f",
        "victory_road_1f_room_1", "victory_road_1f_room_2", "victory_road_1f_room_3",
        "pokemon_league",
        # The spring itself needs Surf and Waterfall, both in hand by now; it is
        # Turnback Cave *inside* it that stays post-champion (Ian, 2026-09-21).
        "sendoff_spring",
    ],
}


def default_splits():
    """{area file name: split}. Anything not named above is post-League."""
    out = {}
    for split, stems in _SPLIT_STEMS.items():
        for stem in stems:
            out[f"encounters_{stem}"] = split
    for stem in DEFAULT_ORDER:
        out.setdefault(f"encounters_{stem}", "Post")
    return out


def write_splits(sidecar, names, splits=None):
    """Put `split` on every area entry and the split table (order, caps,
    rods) at the sidecar's top level. Returns the names no split covers."""
    splits = splits or default_splits()
    sidecar["splits"] = {
        "_comment": "Ian's gym splits, in order, each with its hard level cap "
                    "(null until he gives it) and the split each rod arrives "
                    "in. Roark and Gardenia are his; the rest are the tool's "
                    "reading of the route sequence, provisional.",
        "order": list(SPLITS),
        "caps": dict(DEFAULT_CAPS),
        "rods": dict(RODS),
    }
    areas = sidecar.setdefault("areas", {})
    missing = []
    for name in names:
        if name not in splits:
            missing.append(name)
            continue
        entry = areas.setdefault(name, {
            "archetype": None, "band": None, "intent": "", "locked": [],
            "base_level": None})
        entry["split"] = splits[name]
        stem = name.replace("encounters_", "")
        if stem in WATER_SPLITS:
            entry["water_split"] = WATER_SPLITS[stem]
        else:
            entry.pop("water_split", None)
    return missing


def split_of(sidecar):
    """{area: split} as the sidecar has it."""
    areas = (sidecar or {}).get("areas") or {}
    return {n: e.get("split") for n, e in areas.items() if e.get("split")}


def group_of(sidecar):
    """{area: (group name, design)} for the one-spot groups in the sidecar's
    `groups` table (Ian, 2026-09-26): places whose tables sit together, each
    either 'same' (identical tables), 'distinct' (a face each, little shared)
    or 'as is' (post-game, grouped for the list only)."""
    out = {}
    for name, g in ((sidecar or {}).get("groups") or {}).items():
        if name.startswith("_"):
            continue
        for area in g.get("areas") or []:
            out[area] = (name, g.get("design"))
    return out


def split_index(sidecar):
    """{split: position}, so that 'no later than Gardenia' is a comparison."""
    order = ((sidecar or {}).get("splits") or {}).get("order") or SPLITS
    return {s: i for i, s in enumerate(order)}


def cap_of(sidecar, split):
    caps = ((sidecar or {}).get("splits") or {}).get("caps") or {}
    return caps.get(split)


def rod_split(sidecar, kind):
    """The split a water kind arrives in: the three rods and Surf (the HM
    from Celestic Town, so Byron's split)."""
    rods = ((sidecar or {}).get("splits") or {}).get("rods") or RODS
    return rods.get(kind)
