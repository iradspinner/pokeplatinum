# The nightly play

Ian asked for it on 2026-12-26 ("if 2 just runs in the cloud, then it can also
go in, absolutely"). Why: a landing runs only the checks its change can reach,
and the battle kit and the made saves, which play the game itself, had not been
run whole between two audits. A cloud thread runs it just before 4 am Central.
His PC takes no part and can be off.

`tools/oxide/nightly.py` does the work, and does nothing on a night when the
game has not changed since the last one it played. Otherwise it builds the ROM
and the test kit, then plays every check of the [battle kit](self-test.md), each
trainer whose team changed, the scorer's own checks (which a landing of game data
skips), the trainers who can shut a road, and every check from a
[made save](save-maker.md). First of all it names any kind of held item that a
trainer has and nobody has checked in the simulator (Ian, 2026-12-27;
`tools/oxide/simulator_items.py`).

## The run

`LAST` is the commit in `/mnt/project-files/reports/nightly-play/last.json`.

```
git fetch -q origin oxide && git checkout -q --detach origin/oxide
python3 tools/oxide/nightly.py start --since LAST --out /tmp/nightly
python3 tools/oxide/nightly.py wait --out /tmp/nightly --was /mnt/project-files/reports/nightly-play/last.json
```

`start` says "quiet" when there is nothing to play, and the run ends there with
`last.json` as it was. `wait` returns after nine minutes at most, so it is
repeated until its first line says "done". It marks a fault that also stood the
night before as "still" and any other as "NEW". Then `result.json` is copied over
`last.json`, which the morning report reads.

## A fault

A check that failed was already played a second time alone, so open its log in the
output folder and find out which of the two is wrong, the game or the check. A
check that no longer fits the game is fixed on a branch. A fault in the game goes
to the project chat with the fight or the place, what happens, and whether it can
end a run. Nothing is landed from here. A step that ran out of its time was not
played, and is reported as that.

An unchecked held item is not a fault in the game: the report names it, and it is
checked against the game's code before its line goes into
`tools/oxide/simulator_items.tsv`. If the simulator plays it wrongly, the fix
needs Ian's yes.

Ends if the kit and the made saves become part of every landing.
