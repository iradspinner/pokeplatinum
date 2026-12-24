"""The planning count beside each boss (Ian, 2026-12-23): for each of a
trainer's Pokemon, the share of a box that can switch into its
best hit and still beat it one on one, healing allowed
(plteam.planning_count). A low share marks the enemy a player has to plan
the fight around; a win rate cannot say which one that is.

It plays no fight. Each boss is counted on goal 3's boxes, which the scorer
rolls for itself, a minute or so a box, and the shares are averaged into
planning.json beside this file. It never reads a save, and nothing a player
opens shows it: Ian wants it for rating bosses, not as a hint about the run
he is playing (2026-12-24). An entry keeps a fingerprint of the team it
counted, so --rank marks it stale once the trainer's file changes.

    PYTHONPATH=. python3 -m tools.oxide.balance.plplanning               # every boss, boxes 1 to 3
    PYTHONPATH=. python3 -m tools.oxide.balance.plplanning --only byron
    PYTHONPATH=. python3 -m tools.oxide.balance.plplanning --rank        # the counted bosses, hardest first
"""
import argparse
import datetime
import hashlib
import json
import os

from . import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
from . import data

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "planning.json")


def load(path=PATH):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["trainers"]


def fingerprint(party):
    """A trainer file's team as the count reads it: each member's species,
    level, moves, item, ability and nature."""
    seen = [[m.get(f) for f in ("species", "level", "moves", "item", "ability", "nature")] for m in party]
    return hashlib.sha1(json.dumps(seen, sort_keys=True).encode()).hexdigest()[:12]


def party_of(trainer):
    path = os.path.join(data.ROOT, "res", "trainers", "data", trainer[len("TRAINER_"):].lower() + ".json")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["party"]


def count(slug, seed):
    """(the trainer this box meets, [(species, share)] in the team's order)."""
    from . import plgoal3, plteam
    s = plgoal3.setup("none", slug, seed)
    st, keys, boss_keys, _flags = plgoal3.fight_state(s["key"], s["built"]["records"], s["stock"], s["v"], slug,
                                                      s["f"]["split"])
    got = plteam.planning_count(st, keys, boss_keys)
    return s["trainer"]["constant"], [(st["pokemon"][e]["species"], got[e]) for e in boss_keys]


def _job(job):
    slug, seed = job
    try:
        return slug, seed, count(slug, seed)
    except SystemExit as exc:            # a double battle, which goal 3 leaves out
        return slug, seed, str(exc)


def put(counts, path=PATH):
    """Averages {trainer: [(seed, [(species, share)])]} into the store."""
    trainers, today = load(path), datetime.date.today().isoformat()
    for trainer, rows in counts.items():
        rows = sorted(rows, key=lambda r: r[0])
        trainers[trainer] = {
            "enemies": [[sp, round(sum(got[i][1] for _s, got in rows) / len(rows), 3)]
                        for i, (sp, _share) in enumerate(rows[0][1])],
            "boxes": [seed for seed, _got in rows], "team": fingerprint(party_of(trainer)), "date": today}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"trainers": dict(sorted(trainers.items()))}, fh, indent=1)
        fh.write("\n")


def ranked(path=PATH):
    """[(the average share, the trainer, [(species, share), hardest first],
    whether the team has changed since)], the hardest boss to plan first."""
    out = []
    for trainer, e in load(path).items():
        enemies = sorted(e["enemies"], key=lambda x: x[1])
        out.append((sum(v for _sp, v in enemies) / len(enemies), trainer, enemies,
                    fingerprint(party_of(trainer)) != e["team"]))
    return sorted(out, key=lambda r: r[:2])


def main(argv=None):
    from . import plgoal3, plplan
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--only", help="slugs, comma-separated")
    p.add_argument("--boxes", default=",".join(map(str, plgoal3.SEEDS)))
    p.add_argument("--procs", type=int)
    p.add_argument("--path", default=PATH)
    p.add_argument("--rank", action="store_true", help="list the counted bosses, hardest to plan first, and stop")
    a = p.parse_args(argv)
    if a.rank:
        for share, trainer, enemies, stale in ranked(a.path):
            print(f"{share:4.0%}  {trainer[len('TRAINER_'):].lower():52}"
                  + ", ".join(f"{sp} {v:.0%}" for sp, v in enemies[:3]) + ("  (stale)" if stale else ""))
        return
    only = set(a.only.split(",")) if a.only else None
    slugs = [f["slug"] for f in plgoal3.fights() if (f["slug"] in only if only else f["kind"] != plgoal3.ACE)]
    todo = [(slug, int(seed)) for slug in slugs for seed in a.boxes.split(",")]
    with plplan.fork_pool(a.procs or min(len(todo), plplan.pool_size())) as pool_:
        for slug, seed, got in pool_.imap_unordered(_job, todo, chunksize=1):
            if isinstance(got, str):
                print(got, flush=True)
                continue
            # Written as each comes in, so a long run cut short keeps its work.
            trainer, shares = got
            _DONE.setdefault(trainer, []).append((seed, shares))
            put({trainer: _DONE[trainer]}, a.path)
            print(f"{slug} box {seed} ({trainer}): " + ", ".join(f"{sp} {v:.0%}" for sp, v in shares), flush=True)


_DONE = {}


if __name__ == "__main__":
    main()
