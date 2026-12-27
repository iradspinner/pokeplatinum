#!/usr/bin/env python3
"""Checks that deferred_check.py takes "today" from Ian's clock, not the
machine's.

A cloud machine keeps UTC, which is five or six hours ahead of Ian. From 6 or
7 in his evening it already has tomorrow's date, so a doc a cloud thread dated
by its own clock passed there and failed the gate on Ian's PC as a deferral to
a day still to come (twice by 2026-12-22).
Run from the repo: python3 tools/oxide/test_deferred_check.py
Prints "N passed", or the first failure and a non-zero exit.
"""
import contextlib
import datetime
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import deferred_check as dc  # noqa: E402

UTC = datetime.timezone.utc


def main():
    passed = 0

    def expect(name, got, want):
        nonlocal passed
        if got != want:
            print(f"FAILED {name}: got {got!r}, wanted {want!r}")
            sys.exit(1)
        passed += 1

    # Winter is six hours behind UTC and summer five.
    for name, clock, want in (
            ("a winter evening", datetime.datetime(2026, 12, 22, 5, 59, tzinfo=UTC), datetime.date(2026, 12, 21)),
            ("just past his midnight", datetime.datetime(2026, 12, 22, 6, 0, tzinfo=UTC), datetime.date(2026, 12, 22)),
            ("a summer evening", datetime.datetime(2026, 7, 2, 4, 59, tzinfo=UTC), datetime.date(2026, 7, 1)),
            ("a summer midnight", datetime.datetime(2026, 7, 2, 5, 0, tzinfo=UTC), datetime.date(2026, 7, 2))):
        expect(name, dc.ian_today(clock), want)

    # Run with no --today, the check uses that date.
    asked = []
    real_check, real_today, real_argv = dc.check, dc.ian_today, sys.argv
    dc.check = lambda today, include_memory=True: (asked.append(today), ([], [], []))[1]
    dc.ian_today = lambda now=None: datetime.date(2026, 12, 21)
    sys.argv = ["deferred_check.py"]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            dc.main()
    finally:
        dc.check, dc.ian_today, sys.argv = real_check, real_today, real_argv
    expect("the default day", asked, [datetime.date(2026, 12, 21)])

    # A doc dated a day ahead is told why.
    expect("a day ahead", "still 2026-12-21 where Ian is" in
           dc.clock_hint(datetime.date(2026, 12, 22), datetime.date(2026, 12, 21)), True)
    expect("a week ahead", dc.clock_hint(datetime.date(2026, 12, 28), datetime.date(2026, 12, 21)), "")
    print(f"{passed} passed")


if __name__ == "__main__":
    main()
