# Embedded PowerShell (Windows PowerShell 5.1)

Traps in the PowerShell a batch tool runs: 5.1 syntax and behaviour, aliases, error handling, native tools, encodings and .NET calls. Part of the `batch-pitfalls` catalog; the numbers are the catalog's own. Rules that are not numbered pitfalls are in the `embedded-powershell` skill: 5.1's `ConvertFrom-Json` hands a JSON array down the pipeline as one object, what `Add-Type` and a PowerShell start cost on a startup path, and how to keep a `-Command` string out of cmd's reach.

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
112. [In Windows PowerShell 5.1 `Invoke-WebRequest` asks a question unless `-UseBasicParsing` is given](#112-in-windows-powershell-51-invoke-webrequest-asks-a-question-unless--usebasicparsing-is-given)
113. [In Windows PowerShell 5.1 a native tool's binary stdout is turned into text](#113-in-windows-powershell-51-a-native-tools-binary-stdout-is-turned-into-text)
114. [A batch started from PowerShell 7 hands 7's module path to `powershell`, and some of 5.1's commands stop working](#114-a-batch-started-from-powershell-7-hands-7s-module-path-to-powershell-and-some-of-51s-commands-stop-working)
115. [In Windows PowerShell 5.1 `@()` around a `List[object]` made by `New-Object` throws](#115-in-windows-powershell-51--around-a-listobject-made-by-new-object-throws)
116. [An elevated Windows PowerShell 5.1 turns on SeDebugPrivilege, and the programs it starts have it on](#116-an-elevated-windows-powershell-51-turns-on-sedebugprivilege-and-the-programs-it-starts-have-it-on)
117. [Windows PowerShell 5.1 compares strings linguistically, so `-eq` and hashtable keys take two names for one](#117-windows-powershell-51-compares-strings-linguistically-so--eq-and-hashtable-keys-take-two-names-for-one)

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

**Fix.** Stay inside PowerShell/.NET for the write: `Set-ItemProperty` on the key
path with `Registry::` in front, which takes every hive spelling (`HKLM`,
`HKEY_LOCAL_MACHINE`, `HKU`, `HKCR`). Converting the hive to a drive is not enough:
only `HKLM:` and `HKCU:` exist by default, so an `HKU` or `HKCR` key has no drive, and
the long `HKEY_...` names that `reg query` prints match no drive name (measured on
5.1.26100 with `Test-Path -LiteralPath` and `Get-PSDrive -PSProvider Registry`):

```powershell
# before  (quote in $d arrives mangled)
reg add $k /v $n /t REG_SZ /d $d /f

# after
Set-ItemProperty -LiteralPath ('Registry::' + $k) -Name $n -Value $d
```

---

## 45. A hidden PowerShell child that prompts hangs the parent forever

**Symptom.** A screen draws its header and then nothing. Output appears only after the
user types something. `start /min /wait` never returns.

**Cause.** A PowerShell child that asks a question waits for the answer. It asks when a
**mandatory** parameter is missing from the command altogether ("Supply values for the
following parameters:"), for `Read-Host` and for a confirmation, and
`$ErrorActionPreference='SilentlyContinue'` suppresses none of them. Under
`start "" /min /wait` the prompt is drawn in a minimized window nobody is looking at, and
the parent blocks on `/wait` indefinitely. A parameter goes missing when it is left out, or
when cmd expands an unset `%VAR%` in the `-Command` text to nothing, so the argument is gone
before PowerShell reads the line:

```bat
rem TOOL_SRC unset: PowerShell runs Get-Content with no path and asks for Path
start "" /min /wait powershell -NoProfile -Command "$c = Get-Content %TOOL_SRC%; ..."
```

A value that arrives as `$null` or empty does not prompt. An unset `$env:` variable fails
parameter binding (`Out-File -FilePath $env:TOOL_SIG` stops with *Cannot bind argument to
parameter 'FilePath' because it is null.*), so does an empty string, and `SilentlyContinue`
swallows both: the worker goes on without writing. A named parameter whose `%VAR%` vanished
does not prompt either (*Missing an argument for parameter 'FilePath'*), and neither does a
piped cmdlet whose parameter the pipeline could fill: `$sg | Out-File` with no path fails at
once with *Cannot process argument because the value of argument "path" is null*, while
`Out-File -InputObject $sg` with no path asks for `FilePath`. So a case-collision (pitfall 38)
or a typo'd hand-off name hangs the parent only through a bare `%VAR%` argument; read as
`$env:VAR`, it loses the answer silently (the errors measured on 5.1.26100 under
`-NonInteractive`; the hang itself was not run).

**Detection.** Review rule: a PowerShell child started hidden or minimized without
`-NonInteractive`, a cmdlet argument written as `%VAR%` inside a `-Command` string, and a
`Read-Host` or a confirmation in such a child. Every environment variable a child depends
on should be set immediately before the `start` line, and any cmdlet taking a path from
`$env:` should be guarded.

**Fix.** Start a hidden child with `-NonInteractive`, which turns every prompt into an
error (Microsoft Learn, about_PowerShell_exe): the missing path above then stops at once
with *Cannot process command because of one or more missing mandatory parameters: Path.*,
and a `try{...}catch{exit 1}` worker exits 1, under `SilentlyContinue` too (measured on
5.1.26100). Hand values over in environment variables rather than as `%VAR%` in the
command text, and guard a cmdlet on the value being present, so a missing hand-off is
skipped on purpose; unguarded, the unset variable fails binding, which `SilentlyContinue`
hides:

```powershell
if($env:TOOL_SIG){ $sg | Out-File -LiteralPath $env:TOOL_SIG -Encoding ASCII }
```

When testing such a child, run the harness once with stdin attached (not `< nul`) — the
redirect makes a prompt fail instantly and hides exactly this bug.

**A Ctrl+C while it starts can hang it too.** Every process on the console gets each Ctrl+C
(pitfall 78). In the first second or two of a `powershell.exe` start, a Ctrl+C or Ctrl+Break
killed the child, was lost, or ended it with exit 0, 1 or 5, and a Ctrl+Break twice opened the
5.1 debugger, which then waited until the child was killed three minutes later (measured earlier
in a classic console on build 26100, one series of 30 Ctrl+C and 10 Ctrl+Break). Treat an exit
that early as "not started", have the script register its Ctrl+C handler as its first statement
to narrow the window, and give every automated PowerShell child a timeout: the debugger opened
before the script's first statements could set a handler.

---

## 46. PowerShell 5.1 reads a UTF-8 `.ps1` without a BOM as ANSI

**Symptom.** Em dashes and arrows in a generated file come out as `â€"` / `Ã¢â‚¬`. The
script that wrote them looks correct in every editor.

**Cause.** Windows PowerShell 5.1 assumes the **ANSI** code page for a `.ps1` or `.psm1`
with no BOM. Every non-ASCII literal in the script is therefore already mojibake by the
time it is a string in memory; writing it back as UTF-8 encodes the mojibake faithfully.
The same asymmetry bites `Get-Content` on a UTF-8 *data* file without a BOM, the kind a
worker writes: without `-Encoding`, 5.1's `Get-Content` reads such a file in the ANSI code
page (Microsoft Learn, about_Character_Encoding). Read it with `Get-Content -Encoding UTF8`,
which in 5.1 reads UTF-8 with or without a BOM, or with `[IO.File]::ReadAllText`. Measured
on 5.1.26100: a Cyrillic name in a BOM-less JSON file came back from plain
`Get-Content -Raw` as 15 characters of mojibake, and as its 8 characters with
`-Encoding UTF8` or `ReadAllText`; with a BOM all three reads were right. PowerShell 7
reads such a file as UTF-8, so a test there passes.

The companion hazard is `Set-Content -Encoding ascii`, which maps every non-ASCII
character to `?` — a one-line command can flatten every dash and arrow in a document.

Writing differs too. PowerShell 7 writes UTF-8 without a BOM by default, while in 5.1
(Microsoft Learn, about_Character_Encoding) `Out-File`, `>` and `>>` write UTF-16LE,
`Set-Content` and `Add-Content` write the ANSI code page to a new or empty file,
`-Encoding UTF8` writes a BOM, and `Export-Csv` writes ASCII. The names `utf8NoBOM`,
`utf8BOM` and `ansi` and code-page numbers do not exist in 5.1: `-Encoding utf8NoBOM` fails
parameter binding, so the cmdlet writes nothing (measured on 5.1.26100). Write BOM-less
UTF-8 through .NET, as below; `[IO.File]::WriteAllText` takes the same encoding object for
one string.

**Detection.** Any non-ASCII character in a `.ps1` or `.psm1` that has no BOM (5.1 reads
both as UTF-8 when they have one: measured on 5.1.26100); any `-Encoding ascii` writing a
file that is not required to be ASCII.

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
`Get-Content -Raw` on a zero-byte file returns `$null` with no error, and `ConvertFrom-Json` then
outputs nothing, also under `$ErrorActionPreference='Stop'`. A restore worker that loops over the
parsed items then runs zero times, writes `0 0 0` and exits 0; the size check below passes, because
the result file holds the counts. A file that holds only white space, such as one line break,
raises no error either, but `ConvertFrom-Json` outputs one `$null`: `@($items).Count` is 1, a
`ForEach-Object` loop runs once with `$_` as `$null`, and a `foreach` loop runs zero times.
Measured on build 26100: a missing and a locked file threw with `Stop`; a 0-byte file and files
holding only CR LF, only LF, or three spaces and CR LF did not.

**Detection.** Review rule: a `powershell -Command "try{...}catch{exit N}"` worker that reads
a file (or calls any cmdlet) without `$ErrorActionPreference='Stop'` or `-ErrorAction Stop`, or
one that loops over a file's parsed content and does not refuse empty text.

**Fix.** Make errors terminating inside the worker, and still refuse an empty result on the
batch side, since "read nothing" and "read an empty file" look the same from there:

```bat
start "" /min /wait powershell -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop';try{$c=Get-Content -Encoding UTF8 -LiteralPath $env:TOOL_SRC; ... ;exit 0}catch{exit 1}"
if not "%errorlevel%"=="0" exit /b 1
for %%F in ("!out!") do if %%~zF EQU 0 exit /b 1
```

Refuse empty text in the worker, before the parse, and read the file as UTF-8 (without
`-Encoding UTF8`, 5.1 reads a BOM-less file in the ANSI code page, pitfall 46):

```powershell
$ErrorActionPreference='Stop'
try { $raw = Get-Content -Raw -Encoding UTF8 -LiteralPath $env:TOOL_SRC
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
array stays a `[byte]` and wraps to 0 (an `[int16]` wraps the same way); the `-bor` with the next
byte then yields that byte alone. A compression pointer built from `($len -band 0x3F) -shl 8` does
not wrap, even with `$len` a `[byte]`, because `-band` with the `0x3F` literal returns an `[int]`.

**Fix.** Widen before shifting: `([int]$b[$i] -shl 8) -bor [int]$b[$i + 1]`. An oracle that only
checked names would never have seen it; the port was in the output that was read.

---

## 74. An alias wins over a function of the same name

**Symptom.** A helper in an embedded PowerShell worker returns nothing, and the file it was meant
to read is gone afterwards. A logo animator defined `function RI { ... }` to read a round number
from its `go` file and called `$g = RI`: every call deleted `go`, so it waited for rounds that
kept vanishing. A standalone helper that audited a game's mods read each file with
`function rd($p)`: every call deleted the file it was given, and the mods' scripts, XML and
config files were gone, past the Recycle Bin.

**Cause.** PowerShell looks a bare name up as alias, then function, then cmdlet, then program
(about_Command_Precedence, Microsoft Learn), so `RI` ran the built-in alias `ri`, Remove-Item.
Windows PowerShell 5.1 starts with 151 aliases, `%` and `?` among them, and `ri`, `rd`, `rm`,
`del`, `erase` and `rmdir` (Remove-Item), `r` (Invoke-History, which runs the previous command
again), `sc` (Set-Content), `gc`, `gm`, `h` and `sl`. Modules add more as they load, and a script
loads one with its first cmdlet: Microsoft.PowerShell.Utility (the first `Write-Output`,
`Get-Date` or `Get-Alias`) adds `cfs` and `fhx`, so `(Get-Alias).Count` in a fresh session
shows 153; Microsoft.PowerShell.Management (the first `Test-Path` or `Get-ChildItem`) adds `gcb`,
`gin`, `gtz`, `scb` and `stz`, and the other in-box modules add 191, among them `gcim` and `rcim`
(CimCmdlets) and `initialize-volume` (Format-Volume, Storage). A function named `gtz` ran until the
first `Test-Path`; after it, `gtz` was Get-TimeZone (measured on 5.1.26100). Defining a function
with such a name is legal and silent, and neither a scope (`function global:rd`) nor an assignment
to `${function:rd}` gets past the alias.

**Detection.** `extract_ps.py` reports `ps-alias-function` for a `function`, `filter` or
`workflow` definition (the body's `{` follows the name and its `$` parameters, so prose and
another language's functions are not one), an assignment to `$function:` or a
`Set-Item`/`New-Item` on a `function:` path, whose name is in `scripts/ps51_aliases.txt`, in a
one-liner or a whole `.ps1` or `.psm1`, comments left out (`tests/psnames_regression.cmd`,
`tests/ps1_regression.ps1`). The plugin's alias hook refuses such a definition before it is
written: in a `.ps1`, `.psm1`, `.cmd` or `.bat` file, a PowerShell command, the part of a Bash
command that reaches PowerShell, or an MCP tool that runs a command or writes a file
(`tests/test_alias_guard.py`). A harness can parse the worker and ask `Get-Alias -Name` about
every function name.

**Fix.** Give helpers a prefix no alias uses (`AnRead`, `ToolWait`) or a Verb-Noun name no alias
uses (`Read-ModFile`; some module aliases are Verb-Noun too, such as `Get-AppPackage`), and check
a new name with `Get-Alias -Name X` in a `-NoProfile` session after importing the modules the
script uses; `-NoProfile` on the worker keeps a user's own aliases out as well. A fixture that
defines such a name on purpose carries `alias-shadow-ok` on the definition's line: the hook lets
it through, and the analyzer still reports it.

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
closed, so the parse fails and nothing in the worker or the `-Command` one-liner runs at all, not
even the lines before the lookup (measured: a one-liner that began with `Write-Output before`
printed only the parse errors and exited 1). A worker that walks a `BufferCell[,]` or any 2-D
array this way never starts. Assign the cell to a variable first, or wrap the lookup in
parentheses. `extract_ps.py` reports it as `ps-index-in-call`. PowerShell 7.4 and later parse the
shape (read in the PowerShell source, `Parser.cs`, `ElementAccessRule`, not run; 7.0 to 7.3 reject
it like 5.1), so a parse check under a current `pwsh` passes it: only the 5.1 parser
(`Validate-Embedded.ps1` on Windows) or `ps-index-in-call` catches it.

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

**Detection.** Review rule, and an easy harness grep: `Out-File -FilePath`, `-Path` on
`Set-Content`, `Add-Content`, `Get-Content`, `Test-Path` or any other provider cmdlet, and in 5.1
`-OutFile` on `Invoke-WebRequest` and `Invoke-RestMethod` (Microsoft Learn, Differences between
Windows PowerShell 5.1 and PowerShell 7.x: only from 7.1 does `-OutFile` work like `-LiteralPath`),
on a path from `TEMP`, the profile or the user.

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

**Detection.** Review rule: every `Add-Type` in a worker that compiles source: `-TypeDefinition`,
`-MemberDefinition` (the usual P/Invoke form) or `-Path` to a `.cs` file.

**Fix.** Before the compile, test the temp path against the ANSI code page. When it fails, save
`TMP` and `TEMP`, point both at a fresh folder under `%SystemRoot%\Temp` for this process only,
compile, and then put the saved values back and remove the folder:

```powershell
$nt=$null;$oTmp=$env:TMP;$oTemp=$env:TEMP;if([Text.Encoding]::Default.GetString([Text.Encoding]::Default.GetBytes([IO.Path]::GetTempPath())) -ne [IO.Path]::GetTempPath()){$nt=$env:SystemRoot+'\Temp\tool_cs_'+[guid]::NewGuid().ToString('N');[void][IO.Directory]::CreateDirectory($nt);$env:TMP=$nt;$env:TEMP=$nt}
try{ Add-Type -TypeDefinition $sig -Language CSharp }finally{ if($nt){ $env:TMP=$oTmp;$env:TEMP=$oTemp; try{ [IO.Directory]::Delete($nt,$true) }catch{} } }
```

The test is for 5.1, whose `Add-Type` compiles through the .NET Framework CodeDom (Microsoft
Learn, Add-Type, 5.1 version). In PowerShell 7 `[Text.Encoding]::Default` is always UTF-8
(Microsoft Learn, Encoding.Default), so the test never fires there, which does no harm: 7's
`Add-Type` has no CodeDom parameters and compiles in memory (read in the PowerShell source, not
run).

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
A failed parse is not. This is the out-parameter of `TryParse`; in 5.1 its `[ref]` variable must
exist before the call (`$n = 0` above), or the call throws *[ref] cannot be applied to a variable
that does not exist.* A cast is no safer: `[int]$x` throws on junk text, but turns an empty or
unset value into 0 without a word, the same 0 a failed parse leaves (measured on 5.1.26100).

---

## 110. A batch's `powershell` is 5.1: PowerShell 7 operators and `Join-String` fail there

**Symptom.** A one-liner that works in a PowerShell 7 window, or passes `Validate-Embedded.ps1`
under `pwsh` in a Linux sandbox, fails when the batch runs it. With a PowerShell 7 operator it
fails as a whole, *Unexpected token '??' in expression or statement* or *The token '&&' is not a
valid statement separator in this version*: nothing runs, not even the statements before it, and
the exit code is 1. `Join-String` fails only its own statement (*The term 'Join-String' is not
recognized ...*): the rest of the line runs, and the exit code follows the last statement, 0 when
that one succeeded (measured on 5.1.26100).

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
| `adb devices && Write-Output ok` (a native tool) | `$global:LASTEXITCODE = $null; adb devices; if ($LASTEXITCODE -eq 0) { Write-Output ok }` |
| `reg query $k \|\| exit 1` (a native tool) | `$global:LASTEXITCODE = $null; reg query $k; if ($LASTEXITCODE -ne 0) { exit 1 }` |
| `1..3 \| Join-String -Separator ','` | `(1..3) -join ','` |

The `if` forms match the PowerShell 7 operators for scalar values. Use them as the right side of
an assignment, as in the table; inside an argument or a larger expression wrap them in `$( )`,
because `(if ...)` parses in 5.1 and fails only when it runs, with *The term 'if' is not
recognized*. The `if` form also unrolls a collection: a one-element array comes back as its
element and an empty one as `$null` (measured on 5.1.26100), where `??` returns its left-hand
operand as it is (Microsoft Learn, about_Operators); write `, $a` in the branch to keep an array.

After a cmdlet `$?` is the test; after a native tool it is `$LASTEXITCODE`. A tool that is not
found does not set `$LASTEXITCODE` at all, so the test reads the previous tool's code (measured:
0 after an earlier `cmd /d /c exit 0`, and the success branch ran). The native rows therefore
clear it first, through `$global:`: a plain `$LASTEXITCODE = $null` inside a function makes a
local copy that hides the tool's code (measured). Under `Stop` a missing command throws instead.
In 5.1 `$?` also turns false when the tool wrote to a stderr redirected inside PowerShell, even
on exit 0, so `tool 2>&1; if ($?) { b }` skips `b` after a success (measured; pitfall 111).
`extract_ps.py` reports all six as `ps-not-in-51` in a one-liner
started with `powershell`, never `pwsh` (a batch that calls `pwsh` has 7). It reads code only:
text in quotes and comments, the `?` alias of `Where-Object`, `$?` and wildcard arguments such as
`-Filter ??` stay clean. On Windows `Validate-Embedded.ps1` parses with 5.1 and rejects the
operators as well; `Join-String` gets past every parse check. `ps-not-in-51` also reports the
other 6/7-only syntax, commands, parameters, types, literals and .NET members, and
`ps-51-differs` code that 5.1 runs but runs differently; `references/ps51-vs-ps7.md` in the
`embedded-powershell` skill lists each with its 5.1 form.

---

## 111. In Windows PowerShell 5.1 a native tool's redirected stderr is an error

**Symptom.** A worker started with `$ErrorActionPreference='Stop'` (pitfall 57) ends in its `catch`
at the first line adb, reg or netsh writes to stderr, when that call has `2>$null` or `2>&1`: one
warning from a call that would have succeeded is enough. When PowerShell reads the tool's output
(`$o = tool 2>&1`, `$null = tool 2>$null`, `| Out-Null`, `>$null`), the throw stops the tool at that
line or soon after and `$LASTEXITCODE` reads -1, so its work may be cut short; a bare `tool 2>$null`
or `tool 2>&1` runs to its end, and `catch` then sees the tool's own exit code (both measured). The
batch reports a failure either way. Without `Stop` the same call leaves `$?` false on exit 0, so an
`if ($?)` after it takes the failure branch. A merged capture saved with `Out-String` turns the
first stderr line into an error block (`tool : warn`, the script position, the `CategoryInfo` and
`FullyQualifiedErrorId : NativeCommandError`) and holds the later stderr lines as bare text.

**Cause.** Windows PowerShell 5.1 turns every stderr line of a native command into an
`ErrorRecord` as soon as that stderr is redirected inside PowerShell. Measured on 5.1.26100 with a
tool that prints `out`, then `warn` to stderr, and exits 0:

| In the worker | `$?` | Under `Stop` |
|---|---|---|
| `tool` (stderr not redirected) | True | runs on |
| `tool 2>&1` | False | throws `RemoteException: warn` |
| `tool 2>$null` | False | throws `RemoteException: warn` |
| `tool 2>&1 \| Out-String` | - | throws |

Without `Stop`, `$LASTEXITCODE` was right in every row (under `Stop` the throw ends the pipeline,
which stops a tool whose output PowerShell reads, and `$LASTEXITCODE` then reads -1, as the symptom
says). PowerShell 7.2 changed this (Microsoft Learn,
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
- After a native tool test `$LASTEXITCODE -eq 0`, never `$?` (pitfall 110's `&&` and `||` rows),
  and make sure the tool ran: a command that is not found leaves the previous `$LASTEXITCODE`, so
  set `$global:LASTEXITCODE = $null` before the call, or run under `Stop`, where a missing command
  throws.
- Before a merged capture goes into a file, make each item text: `$o | ForEach-Object { "$_" }`
  gives `out` and `warn`, where `Out-String` gives the error block.

---

## 112. In Windows PowerShell 5.1 `Invoke-WebRequest` asks a question unless `-UseBasicParsing` is given

**Symptom.** A worker that reads a page, a version file or an API answer with `Invoke-WebRequest`
stops working once the PC has the December 2025 updates. Started hidden or minimized, it never
returns, and the batch waits on `start "" /min /wait` (pitfall 45). Started with `-NonInteractive`,
it fails on every run with *Windows PowerShell is in NonInteractive mode. Read and Prompt
functionality is not available.* In a visible window it shows *Security Warning: Script Execution
Risk* and waits for an answer; Enter, the default answer, cancels the call (KB5074596). The same
line passes a test under PowerShell 7.

**Cause.** Since the December 9, 2025 update for CVE-2025-54100, Windows PowerShell 5.1's
`Invoke-WebRequest` asks that question before it parses a page, and only `-UseBasicParsing` avoids
it (Microsoft Learn, Invoke-WebRequest, 5.1 version; KB5074596 adds that an automated script can
hang there waiting for input). In 5.1 `curl` and `wget` are aliases of `Invoke-WebRequest` (the
same page, and `Get-Alias` on 5.1.26100), so `curl $u` asks as well, and curl's own options do not
bind: `curl -sSL -o NUL $u` failed with *A parameter cannot be found that matches parameter name
'sSL'.* PowerShell 6 and later parse basically only and never ask, and the cmdlet's one alias there
is `iwr` (the 7.6 version of the page), so `curl` runs `curl.exe`: a test under `pwsh` passes both
lines.

Measured on 5.1.26100 under `-NonInteractive`, on a local `file:///` URI: without the switch the
call threw the error above, which reached `catch` without `Stop`; with `-UseBasicParsing` it
returned the file; `curl $u` threw the same error; `Invoke-RestMethod` on the same URI did not ask.
The question comes when the response is parsed: `(Invoke-WebRequest $u).Content` and
`-OutFile` with `-PassThru` asked, while `-OutFile` alone saved the file without asking. The 5.1
page names no such exception, and the KB asks for the switch on every call. The hang in a hidden
window is the KB's statement; it was not run here.

**Detection.** `extract_ps.py` reports `ps-51-differs` for `Invoke-WebRequest` or `iwr` without
`-UseBasicParsing` unless `-OutFile` alone takes the response, and for every `curl` or `wget`, in a
one-liner started with `powershell` (never `pwsh`) and in a `.ps1` or `.psm1` without
`#Requires -Version 6` or later or `#Requires -PSEdition Core`. Review rule beside it: a PowerShell
child started hidden or minimized without `-NonInteractive` (pitfall 45).

**Fix.** Pass `-UseBasicParsing` on every call, which PowerShell 7 accepts as well; write
`curl.exe` in full where curl's own options are meant; and start every hidden worker with
`-NonInteractive`, so a question that is left becomes an error and the worker exits 1 instead of
waiting (pitfall 57 shows the `start` line, pitfall 9 a whole download):

```powershell
# before: asks in 5.1 (an error under -NonInteractive, a hang in a hidden window); -sSL does not bind
$j = (Invoke-WebRequest $env:TOOL_API).Content | ConvertFrom-Json
curl -sSL -o $env:TOOL_OUT $env:TOOL_URL

# after
$j = (Invoke-WebRequest -UseBasicParsing -Uri $env:TOOL_API).Content | ConvertFrom-Json
curl.exe -sSL -o $env:TOOL_OUT $env:TOOL_URL
```

---

## 113. In Windows PowerShell 5.1 a native tool's binary stdout is turned into text

**Symptom.** A file that a worker saves from a native tool's standard output is broken:
`adb exec-out screencap -p > shot.png` or `curl.exe -sSL $u > tool.zip` inside a `powershell`
worker leaves a file that is not the picture or the archive the tool sent, and so does capturing the
output in a variable to write it out later. Under PowerShell 7.4 and later the same `>` line keeps
the bytes, so a test under a current `pwsh` passes it.

**Cause.** Before 7.4, PowerShell converts a native program's standard output into .NET strings
when it captures, pipes or redirects it, and the conversion corrupts binary data (Microsoft Learn,
about_Pipelines, "Using native commands in the pipeline"); in 5.1 `>` then writes those strings as
UTF-16LE text (about_Character_Encoding, pitfall 46). Measured on 5.1.26100:
`$o = & cmd.exe /d /c type C:\Windows\System32\sort.exe` gave 231 strings, and those strings,
encoded back with the console's output code page (437 in that run) and CR LF line ends, came to
49,357 bytes against the file's 49,152, with a different hash: nothing rebuilds the original from
them. PowerShell 7.4 and later keep the bytes when the output is redirected to a file or piped into
another native program, though not once stderr is merged into it (`2>&1`), says the same page; a
capture into a variable is not part of that change.

**Detection.** Review rule: in a worker or a `-Command` one-liner, a native program whose standard
output is binary (`adb exec-out`, `curl.exe` without `-o`, an archiver or encoder writing to its
standard output, `type` of a binary file) captured in a variable, piped, or redirected with `>`. No
parse check sees it.

**Fix.** Keep the bytes away from PowerShell. Let the tool write the file itself:
`curl.exe -sSL -o $f $u`, or on a phone `adb shell screencap -p /sdcard/shot.png`, then
`adb pull /sdcard/shot.png $f`, and remove the copy on the phone afterwards. Or redirect in cmd,
which opens the file and hands it to the tool as its output: from a worker as
`cmd /d /c "adb exec-out screencap -p > shot.png"`, or, simpler, in the batch itself. A worker that
needs the bytes then reads the file with `[IO.File]::ReadAllBytes`.

```bat
rem before: the PNG goes through PowerShell 5.1's strings and lands as UTF-16 text
powershell -NoProfile -NonInteractive -Command "adb exec-out screencap -p > $env:TOOL_SHOT"

rem after: cmd opens the file and hands it to adb as its output
adb exec-out screencap -p > "%TOOL_SHOT%"
```

---

## 114. A batch started from PowerShell 7 hands 7's module path to `powershell`, and some of 5.1's commands stop working

**Symptom.** A batch tool works from Explorer and from a cmd window, but started from a PowerShell 7
prompt, from a harness or driver running under `pwsh`, or from an agent's shell that is `pwsh`, some
of its `powershell` one-liners fail while the others run as before. With PowerShell 7.7.0:

- `Get-ExecutionPolicy`, `Set-ExecutionPolicy`, `ConvertTo-SecureString`, `Get-Acl`,
  `Get-AuthenticodeSignature` and `Get-Credential`: *The 'Get-ExecutionPolicy' command was found in
  the module 'Microsoft.PowerShell.Security', but the module could not be loaded.*
- `Get-FileHash`, `New-Guid`, `Format-Hex`, `New-TemporaryFile`, `Import-PowerShellDataFile` and
  `ConvertFrom-SddlString`: *The term 'Get-FileHash' is not recognized as the name of a cmdlet,
  function, script file, or operable program.*
- `Expand-Archive` unpacks nothing. On a line with `-ExecutionPolicy Bypass` it stops at *Cannot
  find an overload for "ExtractToDirectory" and the argument count: "3".*, and `$?` after it is
  still True; `RemoteSigned` and `Unrestricted` give the same error. Under `Restricted`, the
  policy of a Windows client where none is set, it *could not be loaded*, and neither could
  `Compress-Archive`, `Get-WinEvent` or `Test-WSMan`.
- `Install-Module`: *could not be loaded*, under every policy.

`Get-Date`, `Write-Host`, `ConvertTo-Json`, `Get-ChildItem`, `Get-ItemProperty`, `Start-Process`,
`Get-CimInstance` and `Get-WmiObject` work as before, so the line that fails looks like the faulty
one. The batch need not notice: a one-liner's exit code follows its last statement (pitfall 110),
so one whose last statement works still exits 0, and a batch that gates only on the exit code takes
the missing answer for a result.

**Cause.** PowerShell 7 puts its own module folders first in `PSModulePath` and takes them out
again only for a `powershell.exe` it starts directly. A `cmd.exe` it starts, which is what runs a
batch, inherits the unmodified value and hands it on. Windows PowerShell 5.1 then looks in 7's
folders first and can resolve the name of a module both versions ship to 7's version, which it
cannot load: module autoloading breaks, and cmdlets fail with `CommandNotFoundException`
(Microsoft Learn, about_PSModulePath, "Starting Windows PowerShell from PowerShell 7").

Measured with PowerShell 7.7.0, unpacked from its zip package, starting a batch whose lines are
`powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "..."`, on 5.1.26100; the
other four policies were then tried on a 5.1 started with the module path that batch got. The
`cmd.exe` was handed `Documents\PowerShell\Modules`, `Program Files\PowerShell\Modules` and the
`Modules` folder of 7's own program folder, ahead of the machine's two `WindowsPowerShell` folders,
and 5.1 kept that list as it was. The page's example of a module 5.1 cannot load,
Microsoft.PowerShell.Utility, did load here, under every policy; which commands go depends on what
7's folder for a module holds:

- **A manifest and nothing else: Microsoft.PowerShell.Utility, Management and Host, CimCmdlets.**
  7's manifest asks for PowerShell 3.0 and names the module's DLL
  (`NestedModules = @("Microsoft.PowerShell.Commands.Utility.dll")`), which 7 keeps in its program
  folder, not in the module folder. 5.1 takes the manifest and loads its own DLL of that name: the
  module is listed as version 7.0.0.0 from 7's folder, and `Get-Date` runs from 5.1's assembly in
  the GAC. Every name on 7's list that 5.1's DLL has works this way (99 names in Utility, 65 in
  Management, each resolved in a fresh 5.1), and a cmdlet 7 no longer lists, such as
  `Get-WmiObject` or `Get-EventLog`, comes from 5.1's own module. The six commands of the second
  bullet are cmdlets on 7's list but script functions in 5.1's own module: 7's manifest claims
  them and 5.1's DLL does not hold them, so they are not recognized, called first or after
  `Get-Date`, and the alias `fhx` goes with them.
- **A manifest with `.ps1xml` files: Microsoft.PowerShell.Security, Diagnostics and
  Microsoft.WSMan.Management.** Since PowerShell 7.3 the Security folder holds
  `Security.types.ps1xml`, and 5.1 has those type members already: the import fails (*The member
  AuditToString is already present*) and none of the module's 15 cmdlets loads, whatever the
  policy. The other two load like the first group where the policy lets their files run, and
  not at all under `Restricted`; `AllSigned` refused them too, on a machine that does not list
  7's signer as a trusted publisher.
- **Modules 7 bundles from the PowerShell Gallery.** These change from release to release. 7.7.0
  and 7.6.10 bundle Microsoft.PowerShell.Archive 1.2.7, which 5.1 finds before its own 1.0.1.0.
  Where the policy lets its `.psm1` run, `Compress-Archive` works, but this `Expand-Archive` calls
  `ExtractToDirectory` with three arguments, an overload 5.1's .NET Framework does not have. The
  releases before them bundle 1.2.5 or 1.2.6, which were not run here. 7.7.0's PackageManagement
  1.4.8.1 comes without its DLLs for the .NET Framework, and its PowerShellGet 2.2.6 cannot load
  without them.

The first group is the same in each minor release from 7.0.0 to 7.7.0: the Utility manifest asks
for PowerShell 3.0, names the same DLL and lists the same six names, and the folder holds nothing
else (PowerShell's source at those eight tags; only 7.7.0 was run).

`Restricted` prevents `.ps1xml` and `.psm1` files from running (Microsoft Learn,
about_Execution_Policies), but 5.1's own modules loaded under every policy, so a run from a cmd
window shows none of this.

`Get-ExecutionPolicy` alone exited 1, a `try{...}catch{exit 1}` worker under `Stop` exited 1, and
`Get-ExecutionPolicy; 'done'` printed the error and `done` and exited 0. PowerShell 7 took its
folders out only where it ran `powershell.exe` as a command (`& powershell.exe ...` got the three
Windows PowerShell folders); `Start-Process powershell.exe` and `[Diagnostics.Process]::Start`
handed 7's value on, as cmd does.

**Detection.** Review rule: a batch that calls `powershell` without clearing `PSModulePath` first,
when it may be started from PowerShell 7; and a runner under `pwsh` that starts `cmd`, or
`powershell` through `Start-Process` or a `ProcessStartInfo`, with its own environment. No static
check sees it: the batch is the same either way, and the shell it is started from decides. When a
one-liner says that a built-in command *could not be loaded* or *is not recognized* (each is a
`CommandNotFoundException`), print the variable in the batch with `set PSModulePath`: 7's folders,
such as `Documents\PowerShell\Modules`, stand before the `WindowsPowerShell` ones.

A test can stage both failures without PowerShell 7, with a folder put first in `PSModulePath`
(measured on 5.1.26100). A `Microsoft.PowerShell.Utility` folder whose manifest follows 7's
(`PowerShellVersion = "3.0"`, `NestedModules = @("Microsoft.PowerShell.Commands.Utility.dll")`,
`Get-Date` and `Get-FileHash` in `CmdletsToExport`) loads, runs `Get-Date` and leaves `Get-FileHash`
not recognized. The same folder with a manifest that asks for `PowerShellVersion = "7.4"` gives
*could not be loaded* for both. A stand-in that points `NestedModules` at another DLL also fails on
`Get-Date`, which the real 7 does not.

**Fix.** Clear the variable in the batch before its first `powershell` call, after `setlocal` so the
change stays in the batch's own environment:

```bat
setlocal
rem from PowerShell 7, cmd hands 7's module folders on; with the variable cleared, 5.1 builds its own
set "PSModulePath="
```

Windows PowerShell then builds its default value at startup from the CurrentUser, AllUsers and
`$PSHOME` module paths (Microsoft Learn, about_PSModulePath). Measured through the same chain: with
that line in the batch, every one-liner gave the output and the exit code it gives from a cmd
window, and the rebuilt value held `Documents\WindowsPowerShell\Modules`,
`Program Files\WindowsPowerShell\Modules` and `System32\WindowsPowerShell\v1.0\Modules`. A folder
that only the inherited value named is no longer searched (a user-level `PSModulePath` is still
used as defined, the same page), so a worker that needs a module from one imports it by its full
path. A runner removes the variable from the child's environment instead:
`$psi.EnvironmentVariables.Remove('PSModulePath')` next to its PATH line (pitfall 73), or in
PowerShell 7.4 and later `Start-Process -Environment @{ PSModulePath = $null }` (the same page).

---

## 115. In Windows PowerShell 5.1 `@()` around a `List[object]` made by `New-Object` throws

**Symptom.** A cleanup loop in a `finally` block never runs its body. Its header,
`foreach ($p in @($started))`, throws *Argument types do not match* (`System.ArgumentException`).
Under the default error action only that statement is skipped: the script goes on and exits 0, and
an error record is the only trace. Under `$ErrorActionPreference = 'Stop'` the script ends there
with exit 1, and the rest of the cleanup and the result line after it never run, although the work
before it succeeded.

**Cause.** In Windows PowerShell 5.1, `@($l)` throws when `$l` is a
`System.Collections.Generic.List[object]` returned by `New-Object`, empty or not, wherever the `@()`
stands: an assignment, a `foreach` header, before a pipeline, `@($l).Count`, in a function, a
`catch` or a `finally` block. The loop, its own `try`/`catch` and the `finally` are not the cause.
The parser accepts the line, so only running it shows the error; a `try`/`catch` or a `trap` catches
it. A list made with `[System.Collections.Generic.List[object]]::new()` runs, but cast to
`[psobject]` it fails the same way, and `$l -is [psobject]` is True for a `New-Object` list and
False for a `::new()` one: the results fit a list wrapped in a PSObject (the binder was not traced).
Not affected: `List[string]`, `List[int]` and `List[psobject]` from `New-Object`, `ArrayList`,
`[object[]]$l`, `$l.ToArray()`, `foreach ($x in $l)`, `@($l, $m)` and
`@($l | ForEach-Object { $_ })`. Measured on 5.1.26100, each case in a fresh
`powershell.exe -NoProfile -NonInteractive -File`; PowerShell 7 was not run.

**Detection.** Review rule: `@()` around a variable that holds a `List[object]` from `New-Object`,
`@($x).Count` included. No parse check sees it.

**Fix.** Turn the list into an array with `.ToArray()`, iterate it directly
(`foreach ($x in $l)`), or create it with `::new()`:

```powershell
# before: throws in 5.1; under Stop the script ends here and the rest of the cleanup never runs
$started = New-Object System.Collections.Generic.List[object]
try { ... } finally { foreach ($p in @($started)) { try { $p.Kill() } catch {} } }

# after
$started = New-Object System.Collections.Generic.List[object]
try { ... } finally { foreach ($p in $started.ToArray()) { try { $p.Kill() } catch {} } }
```

---

## 116. An elevated Windows PowerShell 5.1 turns on SeDebugPrivilege, and the programs it starts have it on

**Symptom.** A batch that an elevated PowerShell launcher or test harness starts as a native command
or with `[Diagnostics.Process]::Start` shows SeDebugPrivilege (*Debug programs*) enabled in
`whoami /priv`, and so do the programs that batch starts and a tool a `powershell` line runs. A
`cmd` started from a parent that has the privilege disabled shows it disabled.

**Cause.** An elevated Windows PowerShell 5.1 enables SeDebugPrivilege in its own token while it
starts, even when its parent had it disabled and its command starts nothing: read from outside, a
`powershell -Command "Start-Sleep -Seconds 6"` had it disabled at 2-9 ms and enabled from about
330-390 ms (2 of 2). What it then starts with a native command or `[Diagnostics.Process]::Start`
has it enabled, and so does what a `cmd` started that way starts (3 of 3 in each case run).
Measured on 5.1.26100 from an elevated parent that had the privilege disabled; `Start-Process` was
not tested.

**Detection.** Review rule: an elevated PowerShell that starts a batch or another program with a
native command or `[Diagnostics.Process]::Start`.

**Fix.** Turn it off in the launcher right before the start; a child started then had it disabled
(3 of 3). Keep the `try`: in a token that does not hold the privilege (measured with it removed from
the token) the call throws `Win32Exception` 1300. Without the `try`, under the default error action
the error is written and the child still starts; under `$ErrorActionPreference = 'Stop'`, or inside
a `try`/`catch` that exits 1, the launcher exits 1 and the child never starts.

```powershell
# before: the child runs with SeDebugPrivilege enabled
$p = [Diagnostics.Process]::Start($psi)

# after
try { [Diagnostics.Process]::LeaveDebugMode() } catch {}
$p = [Diagnostics.Process]::Start($psi)
```

To test it, compare SeDebugPrivilege's state in `whoami /priv /fo csv` with the state of
SeChangeNotifyPrivilege, an enabled one, rather than matching the word `Enabled` (localized output,
pitfall 26).

---

## 117. Windows PowerShell 5.1 compares strings linguistically, so `-eq` and hashtable keys take two names for one

**Symptom.** A check written in PowerShell takes two different names for one. With `-eq`, `'Maß'`
equals `'Mass'`, and a name with a soft hyphen (U+00AD) or a U+FFFD in it equals the plain name; a
hashtable keyed by name keeps one entry for both. Reading the batch through .NET adds more: a 0xFF
byte arrives as U+FFFD, and a line reader splits `:x<CR>:b` into two lines, so the check sees a
`:b` label where cmd's `goto b` failed (exit 1).

**Cause.** In Windows PowerShell 5.1, string `-eq`, `-ieq` and even `-ceq`, `-contains`, `-in`,
`switch`, and the keys of `@{}` and `[ordered]` (a culture-aware comparer that ignores case) compare
linguistically, not by code point; `-like` and `-match` do not. Measured on 5.1.26100, every
non-ASCII character built from its code point: `('Ma' + [char]0xDF) -ceq 'Mass'`,
`('x' + [char]0xAD) -eq 'x'` and `([char]0xFFFD + 'x') -eq 'x'` were True
(`([char]0xFF + 'x') -eq 'x'` was False), and an `@{}` given both spellings of Mass kept one key.
Switching the thread culture (en-US, de-DE, tr-TR, ja-JP, invariant) changed nothing; one start-up
culture was measured, and PowerShell 7 was not run. `File.ReadAllText`, `File.ReadAllLines` and
`StreamReader` decode 0xFF as U+FFFD by default (`Get-Content` without `-Encoding` reads the ANSI
code page and does not), and `ReadAllLines`, `StreamReader.ReadLine` and `Get-Content` all split at
a lone CR that cmd keeps inside the line.

**Fix.** For names another program matches byte for byte, compare with `[string]::Equals` and
`OrdinalIgnoreCase`, which was False for the three pairs `-eq` called equal, and build dictionaries
with `[StringComparer]::OrdinalIgnoreCase`, which kept the two spellings of Mass apart and still
matched `MASS`. To see a batch file as cmd does, read its bytes as Latin-1, one byte one character,
and split at LF only:

```powershell
# before: linguistic
if ($name -eq $label) { ... }
$seen = @{}

# after: ordinal, case ignored
if ([string]::Equals($name, $label, [StringComparison]::OrdinalIgnoreCase)) { ... }
$seen = [System.Collections.Generic.Dictionary[string,int]]::new([StringComparer]::OrdinalIgnoreCase)
$lines = [IO.File]::ReadAllText($path, [Text.Encoding]::GetEncoding(28591)).Split([char]10)   # a CRLF line keeps its CR
```

---
