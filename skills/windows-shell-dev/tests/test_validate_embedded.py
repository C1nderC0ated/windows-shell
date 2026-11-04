#!/usr/bin/env python3
"""
Regression guard for scripts/Validate-Embedded.ps1, run the way the skills say: by powershell.exe
(Windows PowerShell 5.1) on a .cmd that holds one-liners.

Asserts:

  * every one-liner is found, its program being the last powershell or pwsh word before -Command:
    a bare powershell, powershell.exe by a quoted full path, pwsh, pwsh by a full path under a
    folder named PowerShell, a powershell after a quoted path to pwsh, a pwsh after a window title;
  * a powershell one-liner with PowerShell 7 syntax is BAD and makes the exit code 1, while a pwsh
    one-liner with the same syntax is parsed but not counted, since PowerShell 7 runs it, and the
    summary then says so instead of calling everything valid;
  * a missing file or -Harness exits 2.

Elsewhere than Windows the test says SKIP and exits 0.

Run:  python tests/test_validate_embedded.py
Exit: 0 = pass (or skipped), 1 = a regression.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "scripts" / "Validate-Embedded.ps1"
fails = []


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  " + str(info)[:400]))
    if not cond:
        fails.append(name)


ps = shutil.which("powershell") if os.name == "nt" else None
if not ps:
    print("SKIP: no Windows PowerShell (powershell.exe) on this machine")
    sys.exit(0)


def run(cmd_file):
    r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(TOOL),
                        "-CmdFile", str(cmd_file)], capture_output=True, timeout=120)
    return r.returncode, r.stdout.decode("utf-8", "replace")


ONE_LINERS = [   # the program is the last powershell or pwsh word before -Command
    ('powershell -NoProfile -Command "Write-Output 1"', "OK "),
    ('"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -NoProfile -Command "Write-Output 2"', "OK "),
    ('powershell -NoProfile -Command "$v = $env:TOOL_X ?? 1"', "BAD"),
    ('pwsh -NoProfile -Command "$v = $env:TOOL_X ?? 1"', "7  "),
    ('C:\\PROGRA~1\\PowerShell\\7\\pwsh.exe -NoProfile -Command "$v = $env:TOOL_X ?? 1"', "7  "),
    ('if not exist "%ProgramFiles%\\PowerShell\\7\\pwsh.exe" powershell -NoProfile -Command "$v = $env:TOOL_X ?? 1"', "BAD"),
    ('start "PowerShell" pwsh -NoExit -Command "$v = $env:TOOL_X ?? 1"', "7  "),
]
work = Path(tempfile.mkdtemp(prefix="validate_embedded_"))
try:
    mixed = work / "mixed.cmd"   # the last line is another program in a folder named PowerShell: not found
    mixed.write_bytes(("@echo off\r\n" + "".join(line + "\r\n" for line, _ in ONE_LINERS)
                       + '%ProgramData%\\PowerShell\\setup.exe -c "a ?? b"\r\n').encode("ascii"))
    rc, out = run(mixed)
    check(f"all {len(ONE_LINERS)} one-liners are found", f"Found {len(ONE_LINERS)} embedded PowerShell" in out, out)
    marks = re.findall(r"\[(OK |BAD|7  )\] snippet #(\d+)", out)
    check("each one-liner gets its mark: a pwsh line (also by its path, after a title naming PowerShell) is not "
          "counted, a powershell line after a path naming pwsh is", [m for m, _ in marks] == [want for _, want in ONE_LINERS], marks)
    check("the two BAD lines make the exit code 1", rc == 1 and "FAILED: 2 problem(s)" in out, (rc, out[-300:]))

    clean = work / "clean.cmd"
    clean.write_bytes(("@echo off\r\n" + ONE_LINERS[0][0] + "\r\n" + ONE_LINERS[3][0] + "\r\n").encode("ascii"))
    rc, out = run(clean)
    check("a file whose only 7 syntax is on a pwsh line exits 0 and says that line was not judged",
          rc == 0 and "1 pwsh one-liner(s) not judged" in out and "All embedded PowerShell valid" not in out, (rc, out[-300:]))
    rc, out = run(work / "missing.cmd")
    check("a missing file exits 2", rc == 2, (rc, out[-300:]))
    r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(TOOL),
                        "-CmdFile", str(clean), "-Harness", str(work / "missing.ps1")], capture_output=True, timeout=120)
    check("a missing -Harness exits 2", r.returncode == 2, r.returncode)
finally:
    shutil.rmtree(work, ignore_errors=True)

print("FAILURES:", len(fails))
sys.exit(1 if fails else 0)
