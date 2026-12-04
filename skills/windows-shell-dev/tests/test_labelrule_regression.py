#!/usr/bin/env python3
"""
Deterministic regression guard for the label rule in analyze_batch.py (label_of, label_defs,
check_labels) and for the line count it reports.

cmd's goto and call take more lines as labels than a `^:` scan finds, and fewer names: a line
is a label when its first character is a colon, or when its first character - any character -
is followed only by delimiters and then a colon (`@:x`, `.:x`, `x :x`, `   :x`); the name ends
at a space or tab, `<`, `>`, `|`, `+`, `&`, `:` or CR but not at `,` `;` `=` `.` `-` `(` or `"`,
so `call :Pause` does not find `:Pause,x`; a caret takes the next character as it is; and the
match folds A-Z only (measured on build 26100, pitfall 10). The analyzer once read only lines
whose first non-blank character was the colon and ended names at `,` and `(`, so it reported
jumps that land as undefined and missed jumps that find nothing. A call right above a line cmd
reads as its label lands there (call-fallthrough), and a jump whose search reaches such a line
before the real label lands there too (label-shadow).

Three parts, each asserted in both directions:

  * labelrule_regression.cmd (printable ASCII, CRLF): every line below a "rem  FLAG:<code>"
    marker must be reported with that code, and no other line may get one of the label
    codes - the calls to labels written in cmd-only shapes must stay clean;
  * a file built here with the bytes a committed fixture cannot hold (a lone CR, VT, FF, a tab,
    lines over 8,191 characters): exactly the calls whose target only looks defined are
    call-undefined;
  * the line count: a final line ending adds no line.

Run:  python tests/test_labelrule_regression.py
Exit: 0 = pass, 1 = a detection regression or a new false positive.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANALYZER = HERE.parent / "scripts" / "analyze_batch.py"
FIXTURE = HERE / "labelrule_regression.cmd"
MARKER = "rem  FLAG:"
CODES = {"goto-undefined", "call-undefined", "label-duplicate", "label-shadow",
         "call-fallthrough", "run-into-call"}


def analyze(path):
    out = subprocess.run([sys.executable, str(ANALYZER), str(path), "--json"],
                         capture_output=True, text=True)
    return json.loads(out.stdout)[str(path)]


def check_fixture(problems):
    lines = FIXTURE.read_bytes().decode("ascii").split("\r\n")
    expected = {(i + 1, ln[len(MARKER):].strip())
                for i, ln in enumerate(lines, 1) if ln.startswith(MARKER)}
    lands = sum(1 for ln in lines if ln.startswith("call :P"))
    if len(expected) < 15 or lands < 15:
        problems.append(f"fixture lost cases: {len(expected)} FLAG markers, {lands} landing calls")
    rep = analyze(FIXTURE)
    got = {(f["line"], f["code"]) for f in rep["findings"] if f["code"] in CODES}
    for i, code in sorted(expected - got):
        problems.append(f"L{i} should be reported {code} but was not: {lines[i - 1]!r}")
    for i, code in sorted(got - expected):
        problems.append(f"L{i} reported {code} but cmd reads it otherwise: {lines[i - 1]!r}")
    return len(expected), lands


def check_bytes(problems):
    """Rows with a lone CR, VT, FF, a tab, Unicode spaces, carets, and pieces of long lines (UTF-8)."""
    em, e_acute, grin = chr(0x2003), chr(0xE9), chr(0x1F600)
    defs = [  # (label line, does `call :<name>` land?)
        ("x\r:G1", True), ("\t:G2", True), ("x\x0b:G3", True), ("x\x0c:G4", True),
        (":G5\rjunk", True), ("(:G6", True),
        ("rem " + "a" * 8188 + ":G7", True),          # ':' at byte 8,192: a new piece
        ("rem " + "a" * 8190 + ":G8", False),         # at 8,194: two characters before it
        ("xx\r:G9", False),
        (":G10^", False),                             # the name runs on into the next line
        ("echo " + "a" * 16379 + ":G11", True),       # at 16,384: the third piece
        ("x\t:G12", True),
        ("x" + em + ":G13", True),                    # U+2003 is a delimiter at 65001
        (":" + em + "G14", True),
        ("rem " + e_acute * 10 + "a" * 8168 + ":G15", True),    # byte 8,192, character 8,182
        ("rem " + e_acute * 10 + "a" * 8178 + ":G16", False),   # character 8,192, byte 8,202
        (grin + ":G17", False),                       # two UTF-16 units: not one character
        (":G18^ x", False),                           # the caret keeps the blank in the name
        (":^^G19", False),                            # ^^ is one caret: the name is ^G19
    ]
    head = ["@echo off"] + [f"call :G{n}" for n in range(1, len(defs) + 1)] + ["exit /b 0"]
    body = []
    for shape, _ in defs:
        body += [shape, "exit /b 0"]
    # case: goto and call fold A-Z only, so these two are different labels and those two the same
    body += [":Men" + chr(0xFC), "exit /b 0", ":MEN" + chr(0xDC), "exit /b 0", ":Twice", "exit /b 0", ":TWICE",
             "exit /b 0"]
    text = "\r\n".join(head + body) + "\r\n"
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "labelbytes.cmd"
        p.write_bytes(text.encode("utf-8"))
        rep = analyze(p)
    got = {f["line"] for f in rep["findings"] if f["code"] == "call-undefined"}
    want = {2 + k for k, (_, lands) in enumerate(defs) if not lands}
    for i in sorted(want - got):
        problems.append(f"built row G{i - 1} should be call-undefined but was not")
    for i in sorted(got - want):
        problems.append(f"built row G{i - 1} reported call-undefined but cmd lands on its label")
    dups = {f["line"] for f in rep["findings"] if f["code"] == "label-duplicate"}
    twice = len(head) + 2 * len(defs) + 7       # the :TWICE line
    if dups != {twice}:
        problems.append(f"label-duplicate on lines {sorted(dups)}, expected only line {twice} (:TWICE); "
                        f"labels that differ beyond A-Z are two labels to cmd")


def check_colon_lines(problems):
    """cmd's block parser skips every line that starts with a colon, parens and all, even where the
    colon starts no label name (measured with these four inside a block)."""
    rows = [":<x )", ":>x )", ":|x )", ":&x )"]
    text = "\r\n".join(["@echo off", "if 1==1 ("] + rows + ["echo ok", ")", "exit /b 0"]) + "\r\n"
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "colonlines.cmd"
        p.write_bytes(text.encode("ascii"))
        rep = analyze(p)
    bad = sorted((f["line"], f["code"]) for f in rep["findings"]
                 if f["code"] in ("block-early-close", "block-paren-literal", "paren-unbalanced"))
    if bad:
        problems.append(f"colon lines inside a block were read as code: {bad}")


def check_line_count(problems):
    cases = [(b"a\r\nb\r\nc\r\n", 3), (b"a\nb\nc\n", 3), (b"a\r\nb\r\nc", 3), (b"", 0), (b"\r\n", 1)]
    with tempfile.TemporaryDirectory() as d:
        for k, (raw, want) in enumerate(cases):
            p = Path(d) / f"count{k}.cmd"
            p.write_bytes(raw)
            got = analyze(p)["lines"]
            if got != want:
                problems.append(f"line count of {raw!r} is {got}, not {want}")


def main():
    for p in (ANALYZER, FIXTURE):
        if not p.exists():
            print(f"FAIL: missing {p}")
            return 1
    problems = []
    flagged, lands = check_fixture(problems)
    check_bytes(problems)
    check_colon_lines(problems)
    check_line_count(problems)
    if problems:
        print("FAIL")
        for p in problems:
            print("  -", p)
        return 1
    print(f"PASS  {flagged} flagged rows and {lands} landing calls in the fixture, the built CR/VT/FF/"
          f"long-line rows, and the line count")
    return 0


if __name__ == "__main__":
    sys.exit(main())
