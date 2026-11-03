#!/usr/bin/env python3
"""
Deterministic regression guard for check_for_token_vars in analyze_batch.py.

Runs the analyzer against fortoken_regression.cmd and asserts the EXACT set of for-token-var
lines, both directions:

  * every non-comment line whose text contains MUSTFLAG is reported, and
  * NO other line is - the SAFE twins must stay clean.

The MUSTFLAG lines are the measured slip (%%l after tokens=1,2 %%h), a third letter after two
tokens, a second letter with the default single token, and a range whose last letter is skipped.
The SAFE twins use exactly the letters the spec fills, tokens=*, an outer loop's letter (on the
line before inside its block, and on the same line), a %%~ modifier and a doubled percent.

Run:  python tests/test_fortoken_regression.py
Exit: 0 = pass, 1 = a detection regression or a new false positive.
"""

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANALYZER = HERE.parent / "scripts" / "analyze_batch.py"
FIXTURE = HERE / "fortoken_regression.cmd"


def lines_with(token):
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
    out = subprocess.run([sys.executable, str(ANALYZER), str(FIXTURE), "--json"],
                         capture_output=True, text=True)
    findings = json.loads(out.stdout)[str(FIXTURE)]["findings"]
    got = {f["line"] for f in findings if f["code"] == "for-token-var"}
    expect = lines_with("MUSTFLAG")
    problems = []
    missed, extra = sorted(expect - got), sorted(got - expect)
    if missed:
        problems.append(f"NOT flagged (blind spot reopened): {missed}")
    if extra:
        problems.append(f"falsely flagged (new false positive): {extra}")
    if not expect:
        problems.append("the fixture lost its MUSTFLAG lines")
    if not problems:
        safe_n = FIXTURE.read_bytes().decode("ascii").count("rem SAFE")
        print(f"PASS  for-token-var={sorted(got)}  ({safe_n} safe cases held clean)")
        return 0
    print("FAIL")
    for p in problems:
        print("  -", p)
    return 1


if __name__ == "__main__":
    sys.exit(main())
