"""The game in play order, worked out when asked: who uses a Pokemon, what the
player can have by a given point, and the whole list from start to finish.

    PYTHONPATH=. python3 -m tools.oxide.encounters.gameorder who Steelix
    PYTHONPATH=. python3 -m tools.oxide.encounters.gameorder who "Stealth Rock"
    PYTHONPATH=. python3 -m tools.oxide.encounters.gameorder have Maylene
    PYTHONPATH=. python3 -m tools.oxide.encounters.gameorder have "Eterna Forest"
    PYTHONPATH=. python3 -m tools.oxide.encounters.gameorder have Maylene Steelix
    PYTHONPATH=. python3 -m tools.oxide.encounters.gameorder list --split Gardenia

`who` takes a Pokemon, a move, an ability or an item. For a Pokemon or an item
it also says when the player can first have it. Add --json for the same answer
as data. About 20 seconds, nearly all of it reading the tree.

Nothing here is stored (Ian, 2026-12-25): a committed list would need a new
render at every landing. Each part has one home already:

  places, trainers, items, gifts, shops, wild tables   alpha.build
  what is mandatory, and the order of those fights     run-order.json
  what the player can own by the end of a split        balance/pool.py
  the way the story walks                              savemaker/story.py
  what a place's scripts change                        scriptindex.py, live

How far the order goes: splits are in order, places in a split are in walking
order, and mandatory fights have an exact order. The optional trainers, items
and script events inside one place have none.
"""
import argparse
import collections
import functools
import json
import re
import sys

from . import alpha, calc_trainers, dex, model, pokedex
from ..balance import pool

SPLITS = pool.SPLITS

# The story walk's legs (story.PATH) that are not named after their split.
LEG_SPLIT = {"saturn 2": "HQ", "first look at the ferry": "Galactic", "stark": "Galactic",
             "spear pillar": "Galactic", "cyrus 3": "Galactic", "rowan's report": "Volkner",
             "fight area tag": "Barry", "barry 6": "Barry", "cynthia": "League", "hall of fame": "League"}

# Flags and variables that say nothing about the story: scratch space, music,
# a talk already had, what the lists of items and trainers already show, and
# the ones the decomp has no name for.
_NOT_STORY = re.compile(r"UNK|UNUSED|DUMMY|OBJ_GFX|ALT_MUSIC|TALKED|OBTAINED|RECEIVED|DEFEATED|MAP_LOCAL|TEMP|"
                        r"PLAYER_STARTER|FIRST_ARRIVAL|COULD_NOT_RECEIVE|FOLLOWER_MON|NO_BATTLE|DAILY|"
                        r"PARTNER_TRAINER|^VAR_(RESULT|0x)|^\d")


@functools.lru_cache(maxsize=None)
def owned():
    """pool.species_by_split() with learncheck's split corrections, which pool
    leaves out so that the scorer's stored numbers do not move: Cynthia's
    Togepi egg comes after Jupiter in Eterna, so in Fantina's split."""
    from ..balance import learncheck
    out = {split: dict(have) for split, have in pool.species_by_split().items()}
    for (egg, how, _place), late in learncheck.SPLIT_FIXES.items():
        first = min((pool.split_index(s) for s, _level, h in pool.catches()[egg] if h != how), default=len(SPLITS))
        line = {egg} | {sp for sp, before in pool.pre_evolutions().items() if egg in before}
        for split in SPLITS[:min(first, pool.split_index(late))]:
            for sp in line - set(pool.caught()):
                out[split].pop(sp, None)
            out[split].pop(egg, None)
    return out


def _same(text):
    """A name reduced to its letters and digits, so "stealth rock",
    "Stealth Rock" and MOVE_STEALTH_ROCK can be compared."""
    return re.sub(r"[^a-z0-9]", "", text.lower().replace("é", "e"))


@functools.lru_cache(maxsize=None)
def _item_splits():
    """{item: the first split the player can have it in}, as the pool has it
    but for the mark that ends each shop's list."""
    return {i: s for i, s in pool._items_first().items() if i != "ITEM_END"}


# ---- the parts ------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def places(root):
    """[(split, place)] in play order, each place as alpha.build has it."""
    return [(s["split"], z) for s in alpha.build(root)["splits"] for z in s["zones"]]


def _trainers_in(place):
    return place["trainers"] + [t for g in place["gauntlets"] for t in g["trainers"]]


@functools.lru_cache(maxsize=None)
def _order(root):
    """{row key: its number among the mandatory fights}"""
    keys = [k for x in alpha.run_order(root) for k in ([x["boss"]] if "boss" in x else x["trainers"])]
    return {k: n for n, k in enumerate(keys)}


@functools.lru_cache(maxsize=None)
def trainers(root):
    """[{split, place, key, name, kind, required, teams}] in play order. A
    team is [{species, label, level, item, moves, ability}], with the moves
    and ability the game gives that member. `teams` holds more than one for a
    fight with versions (a rival's three starters) or two opponents."""
    order, out = _order(root), []
    for split, place in places(root):
        # A place's mandatory fights in their own order, then the others.
        for t in sorted(_trainers_in(place), key=lambda t: order.get(t["key"], len(order))):
            teams = []
            for version in t["teams"]:
                sets = calc_trainers.build_trainer(root, alpha._stem(version["constant"])) if version["team"] else []
                teams.append([dict(m, moves=s["moves"], ability=s["ability"])
                              for m, (_name, s) in zip(version["team"], sets)])
            out.append({"split": split, "place": place["zone"], "key": t["key"], "name": t["name"],
                        "kind": t["kind"], "required": t["required"], "teams": teams,
                        "constants": [v["constant"] for v in t["teams"]]})
    return out


def mandatory_fights(root):
    """[{split, place, name, kind, either}] for run-order.json's fights that
    are not optional, in the order the story sets."""
    rows = {t["key"]: t for t in trainers(root)}
    out = []
    for x in alpha.run_order(root):
        if x.get("optional"):
            continue
        fought = [rows[k] for k in ([x["boss"]] if "boss" in x else x["trainers"]) if k in rows]
        if fought:
            out.append({"split": x["split"], "place": fought[0]["place"], "kind": fought[0]["kind"],
                        "constants": [c for t in fought for c in t["constants"]],
                        "name": " and ".join(t["name"] for t in fought), "either": x.get("either")})
    return out


@functools.lru_cache(maxsize=None)
def story(root):
    """({split: [place]}, {place: [event]}): the places the story's walk goes
    through in each split, in order, and what each place's scripts change. An
    event is a story variable that is set, or somebody who appears or leaves
    (a flag that hides them is cleared or set)."""
    # Imported here because it changes the working directory to the repo.
    from .. import scriptindex
    from ..savemaker.story import PATH
    walk = {}
    for leg, text in PATH:
        split = LEG_SPLIT.get(leg) or leg.title()
        for name in text.split():
            if name.startswith("+"):
                continue        # a flag the walk sets by hand, not a map
            zone = alpha.zone_of("MAP_HEADER_" + name.split("#")[0].upper())
            row = walk.setdefault(split, [])
            if not row or row[-1] != zone:
                row.append(zone)
    index = scriptindex.Index(scriptindex.Tree())
    maps, events = scriptindex.Maps(index), {}
    for header in index.headers:
        entries = maps.view(header)[0]
        for kind, one in (("vars", "var"), ("flags", "flag")):
            for e in entries.get(kind, []):
                if not e["reached"] or e["op"] in ("check", "hides"):
                    continue
                name = str(scriptindex.fmt_value(index.consts, one, e[one]))
                if _NOT_STORY.search(name):
                    continue
                shown = name.split("_", 1)[-1].replace("_", " ").capitalize()
                if name.startswith("FLAG_HIDE_"):
                    shown = f"{shown[5:].capitalize()} {'appears' if e['op'] == 'clear' else 'leaves'}"
                else:
                    shown += "" if e["op"] == "set" else f" ({e['op']})"
                here = events.setdefault(alpha.zone_of(header), [])
                if shown not in here:
                    here.append(shown)
    return walk, events


# ---- who uses it ----------------------------------------------------------

def _resolve(root, name):
    """(kind, constant or None, name to show) for a Pokemon, a move, an
    ability or an item, tried in that order; None when nothing matches."""
    want = _same(name)
    species = dex.constant_of(root, name)
    if species:
        return "Pokemon", species, dex.display_name(species)
    for constant, shown in pool._move_names().items():
        if want in (_same(shown), _same(constant[len("MOVE_"):])):
            return "move", constant, shown
    for t in trainers(root):
        for m in (m for team in t["teams"] for m in team):
            if want == _same(m["ability"]):
                return "ability", None, m["ability"]
    for constant in alpha._item_records(root):
        shown = alpha.item_label(root, constant)
        if want in (_same(shown), _same(constant[len("ITEM_"):])):
            return "item", constant, shown
    return None


def who(root, name):
    """{kind, name, uses, splits, trainers, mandatory, first} for a name, or
    None. A trainer counts once, however many versions or members match."""
    found = _resolve(root, name)
    if not found:
        return None
    kind, constant, shown = found
    matches = {"Pokemon": lambda m: m["species"] == constant,
               "move": lambda m: shown in m["moves"],
               "ability": lambda m: m["ability"] == shown,
               "item": lambda m: m["item"] == constant}[kind]
    uses, fought = [], collections.Counter()
    for t in trainers(root):
        fought[t["split"]] += 1
        members = []
        for team in t["teams"]:
            members += [m for m in team if matches(m) and m not in members]
        if members:
            uses.append({**{k: t[k] for k in ("split", "place", "name", "kind", "required", "constants")}, "members": members})
    out = {"kind": kind, "name": shown, "uses": uses, "trainers": sum(fought.values()),
           "mandatory": sum(u["required"] for u in uses),
           "splits": {s: [sum(u["split"] == s for u in uses), n] for s, n in fought.items()}}
    if kind == "Pokemon":
        out["first"] = next((s for s in SPLITS if constant in owned()[s]), None)
    elif kind == "item":
        out["first"] = _item_splits().get(constant)
    return out


# ---- what the player can have ---------------------------------------------

def _grown(species, held, split):
    """Every stage a set of species can reach at the split's cap with the
    items held, by the pool's own evolution rules."""
    have, todo = set(species), list(species)
    items = pool.evolution_items_first()
    while todo:
        for level, item, target in pool.evolutions(todo.pop()):
            # An evolution by place has no item to hold, so its split decides.
            ready = (item in held or item.startswith("PLACE_") and item in items
                     and pool.split_index(items[item]) <= pool.split_index(split)) if item \
                else level <= pool.caps()[split]
            if ready and target not in have:
                have.add(target)
                todo.append(target)
    return have


def have(root, point, split=None):
    """What the player can own by the end of a split, or by the end of a
    place the first time the walk reaches it (`split` picks a later visit).
    {point, split, cap, species, items}, or None when nothing has that name."""
    want = _same(point)
    named = next((s for s in SPLITS if _same(s) == want), None)
    if named and not split:
        return {"point": f"the end of {named}'s split", "split": named, "cap": pool.caps()[named],
                "species": set(owned()[named]),
                "items": {i for i, s in _item_splits().items() if pool.split_index(s) <= pool.split_index(named)}}
    rows = places(root)
    at = next((n for n, (s, z) in enumerate(rows)
               if _same(z["zone"]) == want and s in SPLITS and (not split or _same(s) == _same(split))), None)
    if at is None:
        return None
    here = rows[at][0]
    before = SPLITS[SPLITS.index(here) - 1] if here != SPLITS[0] else None
    species = set(owned()[before]) if before else set()
    first = _item_splits()
    items = {i for i, s in first.items() if before and pool.split_index(s) <= pool.split_index(before)}
    for s, z in rows[:at + 1]:
        if s != here:
            continue
        for w in z["wild"]:
            species.update(w["species_ids"])
        for x in z["scripted"]:
            if not x["planned"]:
                species.update(x["pool_ids"])
        found = {r["item"] for kind in ("pickups", "gifts", "shop") for r in z[kind]}
        found |= {r["item"] for t in _trainers_in(z) for r in t["rewards"]}
        # An item behind a field move the player lacks waits for its split.
        items |= {i for i in found if i in first and pool.split_index(first[i]) <= pool.split_index(here)}
    # So does a Pokemon that needs a rod or Surf.
    theirs = owned()[here]
    return {"point": f"the end of {rows[at][1]['zone']}, in {here}'s split", "split": here,
            "cap": pool.caps()[here], "species": {s for s in _grown(species, items, here) if s in theirs},
            "items": items}


# ---- in words -------------------------------------------------------------

def _need(t):
    return "boss" + ("" if t["required"] else ", optional") if t["kind"] == "boss" \
        else "mandatory" if t["required"] else "optional"


def _weather(root, constants):
    """", opens in Rain (Route 215)" for a fight that opens in a weather or a
    room, "" for the rest."""
    from . import fightweather      # it reads this module's play order
    words = fightweather.line(root, [alpha._stem(c) for c in constants])
    return f", opens in {words}" if words else ""


def print_who(root, got):
    n, total = len(got["uses"]), got["trainers"]
    print(f"{got['name']} ({got['kind']}): {n} of {total} trainers ({n / total:.1%}), {got['mandatory']} mandatory.")
    if "first" in got:
        print(f"The player can first have it in {got['first']}'s split." if got["first"]
              else "Nothing gives it to the player before the post-game.")
    for split, (used, fought) in got["splits"].items():
        if not used:
            continue
        print(f"\n{split}: {used} of {fought}")
        for u in (u for u in got["uses"] if u["split"] == split):
            print(f"  {u['place']}: {u['name']} ({_need(u)}{_weather(root, u['constants'])})")
            for m in u["members"]:
                item = f" @ {alpha.item_label(root, m['item'])}" if m["item"] not in (None, "ITEM_NONE") else ""
                print(f"      {m['label']} {m['level']}{item}, {m['ability']}: {', '.join(m['moves'])}")


def print_have(root, got, name=None):
    if name:
        found = _resolve(root, name)
        if not found or found[0] in ("move", "ability"):
            sys.exit(f"no Pokemon or item called {name!r}")
        kind, constant, shown = found
        yes = constant in got["species" if kind == "Pokemon" else "items"]
        print(f"{'Yes' if yes else 'No'}: the player {'can' if yes else 'cannot'} have {shown} by {got['point']}.")
        return
    print(f"By {got['point']} (level cap {got['cap']}) the player can have:")
    for title, names in ((f"{len(got['species'])} Pokemon, evolutions included", map(dex.display_name, got["species"])),
                         (f"{len(got['items'])} items", (alpha.item_label(root, i) for i in got["items"]))):
        print(f"\n{title}\n  {', '.join(sorted(names))}")


def print_list(root, only=None):
    fights, (walk, events) = mandatory_fights(root), story(root)
    told = set()
    for split in alpha.SPLITS:
        if only and _same(only) != _same(split):
            continue
        cap = pool.caps().get(split)
        print(f"\n==== {split}{f', cap {cap}' if cap else ''} ====")
        if split in walk:
            print(f"The way the story goes: {', '.join(walk[split])}")
        mine = [f for f in fights if f["split"] == split]
        if mine:
            print("Mandatory fights, in order:")
        for n, f in enumerate(mine, 1):
            either = " (one of two ways through)" if f["either"] else ""
            print(f"  {n:2}. {f['name']}, {f['place']}{' (boss)' if f['kind'] == 'boss' else ''}{either}{_weather(root, f['constants'])}")
        for s, z in places(root):
            if s != split:
                continue
            print(f"\n  {z['zone']}")
            lines = [("Trainers", [f"{t['name']} ({_need(t)}{_weather(root, [v['constant'] for v in t['teams']])})" for t in _trainers_in(z)]),
                     ("Items", [p["label"] for p in z["pickups"] if p["item"]]),
                     ("Given", [g["label"] for g in z["gifts"] if g["item"]]),
                     ("Prizes", [r["label"] for t in _trainers_in(z) for r in t["rewards"]]),
                     ("Shop", [x["label"] for x in z["shop"]]),
                     ("Wild, rods and Surf included", sorted({x for w in z["wild"] for x in w["species"]})),
                     ("Pokemon from people and events", [x["label"] for x in z["scripted"] if not x["planned"]]),
                     # Which visit an event belongs to is not known, so a
                     # place's are told once, at the first.
                     ("Script events", events.get(z["zone"], []) if z["zone"] not in told else [])]
            told.add(z["zone"])
            for title, names in lines:
                if names:
                    print(f"    {title}: {', '.join(names)}")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("who", help="which trainers use a Pokemon, a move, an ability or an item")
    a.add_argument("name")
    a.add_argument("--json", action="store_true")
    a = sub.add_parser("have", help="what the player can have by the end of a split or a place")
    a.add_argument("point")
    a.add_argument("name", nargs="?", help="ask about one Pokemon or item only")
    a.add_argument("--split", help="which visit to a place, by its split")
    a.add_argument("--json", action="store_true")
    a = sub.add_parser("list", help="the game from start to finish")
    a.add_argument("--split")
    args = p.parse_args(argv)
    root = model.repo_root()
    if args.command == "list":
        if args.split and _same(args.split) not in map(_same, alpha.SPLITS):
            sys.exit(f"no split called {args.split!r}: {', '.join(alpha.SPLITS)}")
        print_list(root, args.split)
        return
    got = who(root, args.name) if args.command == "who" else have(root, args.point, args.split)
    if got is None:
        sys.exit(f"nothing called {args.name if args.command == 'who' else args.point!r}")
    if args.json:
        print(json.dumps(got, default=sorted, indent=1))
    elif args.command == "who":
        print_who(root, got)
    else:
        print_have(root, got, args.name)


if __name__ == "__main__":
    main()
