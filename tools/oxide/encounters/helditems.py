"""Every held item the player can have by a split, for the Battle tab and the
scorer's sixes.

    PYTHONPATH=. python3 -m tools.oxide.encounters.helditems [Gardenia]

The tab's own item list used to be the scorer's (fightsim.player_items): a
type booster of each type, Leftovers, Sitrus Berries and the Macho Brace, so
at Gardenia it offered three kinds of item where the player can have nineteen
(Ian, 2026-12-29). A six the scorer picks still starts from those, and its
tuning takes the rest from this list (plgoal3.run_items; Ian, the same day:
"All held items and Berries").

It is the item census (plgoal3.copies), which reads the balls, hidden items,
gifts, prizes and shops, with what that count leaves out: the Berry trees,
the gifts it cannot read (GIFTS) and what a traded Pokemon comes holding.

Left out on purpose: an item that does nothing in a trainer battle (IDLE), a
gift drawn at random each day (Pastoria's resist Berry, the Berry Master's),
since no copy of any one of them is sure, and what wild Pokemon hold.
"""
import collections
import functools
import json
import os
import re
import sys

from . import calc_trainers
from ..balance import data, plgoal3, pool, splits, walk
from ..balance import fightsim as fs

ANY = 99                                # a shop's or a tree's: no end of them

# Hold effects with no part in a trainer battle.
IDLE = {"HOLD_EFFECT_NONE", "HOLD_EFFECT_NO_EVOLVE", "HOLD_EFFECT_FRIENDSHIP_UP", "HOLD_EFFECT_EXP_SHARE",
        "HOLD_EFFECT_ENCOUNTERS_DOWN", "HOLD_EFFECT_FLEE", "HOLD_EFFECT_MONEY_UP", "HOLD_EFFECT_EXP_UP"}

# What the census misses: (split, item, copies). Each was read from its script
# or trade by hand.
GIFTS = [
    # npc_trades/kazza_abra.json and charap_chatot.json, the Pokemon's own item
    ("Roark", "ITEM_DESTINY_KNOT", 1), ("Gardenia", "ITEM_LEPPA_BERRY", 1),
    # scripts_veilstone_store_5f.s names its item in a variable the census does not follow
    ("Maylene", "ITEM_STICKY_BARB", 1),
    # scripts_route_221_house.s: one of the three a day, in turn
    ("Byron", "ITEM_BLACK_BELT", 1), ("Byron", "ITEM_EXPERT_BELT", 1), ("Byron", "ITEM_SILK_SCARF", 1),
    # npc_trades/foppa_magikarp.json, the Meloetta's
    ("Galactic", "ITEM_LUM_BERRY", 1),
]

# Items that do something for their holder in the game and nothing in the
# simulator (a Leppa Berry there only helps a Pokemon that eats another's).
UNPLAYED = {"Destiny Knot", "Leppa Berry", "Mental Herb", "Ring Target"}


@functools.lru_cache(maxsize=None)
def trees():
    """[(split, map, Berry)] for every Berry tree, in the split the player can
    first pick it in: its map's, or that of the last field move it needs."""
    with open(os.path.join(data.ROOT, "include", "data", "berry_init.h"), encoding="utf-8") as fh:
        grows = re.findall(r"\.berryItemID = (ITEM_\w+)", fh.read())
    needs, usable, out = walk.needs_of(), splits.field_move_splits(), []
    for (kind, patch), places in walk.soil_spots().items():
        for header in places:
            split = splits.map_split(header)[0]
            if split not in splits.SPLITS or patch >= len(grows):
                continue
            for m in needs.get((kind, patch), ()):
                if m in usable:
                    split = max(split, usable[m], key=splits.SPLITS.index)
            out.append((split, header, grows[patch]))
    return out


@functools.lru_cache(maxsize=None)
def _item(const):
    path = os.path.join(data.ROOT, "res", "items", "data", const[5:].lower() + ".json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _group(name, effect):
    if name in fs.BOOSTER_TYPE:
        return "Type boosters"
    return "Berries" if name.endswith("Berry") else "Held items"


def held(have):
    """{item, by the simulator's name for it: copies} of what is there to hold
    among these {ITEM_: copies}."""
    out = {}
    for it, n in have.items():
        rec, name = _item(it), calc_trainers._item_name(it)
        if rec and name and rec.get("holdEffect") not in IDLE and not rec["holdEffect"].startswith("HOLD_EFFECT_EVOLVE"):
            out[name] = min(n, ANY)
    return out


def played(have):
    """The same without the few the simulator does not play."""
    return {it: n for it, n in have.items() if it not in UNPLAYED}


@functools.lru_cache(maxsize=None)
def stock(split):
    """{item, by the simulator's name for it: copies by the split's end}."""
    order = splits.SPLITS
    upto = lambda s: order.index(s) <= order.index(split)
    have = collections.Counter({it: n for it, n in plgoal3.copies(split).items() if n > 0})
    for s, it, n in GIFTS:
        if upto(s):
            have[it] += n
    for s, _map, it in trees():
        if upto(s):
            have[it] = ANY
    return held(have)


@functools.lru_cache(maxsize=None)
def listed(split):
    """[{name, n, group, says, unplayed}], the page's list: the held items,
    then the Berries, then the type boosters, each by name."""
    named = {calc_trainers._item_name(it): _item(it) for it in
             set(plgoal3.copies(split)) | {g[1] for g in GIFTS} | {t[2] for t in trees()} if _item(it)}
    out = []
    for name, n in stock(split).items():
        rec = named[name]
        says = re.sub(r"\s+", " ", " ".join(rec["description"])).strip()
        says = re.sub(r"^(An item to be held by a Pokémon\.|A Poffin ingredient\.) ", "", says)
        out.append({"name": name, "n": n, "group": _group(name, rec["holdEffect"]), "says": says,
                    "unplayed": name in UNPLAYED})
    groups = ["Held items", "Berries", "Type boosters"]
    return sorted(out, key=lambda x: (groups.index(x["group"]), x["name"]))


def main(argv=None):
    for split in (argv if argv is not None else sys.argv[1:]) or pool.SPLITS:
        rows = listed(split)
        print(f"{split}: {len(rows)} kinds, where the scorer hands out {len(scorers(split))}")
        for g in ("Held items", "Berries", "Type boosters"):
            print(f"  {g}: " + ", ".join(f"{r['name']} {'any' if r['n'] >= ANY else r['n']}"
                                        + (" (not in the simulator)" if r["unplayed"] else "")
                                        for r in rows if r["group"] == g))


def scorers(split):
    """The kinds the scorer's rule can hand out by the split."""
    have = fs.player_items(split)
    return sorted(have["boosters"].values()) + [i for i in ("Leftovers", "Sitrus Berry", "Macho Brace") if have[i]]


if __name__ == "__main__":
    main()
