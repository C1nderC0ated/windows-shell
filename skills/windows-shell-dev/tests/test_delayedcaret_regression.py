#!/usr/bin/env python3
"""
Deterministic regression guard for check_delayed_caret in analyze_batch.py.

Runs the analyzer against delayedcaret_regression.cmd and asserts the EXACT
set of delayed-caret lines, both directions:

  * every non-comment line whose text contains MUSTFLAG is reported, and
  * NO other line is - the SAFE twins must stay clean.

The SAFE twins are the shapes that look like the bug but are not: the bang
only in a redirect target, the bang on the other side of a pipe, a doubled
caret, ^! as an escape, a caret inside a !var:^=_! substitution, percent
expansion, an unquoted caret, and two DisableDelayedExpansion regions (one
closed by endlocal, one left by exit /b, followed by a routine that must be
flagged again).

Run:  python tests/test_delayedcaret_regression.py
Exit: 0 = pass, 1 = a detection regression or a new false positive.
"""

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANALYZER = HERE.parent / "scripts" / "analyze_batch.py"
FIXTURE = HERE / "delayedcaret_regression.cmd"


def lines_with(token):
    """1-based line numbers of non-comment fixture lines containing `token`."""
    text = FIXTURE.read_bytes().decode("ascii")
    out = set()
    for i, ln in enumerate(text.splitlines(), 1):
        s = ln.lstrip().lower()
        if s[:2] == "::" or s == "rem" or s.startswith(("rem ", "rem\t")):
            continue
        if token in ln:
            out.add(i)
    return out


def main():
    for p in (ANALYZER, FIXTURE):
        if not p.exists():
            print(f"FAIL: missing {p}")
            return 1

    out = subprocess.run(
        [sys.executable, str(ANALYZER), str(FIXTURE), "--json"],
        capture_output=True, text=True)
    findings = json.loads(out.stdout)[str(FIXTURE)]["findings"]

    got = {f["line"] for f in findings if f["code"] == "delayed-caret"}
    expect = lines_with("MUSTFLAG")

    problems = []
    missed = sorted(expect - got)
    extra = sorted(got - expect)
    if missed:
        problems.append(f"NOT flagged (blind spot reopened): {missed}")
    if extra:
        problems.append(f"falsely flagged (new false positive): {extra}")

    if not problems:
        safe_n = FIXTURE.read_bytes().decode("ascii").count("SAFE:")
        print(f"PASS  delayed-caret={sorted(got)}  ({safe_n} safe cases held clean)")
        return 0
    print("FAIL")
    for p in problems:
        print("  -", p)
    return 1


if __name__ == "__main__":
    sys.exit(main())
