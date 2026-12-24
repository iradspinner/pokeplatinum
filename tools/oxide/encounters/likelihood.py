"""The Likelihood tab: which Pokemon a run ends up with, and which come
together (Ian, 2026-12-24).

    PYTHONPATH=. python3 -m tools.oxide.encounters.likelihood

prints the families from most to least likely, working the figures out first
if the tables changed since the last time (about a minute).

It plays the box simulator's rules (simulate.py: one catch per place, the
dupes clause over families, one repel before Gardenia's split) some hundreds of
thousands of times, in C (likelihood.c), for three players: one takes what
comes, one steers half the time, one steers at every place. Each run draws its
own tastes around values.json, so no one list of favourites decides the chart.
A fourth figure is how often a run planned around one family gets it.

Families are counted once caught, so deaths, the comeback spin, failed catches
and abilities that call a type are left out, as are the sources scripted.json
marks `simulate: false`.

The result is kept under build/oxide-likelihood, named by a digest of every file
it rests on, so an edited table is noticed and nothing is committed. The
server asks KEEPER, which works in the background and gives the last result
meanwhile.
"""
import array
import concurrent.futures
import glob
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import threading

from . import analysis
from . import dex
from . import locations
from . import model
from . import pokedex
from . import progression
from . import simulate

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "likelihood.c")
KEPT = os.path.join("build", "oxide-likelihood")

STEER = (0.0, 0.5, 1.0)     # the three players: the share of places they steer at
TASTE = 15.0                # the spread of a player's own tastes, in values.json's points
RUNS, HUNTS = 400000, 4000  # runs for each player, and for each family aimed at
MARKS = ("Gardenia", "Wake", "HQ", "League")  # when the pairs are read
SPLITS, OPTIONS = 12, 100   # as in likelihood.c
# A link is shown from three points up, and only where that is far more than
# chance over the 38,000 pairs could make.
LINK, SIGMAS, FEWEST = 0.03, 4.5, 2000
KINDS = {"land": 0, "choice": 2, "walk": 3}   # everything else is 1
WAYS = {"honey": "honey tree", "scripted": "gift, trade or event", "choice": "gift, trade or event",
        "legendary": "gift, trade or event"}


def digest(root):
    """Names the game data and the code a result rests on."""
    files = [os.path.join(HERE, n) for n in
             ("likelihood.py", "likelihood.c", "simulate.py", "analysis.py", "scripted.py", "evolve.py",
              "dex.py", "locations.py", "progression.py")]
    docs = os.path.join(root, "docs", "oxide")
    files += [os.path.join(docs, n) for n in ("pokemon-sources.csv", "species-pick-list.csv")]
    files += sorted(glob.glob(os.path.join(docs, "encounters", "*.json")))
    for place in ("field/encounters", "npc_trades", "pokemon/*"):
        files += sorted(glob.glob(os.path.join(root, "res", place, "*.json")))
    h = hashlib.sha256()
    for path in files:
        with open(path, "rb") as f:
            h.update(os.path.relpath(path, root).encode() + b"\0" + hashlib.sha256(f.read()).digest())
    return h.hexdigest()[:16]


def _walks(root, rank):
    """{place: options}: each map's grass at its three hours, kept apart even
    where two are alike, so every hour keeps its weight for the player who
    takes what comes."""
    entries = (model.load_sidecar() or {}).get("areas") or {}
    where = locations.location_of(root)
    out = {}
    for area in model.load_all():
        e = entries.get(area.name) or {}
        name, split = where.get(area.name), e.get("split")
        if not name or e.get("no_capture") or area.name.startswith("encounters_unknown_") \
                or not area.land_active or not split or rank[split] > rank["League"]:
            continue
        for hour in ("morning", "day", "night"):
            table = list(area.kind_slots("land"))
            swap = area.data.get(hour) or []
            if hour != "morning" and len(swap) == 2:
                for i, sp in enumerate(swap):
                    table[2 + i] = (sp,) + tuple(table[2 + i][1:])
            out.setdefault(name, []).append(
                simulate.Option(f"grass, {hour}", "walk", split, analysis.merged(table), None))
    return out


class World:
    """The capture places as likelihood.c reads them."""

    def __init__(self, root):
        ctx = simulate.context("League", root)
        self.root, self.rank = root, ctx["rank"]
        walks = _walks(root, self.rank)
        self.places = [dict(a, options=a["options"] + walks.get(a["name"], [])) for a in ctx["areas"]]
        starters = ctx["starter_src"]["pool"]
        self.species = sorted({sp for a in self.places for o in a["options"] for sp in o.shares} | set(starters))
        self.families = sorted({dex.line_of(root, sp) for sp in self.species})
        number = {line: i for i, line in enumerate(self.families)}
        self.family = {sp: number[dex.line_of(root, sp)] for sp in self.species}
        at = {sp: i for i, sp in enumerate(self.species)}
        lines = [f"{len(self.species)} {len(self.families)} {len(self.places)} {len(starters)}",
                 " ".join(str(self.rank[m]) for m in MARKS)]
        lines += [f"{self.family[sp]} {ctx['values'].pref(sp)}" for sp in self.species]
        lines.append(" ".join(str(at[sp]) for sp in starters))
        for a in self.places:
            lines.append(f"{self.rank[a['split']]} {len(a['options'])}")
            for o in a["options"]:
                needs = number.get(dex.line_of(root, o.requires), -2) if o.requires else -1
                if needs == -2:
                    raise ValueError(f"{o.label} asks for {o.requires}, which nothing gives")
                shares = " ".join(f"{at[sp]} {w:.9f}" for sp, w in sorted(o.shares.items()))
                lines.append(f"{KINDS.get(o.kind, 1)} {self.rank[o.split]} {int(o.repel is not None)} "
                             f"{needs} {len(o.shares)} {shares}")
        self.text = "\n".join(lines) + "\n"
        self.starters = [self.family[sp] for sp in starters]

    def odds(self, option):
        """{family: share} of one option."""
        out = {}
        for sp, w in option.shares.items():
            out[self.family[sp]] = out.get(self.family[sp], 0.0) + w
        total = sum(out.values())
        return {f: w / total for f, w in out.items()}


def way(option):
    """How an option is worked, in the words the page uses."""
    if option.repel is not None:
        return "grass with a repel"
    return WAYS.get(option.kind) or option.label.split(",")[0]


def play(world, runs=RUNS, hunts=HUNTS, workers=None):
    """Build likelihood.c and play it. Returns ([one Counts per player],
    [the share of runs planned around each family that get it])."""
    n = len(world.families)
    with tempfile.TemporaryDirectory(prefix="oxide-likelihood-") as tmp:
        exe, path = os.path.join(tmp, "likelihood"), os.path.join(tmp, "world.txt")
        with open(path, "w") as f:
            f.write(world.text)
        subprocess.run(["cc", "-O3", "-o", exe, SOURCE, "-lm"], check=True, capture_output=True, text=True)
        jobs = [["style", runs, 101 + i, s, TASTE, f"style{i}"] for i, s in enumerate(STEER)]
        step = -(-n // 4)
        jobs += [["hunt", hunts, 201 + i, i, i + step, f"hunt{i:04}"] for i in range(0, n, step)]

        def job(args):
            args[-1] = os.path.join(tmp, args[-1])
            subprocess.run([exe, path] + [str(a) for a in args], check=True, capture_output=True, text=True)

        with concurrent.futures.ThreadPoolExecutor(workers or min(4, os.cpu_count() or 1)) as pool:
            list(pool.map(job, jobs))
        counts = [Counts(os.path.join(tmp, f"style{i}"), n, len(world.places), runs) for i in range(len(STEER))]
        hunted = []
        for name in sorted(os.listdir(tmp)):
            if name.startswith("hunt"):
                with open(os.path.join(tmp, name)) as f:
                    hunted += [float(line.split()[1]) for line in f]
    return counts, hunted


class Counts:
    """One player's counts, as likelihood.c writes them."""

    def __init__(self, path, n, places, runs):
        with open(path, "rb") as f:
            raw = array.array("I", f.read())
        self.n, self.runs = n, runs
        size = n * SPLITS + len(MARKS) * 2 * n * n + n * (places + 1) * OPTIONS
        if len(raw) != size:
            raise ValueError(f"likelihood.c wrote {len(raw)} counts, not {size}")
        self.split = [raw[i * SPLITS:(i + 1) * SPLITS] for i in range(n)]
        at = n * SPLITS
        # Pair counts by the end of each mark: each block holds what the mark
        # added to the one before.
        self.both, self.first = [], []
        for m in range(len(MARKS)):
            for kept in (self.both, self.first):
                block = raw[at:at + n * n]
                if m:
                    block = array.array("I", map(int.__add__, kept[-1], block))
                kept.append(block)
                at += n * n
        self.source = raw[at:]
        self.places = places

    def links(self, m):
        """[a, b, percent with b among runs with a, percent of those where b
        came first] for every pair that moves, by mark m; and the share of the
        testable pairs that do not."""
        n, both, first = self.n, self.both[m], self.first[m]
        p = [both[i * n + i] / self.runs for i in range(n)]
        out, tested = [], 0
        for a in range(n):
            has = both[a * n + a]
            if has < FEWEST:
                continue
            for b in range(n):
                if a == b or p[b] < 0.01:
                    continue
                tested += 1
                c = both[a * n + b]
                if abs(c / has - p[b]) >= max(LINK, SIGMAS * math.sqrt(p[b] * (1 - p[b]) / has)):
                    out += [a, b, round(100 * c / has), round(100 * first[a * n + b] / c) if c else -1]
        return p, out, round(100 - 100 * (len(out) / 4) / max(1, tested), 1)


def guarantees(world):
    """Every repel pool of two or three families: owning the others, each to
    be had at an earlier place, makes the last one certain."""
    met = {}
    for i, a in enumerate(world.places):
        for o in a["options"]:
            for f in world.odds(o):
                key = (world.rank[o.split], a["order"] or 0 if o.split == a["split"] else 1e6, i)
                met.setdefault(f, {})
                met[f][i] = min(key, met[f].get(i, key))
    best = {}
    for i, a in enumerate(world.places):
        for o in a["options"]:
            if o.repel is None:
                continue
            hour = o.label.split(",")[1].strip()
            pool = world.odds(o)
            if not 2 <= len(pool) <= 3:
                continue
            open_grass = [world.odds(q) for q in a["options"] if q.kind == "walk" and q.split == o.split
                          and hour in q.label and set(o.shares) <= set(q.shares)]
            now = (world.rank[o.split], a["order"] or 0 if o.split == a["split"] else 1e6)
            for f in pool if open_grass else ():
                keys = sorted(k for k in pool if k != f)
                where = []
                for k in keys:
                    if k in world.starters:
                        where.append(["your starter"])
                        continue
                    before = sorted(key for j, key in met[k].items() if j != i and key[:2] < now)
                    where.append([world.places[key[2]]["name"] for key in before[:3]])
                base = max(g[f] for g in open_grass)
                spot = (i, f, tuple(keys))
                if all(where) and (spot not in best or base < best[spot]["base"]):
                    other = any(q.repel == o.repel and hour not in q.label for q in a["options"])
                    best[spot] = {"place": a["name"], "split": world.rank[o.split], "family": f, "keys": keys,
                                  "base": base, "repel": pool[f], "lead": o.repel,
                                  "hour": hour if other else "", "where": where}
    out = sorted(best.values(), key=lambda d: (len(d["keys"]), d["base"], d["split"]))
    return [dict(d, base=round(100 * d["base"], 1), repel=round(100 * d["repel"], 1)) for d in out]


def chances(world, family):
    """[place, split, best open odds, best odds behind a repel]: every place
    that can give the family, in play order. Why a family is rare is mostly
    how short this list is."""
    out = []
    for a in world.places:
        plain = repel = 0.0
        split = None
        for o in a["options"]:
            w = 1.0 if o.kind == "choice" and any(world.family[s] == family for s in o.shares) \
                else world.odds(o).get(family, 0.0)
            if not w:
                continue
            split = min(world.rank[o.split], 99 if split is None else split)
            if o.repel is None:
                plain = max(plain, w)
            else:
                repel = max(repel, w)
        if split is not None:
            out.append([a["name"], split, round(100 * plain, 1), round(100 * repel, 1)])
    return sorted(out, key=lambda c: c[1])


def build(root=None, runs=RUNS, hunts=HUNTS):
    """The whole tab's data."""
    root = root or model.repo_root()
    named = digest(root)
    world = World(root)
    counts, hunted = play(world, runs, hunts)
    n = len(world.families)
    order = {}
    for i, a in enumerate(world.places):
        for o in a["options"]:
            for f in world.odds(o):
                key = (world.rank[o.split], a["order"] if a["order"] is not None else 999, i)
                order[f] = min(key, order.get(f, key))
    for f in world.starters:
        order[f] = (0, -1, -1)
    met = {f: i for i, f in enumerate(sorted(range(n), key=lambda f: order[f]))}
    families = []
    for f, line in enumerate(world.families):
        base = dex.line_base(root, line)[0]
        row = {"name": dex.display_name(base), "base": base, "folder": pokedex.folder_of(base),
               "others": [dex.display_name(m) for m in dex.members_of_line(root, line) if m != base],
               "met": met[f], "hunt": round(100 * hunted[f], 1), "chances": chances(world, f),
               "by_split": [], "from": []}
        for c in counts:
            total, row_split = 0, []
            for k in c.split[f]:
                total += k
                row_split.append(round(100 * total / runs, 1))
            row["by_split"].append(row_split)
            ways = {}
            for p in range(c.places + 1):
                start = (f * (c.places + 1) + p) * OPTIONS
                for o, k in enumerate(c.source[start:start + OPTIONS]):
                    if k:
                        spot = ("Your starter", "") if p == c.places else \
                            (world.places[p]["name"], way(world.places[p]["options"][o]))
                        ways[spot] = ways.get(spot, 0) + k
            row["from"].append([[*spot, round(100 * k / runs, 1)] for spot, k in
                                sorted(ways.items(), key=lambda t: -t[1])[:6] if k / runs >= 0.001])
        families.append(row)
    pairs = []
    for c in counts:
        pairs.append([])
        for m in range(len(MARKS)):
            p, links, quiet = c.links(m)
            pairs[-1].append({"p": [round(100 * x, 1) for x in p], "links": links, "quiet": quiet})
    return {"digest": named, "runs": runs, "splits": [s for s in progression.SPLITS if s != "Post"],
            "marks": list(MARKS), "catches": len(world.places) + 1, "families": families, "pairs": pairs,
            "guarantees": guarantees(world)}


def _kept(root, name):
    return os.path.join(root, KEPT, name + ".json")


def current(root=None):
    """The result for the tables as they are, worked out if need be."""
    root = root or model.repo_root()
    path = _kept(root, digest(root))
    if not os.path.isfile(path):
        out = build(root)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        old = glob.glob(_kept(root, "*"))
        part = _kept(root, out["digest"]) + ".part"
        with open(part, "w", encoding="utf-8") as f:
            json.dump(out, f, separators=(",", ":"))
        os.replace(part, _kept(root, out["digest"]))
        # One result is enough: the tables only move forward.
        for stale in old:
            if stale != _kept(root, out["digest"]):
                os.remove(stale)
        return out
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Keeper:
    """What the server asks. The work runs in a process of its own, one at a
    time, so the OxiDex stays quick; the page gets the last result meanwhile."""

    def __init__(self):
        self.lock = threading.Lock()
        self.proc = self.tried = None

    def view(self, root=None):
        """{"data": the newest result or None, "working": bool, "error"}."""
        root = root or model.repo_root()
        with self.lock:
            want = digest(root)
            error = None
            fresh = os.path.isfile(_kept(root, want))
            working = self.proc is not None and self.proc.poll() is None
            if not fresh and not working:
                if self.proc is not None and self.proc.returncode and self.tried == want:
                    self.log.seek(0)
                    error = (self.log.read().strip().splitlines() or ["it stopped without a word"])[-1]
                else:
                    self.log = tempfile.TemporaryFile("w+")
                    self.tried = want
                    self.proc = subprocess.Popen(
                        [sys.executable, "-m", "tools.oxide.encounters.likelihood", "--quiet"], cwd=root,
                        env=dict(os.environ, PYTHONPATH=root), stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=self.log)
                    working = True
            kept = [_kept(root, want)] if fresh else sorted(glob.glob(_kept(root, "*")), key=os.path.getmtime)
            data = None
            if kept:
                with open(kept[-1], encoding="utf-8") as f:
                    data = json.load(f)
        return {"data": data, "fresh": fresh, "working": working and not fresh, "error": error}


KEEPER = Keeper()


def main(argv=None):
    out = current()
    if "--quiet" not in (sys.argv[1:] if argv is None else argv):
        print(f"{'':20} takes  half  steers  aimed at it")
        for f in sorted(out["families"], key=lambda f: -f["by_split"][1][-1]):
            print(f"{f['name']:20}" + "".join(f"{s[-1]:6.1f}" for s in f["by_split"]) + f"{f['hunt']:9.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
