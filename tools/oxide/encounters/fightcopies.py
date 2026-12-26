"""What the player had right before each trainer battle, kept as it opens.

Ian asked for it on 2026-12-26: before every boss, a snapshot of his box, from
which the line he should bring and the line he will bring are predicted, to be
set beside what he brought once the fight is over. Nothing in the game or its
save can give that back later: the save holds the box of the last in-game
save, and the battle log only who took part.

The run companion reads the running game once a second, and its reading is the
game's whole save data. While a battle runs that data still stands as it did
before the battle, since the game writes the party back as the battle ends. So
the first whole reading of a trainer battle is the copy. When that is missed,
the last reading before the battle log grew stands in for it.

Every trainer battle is kept, a boss or not, numbered in the order fought, in
save-copies/<trainer id>-<secret id>/fights/ beside the watched save:

    0012-gardenia.sav.gz    the game's save data before the fight, readable by
                            every reader of a save once unpacked
    copies.jsonl            a line a copy: which fight, when, who was dead
    0012-gardenia.turns.jsonl.gz    what was on the field, a line each time it
                            changed: /battle_state as the emulator gives it,
                            with each side's choice a turn (battle-log.md)
    results.jsonl           a line a battle once it is over, from the battle
                            log: who took part, who fell to whom, the result

The turns are read once a second, so one played at full speed can be missed;
the battle recorder, which reads several times a second, stays the better
source where it ran.

What he brought is in the last two, and a copy names no party of its own. But
the save data has the party in it, so a prediction made from a copy has to
forget who was in the party, and what each held, before it looks.
"""
import datetime
import gzip
import json
import os
import re

from . import model
from . import savecopies

COPIES, RESULTS = "copies.jsonl", "results.jsonl"
NEW_FIGHT = 3               # readings outside a battle, a second each, before the same trainer can be a new fight


def folder_for(save, save_path):
    """This run's folder: beside the watched save, or in the repository's own
    ignored folder while no save is set."""
    at = os.path.dirname(os.path.abspath(save_path)) if save_path else \
        os.environ.get("OXIDEX_FIGHTS") or os.path.join(model.repo_root(), "docs", "oxide", "encounters")
    return os.path.join(at, savecopies.FOLDER, f"{save['trainer_id']}-{save['secret_id']}", "fights")


def rows(folder, name=COPIES):
    """The lines of one of the two lists. A line cut short, as by a computer
    that went off, is left out."""
    out = []
    try:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    except FileNotFoundError:
        pass
    return out


def _add(folder, name, row):
    with open(os.path.join(folder, name), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read(folder, row):
    """The save data of one copy."""
    with gzip.open(os.path.join(folder, row["file"]), "rb") as f:
        return f.read()


class Fights:
    """Keeps the copies for the companion, which says at every whole reading
    whether a trainer battle is on (`opened`) or none is (`quiet`), and hands
    over each battle the log has gained (`ended`)."""

    def __init__(self):
        self.last = None        # the newest copy's line, for the page
        self.error = None
        self._now = None        # the battle kept: {"folder", "n", "file", "trainers", "had", "over", "state"}
        self._quiet = 0         # readings outside a battle since the last one inside

    def _keep(self, data, save, save_path, trainers, about, dead, how):
        folder = folder_for(save, save_path)
        os.makedirs(folder, exist_ok=True)
        taken = [int(name[:4]) for name in os.listdir(folder) if re.match(r"\d{4}-", name)]
        n = max(taken, default=0) + 1
        slug = re.sub(r"[^a-z0-9]+", "-", about["key"].lower()).strip("-")[:60]
        row = {"n": n, "at": datetime.datetime.now().isoformat(timespec="seconds"), "file": f"{n:04d}-{slug}.sav.gz",
               "trainers": sorted(trainers), **about, "how": how, "dead": sorted(dead)}
        path = os.path.join(folder, row["file"])
        with open(path + ".part", "wb") as f:
            f.write(gzip.compress(data, 6))
        os.replace(path + ".part", path)
        _add(folder, COPIES, row)
        self.last = row
        return folder, row

    def quiet(self):
        """A reading outside any trainer battle."""
        self._quiet += 1

    def opened(self, data, save, save_path, trainers, about, dead):
        """A trainer battle is on. True when this reading was kept, which only
        its first whole one is: the party is written back while the battle
        closes, so a later one can hold what the fight left. The same trainer
        again, after some readings outside a battle and with another box, is a
        fight taken up anew from an earlier save, and is kept too."""
        had, now, quiet = (save["party"], save["boxes"]), self._now, self._quiet
        self._quiet = 0
        if now and now["trainers"] == sorted(trainers) and (
                quiet < NEW_FIGHT or not now["over"] and now["had"] == had):
            return False
        try:
            folder, row = self._keep(data, save, save_path, trainers, about, dead, "as the battle opened")
        except OSError as exc:      # a full or read-only folder must not stop the companion
            self.error = f"the box before this fight was not kept: {exc.strerror or exc}"
            return False
        self._now = {"folder": folder, "n": row["n"], "file": row["file"], "trainers": sorted(trainers),
                     "had": had, "over": False}
        self.error = None
        return True

    def turn(self, state):
        """The battle kept, as it stands now: written down when it changed."""
        now = self._now
        state = {k: v for k, v in state.items() if k not in ("trainer_ids", "player_party")}
        if not now or now["over"] or now.get("state") == state:
            return
        now["state"] = state
        try:
            with gzip.open(os.path.join(now["folder"], now["file"].replace(".sav.gz", ".turns.jsonl.gz")), "ab") as f:
                f.write((json.dumps(state, ensure_ascii=False) + "\n").encode())
        except OSError as exc:
            self.error = f"the fight's turns were not kept: {exc.strerror or exc}"

    def ended(self, battle, before, save, save_path, trainers, about, dead):
        """The battle log has this battle now. `before` is the save data of the
        last reading before the log had it, or None where that says nothing
        about this fight. It stands in for a copy that was missed."""
        now = self._now
        try:
            if now and now["trainers"] == sorted(trainers) and not now["over"]:
                folder, n = now["folder"], now["n"]
                now["over"] = True
            else:
                folder, n = folder_for(save, save_path), None
                if before is not None:
                    folder, row = self._keep(before, save, save_path, trainers, about, dead, "the last reading before its end")
                    n = row["n"]
                os.makedirs(folder, exist_ok=True)
                self._now = {"folder": folder, "n": n, "trainers": sorted(trainers), "had": None, "over": True}
                self._quiet = 0
            _add(folder, RESULTS, {"n": n, "trainers": sorted(trainers), "battle": battle})
        except OSError as exc:
            self.error = f"the fight's result was not kept: {exc.strerror or exc}"
