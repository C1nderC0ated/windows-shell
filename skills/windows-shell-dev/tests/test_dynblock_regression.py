#!/usr/bin/env python3
"""
Deterministic regression guard for the percent-dynamic-in-block rule in
analyze_batch.py (pitfall 94).

Runs the analyzer against dynblock_regression.cmd and asserts the EXACT set of
flagged lines in both directions:

  * every line under "rem --- FLAG-DB:" must be reported percent-dynamic-in-block
    (an unquoted %date%, %time% with a substring, or %CD% inside a multi-line or
    a one-line block: a ")" in the value ends the block when it is parsed, which
    crashed three report writers of a real tool on a short-date format with the
    weekday in parentheses), and

  * NO other line may be flagged: the same variables at top level, inside a
    quoted set (in a block or not), read late as !date!, on a rem line inside a
    block, and other variables whose names merely start the same way.

Run:  python tests/test_dynblock_regression.py
"""
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ANALYZER = HERE.parent / "scripts" / "analyze_batch.py"
FIXTURE = HERE / "dynblock_regression.cmd"


def main():
    lines = FIXTURE.read_bytes().decode("ascii").split("\r\n")
    # the flagged line is the line under the marker (1-based: index + 2)
    expected = {i + 2 for i, ln in enumerate(lines) if ln.startswith("rem --- FLAG-DB:")}

    out = subprocess.run([sys.executable, str(ANALYZER), str(FIXTURE)],
                         capture_output=True, text=True).stdout
    got = {int(m.group(1)) for m in re.finditer(r"\[(?:ERROR|WARN)\s*\]\s+L(\d+)\s+percent-dynamic-in-block", out)}

    rc = 0
    for i in sorted(expected - got):
        print(f"FAIL: L{i} should be percent-dynamic-in-block but is not flagged: {lines[i-1]!r}")
        rc = 1
    for i in sorted(got - expected):
        print(f"FAIL: L{i} flagged percent-dynamic-in-block but is a clean shape: {lines[i-1]!r}")
        rc = 1
    if rc:
        return rc
    print(f"OK: {len(expected)} flagged as expected, 0 false positives "
          f"across {sum(1 for l in lines if l.startswith('rem --- CLEAN'))} clean shapes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
