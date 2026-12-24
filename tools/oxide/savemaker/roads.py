"""The mandatory fights, walked: every map crossing of the story road.

    python3 -m tools.oxide.savemaker.roads [--list] [--sheets folder] [route ...]

One game a crossing (balance/required.py, CROSSINGS). It starts where the
player comes in, walks to where they leave, and must meet every trainer the
field model calls mandatory and be able to go on after each. Trainers who turn
or walk are met or not, as in play, and are only listed.
"""
import argparse
import os
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed

from tools.oxide.balance import required
from tools.oxide.savemaker.make import make
from tools.oxide.savemaker.play import Game
from tools.oxide.savemaker.road import Road

STOPS = {"HQ": "saturn 2", "Galactic": "stark", "Barry": "barry 6"}
# Crossings the story makes twice on the way to one stop: which visit it is.
VISITS = {("ROUTE_205_SOUTH", "VALLEY_WINDWORKS_OUTSIDE"): 2}

# Crossings a scene on the same map opens first (checks.py plays the scene): the stop after it.
OPENED = {("Byron", "ROUTE_210_SOUTH"): "byron@route_210_north"}


def leads(field, start, goal):
    """Whether the map's own ground leads from start to goal."""
    seen, line = {start}, [start]
    while line:
        for there in field.steps(line.pop()):
            if there in goal:
                return True
            if there not in seen:
                seen.add(there)
                line.append(there)
    return False


def crossing(row):
    """What a walk over one crossing showed: [(what was looked at, whether it held)]."""
    split, name, source, target = row
    field = required.Field(name, split)
    start, goal = field.ends(source), field.ends(target)
    inside = [n for xz in sorted(start) for n in ([xz] if field.standable(xz) and xz not in field.ends(target) else [])
              or [s for s in field.steps(xz)]]
    if not inside:
        raise RuntimeError("nowhere to stand at the start")
    must = {t["script"] for t, verdict in required.crossing(*row)
            if verdict == "required" and not required.moves_or_turns(t) and t["script"] not in required.HONOUR_REQUIRED}
    place = OPENED.get((split, name)) or f"{STOPS.get(split, split.lower())}@{name.lower()}/{VISITS.get((name, source), 1)}"
    # The way in nearest the middle that leads on: a border can have closed pockets.
    middle = inside[len(inside) // 2]
    inside.sort(key=lambda t: abs(t[0] - middle[0]) + abs(t[1] - middle[1]))
    x, z = next((t for t in inside if leads(field, t, goal)), middle)
    with Game(make(place, name, x, z, party="strong")[0]) as game:
        game.boot()
        road = Road(game, name, split)
        arrived, around = road.travel(goal), False
        if not arrived and road.fights:         # a beaten trainer can stand in the way until the map is left
            around = arrived = road.out_and_back(start) and road.travel(goal)
        met = {t for fight in road.fights for t in fight}
        found = [(f"from {source} to {target}, {len(road.fights)} battles, {road.scenes} scenes, ends at {game.where()}"
                  + (", by leaving the map and coming back" if around else "")
                  + (f", blocked at {sorted(road.shut)[:4]}" if not arrived else ""), arrived)]
        found += [(f"{t} is met and beaten", t in met and bool(game.beaten(t))) for t in sorted(must)]
        found += [("fought: " + " + ".join(f), True) for f in road.fights]
        game.shot()
        return found, game


def play(row, sheets=None):
    title, begun = f"{row[0]}, {row[1]} from {row[2]}", time.time()
    try:
        found, game = crossing(row)
        if sheets:
            game.sheet(os.path.join(sheets, "_".join(row[:3]).replace("|", "-") + ".png"))
        return title, found + [(f"{time.time() - begun:.0f} seconds", True)]
    except Exception:
        return title, [(traceback.format_exc(), False)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--sheets")
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    args = ap.parse_args()
    rows = [r for r in required.CROSSINGS if not args.names or any(n.upper() in f"{r[0].upper()} {r[1]}" for n in args.names)]
    if args.list:
        print("\n".join(" ".join(r) for r in rows))
        return 0
    if args.sheets:
        os.makedirs(args.sheets, exist_ok=True)
    bad = 0
    with ProcessPoolExecutor(max_workers=args.jobs, max_tasks_per_child=1) as pool:
        for title, found in (job.result() for job in as_completed([pool.submit(play, r, args.sheets) for r in rows])):
            for what, held in found:
                bad += not held
                print(f"{'ok  ' if held else 'FAIL'}  {title}: {what}", flush=True)
    print("all passed" if not bad else f"{bad} failed")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
