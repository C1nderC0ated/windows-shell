#!/usr/bin/env python3
"""
Regression guard for what analyze_batch.py does with a file's bytes, beyond CRLF and BOM:

  * CR-only line endings are eol-cr (ERROR): cmd splits lines at LF only, so it read such a file
    as one line with the CRs dropped (`@echo off`, `echo A`, `echo B` printed `offecho Aecho B`);
  * a NUL byte is nul-byte (WARN) on the line that holds the first one: a goto whose search passed
    a line that starts with a NUL did not find its label, one whose label had a NUL right after the
    colon never finished, and a UTF-16 save (a NUL after every ASCII character) did not run;
  * a byte that is not UTF-8 stays a character of its own, so `:Men<FC>` and `:Men<E4>` (two names
    to cmd in a code-page-1252 file) are not a label-duplicate, while the same name twice still is,
    and a message shows such a byte as \\xNN in text and JSON output alike, without a crash;
  * a 100,000-character line is analyzed in seconds: joining the prefix at every character and
    searching it whole at every '(' once took some 40 s, and over 90 s with many parens.

Run:  python tests/test_encoding_regression.py
Exit: 0 = pass, 1 = a regression.
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANALYZER = HERE.parent / "scripts" / "analyze_batch.py"
CRLF = b"\r\n"


def run(path, *extra):
    p = subprocess.run([sys.executable, str(ANALYZER), str(path), *extra], capture_output=True)
    return p


def findings(path):
    p = run(path, "--json")
    rep = json.loads(p.stdout.decode("utf-8"))[str(path)]
    return rep, {(f["line"], f["code"]) for f in rep["findings"]}


def main():
    problems = []
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)

        f = d / "cr.cmd"
        f.write_bytes(b"\r".join([b"@echo off", b"echo A", b"echo B", b""]))
        rep, got = findings(f)
        if (0, "eol-cr") not in got or rep["lines"] != 1:
            problems.append(f"CR-only file: expected eol-cr and 1 line, got {sorted(got)} and {rep['lines']} lines")

        f = d / "nul.cmd"
        f.write_bytes(CRLF.join([b"@echo off", b"goto x", b"exit /b 0", b"\x00junk", b":x", b"echo REAL", b""]))
        _, got = findings(f)
        if (4, "nul-byte") not in got:
            problems.append(f"NUL on line 4: expected nul-byte there, got {sorted(got)}")

        f = d / "utf16.cmd"
        f.write_bytes("@echo off\r\necho A\r\n".encode("utf-16"))
        rep, got = findings(f)
        msgs = [x["message"] for x in rep["findings"] if x["code"] == "nul-byte"]
        if not msgs or "UTF-16" not in msgs[0]:
            problems.append(f"UTF-16 file: expected nul-byte naming UTF-16, got {sorted(got)}")

        f = d / "ansi.cmd"
        f.write_bytes(CRLF.join([b":Men\xfc", b"exit /b 0", b":Men\xe4", b"exit /b 0", b":Men\xfc", b"exit /b 0", b""]))
        rep, got = findings(f)
        dups = sorted(line for line, code in got if code == "label-duplicate")
        if dups != [5]:
            problems.append(f"code-page labels: expected label-duplicate on line 5 only, got {dups}")
        msg = [x["message"] for x in rep["findings"] if x["code"] == "label-duplicate"]
        if msg and "\\xfc" not in msg[0]:
            problems.append(f"the duplicate's message should show the byte as \\xfc: {msg[0][:80]!r}")
        p = run(f)
        if p.returncode not in (0, 1) or b"\\xfc" not in p.stdout:
            problems.append(f"text output with a non-UTF-8 byte: exit {p.returncode}, "
                            f"stderr {p.stderr.decode('utf-8', 'replace')[-200:]!r}")

        for name, line in [("echo", b"echo " + b"a" * 100000), ("parens", b"set x=" + b"(a) " * 25000),
                           ("words", b"echo " + b"remove the (old) record & echo done | more ^& rem x " * 1900)]:
            f = d / f"long_{name}.cmd"
            f.write_bytes(CRLF.join([b"@echo off", line, b"exit /b 0", b""]))
            t0 = time.time()
            p = run(f)
            dt = time.time() - t0
            if dt > 30 or p.returncode not in (0, 1):
                problems.append(f"a 100,000-character {name} line took {dt:.0f} s (exit {p.returncode})")

    if problems:
        print("FAIL")
        for x in problems:
            print("  -", x)
        return 1
    print("PASS  eol-cr, nul-byte (and UTF-16), code-page bytes kept apart and printed as \\xNN, "
          "and 100,000-character lines in seconds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
