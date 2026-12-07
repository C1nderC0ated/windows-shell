# Windows PowerShell 5.1 and PowerShell 7: what differs for a batch's PowerShell

A batch file's `powershell` is Windows PowerShell 5.1, the one every Windows ships; `pwsh` is
PowerShell 7, a separate install. A one-liner or worker tried in a PowerShell 7 window, or checked
under `pwsh` in a Linux sandbox, passes every row below and then fails, or quietly does something
else, when the batch runs it. `extract_ps.py` reports what it can see as `ps-not-in-51` (fails in
5.1) or `ps-51-differs` (runs in 5.1 but does something else); everything marked review is left to
a reader.

Each 5.1 behaviour below was measured on 5.1.26100 (ru-RU culture, ANSI code page 1252), except
where the text names a Microsoft Learn page for it or says documented; the PowerShell 7 side comes
from the Microsoft Learn page named with it, and PowerShell 7 itself was run only for the module
path in the last section. A version in parentheses is the release that added the PowerShell 6 or 7
form. Pitfalls cited by number are in the `batch-pitfalls` skill, most of them in its
[Embedded PowerShell topic file](../../batch-pitfalls/references/embedded-powershell.md); how to
run both checks is on [the skill page](../SKILL.md).

## Contents

1. [Syntax that 5.1 cannot parse](#syntax-that-51-cannot-parse)
2. [Commands and parameters 5.1 does not have](#commands-and-parameters-51-does-not-have)
3. [Runs in 5.1 but does something else](#runs-in-51-but-does-something-else)
4. [Files and encodings](#files-and-encodings)
5. [Native programs](#native-programs)
6. [.NET](#net)
7. [JSON, CSV and the web](#json-csv-and-the-web)
8. [The `powershell.exe` command line](#the-powershellexe-command-line)
9. [Getting from PowerShell 7 to the batch's 5.1](#getting-from-powershell-7-to-the-batchs-51)

## Syntax that 5.1 cannot parse

The 5.1 parser rejects the whole one-liner or script: nothing in it runs, and the exit code is 1
(pitfall 110). On Windows, `Validate-Embedded.ps1` run by `powershell.exe` parses with 5.1 and
rejects every row of this table; run by `pwsh` 7.4 or later, it accepts them. The errors are those of
`[System.Management.Automation.Language.Parser]::ParseInput` on 5.1.26100.

| PowerShell 7 writes | 5.1's parse error | Write instead | Check |
|---|---|---|---|
| `$a ?? 'none'`, `$c ??= 5`, `$ok ? 'y' : 'n'`, `a && b`, `a \|\| b` (7.0) | *Unexpected token '??' in expression or statement*; *The token '&&' is not a valid statement separator in this version* | the `if` forms in pitfall 110 | `ps-not-in-51` |
| `${a}?.Name`, `(Get-Item $p)?.Name`, `$r.data?.path`, `$a[0]?.Name` (7.1) | *Unexpected token '?.Name'* | `if ($null -ne $a) { $a.Name }` | `ps-not-in-51` |
| `${a}?[0]` (7.1) | *Unexpected token '?[0]'* | `if ($null -ne $a) { $a[0] }` | `ps-not-in-51` |
| `Start-Process notepad &`: a trailing `&` runs the pipeline as a job (6.0) | `AmpersandNotAllowed` | `Start-Job { ... }` | `ps-not-in-51` |
| a line that starts with `\|` to go on with the pipeline (7.0) | *An empty pipe element is not allowed* | end the line before with the `\|`, or with a backtick | `ps-not-in-51` |
| `[Array]::Empty[int]()`, `$list.ConvertAll[string]({ ... })`, a generic method call (7.3) | `MissingArrayIndexExpression`; the instance form *Array index expression is missing or not valid* | `[int[]]@()`; for another method typed arguments, so 5.1 infers the type: `[Linq.Enumerable]::Distinct([int[]]$ids)` (reflection's `GetMethod('Distinct')` throws *Ambiguous match found* on an overloaded method) | `ps-not-in-51` |
| `enum Small : byte { A = 1 }` (6.2) | `MissingTypeBody` | `enum Small { A = 1 }`, an `[int]` enum | `ps-not-in-51` |
| a `clean { }` block after `begin`, `process` or `end` (7.3) | `MissingEndCurlyBrace` | `try { ... } finally { ... }` inside `end` | review |
| `$sb.Append($a[$y, $x])` (parsed by 7.4 and later; source read, not run) | *Missing ']' after array index expression* | assign the cell first (pitfall 76) | `ps-index-in-call` |

`$a?.Name` without braces parses in both versions as the variable `a?`, which reads `$null`
(measured in 5.1; the differences page says the 7.1 operators need `${a}`). A plain `$a.Name` also
reads `$null` when `$a` is `$null`, but throws under `Set-StrictMode -Version Latest`, and `$a[0]`
throws *Cannot index into a null array* (measured), so keep the `if`. A function whose only block
is `clean { }` parses in 5.1, as a call to a command named `clean`. Checks: review.

### Parsed as something else, refused when the line runs

These get past the 5.1 parser as a command name, an unknown type or a number range, and fail only
when the statement runs, so no parse check under either version sees them: the parsed tree of
`$n = 1us` holds a command named `1us`. Byte and bit work is where they turn up; pitfall 72 is
another trap there.

| PowerShell 6 or 7 writes | 5.1 when the line runs | Write instead | Check |
|---|---|---|---|
| `0b1010`, a binary literal (7) | the command `0b1010`: *The term '0b1010' is not recognized* | `[Convert]::ToInt32('1010', 2)` | `ps-not-in-51` |
| `1u`, `255uy`, `1us`, `1ul`, `1y`, `5s` (6.2), `10n` (7.0), also on a hex number (`0xFFu`) | command names, the same error (after `+` a parse error) | `[uint32]1`, `[byte]255`, `[uint16]1`, `[uint64]1`, `[sbyte]1`, `[int16]5`, `[bigint]10` | `ps-not-in-51` after `=`, `(`, `,`, `[`, `+` or a comparison; a native argument such as `-t 10s` or `--timeout=60s` is text in both |
| `[uint]`, `[uint[]]`, `[ushort]`, `[short]`, `[ulong]` (6.2), `[semver]` (6.0) | *Unable to find type [uint]* | `[uint32]`, `[uint16]`, `[int16]`, `[uint64]`; `[version]` compares dotted numbers only, so cut a `-beta.1` or `+build` label off first | `ps-not-in-51` |
| `[ordered]::new()` (7.3) | *Unable to find type [ordered]* | `[ordered]@{}` | review |
| `'C'..'F'`, a character range (6.0) | *Cannot convert value "C" to type "System.Int32"* | `[char[]](67..70)` | `ps-not-in-51` |

The suffixes 5.1 has still work: `1l` is an `Int64`, and `1kb` parses as a number. The cast an
agent adds to get a range past 5.1 changes its meaning: `[char]'a'..[char]'c'` gives the numbers
97, 98 and 99.

## Commands and parameters 5.1 does not have

These parse in 5.1 and fail when the statement runs: *The term 'Get-Uptime' is not recognized*, or
*A parameter cannot be found that matches parameter name 'AsHashtable'*. That statement's work is
lost and the next one runs; a worker inside `try`/`catch` (pitfall 57) goes to `catch` and exits 1
on every run. Every name below was looked up with `Get-Command` and the cmdlet's parameter list on
5.1.26100; the versions are Microsoft Learn's (the differences page, the What's New pages and the
cmdlet pages). `extract_ps.py` reports all of them as `ps-not-in-51`.

| PowerShell 6 or 7 command | Added in | In 5.1 write |
|---|---|---|
| `Join-String` | 6.2 | `(1..3) -join ','` (pitfall 110) |
| `Get-Uptime` | 6.0 | `(Get-Date) - (Get-CimInstance Win32_OperatingSystem).LastBootUpTime` |
| `Remove-Service` | 6.0 | `sc.exe delete NAME`; a bare `sc` is Set-Content in 5.1 (pitfall 74) |
| `Remove-Alias` | 6.0 | `Remove-Item Alias:NAME` |
| `Test-Json` | 6.1 | `try { $null = $s \| ConvertFrom-Json; $true } catch { $false }`, which is looser: it takes `{a:1}` and `{'a':1}`, and no 5.1 form checks a `-Schema` |
| `ConvertFrom-Markdown`, `Show-Markdown` | 6.1 | nothing in the box |
| `Get-Error` | 7.0 | `$Error[0] \| Format-List * -Force` |
| `Get-SecureRandom` | 7.4 | `[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($buf)`; its `GetInt32` is not in 5.1 |
| `Start-ThreadJob` | 6.0, the ThreadJob module; 5.1 has it only once that is installed from the PowerShell Gallery | `Start-Job` |
| `ConvertTo-CliXml`, `ConvertFrom-CliXml` | 7.5 | `[Management.Automation.PSSerializer]::Serialize($o)` and `::Deserialize($s)` |

| Cmdlet | PowerShell 6 or 7 parameter | In 5.1 write |
|---|---|---|
| `ConvertFrom-Json` | `-AsHashtable` (6.0), `-Depth` (6.2), `-NoEnumerate`, `-DateKind` (7.5) | walk `$o.PSObject.Properties` for the keys; 5.1 hands a JSON array over as one object anyway ([the skill page](../SKILL.md)); a date stays a string ([below](#json-csv-and-the-web)) |
| `ConvertTo-Json` | `-AsArray`, `-EscapeHandling` | `ConvertTo-Json -InputObject @($x)`, which wrote `[{"a":1}]` for one object |
| `Split-Path` | `-LeafBase`, `-Extension` (6.0) | `[IO.Path]::GetFileNameWithoutExtension($p)`, `[IO.Path]::GetExtension($p)` |
| `Get-Content`, `Set-Content`, `Add-Content` | `-AsByteStream` (6.0) | `-Encoding Byte`, or `[IO.File]::ReadAllBytes($p)` and `WriteAllBytes` |
| `ForEach-Object` | `-Parallel`, `-ThrottleLimit` (7.0) | a plain `foreach`, or `Start-Job` |
| `Sort-Object` | `-Top`, `-Bottom` (6.0), `-Stable` (6.2) | sort, then `\| Select-Object -First 5` or `-Last 5`; a second sort key where ties must keep their order |
| `Out-String` | `-NoNewline` (6.0) | `$lines -join ''` |
| `Join-Path` | a third path | `[IO.Path]::Combine($a, $b, $c)`, or `Join-Path (Join-Path $a $b) $c` |
| `Test-Connection` | `-TargetName`, `-TcpPort`, `-TimeoutSeconds` | `-ComputerName`; `Test-NetConnection -Port` for a TCP port |
| `Get-Date` | `-AsUTC`, `-UnixTimeSeconds` (7.1) | `(Get-Date).ToUniversalTime()`, `[DateTimeOffset]::FromUnixTimeSeconds($s).UtcDateTime` |
| `Start-Process` | `-Environment` | set `$env:NAME` before the call; a child inherits it |
| every cmdlet | `-ProgressAction` (7.4) | `$ProgressPreference = 'SilentlyContinue'` |
| `Invoke-WebRequest`, `Invoke-RestMethod` | `-SkipCertificateCheck`, `-SkipHttpErrorCheck`, `-Resume`, `-Form`, `-StatusCodeVariable`, `-MaximumRetryCount`, `-RetryIntervalSec`, `-SslProtocol`, `-NoProxy`, `-Authentication`, `-Token`, `-ResponseHeadersVariable`, `-SkipHeaderValidation`, `-HttpVersion`, `-ConnectionTimeoutSeconds`, `-OperationTimeoutSeconds`, `-AllowInsecureRedirect`, `-CustomMethod` and others | `.StatusCode` and `.Headers` of the `Invoke-WebRequest` result, a retry loop, a token in `-Headers`, `-TimeoutSec`, or `curl.exe` |
| `Export-Csv`, `ConvertTo-Csv` | `-UseQuotes`, `-QuoteFields`, `-NoHeader`, `-IncludeTypeInformation` | 5.1 quotes every field; `ConvertTo-Csv -NoTypeInformation \| Select-Object -Skip 1` drops the header line |
| `Select-String` | `-Raw`, `-NoEmphasis` | `(... \| Select-String ...).Line` for the matching lines as text |
| `Tee-Object` | `-Encoding` | `Out-File` or `[IO.File]` for the file, beside the pipeline |
| `Get-Random` | `-Shuffle` (7.1) | `Get-Random -InputObject $list -Count $list.Count` |
| `Out-File`, `Set-Content`, `Add-Content` | `-Encoding utf8NoBOM`, `utf8BOM`, `ansi`, or a code page | [Files and encodings](#files-and-encodings) |

`extract_ps.py` reads a command written over several lines (backtick continuations, a here-string
argument) as one. It does not report a 7-only command that the script defines itself or probes with
`Get-Command NAME` first, and it counts a parameter set in `$PSDefaultParameterValues`
(`'Invoke-WebRequest:UseBasicParsing'`, `'*:Encoding'`) as given; a splatted parameter (`@params`)
it does not see.

Two traps sit beside these. `Write-Output` takes any extra word as data, so
`Write-Output 1 -ProgressAction SilentlyContinue` printed `1`, `-ProgressAction` and
`SilentlyContinue` instead of failing. And 5.1's `Set-Service -StartupType` takes Boot, System,
Automatic, Manual and Disabled, not AutomaticDelayedStart: write
`sc.exe config NAME start= delayed-auto` (pitfall 106). Check: `ps-not-in-51` reports
`-ProgressAction` on any command, `Write-Output` included; the `AutomaticDelayedStart` value is
review.

## Runs in 5.1 but does something else

No error, or an error somewhere else, while a test under 7 shows the intended result.

| PowerShell 6 or 7 writes | 5.1 | Write instead | Check |
|---|---|---|---|
| ``"`e[32m"``, ``"`u{2195}"`` (6.0) | the text `e[32m` and `u{2195}`, no error | `$([char]27)`, `$([char]0x2195)`; above FFFF `$([char]::ConvertFromUtf32(0x1F680))`, since `[char]0x1F680` throws | `ps-51-differs` |
| `$IsWindows` (6.0) | `$null`: `if (-not $IsWindows)` took the not-Windows branch; under `Set-StrictMode -Version Latest` the read throws | drop the test: a batch's PowerShell runs on Windows; `$PSVersionTable.PSEdition -eq 'Desktop'` is true in 5.1 | `ps-51-differs`, unless the script reads `$PSVersionTable` or `PSEdition` (then it tells the versions apart itself) |
| `$IsLinux`, `$IsMacOS`, `$IsCoreCLR` (6.0) | `$null` as well, which is the right answer on Windows; only a strict-mode read throws | nothing, or the same `PSEdition` test | review |
| `$PSStyle` (7.2) | `$null`: `'[' + ($PSStyle.Foreground.Red + 'x') + ']'` gave `[x]`; setting a member, `$PSStyle.OutputRendering = 'PlainText'`, failed (*The property 'OutputRendering' cannot be found*), which ends a worker under `Stop` | `Write-Host -ForegroundColor Red` | `ps-51-differs`; setting a member `ps-not-in-51` |
| `$PSNativeCommandUseErrorActionPreference = $true` (7.4) | an ordinary variable: under `Stop`, `cmd /d /c exit 3` did not throw | `if ($LASTEXITCODE -ne 0) { ... }` after the call (pitfall 111) | `ps-51-differs` |
| `$PSNativeCommandArgumentPassing = 'Standard'` (7.3) | an ordinary variable: an empty argument was still dropped | [Native programs](#native-programs) | `ps-51-differs` |
| `Start-Sleep 0.5`, `Start-Sleep -Seconds 0.2` (6.2) | `-Seconds` is an `Int32`, rounded: 0.4 and 0.5 waited 0 to 4 ms, 0.6 about 1 s, 1.5 about 2 s | `Start-Sleep -Milliseconds 500` | `ps-51-differs` |
| `'abc' -replace 'b', { $_.Value.ToUpper() }` (6.0) | `a abc.Value.ToUpper() c`: the block's text became the replacement | `[regex]::Replace('abc', 'b', { param($m) $m.Value.ToUpper() })`, which gave `aBc` | `ps-51-differs` |

**`Get-Date -UFormat %s` is not Unix time.** The Get-Date page defines `%s` as seconds since
1970-01-01 00:00:00 UTC. 5.1 counts local wall-clock time as if it were UTC and adds a fraction
written with the culture's decimal separator: on ru-RU at UTC+3 it gave `1793768836,20133` while
`[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()` gave 1793758036, 10,800 seconds apart, and `[int64]`
read the comma as a group separator (17937688362464, too large by ten to the power of the
fraction's digits). Age checks built on it never expire, or always do. Write
`[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()`, which 5.1 has, or
`([DateTimeOffset]$date).ToUnixTimeSeconds()` for a given date. In a batch file the one-liner
writes `%%s`, which cmd turns into `%s`. Check: `ps-51-differs`, for `%%s` in a `.cmd` or `.bat`
line too. Other specifiers changed too (the page names `%F`, added in 6.2, and `%u`, changed in
7.2): in 5.1 `-UFormat %F` printed the letter `F`, and `%u` gave 0 for a Sunday. Check: review.

**`Move-Item -Filter` moves everything.** PowerShell 6.0 and later apply `-Filter`, `-Include` and
`-Exclude` to `Move-Item` (What's New in 6.0). 5.1 ignores `-Filter`:
`Move-Item -Path src\* -Destination dst -Filter *.log -WhatIf` over `a.log` and `b.txt` listed both.
`-Include` and `-Exclude` did filter, but reported *Cannot move item because the item at ... does
not exist* for each file they skipped, which can turn a worker under `Stop` into a failure. Write
`Get-ChildItem -LiteralPath $dir -Filter *.log | Move-Item -Destination $bak`, which listed only
`a.log`. Check: `ps-51-differs`.

**`Test-Path` on an unset variable is an error, not `$false`.** PowerShell 6.2 and later return
`$false` for a `$null` or empty path (What's New in 6.2). 5.1 fails binding: *Cannot bind argument
to parameter 'Path' because it is null*, or *... because it is an empty string*. In
`if (Test-Path $env:TOOL_CFG) { load } else { write defaults }` with the variable unset, neither
branch ran, the script went on and exited 0; inside a `try` block the same line went to `catch`.
Guard the value: `if ($env:TOOL_CFG -and (Test-Path -LiteralPath $env:TOOL_CFG))` took the `else`
branch. Check: review.

**One object has no `.Count`.** PowerShell 7 gives a `[pscustomobject]` `Count`, `Length`,
`ForEach()` and `Where()` (differences page). In 5.1 a single one - one JSON object, a one-row CSV,
one `Select-Object` result - has none of them: `('{"a":1}' | ConvertFrom-Json).Count` is `$null`,
`if ($r.Count -gt 0)` over a one-row `ConvertFrom-Csv` took the nothing-found branch, `.ForEach()`
failed, and under `Set-StrictMode -Version Latest` reading `.Count` threw. Count with `@($r).Count`,
which gave 1. Not around a `List[object]` made by `New-Object`, though: 5.1 throws *Argument types
do not match* there (pitfall 115), and a list has its own `.Count`. Check: review.

**`$?` after `( )`, `$( )` and `@( )` is always true.** PowerShell 7 keeps `$?` through those three
forms (differences page), so `$x = (Get-Item $p); if (-not $?) { exit 1 }` works there. 5.1 resets
it: `$x = Get-Item -LiteralPath C:\nonexistent -ErrorAction SilentlyContinue; $?` was False, the
same inside `( )`, `@( )` or `$( )` was True, and `$o = (cmd /d /c exit 1); $?` was True with
`$LASTEXITCODE` 1. Test the bare assignment (`$x = Get-Item ...; if (-not $?)`), use
`-ErrorAction Stop` with `try`/`catch`, and after a native tool test `$LASTEXITCODE` (pitfall 110).
Check: review.

**Members PowerShell 6 added read `$null`.** Reading a member an object lacks gives `$null` with no
error. 5.1's `Get-Service` objects have `StartType` but not `StartupType`, `BinaryPathName`,
`DelayedAutoStart`, `UserName` or `Description`, so
`(Get-Service Winmgmt).StartupType -eq 'Automatic'` was False and a start-type backup built on it
stores nothing; `(Get-Process -Id $PID).Parent` is `$null`; `Test-Connection` returns
`Win32_PingStatus` (`ResponseTime`, `StatusCode`), not 7's `Latency` and `Status` (What's New in
6.0 lists the service and process members). Read `.StartType`, or `Get-CimInstance Win32_Service`
(`StartMode`, `PathName`, `DelayedAutoStart`), and `Win32_Process.ParentProcessId`. Check: review.

## Files and encodings

PowerShell 7 writes UTF-8 without a BOM by default and reads a BOM-less file as UTF-8
(about_Character_Encoding). Windows PowerShell 5.1 has a default per cmdlet, and none of them is
BOM-less UTF-8. The defaults below are documented in the Windows PowerShell part of that page; the
two preambles were measured through PowerShell's own encoding conversion, not on disk.

| 5.1 writer | Writes by default |
|---|---|
| `Out-File`, `>`, `>>` | UTF-16 LE with a BOM (a 2-byte preamble), which `for /f` reads as nothing (pitfall 89) |
| `Set-Content`, `Add-Content` on a new or empty file | the ANSI code page, Windows-1252 here (documented) |
| `Export-Csv` | ASCII (documented): a non-ASCII letter becomes `?`, as 5.1's ASCII encoder turned four Cyrillic letters into `63 63 63 63` |
| any of them with `-Encoding UTF8` | UTF-8 **with** a BOM (a 3-byte preamble), which sticks to the first field (pitfall 89) |
| `Tee-Object -FilePath` | it has no `-Encoding` in 5.1, so its file cannot be given another one |
| `Out-File -Append`, `>>` onto an existing file | the default above, whatever the file holds (documented): a log that cmd started with `echo ... >>` ends up half ANSI, half UTF-16 |

**Encoding names.** In 7, `utf8` means no BOM, and `utf8NoBOM`, `utf8BOM`, code pages by number or
name (since 6.2) and `ansi` (since 7.4) exist. 5.1 has none of them: `Out-File` takes unknown,
string, unicode, bigendianunicode, utf8, utf7, utf32, ascii, default and oem; `Set-Content`,
`Add-Content` and `Get-Content` take Unknown, String, Unicode, Byte, BigEndianUnicode, UTF8, UTF7,
UTF32, Ascii, Default, Oem and BigEndianUTF32. `-Encoding utf8NoBOM` throws a
`ParameterBindingException` (measured with `-WhatIf`), so the worker writes nothing, and inside
`try`/`catch` it exits 1 on every run. Check: `ps-not-in-51`.

**Write BOM-less UTF-8 through .NET in 5.1:**
`[IO.File]::WriteAllText($p, $text, (New-Object Text.UTF8Encoding($false)))`, whose encoding has
no preamble, or `WriteAllLines` the same way (pitfall 46). Name the encoding wherever a file leaves
the worker; a `.bat` generated with `Set-Content` is ANSI in 5.1 and UTF-8 in 7, so give it
`-Encoding Ascii` (or `Oem`). Code that names `[Text.Encoding]::Default` gets the ANSI code page in
5.1 and UTF-8 in 7 (.NET's Encoding.Default page: .NET Core and later always return UTF-8).
Check: review.

**Reading.** Without a BOM, 5.1's `Get-Content` reads the ANSI code page, while `Import-Csv`,
`Import-Clixml` and `Select-String` assume UTF-8 (about_Character_Encoding). A BOM-less UTF-8 JSON
file holding a Cyrillic name, read with `$raw = Get-Content -Raw -LiteralPath $p` and then
`$raw | ConvertFrom-Json`, gave a name of 15 characters starting with U+00D0 instead of 8 starting
with U+0422; `Get-Content -Raw -Encoding UTF8` and `[IO.File]::ReadAllText($p)` read it right, and
all of them read the same file with a BOM right. PowerShell 7 assumes UTF-8, so a test there reads
both right. Read every file a tool wrote with `-Encoding UTF8` or `ReadAllText`, a worker's hand-off
file (pitfall 57) included.
Check: `ps-51-differs` for `Get-Content` without `-Encoding` piped into `ConvertFrom-Json`; any
other such read is review.

**A `.ps1` without a BOM** is read in the ANSI code page by 5.1 (pitfall 46) and as UTF-8 by 7
(about_Character_Encoding: a BOM-less script with non-ASCII text works in PowerShell and may break
in Windows PowerShell). A script a batch writes out for `-File` must be ASCII, or UTF-8 with a BOM.
Check: review.

## Native programs

**Arguments.** 5.1 builds every native command line the Legacy way. PowerShell 7.3 changed that
(about_Parsing and `$PSNativeCommandArgumentPassing`): empty strings and embedded quotes are kept,
though in the default Windows mode `cmd.exe`, `.bat` and `.cmd` files and a few others still get
the Legacy form; 6.0 already escaped a trailing backslash (What's New in 6.0). What a Python script
that prints its command line and `sys.argv` received from 5.1:

| Arguments in PowerShell | Received in 5.1 |
|---|---|
| `'a' '' 'b'` | `a`, `b`: the empty one is gone, and every later argument moves up one |
| `'a"b'` | `ab` |
| `'{"k":"v"}'` | `{k:v}` |
| `'C:\Program Files\' 'next'` | one argument, `C:\Program Files" next`: the trailing `\` escaped the closing quote |
| `'E:\' 'next'` | `E:\` and `next`: no space, so no quotes |
| `'a \"b\" c'`, `'{\"k\":\"v\"}'` | `a "b" c`, `{"k":"v"}` |

`$PSNativeCommandArgumentPassing = 'Standard'` changed nothing in 5.1. Write for 5.1:

- Trim a trailing backslash, `$p.TrimEnd('\')`, but not on a drive root: `E:\` would become `E:`,
  which means that drive's current folder. A root has no space, so 5.1 passes it intact.
- Never pass `''` as a placeholder: build an array without that item and splat it,
  `& adb @argList`.
- Keep quotes out of arguments: hand data over in a file or an environment variable, which a child
  inherits. Where a quote must go through, escape it for the program's parser (`\"`), knowing that
  7.3 and later escape quotes themselves, so there the program also receives the backslashes
  (about_Parsing calls the change a breaking change for such workarounds; not run). Data for
  `reg.exe`: pitfall 15.

Check: review.

**Binary output.** Before 7.4, PowerShell decodes a native program's stdout into strings whenever
it is captured, piped or redirected with `>`, and the bytes are corrupted (about_Pipelines and
about_Redirection; 7.4 and later keep the bytes only for a `>` to a file or a pipe into another
native program, not for a capture in a variable or with `2>&1` merged in, pitfall 113).
`$o = & cmd.exe /d /c type C:\Windows\System32\sort.exe` gave 231 strings, and those strings,
encoded back in code page 437 with CRLF line ends, came to 49,357 bytes against the file's 49,152;
nothing recovers the original. In 5.1 `>` writes UTF-16 on top. So
`adb exec-out screencap -p > shot.png`, or `curl.exe ... > file.zip`, inside a worker writes a
broken file in 5.1 and a good one under 7.4. Let the program write the file (`adb pull`,
`curl.exe -o`), or redirect inside cmd: `cmd /d /c "adb exec-out screencap -p > shot.png"`.
Pitfall 113. Check: review.

**Standard error.** 5.1 turns a native program's stderr into error records once it is redirected
inside PowerShell (`2>&1`, `2>$null`): `$?` turns false on exit 0 and `Stop` throws; PowerShell 7.2
and later do not (pitfall 111). `$PSNativeCommandUseErrorActionPreference` does nothing in 5.1
([above](#runs-in-51-but-does-something-else)), so a non-zero exit code never throws there: test
`$LASTEXITCODE`.

**Text piped into a program** is encoded with `$OutputEncoding`, which is `us-ascii` in 5.1: four
Cyrillic letters became `63 63 63 63`, four question marks. PowerShell 7 uses UTF-8 without a BOM
(differences page). Set `$OutputEncoding = New-Object Text.UTF8Encoding($false)` before the pipe
when the program reads UTF-8, or hand the text over in a file. Check: review.

`curl` and `wget` are not programs in 5.1 at all: see
[JSON, CSV and the web](#json-csv-and-the-web).

## .NET

5.1 runs on .NET Framework, PowerShell 7 on .NET (Core); the differences page warns that a script
calling .NET directly can meet changed methods and new overloads.

**`String.Split` with a string.** .NET Framework has no `Split(string)` overload, so 5.1 binds a
string to `Split(char[])` and splits on every character; 7 binds `Split(string)` (differences
page). `'a, b'.Split(', ')` gave `a`, an empty item and `b`; `'k::v'.Split('::')` gave `k`, an
empty item and `v`; ``"l1`r`nl2`r`nl3".Split("`r`n")`` gave five items, the second one empty, and
`.Split([Environment]::NewLine)` the same. Read from a native tool's output, `$lines[1]` is then
empty and a line count comes out nearly double. Write ``-split "`r`n"`` (a regular expression;
three items) or `.Split([string[]]', ', 'None')`; for a set of characters say so:
``.Split([char[]]" `t")``. Check: `ps-51-differs`.

**`ProcessStartInfo`.** `UseShellExecute` defaults to true on .NET Framework and false on .NET Core
(.NET's page of breaking changes for a move from .NET Framework). In 5.1,
`RedirectStandardOutput = $true` without `UseShellExecute = $false` threw *The Process object must
have the UseShellExecute property set to false in order to redirect IO streams* before the program
started. Set it explicitly. Check: `ps-not-in-51`.

**Static members that read `$null`.** 5.1 reads these .NET Core additions as `$null` with no error,
so a PID file written from `[Environment]::ProcessId` is empty and date math on
`[datetime]::UnixEpoch` fails with *Cannot find an overload for "op_Subtraction"*:

| .NET (Core) | In 5.1 write |
|---|---|
| `[Environment]::ProcessId` | `$PID` |
| `[Environment]::ProcessPath` | `(Get-Process -Id $PID).Path` |
| `[datetime]::UnixEpoch` | `[DateTimeOffset]::FromUnixTimeSeconds(0).UtcDateTime` |
| `[Text.Encoding]::Latin1` | `[Text.Encoding]::GetEncoding(28591)` |
| `[Random]::Shared`; its `.Next()` then fails: *You cannot call a method on a null-valued expression* | `New-Object Random`, or `Get-Random` |

Check: `ps-51-differs` for the first four, `ps-not-in-51` for `[Random]::Shared`.

**Methods 5.1 does not have** fail with *Method invocation failed because [System.Convert] does not
contain a method named 'FromHexString'*, and the same for each row:

| .NET (Core) | In 5.1 write |
|---|---|
| `[Convert]::ToHexString($b)` | `[BitConverter]::ToString($b).Replace('-', '')` |
| `[Convert]::FromHexString($h)` | `for ($i = 0; $i -lt $h.Length; $i += 2) { [Convert]::ToByte($h.Substring($i, 2), 16) }` |
| `[IO.Path]::Join($a, $b)` | `[IO.Path]::Combine($a, $b)`; a later part that starts with `\` replaces the ones before it: `Combine('C:\a', '\b')` gave `\b` |
| `[IO.Path]::GetRelativePath($from, $to)` | `Resolve-Path -Relative`, which works from the current location |
| `[IO.Path]::TrimEndingDirectorySeparator($p)` | `$p.TrimEnd('\')`, not on a drive root |
| `[IO.Path]::Exists($p)` | `Test-Path -LiteralPath $p` |
| `[Math]::Clamp($v, $lo, $hi)` | `[Math]::Min([Math]::Max($v, $lo), $hi)` |
| `[OperatingSystem]::IsWindows()` | nothing to test: it is Windows |

Check: `ps-not-in-51`.

**Overloads with `StringComparison`.** `'abc'.Contains('B', [StringComparison]::OrdinalIgnoreCase)`
and `.Replace('B', 'x', [StringComparison]::OrdinalIgnoreCase)` have no overload in 5.1: *Cannot
find an overload for "Contains" and the argument count: "2"*. Write
`'abc'.IndexOf('B', [StringComparison]::OrdinalIgnoreCase) -ge 0` (True), and `-replace` with
`[regex]::Escape($a)` for a replace that ignores case. Check: review.

**`Add-Type` compiles C# 5.** 5.1 compiles with the .NET Framework's `csc.exe` 4.8.9221.0, which
says it supports language versions up to C# 5, and its `Add-Type -Language` offers CSharp,
CSharpVersion3, CSharpVersion2, VisualBasic and JScript; PowerShell 6.0 moved `Add-Type` to C# 7
(What's New in 6.0), and 7 compiles with Roslyn. So a P/Invoke helper, an encoder or a stub tool
that uses `$"...{x}"`, expression-bodied members (`=>`), `?.` or `?[]`, `nameof`, `out var`, tuples,
pattern matching or `using static` compiles under 7 and not in the batch's PowerShell. No compile
was run, so the error text is not shown; the compiler's limit is what was measured. Write C# 5:
`string.Format`, full method bodies, explicit null checks, an `out` variable declared before the
call. A compile that was run showed one more limit: 5.1's `Add-Type` stops on a warning.
`if (true) return 1; return 2;`, `if (false) { ... }` and a `const bool` condition each failed with
CS0162 (*Warning as Error: Unreachable code detected*), while the same code with a plain
`bool classic = false;` condition, or with `-IgnoreWarnings`, built (measured on 5.1.26100).
Pitfall 88, a temp path outside the ANSI code page, is a failure of the same 5.1 compile.
Check: review.

**Assemblies 5.1 does not load on request.** In a fresh `powershell -NoProfile`,
`[IO.Compression.ZipFile]`, `[System.Net.Http.HttpClient]`, `[System.Drawing.Bitmap]`,
`[System.Windows.Forms.Clipboard]` and `[System.Web.HttpUtility]` were unknown types, while
`[System.Net.WebClient]` resolved. PowerShell 6 and later load their own assemblies on request
(the Add-Type page). Load the assembly before the first use: after
`Add-Type -AssemblyName System.IO.Compression.FileSystem`, `ZipFile` resolved but `ZipArchive` was
still unknown (it lives in `System.IO.Compression`);
`[Reflection.Assembly]::LoadWithPartialName('System.Windows.Forms')` worked as well. To unzip,
5.1's `Expand-Archive` needs none of this. Check: review.

## JSON, CSV and the web

**`Invoke-WebRequest` asks a question in 5.1.** Since the December 9, 2025 update
(CVE-2025-54100, KB5074596), 5.1's `Invoke-WebRequest` without `-UseBasicParsing` shows a
*Security Warning: Script Execution Risk* Yes/No prompt before it parses a page, and the KB warns
that a script can hang there waiting for input (the Invoke-WebRequest page for 5.1). PowerShell 6
and later parse basically only (the Invoke-WebRequest page), so they have nothing to ask. Under
`-NonInteractive` the call failed with *Windows PowerShell is in NonInteractive mode. Read and
Prompt functionality is not available*; with `-UseBasicParsing` it returned the page, and
`Invoke-RestMethod` did not ask (measured on a `file:///` URI). The question comes when the
response is parsed: `(Invoke-WebRequest $u).Content` and `-OutFile` with `-PassThru` asked, while
`-OutFile` alone saved the file without asking (measured the same way); the page names no such
exception. A hidden worker started without `-NonInteractive` waits for an answer nobody can give
(pitfall 45's hang; the hang was not run). Pass `-UseBasicParsing` on every call, which 7 accepts
as well, and start hidden workers with `-NonInteractive`. Pitfall 112. Check: `ps-51-differs`
reports `Invoke-WebRequest` or `iwr` without `-UseBasicParsing`, except where `-OutFile` alone
takes the response.

**`curl` and `wget` are `Invoke-WebRequest` in 5.1** (`Get-Alias`; the 5.1 page lists `iwr`,
`curl` and `wget`), while PowerShell 7 defines only `iwr` (the 7 page; Microsoft's curl on Windows
page says the same of `curl`). In 5.1 `curl -sSL -o NUL $u` failed with *A parameter cannot be found
that matches parameter name 'sSL'*, and `curl $u` met the question above; `-o` alone binds
`-OutFile`, so `curl -o FILE URL` happens to download. Write `curl.exe` in full. Check:
`ps-51-differs` on every `curl` or `wget` call (not on a hashtable key, switch label or enum
member of that name).

**`-OutFile` takes wildcards in 5.1,** the way `Out-File -FilePath` does (pitfall 87); the
differences page says 7.1 made it literal (documented, not run). Keep `[` and `]` out of the path.
Check: review.

**JSON that 5.1 writes.** `ConvertTo-Json` has `-Depth 2` by default in both, but 5.1 cuts deeper
data to a type name without a word: `@{svc=@{name='x';deps=@(@{n='a';start=2})}}` became
`{"svc":{"deps":["System.Collections.Hashtable"],"name":"x"}}`, where 7.1 and later warn (the
ConvertTo-Json page). Give `-Depth` above the data's nesting; a settings backup otherwise restores
`System.Collections.Hashtable` strings. 5.1 also writes `"enabled":  true` (two spaces after the
colon) with 4-space indents, `<a>&'` as `\u003ca\u003e\u0026\u0027` and a date as
`"\/Date(1577836800000)\/"`, so a batch that searches the text with `findstr` must match those.
`-Compress` writes `{"enabled":true,"name":"x"}`, and a date written as a string
(`$d.ToString('o')`) stays readable. Check: review.

**JSON that 5.1 reads.** 5.1 keeps an ISO timestamp as a string, where 6 and later make it a
`DateTime`, and refuses a comment with *Invalid object passed in, ':' or '}' expected*, where 6 and
later accept comments (the ConvertFrom-Json page). An array arrives as one object
([the skill page](../SKILL.md)), and one object has no `.Count`
([above](#runs-in-51-but-does-something-else)). Check: review.

**CSV.** Without `-NoTypeInformation`, 5.1's `Export-Csv` and `ConvertTo-Csv` write
`#TYPE System.Management.Automation.PSCustomObject` as the first line; 6.0 made
`-NoTypeInformation` the default (differences page). A batch that reads the file with
`for /f "skip=1"` then takes the `#TYPE` line for its header. Write `-NoTypeInformation` (`-NTI`
works too). `Export-Csv` writes ASCII by default (documented), so give it `-Encoding UTF8` when a
field can hold a non-ASCII name, and strip the BOM on the batch side (pitfall 89). Check:
`ps-51-differs` for a missing `-NoTypeInformation`; the encoding is review.

## The `powershell.exe` command line

**`-File` passes every argument as a string.** Through cmd,
`powershell -NoProfile -File worker.ps1 -Sw:$false` failed before the script ran: *Cannot process
argument transformation on parameter 'Sw'. Cannot convert value "System.String" to type
"System.Management.Automation.SwitchParameter"*. `-Sw:$true`, and `-Flag:$false`, `-Flag $false`
and `-Flag 0` on a `[bool]` parameter, failed the same way; `-Sw` alone and `-N 5` on an `[int]`
worked. `pwsh` accepts `$true` and `$false` with `-File` (differences page). Pass a switch only when
it is on, give an on/off option an `[int]` or `[string]` parameter, or hand it over in an
environment variable; `-Command "& '.\worker.ps1' -Sw:$false"` also bound it. Check: review.

**The first positional argument is `-Command`.** `pwsh worker.ps1` runs the script as `-File`;
`powershell worker.ps1` reads it as `-Command` (differences page). From the script's own folder,
`powershell -NoProfile worker.ps1` failed with *The term 'worker.ps1' is not recognized*, and
`powershell -NoProfile .\worker.ps1 -Sw` ran, but as a command. Always write `-File` before the
script, with `-ExecutionPolicy Bypass` for a `.ps1` on a default Windows client
([the skill page](../SKILL.md)). Check: review.

**What makes a hidden worker prompt.** Not a version difference, but easy to get wrong. A
mandatory parameter given `$null` or `''` does not prompt: binding fails, *Cannot bind argument to
parameter 'FilePath' because it is null* (or *... an empty string*), measured under
`-NonInteractive` with an unset `$env:` hand-off. PowerShell prompts when the parameter is missing
from the command altogether and no pipeline input can bind it: cmd expanding an empty `%VAR%` out of
the `-Command` text leaves `Get-Content` with no path, which under `-NonInteractive` failed with
*Cannot process command because of one or more missing mandatory parameters: Path*. A piped
`Out-File` with no path did not prompt: its `LiteralPath` can come from the pipeline, so the call
failed instead with *Cannot process argument because the value of argument "path" is null*. Without `-NonInteractive` a hidden window waits for the answer forever
(pitfall 45). Hand values over in environment variables, and start every hidden worker with
`-NonInteractive`, which turns this prompt, `Read-Host`, a confirmation and `Invoke-WebRequest`'s
question into errors. Check: review (a path argument written as `%VAR%` inside `-Command`).

## Getting from PowerShell 7 to the batch's 5.1

**Check where the batch runs.** On Windows, run `Validate-Embedded.ps1` with `powershell.exe`, not
`pwsh`: only the 5.1 parser rejects the first table on this page. No parse catches the rest, so run
the worker itself in `powershell.exe -NoProfile -NonInteractive`, with the batch's environment,
before it goes into the batch. In a Linux sandbox there is only `pwsh`; there `ps-not-in-51` and
`ps-51-differs` are the only 5.1 checks, and every item marked review needs a reader.

**A batch started from PowerShell 7 inherits 7's module path.** PowerShell 7 puts its own module
folders first in `PSModulePath` and takes them out only for a `powershell.exe` it starts directly.
A `cmd.exe` it starts hands them on, so the batch's `powershell` looks in 7's folders first and can
resolve a module both versions ship to 7's version, which it cannot load; cmdlets then fail with
`CommandNotFoundException` (about_PSModulePath, "Starting Windows PowerShell from PowerShell 7").
That covers a batch run from a PowerShell 7 prompt, from a harness or driver running under `pwsh`,
and from an agent shell that is `pwsh`. This one was measured with PowerShell 7 itself, 7.7.0
starting a batch on 5.1.26100, and only part of 5.1's commands went. `Get-Date`, `Write-Host`,
`Get-ChildItem`, `Get-CimInstance` and most others still ran, through 7's manifests and 5.1's own
DLLs. The Security cmdlets failed with *The 'Get-ExecutionPolicy' command was found in the module
'Microsoft.PowerShell.Security', but the module could not be loaded*; `Get-FileHash`, `New-Guid`,
`Format-Hex`, `New-TemporaryFile`, `Import-PowerShellDataFile` and `ConvertFrom-SddlString` were
*not recognized*; and `Expand-Archive` unpacked nothing, because 7's version ran and failed or,
under the `Restricted` policy, could not be loaded. `Get-ExecutionPolicy` alone exited 1, but
`Get-ExecutionPolicy; 'done'` exited 0, since a one-liner's exit code follows its last statement
(pitfall 110), so a batch that gates only on the exit code can read an empty answer. Clear the
variable in the batch before it calls PowerShell, `set "PSModulePath="`: 5.1 rebuilt its own three
folders and every one-liner ran as it does from a cmd window, and only folders that the inherited
value alone named are lost (a user-level `PSModulePath` is kept). A runner clears it for its child
with `$psi.EnvironmentVariables.Remove('PSModulePath')` next to its `PATH` line. Pitfall 114.
Check: review.

**A dry driver must refuse `pwsh` too.** `Invoke-CmdDriver` in the `batch-testing` skill throws on
any line that matches its `-Real` pattern. The shipped default names both binaries; a pattern of
your own that names `powershell` but not `pwsh` lets a routine that starts PowerShell 7 run for
real: a `-match` of `pwsh -NoProfile -Command "Remove-Item -Recurse C:\x"` against such a pattern
was False. Name `pwsh` next to `powershell` in `-Real`, like every other tool the script calls
([the driver page](../../batch-testing/references/driver-harness.md)). Check: review.

**Before a worker goes into the batch:**

- `extract_ps.py` on the batch or the `.ps1`; fix every `ps-not-in-51`, and fix each
  `ps-51-differs` or say why the 5.1 meaning is the one wanted.
- `Validate-Embedded.ps1` under `powershell.exe` on Windows.
- One run of the worker in `powershell.exe -NoProfile -NonInteractive` with the batch's environment
  variables and `PSModulePath` cleared.
- The review items this worker touches: the encoding and BOM of every file it writes or reads,
  native arguments with quotes, spaces or a trailing `\`, binary output, `.Count` on one object,
  `$?` after parentheses, `Test-Path` on a hand-off variable, `Add-Type` source and assemblies.
