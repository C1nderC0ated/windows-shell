# Driving a routine in a child cmd without running the real thing

A static test cannot see what a batch routine does. The usual answer is a driver: extract the
routine, stub its jump targets and side effects, run the result in a child `cmd` and read the
output (the "you cannot drive an interactive script by piping stdin" bullet in SKILL.md). The
risk is the stub that misses a line: the driver then runs a real `dism`, `reg add` or `bcdedit`
on the machine that runs the tests. So the runner is the guard. It refuses the driver before
the file is written, instead of trusting each test to have stubbed everything.

## The runner

```powershell
# Runs a generated batch driver in a child cmd; refuses one that holds a real system command.
# -Allow exempts lines that only hand a command to a routine the driver stubs (call :RunLive "dism ...").
# -Real is what counts as a real system command; list the tools your script calls.
function Invoke-CmdDriver {
    param(
        [string[]]$Lines, [string]$Dir, [int]$Seconds = 30, [string]$Allow = '^$',
        [string]$Real = '(?i)\b(reg\s+(query|add|delete|import)|(?:powershell|pwsh)(?:\.exe)?|schtasks|bitsadmin|dism|bcdedit|powercfg|net\s+(stop|start)|sc(\.exe)?\s+(stop|start|config|delete)|takeown|icacls|ipconfig|netsh|wevtutil|taskkill|vssadmin|reagentc|compact(\.exe)?\s+/compactos)\b'
    )
    $live = @($Lines | Where-Object {
        $t = $_.Trim()
        $t -notmatch '^(?i)rem\b' -and $t -notmatch $Allow -and
        -not ($t -match '^(?i)((if .*?)?echo\b|call :Log\b)' -and ($_ -replace '"[^"]*"', '') -notmatch '(?<!\^)[&|)]') -and
        $_ -match $Real
    })
    if ($live.Count -gt 0) { throw ('the driver contains a real system command - refusing to run it: ' + ($live -join ' | ')) }
    $path = Join-Path $Dir 'drv.cmd'
    [System.IO.File]::WriteAllLines($path, $Lines, [System.Text.Encoding]::ASCII)
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = Join-Path $env:SystemRoot 'System32\cmd.exe'
    $psi.Arguments = '/d /s /c ""' + $path + '""'
    $psi.WorkingDirectory = $Dir
    $psi.UseShellExecute = $false; $psi.CreateNoWindow = $true
    # System32 first, or from Git Bash the child gets GNU find (pitfall 73); no PSModulePath, or under
    # pwsh 7 every powershell line in the driver gets 7's module folders and fails (pitfall 114).
    $psi.EnvironmentVariables['Path'] = (Join-Path $env:SystemRoot 'System32') + ';' + $env:Path
    $psi.EnvironmentVariables.Remove('PSModulePath')
    $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $p = [System.Diagnostics.Process]::Start($psi)
    $p.StandardInput.Close()
    $err = $p.StandardError.ReadToEndAsync()
    $out = $p.StandardOutput.ReadToEndAsync()   # async too: a blocking ReadToEnd() never reaches the timeout
    if (-not $p.WaitForExit($Seconds * 1000)) { $p.Kill(); throw "the driver did not finish within $Seconds s." }
    [pscustomobject]@{ Exit = $p.ExitCode; Out = [string[]]@($out.Result -split "`r?`n"); Err = $err.Result.Trim() }
}
```

## What the guard decides

Per line, in order:

1. `rem` lines are skipped.
2. A line matching `-Allow` is skipped. It is for lines that only hand a command to a routine
   the driver stubs, e.g. `call :RunLive "dism /online ..."` where the driver defines
   `:RunLive` as an `echo`.
3. `echo`, `if ... echo` and `call :Log` lines are skipped when they chain nothing: they print
   the command, they do not run it. An unescaped `&`, `|` or `)` outside quotes ends the
   exemption (`echo x & reg add ...` is refused); `^&` is text and keeps it, and so is anything
   inside quotes. The `)` is there because it ends an `echo` too: without it,
   `if 1==0 (echo yes) else hostname` was exempt and printed the machine name. The quotes are
   there because a log line names commands in its text: counting the paren in
   `call :Log "OK: Windows.old removed (dism exit 0)"` refused a correct driver.
4. Any other line that matches `-Real` makes the runner throw, naming the lines.

It reads text and nothing else. A command assembled from pieces (`%_a%%_b%`) is invisible to
it, so keep driver lines literal, and put every tool your script calls into `-Real`. The default
names both PowerShell binaries, `powershell` (5.1) and `pwsh` (7): with `powershell` alone,
`pwsh -NoProfile -Command "Remove-Item ..."` and `pwsh.exe -c ...` passed the guard, and a full
path to `pwsh.exe` was refused only because its `PowerShell\7` folder matched (measured on
5.1.26100 with `-match`).

## Two settings that fail quietly

- **Anchor `-Allow` through the closing quote.** `'^(?i)(if .*?)?call :RunLive "[^"]*"$'`
  refuses `call :RunLive "dism x" & dism /real`. The looser `'^(?i)call :RunLive "'` exempts
  the whole line, so the chained command is never looked at and it runs (measured, with
  `hostname` as the real command).
- **Read stdout asynchronously.** With `$p.StandardOutput.ReadToEnd()` ahead of
  `WaitForExit($ms)`, the wait is not reached while the child is alive: a driver that slept
  11 s under `-Seconds 2` came back after 11.4 s, without an error. With `ReadToEndAsync()` on
  both streams it threw after 2.3 s.

## Testing the runner

Run it with a harmless stand-in for the real command (`hostname` prints the machine name) as
`-Real`, so a guard that fails open runs that and nothing else. Twelve cases pin it:

- a stubbed hand-off passes a tight `-Allow`, runs, and prints the stub's marker, never the
  machine name; the same line without `-Allow` is refused;
- a real command chained after the stub call is refused by the tight `-Allow` and leaks through
  the loose one;
- an `echo` that chains a real command is refused, so is one with a pipe; plain `echo`,
  `if ... echo` and `rem` lines that only name the command are exempt and print the word, not
  the machine name; `echo a ^& b` stays exempt; `if 1==0 (echo yes) else hostname` is refused;
  `echo "done (hostname exit 0)"` stays exempt, and `echo "x" & hostname` is refused;
- the default `-Real` refuses a `reg query` line, a `powershell` line and a bare `pwsh` line
  (they are only ever refused, never run);
- the exit code comes back, and a hung child is killed on time.

Then mutate the runner, one change at a time, and require a red case each time: dropping the
`-Allow` exemption (fails the hand-off and loose-pattern cases), letting an `echo` chain
(chained and piped echo), dropping the `rem` exemption (the exempt-lines case), never refusing
(five cases), letting the caret stop mattering (the caret case), and a blocking read (the
timeout case). All six turn the probe red; a test green on both versions tests nothing.

## Answers, markers and substitutions

Rules from two audits, each found by a mutant that passed or a bug that shipped:

- **Assert every substitution applied, before the run.** A test pinned the line it was about
  to redirect with a case-insensitive `-match`, then redirected it with `String.Replace`,
  which is ordinal. A script line written `%AllUsersProfile%` would pass the pin, keep its
  real path, and the driver would rename files in the real `C:\ProgramData`. The runner's
  `-Real` list cannot catch it, since `ren` is not a system command. Replace with
  `-replace '(?i)...'`, then assert the original text is gone and the test folder is there.
  The same goes for a stub that replaces `call :Run "ipconfig /flushdns"`: check that no
  live line still names the command.
- **Make the question visible.** A driver usually turns `set /p "x=..."` into `set "x=!ANS!"`
  so it can feed the answer. Then nothing in the output shows the question was asked, and
  "asked only when the setting is on" can only be inferred from text near it - a mutant that
  moved the question above its gate stayed green. Print a marker instead:
  `set "x=" & echo [PROMPT] & set "x=!ANS!"`, and count it per case. Mark a `set /p` that runs,
  not one a routine writes into a file: a restore-script writer holds
  `echo   set /p ADB=^<"%%~dp0path.txt"`, and a stubifier that marked it left the generated file
  without that line and let the driver's own `set /p` eat the next answer. Skip a line where
  `echo` comes first and nothing that ends its text (an unescaped `&`, `|` or `)`) lies before
  the `set /p`; skipping on any earlier `echo` also skips the real prompt in
  `echo Name? & set /p "n=>> "`. For a run through several prompts, give the stub a per-call
  list and a default, as the `choice` stub below does (`STUB_C[n]`), or redirect an answer file
  inside the driver: `Invoke-CmdDriver` closes the child's stdin, so the answers cannot come
  through the runner, and a `chcp` in the slice needs its own `<nul` (SKILL.md, "chcp ate the
  test's input").
- **Answer more than Y and N.** Enter (an empty answer), a stray key and a lower-case `y`
  catch the mutants that Y and N let through: `if /i "!x!"=="N" goto skip` writes on Enter,
  and a dropped `/i` ignores `y`.
- **Answer N at every question.** Run each path that is meant to ask first with N at each
  question; the change marker must not appear. A question about a side step is not a gate: a
  custom-preset path asked only about the restore point, and `1`, `N` applied the preset. With an
  apply question in front, `1`, `N` stops at the menu, and `1`, `Y`, `N` still applies without the
  restore point, which is right.
- **A message the next screen wipes.** Stub `cls` as a `[CLS]` marker and each hold (`pause`,
  `timeout`, `choice /t`) as `[HOLD]`; a real `cls` with stdout redirected writes one form feed
  (0x0C), if you would rather not stub it. A failure line with only message lines between it and
  `[CLS]` is a message nobody could read (pitfall 61). Strip colour codes first: a tag written
  `[%y%WARN%w%]` carries `ESC[93m` inside the brackets and stops matching.

  ```powershell
  function Get-WipedMessages([string[]]$Out, [int]$Window = 4) {
      $Out = @($Out | ForEach-Object { $_ -replace "\x1b\[[0-9;]*m", '' })
      for ($i = 0; $i -lt $Out.Count; $i++) {
          if ($Out[$i] -notmatch '^\[CLS\]') { continue }
          $j = $i - 1; while ($j -ge 0 -and $Out[$j].Trim() -eq '') { $j-- }
          for ($k = $j; $k -ge [Math]::Max(0, $j - $Window + 1); $k--) {
              if ($Out[$k] -match '\[(?:ERROR|WARN|FAIL|!)\]') { $Out[$k].Trim(); break }
              if ($Out[$k] -match '^\[(?:PROMPT|HOLD)\]') { break }
          }
      }
  }
  ```

  It looks `$Window` lines above the clear, so a longer message needs a larger window, and a timed
  hold the driver did not stub reads as a wipe. Drive the failure paths to reach it (a backup
  folder that cannot be made, a read-only undo file, a tool that exits 1), and assert it returns
  nothing.
- **One folder per case for "nothing was written".** A driver that runs every case and checks
  the disk afterwards sees what the later cases wrote. An assertion that the N case left no file
  failed because the Y case after it wrote the same file into the same folder. Give each case
  that must not write its own folder, or check right after that case.

## A worker's PowerShell, run on its own

A `powershell -Command "..."` line is easiest to test outside cmd. Take the payload from the
line, undo the one thing cmd does to it (`%%` to `%`), and refuse a payload holding a `!` or a
single `%`, which cmd would change and the test cannot copy. Then run it in a child
`powershell.exe`, the Windows PowerShell 5.1 the batch starts, not `pwsh` (pitfall 110), with the
cmdlets it queries faked by global functions, which outrank a cmdlet called by the same bare name
(measured on 5.1.26100):

```powershell
# a provider that does not answer, and one that answers "no such item"
function global:Get-ScheduledTask { [CmdletBinding()] param([string]$TaskName)
    Write-Error -Message 'did not answer (test)' -Category NotSpecified -ErrorAction Stop }
function global:Get-ScheduledTask { [CmdletBinding()] param([string]$TaskName)
    Write-Error -Message 'not found (test)' -Category ObjectNotFound -ErrorAction Stop }
```

The worker's own `try`/`catch` then sees `$_.CategoryInfo.Category` as each case says, which tells
"could not look" from "none" (pitfall 20) without stopping a real service. Shadow every cmdlet
that could change the machine with a function that exits the child, and give the worker its
output paths through `$env:` lines in front of the payload. A module-qualified call such as
`Microsoft.PowerShell.Utility\Get-Date` skips the shadow and reaches the real cmdlet (measured on
5.1.26100), so refuse a payload that names a command together with its module.

`-EncodedCommand` carries the whole script, Base64 of UTF-16LE (Microsoft Learn,
about_PowerShell_exe), on the command line, and Windows limits a command line to 32,767
characters. A crash-log collector with its fakes outgrew it: the start failed with *The filename
or extension is too long*. Write that text to a `.ps1` in the test folder, as ASCII or as UTF-8
with a BOM (5.1 reads a `.ps1` without a BOM in the ANSI code page, pitfall 46), and start it
with `-File`. The worker line itself must also stay under cmd's own limit of 8,191 characters.

## Time and PATH in a driver

- **A stubbed `choice /t` returns at once.** A loop that waits with `choice /t 3` and counts
  elapsed time runs as fast as the answers arrive, so a check on "how many ticks" or "how long"
  passes or fails by scheduling luck. Assert what happened in order (started, polled, stopped)
  and give a stub that streams output a fixed interval, not the loop's own clock.
- **Keep the PowerShell folder on the driver's PATH.** A driver that sets PATH to the stub
  folder and `System32` alone hides `powershell.exe`, which lives in
  `System32\WindowsPowerShell\v1.0`. A routine that starts a job through PowerShell then
  fails as "not recognized" in the driver and nowhere else. Add that folder, and still
  refuse a `powershell` line that is not the routine's own.
- **Take `PSModulePath` out of the child's environment.** PowerShell 7 puts its own module
  folders first in `PSModulePath` and drops them only for a `powershell.exe` it starts itself;
  a `cmd` it starts hands them on. A harness run under `pwsh` thus gives every `powershell` line
  in the driver 7's copies of the built-in modules, which 5.1 cannot load, and cmdlets such as
  `Get-Date` fail with *CommandNotFoundException* (Microsoft Learn, about_PSModulePath;
  pitfall 114). `Invoke-CmdDriver` removes the variable, and the child's 5.1 builds its default
  path at startup.

## Stubs with state, and lines that look like prompts

- **A stub tool needs a little state.** After "remove X" the routine reads the phone again, and a
  stateless stub still lists X, so only the dishonest path ("pm said Success, but it is still
  listed") can be driven, never the happy one. Give the stub's rules an optional `then:FLAG`
  (create a flag file after answering) and `if:FLAG` / `ifnot:FLAG` conditions, and put the
  conditional rules first. Fourteen cases of a broken-apps screen needed both the happy path and
  the liar; the stub stayed at 60 lines of C#.
- **`set /p X=<file` is a read, not a prompt.** A stubifier that replaces every `set /p` with an
  answer stub, or a guard that refuses any surviving `set /p`, trips on it (measured: the guard
  refused a correct driver). Match the prompt shape, `set /p X="text"`, and let the read stand.
- **Launch the driver as one string.** From Python, `subprocess.run('cmd.exe /d /s /c ""%s""' %
  path)`; a list of arguments re-quotes each item and cmd sees `'""C:\...drv.cmd""'` with escaped
  quotes - *not recognized as an internal or external command*, exit 1, and no output to assert on.
- **Count the list's wording, not a phrase.** An assertion counted "data left behind" and expected
  2, and saw 3: the screen's own intro paragraph says the words too. The prose-match rule
  (SKILL.md, Testing) holds for counts as well - count the line as the list prints it.

## A poll loop, a code on screen, and a probe that lied

- **Stage a reveal with the highest stage first.** A phone that shows up on the third poll is three
  rules: `with if:p2`, `without if:p1 then:p2`, `without then:p1` - in that order, because flags only
  accumulate and the first rule whose condition holds wins; written in the natural order (p1, p2,
  with) the low stage wins forever and the phone never appears.
- **A `choice` poll loop takes an answer list and a default.** Stub `choice` with a per-call list
  (`STUB_C[n]`) and a default for the calls past the list's end (the poll tick); `0` plays Ctrl+C. A
  dropped timeout then spins on the default, so the mutation run needs a shorter case limit than the
  normal run (an environment knob: 90 s caught it, 300 s is the normal limit).
- **Put the console code page in the driver's head.** A routine that `type`s a UTF-8 file (box
  drawing, a QR code) is asserted on its bytes; without `chcp 65001` at the top of the driver the
  captured output is the OEM code page's reading of them. The routine's own `chcp` after a PowerShell
  call stays in the driver for the same reason - it is not a screen effect.
- **Assert that the driver's stderr is empty, in every case.** It is the cheapest check there is, and
  it found `FINDSTR: No search strings` on an error-path line that had read correctly for two
  sessions (pitfall 1's quoted caret). The two cases that caught it were the ones that had looked
  least worth writing: the encoder missing, and a bad name.
- **One variable per probe.** The first probes of that line changed the file argument and the
  `!var!` together, and three matrices "proved" an absolute-path quirk; the same line run with
  `%~dp0` worked, and that difference was the finding. A result that says a widely used idiom is
  broken is a result about the probe until shown otherwise. The same day, the measured rule was
  extended to a `for /f` options string without a probe of its own, and a correct line was reported
  as a bug; measured afterwards, the options string is exempt. Each shape gets its own probe.
- **Two checks on one answer leave an equivalent mutant.** `if not "!rc!"=="0" goto fail` followed by
  `findstr /b /c:"Successfully paired" ... || goto fail` means dropping either is invisible to a stub
  that fails honestly on both channels, and `/b` makes a loosened `/c:"mdns"` equivalent too. Call
  them equivalent in the report rather than inventing a stub answer no tool gives.
- **A pipe reassembles what a console decodes piece by piece.** A QR-code screen passed ten cases
  through the rig and drew `?` in both consoles: cmd's `type` hands a UTF-8 file to its output as
  raw writes (80 bytes, then ~4 KB), a console decodes each write alone, and a write that ends
  inside a `█` leaves fragments (pitfall 71). The rig read the pipe whole and saw a perfect picture.
  Measure the writes - `os.read` on the pipe returns one write per call - and assert that none ends
  inside a character, or draw from a UTF-16 file, which `type` converts whole. That conversion uses
  the page cmd had at startup, whatever `chcp` the driver runs, so the rig puts the shared console at
  65001 (`cmd /d /c "chcp 65001 >nul"`) before it launches the driver; measured from a 437 console,
  the same driver otherwise handed the rig CP437 bytes.
- **A case inserted into the middle of another case's assertions reads the wrong output.** The
  `out, calls = run_case(...)` of a new case placed after one check and before the next made the
  remaining checks of the earlier case judge the new case's screen: "3 redraws" was true, of the other
  case. Append a new case after the last assertion of the one before it, and give count checks a
  message that quotes the marker sequence, so the next such slip names itself.
- **A kept case folder carries the stub's state.** Replaying a kept driver to see a failure for
  yourself replays it with the flag files the original run left in the stub folder (`flag_paired`,
  `flag_killed`), so a phone that should appear on the third poll appears on the first. Delete the
  flags and the call log before a replay, or the replay explains nothing.
- **A failure the user sees must be a line on their screen, not a count in a title.** "Windows
  sees 1 service(s)" told the developer a name mismatch had happened and told the user nothing. The fix that mattered
  was the line that names what was seen and what was expected; the pairing fix came from reasoning
  about it afterwards.
- **"Two tests hang on this machine" was the shell they were started from.** Launched from an agent's
  Git Bash tool, the harness's child cmd resolved `find` to GNU findutils, and `find /c /v "" < file`
  walked the C: drive (pitfall 73). The previous day's files failed the same way, which made it look like the
  machine. `Invoke-CmdDriver` now puts System32 first on the child's PATH; a replay must put the kept
  driver folder back at its original path, or the routine exits early on a missing file and nothing
  stalls.

## A child that outlives the driver, and behaviour only a console shows

- **A driver that starts a background child gets files, not pipes.** `start /b` hands the child
  cmd's inheritable handles: with the driver's output piped, the runner's `ReadToEnd` waited for
  the child, and with it redirected to a file, the file stayed open for writing in the child - read
  it with `FileShare.ReadWrite`. Post the child's stop signal in a `finally`, so a failed assertion
  does not leave it running (pitfall 78).
- **A hidden console still runs the protocol.** `CreateNoWindow` gives the driver a console with
  nothing on it: an animator started there found no logo, drew nothing, and its start, hand-over,
  stop and quit could all be asserted from the files it left.
- **What the user sees needs a real console and a control run.** A pipe never shows a cursor, a
  console mode or a cell's colour. A small compiled helper inside a `conhost.exe cmd /d /c` window
  samples the modes, types keys with `WriteConsoleInput` and dumps the screen; the same case run
  with the feature switched off gives the screen to compare with, cell for cell
  ([console-animation.md](../../embedded-powershell/references/console-animation.md)).
- **An existing generic rule may read new code as a bug.** A test in one harness flags anything but
  `& | ) > <` or `else` after a block's `)`, so `(>"!f!" echo !n!) 2>nul` failed it, although it
  is the one form that hides a failed open (pitfall 44: a `2>nul` on the same command does not).
  Fit the code to the house rule - here an `if exist "!dir!\"` in front of the write - before
  loosening a test that guards a whole crash class.

## A driver built from a list of labels

One test assembles `:LeftoverCheck` from a fixed list, `$labels = @('LeftoverCheck', '_lcBcd', ...)`,
swapping each worker line for a canned answer. Four rules from the day it broke (2026-10-28):

- **A routine that gains a `call` needs the list extended the same day.** Adding `call :_lcOwnedScan`
  to the routine made the driver die with "cannot find the batch label specified", in the master and in
  every sandbox copy of the harness. Extend the list, add the worker's swap rule
  (`if ($s.Contains('$env:TOOL_LCO_RES')) { $drvBody += 'rem skipped in this driver'; continue }`), and
  assert before the run that every `call :X` in the collected bodies has its label in the list, so the
  next miss names itself. Patch every copy of the harness at once.
- **Wrap an `echo` that precedes `||`.** `call :x && echo A=[!v!] || echo A=no` prints `A=[v] ` with a
  trailing space; `(echo A=[!v!])` does not. A `-ceq` or `-contains` compare fails on the space
  (pitfall 98).
- **`-like '[LOG]...'` is a character class.** Match bracketed markers with `.StartsWith()` or an
  escaped regex (pitfall 101).
- **Under load, re-run a timed-out test alone before counting it.** With several agents on one CPU, a
  30-second driver limit times out on correct code. A test that passes alone at the stock limit is a pass;
  the run log says which ones were re-run and why.

## What a trimmed runner leaves out

`build_runner.py` copies the header, one helper block, the numbered tests you name, and the
summary. A function defined between two `# N.` headers travels only with that test. Name the
earlier test, or the run fails with a missing command. By default the helper block runs from
`function Get-WorkerPayload` to the `'@` that closes `$script:FakeNone`. One harness had two
helpers defined inside earlier tests, so a run of a later test alone did not define
them. The same cut applies to any harness this script splits on `# N.` headers. It does not
apply to a file that has its own `-Only` filter.

## A rewritten prompt can call a label the slice does not have

When the driver turns `set /p` into `set "var=!TOOL_ANS!"`, a Y answer follows the real `call`.
If that label was not copied, cmd prints `The system cannot find the batch label specified` on
stderr and still exits 0. Stderr is a failure here. Add a stub (`:Name` then `goto :eof`) for a
label the slice calls and does not contain (pitfall 102).
