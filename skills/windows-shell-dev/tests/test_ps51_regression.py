#!/usr/bin/env python3
"""
Deterministic regression guard for extract_ps.py's ps-not-in-51 check.

A batch's `powershell` is Windows PowerShell 5.1, which rejects the ternary `? :`, `??`, `??=`,
`&&` and `||` and has no Join-String; a parse check under pwsh 7 accepts all of them. Runs
extract_ps.py against ps51_regression.cmd and asserts the EXACT sets, both directions:

  * ps-not-in-51 on every line holding MUSTFLAG-PS7 and on no other line,
  * ps-51-differs on every line holding MUSTFLAG-DIFF51 and on no other line,
  * no bracket or quote imbalance anywhere (every one-liner is whole, and a bracket inside quoted
    text, such as \\"$([char]27)[32m\\", is text), and
  * each of the six constructs named at least once, so no detector can die unnoticed.

The SAFE twins are the shapes that look like PowerShell 7 but are not: the 5.1 forms, the `?`
alias of Where-Object (with and without a space), `$?`, the same text inside single quotes, inside
\\" quotes and inside both kinds of comment, a lazy regex `a??b`, wildcard arguments (`-Filter ??`,
`??.log` and `\\??` after a path, a `?` after a path, also before a `class A : B` statement), a
`? :` pair of plain arguments, `${a?}`, a probe for Join-String, a static call with `'C:'`, and
one-liners started with pwsh (also by its full path, quoted or not), which is PowerShell 7. The
older psnames_regression.cmd must get neither code. Each SAFE line keeps exactly one guard of the
check busy (mutation-tested).

Run:  python tests/test_ps51_regression.py
Exit: 0 = pass, 1 = a detection regression or a new false positive.
"""

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "scripts" / "extract_ps.py"
FIXTURE = HERE / "ps51_regression.cmd"
OTHER = HERE / "psnames_regression.cmd"
CODE = "ps-not-in-51"
DIFFERS = "ps-51-differs"
CONSTRUCTS = ("??", "??=", "? :", "&&", "||", "Join-String")


def lines_with(path, token):
    text = path.read_bytes().decode("ascii")
    return {i for i, ln in enumerate(text.splitlines(), 1)
            if token in ln and not ln.lstrip().lower().startswith("rem ")}


def flagged(path):
    out = subprocess.run([sys.executable, str(TOOL), str(path), "--json"],
                         capture_output=True, text=True)
    lines, named, differs, unbalanced = set(), set(), set(), set()
    for s in json.loads(out.stdout)["snippets"]:
        for prob in s["problems"]:
            if prob.split(":", 1)[0] == CODE:
                lines.add(s["line"])
                body = prob.split(":", 1)[1].strip()
                named.update(c for c in CONSTRUCTS if body.startswith(c + " "))
            elif prob.split(":", 1)[0] == DIFFERS:
                differs.add(s["line"])
            elif prob.startswith(("unbalanced", "odd number")):
                unbalanced.add(s["line"])
    return lines, named, differs, unbalanced


def main():
    for p in (TOOL, FIXTURE, OTHER):
        if not p.exists():
            print(f"FAIL: missing {p}")
            return 1
    got, named, differs, unbalanced = flagged(FIXTURE)
    problems = []
    if unbalanced:   # every one-liner is whole; brackets and quotes in quoted text do not count
        problems.append(f"unbalanced brackets or quotes reported: {sorted(unbalanced)}")
    for code, token, found in ((CODE, "MUSTFLAG-PS7", got), (DIFFERS, "MUSTFLAG-DIFF51", differs)):
        expect = lines_with(FIXTURE, token)
        if not expect:
            problems.append(f"the fixture lost its {token} lines")
        missed, extra = sorted(expect - found), sorted(found - expect)
        if missed:
            problems.append(f"{code} NOT flagged (blind spot reopened): {missed}")
        if extra:
            problems.append(f"{code} falsely flagged (new false positive): {extra}")
    gone = [c for c in CONSTRUCTS if c not in named]
    if gone:
        problems.append(f"no line named {gone} (a detector stopped firing)")
    other, _, other_differs, _ = flagged(OTHER)
    if other or other_differs:
        problems.append(f"{CODE} or {DIFFERS} falsely flagged in {OTHER.name}: {sorted(other | other_differs)}")
    if not problems:
        safe_n = FIXTURE.read_bytes().decode("ascii").count("rem SAFE")
        print(f"PASS  {CODE}={sorted(got)}  {DIFFERS}={sorted(differs)}  constructs={len(named)}/6  "
              f"({safe_n} safe cases held clean, {OTHER.name} clean)")
        return 0
    print("FAIL")
    for p in problems:
        print("  -", p)
    return 1


if __name__ == "__main__":
    sys.exit(main())
