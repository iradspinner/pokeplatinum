"""Every fight of the game on one scale: what it costs a player who walks in
without having looked it up.

Ian asked for it on 2026-12-26: a difficulty score in the OxiDex for each fight,
ordinary trainers too, that rests on something. The store beside this file
(difficulty.json) can't give one, since its bosses are read by a player who picks
the best six for the fight and practises it, which makes a gym leader look about
as hard as a Youngster read blind. Here every fight is met the same way:

- on the scorer's three boxes (plrun), at the place in the walk where the fight
  stands, with what that run has caught and lost by then, at the soft cap in
  force there. Never on a box of Ian's own (Ian, 2026-12-24);
- by a six drawn at random from the stronger half of the box (plteam.blind_pool,
  Ian, 2026-10-04), each member with four moves chosen without knowing the
  trainer and none of the run's scarce TMs, a random one in front;
- played by the fast search at the game's own odds. Once the fight starts it
  plays well and knows the trainer's team, so this is a good player with an
  unprepared team, and not a beginner.

    PYTHONPATH=. python3 -m tools.oxide.balance.plrate --read      # what is missing or out of date
    PYTHONPATH=. python3 -m tools.oxide.balance.plrate --store     # ratings.json, for the Trainers tab

The score is Ian's difficulty number (2026-10-07), the average faints plus 40
times the losing rate. It orders fights. It does not say what a fight will cost
Ian, who looks teams up and rehearses bosses.

Double battles have no search. fightsim's own simple player plays both kinds of
fight, and what it loses in the singles says what its number in a double is worth
on this scale (scale). A double's score is marked as an estimate.

Left out: a trainer the player only meets after the Hall of Fame or in a rematch,
one who fights beside the player, and the first battle with Barry, which costs
nothing to lose.
"""
import argparse
import datetime
import functools
import hashlib
import json
import math
import os
import random
import sys
import time

from . import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
import numpy as np

from ..encounters import trainers as tab
from . import (calc, data, fightsim as fs, pdoubles, pldifficulty, plengine, plfastpick as pick, plgoal3 as goal, plplan,
               plrun, plscore, plstudy, plteam, plwhole as whole, pool, required)

OUT = os.path.expanduser("~/oxide-trials/ratings")
SIXES, GOES = 24, 2         # sixes drawn on each box, and fights each of them plays
LOOKS = 40                  # looks ahead a decision. At 160 (plfast.READING), four times slower, 30 singles across
                            # the scale kept their order (rank correlation 0.98) and read about 7 points lower


@functools.lru_cache(maxsize=None)
def runs():
    """The scorer's boxes: the runs plrun picked."""
    return tuple(plrun.saved()["picked"])


# ---- the fights -------------------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def fights():
    """[{"key" (as the Trainers tab has it: a stem, or a pair's key), "ids",
    "partners", "split", "at" (the fight of plwhole's walk it is met at, or
    just before), "single"}], in play order."""
    ox = data.oxide_trainers()
    by_stem = {t["stem"]: i for i, t in ox.items()}
    story = {i for f in data.fights()["fights"] for i in f["tr_ids"]}
    first = {i for f in data.fights()["fights"] if f["key"] == whole.FREE for i in f["tr_ids"]}
    out = []
    for r in tab._summary(data.ROOT, tab._stamp(data.ROOT)):
        i = by_stem.get(r["stem"])
        if i is None or r["split"] not in pool.SPLITS or not r["party"] or "rematch" in r["stem"] or i in first:
            continue
        if i not in story and r["stem"].startswith(required.PARTNER_STEMS) and i not in met():
            continue
        single = not (ox[i].get("battle_type") == "Doubles" and len(ox[i]["party"]) > 1)
        out.append({"key": r["stem"], "ids": [i], "partners": [], "split": r["split"], "single": single})
    for p in tab.pair_entries():
        ids = [by_stem[s] for s in p["stems"] if s in by_stem]
        split = p["split"] or next((f["split"] for f in out if f["key"] == p["stems"][0]), None)
        if len(ids) == 2 and split in pool.SPLITS:
            out.append({"key": p["key"], "ids": ids, "partners": [by_stem[s] for s in p["partners"] if s in by_stem][:1],
                        "split": split, "single": False})
    for f in out:
        f["at"] = stands(f)
        f["level"] = level(f)
    return sorted(out, key=lambda f: (f["at"], f["key"]))


@functools.lru_cache(maxsize=None)
def met():
    """{trainer id: the fight of the walk it is met in}."""
    return {i: n for n, f in reversed(list(enumerate(whole.fights()))) for i in f["row"]["ids"]}


def stands(f):
    """The number of the walk's fight this one is, or where it is not one of
    the walk's, of the first that is as far along and by which the level cap
    is two over its ace: plwhole's rule for a prize trainer."""
    if f["ids"][0] in met() and whole.fights()[met()[f["ids"][0]]]["split"] == f["split"]:
        return met()[f["ids"][0]]
    ox, order = data.oxide_trainers(), whole.fights()
    mine = [n for n, g in enumerate(order) if g["split"] == f["split"]]
    place = goal.stands(f["split"], [ox[i]["constant"] for i in f["ids"]])
    far = math.inf if place is None else place
    strong = min(max(m["level"] for i in f["ids"] for m in ox[i]["party"]) + 2, pool.caps()[f["split"]])
    return next((n for n in mine if goal.closes(order[n]["row"]) or (order[n]["place"] is not None and order[n]["place"] >= far
                 and whole._cap(order, n, f["split"]) >= strong)), mine[-1])


def level(f):
    """The level the player's six stands at: the boss's own at a boss, else
    the soft cap in force there."""
    g = whole.fights()[f["at"]]
    if set(f["ids"]) & set(g["row"]["ids"]):
        return whole.level(f["at"], data.oxide_trainers()[f["ids"][0]])
    return whole._cap(whole.fights(), f["at"], f["split"])


# ---- the boxes ----------------------------------------------------------------------------------------------------

def box(run, at, lvl):
    """[record] of what this run brings to a fight met at `at`: each catch
    still alive, as far evolved as its stones take it, with the four moves
    the scorer gives a Pokemon it knows no trainer for."""
    r = whole.Run(run, False)
    whole.as_the_scorer(r, at)
    r.settle_trades(at)
    row, recs = whole.fights()[at]["row"], []
    for area, c in r.living(at):
        came = min(c.level, lvl)
        arrives = goal.arrival(goal.Catch(c.species, c.split, c.place, c.area), came) if c.cost else None
        m = whole.members(c.species, c.level, c.slot, c.gender, c.coin, row, lvl, arrives)[-1]
        recs.append(dict(m, area=area, catch=area, by_machine={}, moves=[x for x in m["moves"] if x not in m["by_machine"]]))
    return plstudy.fixed(recs)


def strength(args):
    """{area: how strong its catch is in this split}, by plteam's rule for the
    blind draw, on the box the run holds at the split's end."""
    run, split = args
    at, lvl = max(n for n, g in enumerate(whole.fights()) if g["split"] == split), pool.caps()[split]
    recs = box(run, at, lvl)
    st = fs.prepare(split, [], None, cap=lvl, given_side=recs)
    keys = [f"p{i}" for i in range(len(recs))]
    power = plteam.split_strength(st, keys, split, lvl)
    return args, {r["area"]: power[k] for k, r in zip(keys, recs)}


def stronger(run, at, lvl, power):
    """The half of a box a blind six is drawn from, six at least."""
    recs = box(run, at, lvl)
    ranked = sorted(recs, key=lambda r: -power.get(r["area"], -9))
    good = {r["area"] for r in ranked[:max(6, (len(recs) + 1) // 2)]}
    return [r for r in recs if r["area"] in good]


def draws(run, key, members):
    """The sixes a box sends into a fight, the first of each in front. They
    hang on the run and the fight alone, so a change to another trainer
    leaves them as they were."""
    rng = random.Random(f"{run} / {key}")
    return [rng.sample(members, min(6, len(members))) for _ in range(SIXES)]


# ---- a fight ------------------------------------------------------------------------------------------------------

BOXES = {}


def state(f, recs):
    """The fight against these records: (state, their keys, the trainers'
    keys, the AI flags)."""
    keys, ox = [f"p{i}" for i in range(len(recs))], data.oxide_trainers()
    ts = [ox[i] for i in f["ids"]]
    st = fs.prepare(f["split"], [plscore.with_genders(t) for t in ts], calc.fight_weather(f["ids"]),
                    fs.trick_room_for([t["constant"] for t in ts]), cap=f["level"], given_side=recs,
                    partners=[ox[i]["party"] for i in f["partners"]], doubles=not f["single"],
                    terrain=calc.fight_terrain(f["ids"]), fog=calc.fight_fog(f["ids"]))
    st["item_stock"], st["copies"] = dict(fs.player_items(f["split"])), {}
    if not f["single"]:
        st["battle"] = "tag" if len(ts) > 1 else "double"
        st["group_flags"] = [t["ai"] for t in ts]
        st["partner_flags"] = ox[f["partners"][0]]["ai"] if f["partners"] else 0
    return st, keys, [k for party in st["bosses"] for k in party], ts[0]["ai"]


def simple(st, f, setup, foes, flags, seed):
    """(won, faints) of one fight by fightsim's own simple player."""
    rng = random.Random(seed)
    random.seed(seed)
    order = list(setup.team[setup.lead:] + setup.team[:setup.lead])
    if f["single"]:
        r = fs.run_battle(st, order, foes, rng, flags, trick_room=st["trick_room"])
        return bool(r[1]), r[0]
    _clean, won, lost = pdoubles.play(st, order, rng)
    return bool(won), lost


def read(f):
    """One fight on every box."""
    t0 = time.time()
    fs.Battle.luck_spent = 0.0      # run_battle's own battles never set it
    pools = [BOXES[run, f["at"], f["level"]] for run in runs()]
    recs, mine = [], []
    for p in pools:
        mine.append(list(range(len(recs), len(recs) + len(p))))
        recs += p
    st, keys, foes, flags = state(f, recs)
    if f["single"]:
        plengine.prepare(st)
        pick._start(st, keys, foes, flags, {k: st["moves"][k] for k in keys})
    boxes, plain = [], []
    for run, own in zip(runs(), mine):
        rows, base = [], []
        for d, six in enumerate(draws(run, f["key"], own)):
            six = [keys[i] for i in six]
            setup = pick.with_items(st, six, {k: list(st["moves"][k])[:4] for k in six})
            s = pick.state(st, setup)
            seeds = [1000 * d + g for g in range(GOES)]
            base += [simple(s, f, setup, foes, flags, x) for x in seeds]
            if f["single"]:
                go, _s = whole.player(st, setup, LOOKS)
                rows += [(r["won"], r["deaths"]) for r in map(go, seeds)]
        boxes.append(summed(rows) if rows else None)
        plain.append(summed(base))
    return {"key": f["key"], "tag": tag(f), "split": f["split"], "level": f["level"], "single": f["single"],
            "boxes": boxes, "simple": plain, "seconds": round(time.time() - t0, 1)}


def summed(rows):
    n = len(rows)
    return {"won": round(sum(bool(w) for w, _d in rows) / n, 4), "faints": round(sum(d for _w, d in rows) / n, 4),
            "clean": round(sum(bool(w) and not d for w, d in rows) / n, 4), "fights": n}


def tag(f):
    """What a reading rests on besides the engine: the teams, the level, and
    the Pokemon the boxes send."""
    ox = data.oxide_trainers()
    what = [[ox[i]["party"] for i in f["ids"] + f["partners"]], f["level"],
            [[(r["constant"], r["ability"], r["moves"]) for r in BOXES[run, f["at"], f["level"]]] for run in runs()]]
    return hashlib.sha1(json.dumps(what, sort_keys=True).encode()).hexdigest()[:12]


# ---- all of them ----------------------------------------------------------------------------------------------------

def readings(path=None):
    """{key: its last reading}."""
    path, out = path or os.path.join(OUT, "lines.jsonl"), {}
    if os.path.exists(path):
        with open(path) as fh:
            for x in map(json.loads, fh):
                out[x["key"]] = x
    return out


def read_all(only=None, procs=None, log=print):
    procs, t0 = procs or os.cpu_count(), time.time()
    if not plengine.start():
        raise SystemExit("this machine has no C compiler, and the fights in Python would take days")
    os.makedirs(OUT, exist_ok=True)
    fs.move("Tackle")
    calc.blob()                     # what every worker would work out again
    todo = [f for f in fights() if not only or f["key"] in only]
    with plplan.fork_pool(procs, 4) as p:
        power = dict(p.imap(strength, [(run, split) for split in pool.SPLITS if any(f["split"] == split for f in todo)
                                       for run in runs()]))
    for run, at, lvl in sorted({(run, f["at"], f["level"]) for f in todo for run in runs()}):
        BOXES[run, at, lvl] = stronger(run, at, lvl, power[run, whole.fights()[at]["split"]])
    log(f"{len(BOXES)} boxes in {time.time() - t0:.0f} s", flush=True)
    have = readings()
    todo = [f for f in todo if have.get(f["key"], {}).get("tag") != tag(f)]
    with open(os.path.join(OUT, "lines.jsonl"), "a") as fh, plplan.fork_pool(procs, 4) as p:
        for n, x in enumerate(p.imap(read, todo), 1):
            fh.write(json.dumps(x, separators=(",", ":")) + "\n")
            fh.flush()
            got = mean(x["boxes"] if x["single"] else x["simple"])
            log(f"{n}/{len(todo)} {x['key']} {x['split']} {'' if x['single'] else 'double, simple player '}won {got['won']:.2f} "
                f"faints {got['faints']:.2f}, {x['seconds']} s, {time.time() - t0:.0f} s in all", flush=True)


def mean(boxes):
    return {k: sum(b[k] for b in boxes) / len(boxes) for k in ("won", "faints", "clean")}


# ---- the store --------------------------------------------------------------------------------------------------------

def rising(x, y):
    """The steps of the line that only rises and lies closest to these points
    (isotonic regression): (xs, ys) for np.interp."""
    blocks = []
    for at, v in sorted(zip(x, y)):
        blocks.append([v, 1, at])
        while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
            v2, n2, a2 = blocks.pop()
            v1, n1, a1 = blocks.pop()
            blocks.append([(v1 * n1 + v2 * n2) / (n1 + n2), n1 + n2, (a1 * n1 + a2 * n2) / (n1 + n2)])
    return [b[2] for b in blocks], [b[0] for b in blocks]


def scale(singles):
    """{number: what the simple player's is worth on the search's scale}, from
    the singles both have played."""
    return {k: rising([mean(x["simple"])[k] for x in singles], [mean(x["boxes"])[k] for x in singles])
            for k in ("won", "faints", "clean")}


def store(path=pldifficulty.RATINGS):
    """ratings.json from the readings kept, one line a fight."""
    have, ox = readings(), data.oxide_trainers()
    missing = [f["key"] for f in fights() if f["key"] not in have]
    if missing:
        raise SystemExit(f"{len(missing)} fights have no reading yet, such as {missing[:5]}")
    to = scale([x for x in have.values() if x["single"]])
    rows = []
    for f in fights():
        x = have[f["key"]]
        got = mean(x["boxes"]) if f["single"] else {k: float(np.interp(v, *to[k])) for k, v in mean(x["simple"]).items()}
        row = {k: round(v, 3) for k, v in got.items()}
        row.update(fights=sum(b["fights"] for b in x["simple"]), estimate=not f["single"],
                   marks=[pldifficulty.mark(tab.load(data.ROOT, ox[i]["stem"])) for i in f["ids"]])
        rows.append(f"  {json.dumps(f['key'])}: {json.dumps(row)}")
    about = ("What each fight costs a good player who walks in without looking it up, on the scorer's three boxes "
             "(plrate.py). Written by plrate --store, never by hand.")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(f'{{\n "about": {json.dumps(about)},\n "date": "{datetime.date.today()}",\n "fights": {{\n'
                 + ",\n".join(rows) + "\n }\n}\n")
    return len(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--read", action="store_true", help="read every fight whose reading is missing or out of date")
    ap.add_argument("--store", action="store_true", help="write the readings to ratings.json")
    ap.add_argument("--only", type=lambda s: s.split(","), help="these fights alone, by key")
    ap.add_argument("--procs", type=int)
    ap.add_argument("--list", action="store_true", help="print the fights in order")
    args = ap.parse_args(argv)
    if args.list:
        for f in fights():
            print(f["split"], f["at"], f["level"], f["key"], "" if f["single"] else "double")
    if args.read:
        read_all(args.only, args.procs)
    if args.store:
        print(f"{store()} fights written")


if __name__ == "__main__":
    sys.exit(main())
