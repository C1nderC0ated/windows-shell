#!/usr/bin/env python3
"""
Regression guard for extract_ps.py on a whole PowerShell script (.ps1, .psm1).

Runs extract_ps.py against ps1_regression.ps1 and asserts the EXACT sets, both directions:
ps-alias-function on every line holding MUSTFLAG-ALIAS, ps-index-in-call on every line holding
MUSTFLAG-INDEX, ps-not-in-51 on every line holding MUSTFLAG-NOT51, ps-51-differs on every line
holding MUSTFLAG-DIFF51, and none of them on any other line. The SAFE twins look like the traps
but are not code or not an alias: strings, here-strings, comments, a wildcard, the ? alias of
Where-Object, a Verb-Noun or prefixed name, prose, and the 5.1 forms of the 6/7 code.

Also asserts:

  * the same script with a UTF-8 BOM, saved as UTF-16, and named .psm1 gives the same result;
  * a script that says #Requires -Version 7 gets no ps-not-in-51 or ps-51-differs but still
    ps-alias-function;
  * a keyword that ends its line, with the name on the next, is a definition (5.1 parses it so);
  * a script that checks $PSVersionTable may read $IsWindows, one that sets UseShellExecute =
    $false may redirect, one that defines Get-Uptime may call it, and a comment that names
    function Join-String does not define it;
  * a clean script exits 0 with nothing reported;
  * the alias table (scripts/ps51_aliases.txt) lists every name once, in lower case, each with a
    Verb-Noun command, Remove-Item's aliases and Microsoft.PowerShell.Management's five among them;
    on Windows, every alias a fresh powershell -NoProfile has (after Test-Path has loaded
    Microsoft.PowerShell.Management) is in the table with the same command.

Run:  python tests/test_ps1_regression.py
Exit: 0 = pass, 1 = a detection regression or a new false positive.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
TOOL = SCRIPTS / "extract_ps.py"
TABLE = SCRIPTS / "ps51_aliases.txt"
FIXTURE = HERE / "ps1_regression.ps1"
CODES = {"ps-alias-function": "MUSTFLAG-ALIAS", "ps-index-in-call": "MUSTFLAG-INDEX",
         "ps-not-in-51": "MUSTFLAG-NOT51", "ps-51-differs": "MUSTFLAG-DIFF51"}
fails = []


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  " + str(info)[:300]))
    if not cond:
        fails.append(name)


def run(path):
    r = subprocess.run([sys.executable, "-B", str(TOOL), str(path), "--json"], capture_output=True, text=True)
    try:
        data = json.loads(r.stdout)
    except ValueError:
        return r.returncode, {}, {c: set() for c in CODES}
    got = {c: set() for c in CODES}
    for s in data.get("snippets", []):
        for p in s["problems"]:
            code = p.split(":", 1)[0]
            if code in got:
                got[code].add(s["line"])
    return r.returncode, data, got


for p in (TOOL, TABLE, FIXTURE):
    if not p.exists():
        print("FAIL: missing", p)
        sys.exit(1)

raw = FIXTURE.read_bytes()
check("the fixture is CRLF throughout and has no BOM", raw.count(b"\r\n") == raw.count(b"\n") and raw[:1] == b"#")
lines = raw.decode("ascii").split("\r\n")
expect = {c: {i for i, ln in enumerate(lines, 1) if tok in ln and not ln.lstrip().startswith("#")}
          for c, tok in CODES.items()}
check("the fixture has MUSTFLAG lines for all four codes", all(expect.values()), expect)
rc, data, got = run(FIXTURE)
check("the fixture is read as one script", data.get("mode") == "script", data.get("mode"))
check("the fixture exits 1 (it has problems)", rc == 1, rc)
for code in CODES:
    check(f"{code} on exactly the {CODES[code]} lines", got[code] == expect[code],
          f"missed {sorted(expect[code] - got[code])}, false {sorted(got[code] - expect[code])}")
spots = [(s["line"], p.split(": ", 1)[1].split(" inside ", 1)[0]) for s in data.get("snippets", [])
         for p in s["problems"] if p.startswith("ps-index-in-call")]
check("ps-index-in-call quotes each lookup as its line has it", spots and all(
      spot and spot.startswith("$") and spot in lines[n - 1] for n, spot in spots), spots)

work = Path(tempfile.mkdtemp(prefix="ps1_regression_"))
try:
    variants = {"with a UTF-8 BOM": ("bom.ps1", b"\xef\xbb\xbf" + raw),
                "saved as UTF-16": ("utf16.ps1", raw.decode("ascii").encode("utf-16")),
                "named .psm1": ("module.psm1", raw)}
    for label, (name, data_bytes) in variants.items():
        (work / name).write_bytes(data_bytes)
        _, _, g = run(work / name)
        check(f"the fixture {label} gives the same result", g == got, {c: sorted(g[c] ^ got[c]) for c in CODES})

    req = work / "requires7.ps1"
    req.write_bytes(b"#Requires -Version 7.2\r\n$v = $null ?? 1\r\nfunction rd { 1 }\r\nStart-Sleep 0.5\r\n")
    rc7, _, g7 = run(req)
    check("#Requires -Version 7: no ps-not-in-51 or ps-51-differs, ps-alias-function still on line 3",
          not g7["ps-not-in-51"] and not g7["ps-51-differs"] and g7["ps-alias-function"] == {3} and rc7 == 1,
          (rc7, g7))
    guarded = {
        "a script that checks $PSVersionTable may read $IsWindows":
            b"$win = if ($PSVersionTable.PSVersion.Major -ge 6) { $IsWindows } else { $true }\r\n",
        "UseShellExecute = $false lets a script redirect":
            b"$psi.UseShellExecute = $false\r\n$psi.RedirectStandardOutput = $true\r\n",
        "a script that defines Get-Uptime may call it": b"function Get-Uptime { 1 }\r\n$u = Get-Uptime\r\n",
    }
    for n, (label, body) in enumerate(guarded.items()):
        (work / f"guarded{n}.ps1").write_bytes(body)
        rcg, dg, _ = run(work / f"guarded{n}.ps1")
        check(label, rcg == 0 and dg.get("count") == 0, (rcg, dg))
    named = work / "named.ps1"
    named.write_bytes(b"# function Join-String is not defined here\r\n$j = 1, 2 | Join-String\r\n")
    _, _, gn = run(named)
    check("a comment that names function Join-String does not define it", gn["ps-not-in-51"] == {2}, gn)
    multi = work / "multi.ps1"   # a command's parameters on its continued lines are its own
    multi.write_bytes(b"$top = $list | Sort-Object `\r\n    -Top 3\r\n$r = Invoke-WebRequest -Uri $u `\r\n    -OutFile $f\r\n")
    _, _, gm = run(multi)
    check("a parameter on a continued line counts: -Top reported on line 1, -OutFile seen on line 3",
          gm["ps-not-in-51"] == {1} and not gm["ps-51-differs"], gm)
    told = {
        "$PSDefaultParameterValues gives a parameter to every call":
            b"$PSDefaultParameterValues['Invoke-WebRequest:UseBasicParsing'] = $true\r\n"
            b"$PSDefaultParameterValues['*:Encoding'] = 'UTF8'\r\n"
            b"$r = Invoke-WebRequest -Uri $u\r\n$c = Get-Content $p -Raw | ConvertFrom-Json\r\n",
        "a 7-only command the script probes with Get-Command first":
            b"if (Get-Command Remove-Service -ErrorAction SilentlyContinue) { Remove-Service -Name x } else { sc.exe delete x }\r\n",
    }
    for n, (label, body) in enumerate(told.items()):
        (work / f"told{n}.ps1").write_bytes(body)
        rct, dt, _ = run(work / f"told{n}.ps1")
        check(label, rct == 0 and dt.get("count") == 0, (rct, dt))
    lookalike = work / "lookalike.ps1"   # re's (?i) alone would take U+017F for s; no name lookup knows that
    lookalike.write_bytes(b"\xef\xbb\xbf" + "$x = $l | \u017fort -Top 3\r\n".encode("utf-8"))
    rcl2, dl2, _ = run(lookalike)
    check("a Unicode look-alike of a cmdlet name is no crash", rcl2 in (0, 1) and dl2.get("mode") == "script", (rcl2, dl2))
    cyr = work / "cyr.cmd"   # text mode to a pipe in the ANSI code page: the documented --show run
    cyr.write_bytes("@echo off\r\npowershell -NoProfile -Command \"Write-Host '\u0413\u043e\u0442\u043e\u0432\u043e'\"\r\n"
                    .encode("utf-8"))
    rtx = subprocess.run([sys.executable, "-B", str(TOOL), str(cyr), "--show"], capture_output=True,
                         env=dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0"))
    check("text output a pipe's code page cannot hold is no crash",
          rtx.returncode == 0 and b"Traceback" not in rtx.stderr, (rtx.returncode, rtx.stderr[-300:]))
    bare = work / "bare.ps1"   # 5.1 takes the name on the line after a bare keyword
    bare.write_bytes(b"Write-Output 1\r\nfunction\r\nrd { 'x' }\r\n")
    _, _, gb = run(bare)
    check("a keyword that ends its line, the name on the next: ps-alias-function on line 2",
          gb["ps-alias-function"] == {2}, gb)
    chain = work / "chain.ps1"   # a line may end in && in 7; that is no trailing & as well
    chain.write_bytes(b"Get-Item . &&\r\n    Write-Output 'ok'\r\n")
    _, dch, _ = run(chain)
    probs = [p for s in dch.get("snippets", []) for p in s["problems"]]
    check("a && that ends a line is reported once, as &&", len(probs) == 1 and "&& is PowerShell 7" in probs[0], probs)
    core = work / "core.ps1"
    core.write_bytes(b"#Requires -PSEdition Core\r\n$v = $null ?? 1\r\n")
    rce, dce, _ = run(core)
    check("#Requires -PSEdition Core: no ps-not-in-51", rce == 0 and dce.get("count") == 0, (rce, dce))
    oneliner = work / "curly.cmd"   # a curly-quoted string inside a cmd one-liner is a string too
    oneliner.write_bytes("@echo off\r\npowershell -NoProfile -Command \"Write-Output \u201ca && b ?? c\u201d\"\r\n".encode("utf-8"))
    rcl, dcl, gcl = run(oneliner)
    check("a curly-quoted string in a one-liner is not code", dcl.get("mode") == "one-liners" and dcl.get("count") == 1
          and not gcl["ps-not-in-51"], (rcl, dcl))
    clean = work / "clean.ps1"
    clean.write_bytes(b"function Read-TextFile($p) { [IO.File]::ReadAllText($p) }\r\nRead-TextFile $args[0]\r\n")
    rcc, dc, _ = run(clean)
    check("a clean script exits 0 with nothing reported", rcc == 0 and dc.get("count") == 0, (rcc, dc))
    curly = work / "curly.ps1"   # PowerShell reads curly quotes as quotes; the BOM makes 5.1 read UTF-8
    curly.write_bytes(b"\xef\xbb\xbf" + "Write-Host \u2018Press Y && Enter\u2019\r\nWrite-Host \u201cA ?? B\u201d\r\n".encode("utf-8"))
    rcq, dq, _ = run(curly)
    check("curly-quoted strings are not code", rcq == 0 and dq.get("count") == 0, (rcq, dq))
    own = work / "ownjoin.ps1"
    own.write_bytes(b"function Join-String { $input -join ',' }\r\n$j = 1, 2 | Join-String\r\n")
    rco, do, _ = run(own)
    check("a script that defines its own Join-String may call it", rco == 0 and do.get("count") == 0, (rco, do))
finally:
    shutil.rmtree(work, ignore_errors=True)

rows = [l.split() for l in TABLE.read_text(encoding="ascii").splitlines() if l.strip() and not l.startswith("#")]
names = [r[0] for r in rows]
table = {r[0]: r[1] for r in rows}
modules = {r[0]: (r[2] if len(r) > 2 else "") for r in rows}
check("the table rows have a name, a command and at most a module", all(len(r) in (2, 3) for r in rows))
check("the table lists every name once", len(names) == len(set(names)),
      sorted({n for n in names if names.count(n) > 1}))
check("the table names are lower case", all(n == n.lower() for n in names))
OTHER = {"ise": "powershell_ise.exe", "man": "help", "md": "mkdir"}   # a program and two functions
odd = {n: c for n, c in table.items() if not re.fullmatch(r"[A-Z][A-Za-z]+-[A-Za-z0-9]+", c)}
check("every command is Verb-Noun but the program and two functions 5.1 ships", odd == OTHER, odd)
check("Remove-Item's aliases are there", all(table.get(n) == "Remove-Item" for n in "rd ri rm rmdir del erase".split()))
check("Microsoft.PowerShell.Management's five are there with their module",
      all(modules.get(n) == "Microsoft.PowerShell.Management" for n in "gcb gin gtz scb stz".split()))
check("Microsoft.PowerShell.Utility's two are there with their module (Get-Alias itself loads it)",
      all(modules.get(n) == "Microsoft.PowerShell.Utility" for n in ("cfs", "fhx")))
check("% and ? are left out", "%" not in table and "?" not in table)

ps = shutil.which("powershell") if os.name == "nt" else None
if not ps:
    print("SKIP the live check: no Windows PowerShell on this machine")
else:
    cmd = ("$null = Test-Path -LiteralPath $PSHOME; foreach ($a in @(Get-Alias)) "
           "{ $a.Name.ToLower() + ' ' + $a.ReferencedCommand.Name }")
    r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True, timeout=120)
    live = dict(l.split(" ", 1) for l in r.stdout.splitlines() if " " in l)
    live = {n: c for n, c in live.items() if n not in ("%", "?")}
    missing = sorted(n for n in live if n not in table)
    differ = sorted(n for n in live if n in table and live[n].lower() != table[n].lower())
    check("every alias of a fresh powershell -NoProfile is in the table, same command (%d)" % len(live),
          len(live) > 100 and not missing and not differ, f"missing {missing}, differ {differ}")

print("FAILURES:", len(fails))
sys.exit(1 if fails else 0)
