#!/usr/bin/env python3
"""
Regression guard for apply_diff.py (context-anchored hunk transplant).

Two bundles made from one snapshot both add a routine before the same header block and both append data
rows at the end of the file; one also changes a line in place. Asserts, in a temporary folder:

  * the first bundle lands with every hunk anchored (no fallback needed), CRLF kept, no BOM added;
  * the second bundle conflicts without --insert-fallback and the master is left byte for byte as it was;
  * with --insert-fallback its routine lands before the header block and its rows at the very end, the
    first bundle's lines are all still there, and the in-place change of the first bundle survives;
  * a bundle whose in-place change no longer anchors (the master's line differs) is refused, exit 1, nothing
    written, fallback or not.

Run:  python tests/test_apply_diff.py
Exit: 0 = pass, 1 = a regression.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "scripts" / "apply_diff.py"
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


def run(*args):
    r = subprocess.run([sys.executable, "-I", str(TOOL), *map(str, args)], capture_output=True, text=True)
    return r.returncode, r.stdout


def crlf(lines):
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


SNAP = ["@echo off", "set a=1", "call :one", "goto :eof", "", ":one", "echo one", "exit /b", "", "rem ---- hints ----", "echo hint", "::TIP~first", "::TIP~second"]
E1 = ["@echo off", "set a=2", "call :one", "goto :eof", "", ":one", "echo one", "exit /b", "", ":alpha", "echo alpha", "exit /b", "", "rem ---- hints ----", "echo hint", "::TIP~first", "::TIP~second", "::A~row1", "::A~row2"]
E2 = ["@echo off", "set a=1", "call :one", "goto :eof", "", ":one", "echo one", "exit /b", "", ":beta", "echo beta", "exit /b", "", "rem ---- hints ----", "echo hint", "::TIP~first", "::TIP~second", "::B~row1"]
E3 = ["@echo off", "set a=3", "call :one", "goto :eof", "", ":one", "echo one", "exit /b", "", "rem ---- hints ----", "echo hint", "::TIP~first", "::TIP~second"]

with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    snap, e1, e2, e3, master = d / "snap.cmd", d / "e1.cmd", d / "e2.cmd", d / "e3.cmd", d / "master.cmd"
    snap.write_bytes(crlf(SNAP)); e1.write_bytes(crlf(E1)); e2.write_bytes(crlf(E2)); e3.write_bytes(crlf(E3))
    master.write_bytes(crlf(SNAP))

    rc, out = run(snap, e1, master, "--apply")
    check(rc == 0, "bundle 1 did not land: rc=%d\n%s" % (rc, out))
    check("fallback" not in out, "bundle 1 needed a fallback it should not need:\n" + out)
    got = master.read_bytes()
    check(got == crlf(E1), "bundle 1 result differs from the edited file:\n" + got.decode("ascii", "replace"))
    check(b"\n" not in got.replace(b"\r\n", b""), "CRLF was not kept")

    before = master.read_bytes()
    rc, out = run(snap, e2, master, "--apply")
    check(rc == 1, "bundle 2 landed without a fallback (rc=%d) although its anchors are gone:\n%s" % (rc, out))
    check(master.read_bytes() == before, "a refused run changed the master")

    rc, out = run(snap, e2, master, "--apply", "--insert-fallback")
    check(rc == 0, "bundle 2 did not land with the fallback: rc=%d\n%s" % (rc, out))
    lines = master.read_bytes().decode("ascii").split("\r\n")
    check(lines[1] == "set a=2", "bundle 1's in-place change was lost: " + lines[1])
    missing = [w for w in (":alpha", ":beta", "::A~row1", "::A~row2", "::B~row1", "rem ---- hints ----") if w not in lines]
    check(not missing, "missing after both bundles: %s\n%s" % (missing, out))
    if not missing:
        hdr = lines.index("rem ---- hints ----")
        check(lines.index(":alpha") < hdr and lines.index(":beta") < hdr, "a routine landed after the header block")
        check(lines[-2] == "::B~row1" and lines[-1] == "", "bundle 2's rows are not at the end: " + repr(lines[-3:]))
        check(lines.index("::A~row2") < lines.index("::B~row1"), "bundle 1's rows no longer precede bundle 2's")

    before = master.read_bytes()
    for extra in ((), ("--insert-fallback",)):
        rc, out = run(snap, e3, master, "--apply", *extra)
        check(rc == 1, "an in-place change with a stale anchor was applied (%s): rc=%d\n%s" % (extra, rc, out))
        check(master.read_bytes() == before, "a refused in-place change altered the master (%s)" % (extra,))

if fails:
    print("FAIL test_apply_diff:")
    for m in fails:
        print("  -", m)
    sys.exit(1)
print("PASS test_apply_diff: anchored hunks land, stale in-place anchors are refused, insertion fallbacks place routines and rows")
