#!/usr/bin/env python3
"""Runs the self-playing checks: `run.py` for all, `run.py 7 35 8/moody` for some.

`-v` prints each fight's transcript, `--failed` prints them for failures alone.
"""
import argparse
import importlib
import multiprocessing
import os
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import harness  # noqa: E402

for module in sorted((Path(__file__).parent / "checks").glob("[a-z]*.py")):
    importlib.import_module(f"checks.{module.stem}")

RUNNER = None


def _start():
    global RUNNER
    # The emulator prints its start-up lines straight to the terminal.
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    from engine import Runner
    RUNNER = Runner()


def _run(index):
    number, title, function = harness.CHECKS[index]
    trial, began, error = harness.Trial(RUNNER), time.time(), None
    try:
        function(trial)
    except Exception:
        error = traceback.format_exc()
    return index, trial.marks, error, [f.transcript() for f in trial.fights], time.time() - began


def _report(check, args, marks, error, fights, seconds):
    """Prints one check's result as it comes in, and says whether it failed."""
    number, title, _ = check
    good = marks and not error and all(ok for ok, _ in marks)
    print(f"{'pass' if good else 'FAIL'} {seconds:5.1f}s  {number:<22} {title}")
    for ok, what in marks:
        if not ok or args.v:
            print(f"        {'ok  ' if ok else 'FAIL'} {what}")
    if error:
        print("        " + error.strip().replace("\n", "\n        "))
    if args.v or (args.failed and not good):
        for n, text in enumerate(fights, 1):
            print(f"      fight {n}\n" + "\n".join("      " + line for line in text.split("\n")))
    return not good


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("numbers", nargs="*")
    parser.add_argument("-v", action="store_true")
    parser.add_argument("--failed", action="store_true")
    parser.add_argument("-j", type=int, default=min(4, os.cpu_count() or 1))
    args = parser.parse_args()
    chosen = [i for i, (number, _, _) in enumerate(harness.CHECKS)
              if not args.numbers or number in args.numbers or number.split("/")[0] in args.numbers]
    began = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    failed = 0
    with multiprocessing.get_context("spawn").Pool(min(args.j, len(chosen) or 1), _start) as pool:
        for index, *result in pool.imap_unordered(_run, chosen, 1):
            failed += _report(harness.CHECKS[index], args, *result)
    print(f"{len(chosen) - failed} of {len(chosen)} passed in {time.time() - began:.0f} seconds")
    return failed > 0


if __name__ == "__main__":
    sys.exit(main())
