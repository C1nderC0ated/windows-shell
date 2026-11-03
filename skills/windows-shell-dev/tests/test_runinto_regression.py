#!/usr/bin/env python3
"""
Deterministic regression guard for the run-into-call rule in analyze_batch.py
(pitfall 29).

Runs the analyzer against runinto_regression.cmd and asserts the EXACT set of
flagged lines in both directions:

  * every label under "rem --- FLAG-RI:" must be reported run-into-call. A
    listing, a conditional goto, `&& goto`, `|| goto`, a goto inside quotes, an
    `exit` behind `^&` in echo text, a goto behind an inline rem, an if continued
    by `^`, an if block with no else, an if/else with one jumping branch, a for
    loop and a label reached by a computed call all run into a `call`ed routine.
    The first is the shape that made a restore picker end the whole batch after
    printing its list.

  * NO other line may be flagged. These stay clean: a plain goto, an
    `& exit /b` chain, goto :eof, exit /b with and without a code, an alias
    label in between, if/else (over lines, on one line, as an else-if chain)
    whose every branch jumps, a block or one-line group ending in goto, banner
    lines (`:====`, `: text`, `@rem`, `rem.`) after an exit, `exit/b`, `@goto`,
    `@exit /b`, goto followed by `& rem`, `& echo`, a redirect or a `::` note, a
    redirect before goto, a label nobody calls, and `call :x` directly above
    `:x` (call-fallthrough's finding, not this rule's).

Every case was also run on its own in real cmd with C=0 and C=1: each FLAG
label is entered for some input, and no CLEAN one ever is.

Run:  python tests/test_runinto_regression.py
"""
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ANALYZER = HERE.parent / "scripts" / "analyze_batch.py"
FIXTURE = HERE / "runinto_regression.cmd"


def main():
    lines = FIXTURE.read_bytes().decode("ascii").split("\r\n")
    # the label is the line under the marker (1-based: index + 2)
    expected = {i + 2 for i, ln in enumerate(lines) if ln.startswith("rem --- FLAG-RI:")}

    out = subprocess.run([sys.executable, str(ANALYZER), str(FIXTURE)],
                         capture_output=True, text=True).stdout
    got = {int(m.group(1)) for m in re.finditer(r"\[(?:ERROR|WARN)\s*\]\s+L(\d+)\s+run-into-call", out)}

    rc = 0
    for i in sorted(expected - got):
        print(f"FAIL: L{i} should be run-into-call but is not flagged: {lines[i-1]!r}")
        rc = 1
    for i in sorted(got - expected):
        print(f"FAIL: L{i} flagged run-into-call but is a clean shape: {lines[i-1]!r}")
        rc = 1
    if rc:
        return rc
    print(f"OK: {len(expected)} flagged as expected, 0 false positives "
          f"across {sum(1 for l in lines if l.startswith('rem --- CLEAN'))} clean shapes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
