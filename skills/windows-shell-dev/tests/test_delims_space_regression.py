#!/usr/bin/env python3
"""
Deterministic regression guard for check_for_delims_space in analyze_batch.py.

Runs the analyzer against delims_space_regression.cmd and asserts the EXACT set of
flagged lines, in both directions:

  * the line after every "rem --- FLAG:" comment must be reported for-delims-space
    (a space in the middle of a for /f delims= list ends the option; cmd stops the
    loop with "... was unexpected at this time.", leaves errorlevel 0 and never runs
    the body, so a validator built on it accepts everything), and
  * NO other line may be flagged (a space right before the closing quote is a real
    delimiter, another option may follow the space, and comments are not code).

Expectations come from the marker comments, not from a search of the flagged text,
so the fixture's header cannot count itself.

Run:  python tests/test_delims_space_regression.py
"""
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ANALYZER = HERE.parent / "scripts" / "analyze_batch.py"
FIXTURE = HERE / "delims_space_regression.cmd"


def main():
    lines = FIXTURE.read_bytes().decode("ascii").split("\r\n")
    expected = {i + 1 for i, ln in enumerate(lines, 1)
                if ln.lstrip().startswith("rem --- FLAG:")}

    out = subprocess.run([sys.executable, str(ANALYZER), str(FIXTURE)],
                         capture_output=True, text=True).stdout
    got = {int(m.group(1)) for m in
           re.finditer(r"\[WARN\s*\]\s+L(\d+)\s+for-delims-space", out)}

    missed = sorted(expected - got)
    false_pos = sorted(got - expected)
    for i in missed:
        print(f"FAIL: L{i} has a space in the middle of delims= but was NOT flagged: {lines[i-1]!r}")
    for i in false_pos:
        print(f"FAIL: L{i} flagged but its delims= is fine: {lines[i-1]!r}")
    if missed or false_pos:
        print(f"\n{len(missed)} missed, {len(false_pos)} false positive(s).")
        return 1
    print(f"OK: {len(expected)} broken delims= list(s) flagged, "
          f"0 false positives on space-last lists, following options or comments.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
