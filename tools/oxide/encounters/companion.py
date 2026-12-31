"""The run companion: what Ian wants in view beside the game while he plays
(his request of 2026-12-21), worked out from the running game.

    PYTHONPATH=. python3 -m tools.oxide.encounters.companion [--ram FILE | --save FILE] [--json]

The OxiDex serves it as the page /live.html and as the same facts in JSON at
/api/live. The command prints them as text: it asks the running OxiDex, and
reads the game itself only when none answers or a file is named.

It holds no reader of its own. livegame.py copies the running game's memory
into the bytes of a save, and every reader of a save answers from that:

- the party, boxes, badges and caps, from savefile.py;
- the next fight, from docs/oxide/encounters/run-order.json, which lists the
  mandatory fights in play order and what the game sets when each is won;
- the place's items, from areaitems.py, with the field move or the trainer
  that stands between the player and each;
- the battle log and the knock-out counts (the Fragsheet), from battlelog.py.

With no game answering it keeps the last reading, or before any, shows the
watched save file, without the place.

What neither the game nor the save keeps is written down here as it happens,
in RUN_FILE: who fainted and to what, the gifts and shop goods taken, and the
battles the game's 60-battle log has since dropped. A run is known by its
trainer ids, so a new game starts a new page by itself. The whole box as it
stood before each trainer battle goes to fightcopies.py.

Read-only towards the game: nothing here writes to it.
"""
import argparse
import collections
import datetime
import functools
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request

from . import alpha
from . import alphanotes
from . import analysis
from . import areaitems
from . import battlelog
from . import calc_trainers
from . import dex
from . import fightcopies
from . import fightweather
from . import livegame
from . import locations
from . import model
from . import pokedex
from . import runrecords
from . import savefile
from . import savewatch
from . import scripted
from . import trainers
from ..balance import gates
from ..balance import required
from ..balance import splits as bsplits
from ..balance import walk
from ..balance import world

ORDER_FILE = alpha.RUN_ORDER
RUN_FILE = "docs/oxide/encounters/companion-run.json"
URL = "http://127.0.0.1:8765/api/live"
SPLITS = required.SPLITS
POLL_SECONDS = 1
IDLE_SECONDS = 3            # while no game answers
CHECKS_SECONDS = 30         # how often the checklist's files are looked at for a change
# Ian's one exception to "a loss ends the run": nothing dies in this fight.
NO_DEATHS = "barry_1"
UPCOMING = 4
AFTERMATH_SECONDS = 10      # how long after a battle its last HP can still arrive
# The field moves by the names areaitems and required.py each give them.
ABILITY = {"Rock Smash": "rock_smash", "Cut": "cut", "Bicycle": "bike", "Surf": "surf",
           "Strength": "strength", "Rock Climb": "rock_climb", "Waterfall": "waterfall"}
KINDS = (("land", "Grass", None), ("surf", "Surf", "Surf"), ("old_rod", "Old Rod", "ITEM_OLD_ROD"),
         ("good_rod", "Good Rod", "ITEM_GOOD_ROD"), ("super_rod", "Super Rod", "ITEM_SUPER_ROD"))
NATURE_SPEED = {"Timid": 1.1, "Hasty": 1.1, "Jolly": 1.1, "Naive": 1.1,
                "Brave": 0.9, "Relaxed": 0.9, "Quiet": 0.9, "Sassy": 0.9}


_root = functools.lru_cache(maxsize=None)(model.repo_root)      # it asks git each time
_honour_caps = functools.lru_cache(maxsize=None)(savefile.honour_caps)


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _saved_at(path):
    """When a save file was written, which is when Ian last saved in the game;
    None if the file has gone."""
    try:
        return datetime.datetime.fromtimestamp(os.path.getmtime(path)).isoformat(timespec="seconds")
    except (OSError, TypeError):
        return None


def _bare(header):
    return header.replace("MAP_HEADER_", "")


# -- the save as this reads it ------------------------------------------------------

class Save:
    """One reading's bytes, parsed once, with the questions asked of it."""

    def __init__(self, data):
        self.data = data
        self.save = savefile.parse(data, "the running game")
        found = savefile.blocks(data)[savefile.BLOCK_NORMAL]
        if found["size"] != savefile.CURRENT_LAYOUT[0]:
            raise savefile.SaveError("this save was " + savefile.OLDER_LAYOUT)
        self.n0, self.lay = found["start"], savefile._vars_layout()
        self.progress = self.save["progress"]
        self.badge_mask = self.progress["badge_mask"]
        self.bag = savefile.bag(data) or {}
        self.player = savefile.player(data) or {}

    def marker(self, m):
        """Whether what a win sets is set: a badge, a flag or a variable."""
        return savefile.marker_in(self.data, self.n0, self.lay, m)

    def flags(self, numbers):
        """The flags among these that are set, from the block already found."""
        base = self.n0 + self.lay["at"] + 2 * self.lay["num_vars"]
        return {n for n in numbers if 0 <= n < self.lay["num_flags"] and self.data[base + n // 8] >> (n % 8) & 1}

    def beaten(self, constants):
        """The trainers among these whose own beaten flag is set."""
        start, ids = self.lay["values"]["TRAINER_DEFEATED_FLAGS_START"], alpha._trainer_ids(_root())
        want = {start + ids[c]: c for c in constants if c in ids}
        return {want[n] for n in self.flags(want)}

    def moves(self):
        """The field moves usable now: a move needs its badge alone."""
        badges = _badge_bits()
        out = {m for m, b in bsplits.field_move_badges().items() if self.badge_mask >> badges[b] & 1}
        if self.flags([self.lay["values"]["FLAG_RECEIVED_BICYCLE"]]):
            out.add("Bicycle")
        return out

    def key(self):
        return f"{self.save['trainer_id']}-{self.save['secret_id']}"


@functools.lru_cache(maxsize=None)
def _badge_bits():
    with open(os.path.join(_root(), "generated", "badges.txt"), encoding="utf-8") as f:
        names = [line.strip() for line in f if line.strip().startswith("BADGE_ID_")]
    return {n: i for i, n in enumerate(names)}


# -- Pokemon ------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _move_types():
    return {m["name"]: m["type"] for m in pokedex.moves(_root()).values()}


def _speed(base, iv, level, nature):
    return int(((2 * base + iv) * level // 100 + 5) * NATURE_SPEED.get(nature, 1))


def mon_view(mon, dead=()):
    """A Pokemon of the player's as the page draws it."""
    root = _root()
    rec = pokedex.load(root, mon["species"]) or {}
    if mon["is_egg"]:
        return {"slot": mon["slot"], "egg": True, "name": "Egg", "personality": mon["personality"],
                "folder": "egg", "dead": False}
    types, base = rec.get("types") or [], (rec.get("stats") or {}).get("speed")
    return {
        "slot": mon["slot"], "egg": False, "name": mon["name"], "species": mon["species"],
        "folder": rec.get("folder"), "types": types, "level": mon.get("level"),
        "hp": list(mon["hp"]) if mon.get("hp") else None,
        "nature": mon["stat_nature"], "ability": mon["ability"], "item": mon["item"],
        "moves": [{"name": m, "type": _move_types().get(m)} for m in mon["moves"]],
        "speed": _speed(base, mon["stat_ivs"][3], mon["level"], mon["stat_nature"]) if base else None,
        "met": mon["met_location"], "met_level": mon["met_level"], "personality": mon["personality"],
        "box": mon.get("box"), "box_slot": mon.get("box_slot"), "dead": mon["personality"] in dead,
    }


# -- the fights ---------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _story():
    with open(os.path.join(_root(), "tools", "oxide", "balance", "fights.json"), encoding="utf-8") as f:
        return {x["key"]: x for x in json.load(f)["fights"]}


@functools.lru_cache(maxsize=None)
def order():
    """run-order.json as one list of fights, each with its split, its
    trainers' constants and a label."""
    root = _root()
    with open(os.path.join(root, ORDER_FILE), encoding="utf-8") as f:
        blocks = json.load(f)["splits"]
    out = []
    for block in blocks:
        for f in block["fights"]:
            boss = _story().get(f.get("boss"))
            consts = boss["trainers"] if boss else f["trainers"]
            out.append(dict(f, split=block["split"], key=f.get("boss") or "+".join(consts), constants=consts,
                            kind="boss" if boss else "pair" if len(consts) > 1 else "trainer",
                            label=boss["label"] if boss else " and ".join(_who(c) for c in consts)))
    return out


@functools.lru_cache(maxsize=None)
def _who(constant):
    root = _root()
    stem = alpha._stem(constant)
    return calc_trainers.trainer_name(root, trainers.load(root, stem), stem)


def standing(sv, won_log=()):
    """[(fight, "won" | "passed" | "open" | "skipped")] in play order. A fight
    the game shows no win for is "passed" when a later story boss is won or
    the run is in a later split, and "skipped" when the other way up Mt.
    Coronet was taken. `won_log` is every trainer the battle log or the run
    file has a win against."""
    fights = order()
    beaten = sv.beaten({c for f in fights for c in f["constants"]}) | set(won_log)

    def won(f):
        if f.get("won") and sv.marker(f["won"]):
            return True
        need = f["constants"]
        # A boss kept once per starter is won against any one version.
        return any(c in beaten for c in need) if f["kind"] == "boss" else all(c in beaten for c in need)
    state = [won(f) for f in fights]
    now = (sv.progress.get("split") or {}).get("name")
    rank = SPLITS.index(now) if now in SPLITS else len(SPLITS) if now == "Post" else 0
    last = max((i for i, f in enumerate(fights) if state[i] and f["kind"] == "boss" and not f.get("optional")),
               default=-1)
    ways = {f["either"] for f, w in zip(fights, state) if f.get("either") and w}
    out = []
    for i, f in enumerate(fights):
        skip = f.get("either") and ways and f["either"] not in ways
        out.append((f, "won" if state[i] else "skipped" if skip else
                    "passed" if i < last or SPLITS.index(f["split"]) < rank else "open"))
    return out


@functools.lru_cache(maxsize=256)
def _team(stem, _stamp):
    root = _root()
    d = trainers.detail(root, stem)
    members = []
    for m in d["members"]:
        b = m["built"]
        members.append({
            "name": m["name"], "species": m["file"]["species"], "folder": m["folder"],
            "form_folder": m["form_folder"], "types": m["types"], "level": m["file"]["level"], "item": b["item"],
            "ability": b["ability"], "nature": b["nature"],
            "moves": [{"name": x, "type": _move_types().get(x)} for x in b["moves"]],
            "speed": _speed(m["stats"]["speed"], m["iv"], m["file"]["level"], b["nature"]) if m["stats"] else None})
    return {"label": d["label"], "stem": stem, "sprite": d["sprite"], "double": d["double_battle"], "members": members,
            "ai": d["ai_flags"]}


def team(constant):
    stem = alpha._stem(constant)
    return _team(stem, os.stat(trainers.path_of(_root(), stem)).st_mtime_ns)


def _named(constant):
    """A trainer's team, with the hidden team's name on its label."""
    name = alpha.hidden_teams(_root()).get(constant)
    return dict(team(constant), label=f"{team(constant)['label']}, {name}") if name else team(constant)


def _meets(constants, tag, who):
    """The versions of a boss this player meets: a rival's by the starter,
    Lucas's or Dawn's by the starter and gender."""
    if tag or len(constants) == 1:
        return list(constants)
    root, fits = _root(), []
    for c in constants:
        v = alpha.version_for(root, c, False) or {}
        if all(v.get(k) in (None, who.get(k)) for k in ("starter", "gender")):
            fits.append(c)
    return fits or list(constants[:1])


@functools.lru_cache(maxsize=None)
def _fought_at(constants):
    header = next((h for h in (alpha.trainer_map(_root(), c) for c in constants) if h), None)
    return place_name(_bare(header)) if header else None


def _weather(teams, hidden):
    """What a fight against these teams opens in. The page never tells which of
    two hidden teams a save meets, so theirs is given only when both open alike."""
    ways = [[t["stem"]] for t in teams] if hidden else [[t["stem"] for t in teams]]
    each = [fightweather.opening(_root(), stems) for stems in ways if stems]
    return each[0] if each and all(w["opens"] == each[0]["opens"] for w in each) else None


def fight_view(f, who, full=True):
    """One fight: who, where, the cap it is fought under, and every team."""
    boss = _story().get(f["key"]) or {}
    hidden = bool(boss.get("hidden"))     # both teams are shown, since only one of them comes
    teams = [_named(c) for c in _meets(tuple(f["constants"]), bool(boss.get("tag")), who)]
    cap = boss.get("honour_cap") or trainers.caps().get(f["split"])
    out = {"key": f["key"], "label": f["label"], "kind": f["kind"], "split": f["split"],
           "place": f.get("place") or _fought_at(tuple(f["constants"])), "cap": cap,
           "ace": max((m["level"] for t in teams for m in t["members"]), default=None),
           "size": (max if hidden else sum)(len(t["members"]) for t in teams), "optional": bool(f.get("optional"))}
    if full:
        out["double"] = len(teams) > 1 and not hidden or any(t["double"] for t in teams)
        out["hidden"] = hidden
        out["mixed"] = bool(boss.get("mixed"))
        out["teams"] = teams
        out["weather"] = _weather(teams, hidden)
    return out


def caps(sv):
    """{"now": {cap, "for"}, "next": the same or None}: each mini-boss's honour
    cap in play order, then its split's, from the save's split on."""
    split = (sv.progress.get("split") or {}).get("name")
    if split not in SPLITS:
        return {"now": {"cap": 100, "for": "no cap"}, "next": None}
    steps, table = [], trainers.caps()
    for s in SPLITS[SPLITS.index(split):]:
        for h in _honour_caps():
            if h["split"] == s and not sv.marker(h["beaten"]):
                steps.append({"cap": h["cap"], "for": h["label"], "honour": True})
        steps.append({"cap": table[s], "for": "the League" if s == "League" else f"{s}'s split", "honour": False})
    return {"now": steps[0], "next": next((x for x in steps[1:] if x["cap"] != steps[0]["cap"]), None)}


# -- the place ----------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def place_name(header):
    """"Route 204 South", "Valley Windworks Building"; None off the map list."""
    zone = alpha.zone_of(header)
    if not zone:
        return None
    return f"{zone} {areaitems._map_label(header, zone)}".strip()


@functools.lru_cache(maxsize=None)
def _maps_of(zone):
    return [h for h in bsplits.headers() if alpha.zone_of(h) == zone]


@functools.lru_cache(maxsize=None)
def _entrances(header):
    tiles = world.tiles(header)
    out = {(w["x"], w["z"]) for w in world.events(header)["warp_events"]}
    if tiles.overworld:
        out |= {(x, z) for x, z in tiles for dx, dz in world.DIRS.values()
                if tiles.owner((x + dx, z + dz)) not in (header, None)}
    return frozenset(out)


@functools.lru_cache(maxsize=None)
def _spots(header):
    """{pickup flag or trainer constant: its tile} on one map."""
    flags, out = bsplits.flag_values(), {}
    events = walk._events(header) or {}
    for o in events.get("object_events", []):
        script = o.get("script")
        if isinstance(script, int) and bsplits.VISIBLE_ITEM_SCRIPT <= script < bsplits.HIDDEN_ITEM_SCRIPT \
                and o.get("hidden_flag") in flags:
            out[flags[o["hidden_flag"]]] = (o["x"], o["z"])
        elif str(script).startswith("TRAINER_"):
            out[script] = (o["x"], o["z"])
    for b in events.get("bg_events", []):
        if b.get("type") == bsplits.BG_HIDDEN_ITEM and isinstance(b.get("script"), int):
            out[flags["HIDDEN_ITEM_FLAGS_START"] + b["script"] - bsplits.HIDDEN_ITEM_SCRIPT] = (b["x"], b["z"])
    return out


@functools.lru_cache(maxsize=512)
def _guards(header, start, beaten, moves):
    """{tile: (every trainer to beat, the trainers one of whom must be)} for
    each item on a map: whose sight lines cannot be walked around from
    `start` with these field moves. An item the flat map cannot reach at all
    is left out, since nothing true can be said of it (required.py's limits)."""
    field = required.Field(header, "League", {ABILITY[m] for m in moves})
    sights = {t["script"]: field.sight(t) - start for t in field.trainers if t["script"] not in beaten}
    free = field.reach(start)

    def reached(node, seen):
        return any((node[0] + dx, node[1] + dz) in seen for dx, dz in [(0, 0), *world.DIRS.values()])
    without = {c: field.reach(start, s) for c, s in sights.items()}
    every = field.reach(start, frozenset().union(*sights.values()))
    out = {}
    for node in set(_spots(header).values()):
        if not reached(node, free) or reached(node, every):
            continue
        alone = tuple(c for c in sights if not reached(node, without[c]))
        some = ()
        if not alone:
            # Ways round one another: drop every trainer who is not needed to
            # close them all, and beating any one of the rest opens one.
            some = list(sights)
            for c in list(sights):
                rest = [x for x in some if x != c]
                if not reached(node, field.reach(start, frozenset().union(*(sights[x] for x in rest)))):
                    some = rest
        out[node] = (alone, tuple(some))
    return out


@functools.lru_cache(maxsize=None)
def _gift_flags():
    """{(map, item): flag} for the gifts whose script sets one flag as it
    gives and tests the same flag to give once. A daily gift's flag is reset
    every day, so it is left out; the run file ticks those."""
    out = {}
    values = bsplits.flag_values()
    for header, stem, i, item in gates.raw_gifts():
        lines = [str(x) for x in gates.script(stem).lines]
        text = "\n".join(lines)
        near = sorted((abs(j - i), j) for j in range(max(0, i - 12), min(len(lines), i + 30))
                      if re.search(r"\bSetFlag\s+FLAG_\w+", lines[j]))
        for _d, j in near:
            name = re.search(r"SetFlag\s+(FLAG_\w+)", lines[j]).group(1)
            if name in values and "DAILY" not in name and \
                    re.search(r"(GoToIfSet|GoToIfUnset|CheckFlag|CallIfSet|CallIfUnset)\s+" + name + r"\b", text):
                out[(header, item)] = values[name]
                break
    return out


def items_view(sv, zone, header, spot, items, claims):
    """The place's items, those on this map first: each with what it still
    needs, or taken."""
    split = (sv.progress.get("split") or {}).get("name")
    rank = SPLITS.index(split) if split in SPLITS else len(SPLITS)
    moves, badge_of = sv.moves(), bsplits.field_move_badges()
    rows = [r for r in items["rows"].values() if r["zone"] == zone]
    gift = _gift_flags()
    flags = {r["id"]: r.get("flags") or [gift[(r["map"], r["item"])]]
             for r in rows if r.get("flags") or (r["map"], r["item"]) in gift}
    got = sv.flags({f for fs in flags.values() for f in fs})
    hand = areaitems.load_picked()
    beaten_here = {h: frozenset(sv.beaten(str(k) for k in _spots(h) if str(k).startswith("TRAINER_")))
                   for h in {r["map"] for r in rows if r["map"]}}
    out = []
    for r in rows:
        had = hand.get(r["id"])
        if had is None:
            had = any(f in got for f in flags.get(r["id"], ())) or r["id"] in claims
        needs = [{"move": m, "badge": badge_of[m].replace("BADGE_ID_", "").title() + " Badge" if m in badge_of else None}
                 for m in r["needs"] if m not in moves]
        beat, beat_one = [r["from"]] if r["how"] == "trainer" else [], []
        if r["how"] in ("ball", "hidden") and r.get("flags") and not had:
            node = _spots(r["map"]).get(r["flags"][0])
            start = frozenset([spot]) if r["map"] == header and spot else _entrances(r["map"])
            if node:
                alone, some = _guards(r["map"], start, beaten_here[r["map"]], frozenset(moves)).get(node, ((), ()))
                beat, beat_one = [_who(c) for c in alone], [_who(c) for c in some]
        later = r["split"] if r["split"] in SPLITS and SPLITS.index(r["split"]) > rank and not needs else None
        badges = r["badges"] if r["how"] == "shop" and (r.get("badges") or 0) > sv.progress["badges"] else None
        out.append({"id": r["id"], "label": r["label"], "how": r["how"], "where": r["where"],
                    "here": r["map"] == header, "had": bool(had), "needs": needs, "beat": beat, "beat_one": beat_one,
                    "opens": later, "badges": badges, "copies": r.get("copies") or 1,
                    "ready": not (had or needs or beat or beat_one or later or badges)})
    rank_of = lambda r: (r["had"], not r["here"], not r["ready"], bool(r["needs"] or r["opens"] or r["badges"]), r["label"])
    return sorted(out, key=rank_of)


@functools.lru_cache(maxsize=None)
def _tables_of(zone):
    """{encounter file: the maps of the place that use it}."""
    out = collections.defaultdict(list)
    for stem, uses in locations.header_uses(_root()).items():
        for header, _label in uses:
            if alpha.zone_of(_bare(header)) == zone:
                out[stem].append(_bare(header))
    return dict(out)


def encounters_view(sv, zone, header, caught):
    """The place's captures: whether its one encounter is spent and on what,
    and every table's species, the ones he owns the line of marked."""
    root = _root()
    mons = [m for m in sv.save["party"] + sv.save["boxes"] if m["species"].startswith("SPECIES_")]
    owned = dex.expand_caught(root, {m["species"] for m in mons} | set(caught.values()))
    plain = lambda s: (s or "").replace("’", "'")
    # A Regi's ruin counts as the area its door is in (Ian, 2026-12-22), so
    # one met there has spent that area's catch.
    met_as = {plain(s["met_as"]): s["capture_area"] for s in scripted.load(root) if s.get("met_as")}
    tables, moves = [], sv.moves()
    stems = sorted(_tables_of(zone), key=lambda s: (header not in _tables_of(zone)[s], s))
    for stem in stems:
        a = model.load_area(stem)
        if not a.kinds_present():
            continue
        area = locations.location(stem) or zone
        spent = [m for m in mons if not m.get("egg_location") and
                 (plain(met_as.get(plain(m["met_location"]), m["met_location"])) == plain(area) or
                  (plain(area).startswith(plain(m["met_location"]) + " ") and m["met_location"] and
                   dex.line_of(root, m["species"]) in {dex.line_of(root, s) for k in a.kinds_present()
                                                       for s, _l, _h in a.kind_slots(k)}))]
        kinds = []
        for kind, label, needs in KINDS:
            if kind not in a.kinds_present():
                continue
            shares = analysis.merged(a.kind_slots(kind), analysis.TABLE_KINDS[kind][2])
            can = needs is None or (needs in moves if needs == "Surf" else needs in sv.bag)
            kinds.append({"kind": kind, "label": label, "can": can, "species": [
                {"name": dex.display_name(s), "folder": (pokedex.load(root, s) or {}).get("folder"),
                 "share": round(v, 3), "owned": s in owned} for s, v in sorted(shares.items(), key=lambda x: -x[1])]})
        tables.append({"area": area, "label": areaitems._map_label(_tables_of(zone)[stem][0], zone),
                       "here": header in _tables_of(zone)[stem], "kinds": kinds,
                       "spent": [f"{m['name']}, met at level {m['met_level']}" for m in spent]
                       or ([dex.display_name(caught[stem])] if stem in caught else [])})
    return tables


def trainers_view(sv, zone, header):
    """The place's trainers still to beat who fight on sight, this map's first."""
    out = []
    must = {c for f in order() for c in f["constants"]}
    for h in sorted(_maps_of(zone), key=lambda h: h != header):
        if not walk._events(h):
            continue
        here = [c for c in _spots(h) if str(c).startswith("TRAINER_") and
                os.path.exists(trainers.path_of(_root(), alpha._stem(c)))]
        for c in set(here) - sv.beaten(here):
            t = team(c)
            out.append({"name": _who(c), "stem": t["stem"], "here": h == header, "must": c in must,
                        "where": areaitems._map_label(h, zone),
                        "team": [{"name": m["name"], "folder": m["folder"], "level": m["level"]} for m in t["members"]]})
    return sorted(out, key=lambda t: (not t["here"], not t["must"], t["name"]))


# -- the in-game checks, and Ian's ratings and notes -----------------------------------
#
# Both came from the Alpha tab (Ian, 2026-12-23): the checks to make in the
# place the player stands in, and a rating, a note and a death for the fight
# just fought, kept in the same notes file under the same keys (alphanotes.py),
# so a note written on either page shows on both.

CHECK_FILES = (alpha.CHECKLIST, alpha.CHECK_ZONES, alpha.TABLES["roles"])


def _checks_stamp():
    """When the files the checks and their places come from last changed."""
    out = []
    for rel in CHECK_FILES:
        try:
            out.append(os.path.getmtime(os.path.join(_root(), rel)))
        except OSError:
            out.append(None)
    return tuple(out)


def checks_index():
    """What the page needs from the alpha checklist, which takes some seconds
    to build: {"rows": {trainer constant: the note row of the fight it
    belongs to}, "checks": {zone: [check]} in play order, "anywhere": the
    checks no place owns, "zones": the (split, zone) pairs the checklist has}."""
    data = alpha.build(_root())
    rows, checks, zones = {}, collections.defaultdict(list), set()
    for s in data["splits"]:
        for z in s["zones"]:
            zones.add((s["split"], z["zone"]))
            for t in z["trainers"] + [t for g in z["gauntlets"] for t in g["trainers"]]:
                row = {"key": t["key"], "label": t["name"], "zone": z["zone"], "split": s["split"],
                       "rated": t["kind"] == "boss", "section": t.get("section") if t["kind"] == "gauntlet" else None}
                for c in t["constants"]:
                    rows.setdefault(c, row)
            checks[z["zone"]] += [_check(c, s["split"]) for c in z["checks"]]
    return {"rows": rows, "checks": dict(checks), "zones": zones,
            "anywhere": [_check(c, None) for c in data["anywhere"]]}


def _check(c, split):
    return {"key": c["key"], "first": c["first"], "rest": c["rest"], "done": c["done"], "live": c["live"],
            "section": c["section"], "split": split}


NOTE_FIELDS = ("fought", "rating", "note", "death")


def _note_row(what, row, saved, **more):
    entry = saved.get(row["key"]) or {}
    return dict(more, what=what, key=row["key"], label=row["label"], zone=row["zone"], split=row["split"],
                rated=row["rated"], entry={k: entry.get(k) for k in NOTE_FIELDS})


# -- the run's own notes ------------------------------------------------------------

def run_path():
    return os.environ.get("OXIDEX_COMPANION") or os.path.join(_root(), RUN_FILE)


def _load_runs():
    try:
        with open(run_path(), encoding="utf-8") as f:
            return json.load(f)["runs"]
    except (FileNotFoundError, ValueError, KeyError):
        return {}


class Companion:
    """Reads the game once a second, keeps the run's notes, and answers
    `view()` from the last reading. `game` and `saved` are what it reads:
    livegame.read, and the save watcher's (bytes, save, seq, path)."""

    def __init__(self, game=livegame.read, saved=None):
        self.game, self.saved = game, saved or (lambda: savewatch.WATCHER.raw())
        self._lock = threading.RLock()
        self._thread = None
        self._runs = None
        self._items = None
        self._checks, self._checks_at = None, None   # checks_index(), and its files' stamp
        self.sv = None          # the last whole reading
        self.live = None        # the last answer from the game, for its map and battle
        self.map = None
        self.source, self.error, self.at = None, None, None
        self._seen = None
        self._bag = None
        self._picked = set()    # pickup flags already seen set
        self._hp = {}
        self._foes, self._fought = (None, None, ()), float("-inf")
        self.fights, self._fresh = fightcopies.Fights(), []
        self.alarm = runrecords.Alarm()

    # -- the notes ------------------------------------------------------------------

    def run(self):
        if self._runs is None:
            self._runs = _load_runs()
        blank = {"started": _now(), "faints": [], "claims": {}, "battles": [], "spared": []}
        return self._runs.setdefault(self.sv.key(), blank)

    def _write(self):
        path = run_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
            json.dump({"runs": self._runs}, f, indent=1, ensure_ascii=False)
            f.write("\n")
        os.replace(path + ".tmp", path)

    def _note_battles(self):
        """Copies every battle the game's log holds and the run file does not."""
        run, log = self.run(), battlelog.read(self.sv.data, self.sv.save)
        known = {b["id"] for b in run["battles"]}
        raw = battlelog.raw_records(self.sv.data) if log["state"] == "ok" else []
        fresh = []
        for rec, r in zip(raw, log["records"]):
            bid = hashlib.sha1(json.dumps({k: v for k, v in rec.items() if k != "ring_slot"},
                                          sort_keys=True).encode()).hexdigest()[:12]
            if bid not in known:
                known.add(bid)
                fresh.append(dict(id=bid, noted=_now(), **{k: r[k] for k in (
                    "trainer_a", "trainer_a_name", "trainer_b", "trainer_b_name", "turns", "result", "double",
                    "split", "player", "opponents")}))
        run["battles"] += reversed(fresh)       # oldest first
        self._fresh = fresh[::-1]
        for b in fresh:
            for p in b["player"]:
                k = p["ko_by"]
                if not k["how"] or not p["now"]:
                    continue
                by = b["opponents"][k["by"]] if k["by"] is not None else None
                self._faint(p["now"]["personality"], p["species"], p["level"], self._names(b),
                            f"Lv {by['level']} {by['species']}" if by else "its own side or the field",
                            _constants(b), sure=True)
        return bool(fresh)

    @staticmethod
    def _names(b):
        return " and ".join(x for x in (b["trainer_a_name"], b["trainer_b_name"]) if x)

    def _faint(self, pid, name, level, against, by, constants=(), sure=False, fresh=True):
        """One faint, once a Pokemon. The battle log, written as the battle
        ends, says who landed the blow, so it corrects what was seen live.
        `fresh` says the Pokemon was seen standing before."""
        run = self.run()
        old = next((f for f in run["faints"] if f["personality"] == pid), None)
        if old:
            if sure and not old["sure"] and old["against"] in (None, against):
                old.update(against=against, by=by, sure=True)
                return True
            # A Pokemon already dead cannot fall again; one whose last faint
            # did not count can.
            if not fresh or old["counts"] and pid not in run["spared"]:
                return False
            run["faints"].remove(old)
            run["spared"] = [p for p in run["spared"] if p != pid]
        first = _story()[NO_DEATHS]["trainers"]
        run["faints"].append({"personality": pid, "name": name, "level": level, "against": against, "by": by,
                              "at": _now(), "sure": sure, "counts": not any(c in first for c in constants)})
        return True

    def _note_faints(self):
        """A party member whose HP has reached 0 since the last reading."""
        battle, changed = (self.live or {}).get("battle"), False
        party = [m for m in (battle or {}).get("player_party") or [] if m] or \
            ([] if battle else self.sv.save["party"])
        foes, constants, against = None, (), None
        if not battle and time.monotonic() - self._fought < AFTERMATH_SECONDS:
            # The party's HP reaches the save data as the battle closes.
            against, foes, constants = self._foes
        if battle:
            constants = [_constant(i) for i in battle.get("trainer_ids") or []]
            constants = [c for c in constants if c]
            against = " and ".join(_who(c) for c in constants) or "a wild Pokémon"
            foes = " and ".join(f"Lv {x['level']} {_species_name(x['species'])}"
                                for x in battle.get("enemyActive") or [] if x.get("species")) or None
            self._foes, self._fought = (against, foes, constants), time.monotonic()
        for m in party:
            if m["is_egg"] or not m.get("hp"):
                continue
            pid, hp = m["personality"], m["hp"][0]
            if hp == 0 and self._hp.get(pid) != 0:
                changed |= self._faint(pid, m["name"], m["level"], against, foes, constants, fresh=pid in self._hp)
            self._hp[pid] = hp
        return changed

    def _note_claims(self):
        """A gift or a purchase: the player holds more of an item than before,
        in the bag and on every Pokemon together, while standing where it is
        given or sold. An item a flag answers for is left to its flag."""
        sv, where = self.sv, self.map
        total = collections.Counter(sv.bag)
        total.update(_item_constant(m["item"]) for m in sv.save["party"] + sv.save["boxes"] if m["item"])
        before, self._bag = self._bag, total
        if before is None or not where or not self._items:
            return False
        gained = {i for i, n in total.items() if n > before.get(i, 0)}
        if not gained:
            return False
        header, run, gift = _bare(where["header"]), self.run(), _gift_flags()
        zone = alpha.zone_of(header)
        rows = [r for r in self._items["rows"].values() if r["zone"] == zone and r["item"] in gained]
        # The same item picked up from a ball here just now explains the gain.
        now = sv.flags({f for r in rows for f in r.get("flags") or ()})
        fresh, self._picked = {f for f in now if f not in self._picked}, self._picked | now
        found = {r["item"] for r in rows if fresh & set(r.get("flags") or ())}
        new = [r["id"] for r in rows if r["how"] in ("gift", "shop") and r["map"] in ("", header)
               and (r["map"], r["item"]) not in gift and r["item"] not in found and r["id"] not in run["claims"]]
        run["claims"].update({rid: _now() for rid in new})
        return bool(new)

    def spare(self, personality, alive):
        """Ian's word on one Pokemon: alive again after a faint that does not
        count, or marked dead by hand."""
        with self._lock:
            run = self.run()
            run["spared"] = [p for p in run["spared"] if p != personality]
            hit = next((f for f in run["faints"] if f["personality"] == personality), None)
            if alive:
                run["spared"].append(personality)
            elif hit:
                hit["counts"] = True
            else:
                mon = next((m for m in self.sv.save["party"] + self.sv.save["boxes"]
                            if m["personality"] == personality), None)
                if mon is None:
                    raise KeyError(personality)
                run["faints"].append({"personality": personality, "name": mon["name"], "level": mon["level"],
                                      "against": None, "by": "marked by hand", "at": _now(), "sure": True, "counts": True})
            self._write()

    def _dead(self, run):
        """The personalities of every Pokemon the run has lost."""
        counted = {f["personality"] for f in run["faints"] if f["counts"]}
        return (counted | {m["personality"] for m in _graveyard(self.sv.save)}) - set(run["spared"])

    def _keep_fights(self, before, dead):
        """The box before each trainer battle, and how the battle went. Only
        the oldest battle the log has gained can have been fought from the
        reading before, `before`, which `dead` goes with."""
        path = savewatch.WATCHER.state["path"]
        for b in self._fresh:
            self.fights.ended(b, before, self.sv.save, path, _constants(b), _about(_constants(b)), dead)
            before = None
        self._fresh = []
        battle = (self.live or {}).get("battle")
        trainers = [c for c in (_constant(i) for i in (battle or {}).get("trainer_ids") or []) if c]
        if trainers:
            self.fights.opened(self.sv.data, self.sv.save, path, trainers, _about(trainers), self._dead(self.run()))
            self.fights.turn(battle)
        elif not battle:
            self.fights.quiet()

    # -- reading --------------------------------------------------------------------

    def tick(self):
        """One reading. True when a game answered."""
        live = self.game()
        played = self.source in ("game", "closed")
        # A game that has closed leaves its last reading up: the save file is
        # older than that. It is read only until a game first answers.
        kept = None if live or played else self.saved()
        data = live["save_bytes"] if live else kept[0] if kept else None
        with self._lock:
            self.live, self.source = live, "game" if live else "closed" if played else "save" if data else None
            if live and live.get("map"):
                self.map = live["map"]
            if not live:
                self._hp = {}
            if data is None or live and live["torn"]:
                return bool(live)
            self.at = live.get("at") or _now() if live else _saved_at(kept[3])
            key = hashlib.sha1(data).digest()
            try:
                changed, before, dead = False, None, set()
                if key != self._seen:
                    sv = Save(data)
                    if self.sv and sv.key() != self.sv.key():
                        self._bag, self._hp = None, {}
                    elif self.sv:
                        before, dead = self.sv.data, self._dead(self.run())
                    self.sv, self._seen, self.error = sv, key, None
                    changed = self._note_battles()
                    if live:
                        changed |= self._note_claims()
                if live and not self.error:
                    changed |= self._note_faints()
                if changed:
                    self._write()
                if not self.error:
                    self._keep_fights(before, dead)
            except savefile.SaveError as exc:
                self.error = str(exc)
        return bool(live)

    def _loop(self):
        while True:
            try:
                live = self.tick()
            except Exception as exc:            # a bad reading must not end the watch
                live, self.error = False, f"{type(exc).__name__}: {exc}"
            time.sleep(POLL_SECONDS if live else IDLE_SECONDS)

    def _warm(self):
        """The slow reads, once: the items and the checks. It returns, since
        the text command calls it and waits."""
        try:
            self._items = areaitems.build()
        except Exception as exc:
            print(f"the companion has no items: {type(exc).__name__}: {exc}")
        self.load_checks()

    def _follow(self):
        """The server's own thread. The checks follow their files: a check
        ticked in the checklist during a playtest shows here within the minute."""
        self._warm()
        while True:
            time.sleep(CHECKS_SECONDS)
            self.load_checks()

    def load_checks(self):
        """Builds the checks again when a file they come from has changed.
        Outside the lock: the page keeps the old ones for the seconds it takes."""
        stamp = _checks_stamp()
        if self._checks is not None and stamp == self._checks_at:
            return
        try:
            self._checks, self._checks_at = checks_index(), stamp
        except Exception as exc:
            self._checks_at = stamp
            print(f"the companion has no checks: {type(exc).__name__}: {exc}")

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, daemon=True, name="companion")
            self._thread.start()
            threading.Thread(target=self._follow, daemon=True).start()
        return self

    # -- the answer -----------------------------------------------------------------

    def view(self, caught=None):
        """Everything the page shows, as plain data."""
        with self._lock:
            head = {"source": self.source, "at": self.at, "error": self.error}
            if self.sv is None:
                return dict(head, ready=False)
            return dict(head, ready=True, **self._view(caught if caught is not None else model.load_encounters()))

    def _view(self, caught):
        sv, run, live = self.sv, self.run(), self.live or {}
        who = sv.player
        dead = self._dead(run)
        battle = live.get("battle")
        fighting = {m["personality"]: m for m in (battle or {}).get("player_party") or [] if m}
        cap = caps(sv)
        party = []
        for m in sv.save["party"]:
            m = fighting.get(m["personality"], m)
            v = mon_view(m, dead)
            v["over"] = not v["egg"] and v["level"] > cap["now"]["cap"]
            party.append(v)
        won = {c for b in run["battles"] if b["result"] == "won" for c in _constants(b)}
        table = standing(sv, won)
        todo = [f for f, s in table if s == "open" and not f.get("optional")]
        split = (sv.progress.get("split") or {}).get("name")
        fight = _in_fight(battle, who)
        out = {
            "split": split, "badges": sv.progress["badges"], "money": sv.progress["money"], "caps": cap,
            "moves": sorted(sv.moves()), "team": party,
            "battle": fight,
            "next": fight_view(todo[0], who) if todo else None,
            "after": [fight_view(f, who, False) for f in todo[1:1 + UPCOMING]],
            "optional": [fight_view(f, who, False) for f, s in table
                         if s in ("open", "passed") and f.get("optional") and f["split"] == split],
            "passed": [f["label"] for f, s in table if s == "passed" and not f.get("optional")],
            "won": sum(s == "won" for _f, s in table), "fights": len(table),
            "place": None, "kept": self._kept(battle), "records": None,
            "box": [mon_view(m, dead) for m in sv.save["boxes"]],
            "faints": list(reversed(run["faints"])),
            "frags": self._frags(run, dead),
            "battles": [dict(b, who=self._names(b)) for b in reversed(run["battles"])],
        }
        if self.map:
            header = _bare(self.map["header"])
            zone = alpha.zone_of(header)
            spot = (self.map["x"], self.map["z"]) if self.map.get("on_field") else None
            out["place"] = {
                "zone": zone, "name": place_name(header), "map": self.map, "live": bool(live.get("map")),
                "items": items_view(sv, zone, header, spot, self._items, run["claims"]) if self._items else None,
                "encounters": encounters_view(sv, zone, header, caught),
                "trainers": trainers_view(sv, zone, header),
                "checks": self._checks_here(zone, split)}
        out["notes"] = self._notes(run, battle, out["place"], split)
        out["records"] = self.alarm.read(bool((battle or {}).get("trainer_ids")), out["kept"]["this"], self.fights.error)
        return out

    def recorded(self):
        """What runrecords counts from: this run's save, its notes, the
        watched save, a battle's name, and whether the game runs."""
        with self._lock:
            if self.sv is None:
                return None
            run = self.run()
            return (self.sv.save, {"started": run["started"], "battles": list(run["battles"])},
                    savewatch.WATCHER.state["path"], self._names, self.source == "game")

    def _kept(self, battle):
        """What the page says of the box kept before each fight: nothing about
        what was made of it, which Ian sees only once the fight is over."""
        last = self.fights.last
        return {"live": self.source == "game", "error": self.fights.error,
                "this": bool(battle and last and battle.get("trainer_ids") and last["trainers"] == sorted(
                    c for c in (_constant(i) for i in battle["trainer_ids"]) if c)),
                "last": {"label": last["label"], "at": last["at"]} if last else None}

    def _checks_here(self, zone, split):
        """The checks to make in this place: {"here": the ones the checklist
        puts in this place, up to the split being played, "anywhere": the
        ones no place owns}, or None until they are built."""
        if not self._checks:
            return None
        upto = alpha.SPLITS.index(split) if split in alpha.SPLITS else 0
        return {"here": [c for c in self._checks["checks"].get(zone, []) if alpha.SPLITS.index(c["split"]) <= upto],
                "anywhere": self._checks["anywhere"]}

    def _notes(self, run, battle, place, split):
        """The rows Ian can rate and write a note on right now: the fight being
        fought, the last one fought, the gauntlet section either belongs to,
        and the place. Each carries what the notes file already holds."""
        index = self._checks or {"rows": {}, "zones": set()}
        saved = alphanotes.load(_root())["notes"]
        split = split if split in alpha.SPLITS else alpha.SPLITS[0]
        zone = place["zone"] if place else None

        def row_of(constants, label):
            found = next((index["rows"][c] for c in constants if c in index["rows"]), None)
            return found or {"key": constants[0], "label": label, "zone": zone, "split": split,
                             "rated": False, "section": None}

        out, fights = [], []
        now = [c for c in (_constant(i) for i in (battle or {}).get("trainer_ids") or []) if c]
        if now:
            fights.append(("Fighting now", row_of(now, " and ".join(_who(c) for c in now)), {}))
        last = next((b for b in reversed(run["battles"]) if _constants(b)), None)
        if last:
            row = row_of(_constants(last), self._names(last))
            if not fights or fights[0][1]["key"] != row["key"]:
                fell = [f for f in run["faints"] if f["counts"] and f["against"] == self._names(last)]
                fights.append(("Last fight", row, {"result": last["result"], "fell": [
                    {"mon": f["name"], "killer": f["by"]} for f in fell]}))
        sections = []
        for what, row, more in fights:
            out.append(_note_row(what, row, saved, **more))
            if row["section"] and row["section"] not in sections:
                sections.append(row["section"])
                out.append(_note_row("Gauntlet section", {
                    "key": f"gauntlet:{row['split']}:{row['section']}", "label": "Gauntlet " + row["section"],
                    "zone": row["zone"], "split": row["split"], "rated": True}, saved))
        if zone:
            # A place the checklist visits in several splits keeps a note for
            # each; one it never lists is filed under the split being played.
            out.append(_note_row("This place", {"key": f"zone:{split}:{zone}", "label": zone, "zone": zone,
                                                "split": split, "rated": False}, saved))
        return out

    def _frags(self, run, dead):
        """Every Pokemon's knock-outs over the run, from the battles noted."""
        rows = {}
        now = {m["personality"]: m for m in self.sv.save["party"] + self.sv.save["boxes"]}
        for b in run["battles"]:
            for i, p in enumerate(b["player"]):
                pid = (p["now"] or {}).get("personality")
                key = pid if pid is not None else f"{p['species']}/{p['pid8']}"
                row = rows.setdefault(key, {"personality": pid, "name": p["species"], "kos": 0, "battles": 0, "victims": []})
                row["battles"] += 1
                row["name"], row["level"] = p["species"], p["level"]
                for o in b["opponents"]:
                    if o["ko_by"]["by"] == i and o["ko_by"]["how"] == "player":
                        row["kos"] += 1
                        row["victims"].append(f"Lv {o['level']} {o['species']} ({self._names(b)})")
        for pid, m in now.items():
            if not m["is_egg"]:
                rows.setdefault(pid, {"personality": pid, "kos": 0, "battles": 0, "victims": []})
        for key, row in rows.items():
            m = now.get(key)
            row["dead"] = key in dead
            row["gone"] = m is None
            if m:
                row.update(name=m["name"], level=m["level"])
            const = m["species"] if m else dex.constant_of(_root(), row["name"])
            row["folder"] = (pokedex.load(_root(), const) or {}).get("folder") if const else None
            faint = next((f for f in run["faints"] if f["personality"] == key), None)
            row["fell"] = {k: faint[k] for k in ("against", "by", "counts")} if faint else None
        return sorted(rows.values(), key=lambda r: (-r["kos"], -r["battles"], r["name"]))


def _graveyard(save):
    """The Pokemon in Ian's graveyard: the last box, and the one before it
    while the one after is full (2026-09-27)."""
    counts, box, grave = collections.Counter(m["box"] for m in save["boxes"]), save["box_count"], set()
    while box >= 1:
        grave.add(box)
        if counts[box] < savefile.MONS_PER_BOX:
            break
        box -= 1
    return [m for m in save["boxes"] if m["box"] in grave]


@functools.lru_cache(maxsize=None)
def _item_constants():
    t = savefile._tables()
    return {t["tidy"](c, "ITEM_"): c for c in t["items"]}


def _item_constant(name):
    return _item_constants().get(name)


def _constant(trainer_id):
    names = battlelog._names()["trainers"]
    return names[trainer_id] if 0 < trainer_id < len(names) else None


def _constants(battle):
    return [c for c in (_constant(battle["trainer_a"]), _constant(battle["trainer_b"] or 0)) if c]


def _about(constants):
    """The fight these trainers belong to, as its copy names it. One that is
    not in the order, such as a trainer the player need not fight, is named
    by its trainers."""
    f = next((f for f in order() if set(constants) & set(f["constants"])), None)
    if f:
        return {k: f[k] for k in ("key", "label", "split", "kind")}
    return {"key": "+".join(constants) or "unknown", "label": " and ".join(_who(c) for c in constants) or "A trainer",
            "split": None, "kind": "trainer"}


def _species_name(species_id):
    return battlelog.species_name(species_id) or "?"


_SHOWN = {"constant": None}       # the hidden team that has shown itself in the battle being fought


def _hidden_from(constants, f, battle):
    """The teams to show for a fight with hidden teams: all of them, so the
    page never says which one this save meets, until a Pokemon that only the
    real one has is out. It stays known until the battle ends."""
    if not f or not any(c in alpha.hidden_teams(_root()) for c in constants):
        _SHOWN["constant"] = None
        return constants
    if (_story().get(f["key"]) or {}).get("mixed"):     # Charon's six are drawn from both, place by place
        _SHOWN["constant"] = None
        return list(f["constants"])
    mine = constants[0]
    names = {c: {m["name"] for m in team(c)["members"]} for c in f["constants"]}
    only = names[mine] - set().union(*(v for c, v in names.items() if c != mine))
    if only & {_species_name(x["species"]) for x in battle.get("enemyActive") or [] if x.get("species")}:
        _SHOWN["constant"] = mine
    return [mine] if _SHOWN["constant"] == mine else list(f["constants"])


def _in_fight(battle, who):
    """The battle being fought: the trainers' full teams, and what is out."""
    if not battle:
        _SHOWN["constant"] = None
        return None
    constants = [c for c in (_constant(i) for i in battle.get("trainer_ids") or []) if c]
    f = next((f for f in order() if set(constants) & set(f["constants"])), None)
    shown = _hidden_from(constants, f, battle)
    teams = [_named(c) for c in shown]
    out = {"turn": battle.get("turn"), "wild": not constants,
           "label": f["label"] if f else " and ".join(_who(c) for c in constants) or "A wild Pokémon",
           "teams": teams, "double": len(constants) > 1 or any(t["double"] for t in teams), "hidden": len(shown) > len(constants),
           "mixed": bool(f and (_story().get(f["key"]) or {}).get("mixed")),
           "foes": [{"name": _species_name(x["species"]), "level": x.get("level"),
                     "hp": [x.get("currentHp"), x.get("maxHp")]}
                    for x in battle.get("enemyActive") or [] if x.get("species")]}
    out["weather"] = _weather(out["teams"], out["hidden"])
    return out


COMPANION = Companion()


# -- the text form ------------------------------------------------------------------

def _why(item):
    bits = [f"needs {n['move']}" + (f" ({n['badge']})" if n["badge"] else "") for n in item["needs"]]
    if item["beat"]:
        bits.append("beat " + " and ".join(item["beat"]))
    if item["beat_one"]:
        bits.append("beat " + " or ".join(item["beat_one"]))
    if item["opens"]:
        bits.append(f"opens in {item['opens']}'s split")
    if item["badges"]:
        bits.append(f"sold from {item['badges']} badges")
    return ", ".join(bits)


def _line(m):
    if m.get("egg"):
        return "Egg"
    bits = [f"Lv {m['level']} {m['name']}"]
    if m.get("hp"):
        bits.append(f"{m['hp'][0]}/{m['hp'][1]} HP")
    bits += [m["nature"], m["ability"], m["item"] or "no item", ", ".join(x["name"] for x in m["moves"])]
    if m["speed"]:
        bits.append(f"Speed {m['speed']}")
    return "; ".join(bits) + (" [over the cap]" if m.get("over") else "") + (" [dead]" if m.get("dead") else "")


SOURCES = {"game": "the running game", "closed": "the game as it closed", "save": "the last in-game save"}


def text(v):
    """The whole view as words, for a reader with no browser."""
    if not v["ready"]:
        return "Nothing to show: no game answers and no save file is watched." + (f" {v['error']}" if v["error"] else "")
    now, then = v["caps"]["now"], v["caps"]["next"]
    out = [f"From {SOURCES[v['source']]}, {v['at']}"]
    if v["error"]:
        out.append(f"The latest reading failed: {v['error']}")
    out.append(f"{v['split']}'s split, {v['badges']} badges. Level cap {now['cap']} ({now['for']})"
               + (f", then {then['cap']} ({then['for']})" if then else ""))
    out += ["", "TEAM"] + ["  " + _line(m) for m in v["team"]]
    fight = v["battle"]
    if fight:
        out += ["", f"IN BATTLE, turn {fight['turn']}: {fight['label']}"]
        out += [f"  out now: Lv {x['level']} {x['name']}, {x['hp'][0]}/{x['hp'][1]} HP" for x in fight["foes"]]
    if v["next"]:
        n = v["next"]
        out += ["", f"NEXT: {n['label']}, {n['place']}" + (", a double battle" if n["double"] else "")
                + (", each place from one of these two teams" if n["mixed"] else ", one of these teams" if n["hidden"] else "")]
        if n["weather"] and fightweather.text(n["weather"]):
            out.append(f"  opens in {fightweather.text(n['weather'])}")
        for t in n["teams"]:
            out += [f"  {t['label']}, AI flags: " + (", ".join(x[8:].replace("_", " ").title() for x in t["ai"]) or "none")] + ["    " + _line(m) for m in t["members"]]
        out += ["  then " + "; ".join(f"{f['label']} (ace {f['ace']})" for f in v["after"])] if v["after"] else []
    p = v["place"]
    if p:
        out += ["", f"PLACE: {p['name']}" + ("" if p["live"] else " (last seen)")]
        for i in p["items"] or []:
            if not i["had"]:
                out.append(f"  {i['label']} ({i['how']}{', ' + i['where'] if i['where'] else ''})"
                           + (f": {_why(i)}" if not i["ready"] else ""))
        if p["items"] is None:
            out.append("  the items are still being worked out")
        for e in p["encounters"]:
            out.append(f"  encounter, {e['area']}: " + (f"used, {', '.join(e['spent'])}" if e["spent"] else "open"))
            for k in e["kinds"]:
                out.append(f"    {k['label']}: " + ", ".join(
                    f"{s['name']} {s['share']:.0%}" + (" (owned)" if s["owned"] else "") for s in k["species"]))
        out += [f"  trainer: {t['name']}" + (f", {t['where']}" if t["where"] else "") for t in p["trainers"]]
        out += [f"  check to make here: {c['first']}" for c in (p["checks"] or {}).get("here", []) if not c["done"]]
    for n in v["notes"]:
        e = n["entry"]
        said = [f"rated {e['rating']}" if e["rating"] else "", e["note"] or "",
                f"death: {e['death']['mon']}, killed by {e['death']['killer']}" if e["death"] else ""]
        if any(said):
            out += ["", f"NOTE, {n['what'].lower()}, {n['label']}: " + "; ".join(x for x in said if x)]
    out += ["", "FAINTS"] + [f"  Lv {f['level']} {f['name']}: {f['by'] or 'cause not seen'}"
                             + (f", against {f['against']}" if f["against"] else "")
                             + ("" if f["counts"] else " (does not count)") for f in v["faints"]]
    out += ["", "KNOCK-OUTS"] + [f"  {r['name']}: {r['kos']} in {r['battles']} battles" + (" [dead]" if r["dead"] else "")
                                 for r in v["frags"] if r["battles"]]
    out += ["", f"BOX, {len(v['box'])}"] + ["  " + m["slot"] + ": " + _line(m) for m in v["box"]]
    out += ["", "BATTLES"] + [f"  {b['who']}: {b['result']} in {b['turns']} turns" for b in v["battles"][:20]]
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description="Everything the run companion shows, as text.")
    p.add_argument("--ram", help="read this copy of main memory in place of the emulator")
    p.add_argument("--save", help="read this save file in place of the emulator")
    p.add_argument("--json", action="store_true", help="the page's own data")
    args = p.parse_args(argv)
    v = None
    if not args.ram and not args.save:
        try:
            with urllib.request.urlopen(URL, timeout=10) as r:
                v = json.loads(r.read())
        except (OSError, urllib.error.URLError, ValueError):
            pass
    if v is None:
        saved = None
        if args.save:
            with open(args.save, "rb") as f:
                saved = (f.read(), None, 0, args.save)
        c = Companion(game=(lambda: None) if args.save else lambda: livegame.read(args.ram), saved=lambda: saved)
        c._warm()
        c._write = lambda: None         # a look from the side leaves the run's notes alone
        c.tick()
        v = c.view()
    print(json.dumps(v, indent=1, ensure_ascii=False) if args.json else text(v))
    return 0 if v["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
