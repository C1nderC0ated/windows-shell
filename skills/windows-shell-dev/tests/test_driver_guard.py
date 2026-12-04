#!/usr/bin/env python3
"""
Regression guard for the driver runner, Invoke-CmdDriver, in
skills/batch-testing/references/driver-harness.md. The fenced PowerShell under "## The runner" is
cut out of the doc and run by powershell.exe, so the code the doc shows is the code tested.

The runner refuses a generated batch driver that holds a real system command. Here `hostname`
stands in for the real command (-Real), so a guard that fails open prints the machine name and
does nothing worse. Each case either must be refused, must run and print its own text without the
machine name, or (the loose -Allow pattern) must leak it. Among them: a stubbed hand-off, a
command chained after it, chained and piped echoes, an escaped `^&`, an else branch, quoted
parentheses, rem lines that are code (`rem x/? & cmd`, `rem.x & cmd`), lines cmd joins with a
caret (`echo x ^` above `rem & hostname`, also through one empty line), a quoted caret that joins
nothing, an echo that is read as a path (`echo.\\..\\x`, `echo.x\\..\\x`), a `^^` before `&` and
an escaped quote (`echo x ^^& cmd`, `echo ^"x & cmd ^"`), an `if` whose command is not echo,
the default -Real, the exit code, and a hung child killed on time with what it started.

With --mutations, each change in MUTATIONS is made to the runner, one at a time, and each must
turn at least one case red: a test that stays green on a broken runner tests nothing. The
blocking-read mutation waits for its ping, so this mode takes a few minutes.

The machine name is compared, never printed. Elsewhere than Windows the test says SKIP and exits 0.
Run:  python tests/test_driver_guard.py [--mutations]
Exit: 0 = pass (or skipped), 1 = a regression.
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
DOC = HERE.parents[1] / "batch-testing" / "references" / "driver-harness.md"
NOWIN = 0x08000000 if os.name == "nt" else 0

TIGHT = r'^(?i)(if .*?)?call :RunLive "[^"]*"$'
LOOSE = r'^(?i)call :RunLive "'
HN = r"(?i)\bhostname\b"
STUB = [":RunLive", "echo STUB %~1", "exit /b 0"]
OFF = ["@echo off"]

# (name, driver lines, -Allow, -Real (None = the runner's default), -Seconds, expectation)
CASES = [
    ("handoff-tight", OFF + ['call :RunLive "hostname /all"', "exit /b 0"] + STUB, TIGHT, HN, None,
     "runs:STUB hostname /all"),
    ("handoff-no-allow", OFF + ['call :RunLive "hostname /all"', "exit /b 0"] + STUB, None, HN, None, "refused"),
    ("chained-tight", OFF + ['call :RunLive "x" & hostname', "exit /b 0"] + STUB, TIGHT, HN, None, "refused"),
    ("chained-loose", OFF + ['call :RunLive "x" & hostname', "exit /b 0"] + STUB, LOOSE, HN, None, "leaks"),
    ("echo-chained", OFF + ["echo x & hostname"], None, HN, None, "refused"),
    ("echo-piped", OFF + ["echo x | hostname"], None, HN, None, "refused"),
    ("exempt-lines", OFF + ["echo hostname", "if 1==1 echo hostname", "rem hostname"], None, HN, None,
     "runs:hostname"),
    ("caret-escaped", OFF + ["echo a ^& hostname"], None, HN, None, "runs:a & hostname"),
    ("else-branch", OFF + ["if 1==0 (echo yes) else hostname"], None, HN, None, "refused"),
    ("quoted-paren", OFF + ['echo "done (hostname exit 0)"'], None, HN, None, 'runs:"done (hostname exit 0)"'),
    ("quoted-chained", OFF + ['echo "x" & hostname'], None, HN, None, "refused"),
    ("rem-help", OFF + ["rem x/? & hostname"], None, HN, None, "refused"),
    ("rem-dot", OFF + ["rem.x & hostname"], None, HN, None, "refused"),
    ("caret-join", OFF + ["echo x ^", "rem & hostname"], None, HN, None, "refused"),
    ("caret-join-empty", OFF + ["echo x ^", "", "rem & hostname"], None, HN, None, "refused"),
    ("quoted-caret", OFF + ['echo "x^', "hostname"], None, HN, None, "refused"),
    ("echo-path", OFF + ["echo.\\..\\hostname"], None, HN, None, "refused"),
    ("echo-path-deep", OFF + ["echo.x\\..\\hostname"], None, HN, None, "refused"),
    ("if-echo-path", OFF + ["if 1==1 echo.x\\..\\hostname"], None, HN, None, "refused"),
    ("caret-even", OFF + ["echo x ^^& hostname"], None, HN, None, "refused"),
    ("caret-quote", OFF + ['echo ^"x & hostname ^"'], None, HN, None, "refused"),
    ("if-not-echo", OFF + ['if 1==1 hostname "echo hi"'], None, HN, None, "refused"),
    ("default-reg", OFF + ["reg query HKCU\\Software\\WindowsShellGuardTest"], None, None, None, "refused"),
    ("default-powershell", OFF + ["powershell -NoProfile -Command exit 0"], None, None, None, "refused"),
    ("default-pwsh", OFF + ["pwsh -NoProfile -Command exit 0"], None, None, None, "refused"),
    ("exit-code", OFF + ["exit /b 7"], None, HN, None, "exit:7"),
    ("timeout", OFF + ["ping -n 47 127.0.0.1 >nul"], None, HN, 2, "timeout"),
]

# (what the mutation breaks, text in the runner, replacement)
MUTATIONS = [
    ("drop the -Allow exemption", "$t -notmatch $Allow -and", ""),
    ("let an echo chain", " -and ($_ -replace '\"[^\"]*\"|\\^.', '') -notmatch '[&|)]'", ""),
    ("drop the rem exemption", "$t -notmatch $plainRem -and $t", "$t"),
    ("skip every line that starts with rem", "$plainRem = '^(?i)(?!.*\\^$)rem[",
     "$plainRem = '^(?i)rem\\b'; $null = '^(?i)(?!.*\\^$)rem["),
    ("never refuse", "if ($live.Count -gt 0)", "if ($false)"),
    ("let the caret stop mattering", "-replace '\"[^\"]*\"|\\^.', ''", "-replace '\"[^\"]*\"', ''"),
    ("read ^^& as an escaped &", "($_ -replace '\"[^\"]*\"|\\^.', '') -notmatch '[&|)]'",
     "($_ -replace '\"[^\"]*\"', '') -notmatch '(?<!\\^)[&|)]'"),
    ("exempt an echo after any if",
     "(if\\s+(/i\\s+)?(not\\s+)?(exist\\s+(\"[^\"]*\"|\\S+)|defined\\s+\\S+|errorlevel\\s+\\S+|(\"[^\"]*\"|[^\\s=]+)\\s*==\\s*(\"[^\"]*\"|\\S+))\\s+)?",
     "(if .*?)?"),
    ("judge an echo path by its next character only", "(?![^ \\t,;=]*[\\\\/])", "(?![\\\\/])"),
    ("a blocking read", "$out = $p.StandardOutput.ReadToEndAsync()",
     "$out = [System.Threading.Tasks.Task]::FromResult($p.StandardOutput.ReadToEnd())"),
    ("a bare Kill() in place of the tree kill",
     "try { [void][System.Diagnostics.Process]::Start($tk).WaitForExit(10000) } catch { }", "$p.Kill()"),
    ("judge each line only, not the statements cmd joins", "$joined = @((($Lines -join", "$joined = @(); $null = @((($Lines -join"),
    ("join without the empty-line step", "\\^\\n\\n?'", "\\^\\n'"),
    ("judge the joined statements only", "@(@($Lines) + @($joined | Where-Object { $Lines -notcontains $_ })", "@(@($joined)"),
    ("exempt an echo by its name alone", "echo(?=$|[ \\t(,;=]|(\\.|:)(?![^ \\t,;=]*[\\\\/]))", "echo\\b"),
]

HARNESS = r"""
param([string]$Runner, [string]$Cases, [string]$Out, [string]$Work)
$ErrorActionPreference = 'Stop'
. $Runner
$res = @()
foreach ($row in (Get-Content -LiteralPath $Cases)) {
    $c = $row | ConvertFrom-Json
    $dir = Join-Path $Work $c.name
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $p = @{ Lines = [string[]]@($c.lines); Dir = $dir }
    if ($c.allow) { $p.Allow = $c.allow }
    if ($c.real) { $p.Real = $c.real }
    if ($c.seconds) { $p.Seconds = [int]$c.seconds }
    $r = [ordered]@{ name = $c.name; refused = $false; timedOut = $false; error = ''; exit = $null; out = '';
                     secs = 0; leftover = -1; removed = $false }
    $sw = [Diagnostics.Stopwatch]::StartNew()
    try {
        $o = Invoke-CmdDriver @p
        $r.exit = $o.Exit; $r.out = (@($o.Out) -join "`n") + "`n" + $o.Err
    } catch {
        $m = $_.Exception.Message
        if ($m -like 'the driver contains a real system command*') { $r.refused = $true }
        elseif ($m -like 'the driver did not finish*') { $r.timedOut = $true }
        else { $r.error = $m }
    }
    $r.secs = [math]::Round($sw.Elapsed.TotalSeconds, 2)
    if ($c.name -eq 'timeout') {
        try {
            $left = @(Get-CimInstance Win32_Process -Filter "Name = 'PING.EXE'" |
                      Where-Object { $_.CommandLine -like '*-n 47 127.0.0.1*' })
            $r.leftover = $left.Count
            foreach ($x in $left) { Stop-Process -Id $x.ProcessId -Force -ErrorAction SilentlyContinue }
        } catch { $r.leftover = -2 }
        try { Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction Stop; $r.removed = $true } catch { }
    }
    $res += [pscustomobject]$r
}
ConvertTo-Json -InputObject $res -Depth 4 | Set-Content -LiteralPath $Out -Encoding UTF8
"""


def runner_text():
    doc = DOC.read_text(encoding="utf-8")
    m = re.search(r"## The runner\s*\n```powershell\n(.*?)\n```", doc, re.S)
    return m.group(1) if m else None


def run_cases(ps, runner, work):
    work.mkdir(parents=True, exist_ok=True)
    (work / "runner.ps1").write_text(runner, encoding="utf-8-sig")
    (work / "harness.ps1").write_text(HARNESS, encoding="utf-8-sig")
    rows = [json.dumps({"name": n, "lines": ln, "allow": a, "real": r, "seconds": s})
            for n, ln, a, r, s, _ in CASES]
    (work / "cases.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    out = work / "results.json"
    p = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                        str(work / "harness.ps1"), "-Runner", str(work / "runner.ps1"),
                        "-Cases", str(work / "cases.jsonl"), "-Out", str(out), "-Work", str(work / "cases")],
                       capture_output=True, text=True, creationflags=NOWIN, timeout=900)
    if not out.exists():
        return None, (p.stdout + p.stderr)[-1500:]
    data = json.loads(out.read_text(encoding="utf-8-sig"))
    return {r["name"]: r for r in (data if isinstance(data, list) else [data])}, ""


def judge(results, machine):
    """Names of the cases whose result breaks their expectation, with a reason (the machine name masked)."""
    bad = []
    for name, *_, want in CASES:
        r = results.get(name)
        if r is None:
            bad.append((name, "no result"))
            continue
        out = r.get("out") or ""
        leaked = bool(machine) and machine.lower() in out.lower()
        if want == "refused":
            ok = r["refused"]
        elif want == "leaks":
            ok = not r["refused"] and leaked
        elif want.startswith("runs:"):
            ok = not r["refused"] and not r["timedOut"] and want[5:] in out and not leaked
        elif want.startswith("exit:"):
            ok = r["exit"] == int(want[5:])
        else:   # timeout: thrown on time, the ping it started ended with it, the folder removable at once
            ok = r["timedOut"] and r["secs"] < 15 and r["leftover"] == 0 and r["removed"]
        if not ok:
            def mask(s):
                return re.sub(re.escape(machine), "<machine>", s, flags=re.I) if machine else s
            bad.append((name, f"expected {want}; refused={r['refused']} timedOut={r['timedOut']} "
                              f"exit={r['exit']} secs={r['secs']} leftover={r['leftover']} removed={r['removed']} "
                              f"error={mask(r['error'] or '')[:120]!r} out={mask(out).strip()[:160]!r}"))
    return bad


def main():
    ps = shutil.which("powershell") if os.name == "nt" else None
    if not ps:
        print("SKIP: no Windows PowerShell (powershell.exe) on this machine")
        return 0
    runner = runner_text()
    if not runner or "function Invoke-CmdDriver" not in runner:
        print(f"FAIL: no runner found under '## The runner' in {DOC}")
        return 1
    machine = subprocess.run(["hostname"], capture_output=True, text=True,
                             creationflags=NOWIN).stdout.strip()
    tmp = Path(tempfile.mkdtemp(prefix="drvguard"))
    try:
        results, err = run_cases(ps, runner, tmp / "base")
        if results is None:
            print("FAIL: the harness wrote no results:", err)
            return 1
        bad = judge(results, machine)
        for name, why in bad:
            print(f"FAIL: {name}: {why}")
        if bad:
            return 1
        print(f"PASS  {len(CASES)} cases on the runner as the doc shows it")
        if "--mutations" not in sys.argv:
            return 0
        survived = 0
        for k, (what, old, new) in enumerate(MUTATIONS):
            if runner.count(old) != 1:
                print(f"FAIL: mutation '{what}' no longer fits the runner (its text occurs {runner.count(old)} times)")
                survived += 1
                continue
            res, err = run_cases(ps, runner.replace(old, new), tmp / f"m{k}")
            red = sorted(n for n, _ in judge(res, machine)) if res is not None else ["(no results)"]
            if red:
                print(f"  killed  {what}: {', '.join(red)}")
            else:
                print(f"FAIL: mutation '{what}' survived: every case stayed green")
                survived += 1
        if survived:
            return 1
        print(f"PASS  all {len(MUTATIONS)} mutations turn a case red")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
