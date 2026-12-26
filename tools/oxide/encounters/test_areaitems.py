"""The Tables tab's items (areaitems.py): every item the alpha checklist
lists is filed once, needs the field moves the map puts in its way, and is
ticked by the save or by hand.

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_areaitems

The ticks are written to a temporary file, never to the player's own.
"""
import os
import sys
import tempfile

from . import alpha, areaitems, model
from ..balance import splits as bsplits

# What stands in the way of an item, read off its map's tiles: (place, item, the moves it shows).
NEEDS = [
    ("Route 203", "Repel", []),
    ("Floaroma Meadow", "Leaf Stone", ["Surf"]),             # above a ledge, by way of Fuego Ironworks
    ("Eterna City", "TM83 Expanding Force", ["Cut"]),
    ("Route 207", "Shuca Berry", ["Bicycle"]),               # up the slope, or by Cycling Road
    ("Route 207", "Babiri Berry", ["Rock Smash", "Strength", "Rock Climb"]),
    ("Route 212", "Heart Scale", []),                        # under a bike bridge, on foot
    ("Route 212", "TM78 Captivate", ["Bicycle"]),            # over one
    ("Route 218", "Heart Scale", ["Surf"]),
    ("Ravaged Path", "Passho Berry", ["Rock Smash", "Surf"]),
    ("Mt. Coronet", "Stone Plate", ["Surf", "Waterfall"]),
    ("Acuity Lakefront", "Reaper Cloth", ["Rock Climb"]),
]


def check_rows(results, data, root):
    want = {"pickups": 0, "gifts": 0, "rewards": 0, "shop": 0}
    for s in alpha.build(root)["splits"]:
        for z in s["zones"]:
            want["pickups"] += sum(1 for p in z["pickups"] if p["item"])
            want["gifts"] += sum(1 for g in z["gifts"] if g["item"])
            want["shop"] += len(z["shop"])
            for t in z["trainers"] + [t for g in z["gauntlets"] for t in g["trainers"]]:
                want["rewards"] += len(t["rewards"])
    kind = {"ball": "pickups", "hidden": "pickups", "gift": "gifts", "trainer": "rewards", "shop": "shop"}
    got = dict.fromkeys(want, 0)
    for r in data["rows"].values():
        got[kind[r["how"]]] += 1
    results.append(("every item the alpha checklist lists has one row", got == want, f"{got}, wanted {want}"))

    shown, twice = set(), []
    for key, a in data["areas"].items():
        shown.update(a["here"])
        shown.update(a["around"])
        if len(set(a["here"] + a["around"])) != len(a["here"]) + len(a["around"]):
            twice.append(key)
    lost = [r for r in data["rows"] if r not in shown]
    results.append(("every row is on some area's page, and once on each", not lost and not twice,
                    f"{len(shown)} rows, lost {lost[:3]}, twice {twice[:3]}"))
    places = {p["area"] for p in data["places"]}
    results.append(("a place with items and nothing to catch has a row of its own, in walking order",
                    {"place:Veilstone City", "place:Galactic HQ", "place:Floaroma Meadow"} <= places
                    and all(p["order"] is not None and data["areas"][p["area"]]["here"] for p in data["places"]),
                    f"{len(places)} places"))


def check_needs(results, data, root):
    rows = list(data["rows"].values())
    wrong = []
    for zone, label, needs in NEEDS:
        said = [r["needs"] for r in rows if r["zone"] == zone and r["label"] == label]
        if needs not in said:
            wrong.append(f"{zone} {label}: {said}")
    results.append(("the moves in the way of eleven items read as the maps have them", not wrong, "; ".join(wrong)))
    usable = bsplits.field_move_splits()
    early = [r["id"] for r in rows for m in r["needs"]
             if areaitems.SPLITS.index(usable[m]) > areaitems.SPLITS.index(r["split"])]
    results.append(("no item opens before the last move it needs", not early, f"{early[:3]}"))
    stuck = [r["id"] for r in rows if r["unsure"]]
    results.append(("no item is out of reach of both the walk and the census", not stuck, f"{stuck[:3]}"))


def check_ticks(results, data, root):
    from . import test_savefile as T
    rows = data["rows"]
    ball = next(r for r in rows.values() if r["how"] == "ball")
    prize = next(r for r in rows.values() if r["how"] == "trainer")
    gift = next(r for r in rows.values() if r["how"] == "gift")
    save = T.make_save([], {}, box_size=T.BOX_SIZE_30, flags=[ball["flags"][0], prize["flags"][0]])
    old = os.environ.get("OXIDEX_ITEMS")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["OXIDEX_ITEMS"] = os.path.join(tmp, "items.json")
        try:
            got = areaitems.state(save)
            beside = {r["id"] for r in rows.values() if r.get("flags") and r["flags"][0] == prize["flags"][0]}
            results.append(("a save ticks the ball it picked up and the reward of the trainer it beat",
                            set(got["had"]) == {ball["id"]} | beside and got["by_hand"] == 0, f"{got}"))
            areaitems.set_picked(gift["id"], True, save)
            areaitems.set_picked(ball["id"], False, save)
            got = areaitems.state(save)
            results.append(("a tick by hand holds over the save, either way",
                            gift["id"] in got["had"] and ball["id"] not in got["had"] and got["by_hand"] == 2, f"{got}"))
            areaitems.set_picked(ball["id"], True, save)
            results.append(("ticking back what the save says leaves the row to the save",
                            areaitems.load_picked() == {gift["id"]: True}, f"{areaitems.load_picked()}"))
            areaitems.clear_picked()
            results.append(("clearing leaves what the save has", areaitems.state(save)["by_hand"] == 0
                            and ball["id"] in areaitems.state(save)["had"] and not areaitems.state(None)["had"], ""))
            older = T.make_save([], {}, box_size=T.BOX_SIZE_30, normal_size=T.NORMAL_SIZE - 4)
            got = areaitems.state(older)
            results.append(("a save on an older layout ticks nothing and says why",
                            not got["had"] and "older" in (got["save_error"] or ""), f"{got}"))
        finally:
            if old is None:
                os.environ.pop("OXIDEX_ITEMS", None)
            else:
                os.environ["OXIDEX_ITEMS"] = old


def main():
    root = model.repo_root()
    data, results = areaitems.build(root), []
    for check in (check_rows, check_needs, check_ticks):
        check(results, data, root)
    width = max(len(label) for label, _, _ in results)
    failed = 0
    for label, ok, note in results:
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:{width}}  {note[:200]}")
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
