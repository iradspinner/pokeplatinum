"""The weather or room every trainer fight opens in, and the weather of every
place, read from the game's own files each time it is asked, so there is no
list to go stale (Ian, 2026-12-26).

    PYTHONPATH=. python3 -m tools.oxide.encounters.fightweather            # every fight with any
    PYTHONPATH=. python3 -m tools.oxide.encounters.fightweather places     # every map with any
    PYTHONPATH=. python3 -m tools.oxide.encounters.fightweather --json

A fight's opening comes from three places, in the order the engine asks
(battle_lib.c, BattleSystem_TriggerEffectOnSwitch):

  the fight    the trainers listed there for a Trick Room or a Wonder Room
               that never ends
  the place    the map header's weather, or the harsh sun the battle is given
               in Flint's room (field_battle_data_transfer.c)
  an ability   Drizzle, Drought, Sand Stream or Snow Warning on a Pokemon that
               starts on the field: the trainer's lead, both leads of a double,
               and the partner's lead where one fights beside the player

A weather replaces the one before it, so a lead's ability wins over the place,
and of two leads the slower one's stays. A room and a weather stand together.
None of them runs out. A weather move used later takes a place's or an
ability's weather away for good, which `later` is for: the members and moves
that can still change what the fight opened in.

The player has no weather move, and no weather ability but by an Ability Patch
(Ian's ruling, held by test_rulings.py), so what is listed here is otherwise all
there is.
"""
import argparse
import functools
import json
import os
import re

from . import alpha, areaitems, calc_trainers, dex, model, pokedex, trainers
from ..balance import pairs, splits as bsplits

# What the engine calls hail plays as the later games' snow since 2026-11-03:
# it hurts nobody and raises an Ice type's Defense by half.
NAMES = {"Rain": "Rain", "Sun": "Harsh sun", "Sand": "Sandstorm", "Hail": "Snow", "Fog": "Deep fog"}
# The subscript each switch-in ability runs, and the weather it leaves.
SUBSCRIPTS = {"drizzle": "Rain", "drought": "Sun", "sand_stream": "Sand", "snow_warning": "Hail"}
MOVE_EFFECTS = {
    "WEATHER_RAIN": "Rain", "WEATHER_SUN": "Sun",
    "WEATHER_SANDSTORM": "Sand", "WEATHER_HAIL": "Hail",
    "WEATHER_SNOW": "Hail", "TRICK_ROOM": "Trick Room",
    "WONDER_ROOM": "Wonder Room", "MAGIC_ROOM": "Magic Room",
    "GRAVITY": "Gravity"}
QUIET = ("Cloud Nine", "Air Lock")


def _read(root, *parts):
    with open(os.path.join(root, *parts), encoding="utf-8") as f:
        return f.read()


def shown(kind):
    return NAMES.get(kind, kind)


# -- what the engine says ------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def room_trainers(root):
    """{trainer constant: [room]} from every sPermanent<Room>Trainers list in
    battle_lib.c, so a new kind of room shows up here by itself."""
    out = {}
    for room, body in re.findall(r"\bsPermanent(\w+)Trainers\[\] = \{(.*?)\};",
                                 _read(root, "src", "battle", "battle_lib.c"), re.S):
        name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", room)
        for constant in re.findall(r"^\s*(TRAINER_\w+),", body, re.M):
            if constant != "TRAINER_NONE":
                out.setdefault(constant, []).append(name)
    return out


@functools.lru_cache(maxsize=None)
def weather_abilities(root):
    """{ability name: weather} from the engine's switch-in step."""
    code = _read(root, "src", "battle", "battle_lib.c")
    step = code[code.index("case SWITCH_IN_CHECK_STATE_WEATHER_ABILITIES:"):]
    step = step[:step.index("case SWITCH_IN_CHECK_STATE_INTIMIDATE:")]
    return {ability.replace("_", " ").title(): SUBSCRIPTS[script] for ability, script in
            re.findall(r"case ABILITY_(\w+):.*?subscript = subscript_(\w+);", step, re.S)}


@functools.lru_cache(maxsize=None)
def weather_moves(root):
    """{move name: the weather or room it brings}."""
    return {rec["name"]: MOVE_EFFECTS[rec["effect"]] for rec in _moves(root).values()
            if rec.get("effect") in MOVE_EFFECTS}


# -- the places ---------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _calendar():
    """{day-of-year weather constant: {battle weather or None: days}}."""
    const = bsplits._read("include", "constants", "overworld_weather.h")
    table = bsplits._read("src", "field_overworld_weather.c")
    days = [(day, [w.strip() for w in row.split(",")])
            for day, row in re.findall(r"\[DAY_OF_YEAR_(\w+) - 1\] = \{([^}]*)\}", table)]
    out = {}
    for name, col in re.findall(r"#define (OVERWORLD_WEATHER_\w+)\s+\(OVERWORLD_WEATHER_YEARLY_START \+ (\d+)\)", const):
        if int(col) < len(days[0][1]):
            for day, row in days:
                out.setdefault(name, {}).setdefault(bsplits.BATTLE_WEATHER.get(row[int(col)]), []).append(day)
    return out


@functools.lru_cache(maxsize=None)
def place(header):
    """{"kind", "days"} for a map whose battles open in a weather, or in one on
    some days of the year; None for every other map. `days` lists the odd days
    out ("DEC_31"): those with the weather when `kind` is None, and those
    without it otherwise."""
    kind = bsplits.battle_weather(header)
    by_day = _calendar().get(bsplits.headers()[header].get("weather"), {})
    odd = {k: v for k, v in by_day.items() if k != kind}
    if not kind and not odd:
        return None
    return {"kind": kind, "days": [{"kind": k, "days": v} for k, v in odd.items()]}


def day_text(days):
    """"December 31" for "DEC_31", in the order of the year."""
    months = dict(zip("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(),
                      "January February March April May June July August September October November December".split()))
    return ", ".join(f"{months[d[:3]]} {int(d[4:])}" for d in days)


def place_label(header):
    zone = alpha.zone_of(header)
    return f"{zone} {areaitems._map_label(header, zone)}".strip() if zone else header.replace("_", " ").title()


def places():
    """[{map, label, kind, days}] for every map with a battle weather."""
    out = []
    for header in bsplits.headers():
        got = place(header)
        if got:
            out.append({"map": header, "label": place_label(header), **got})
    return out


# -- a fight ------------------------------------------------------------------------

def _maps(root, stem):
    """The maps a trainer is fought on, as alpha.trainer_map reads them."""
    tr = calc_trainers._tables(root)["ids"].get("TRAINER_" + stem.upper())
    return sorted(bsplits.trainer_maps().get(tr) or bsplits.trainer_mentions().get(tr) or ())


def _speed(root, member, built):
    """A lead's Speed as the battle has it, without its item."""
    rec = pokedex.load(root, member["species"]) or {}
    base = (rec.get("stats") or {}).get("speed", 0)
    iv = member["iv_scale"] * calc_trainers.MAX_IV // calc_trainers.MAX_IV_SCALE
    raw = (2 * base + iv) * member["level"] // 100 + 5
    up = {"Timid", "Hasty", "Jolly", "Naive"}
    down = {"Brave", "Relaxed", "Quiet", "Sassy"}
    return raw * 11 // 10 if built["nature"] in up else raw * 9 // 10 if built["nature"] in down else raw


@functools.lru_cache(maxsize=None)
def _moves(root):
    """The moves by name and effect. Kept while the program runs: neither a
    move's name nor its weather changes under a running server."""
    return pokedex.moves(root)


def _members(root, stem, data=None):
    """[{who, ability, moves, speed}] in party order. Speed only matters
    between leads that bring a weather, so nobody else's is worked out."""
    data = data if data is not None else trainers.load(root, stem)
    brings, out = weather_abilities(root), []
    for m, (_name, s) in zip(data.get("party") or [], calc_trainers.build_trainer(root, stem, data, _moves(root))):
        out.append({"who": dex.display_name(m["species"]), "ability": s["ability"], "moves": s["moves"],
                    "speed": _speed(root, m, s) if s["ability"] in brings else None})
    return out


def fight(root, stems, partner=None, maps=None, data=None, rooms=None):
    """What a fight against these trainers opens in.

    {"opens": [{"kind", "name", "from": "fight" | "place" | "ability", "why"}], where
              an ability's also says whether it is the player's partner's,
     "over":  the place's weather a lead's ability replaced, or None,
     "days":  a place whose weather follows the calendar (see `place`),
     "quiet": a lead whose Cloud Nine holds the weather's effects off, or None,
     "later": [{"kind", "name", "who", "how", "lead"}]}

    `data` is {stem: an unsaved edit of its file}. `rooms` names the trainers
    whose permanent rooms hold, where they are not the ones fought: the Test
    Trainer has those of the trainer it stands in for."""
    data = data or {}
    opens, later = [], []
    for stem in rooms or stems:
        for room in room_trainers(root).get("TRAINER_" + stem.upper(), []):
            opens.append({"kind": room, "name": room, "from": "fight", "why": "this fight's own rule"})
    maps = maps if maps is not None else sorted({m for stem in stems for m in _maps(root, stem)})
    here = [(m, place(m)) for m in maps if place(m)]
    ground = next(({"kind": p["kind"], "name": shown(p["kind"]), "from": "place", "why": place_label(m)}
                   for m, p in here if p["kind"]), None)
    days = next((dict(d, name=shown(d["kind"]) if d["kind"] else None, where=place_label(m), text=day_text(d["days"]))
                 for m, p in here for d in p["days"]), None)
    brings, quiet = weather_abilities(root), None
    leads, sides = [], [(stem, True) for stem in stems] + ([(partner, False)] if partner else [])
    for stem, foe in sides:
        d = data.get(stem)
        d = d if d is not None else trainers.load(root, stem)
        out = 2 if foe and len(stems) == 1 and d.get("double_battle") else 1
        for n, m in enumerate(_members(root, stem, d)):
            # The partner goes by name alone, as the tab's other words have them.
            owner = None if len(sides) < 2 else calc_trainers.trainer_name(root, d, stem) if foe else d["name"]
            if n < out:
                leads.append(dict(m, owner=owner, foe=foe))
                quiet = quiet or (m["who"] if m["ability"] in QUIET else None)
            elif m["ability"] in brings:
                kind = brings[m["ability"]]
                later.append({"kind": kind, "name": shown(kind), "who": m["who"], "how": m["ability"],
                              "owner": owner, "lead": False})
            for mv in m["moves"]:
                if mv in weather_moves(root):
                    kind = weather_moves(root)[mv]
                    later.append({"kind": kind, "name": shown(kind), "who": m["who"], "how": mv,
                                  "owner": owner, "lead": n < out})
    # The fastest lead's ability speaks first, so the slowest one's weather is left.
    setters = sorted((m for m in leads if m["ability"] in brings), key=lambda m: -m["speed"])
    air, over = ground, None
    for m in setters:
        kind = brings[m["ability"]]
        if air and air["kind"] == kind:
            continue        # already up for good: the ability says nothing
        if air and air["from"] == "place":
            over = air
        air = {"kind": kind, "name": shown(kind), "from": "ability", "partner": not m["foe"],
               "why": f"{m['owner'] + chr(39) + 's ' if m['owner'] else ''}{m['who']}, {m['ability']}"}
    if air:
        opens.append(air)
    return {"opens": opens, "over": over, "days": days, "quiet": quiet, "later": later}


@functools.lru_cache(maxsize=None)
def _pairs():
    return {p["key"]: p for p in pairs.pairs() if len(p["stems"]) > 1}


@functools.lru_cache(maxsize=None)
def _partners():
    return pairs.partner_maps()


def _partner(maps):
    """The partner beside the player on these maps, or None."""
    return next((stems[0] for m, stems in _partners().items() if m in maps), None)


def trainer(root, stem, data=None, place=None):
    """One trainer's fight, against the partner's team too where one follows
    the player there. Two trainers fought at once are `pair`'s. `place` is the
    trainer the Test Trainer stands in for, as its file has it if not given."""
    place = place or stem
    if place == calc_trainers.TEST_STEM:
        from . import testtrainer      # it reads the teams through trainers
        place = testtrainer.state(root)["place"]
    maps = _maps(root, place)
    return fight(root, [stem], _partner(maps), maps, {stem: data} if data is not None else None, [place])


def pair(root, key, data=None):
    p = _pairs()[key]
    return fight(root, p["stems"], next(iter(p["partners"]), None), sorted(p["maps"]), data)


@functools.lru_cache(maxsize=None)
def _pairs_of():
    out = {}
    for p in _pairs().values():
        for stem in p["stems"]:
            out.setdefault(stem, []).append(p)
    return out


def opening(root, stems):
    """The weather of one fight against all of these trainers."""
    if len(stems) == 1:
        return ways(root, stems[0])[0]["weather"]
    key = "+".join(sorted(stems))
    if key in _pairs():
        return pair(root, key)
    maps = sorted({m for stem in stems for m in _maps(root, stem)})
    return fight(root, list(stems), _partner(maps), maps)


def ways(root, stem, data=None):
    """[{"stems", "partner", "maps", "weather"}]: every way the player can meet
    this trainer, alone first where that can happen, then in each pair."""
    out, two = [], _pairs_of().get(stem, [])
    if not two or any(p.get("each_alone") for p in two):
        maps = _maps(root, stem)
        out.append({"stems": [stem], "partner": _partner(maps), "maps": maps, "weather": trainer(root, stem, data)})
    edited = {stem: data} if data is not None else None
    return out + [{"stems": p["stems"], "partner": next(iter(p["partners"]), None), "maps": sorted(p["maps"]),
                   "weather": pair(root, p["key"], edited)} for p in two]


def text(f):
    """One line of words for a fight, "" when nothing is up."""
    out = [f"{o['name']} ({o['why']})" for o in f["opens"]]
    if f["over"]:
        out[-1] += f", replacing {f['over']['why']}'s {f['over']['name'].lower()}"
    words, d = " and ".join(out), f["days"]
    if d and d["name"] not in {o["name"] for o in f["opens"]}:
        when = d["text"] if len(d["days"]) < 3 else f"{len(d['days'])} days a year"
        odd = f"{d['name'].lower() if d['name'] else 'clear'} on {when}"
        words = f"{words}, {odd}" if words else f"{odd} ({d['where']})"
    return words


def _name(root, stem):
    return calc_trainers.trainer_name(root, trainers.load(root, stem), stem)


def line(root, stems):
    """One line of words for a trainer, or for a fight's several versions: each
    way of meeting them is told apart only where they open differently."""
    told = {}
    for stem in stems:
        for w in ways(root, stem):
            told.setdefault(text(w["weather"]), []).append((stem, w))
    if len(told) == 1:
        return next(iter(told))
    out = []
    for words, met in told.items():
        stem, w = met[0]
        others = [_name(root, s) for s in w["stems"] if s != stem]
        how = f"beside {others[0]}" if others else "alone" if len(stems) == 1 else _name(root, stem)
        out.append(f"{how}: {words or 'nothing'}")
    return "; ".join(out)


# -- the whole game ------------------------------------------------------------------

def table(root=None):
    """[{split, place, name, kind, required, stems, partner, maps, weather}] in
    play order: a row for each fight the player can meet. Two trainers who can
    also be fought one at a time have a row for each way."""
    from . import gameorder
    root = root or model.repo_root()
    met = [(t, [alpha._stem(v) for v in t["constants"]]) for t in gameorder.trainers(root)]
    names = {stem: t["name"] for t, stems in met for stem in stems}
    rows, seen = [], set()
    for t, stems in met:
        for stem in stems:
            for way in ways(root, stem):
                key = "+".join(way["stems"])
                if key in seen:
                    continue
                seen.add(key)
                rows.append({"split": t["split"], "place": t["place"], "kind": t["kind"], "required": t["required"],
                             "name": " and ".join(dict.fromkeys(names.get(s) or _name(root, s) for s in way["stems"])), **way})
    return rows


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("what", nargs="?", choices=("fights", "places"), default="fights")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    rows = places() if args.what == "places" else table()
    if args.json:
        print(json.dumps(rows, indent=1))
        return
    if args.what == "places":
        for r in rows:
            odd = "; ".join(f"{shown(d['kind']) if d['kind'] else 'none'} on {len(d['days'])} days" for d in r["days"])
            print(f"{r['label']}: {shown(r['kind']) if r['kind'] else 'none'}{f' ({odd})' if odd else ''}")
        return
    for r in rows:
        if text(r["weather"]):
            print(f"{r['split']} | {r['place']} | {r['name']} | {'mandatory' if r['required'] else 'optional'} | {text(r['weather'])}")


if __name__ == "__main__":
    main()
