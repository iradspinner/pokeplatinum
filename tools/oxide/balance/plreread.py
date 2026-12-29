"""The whole game's bosses again after a change, by the sixes and the players
an earlier fast reading left.

    PYTHONPATH=. python3 -m tools.oxide.balance.plreread --was RUN --run NAME
        [--only slugs] [--boxes 1,2,3] [--procs 24]
        [--practise reached|never|always] [--python]

A boss's reading (plgoal3) leaves each boss's six with its
moves, items and lead, and the player trained on it. This builds each box as
the game stands now, finds that six in it, and has the same player play the
same dice. Where every fight comes out as it did, the change did not reach
the boss, and that is its number. Where one differs, the six is practised
again on the fight as it is now, as a reading does it, and the best of the new
player, the earlier one and the shared one reads it: a player trained on the old fight would make any change
look harder than it is. --practise never leaves that out; always practises every
boss, reached or not, which with no change made is how far practice alone
moves a number.

It does not look for a better six. A six that lost a member or a move, or
whose number moved a lot, is worth a new pick (plgoal3), and the table
says so. The results are kept like any run's, so the next change can be set
against this one.
"""
import argparse
import collections
import contextlib
import functools
import json
import math
import os
import sys
import time

from . import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
from . import fightsim as fs, plengine, plfast, plfastpick as pick, plgoal3 as goal, plplan
import numpy as np

AGAIN = "fast again"         # a result's "how"


def six_now(records, chosen, setup, stock):
    """(records of the same six in the box as it is now, the uses they come
    from, its Setup among them, what it lost): each member by its catch and
    what was done with it, an Ability Capsule among it (until 2026-12-28 a run
    could spend more than it had, and the member now comes with its own
    ability; a tutor's move goes to the first of two who had it). A member that is gone leaves the six short, a move it can no
    longer know leaves it with the rest, and an item the run no longer has
    leaves it with none."""
    recs, used, moves, held, lost, lead, spent = [], [], [], [], [], 0, collections.Counter()
    for i, (u, four, item) in enumerate(zip(chosen, setup.moves, setup.held)):
        who = u["label"].replace(" (spare TMs)", "")
        same = [r for r in records if r["area"] == u["area"] and r["caught"] == u["caught"]
                and (r.get("hold") or {}) == u["hold"] and (r.get("take") or {}) == u["take"]]
        r = next((r for r in same if bool(r.get("swapped")) == bool(u.get("swapped")) and not goal.gone(r, (), spent)), None)
        if r is None:
            lost.append(who + ("'s Capsule" if same else ""))
            if not same:
                continue
            r = next((r for r in same if not goal.gone(r, (), spent)), same[0])
        kept = [m for m in four if m in r["moves"] and not goal.gone(r, [m], spent)]
        lost += [f"{who}'s {m}" for m in four if m not in kept]
        if not kept:
            continue
        if i == setup.lead:
            lead = len(recs)
        recs.append(dict(r, moves=kept))
        spent += goal.once(r, kept)
        used.append(u)
        moves.append(tuple(kept))
        held.append(item)
    has = pick.in_stock(stock, recs)
    lost += [f"{u['label'].replace(' (spare TMs)', '')}'s {it}" for u, it in zip(used, held) if it and not has.get(it)]
    held = [it if has.get(it) else None for it in held]
    # An item only damage rows can count goes in with its holder (fightsim.player_row_item).
    recs = [dict(r, holds=it) for r, it in zip(recs, held)]
    return recs, used, pick.Setup(tuple(f"p{i}" for i in range(len(recs))), tuple(moves), tuple(held), lead), lost


@functools.lru_cache(maxsize=8)
def fight(was, slug, seed):
    """One boss on one box as they are now, with the six the earlier run left
    there: {the earlier result, the fight's state, the player, what was
    lost}. Each worker keeps the last few it built."""
    at = goal.box_dir(was, slug, seed)
    with open(os.path.join(at, "result.json"), encoding="utf-8") as fh:
        old = json.load(fh)
    player = pick.load_player(os.path.join(at, "player.npz"))
    s = goal.setup(was if old["history_from"] else "none", slug, seed, spares=False)
    if s["hist_from"] != old["history_from"]:
        raise ValueError(f"{was} no longer has every earlier fight its box was built from")
    recs, used, setup, lost = six_now(s["built"]["records"], old["chosen"], player["setup"],
                                      goal.with_copies(s["stock"], s["f"]["split"]))
    if not recs:
        raise ValueError("none of its six is in the box any more")
    st, _keys, boss_keys, flags = goal.fight_state(s["key"], recs, s["stock"], s["v"], slug, s["f"]["split"])
    plengine.prepare(st)
    if pick.too_many(st, setup):
        lost.append("a TM or stone the run has too few of")
    foes = [f"{st['pokemon'][k]['species']} {st['pokemon'][k]['level']}" for k in boss_keys]
    fits = len(recs) == len(old["chosen"]) and len(foes) == len(old["foes"])
    shared = {"setup": setup, "weights": [], "hints": {}}
    keep = ("fight", "slug", "kind", "split", "seed", "history_from")
    return {"st": st, "boss_keys": boss_keys, "flags": flags, "lost": lost, "shared": shared,
            "player": dict(player, setup=setup) if fits else shared, "then": old.get("each"),
            "about": {**{k: old[k] for k in keep}, "level": s["lvl"], "chosen": used, "was": was, "how": AGAIN,
                      "starter": s["whole"][0].species, "trainer": s["trainer"]["constant"],
                      "winner": [pick.plteam.member_name(st["pokemon"][k]) for k in setup.team],
                      "box": [f"{r['label']} ({r['area']})" for r in s["built"]["records"]],
                      "foes": foes, "lost": lost, "setup": setup._asdict(),
                      "before": {k: old.get(k) for k in ("real", "unlucky", "each", "foes")}}}


# ---- the jobs ------------------------------------------------------------------------------------------------

def play(x, player, dice, luck="real"):
    return pick.by_fight(pick.read_again(x["st"], x["boss_keys"], x["flags"], player, dice, luck))


def readings():
    """[(kind of luck, its dice)] of a whole reading, in the lots a reading
    plays them in."""
    return [("real", d) for d in pick.batches(pick.REAL, pick.REAL_DICE)] + [
            ("unlucky", d) for d in pick.batches(pick.UNLUCKY, pick.UNLUCKY_DICE)]


def _same_player(at):
    """The earlier player on the fight as it is now: (at, {luck: fights},
    whether any differs, its player, what to write beside them), or (at,
    what stopped it)."""
    try:
        x = fight(*at)
        now = {"real": [], "unlucky": []}
        for luck, dice in readings():
            now[luck] += play(x, x["player"], dice, luck)
        reached = x["then"] is None or any([tuple(r) for r in x["then"][k]] != now[k] for k in now)
        return at, now, reached, x["player"], x["about"]
    except Exception as e:                           # one box must not stop the game's
        return at, f"{type(e).__name__}: {e}"


def _practise(args):
    """One practice run on the fight as it is now."""
    at, seed = args
    x = fight(*at)
    return pick.practised(x["st"], x["boss_keys"], x["flags"], x["shared"]["setup"], seed, 4 * pick.BATCH, {})


def _read(args):
    """The fights of a player, or of the box's "player" (the earlier one) or
    "shared"."""
    at, player, luck, dice = args
    x = fight(*at)
    return play(x, x[player] if isinstance(player, str) else player, dice, luck)


def _best(at, runs, rows):
    """The one that plays best of a fight's new player, the earlier and the
    shared, by their rows of proof."""
    worth = [float(np.mean([r[2] for r in got])) for got in rows]
    i = max(range(len(worth)), key=lambda i: worth[i])
    x = fight(*at)
    return dict([runs, x["player"], x["shared"]][i], worth=worth[i])


def again(todo, procs, practise="reached", log=print):
    """[a result] for each (run, slug, seed), and a failure for each that
    could not be read."""
    with contextlib.suppress(Exception):             # here first, so the workers find the game's data read
        fight(*todo[0])
    out, t0 = {}, time.time()
    with plplan.fork_pool(procs, room=plplan.ROOM) as pool:
        for at, *got in pool.imap(_same_player, todo):
            out[at] = got
        good = [at for at in todo if len(out[at]) > 1]
        stale = [at for at in good if practise == "always" or (practise == "reached" and out[at][1])]
        log(f"the same players on the same dice: {len(good)} read, {sum(out[at][1] for at in good)} reached by the "
            f"change, {len(todo) - len(good)} failed; {time.time() - t0:.0f} s", flush=True)
        if stale:
            n = pick.PRACTICES
            got = pool.map(_practise, [(at, i) for at in stale for i in range(n)], chunksize=1)
            fresh = {at: pick.joined(got[i * n:(i + 1) * n]) for i, at in enumerate(stale)}
            jobs = [(at, p, "real", d) for at in stale for p in (fresh[at], "player", "shared") for d in pick.proof_dice()]
            proof = collections.defaultdict(lambda: ([], [], []))
            for i, rows in enumerate(pool.imap(_read, jobs, chunksize=1)):
                proof[jobs[i][0]][i // len(pick.proof_dice()) % 3].extend(rows)
            best = {at: _best(at, fresh[at], proof[at]) for at in stale}
            jobs = [(at, best[at], luck, dice) for at in stale for luck, dice in readings()]
            for at in stale:
                out[at][0], out[at][2] = {"real": [], "unlucky": []}, best[at]
            for (at, _p, luck, _d), rows in zip(jobs, pool.imap(_read, jobs, chunksize=1)):
                out[at][0][luck] += rows
            log(f"{len(stale)} practised again; {time.time() - t0:.0f} s", flush=True)
    rows = []
    for at in todo:
        if len(out[at]) == 1:
            rows.append({"slug": at[1], "seed": at[2], "failed": out[at][0]})
            continue
        now, reached, player, about = out[at]
        rows.append(dict(about, reached=reached, practised=at in stale, each=now, player=player,
                         **{k: numbers(v) for k, v in now.items()}))
    return rows


def numbers(rows):
    return pick.numbers([{"won": w, "deaths": d} for w, d, _worth in rows])


def save(run, row):
    """A result as a run keeps it, so that the next change can be set against
    this one."""
    here = goal.box_dir(run, row["slug"], row["seed"])
    os.makedirs(here, exist_ok=True)
    pick.save_player(os.path.join(here, "player.npz"), row["player"])
    path = os.path.join(here, "result.json")
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(dict({k: v for k, v in row.items() if k != "player"}, run=run), fh, indent=1)
    os.replace(path + ".part", path)


# ---- the report ----------------------------------------------------------------------------------------------

def moved(r):
    """(how much more a fight is worth now, its standard error), both kinds
    of dice together; fight by fight where both readings kept theirs."""
    now, then = [x[2] for k in ("real", "unlucky") for x in r["each"][k]], r["before"].get("each")
    if then:
        d = np.array(now) - np.array([x[2] for k in ("real", "unlucky") for x in then[k]])
        return float(d.mean()), float(d.std(ddof=1) / math.sqrt(len(d)))
    worth = lambda x: x["won"] - plfast.FAINT * x["faints"]
    d = worth(r["real"]) - worth(r["before"]["real"])
    return d, math.sqrt(2) * float(np.std(now, ddof=1)) / math.sqrt(len(now))


def table(rows):
    """The bosses in play order, before and after."""
    out = ["| Boss | Box | Won before | Won now | Faints before | Faints now | |", "|---|---|---|---|---|---|---|"]
    order = {s: i for i, s in enumerate(goal.play_order())}
    for r in sorted(rows, key=lambda r: (order.get(r["slug"], 0), r["seed"])):
        if "failed" in r:
            out.append(f"| {r['slug']} | {r['seed']} | | | | | FAILED: {r['failed'][:120]} |")
            continue
        was, now, note = r["before"]["real"], r["real"], []
        if not r["reached"]:
            note.append("untouched")
        else:
            d, error = moved(r)
            note.append(("easier" if d > 0 else "harder") if abs(d) > 2 * error else "no more than chance")
        if r["lost"]:
            note.append("pick again, it lost " + ", ".join(r["lost"]))
        out.append(f"| {r['fight']} | {r['seed']} | {was['won']:.0%} | {now['won']:.0%} | {was['faints']:.2f} | "
                   f"{now['faints']:.2f} | {'; '.join(note)} |")
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--was", required=True, help="the fast run to set this one against")
    p.add_argument("--run", required=True, help="this run's name")
    p.add_argument("--only", help="slugs, comma-separated")
    p.add_argument("--boxes", default=",".join(map(str, goal.SEEDS)), help="box seeds, comma-separated")
    p.add_argument("--procs", type=int, default=24)
    p.add_argument("--practise", choices=("reached", "never", "always"), default="reached",
                   help="which bosses' sixes to practise again (default: those the change reached)")
    p.add_argument("--python", action="store_true", help="play in Python: for when the C cannot be written")
    a = p.parse_args(argv)
    t0, only, seeds = time.time(), set(a.only.split(",")) if a.only else None, [int(s) for s in a.boxes.split(",")]
    todo = [(a.was, slug, seed) for slug in goal.play_order() for seed in seeds if (only is None or slug in only)
            and os.path.exists(os.path.join(goal.box_dir(a.was, slug, seed), "player.npz"))]
    if not todo:
        raise SystemExit(f"{a.was} has no fast reading of these")
    if not a.python and plengine.start():
        plengine.prepare({"moves": {}})
    print(f"{len(todo)} readings of {a.was} again, in {'C' if plfast.ENGINE else 'Python'}", flush=True)
    rows = again(todo, a.procs, a.practise)
    for r in rows:
        if "failed" not in r:
            save(a.run, r)
    text = table(rows)
    os.makedirs(os.path.join(goal.OUT, a.run), exist_ok=True)
    with open(os.path.join(goal.OUT, a.run, "table.md"), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    print(text)
    print(f"{(time.time() - t0) / 60:.1f} minutes")
    return 1 if any("failed" in r for r in rows) else 0


if __name__ == "__main__":
    sys.setrecursionlimit(20000)
    sys.exit(main())
