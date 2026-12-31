"""Three whole runs kept for the tests: the scorer's boxes as they stood on
2026-12-25, before plrun rolled them, with everyone alive, a neutral nature
and IVs of 15. A test that names a
Pokemon in a box reads these, so that it keeps testing the same thing when
the runs are picked again or an encounter table changes.

    from ..balance import kept_boxes
    with kept_boxes.used():
        ...     # plgoal3.run_of(1) to run_of(3) are the kept runs
"""
import contextlib
import functools
import json
import os

from . import plgoal3 as goal


@functools.lru_cache(maxsize=None)
def run_of(seed):
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "kept_boxes.json")) as fh:
        rows = json.load(fh)[str(seed)]
    out = []
    for species, split, place, area, *gives in rows:
        out.append(goal.Catch(species, split, place, area, out[gives[0]] if gives else None))
    return tuple(out)


@contextlib.contextmanager
def used():
    kept, goal.run_of = goal.run_of, run_of
    try:
        with goal.neutral():
            yield
    finally:
        goal.run_of = kept
