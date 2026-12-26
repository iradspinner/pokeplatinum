"""A local editor for the encounter tables.

    PYTHONPATH=. python3 -m tools.oxide.encounters.server
    then open http://localhost:8765

Binds 127.0.0.1 only. Python stdlib, no dependencies, no build step, no CDN:
this has to still start in two years.

Why a server rather than a browser artifact: a sandboxed page cannot hold or
write repo files, and the File System Access API needs a secure non-sandboxed
context. Running next to the repo removes all of that, and every edit lands
through model.py, so the style-preservation guarantee is the same one the CLI
has.

Every number the page shows comes from analysis.py, lint.py or dex.py through
these endpoints. There is no second implementation of the maths in
JavaScript, so the page and the CLI cannot disagree.
"""
import argparse
import base64
import errno
import functools
import http.server
import json
import os
import re
import socketserver
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import zlib

from . import alpha
from . import alphanotes
from . import analysis as A
from . import calc_export
from . import calc_trainers
from . import canon
from . import companion
from . import dex
from . import docview
from . import learnsets
from . import likelihood
from . import lint
from . import locations
from . import model
from . import pokedex
from . import progression
from . import areaitems
from . import runrecords
from . import savefile
from . import saves
from . import savewatch
from . import scripted
from . import simulate
from . import testtrainer
from . import trainers

HOST, PORT = "127.0.0.1", 8765
UI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")
# The vendored damage calculator, served as it is under /calc/ (M8 D5). Its
# game data comes from /api/calc-data, built from res/ on each request.
CALC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "calc")

from .model import load_encounters, save_encounters  # noqa: E402
from . import planner  # noqa: E402

KIND_LABELS = {"land": "Grass", "surf": "Surf", "old_rod": "Old rod",
               "good_rod": "Good rod", "super_rod": "Super rod"}


def species_universe():
    return dex.species_universe(model.repo_root())


# The twenty-five unknown_533 to unknown_557 files are post-game rooms nothing
# in Oxide uses yet, and Ian asked for them out of the tool until something
# does (2026-09-22). They are parked here, in the browser tool only: the files,
# the CLI, the linter and the availability plan still see them. Parked areas
# leave the area list, the header's game metrics and the dex's cross-links.
def parked(area_name):
    return area_name.startswith("encounters_unknown_")


class State:
    """Loaded per request; the files are the state, so nothing is cached
    across writes."""

    def __init__(self, ref=None):
        self.ref = ref
        self.root = model.repo_root()
        self.sidecar = model.load_sidecar()
        self.entries = (self.sidecar or {}).get("areas") or {}
        self.thresholds = lint.thresholds_from(self.sidecar)
        # {split: position}, so the page can group areas by the game's
        # progression: Roark first, Post last.
        self.split_rank = progression.split_index(self.sidecar)
        # {area: (group, design)}: the one-spot groups the list folds up.
        self.group_of = progression.group_of(self.sidecar)
        self.encounters = load_encounters()          # {area: species}
        self.caught = set(self.encounters.values())
        # The dupes clause works on families: a Starly caught on Route 201
        # also dupes out Staravia and Staraptor wherever they appear. owner_of
        # remembers where, so a duped-out row can say "Starly, Route 201".
        self.owned = dex.expand_caught(self.root, self.caught)
        # The scripted captures (gifts, trades, statics, eggs) sit in the
        # area list beside the tables, and the honey trees show on the tables
        # of the places that have one (Ian, 2026-09-26).
        self.scripted = scripted.load(self.root)
        self.scripted_by_key = {s["key"]: s for s in self.scripted}
        self.honey_trees = scripted.honey_tree_locations(self.root)
        self.honey_stems = scripted.honey_tree_stems(self.root)
        self.honey_tables = model.honey_tree_tables()
        self.owner_of = {}
        for area, sp in self.encounters.items():
            for member in dex.members_of_line(self.root, dex.line_of(self.root, sp)):
                self.owner_of[member] = (area, sp)

    def areas(self):
        # Every area with a table of any kind: a water-only area (Twinleaf
        # Town, Route 219) is a capture area by its rods and surf even though
        # its grass rate is zero.
        return [a for a in model.load_all(self.ref)
                if (a.land_active or a.kinds_present()) and not parked(a.name)]

    def label_of(self, name):
        src = self.scripted_by_key.get(name)
        return src["label"] if src else _area_label(name)

    def entry(self, name):
        return self.entries.get(name) or {}

    def payload(self, areas):
        return [(a.name, a.slots, self.entry(a.name) or {"band": a.band},
                 a.data) for a in areas]


# How an area's file name reads as a place: each word capitalised, floors in
# capitals (1F, B2F), and the few words the game spells its own way.
_LABEL_WORDS = {"mt": "Mt.", "pokemon": "Pok\u00e9mon", "and": "and",
                "deadend": "Dead End"}


def _area_label(name):
    words = name.replace("encounters_", "").split("_")
    return " ".join(_LABEL_WORDS.get(w) or
                    (w.upper() if re.fullmatch(r"b?\d+f", w) else w.capitalize())
                    for w in words)


def _species_view(species, st, area=None):
    owner = st.owner_of.get(species)
    here = owner is not None and owner[0] == area
    return {
        "species": species, "label": dex.display_name(species),
        "caught": here,                       # the encounter for this area
        "duped": owner is not None and not here,
        "caught_at": st.label_of(owner[0]) if owner else None,
        "via": dex.display_name(owner[1]) if owner and owner[1] != species else None,
        # a weather ability in a regular slot, which Oxide rules out
        "weather": pokedex.weather_abilities(model.repo_root(), species),
    }


def _first_split(e, st):
    """The earlier of an area's split and its water_split, by the game's order."""
    splits = [s for s in (e.get("split"), e.get("water_split")) if s]
    return min(splits, key=lambda s: st.split_rank.get(s, 99)) if splits else None


def _scripted_location(s):
    """A scripted source's capture area. An egg counts where it hatches,
    which is the player's pick of any place with no table, so each egg is a
    capture of its own."""
    return s.get("capture_area") or s["label"]


def scripted_row(s, st):
    """A scripted source as a row of the area list, shaped like area_row so
    the list can sort, file and dim it with the tables."""
    live = [sp for sp in s["pool"] if sp not in st.owned]
    level = s.get("level") or 0
    return {
        "area": s["key"], "label": s["label"],
        "encounter": st.encounters.get(s["key"]),
        "encounter_label": dex.display_name(st.encounters[s["key"]])
                           if s["key"] in st.encounters else None,
        "band": None, "archetype": None, "intent": s.get("note", ""),
        "location": _scripted_location(s),
        "group": None, "group_design": None,
        "split": s["split"], "first_split": s["split"],
        "split_rank": st.split_rank.get(s["split"]),
        "order": s.get("order"), "no_capture": False,
        "species": len(s["pool"]), "hhi": 0, "top": 0, "uplift": 0, "rungs": 0,
        "land_rate": None,
        "level_min": level, "level_max": level, "level_med": level,
        "kinds": ["scripted"],
        "species_total": len(s["pool"]), "live_total": len(live),
        "live_species": len(live),
        "target_label": None, "best_share": None, "best_level": None,
        "holds": sorted({dex.display_name(sp) for sp in s["pool"]}),
        "errors": 0, "warns": 0,
        "scripted": {k: s.get(k) for k in ("kind", "pick", "planned", "simulate",
                                            "shares_table", "requires")},
        "honey": 0 if s["shares_table"] else st.honey_trees.get(s.get("capture_area")) or 0,
    }


def alpha_state():
    """The alpha checklist's live half: the ticks the watched save gives (None
    without a save, or with one on an older layout, which `save_error` says),
    what the save bar knows, and the run's notes."""
    data, save, seq, path = savewatch.WATCHER.raw()
    out = {"ticks": None, "save_error": None, "seq": seq, "save": None,
           "feedback": alphanotes.load(model.repo_root())}
    if data:
        try:
            out["ticks"] = alpha.ticks(model.repo_root(), data)
        except savefile.SaveError as e:
            out["save_error"] = str(e)
        progress = (save or {}).get("progress") or {}
        try:
            who = savefile.player(data) or {}
        except savefile.SaveError:
            who = {}
        # The party members over the level cap in force, which the Alpha
        # tab's bar names, since the game shows nothing (soft caps, 2026-10-29).
        out["save"] = {"path": path, "badges": progress.get("badges"),
                       "split": (progress.get("split") or {}).get("name"),
                       "over_cap": savefile.over_cap(save) if save else [],
                       "starter": who.get("starter"), "gender": who.get("gender"),
                       "rom": (alphanotes.ROM_NAME.search(os.path.basename(path or "")) or [None, None])[1]}
    return out


def honey_view(trees, split, st, area):
    """The honey tree (`trees` of them) in one place, as its table reads in
    the given split, or None where there is no tree. A shake is nothing 10%,
    the common tier 70% and the uncommon 20%, each tier's slots
    40/20/20/10/5/5."""
    if not trees:
        return None
    table = scripted.honey_table_for(split, st.split_rank, st.honey_tables)
    if table is None:
        return None
    slot_odds = (0.40, 0.20, 0.20, 0.10, 0.05, 0.05)
    share = {}
    for tier, weight in (("common", 0.70), ("uncommon", 0.20)):
        for sp, p in zip(table[tier], slot_odds):
            share[sp] = share.get(sp, 0.0) + weight * p
    return {
        "trees": trees, "badges": table["badges"], "table_split": table["split"],
        "level_min": table["level_min"], "level_max": table["level_max"],
        "rows": [dict(_species_view(sp, st, area), share=v)
                 for sp, v in sorted(share.items(), key=lambda kv: -kv[1])],
    }


def scripted_detail(s, st):
    """One scripted source for the middle pane: its pool, each member's
    state, and the honey tree if its place has one."""
    return {
        "area": s["key"], "label": s["label"], "scripted": True,
        "kind": s["kind"], "pick": s["pick"], "level": s.get("level"),
        "note": s.get("note", ""), "planned": s.get("planned", False),
        "simulate": s.get("simulate", True), "requires": s.get("requires"),
        "requires_label": dex.display_name(s["requires"]) if s.get("requires") else None,
        "location": _scripted_location(s), "shares_table": s["shares_table"],
        "capture_area": s.get("capture_area"), "split": s["split"],
        "encounter": st.encounters.get(s["key"]),
        "encounter_label": dex.display_name(st.encounters[s["key"]])
                           if s["key"] in st.encounters else None,
        "pool": [_species_view(sp, st, s["key"]) for sp in s["pool"]],
        # A place with a tree and no table (Floaroma Meadow) shows its tree
        # with its gift.
        "honey": honey_view(0 if s["shares_table"] else st.honey_trees.get(s.get("capture_area")),
                            s["split"], st, s["key"]),
    }


def area_row(a, st, findings_by_area):
    e = st.entry(a.name)
    f = findings_by_area.get(a.name, [])
    kinds = a.kinds_present()
    # The row's numbers come from the grass when it is live, else from the
    # area's first table of any kind (a water-only area).
    main = "land" if a.land_active or not kinds else kinds[0]
    main_slots = a.kind_slots(main) if main != "land" else [(s, lv, lv) for s, lv in a.slots]
    main_rates = A.TABLE_KINDS[main][2]
    m = A.table_metrics(main_slots, main_rates)
    c = A.caught_metrics(main_slots, st.owned, main_rates)
    levels = [lv for _, lo, hi in main_slots for lv in (lo, hi)]

    # "Does this area still owe me anything" has to count every table kind,
    # not just the grass, or a route whose only remaining species is in its
    # surf table reads as finished.
    all_species, live_all = set(), set()
    for k in kinds:
        for sp, _, _ in a.kind_slots(k):
            all_species.add(sp)
            if sp not in st.owned:
                live_all.add(sp)

    return {
        "area": a.name,
        "label": _area_label(a.name),
        "encounter": st.encounters.get(a.name),
        "encounter_label": dex.display_name(st.encounters[a.name])
                           if a.name in st.encounters else None,
        "band": e.get("band") or a.band,
        "archetype": e.get("archetype"),
        "intent": e.get("intent", ""),
        # Ian's capture rule: one capture per location name, so the name and
        # the gym split are what a row is worth, not the file it came from.
        "location": locations.location(a.name),
        "group": (st.group_of.get(a.name) or (None, None))[0],
        "group_design": (st.group_of.get(a.name) or (None, None))[1],
        "split": e.get("split"),
        # The list files an area under the earliest split anything in it can
        # be caught, so Route 218, fished with the Old Rod from Roark's split,
        # sits there rather than with its Byron grass (Ian, 2026-09-26).
        "first_split": _first_split(e, st),
        "split_rank": st.split_rank.get(_first_split(e, st)),
        "order": e.get("order"),
        "no_capture": bool(e.get("no_capture")),
        "species": m["n_species"],
        "hhi": m["hhi"],
        "top": m["top_share"],
        "uplift": m["uplift_on_rarest"],
        "rungs": m["rung_count"],
        "land_rate": a.data.get("land_rate"),
        "level_min": min(levels), "level_max": max(levels),
        "level_med": A.median(levels),
        "kinds": kinds,
        "species_total": len(all_species),
        "live_total": len(live_all),
        "live_species": c["live_species"],
        "target_label": dex.display_name(c["target"]) if c["target"] else None,
        "best_share": c["best_share"],
        "best_level": c["best_level"],
        "holds": sorted({dex.display_name(s) for s in all_species}),
        "honey": st.honey_stems.get(a.name) or 0,
        "errors": sum(1 for x in f if x.severity == "error"),
        "warns": sum(1 for x in f if x.severity == "warn"),
    }


def area_detail(a, st, kind="land"):
    if kind not in A.TABLE_KINDS:
        kind = "land"
    # A water-only area opens on a designed table (one its sidecar entry
    # holds a cast for) if it has one, else its first table, rather than on
    # empty grass.
    if kind == "land" and not a.land_active and a.kinds_present():
        present = a.kinds_present()
        designed = [k for k in present if isinstance(st.entry(a.name).get(k), dict)]
        kind = (designed or present)[0]
    slots = a.kind_slots(kind)
    _, _, rates = A.TABLE_KINDS[kind]
    e = st.entry(a.name)

    if not slots:
        return {"area": a.name, "kind": kind, "empty": True,
                "kinds": a.kinds_present(), "label": _area_label(a.name)}

    odds = A.slot_odds(slots, st.owned, rates)
    m = A.table_metrics(slots, rates)
    c = A.caught_metrics(slots, st.owned, rates)

    def merged_view(table):
        # One line per species with its share on paper and its real odds
        # (the share among what is still uncaught), most common first.
        merged = A.merged(table, rates)
        cond = A.conditional(merged, st.owned)
        return [dict(_species_view(s, st, a.name), share=v, cond=cond.get(s, 0.0))
                for s, v in sorted(merged.items(), key=lambda kv: -kv[1])]

    # Every water table in brief, so the page can show all four under the one
    # being edited: each slot's species, rate, levels and real odds.
    water = []
    for k in a.kinds_present():
        if k == "land":
            continue
        k_slots = a.kind_slots(k)
        _, _, k_rates = A.TABLE_KINDS[k]
        k_odds = A.slot_odds(k_slots, st.owned, k_rates)
        water.append({
            "kind": k, "label": KIND_LABELS[k], "rate": a.kind_rate(k),
            "slots": [dict(_species_view(sp, st, a.name), rate=k_rates[i],
                           level_min=lo, level_max=hi, odds=k_odds[i])
                      for i, (sp, lo, hi) in enumerate(k_slots)],
        })

    # Day and night put their own two species in slots 2 and 3 and leave the
    # rest alone, so each gets its own list; the page shows the one for the
    # time of day being viewed rather than the morning table's at all hours.
    merged_layers = {}
    if kind == "land":
        for layer in ("day", "night"):
            swap_in = a.data.get(layer) or []
            if len(swap_in) == 2:
                table = list(slots)
                for i, sp in enumerate(swap_in):
                    _, lo, hi = table[2 + i]
                    table[2 + i] = (sp, lo, hi)
                merged_layers[layer] = merged_view(table)

    rung_rows = []
    for level, p in A.distinct_rungs(slots, rates):
        cond = A.conditional(p, st.owned)
        rung_rows.append({
            "level": level,
            "throughput": A.throughput(p, st.owned),
            "pool": [dict(_species_view(s, st, a.name), share=v, cond=cond.get(s))
                     for s, v in sorted(p.items(), key=lambda kv: -kv[1])],
        })

    # lint is calibrated on land tables, so it only runs on them
    findings = (lint.lint_table(a.name, a.slots, e or {"band": a.band},
                                st.thresholds, data=a.data)
                if kind == "land" else [])

    return {
        "area": a.name,
        "label": _area_label(a.name),
        "encounter": st.encounters.get(a.name),
        "encounter_label": dex.display_name(st.encounters[a.name])
                           if a.name in st.encounters else None,
        "kind": kind,
        "kinds": a.kinds_present(),
        "kind_labels": KIND_LABELS,
        "band": e.get("band") or a.band,
        "archetype": e.get("archetype"),
        "intent": e.get("intent", ""),
        "location": locations.location(a.name),
        "group": (st.group_of.get(a.name) or (None, None))[0],
        "group_design": (st.group_of.get(a.name) or (None, None))[1],
        "split": e.get("split"),
        "no_capture": bool(e.get("no_capture")),
        "rate": a.kind_rate(kind),
        "ranged": kind != "land",
        "slots": [dict(_species_view(sp, st, a.name), slot=i, rate=rates[i],
                       level_min=lo, level_max=hi, odds=odds[i])
                  for i, ((sp, lo, hi)) in enumerate(slots)],
        "day": a.data.get("day"), "night": a.data.get("night"),
        "day_labels": [dex.display_name(s) for s in (a.data.get("day") or [])],
        "night_labels": [dex.display_name(s)
                         for s in (a.data.get("night") or [])],
        # The caught state of each day and night species, so a slot row on
        # those tabs ticks, and shows as caught or duped, the species it
        # holds then rather than the morning table's (Ian, 2026-09-30).
        "day_views": [_species_view(s, st, a.name)
                      for s in (a.data.get("day") or [])],
        "night_views": [_species_view(s, st, a.name)
                        for s in (a.data.get("night") or [])],
        "merged": merged_view(slots),
        "merged_layers": merged_layers,
        "water": water,
        "rungs": rung_rows,
        "metrics": m,
        "caught_metrics": c,
        "rarest_label": dex.display_name(m["rarest_species"])
                        if m["rarest_species"] else None,
        "best_uplift_label": dex.display_name(m["best_uplift_species"])
                             if m["best_uplift_species"] else None,
        "findings": [f._asdict() for f in findings],
        "honey": honey_view(st.honey_stems.get(a.name), e.get("split") or _first_split(e, st),
                            st, a.name),
    }


@functools.lru_cache(maxsize=1)
def _captures():
    # Parked areas leave the dex's "where it is met" as well as the area list.
    out = {}
    for species, rows in pokedex.captures().items():
        kept = [r for r in rows if not parked(r["area"])]
        if kept:
            out[species] = kept
    return out


def _transparent_background(data):
    """Make palette entry 0 transparent before serving a sprite.

    The sprites carry no alpha: the colour the game treats as transparent is
    simply the first palette entry, so a browser draws every sprite inside a
    beige box. A tRNS chunk saying entry 0 is clear is the same statement the
    game makes when it draws one, and it is four bytes of header around a byte
    array, so the file is otherwise untouched."""
    if b"tRNS" in data or b"PLTE" not in data:
        return data
    at = data.find(b"PLTE")
    length = int.from_bytes(data[at - 4:at], "big")
    end = at + 4 + length + 4                    # past PLTE's own checksum
    payload = b"tRNS" + bytes([0] + [255] * (length // 3 - 1))
    chunk = (len(payload) - 4).to_bytes(4, "big") + payload \
        + zlib.crc32(payload).to_bytes(4, "big")
    return data[:end] + chunk + data[end:]


def _calc_sprite_files():
    """{cleaned Showdown name: (front sprite, party icon)} as paths under the
    repo, for the calculator's sprite URLs: every species, and every form the
    picker offers. A form without an icon of its own borrows its species'."""
    root = model.repo_root()
    base = os.path.join(root, "res", "pokemon")
    out = {}
    for sp in pokedex.species_list(root):
        name = canon.showdown_name(sp)
        if not name:
            continue
        folder = os.path.join(base, pokedex.folder_of(sp))
        front = os.path.join(folder, "male_front.png")
        if not os.path.isfile(front):
            front = os.path.join(folder, "female_front.png")
        out[calc_export.clean(name)] = (front, os.path.join(folder, "icon.png"))
    for name, (sp, form) in calc_export.form_folders().items():
        folder = os.path.join(base, pokedex.folder_of(sp))
        icon = os.path.join(folder, "forms", form, "icon.png")
        out[calc_export.clean(name)] = (
            os.path.join(folder, "forms", form, "front.png"),
            icon if os.path.isfile(icon) else os.path.join(folder, "icon.png"))
    return out


@functools.lru_cache(maxsize=1)
def _calc_item_icons():
    """{cleaned item name: icon PNG path}, from each item's own record: its
    display name, and the icon sprite it names under res/items/icons/."""
    root = model.repo_root()
    base = os.path.join(root, "res", "items")
    out = {}
    for f in os.listdir(os.path.join(base, "data")):
        try:
            with open(os.path.join(base, "data", f), encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            continue
        sprite = ((raw.get("icon") or {}).get("sprite") or "").replace("_NCGR", "")
        path = os.path.join(base, "icons", sprite + ".png")
        if raw.get("name") and os.path.isfile(path):
            out.setdefault(calc_export.clean(raw["name"]), path)
    return out


def calc_item_icon(filename):
    """A held item's icon for the calculator (img/items/<name>.png), from
    res/items/icons/, with palette entry 0 made clear as the sprites are."""
    path = _calc_item_icons().get(calc_export.clean(filename.rsplit(".", 1)[0]))
    if not path:
        return None
    with open(path, "rb") as f:
        return _transparent_background(f.read())


def calc_sprite(sprite_set, filename):
    """The calculator asks for ./img/<set>/<showdown name>.<ext>. Answer from
    Oxide's own sprites, as an SVG that shows the sheet's first frame at the
    size the calculator expects: a party icon for its box ("pokesprite") and
    the front sprite everywhere else. The PNG rides inside as a data URI,
    because an SVG drawn as an image may not load anything external."""
    files = _calc_sprite_files().get(calc_export.clean(filename.rsplit(".", 1)[0]))
    if not files:
        return None
    icon = sprite_set == "pokesprite"
    path, frame, sheet = (files[1], 32, (32, 64)) if icon else (files[0], 80, (160, 80))
    try:
        with open(path, "rb") as f:
            png = _transparent_background(f.read())
    except OSError:
        return None
    data = base64.b64encode(png).decode()
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{frame}" height="{frame}" '
            f'viewBox="0 0 {frame} {frame}"><image width="{sheet[0]}" height="{sheet[1]}" '
            f'style="image-rendering:pixelated" href="data:image/png;base64,{data}"/></svg>'
            ).encode()


def dex_list():
    """Every species in the tree, as one row each: what the list view needs and
    nothing it does not, because there are over 650 of them."""
    root = model.repo_root()
    caught = _captures()
    rows = []
    for species in pokedex.species_list(root):
        rec = pokedex.load(root, species)
        if rec is None:
            continue
        d = pokedex.delta(root, species)
        rows.append({
            "species": species,
            "folder": rec["folder"],
            "name": rec["name"],
            "types": rec["types"],
            # Every ability, the hidden one included, so the list can be
            # searched by ability (Ian, 2026-10-13).
            "abilities": rec["abilities"] + ([rec["hidden_ability"]] if rec["hidden_ability"] else []),
            "bst": rec["bst"],
            "stats": rec["stats"],
            "new": bool(d and d.get("new")),
            "changed": bool(d and not d.get("new")),
            "bst_delta": (d or {}).get("bst"),
            # Against the species' real self, which is the only comparison the
            # ported ones have: vanilla Platinum has never heard of them.
            "canon_delta": (canon.delta(species, rec) or {}).get("bst"),
            "appearances": len(caught.get(species) or []),
            "weather": pokedex.weather_abilities(root, species),
        })
    return {"rows": rows, "count": len(rows)}


def dex_detail(species):
    """One species, with what changed from vanilla, where it is met, and what
    every type does to it."""
    root = model.repo_root()
    species = species.upper()
    if not species.startswith("SPECIES_"):
        species = "SPECIES_" + species
    rec = pokedex.load(root, species)
    if rec is None:
        return {"error": "no such species"}
    chart = pokedex.type_chart(root)
    matchups = {}
    for attacking in sorted({a for a, _ in chart}):
        mult = pokedex.effectiveness(chart, attacking, rec["types"])
        if mult != 1.0:
            matchups[attacking] = mult
    out = dict(rec)
    out["delta"] = pokedex.delta(root, species)
    out["vanilla"] = pokedex.load(root, species, "main")
    out["canon"] = canon.delta(species, rec)
    out["canon_name"] = canon.showdown_name(species)
    out["sprites"] = pokedex.sprites(root, species)
    out["captures"] = _captures().get(species) or []
    out["weather"] = pokedex.weather_abilities(root, species)
    out["matchups"] = matchups
    moves = pokedex.moves(root)
    out["learnset"] = []
    for lv, mv in rec["learnset"]:
        m = moves.get(mv) or {}
        out["learnset"].append({
            "level": lv, "move": mv,
            "label": m.get("name") or dex.display_name(mv),
            "type": m.get("type"), "class": m.get("class"),
            "power": m.get("power"), "accuracy": m.get("accuracy"),
            "pp": m.get("pp"),
        })
    # What each ability does, in the game's own words, beside its name.
    says = pokedex.ability_descriptions(root)
    out["ability_text"] = {a: says.get(a) for a in rec["abilities"] + [rec["hidden_ability"]] if a}
    # The other three ways a species learns a move, with the numbers the
    # moves column's tabs show beside the level-up list's (the redesign,
    # 2026-09-29); each opens its move.
    by_machine = pokedex.machines(root)
    brief = lambda mv, **kw: dict(kw, move=mv, type=(moves.get(mv) or {}).get("type"),
                                  label=(moves.get(mv) or {}).get("name")
                                  or dex.display_name(mv),
                                  **{k: (moves.get(mv) or {}).get(k)
                                     for k in ("class", "power", "accuracy")})
    out["machine_moves"] = [brief(by_machine[t], machine=t) for t in rec["by_tm"]
                            if t in by_machine]
    # The tutor list: the moves a tutor teaches come first, each with the
    # tutor's place; the rest is only the trainers' palette (Ian, 2026-12-24).
    tutor = pokedex.tutors(root)
    out["tutor_moves"] = ([brief(mv, place=tutor[mv]) for mv in rec["by_tutor"] if mv in tutor]
                          + [brief(mv, place=None) for mv in rec["by_tutor"] if mv not in tutor])
    out["egg_moves"] = [brief(mv) for mv in rec["egg_moves"]]
    # An evolved species hatches as its first stage, so a trainer's team may
    # carry any earlier stage's egg moves (the egg lists are the trainers'
    # palette); the Dex lists them too (Ian, 2026-10-15). The species' own come
    # first, then each earlier stage's, nearest first, credited to that stage.
    seen_egg = set(rec["egg_moves"])
    for pre in pokedex.earlier_stages(root, species):
        prec = pokedex.load(root, pre) or {}
        for mv in prec.get("egg_moves") or []:
            if mv not in seen_egg:
                seen_egg.add(mv)
                out["egg_moves"].append(dict(brief(mv), stage=prec.get("name")))
    # The moves only an earlier stage learns by level-up (Ian, 2026-10-13):
    # kept through evolving if learnt before it, and not on this species' own
    # level-up, machine or tutor lists. Nearest stage first, each move once.
    own = ({mv for _lv, mv in rec["learnset"]} | {m["move"] for m in out["machine_moves"]}
           | set(rec["by_tutor"]))
    out["prevo_moves"] = []
    for pre in pokedex.earlier_stages(root, species):
        prec = pokedex.load(root, pre) or {}
        for lv, mv in prec.get("learnset") or []:
            if mv not in own:
                own.add(mv)
                out["prevo_moves"].append(dict(brief(mv), level=lv, stage=prec.get("name")))
    # Which moves its place in the line decides, for the lists' tags.
    out["line_moves"] = pokedex.line_moves(root, species)
    # A mega is entered twice, once under the day method and once under the
    # night one, which is how the tree holds an alt-evolution. That is one
    # forme, not two evolutions.
    seen, evolutions = set(), []
    for evo in rec["evolutions"]:
        if evo["into"] in seen:
            continue
        seen.add(evo["into"])
        into = pokedex.load(root, evo["into"]) if evo["into"] else None
        evo = dict(evo, label=into["name"] if into else None,
                   folder=into["folder"] if into else None)
        evolutions.append(evo)
    out["evolutions"] = [e for e in evolutions if not e["form"]]
    out["formes"] = [e for e in evolutions if e["form"]]
    # The captures index is per species, not per line: after the evolution pass
    # a table that used to hold Litten holds Torracat, so the page has to be able
    # to say where the rest of the line is met.
    caps = _captures()
    line_id = None
    try:
        line_id = dex.line_of(root, species)
    except Exception:
        line_id = None
    members = dex.members_of_line(root, line_id) if line_id else []
    out["line"] = []
    for member in members:
        rec_m = pokedex.load(root, member)
        if rec_m is None:
            continue
        out["line"].append({
            "species": member,
            "label": rec_m["name"],
            "folder": rec_m["folder"],
            "appearances": len(caps.get(member) or []),
            # Where this member is met, which the page shows under it.
            "captures": caps.get(member) or [],
            "evolutions": rec_m["evolutions"],
            "bst": rec_m["bst"],
            "mega_of": rec_m["mega_of"],
        })
    # A mega shares its base's line but is not a stage of it, so it belongs with
    # the formes rather than in the chain.
    out["line"] = [m for m in out["line"] if not m["mega_of"]]
    out["line"] = _in_stage_order(out["line"])
    return out


def _in_stage_order(line):
    """The line from its first stage out, each member marked with its stage.

    Members come from the line index sorted by name, which read Incineroar,
    Litten, Torracat. Walk the evolutions instead, from the member nothing
    evolves into; a branch (Eevee's eight) is siblings at one stage, in the
    order the game lists them."""
    by_species = {m["species"]: m for m in line}
    into = {m["species"]: [e["into"] for e in m["evolutions"]
                           if not e["form"] and e["into"] in by_species]
            for m in line}
    evolved = {t for targets in into.values() for t in targets}
    frontier = [m["species"] for m in line if m["species"] not in evolved]
    stage, seen, out = 0, set(), []
    while frontier:
        nxt = []
        for sp in frontier:
            if sp in seen:
                continue
            seen.add(sp)
            out.append(dict(by_species[sp], stage=stage))
            nxt.extend(into[sp])
        frontier, stage = nxt, stage + 1
    # Anything the walk cannot reach still shows, after the rest.
    out.extend(dict(m, stage=stage) for m in line if m["species"] not in seen)
    return out


def _move_name(move):
    move = move.upper()
    return move if move.startswith("MOVE_") else "MOVE_" + move


# The order a type chart is usually printed in, which is the one a player
# knows by sight. A type the engine has and this lacks goes on the end.
TYPE_ORDER = ("NORMAL", "FIRE", "WATER", "ELECTRIC", "GRASS", "ICE", "FIGHTING", "POISON",
              "GROUND", "FLYING", "PSYCHIC", "BUG", "ROCK", "GHOST", "DRAGON", "DARK",
              "STEEL", "FAIRY")


def type_table():
    """The whole type chart, for the top bar's reference panel (Ian,
    2026-12-25): the types in the usual printed order, and for each attacking
    type what it does to each defending one where that is not 1x. Read from
    the engine's own table, so it is this fork's chart whatever that becomes."""
    chart = pokedex.type_chart(model.repo_root())
    seen = {t for pair in chart for t in pair}
    types = [t for t in TYPE_ORDER if t in seen] + sorted(seen - set(TYPE_ORDER))
    return {"types": types,
            "chart": {a: {d: chart[(a, d)] for d in types if (a, d) in chart} for a in types}}


def move_list():
    """Every move in the tree, one row each, with what changed from vanilla and
    how many species learn it."""
    root = model.repo_root()
    moves = pokedex.moves(root)
    vanilla = pokedex.vanilla_moves(root)
    learnt = pokedex.learners(root)
    rows = []
    for move, rec in sorted(moves.items(), key=lambda kv: kv[1]["id"] or 0):
        if move == "MOVE_NONE":
            continue
        d = pokedex.move_delta(rec, vanilla.get(move))
        rows.append({
            "move": move, "id": rec["id"], "name": rec["name"],
            "type": rec["type"], "class": rec["class"], "power": rec["power"],
            "accuracy": rec["accuracy"], "pp": rec["pp"],
            "priority": rec["priority"], "effect": rec["effect"],
            "stub": rec["stub"],
            "new": bool(d and d.get("new")),
            "changed": bool(d and not d.get("new")),
            "learners": len({r["species"] for r in learnt.get(move) or []}),
        })
    return {"rows": rows, "count": len(rows)}


_FLOOR = re.compile(r"^(B?\d+F|[IVX]+)$")


def _place_words(header):
    """A map header's constant as a place a person would name:
    MAP_HEADER_VEILSTONE_STORE_3F reads "Veilstone Store 3F"."""
    words = (header or "")[len("MAP_HEADER_"):].split("_") if (header or "").startswith("MAP_HEADER_") else []
    return " ".join(w if _FLOOR.match(w) else w.capitalize() for w in words)


def machine_sources():
    """Where each TM and HM comes from, {"TM26": {...}}, from the reward
    table's placements (docs/oxide/reward-placements.tsv, which
    place_rewards.py puts into the game): how it is had, in words, the split
    and the copies. The Moves tab showed only the TM's number before."""
    out = {}
    path = os.path.join(model.repo_root(), "docs", "oxide", "reward-placements.tsv")
    try:
        lines = [ln.rstrip("\n").split("\t") for ln in open(path, encoding="utf-8") if not ln.startswith("#")]
    except OSError:
        return out
    head = lines[0]
    for cells in lines[1:]:
        r = dict(zip(head, cells + [""] * (len(head) - len(cells))))
        m = re.match(r"ITEM_((?:TM|HM)\d+)$", r.get("reward", ""))
        if not m:
            continue
        place = _place_words(r["map"])
        who = " ".join(w.capitalize() for w in r["trainer_id"][len("TRAINER_"):].split("_")) if r["trainer_id"] else ""
        badges = f", from {r['badges']} badges" if r["badges"] else ""
        how = {"trainer": f"the reward for beating {who} at {place}",
               "ball": f"an item ball at {place}",
               "mart": f"bought once at {place}{badges}",
               "prize": f"a Game Corner prize, bought once{badges}",
               "gift": f"a gift at {place}"}.get(r["kind"], f"at {place}")
        copies = int(r["copies"] or 1)
        out[m.group(1)] = {"how": how, "kind": r["kind"], "split": r["split"], "copies": copies, "place": place,
                           "words": f"{how}, in {r['split']}'s split, {copies} cop{'y' if copies == 1 else 'ies'}"}
    return out


def move_detail(move):
    """One move, with what changed from vanilla and every species that learns
    it: how, at what level, and the earliest split a player can meet it wild,
    which is the question an author asks of a move."""
    root = model.repo_root()
    move = _move_name(move)
    rec = pokedex.moves(root).get(move)
    if rec is None:
        return {"error": "no such move"}
    was = pokedex.vanilla_moves(root).get(move)
    split_rank = progression.split_index(model.load_sidecar())
    caps = _captures()
    out = dict(rec)
    out["delta"] = pokedex.move_delta(rec, was)
    out["vanilla"] = was
    out["machine"] = next((m for m, mv in pokedex.machines(root).items()
                           if mv == move), None)
    source = machine_sources().get(out["machine"])
    out["machine_source"] = source
    # The tutor's place, or None when no tutor teaches it and its tutor
    # learners are only the trainers' palette.
    out["tutor_place"] = pokedex.tutors(root).get(move)
    learners = []
    for row in pokedex.learners(root).get(move) or []:
        sp = pokedex.load(root, row["species"])
        met = caps.get(row["species"]) or []
        splits = sorted({c["split"] for c in met if c.get("split")},
                        key=lambda s: split_rank.get(s, 99))
        first = splits[0] if splits else None
        # A machine's learner can have the move from the later of two splits:
        # the one it is first met in, and the one the TM comes in.
        can = first
        if row["how"] == "machine" and source and first:
            can = max(first, source["split"], key=lambda sp_: split_rank.get(sp_, 99))
        learners.append(dict(row, label=sp["name"], folder=sp["folder"],
                             types=sp["types"], appearances=len(met),
                             first_split=first, move_split=can))
    # Grouped by how, then by level for level-up, then by how early a player
    # can have the species at all, so the top of each group is the answer to
    # "who is the first thing that can use this".
    how = {h: i for i, h in enumerate(pokedex.LEARN_KINDS)}
    learners.sort(key=lambda r: (how[r["how"]], r["level"] or 0,
                                 split_rank.get(r["first_split"], 99),
                                 r["label"]))
    out["learners"] = learners
    return out


class AILookup:
    """The trainer AI lookup (tools/oxide/ai_lookup.py), served at /ai/ so the
    top bar can link to it (Ian, 2026-12-25). The page is the one that tool
    writes, made by running the tool itself, so nothing of it is copied here
    and it always describes the tree this server reads. It takes about ten
    seconds to write, so it is made once when the server starts and again
    only when a file it is written from has changed."""

    # What the page is written from, besides every move's data.
    SOURCES = ("tools/oxide/ai_lookup.py", "tools/oxide/ai_lookup_page.html",
               "src/battle/trainer_ai/script.s", "src/battle/trainer_ai/trainer_ai.c",
               "docs/oxide/battle-ai/how-the-ai-plays.md")
    FILES = {"index.html": "text/html; charset=utf-8", "data.json": "application/json"}

    def __init__(self):
        self.lock = threading.Lock()
        self.folder = None
        self.stamp = None
        self.error = None

    def _stamp(self, root):
        out = []
        for rel in self.SOURCES:
            st = os.stat(os.path.join(root, rel))
            out.append((rel, st.st_mtime_ns, st.st_size))
        with os.scandir(os.path.join(root, "res", "moves")) as moves:
            newest = max((os.stat(os.path.join(e.path, "data.json")).st_mtime_ns
                          for e in moves if e.is_dir()
                          and os.path.exists(os.path.join(e.path, "data.json"))), default=0)
        return tuple(out) + (newest,)

    def file(self, name):
        """(bytes, content type) of one of the page's two files, or
        (None, why) when the tool could not write the page."""
        if name not in self.FILES:
            return None, "no such file"
        root = model.repo_root()
        with self.lock:
            try:
                stamp = self._stamp(root)
            except OSError as e:
                return None, f"The AI lookup's files are missing: {e}"
            if stamp != self.stamp:
                folder = self.folder or tempfile.mkdtemp(prefix="oxidex-ai-")
                run = subprocess.run([sys.executable, os.path.join(root, "tools", "oxide", "ai_lookup.py"),
                                      "page", folder], cwd=root, capture_output=True, text=True)
                self.folder, self.stamp = folder, stamp
                self.error = None if run.returncode == 0 else (
                    "tools/oxide/ai_lookup.py could not write its page:\n" + (run.stderr or run.stdout)[-2000:])
            if self.error:
                return None, self.error
            with open(os.path.join(self.folder, name), "rb") as f:
                return f.read(), self.FILES[name]

    def warm(self):
        self.file("index.html")


AI_LOOKUP = AILookup()


class LineTester:
    """The Battle tab's worker (linetester.py), started on the first request
    and kept running: the simulator keeps state in its modules, and the
    tester wraps a few of its functions, so it runs in a process of its own
    rather than in this server's threads. One request at a time, one JSON
    line each way; its own messages go to a log in the temporary folder. It
    stops with the server, when its input closes."""

    def __init__(self):
        self.proc = None
        self.lock = threading.Lock()
        self.log = os.path.join(tempfile.gettempdir(), "oxidex-linetester.log")

    def start(self):
        root = model.repo_root()
        env = dict(os.environ, PYTHONPATH=root)
        with open(self.log, "a") as log:
            self.proc = subprocess.Popen(
                [sys.executable, "-m", "tools.oxide.encounters.linetester", "--serve"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, cwd=root, env=env,
                text=True, bufsize=1)

    def restart(self):
        """Stop the worker, so the next request starts one that reads the
        game's files afresh (the simulator keeps what it has read)."""
        with self.lock:
            if self.proc is not None and self.proc.poll() is None:
                self.proc.stdin.close()
                try:
                    self.proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.proc.terminate()
            self.proc = None
        return {"restarted": True}

    def ask(self, req):
        if req.get("op") == "restart":
            return self.restart()
        with self.lock:
            for _attempt in range(2):
                if self.proc is None or self.proc.poll() is not None:
                    self.start()
                try:
                    self.proc.stdin.write(json.dumps(req) + "\n")
                    self.proc.stdin.flush()
                    answer = self.proc.stdout.readline()
                except (BrokenPipeError, OSError):
                    answer = ""
                if answer:
                    return json.loads(answer)
                self.proc = None
            return {"error": f"the line tester's worker stopped; its log is {self.log}"}


LINETESTER = LineTester()


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=UI, **kw)

    def log_message(self, fmt, *args):
        pass

    def translate_path(self, path):
        # /calc/... is the vendored calculator; everything else is the tool.
        bare = urllib.parse.urlparse(path).path
        if bare == "/calc" or bare.startswith("/calc/"):
            self.directory = CALC
            return super().translate_path(path[len("/calc"):] or "/")
        self.directory = UI
        return super().translate_path(path)

    def end_headers(self):
        # Everything here is read from disk per request, so a cached copy is
        # only ever a way to be shown yesterday's tool. That is not theoretical:
        # a stale page is indistinguishable from a view that was never built.
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _sprite(self, folder, kind, form=None):
        """A species' sprite straight out of res/. The PNGs are indexed colour
        with their own palette, so a browser draws them as they are; a front or
        back sheet is two frames side by side, which the page crops. `form`
        names a form folder (heat for Rotom Heat), whose front and back sheets
        are forms/<form>/front.png and back.png, for either gender; a form
        without that sheet falls back to the species' own."""
        kind = kind.replace(".png", "")
        if kind not in pokedex.SPRITES or "/" in folder or ".." in folder:
            return self._send({"error": "no such sprite"}, 404)
        path = os.path.join(model.repo_root(), "res", "pokemon", folder,
                            kind + ".png")
        side = kind.split("_")[-1]
        if form and re.fullmatch(r"[a-z0-9_]+", form) and side in ("front", "back"):
            own = os.path.join(model.repo_root(), "res", "pokemon", folder, "forms", form,
                               side + ".png")
            path = own if os.path.isfile(own) else path
        try:
            with open(path, "rb") as f:
                body = _transparent_background(f.read())
        except OSError:
            return self._send({"error": "no such sprite"}, 404)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _trainer_sprite(self, folder):
        """A trainer class's front sprite, res/trainers/classes/<folder>/
        front.png, for the Trainers tab's team sheet (the redesign,
        2026-09-29). Like a species' sprite it is indexed colour with the
        game's clear colour in palette entry 0, made clear the same way; an
        animated class is a strip of frames down the image, which the page
        crops to the first."""
        folder = folder.replace(".png", "")
        if "/" in folder or ".." in folder or not folder:
            return self._send({"error": "no such trainer sprite"}, 404)
        path = os.path.join(model.repo_root(), "res", "trainers", "classes", folder, "front.png")
        try:
            with open(path, "rb") as f:
                body = _transparent_background(f.read())
        except OSError:
            return self._send({"error": "no such trainer sprite"}, 404)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _doc(self, url, ref):
        """/doc is every document, /doc/<repo path> one of them, both read
        fresh from disk or from `ref`; nothing here writes."""
        rel = urllib.parse.unquote(url.path[len("/doc"):])
        try:
            if rel.strip("/"):
                body, code = docview.document_page(model.repo_root(), rel, ref), 200
            else:
                body, code = docview.index_page(model.repo_root(), ref), 200
        except docview.DocError as exc:
            body, code = docview.error_page(exc), exc.code
        except Exception as exc:        # a renderer bug shows, not a dropped connection
            body, code = docview.error_page(f"the viewer failed: {exc!r}"), 500
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        ref = (q.get("ref") or [None])[0] or None
        kind = (q.get("kind") or ["land"])[0]
        parts = [p for p in url.path.split("/") if p]

        if len(parts) == 4 and parts[:2] == ["calc", "img"]:
            items = parts[2] == "items"
            body = calc_item_icon(parts[3]) if items else calc_sprite(parts[2], parts[3])
            if body is not None:
                self.send_response(200)
                self.send_header("Content-Type", "image/png" if items else "image/svg+xml")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
        # Oxide's documents, rendered in the tool's style (docview.py), for
        # the links the doc-links skill gives Ian.
        if parts and parts[0] == "doc":
            return self._doc(url, ref)
        # The trainer AI lookup's own page and its data (AILookup).
        if parts and parts[0] == "ai":
            if len(parts) == 1 and not url.path.endswith("/"):
                self.send_response(302)
                self.send_header("Location", "/ai/")
                self.end_headers()
                return
            body, kind_ = AI_LOOKUP.file(parts[1] if len(parts) > 1 else "index.html")
            if body is None:
                body, kind_, code = kind_.encode(), "text/plain; charset=utf-8", 404 if kind_ == "no such file" else 500
            else:
                code = 200
            self.send_response(code)
            self.send_header("Content-Type", kind_)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if not parts or parts[0] != "api":
            return super().do_GET()
        # /api alone, or /api/area, /api/move or /api/sprite without the name
        # they need, is an unknown endpoint like any other, not a crash.
        if len(parts) < 2 or (parts[1] in ("area", "move", "sprite", "trainer-sprite", "trainer", "pair") and len(parts) < 3):
            return self._send({"error": "unknown endpoint"}, 404)
        # The Sync bridge (savewatch.py): the save's state for the Calc tab's
        # save bar, or its party and boxes packed for the calculator's Sync.
        # The run companion's page, /live.html, asks for this once a second.
        if parts[1] == "live":
            try:
                return self._send(companion.COMPANION.view())
            except Exception as exc:
                return self._send({"error": f"{type(exc).__name__}: {exc}"}, 500)
        if parts[1] == "save":
            if len(parts) > 2 and parts[2] == "packed":
                try:
                    body = savewatch.WATCHER.packed()
                except Exception as exc:
                    return self._send({"error": f"{type(exc).__name__}: {exc}"}, 500)
                if body is None:
                    return self._send({"error": "no save read yet: set its path in the "
                                                "OxiDex's Calc tab"}, 404)
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            # The battle log in the same save (battlelog.py), named, and as
            # the calculator's Battle Log stores a save file's log.
            if len(parts) > 2 and parts[2] == "battlelog":
                try:
                    out = savewatch.WATCHER.battle_log()
                except Exception as exc:
                    return self._send({"error": f"{type(exc).__name__}: {exc}"}, 500)
                if out is None:
                    return self._send({"error": "no save read yet: set its path in the "
                                                "OxiDex's Calc tab"}, 404)
                return self._send(out)
            return self._send(savewatch.WATCHER.snapshot())
        try:
            st = State(ref)
            if parts[1] == "areas":
                areas = st.areas()
                findings = lint.lint_all(st.payload(areas), st.sidecar)
                by_area = {}
                for f in findings:
                    by_area.setdefault(f.target, []).append(f)
                g = A.game_metrics(
                    [a.slots for a in areas],
                    [st.entry(a.name).get("band") or a.band for a in areas])
                return self._send({
                    "ref": ref or "working tree",
                    "root": model.repo_root(),
                    "rows": [area_row(a, st, by_area) for a in areas]
                            + [scripted_row(s, st) for s in st.scripted],
                    "game": g,
                    "game_findings": [f._asdict() for f in findings
                                      if f.scope == "game"],
                    "thresholds": st.thresholds,
                    "kind_labels": KIND_LABELS,
                })
            if parts[1] == "area":
                name = urllib.parse.unquote(parts[2])
                if name in st.scripted_by_key:
                    return self._send(scripted_detail(st.scripted_by_key[name], st))
                return self._send(
                    area_detail(model.load_area(name, ref), st, kind))
            if parts[1] == "species":
                rows = [{"value": s, "label": dex.display_name(s)}
                        for s in species_universe()]
                rows.sort(key=lambda r: r["label"])
                return self._send({"species": rows})
            if parts[1] == "plan":
                area = (q.get("area") or [None])[0]
                species = (q.get("species") or [None])[0]
                if not area or not species:
                    return self._send({"error": "plan needs area and species"},
                                      400)
                areas, line_of, members_of = planner.plan_inputs()
                if not any(a["name"] == area for a in areas):
                    return self._send({"error": "no such area"}, 404)
                out = planner.plan(area, species, kind, areas, st.owned,
                                   line_of, members_of)
                out["lines"] = planner.describe(out, dex.display_name,
                                                _area_label, KIND_LABELS)
                return self._send(out)

            if parts[1] == "dex":
                return self._send(dex_list() if len(parts) < 3
                                  else dex_detail(parts[2]))
            # The Trainers tab (build plan item 28): every trainer the player
            # can fight, with its split and cap, and one trainer's team as the
            # game builds it.
            if parts[1] == "trainers":
                return self._send({"rows": trainers.listed(),
                                   "test": trainers.detail(model.repo_root(), testtrainer.STEM), "splits": trainers.split_order(),
                                   "caps": trainers.caps(),
                                   # Two trainers fought as one double (balance/pairs.py).
                                   "pairs": trainers.pair_rows(),
                                   "choices": trainers.choices(model.repo_root())})
            if parts[1] == "pair" and len(parts) > 2:
                # The page sends the key encoded ("+" as %2B).
                key = urllib.parse.unquote(parts[2])
                try:
                    return self._send(trainers.pair_detail(model.repo_root(), key))
                except (KeyError, FileNotFoundError):
                    return self._send({"error": f"no such pair: {key}"}, 404)
            if parts[1] == "saves":
                # Ian's uncommitted edits, for the header's badge (saves.py).
                return self._send(saves.pending(model.repo_root()))
            if parts[1] == "trainer-moves":
                # The three move lists for one team member (learnsets.py).
                species = (q.get("species") or [""])[0]
                if species not in set(species_universe()):
                    return self._send({"error": f"no such species: {species}"}, 404)
                form = int((q.get("form") or ["0"])[0] or 0)
                level = int((q.get("level") or ["100"])[0] or 100)
                return self._send(learnsets.lists(model.repo_root(), species, form,
                                                  max(1, min(level, 100))))
            if parts[1] == "trainer":
                try:
                    out = trainers.detail(model.repo_root(), parts[2])
                except (KeyError, FileNotFoundError):
                    return self._send({"error": f"no such trainer: {parts[2]}"}, 404)
                return self._send(out)
            if parts[1] == "moves":
                return self._send(move_list())
            if parts[1] == "types":
                return self._send(type_table())
            if parts[1] == "calc-data":
                out = calc_export.build()
                # A borrowed box (the Battle tab's "Open in Calc") whose fight
                # reads its trainer from a branch: that team, not the tree's.
                branch, stem = (q.get("branch") or [""])[0], (q.get("trainer") or [""])[0]
                if branch and stem:
                    root = model.repo_root()
                    try:
                        out = dict(out, formatted_sets=calc_trainers.sets_with(
                            root, stem, calc_trainers.branch_file(root, branch, stem)))
                    except (ValueError, KeyError) as exc:
                        return self._send({"error": str(exc)}, 404)
                return self._send(out)
            if parts[1] == "move":
                out = move_detail(parts[2])
                return self._send(out, 404 if "error" in out else 200)
            if parts[1] == "sprite":
                return self._sprite(parts[2], parts[3] if len(parts) > 3 else "icon",
                                    (q.get("form") or [None])[0])
            if parts[1] == "trainer-sprite":
                return self._trainer_sprite(parts[2])
            if parts[1] == "simulate":
                # One simulated run (the Simulator tab). The seed makes a box
                # reproducible; the page sends a fresh one to regenerate.
                split = (q.get("split") or ["League"])[0]
                deaths = int((q.get("deaths") or ["0"])[0] or 0)
                starter = (q.get("starter") or [None])[0] or None
                seed = (q.get("seed") or [None])[0]
                seed = int(seed) if seed not in (None, "") else None
                # The player's own picks (area to species, "" for unused), and
                # whether to start from the save the Sync bridge watches.
                locks = json.loads((q.get("locks") or ["{}"])[0] or "{}")
                start = None
                if (q.get("from_save") or ["0"])[0] == "1":
                    save = savewatch.WATCHER.current()
                    if save is None:
                        return self._send({"error": "no save read yet: set its path in "
                                                    "the Calc tab's save bar"}, 409)
                    start = simulate.start_from_save(save, st.encounters, split)
                    if start["split"] and progression.split_index(st.sidecar).get(start["split"], 0) \
                            > progression.split_index(st.sidecar).get(split, 0):
                        return self._send({"error": f"the save is already in {start['split']}'s "
                                                    f"split, past {split}"}, 409)
                if len(parts) > 2 and parts[2] == "confidence":
                    out = simulate.confidence(split, max(0, min(deaths, 60)), starter, locks,
                                              start, seed=seed or 0)
                    return self._send(out)
                out = simulate.run(split, max(0, min(deaths, 60)), starter, seed, locks=locks,
                                   start=start)
                if start:
                    out["from_save"] = {"split": start["split"], "used": sorted(start["used"]),
                                        "unmatched": start["unmatched"],
                                        "graveyard": start["graveyard"]}
                out["splits"] = [sp for sp in progression.SPLITS if sp != "Post"]
                # Each split's cap, for the run's split headers (the redesign).
                out["caps"] = {sp: progression.cap_of(st.sidecar, sp) for sp in out["splits"]}
                out["starters"] = [{"value": sp, "label": dex.display_name(sp)} for sp in
                                   next(src["pool"] for src in st.scripted
                                        if src["kind"] == "starter")]
                return self._send(out)
            # Which Pokemon a run ends up with (the Likelihood tab), worked out in
            # the background when the tables changed.
            if parts[1] == "likelihood":
                return self._send(likelihood.KEEPER.view())
            # The alpha checklist (alpha readiness step 17): every zone in
            # walking order with what the player meets there (alpha.py).
            if parts[1] == "alpha" and len(parts) == 2:
                return self._send(alpha.build(model.repo_root()))
            # Its ticks from the watched save, and the run's notes.
            if parts[1:] == ["alpha", "state"]:
                return self._send(alpha_state())
            # What there is to pick up in each place, and which rows are had
            # (areaitems.py); the state alone answers every later look.
            if parts[1] == "items":
                had = areaitems.state(savewatch.WATCHER.raw()[0])
                return self._send(had if parts[2:] == ["state"] else dict(areaitems.build(), state=had))
            if parts[1] == "caught":
                return self._send({
                    "encounters": st.encounters,
                    "caught": sorted(st.caught),
                    "owned": sorted(st.owned),
                })
        except FileNotFoundError:
            return self._send({"error": "no such area"}, 404)
        except Exception as exc:
            return self._send({"error": f"{type(exc).__name__}: {exc}"}, 500)
        return self._send({"error": "unknown endpoint"}, 404)

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        try:
            body = self._body()

            # Caught state is global: ticking a species here changes the odds
            # on every other table too, which is the point of the dupes
            # clause. Stored once, server side, rather than per page.
            # The alpha checklist's notes (alphanotes.py): one row's fields,
            # stamped from the watched save and the bridge; the export to the
            # repo; and a new run, which sets the current one aside.
            if parts[:3] == ["api", "alpha", "feedback"]:
                entry = alphanotes.record(model.repo_root(), body.get("key"), body.get("fields") or {},
                                          label=body.get("label") or "", zone=body.get("zone"),
                                          split=body.get("split"), raw=savewatch.WATCHER.raw())
                return self._send({"key": body.get("key"), "entry": entry})
            if parts[:3] == ["api", "alpha", "export"]:
                root = model.repo_root()
                order = [(s["split"], z["zone"]) for s in alpha.build(root)["splits"] for z in s["zones"]]
                paths = alphanotes.export(root, order)
                return self._send({"written": [os.path.relpath(p, root) for p in paths]})
            if parts[:3] == ["api", "alpha", "newrun"]:
                return self._send({"feedback": alphanotes.new_run(model.repo_root(), body.get("name"))})
            # A Pokemon the companion marked dead that is not, or the reverse.
            if parts == ["api", "live", "mark"]:
                companion.COMPANION.spare(body.get("personality"), bool(body.get("alive")))
                return self._send(companion.COMPANION.view())
            if parts == ["api", "items"]:
                raw = savewatch.WATCHER.raw()[0]
                if body.get("clear"):
                    areaitems.clear_picked()
                elif body.get("id") in areaitems.build()["rows"]:
                    areaitems.set_picked(body["id"], bool(body.get("had")), raw)
                else:
                    return self._send({"error": "no such item"}, 404)
                return self._send(areaitems.state(raw))
            if len(parts) >= 2 and parts[0] == "api" and parts[1] == "caught":
                enc = load_encounters()
                if body.get("clear") and "area" not in body:
                    enc = {}
                else:
                    area = body.get("area")
                    if not area:
                        return self._send({"error": "which area?"}, 400)
                    if area.startswith(scripted.KEY_PREFIX):
                        src = scripted.by_key().get(area)
                        if src is None:
                            return self._send({"error": "no such source"}, 404)
                        if body.get("species") not in (None, *src["pool"]):
                            return self._send({"error": "that source cannot give "
                                               f"{body.get('species')}"}, 400)
                    else:
                        model.load_area(area)      # 404s if it does not exist
                    if body.get("clear") or body.get("caught") is False:
                        if body.get("species") in (None, enc.get(area)):
                            enc.pop(area, None)
                    else:
                        sp = body.get("species")
                        if sp not in set(species_universe()):
                            return self._send(
                                {"error": f"no such species: {sp}"}, 400)
                        enc[area] = sp             # one encounter per area
                save_encounters(enc)
                st = State(None)
                return self._send({"encounters": st.encounters,
                                   "caught": sorted(st.caught),
                                   "owned": sorted(st.owned)})

            # The team builder (trainers.py): /preview rebuilds an unsaved team
            # and lints it, writing nothing; a bare POST saves it, refusing on
            # a lint error or a packer failure with the findings.
            # "Commit my edits": the tool's own writes, checked, committed on
            # ian-saves and pushed (saves.py). It refuses anywhere else.
            # The save file the Sync bridge watches, set from the Calc tab.
            # Only the setting is written; the save itself is only ever read.
            if parts[:3] == ["api", "save", "path"]:
                savewatch.WATCHER.set_path(str(body.get("path") or ""))
                savewatch.WATCHER.check()
                return self._send(savewatch.WATCHER.snapshot())

            # The Battle tab (docs/oxide/line-tester.md): every request goes
            # to the line tester's worker as it is, and its answer comes back.
            if parts == ["api", "battle"]:
                out = LINETESTER.ask(body)
                return self._send(out, 400 if "error" in out else 200)

            if parts[:3] == ["api", "saves", "commit"]:
                try:
                    out = saves.commit(model.repo_root())
                except saves.CommitRefused as exc:
                    return self._send({"error": str(exc)}, 409)
                return self._send(out, 200 if out.get("pushed") else 502)

            # A pair (trainers.pair_*): edits to either side, keyed by file
            # name; /preview rebuilds and lints them, and a plain POST saves
            # both or neither.
            if len(parts) >= 3 and parts[0] == "api" and parts[1] == "pair":
                root, key, edits = model.repo_root(), urllib.parse.unquote(parts[2]), body.get("data")
                try:
                    if len(parts) > 3 and parts[3] == "preview":
                        return self._send(trainers.pair_preview(root, key, edits))
                    out = trainers.pair_save(root, key, edits)
                except KeyError:
                    return self._send({"error": f"no such pair: {key}"}, 404)
                except trainers.SaveRefused as exc:
                    return self._send({"error": str(exc), "findings": exc.findings}, 409)
                return self._send({"changed": out, "detail": trainers.pair_detail(root, key)})

            # The Test Trainer (testtrainer.py): its team is kept after every
            # edit without an error; a copy, a new place and a copy taken
            # back are asked for by name.
            if parts == ["api", "test-trainer"]:
                root, what, stem = model.repo_root(), body.get("do"), body.get("stem")
                if what == "keep":
                    try:
                        findings, kept = testtrainer.save(root, body.get("data") or {}), True
                    except trainers.SaveRefused as exc:
                        findings, kept = exc.findings, False
                    shown = trainers.preview(root, testtrainer.STEM, body.get("data") or {})["detail"]
                    return self._send({"detail": shown, "findings": findings, "kept": kept,
                                       "sets": calc_trainers.test_sets(root)})
                if what == "copy":
                    testtrainer.copy(root, stem)
                elif what == "place":
                    testtrainer.stand_in(root, stem)
                elif what == "back":
                    testtrainer.take_back(root)
                elif what != "text":
                    return self._send({"error": f"unknown request {what}"}, 404)
                return self._send({"detail": trainers.detail(root, testtrainer.STEM), "text": testtrainer.text(root),
                                   "sets": calc_trainers.test_sets(root)})

            if len(parts) >= 3 and parts[0] == "api" and parts[1] == "trainer":
                root, stem, data = model.repo_root(), parts[2], body.get("data")
                if not isinstance(data, dict):
                    return self._send({"error": "send the trainer as data"}, 400)
                if len(parts) > 3 and parts[3] == "preview":
                    return self._send(trainers.preview(root, stem, data))
                try:
                    out = trainers.save(root, stem, data)
                except trainers.SaveRefused as exc:
                    return self._send({"error": str(exc), "findings": exc.findings}, 409)
                return self._send(dict(out, detail=trainers.detail(root, stem)))

            if len(parts) >= 3 and parts[0] == "api" and parts[1] == "area":
                name = parts[2]
                what = parts[3] if len(parts) > 3 else "slot"
                kind = body.get("kind", "land")
                a = model.load_area(name)
                before = a.text

                # The page's combobox is a suggestion, not a constraint, so a
                # typo would otherwise write a species that does not exist and
                # break the next build. Refuse it here.
                sp = body.get("species")
                if sp is not None and sp not in set(species_universe()):
                    return self._send({"error": f"no such species: {sp}"}, 400)
                for key in ("level", "level_min", "level_max"):
                    v = body.get(key)
                    if v is not None and not 1 <= int(v) <= 100:
                        return self._send(
                            {"error": f"{key} {v} out of range 1-100"}, 400)

                if what == "slot":
                    if kind == "land":
                        a.set_slot(int(body["slot"]), species=sp,
                                   level=body.get("level"))
                    else:
                        a.set_water_slot(kind, int(body["slot"]), species=sp,
                                         level_min=body.get("level_min"),
                                         level_max=body.get("level_max"))
                elif what == "time":
                    a.set_time_slot(body["layer"], int(body["index"]), sp)
                elif what == "rate":
                    a.set_land_rate(int(body["land_rate"]))
                else:
                    return self._send({"error": f"unknown write {what}"}, 404)

                changed = a.text != before
                if changed:
                    a.save()
                st = State(None)
                out = area_detail(model.load_area(name), st, kind)
                out["changed"] = changed
                return self._send(out)
        except (KeyError, ValueError, IndexError) as exc:
            return self._send({"error": f"bad request: {exc}"}, 400)
        except RuntimeError as exc:
            return self._send({"error": str(exc)}, 403)
        except Exception as exc:
            return self._send({"error": f"{type(exc).__name__}: {exc}"}, 500)
        return self._send({"error": "unknown endpoint"}, 404)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    # There is a copy of this tool in every checkout and worktree, and they all
    # want the same port. Running two at once is the point of the flag: one on
    # the branch being written, one on what is merged.
    ap.add_argument("--port", type=int, default=PORT,
                    help=f"default {PORT}; use another to run a second checkout")
    a = ap.parse_args(argv)

    os.chdir(model.repo_root())
    try:
        httpd = Server((HOST, a.port), Handler)
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        print(f"port {a.port} is already taken, most likely by another copy of "
              f"this tool.\nEither stop that one, or start this one on another "
              f"port:\n    PYTHONPATH=. python3 -m tools.oxide.encounters.server "
              f"--port {a.port + 1}")
        return 1
    # The pair finder takes a few seconds the first time; doing it now, on
    # the side, keeps the first trainer list quick.
    threading.Thread(target=trainers.warm, daemon=True).start()
    # The Tables tab's items walk the whole map, about half a minute.
    threading.Thread(target=areaitems.warm, daemon=True).start()
    threading.Thread(target=AI_LOOKUP.warm, daemon=True).start()
    # The Sync bridge watches the save file set in ~/.config/oxidex/settings.json.
    savewatch.WATCHER.start()
    # The run companion reads the running game once a second.
    companion.COMPANION.start()
    # Whether the run was recorded, counted once a minute. Only Ian's own copy,
    # on the usual port, sends the count to its branch, and the Test
    # Trainer's team to its own.
    if a.port == PORT:
        runrecords.Keeper(companion.COMPANION.recorded).start()
        testtrainer.Keeper().start()
    with httpd:
        print(f"Platinum OxiDex on http://{HOST}:{a.port}")
        print(f"editing {model.ENC_DIR} in {model.repo_root()}")
        print("ctrl-c to stop")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
