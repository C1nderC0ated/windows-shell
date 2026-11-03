#!/usr/bin/env python3
"""
Regression guard for scripts/build_runner.py (trimmed harness runner).

A synthetic BOM + LF harness with three `# N.` tests, a helper block between tests 2 and 3, and a summary
block. Asserts, in a temporary folder:

  * tests [1, 3] plus an extra file: the header, the helper block, tests 1 and 3, the extra block and the
    summary are there, test 2 is not, the BOM is kept and no CR appears;
  * --all with no extra reproduces the harness byte for byte;
  * an unknown test number exits 1 and writes nothing;
  * a harness without the helper block still builds (the note says so).

Run:  python tests/test_build_runner.py
Exit: 0 = pass, 1 = a regression.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "scripts" / "build_runner.py"
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


def run(*args):
    r = subprocess.run([sys.executable, "-I", str(TOOL), *map(str, args)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


HARNESS = ["# synthetic harness", "param([string]$Root)", "function Invoke-Test { param($n, $b) & $b }", "",
           "# 1. first", "Invoke-Test 'one' { 'ONE' }", "",
           "# 2. second", "Invoke-Test 'two' { 'TWO' }", "",
           "function Get-WorkerPayload { 'wp' }", "$script:FakeNone = @'", "fake exe", "'@", "",
           "# 3. third", "Invoke-Test 'three' { 'THREE' }", "",
           "# ---- summary ----", "Write-Host done", ""]
EXTRA = ["# 901. extra", "Invoke-Test 'extra' { 'EXTRA' }", ""]

with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    h = d / "Run-Tests.ps1"
    h.write_bytes(b"\xef\xbb\xbf" + "\n".join(HARNESS).encode("ascii"))
    e = d / "tests_new.ps1"
    e.write_bytes(b"\xef\xbb\xbf" + "\n".join(EXTRA).encode("ascii"))

    out1 = d / "trim.ps1"
    rc, log = run(h, out1, "--extra", e, 1, 3)
    check(rc == 0, "trimmed build failed: %d %s" % (rc, log))
    if out1.exists():
        raw = out1.read_bytes()
        check(raw.startswith(b"\xef\xbb\xbf"), "BOM lost")
        check(b"\r" not in raw, "a CR crept in")
        body = raw.decode("utf-8-sig")
        for want in ("param([string]$Root)", "function Get-WorkerPayload", "fake exe", "# 1. first", "# 3. third", "# 901. extra", "# ---- summary ----", "Write-Host done"):
            check(want in body, "missing in the trimmed runner: " + want)
        check("# 2. second" not in body and "'TWO'" not in body, "test 2 was not trimmed away")
        check(body.index("# 1. first") < body.index("# 3. third") < body.index("# 901. extra") < body.index("# ---- summary"), "blocks out of order")

    out2 = d / "all.ps1"
    rc, log = run(h, out2, "--all")
    check(rc == 0 and out2.read_bytes() == h.read_bytes(), "--all does not reproduce the harness: rc=%d %s" % (rc, log))

    out3 = d / "bad.ps1"
    rc, log = run(h, out3, 9)
    check(rc == 1 and not out3.exists(), "an unknown test number did not fail cleanly: rc=%d exists=%s" % (rc, out3.exists()))

    h2 = d / "NoHelper.ps1"
    h2.write_bytes(b"\xef\xbb\xbf" + "\n".join([l for l in HARNESS if l not in ("function Get-WorkerPayload { 'wp' }", "$script:FakeNone = @'", "fake exe", "'@")]).encode("ascii"))
    out4 = d / "nohelper.ps1"
    rc, log = run(h2, out4, 1)
    check(rc == 0 and "no helper block" in log and "# 1. first" in out4.read_bytes().decode("utf-8-sig"), "a harness without the helper block did not build: rc=%d %s" % (rc, log))

if fails:
    print("FAIL test_build_runner:")
    for m in fails:
        print("  -", m)
    sys.exit(1)
print("PASS test_build_runner: trimmed runner keeps header, helper, chosen and extra tests, summary and bytes; --all is identity; unknown numbers fail")
