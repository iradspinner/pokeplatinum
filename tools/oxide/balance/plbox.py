"""Two sealed predictions from Ian's box as it stood before a fight, and what
he used set beside them (Ian, 2026-12-26).

The OxiDex keeps the running game's save data as each trainer battle opens
(encounters/fightcopies.py). From such a copy this works out the line the
scorer would bring, and holds the line a thread expects from Ian, before
anyone looks at what he brought. All three open together, a split at a time,
once he has beaten the split (his choice, the same day).

    B="python3 -m tools.oxide.balance.plbox"        # FOLDER is .../save-copies/<ids>/fights
    $B list FOLDER                  the copies, and which are sealed or open
    $B best FOLDER 12               the scorer's six, moves, items and lead, some minutes; prints nothing of it
    $B brief FOLDER 12              the box and the enemy, for whoever guesses Ian's line
    $B guess FOLDER 12 --six "Staravia, Luxio, ..." --lead Luxio --why "..."
    $B open FOLDER 12               what he brought beside both, once both are sealed

What makes it blind. The copy's save data still says who was in the party and
what each held, so the box is read as one pile: party and boxes together in
the order of the Pokedex, every held item back in the bag, every Pokemon at
the level it fights at. A TM taught since the copy before this one was taught
for this fight as likely as not, so it goes back in the bag too, and the
Pokemon gets the moves it had. `brief` and `best` never read results.jsonl
for this fight, and `guess` is refused once the fight is open.

The box is his real one: each Pokemon's own nature, IVs, ability and moves,
with the moves and evolutions it reaches by the fight's level, and the stones
and TMs still in his bag. The scorer hands out type boosters, Leftovers and
Sitrus Berries alone, so where he has better items his own line may beat the
best one. A double battle has no best line, since the search plays singles.
"""
import argparse
import collections
import datetime
import json
import os
import sys

from . import plthreads  # noqa: F401  (one numpy thread per process, before anything loads numpy)
from . import data, fightsim as fs, pboxes, plgoal3 as goal, plscore, plteam, plwhole, pool
from ..encounters import battlelog, calc_trainers, fightcopies, pokedex, savefile

SEALED = "sealed"
ABILITY_CAPSULE = goal.CAPSULE


# ---- the copy, as one pile --------------------------------------------------------------------------------

def _tms():
    """{move name: its TM's or HM's item}."""
    names = plteam.move_names()
    return {names[mv]: "ITEM_" + m for m, mv in pokedex.machines(data.ROOT).items() if mv in names}


def _pile(raw, dead):
    """(the living Pokemon, the bag with every held item in it) of a save."""
    save, bag = savefile.parse(raw, "the copy"), collections.Counter(savefile.bag(raw) or {})
    mons = [m for m in save["party"] + save["boxes"] if not m["is_egg"] and m["personality"] not in dead]
    held = {calc_trainers._item_name(it): it for it in savefile._tables()["items"] if it}
    for m in mons:
        if m["item"]:
            it = next((c for c in savefile._tables()["items"] if savefile._tables()["tidy"](c, "ITEM_") == m["item"]), None)
            bag[it or held.get(m["item"])] += 1
    order = lambda m: (m["species_id"], m["personality"])
    return sorted(mons, key=order), bag


def pile(folder, row):
    """What he had before this fight: {"mons", "bag", "given_back"}, with the
    TMs taught since the copy before it back in the bag."""
    mons, bag = _pile(fightcopies.read(folder, row), set(row["dead"]))
    back, earlier = [], [r for r in fightcopies.rows(folder) if r["n"] < row["n"]]
    if earlier:
        was, had = _pile(fightcopies.read(folder, earlier[-1]), set())
        was, tms = {m["personality"]: m for m in was}, _tms()
        for m in mons:
            old = was.get(m["personality"])
            new = [x for x in m["moves"] if old and x not in old["moves"]]
            taught = [x for x in new if x in tms and had.get(tms[x], 0) > bag.get(tms[x], 0)]
            if taught:
                # The slots he taught over get their old moves back.
                keep = [x for x in m["moves"] if x not in taught]
                m["moves"] = keep + [x for x in old["moves"] if x not in keep][:4 - len(keep)]
                for x in taught:
                    bag[tms[x]] += 1
                    back.append([m["name"], x])
    return {"mons": mons, "bag": bag, "given_back": back}


# ---- the fight --------------------------------------------------------------------------------------------

def fight_of(row):
    """(the fight as plwhole lists it, its key, the team's place in it, the
    trainer): the very team he met, by the battle's own trainers."""
    ox = data.oxide_trainers()
    met = {i for i, t in ox.items() if t["constant"] in row["trainers"]}
    f = next((f for f in plwhole.fights() if met & set(f["row"]["ids"])), None)
    if f is None:
        raise SystemExit(f"{row['label']} is not a fight the reports cover")
    ts = goal.trainers_of(f["row"])
    v = next((i for i, t in enumerate(ts) if t["constant"] in row["trainers"]), 0)
    key = f["row"]["story"] or f"tr:{ts[v]['tr_id']}"
    return f, key, v if f["row"]["story"] else 0, ts[v]


def members(mons, bag, f, lvl):
    """Every way each Pokemon can stand at this fight, as the scorer's own
    records (plgoal3.box), from the Pokemon as it is."""
    split = f["split"]
    items = {it: 1 for it in goal.items_at(split) if bag.get(it)}
    reached = sorted(goal.places(f["row"]))
    out = []
    for m in mons:
        sp, now = m["species"], min(m["level"], lvl)
        sex = fs.gender_from_byte(fs.gender_ratio(sp), m["personality"] & 0xFF)
        coin = 0 if (m["personality"] >> 16) % 10 < 5 else 1
        way_of = lambda take: [list(p) for p in plteam.chain(sp, now, lvl, {}, places=reached, gender=sex, coin=coin,
                                                             items=items, take=take)]
        for take, way in goal.takes(way_of, items, sex, {}):
            final, moves = plteam.move_pool(sp, now, lvl, {}, places=reached, gender=sex, coin=coin, items=items,
                                            take=take, known=m["moves"])
            learned = {mv: it for mv, it in goal.taught(way, split).items() if it is None or bag.get(it)}
            tm = {mv: it for mv, it in learned.items() if it and mv not in moves}
            moves += [mv for mv in learned if mv not in moves]
            name = plteam.species_name(final)
            two = [x for x in ((fs.calc.blob()["poks"].get(name) or {}).get("abilities") or {}).values()]
            ability = m["ability"] if len(way) == 1 or m["ability"] in two else _same_slot(sp, name, m["ability"])
            ivs, evs = m.get("stat_ivs") or m["ivs"], m["evs"]
            rec = plteam.record(final, lvl, m.get("stat_nature") or m["nature"], ability, 0,
                                [mv for mv in moves if plwhole.usable(mv)], label=name, gender=sex, caught=sp,
                                area=str(m["personality"]), catch=str(m["personality"]), hold={}, held=False, path=way,
                                by_machine=tm, spends=[], evolved_with=plteam.path_items(way, items, sex))
            rec["ivs"], rec["evs"] = dict(zip(pboxes.IV_ORDER, ivs)), dict(zip(pboxes.IV_ORDER, evs))
            out.append(rec)
    return out


def _same_slot(sp, name, ability):
    """The ability an evolution has from the slot its earlier stage had."""
    before = (fs.calc.blob()["poks"].get(plteam.species_name(sp)) or {}).get("abilities") or {}
    after = (fs.calc.blob()["poks"].get(name) or {}).get("abilities") or {}
    slot = next((s for s, a in before.items() if a == ability), "0")
    return after.get(slot) or after.get("0")


def stock(bag):
    """The held items the scorer hands out, as plgoal3.run_items has them,
    from what is in the bag."""
    from ..encounters import helditems
    have = collections.Counter()
    for it, n in bag.items():
        name = calc_trainers._item_name(it)
        if name:
            have[name] += n
    boosters = {t: next(i for i in its if have[i]) for t, its in fs.TYPE_BOOSTERS.items() if any(have[i] for i in its)}
    return {"boosters": boosters, "copies": {i: have[i] for its in fs.TYPE_BOOSTERS.values() for i in its if have[i]},
            **{i: have[i] for i in ("Leftovers", "Sitrus Berry", "Macho Brace")}, "every": helditems.played(helditems.held(bag))}


def _state(row, bag, recs):
    """These Pokemon in this fight, with what is in the bag: goal.fight_state's four."""
    f, key, v, _trainer = fight_of(row)
    st, keys, boss_keys, flags = goal.fight_state(key, recs, stock(bag), v, f["slug"])
    st["copies"] = {it: bag.get(it) or 99 for r in recs for it in [*r["evolved_with"], *r["by_machine"].values()]}
    return st, keys, boss_keys, flags


def ready(folder, row, mons=None):
    """The fight against this box, ready for the search: a dict of its state
    and the names of what is in it. `mons` reads only these Pokemon."""
    f, _key, _v, trainer = fight_of(row)
    if not f["single"]:
        raise SystemExit(f"{f['name']} is a double battle: the search plays singles, so its line is judged by hand")
    lvl, had = goal.level(f["row"], trainer) if f["role"] in ("boss", "optional boss") else plwhole.level(
        plwhole.fights().index(f), trainer), pile(folder, row)
    recs = members(mons or had["mons"], had["bag"], f, lvl)
    st, keys, boss_keys, flags = _state(row, had["bag"], recs)
    return dict(f=f, trainer=trainer, level=lvl, had=had, recs=recs, st=st, keys=keys, foes=boss_keys, flags=flags)


# ---- the sealed files ---------------------------------------------------------------------------------------

def _row(folder, n):
    row = next((r for r in fightcopies.rows(folder) if r["n"] == n), None)
    if row is None:
        raise SystemExit(f"{folder} has no copy {n}")
    return row


def _path(folder, row, what):
    return os.path.join(folder, SEALED, f"{row['n']:04d}-{what}.json")


def _load(folder, row, what):
    try:
        with open(_path(folder, row, what), encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None


def _seal(folder, row, what, out):
    if _load(folder, row, "open"):
        raise SystemExit(f"copy {row['n']} is open already: what he brought is known, so nothing more can be predicted")
    os.makedirs(os.path.join(folder, SEALED), exist_ok=True)
    out = dict(out, n=row["n"], fight=row["label"], sealed=datetime.datetime.now().isoformat(timespec="seconds"))
    with open(_path(folder, row, what), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    return out


def _searched(s, procs, **how):
    from . import plfastpick
    got = plfastpick.search(s["st"], s["keys"], s["foes"], s["flags"], procs=procs, log=lambda *_a: None, **how)
    return {k: got[k] for k in ("winner", "lead", "moves", "items", "real", "unlucky", "minutes")}


def best(folder, n, procs=None):
    """The scorer's line for this box, sealed."""
    row = _row(folder, n)
    s = ready(folder, row)
    recs = goal.with_spares(s["st"], s["keys"], s["foes"], s["recs"])
    if len(recs) > len(s["recs"]):
        s["st"], s["keys"], s["foes"], s["flags"] = _state(row, s["had"]["bag"], recs)
    keys = s["keys"]
    again = lambda wants: _state(row, s["had"]["bag"], [dict(recs[keys.index(k)], holds=it) for k, it in wants])
    return _seal(folder, row, "best", dict(_searched(s, procs, again=again), level=s["level"], box=len(s["had"]["mons"])))


def brief(folder, n):
    """The enemy and the box for whoever guesses: what each Pokemon could
    know, who it beats on paper, and what he brought to earlier fights."""
    row = _row(folder, n)
    s = ready(folder, row)
    st, foes = s["st"], [s["st"]["pokemon"][k] for k in s["foes"]]
    pools = {k: list(st["moves"][k]) for k in s["keys"]}
    _top, _scores, M, moves = plteam.screen(st, s["keys"], s["foes"])
    fav, seen = plwhole.favourites(), collections.Counter()
    fought = {r["n"]: r["battle"] for r in fightcopies.rows(folder, fightcopies.RESULTS) if r["n"] and r["n"] < n}
    for b in fought.values():
        seen.update(p["now"]["personality"] for p in b["player"] if p["now"])
    return {"fight": row["label"], "level": s["level"], "earlier_fights": len(fought), "given_back": s["had"]["given_back"],
            "enemy": [{"is": m["species"], "level": m["level"], "ability": m.get("ability"), "item": m.get("item"),
                       "moves": st["moves"].get(k) or m.get("moves")} for k, m in zip(s["foes"], foes)],
            "held_items": sorted(filter(None, (calc_trainers._item_name(it) for it in s["had"]["bag"]))),
            "box": [{"is": r["label"], "ability": r["ability"], "nature": r["nature"], "with": r["evolved_with"],
                     "best_moves": moves[k], "could_know": pools[k],
                     "beats": [m["species"] for m, x in zip(foes, row_[:len(foes)]) if x > 0],
                     "favourite": plwhole.plrun.line(r["caught"]) in fav, "brought_before": seen[int(r["catch"])]}
                    for k, r, row_ in zip(s["keys"], s["recs"], M)]}


def guess(folder, n, six, lead=None, why=""):
    """The line a thread expects from him, sealed."""
    row = _row(folder, n)
    f, _key, _v, trainer = fight_of(row)
    had = pile(folder, row)
    lvl = goal.level(f["row"], trainer) if f["single"] else trainer["party"][-1]["level"]
    names = {x for m in members(had["mons"], had["bag"], f, lvl) for x in (m["label"], plteam.species_name(m["caught"]))}
    wrong = [x for x in [*six, *([lead] if lead else [])] if x not in names]
    if wrong or not 1 <= len(six) <= 6 or lead and lead not in six:
        raise SystemExit(f"not a six from this box: {', '.join(wrong) or six}")
    return _seal(folder, row, "guess", {"six": list(six), "lead": lead, "why": why})


def opened(folder, n, procs=None, read=True):
    """What he brought, beside both predictions. With `read`, his own six,
    with the moves it had, is played by the scorer's player as well, so the
    two lines' costs are on one scale."""
    row = _row(folder, n)
    said, thought = _load(folder, row, "best"), _load(folder, row, "guess")
    if thought is None or said is None and fight_of(row)[0]["single"]:
        raise SystemExit(f"copy {n} needs its {'guess' if thought is None else 'best line'} sealed first")
    raw = fightcopies.read(folder, row)
    party = [m for m in savefile.parse(raw, "the copy")["party"] if not m["is_egg"]]
    over = next((r["battle"] for r in fightcopies.rows(folder, fightcopies.RESULTS) if r["n"] == n), None)
    lines = {m["personality"]: plwhole.plrun.line(m["species"]) for m in party}
    constants = {v: k for k, v in _species_names().items()}
    same = lambda names: sum((collections.Counter(plwhole.plrun.line(constants[x]) for x in names)
                              & collections.Counter(lines.values())).values())
    out = {"brought": [{"is": m["name"], "level": m["level"], "item": m["item"], "moves": m["moves"]} for m in party],
           "result": over and over["result"], "turns": over and over["turns"],
           "fell": over and [p["species"] for p in over["player"] if p["ko_by"]["how"]],
           "same_as_best": said and same(said["winner"]), "same_as_guess": same(thought["six"]), "best": said, "guess": thought}
    if read and said:
        s = ready(folder, row, [dict(m, level=max(m["level"], 1)) for m in party])
        for k, r in zip(s["keys"], s["recs"]):          # the four moves he had, and no other
            own = next(m["moves"] for m in party if str(m["personality"]) == r["catch"])
            s["st"]["moves"][k] = [x for x in s["st"]["moves"][k] if x in own] or s["st"]["moves"][k][:4]
        keys = list({r["catch"]: k for k, r in reversed(list(zip(s["keys"], s["recs"])))}.values())
        out["his_line_read"] = _searched(s, procs, sixes=[keys], rounds=0, keep=1)
    os.makedirs(os.path.join(folder, SEALED), exist_ok=True)
    with open(_path(folder, row, "open"), "w", encoding="utf-8") as fh:
        json.dump(dict(out, n=n, fight=row["label"]), fh, indent=1, ensure_ascii=False)
    return out


def _species_names():
    return {c: plteam.species_name(c) for c in battlelog._names()["species"] if c.startswith("SPECIES_")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=("list", "best", "brief", "guess", "open"))
    ap.add_argument("folder")
    ap.add_argument("n", type=int, nargs="*")
    ap.add_argument("--six", type=lambda s: [x.strip() for x in s.split(",") if x.strip()])
    ap.add_argument("--lead")
    ap.add_argument("--why", default="")
    ap.add_argument("--procs", type=int)
    a = ap.parse_args(argv)
    if a.what == "list":
        for r in fightcopies.rows(a.folder):
            state = "open" if _load(a.folder, r, "open") else " and ".join(
                x for x in ("best", "guess") if _load(a.folder, r, x)) or "no prediction"
            print(f"{r['n']:4d} {r['at']} {r['split'] or '':9s} {r['kind']:8s} {r['label']}: {state}")
    for n in a.n:
        if a.what == "best":
            print(f"copy {n}: the best line is sealed ({best(a.folder, n, a.procs)['minutes']} minutes)")
        elif a.what == "guess":
            guess(a.folder, n, a.six or [], a.lead, a.why)
            print(f"copy {n}: the guess is sealed")
        else:
            print(json.dumps(brief(a.folder, n) if a.what == "brief" else opened(a.folder, n, a.procs), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
