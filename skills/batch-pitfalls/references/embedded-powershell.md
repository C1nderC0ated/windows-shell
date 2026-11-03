# Embedded PowerShell (Windows PowerShell 5.1)

Traps in the PowerShell a batch tool runs: 5.1 syntax and behaviour, aliases, error handling, native tools, encodings and .NET calls. Part of the `batch-pitfalls` catalog; the numbers are the catalog's own. Rules that are not numbered pitfalls are in the `embedded-powershell` skill: 5.1's `ConvertFrom-Json` hands a JSON array down the pipeline as one object, what `Add-Type` costs on a startup path, and how to keep a `-Command` string out of cmd's reach.

## Contents

15. [reg.exe from PowerShell mangles quotes](#15-regexe-from-powershell-mangles-quotes)
45. [A hidden PowerShell child that prompts hangs the parent forever](#45-a-hidden-powershell-child-that-prompts-hangs-the-parent-forever)
46. [PowerShell 5.1 reads a UTF-8 `.ps1` without a BOM as ANSI](#46-powershell-51-reads-a-utf-8-ps1-without-a-bom-as-ansi)
57. [A PowerShell read error does not reach `catch` unless it is terminating](#57-a-powershell-read-error-does-not-reach-catch-unless-it-is-terminating)
72. [PowerShell keeps a `[byte]` across `-shl`, and the high byte is gone](#72-powershell-keeps-a-byte-across--shl-and-the-high-byte-is-gone)
74. [An alias wins over a function of the same name](#74-an-alias-wins-over-a-function-of-the-same-name)
75. [String arguments can bind another overload: a `DeleteOnClose` that does nothing](#75-string-arguments-can-bind-another-overload-a-deleteonclose-that-does-nothing)
76. [Windows PowerShell 5.1 cannot parse `$a[$i, $j]` inside a method call's arguments](#76-windows-powershell-51-cannot-parse-ai-j-inside-a-method-calls-arguments)
87. [`Out-File -FilePath` reads `[` and `]` in a path as wildcards](#87-out-file--filepath-reads--and--in-a-path-as-wildcards)
88. [`Add-Type` cannot compile from a temp path outside the ANSI code page](#88-add-type-cannot-compile-from-a-temp-path-outside-the-ansi-code-page)
101. [PowerShell `-like` reads `[LOG]` as a character class](#101-powershell--like-reads-log-as-a-character-class)
109. [A failed TryParse leaves 0, and 0 passes an at-least-0 check](#109-a-failed-tryparse-leaves-0-and-0-passes-an-at-least-0-check)
110. [A batch's `powershell` is 5.1: PowerShell 7 operators and `Join-String` fail there](#110-a-batchs-powershell-is-51-powershell-7-operators-and-join-string-fail-there)
111. [In Windows PowerShell 5.1 a native tool's redirected stderr is an error](#111-in-windows-powershell-51-a-native-tools-redirected-stderr-is-an-error)

---

## 15. reg.exe from PowerShell mangles quotes

**Symptom.** Restoring a REG_SZ whose data contains `"` writes corrupted data
(doubled, stripped, or split at the quote) — the undo path destroys the value
it was meant to restore.

**Cause.** Calling native `reg add` *from PowerShell 5.1* re-quotes arguments
on the way to the child process; embedded quotes in the data don't survive the
translation.

**Detection.** Review rule: any PowerShell code that shells out to `reg.exe`
with value *data* (not just key paths) in its arguments.

**Fix.** Stay inside PowerShell/.NET for the write: `Set-ItemProperty` with the
hive short-name converted to a PSDrive path:

```powershell
# before  (quote in $d arrives mangled)
reg add $k /v $n /t REG_SZ /d $d /f

# after
$pk = $k -replace '^HKLM\\','HKLM:\' -replace '^HKCU\\','HKCU:\'
Set-ItemProperty -LiteralPath $pk -Name $n -Value $d
```

---

## 45. A hidden PowerShell child that prompts hangs the parent forever

**Symptom.** A screen draws its header and then nothing. Output appears only after the
user types something. `start /min /wait` never returns.

**Cause.** A cmdlet given `$null` for a **mandatory** parameter does not fail — PowerShell
*prompts* for it. `$ErrorActionPreference='SilentlyContinue'` does not suppress a
parameter prompt. Under `start "" /min /wait` the prompt is drawn in a minimized window
nobody is looking at, and the parent blocks on `/wait` indefinitely:

```powershell
$sg | Out-File -FilePath $env:TOOL_SIG   # env var unset -> $null -> "Supply values for..."
```

An empty *string* errors instead (and is swallowed), so this only bites when the variable
is genuinely unset — which is why a case-collision (pitfall 38) or a typo'd hand-off name
produces a hang rather than an error.

**Detection.** Every environment variable a child depends on should be set immediately
before the `start` line, and any cmdlet taking a path from `$env:` should be guarded.

**Fix.** Guard the call on the value being present, so a missing hand-off degrades to
"skipped" instead of "hung":

```powershell
if($env:TOOL_SIG){ $sg | Out-File -FilePath $env:TOOL_SIG -Encoding ASCII }
```

When testing such a child, run the harness once with stdin attached (not `< nul`) — the
redirect makes a prompt fail instantly and hides exactly this bug.

---

## 46. PowerShell 5.1 reads a UTF-8 `.ps1` without a BOM as ANSI

**Symptom.** Em dashes and arrows in a generated file come out as `â€"` / `Ã¢â‚¬`. The
script that wrote them looks correct in every editor.

**Cause.** Windows PowerShell 5.1 assumes the **ANSI** code page for a `.ps1` with no BOM.
Every non-ASCII literal in the script is therefore already mojibake by the time it is a
string in memory; writing it back as UTF-8 encodes the mojibake faithfully. The same
asymmetry bites `Get-Content` on a UTF-8-no-BOM *data* file.

The companion hazard is `Set-Content -Encoding ascii`, which maps every non-ASCII
character to `?` — a one-line command can flatten every dash and arrow in a document.

**Detection.** Any non-ASCII character in a `.ps1`; any `-Encoding ascii` writing a file
that is not required to be ASCII.

**Fix.** Keep `.ps1` files pure ASCII and hold the non-ASCII text in a UTF-8 data file
read with `[System.IO.File]::ReadAllLines`, which honours UTF-8 regardless of BOM. Write
with an explicit encoding object rather than a name:

```powershell
[System.IO.File]::WriteAllLines($path, $lines, (New-Object System.Text.UTF8Encoding($false)))
```

Before any bulk rewrite of a text file, check what it actually contains — and take a copy.
A round-trip through the wrong encoding is not detectable afterwards from the result alone.

---

## 57. A PowerShell read error does not reach `catch` unless it is terminating

**Symptom.** A worker wrapped as `try{ ... ; exit 0 }catch{ exit 1 }` exits 0 when its input
cannot be read, and writes an empty result. The batch side gates on the exit code, so it
installs the empty file, or replaces a backup with `[]`, and prints `[OK]`.

**Cause.** Most cmdlet errors are non-terminating: they are written to the error stream and
the script goes on, so `catch` never sees them. `Get-Content` on a file another process holds
open is one of them, and so is one that does not exist (`PathNotFound`). Measured on build 26100 with the file held open (`FileShare.None`) by a
second process: without `$ErrorActionPreference='Stop'` the `try` block ran to its end with 0
lines read and exited 0; with it, `catch` ran and the exit code was 1. A blocked file is
common in a tweaker's world - antivirus scanning a fresh copy, a game holding its config.

**An empty file raises nothing, so `Stop` does not help there.** On Windows PowerShell 5.1,
`Get-Content -Raw` on a zero-byte file returns `$null` with no error, and nothing piped into
`ConvertFrom-Json` gives no output and no error, also under `$ErrorActionPreference='Stop'`. A
restore worker that loops over the parsed items then runs zero times, writes `0 0 0` and exits 0;
the size check below passes, because the result file holds the counts. A file with only a newline
ends the same way. Measured on build 26100: a missing and a locked file threw with `Stop`; a 0-byte
and a newline-only file did not.

**Detection.** Review rule: a `powershell -Command "try{...}catch{exit N}"` worker that reads
a file (or calls any cmdlet) without `$ErrorActionPreference='Stop'` or `-ErrorAction Stop`, or
one that loops over a file's parsed content and does not refuse empty text.

**Fix.** Make errors terminating inside the worker, and still refuse an empty result on the
batch side, since "read nothing" and "read an empty file" look the same from there:

```bat
start "" /min /wait powershell -NoProfile -Command "$ErrorActionPreference='Stop';try{$c=Get-Content -LiteralPath $env:TOOL_SRC; ... ;exit 0}catch{exit 1}"
if not "%errorlevel%"=="0" exit /b 1
for %%F in ("!out!") do if %%~zF EQU 0 exit /b 1
```

Refuse empty text in the worker, before the parse:

```powershell
$ErrorActionPreference='Stop'
try { $raw = Get-Content -Raw -LiteralPath $env:TOOL_SRC
      if ($null -eq $raw -or $raw -notmatch '\S') { throw 'empty' }   # Stop does not catch an empty file
      $items = $raw | ConvertFrom-Json
      ... ; exit 0 } catch { exit 1 }
```

A count of 0 from a backup that holds items is a `[FAIL]`, not an `[OK]` (pitfall 18).

`'SilentlyContinue'` is right where an absent thing is a normal answer (a task that does not
exist on this edition), but then the worker must say so in its result, so that "nothing
found" and "could not look" stay distinct (pitfall 20).

**An access denial can be non-terminating too.** `Get-MMAgent`, a CDXML cmdlet, refuses a
non-administrator with a `CimException` on the error stream, so `try{ $m=Get-MMAgent; ... }catch{}`
goes on with `$m` empty and prints blank fields where a value or "not available" belonged
(measured in a tweaker's audit under a basic-user token: `$m` null, one error recorded, no
`catch`). Call it with `-ErrorAction Stop`, treat a `$null` result as a failure, and say on the
batch side when a limited window cannot read it at all.

---

## 72. PowerShell keeps a `[byte]` across `-shl`, and the high byte is gone

**Symptom.** A hand-parsed binary field reads as its low byte: an mDNS SRV port of 41234 (`A1 12`)
came out as 18, a record length over 255 would have walked the parser off the record.

**Cause** (measured on Windows PowerShell 5.1). `$b[$i] -shl 8` on a `[byte]` element of a byte
array stays a `[byte]` and wraps to 0; the `-bor` with the next byte then yields that byte alone.
The same happens to a compression pointer built from `($len -band 0x3F) -shl 8`.

**Fix.** Widen before shifting: `([int]$b[$i] -shl 8) -bor [int]$b[$i + 1]`. An oracle that only
checked names would never have seen it; the port was in the output that was read.

---

## 74. An alias wins over a function of the same name

**Symptom.** A helper in an embedded PowerShell worker returns nothing, and the file it was meant
to read is gone afterwards. A logo animator defined `function RI { ... }` to read a round number
from its `go` file and called `$g = RI`: every call deleted `go`, so it waited for rounds that
kept vanishing.

**Cause.** PowerShell looks a bare name up as alias, then function, then cmdlet, then program
(about_Command_Precedence, Microsoft Learn), so `RI` ran the built-in alias `ri`, Remove-Item.
Windows PowerShell 5.1 ships 153 aliases; among them `ri`, `rd`, `rm`, `del`, `erase` and `rmdir`
(Remove-Item), `r` (Invoke-History, which runs the previous command again), `sc` (Set-Content),
`gc`, `gm`, `h` and `sl`. Defining a function with such a name is legal and silent.

**Detection.** `extract_ps.py` reports `ps-alias-function` for a `function` or `filter` named like
a built-in alias (`tests/psnames_regression.cmd`). A harness can parse the worker and ask
`Get-Alias -Name` about every function name.

**Fix.** Give helpers a prefix no alias uses (`AnRead`, `ToolWait`) and check a new name with
`Get-Alias -Name X` in a `-NoProfile` session; `-NoProfile` on the worker keeps a user's own
aliases out as well.

---

## 75. String arguments can bind another overload: a `DeleteOnClose` that does nothing

**Symptom.** A marker file that should vanish with its process stays behind, and a batch that
tests it with `if exist` treats a dead helper as alive.

**Cause** (measured, Windows PowerShell 5.1.26100).
`New-Object IO.FileStream($p, 'CreateNew', 'Write', 'ReadWrite', 1, 'DeleteOnClose')` binds the
overload `(string, FileMode, FileAccess, FileShare, int bufferSize, bool useAsync)`: the string
`'DeleteOnClose'` converts to `$true`, `IsAsync` is True, and the file is still there after
`Dispose()`. With `[IO.FileMode]::CreateNew, ..., [IO.FileOptions]::DeleteOnClose` the
`FileOptions` overload binds, and the file is gone after `Dispose()` and after the process is killed.

**Fix.** Pass typed values to an overloaded constructor or method and check the effect once
(`IsAsync`, the file gone after `Dispose()`). A delete-on-close file then makes a good liveness flag
for a batch: `if exist` sees it while it is open and not after (measured), crash or kill included.
Its holder blocks `del` and `rd` on it while it lives, so whoever removes the folder waits for it.

---

## 76. Windows PowerShell 5.1 cannot parse `$a[$i, $j]` inside a method call's arguments

Measured with `[Management.Automation.Language.Parser]::ParseInput` on 5.1.26100, which reports
*Missing ']' after array index expression* for the left column:

| Does not parse | Parses |
|---|---|
| `$sb.Append($all[$y, $x].Character)` | `$c = $all[$y, $x].Character` |
| `[Math]::Max($a[1, 2], 0)` | `Write-Output $a[1, 2]` |
| `$x.M(1, $a[1, 2])` | `$sb.Append(($all[$y, $x]).Character)` |
| `$x.M($a[(1), 2])` | `$x.M($a[@(1, 2)])` |

Inside a method call's parentheses the comma is taken as the next argument before the index is
closed. A worker that walks a `BufferCell[,]` or any 2-D array meets it on its first cell, and a
`-Command` one-liner fails as a whole. Assign the cell to a variable first, or wrap the lookup in
parentheses. `extract_ps.py` reports it as `ps-index-in-call`. PowerShell 7 was not checked.

---

## 87. `Out-File -FilePath` reads `[` and `]` in a path as wildcards

**Symptom.** A worker's answer file never appears when a folder in its path has `[` or `]` in its
name - a custom `TEMP` such as `D:\Temp[1]`. With `$ErrorActionPreference='SilentlyContinue'` the
worker still exits 0, so the batch side reads "no answer".

**Cause.** In Windows PowerShell 5.1 `-FilePath` takes wildcards: the path is a pattern that
matches nothing, and Out-File reports that *the wildcard path did not resolve to a file*. Measured
on build 26100: `Out-File -FilePath` into a folder named `b [x1]` wrote nothing; `Out-File
-LiteralPath` wrote the file. Windows forbids `[ ]` in an account name, so a user-set `TEMP` or a
working folder is where it comes from.

**Detection.** Review rule, and an easy harness grep: `Out-File -FilePath` (or `-Path` on
`Set-Content`, `Get-Content`, `Test-Path`) on a path from `TEMP`, the profile or the user.

**Fix.** `Out-File -LiteralPath` (5.1 has it), or `[IO.File]::WriteAllLines` with an explicit
encoding; `-LiteralPath` on every cmdlet that takes a path.

---

## 88. `Add-Type` cannot compile from a temp path outside the ANSI code page

**Symptom.** A P/Invoke helper built with `Add-Type -TypeDefinition` fails on a PC whose user name
is in another alphabet, and a `try{}catch{}` around it turns the failure into a value that is
silently missing.

**Cause.** The C# compiler works in the temp folder, and `[IO.Path]::GetTempPath()` returns the
long path even when `TEMP` holds its 8.3 alias. Measured on build 26100, ANSI code page 1252, with
`TMP` and `TEMP` under a folder named `Тест`: `Win32Exception: The filename, directory name, or volume
label syntax is incorrect`. The same compile with `TMP` moved first worked.

**Detection.** Review rule: every `Add-Type -TypeDefinition` in a worker.

**Fix.** Before the compile, test the temp path against the ANSI code page, and compile in a fresh
folder under `%SystemRoot%\Temp`, for this process only, removed afterwards:

```powershell
$nt=$null;if([Text.Encoding]::Default.GetString([Text.Encoding]::Default.GetBytes([IO.Path]::GetTempPath())) -ne [IO.Path]::GetTempPath()){$nt=$env:SystemRoot+'\Temp\tool_cs_'+[guid]::NewGuid().ToString('N');[void][IO.Directory]::CreateDirectory($nt);$env:TMP=$nt;$env:TEMP=$nt}
try{ Add-Type -TypeDefinition $sig -Language CSharp }finally{ if($nt){ $env:TMP=$env:SystemRoot+'\Temp';$env:TEMP=$env:TMP; try{ [IO.Directory]::Delete($nt,$true) }catch{} } }
```

Point `TMP` away before the folder goes. The first Storage-module cmdlet a worker runs later
(`Get-Partition`, `Get-PhysicalDisk`, `Get-Disk`, `Get-Volume`) re-creates a missing `TMP` folder,
empty, and leaves it behind; later calls and `Get-CimInstance` do not (measured, elevated and as a
standard user).

Not `%SystemRoot%\Temp` itself, as this entry said until 2026-10-22. A user who is not an
administrator may create files there but not list the folder (the `Users` entry is `(CI)(S,WD,AD,X)`),
and the compile fails with `Source file '...\Temp\<name>.0.cs' could not be found`. Measured with a
`runas /trustlevel:0x20000` token: that token wrote, read and deleted its own file there, failed the
compile there, and compiled in a folder it made under it (the creator gets full control of it). An
administrator compiles in `%SystemRoot%\Temp` either way. A worker held to an allowlist (a read-only
check of its commands and assignments) cannot make the folder: keep the plain move there and accept
that a non-administrator's compile fails, or widen the allowlist knowingly.

---

## 101. PowerShell `-like` reads `[LOG]` as a character class

**Symptom.** `$_ -like '[LOG]EXEC: *'` matched nothing, so a harness assertion on a `[LOG]`-prefixed
line failed on correct output (the test's first run, 2026-10-28).

**Cause.** `-like` is a wildcard match and `[...]` is a set: `[LOG]` matches one character out of L, O or
G, never the literal bracket.

**Fix.** `.StartsWith('[LOG]EXEC: ')`, `-match` with `[regex]::Escape(...)`, or the escaped wildcard
`-like '`[LOG`]EXEC: *'`. Measured.

---

## 109. A failed TryParse leaves 0, and 0 passes an at-least-0 check

**Symptom.** An age floor meant to keep the last week deletes every report folder. The screen
asked for 7 days. Nothing was kept.

**Cause.** `[int]::TryParse` writes 0 into the `[ref]` variable when the text is not a number,
and returns `$false`. A check that looks only at the number (`$n -ge 0 -and $n -le 30`) then
accepts that 0, because a failed parse and a real zero look the same. An age of 0 means older
than today, so the sweep removes every folder. Measured 2026-10-30 in a Windows Error Reporting
worker: a missing or junk age became 0 and the queues were emptied.

**Fix.** Keep the default unless the parse succeeds, and test the boolean before the range:

```powershell
$age = 7; $n = 0
if ([int]::TryParse([string]$env:TOOL_WR_AGE, [ref]$n) -and $n -ge 0 -and $n -le 30) { $age = $n }
```

A successful parse of `0` still sets the floor to 0. That is a real zero, and it is allowed.
A failed parse is not. This is the out-parameter of `TryParse`. A cast, `[int]$x`, throws on
junk instead, which is a different failure.

---

## 110. A batch's `powershell` is 5.1: PowerShell 7 operators and `Join-String` fail there

**Symptom.** A one-liner that works in a PowerShell 7 window, or passes `Validate-Embedded.ps1`
under `pwsh` in a Linux sandbox, fails as a whole when the batch runs it: *Unexpected token '??'
in expression or statement*, *The token '&&' is not a valid statement separator in this version*,
or *The term 'Join-String' is not recognized*. Nothing after the error runs.

**Cause.** `powershell` (`powershell.exe`) is Windows PowerShell 5.1, the one every Windows ships;
`pwsh` is PowerShell 7, a separate install. The ternary `? :`, `??`, `??=` and the pipeline chain
operators `&&` and `||` are PowerShell 7 syntax, so the 5.1 parser rejects the whole command
(measured with `[Management.Automation.Language.Parser]::ParseInput` on 5.1.26100; Microsoft
Learn: `&&` and `||` work "Beginning in PowerShell 7"). `Join-String` "was introduced in
PowerShell 6.2"; it parses in 5.1 and fails only when the line runs. A model writing PowerShell
reaches for all of these, and a parse check under `pwsh` 7 passes them.

**Fix.** Write the 5.1 form (each one run on 5.1.26100; the native rows with `cmd /d /c` as the
tool):

| PowerShell 7 | Windows PowerShell 5.1 |
|---|---|
| `$v = $a ?? 'none'` | `$v = if ($null -ne $a) { $a } else { 'none' }` |
| `$c ??= 5` | `if ($null -eq $c) { $c = 5 }` |
| `$m = $ok ? 'yes' : 'no'` | `$m = if ($ok) { 'yes' } else { 'no' }` |
| `Get-Item $p && Write-Output ok` | `Get-Item $p; if ($?) { Write-Output ok }` |
| `Remove-Item $f \|\| exit 1` | `Remove-Item $f; if (-not $?) { exit 1 }` |
| `adb devices && Write-Output ok` (a native tool) | `adb devices; if ($LASTEXITCODE -eq 0) { Write-Output ok }` |
| `reg query $k \|\| exit 1` (a native tool) | `reg query $k; if ($LASTEXITCODE -ne 0) { exit 1 }` |
| `1..3 \| Join-String -Separator ','` | `(1..3) -join ','` |

After a cmdlet `$?` is the test; after a native tool it is `$LASTEXITCODE`. In 5.1 `$?` also
turns false when the tool wrote to a stderr redirected inside PowerShell, even on exit 0, so
`tool 2>&1; if ($?) { b }` skips `b` after a success (measured; pitfall 111). `extract_ps.py` reports all six as `ps-not-in-51` in a one-liner
started with `powershell`, never `pwsh` (a batch that calls `pwsh` has 7). It reads code only:
text in quotes and comments, the `?` alias of `Where-Object`, `$?` and wildcard arguments such as
`-Filter ??` stay clean. On Windows `Validate-Embedded.ps1` parses with 5.1 and rejects the
operators as well; `Join-String` gets past every parse check.

---

## 111. In Windows PowerShell 5.1 a native tool's redirected stderr is an error

**Symptom.** A worker started with `$ErrorActionPreference='Stop'` (pitfall 57) ends in its `catch`
although the tool it ran succeeded: adb, reg or netsh printed one warning to stderr, and that call
had `2>$null` or `2>&1`. Without `Stop` the same call leaves `$?` false on exit 0, so an `if ($?)`
after it takes the failure branch. A merged capture saved with `Out-String` holds, for each
warning line, an error block instead of the line: `tool : warn`, the script position, the
`CategoryInfo` and `FullyQualifiedErrorId : NativeCommandError`.

**Cause.** Windows PowerShell 5.1 turns every stderr line of a native command into an
`ErrorRecord` as soon as that stderr is redirected inside PowerShell. Measured on 5.1.26100 with a
tool that prints `out`, then `warn` to stderr, and exits 0:

| In the worker | `$?` | Under `Stop` |
|---|---|---|
| `tool` (stderr not redirected) | True | runs on |
| `tool 2>&1` | False | throws `RemoteException: warn` |
| `tool 2>$null` | False | throws `RemoteException: warn` |
| `tool 2>&1 \| Out-String` | - | throws |

`$LASTEXITCODE` was right in every row. PowerShell 7.2 changed this (Microsoft Learn,
about_Preference_Variables: redirected native stderr no longer goes into `$Error` or follows
`$ErrorActionPreference`; in 7 `$?` follows only the exit code), so a worker tried under `pwsh` 7
passes and the batch's `powershell` 5.1 fails, the same split as pitfall 110.

**Fix.** Keep the stderr stream away from PowerShell, or keep `Stop` away from it, and judge a
native tool by its exit code. Each form was measured on 5.1.26100 under `Stop`:

- Merge or drop it inside the child: `cmd /d /c "tool args 2>&1"` returns `out` and `warn` as
  plain strings, `cmd /d /c "tool args 2>nul"` drops the warning; neither throws, and `$?` and
  `$LASTEXITCODE` follow the exit code.
- Or lower the preference for that one call, which needs no inner quotes in a `-Command`
  one-liner: `$o = & { $ErrorActionPreference = 'Continue'; tool 2>&1 }` - no throw, the outer
  `Stop` stays, `$LASTEXITCODE` is set.
- Or scope `Stop` to the reads: run the worker under `SilentlyContinue` and put
  `-ErrorAction Stop` on each read that must stop it. A tweaker's restore worker does exactly this
  with `reg ... 2>$null` and a `$LASTEXITCODE` check.
- After a native tool test `$LASTEXITCODE -eq 0`, never `$?` (pitfall 110's `&&` and `||` rows).
- Before a merged capture goes into a file, make each item text: `$o | ForEach-Object { "$_" }`
  gives `out` and `warn`, where `Out-String` gives the error block.

---
