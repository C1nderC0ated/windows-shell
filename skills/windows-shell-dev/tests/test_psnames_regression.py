#!/usr/bin/env python3
"""
Deterministic regression guard for the two embedded-PowerShell traps in extract_ps.py.

Runs extract_ps.py against psnames_regression.cmd and asserts the EXACT sets, both directions:

  * ps-alias-function on every line holding MUSTFLAG-ALIAS and on no other line, and
  * ps-index-in-call on every line holding MUSTFLAG-INDEX and on no other line.

The SAFE twins are the shapes that look like the traps but are not: a prefixed helper name, the
word "function" inside a string, and the two-index lookup where Windows PowerShell 5.1 parses it
(an assignment, a command argument, wrapped in parentheses, an @() index, a comma between call
arguments, inside a string, and a nested call whose own argument holds a quoted comma).

Run:  python tests/test_psnames_regression.py
Exit: 0 = pass, 1 = a detection regression or a new false positive.
"""

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "scripts" / "extract_ps.py"
FIXTURE = HERE / "psnames_regression.cmd"


def lines_with(token):
    text = FIXTURE.read_bytes().decode("ascii")
    return {i for i, ln in enumerate(text.splitlines(), 1)
            if token in ln and not ln.lstrip().lower().startswith("rem ")}


def main():
    for p in (TOOL, FIXTURE):
        if not p.exists():
            print(f"FAIL: missing {p}")
            return 1
    out = subprocess.run([sys.executable, str(TOOL), str(FIXTURE), "--json"],
                         capture_output=True, text=True)
    snippets = json.loads(out.stdout)["snippets"]
    got = {"ps-alias-function": set(), "ps-index-in-call": set()}
    for s in snippets:
        for prob in s["problems"]:
            code = prob.split(":", 1)[0]
            if code in got:
                got[code].add(s["line"])
    expect = {"ps-alias-function": lines_with("MUSTFLAG-ALIAS"),
              "ps-index-in-call": lines_with("MUSTFLAG-INDEX")}
    problems = []
    for code in got:
        missed = sorted(expect[code] - got[code])
        extra = sorted(got[code] - expect[code])
        if missed:
            problems.append(f"{code} NOT flagged (blind spot reopened): {missed}")
        if extra:
            problems.append(f"{code} falsely flagged (new false positive): {extra}")
    if not expect["ps-alias-function"] or not expect["ps-index-in-call"]:
        problems.append("the fixture lost its MUSTFLAG lines")
    if not problems:
        safe_n = FIXTURE.read_bytes().decode("ascii").count("rem SAFE")
        print(f"PASS  ps-alias-function={sorted(got['ps-alias-function'])}  "
              f"ps-index-in-call={sorted(got['ps-index-in-call'])}  ({safe_n} safe cases held clean)")
        return 0
    print("FAIL")
    for p in problems:
        print("  -", p)
    return 1


if __name__ == "__main__":
    sys.exit(main())
