---
name: batch-pitfalls
description: "Catalog of 126 Windows batch/cmd and embedded PowerShell pitfalls, most of them measured, each with symptom, cause and fix, plus the analyzer code where one flags it (most are review rules no tool can flag). Covers delayed expansion, parentheses and blocks, quoting and carets, redirects and pipes, goto, call and labels, errorlevel and exit codes, set /p and choice, encodings and line endings, the console, deleting files and forfiles, downloads, backups, undo files and honest [OK]/[FAIL] lines, registry, services, scheduled tasks, PATH, power and boot configuration, adb and Android, and test setups that mislead. Use when reviewing or auditing a batch script, when an analyzer finding or a strange batch behaviour needs explaining, before designing a backup, restore or undo path, or before writing code in any of these areas."
---

# Batch / cmd pitfall catalog

Part of the windows-shell plugin. The scripts and tests named here and in the topic files (`analyze_batch.py`, `crlf_edit.py`, `extract_ps.py`, `replace_all.py`, `tests/...`) live in its core skill, `windows-shell-dev` (listed as `windows-shell:windows-shell-dev`): the scripts in `${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/`, the tests in `${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/tests/` (filled in when the skill is loaded; opened as a plain file, `../windows-shell-dev/scripts/` and `../windows-shell-dev/tests/` next to this skill's folder). For a review or an audit, and before you edit a .cmd or .bat to apply a fix from here, load that skill as well: a review starts from its analyzer and menuscan baseline and its "Trust these over your memory" list, and a fix follows its byte rules and the analyzer run after every edit. PowerShell rules that are not numbered pitfalls are in the `embedded-powershell` skill, and harness, driver and mutation-testing traps in the `batch-testing` skill.

The bugs in this catalog share a personality: they stay invisible until a user
walks the one code path that triggers them, and they often fire *after* a side
effect has already happened (a file written, a registry key set), so the script
looks like it "half worked." Each entry gives the symptom, the root cause, how
`analyze_batch.py` flags it, and the fix — with a concrete before/after.

Read this when writing or reviewing a batch script; the analyzer catches the
mechanical ones, but understanding *why* each is wrong is what stops you
reintroducing them in new code.

---

## The pitfall catalog

A pitfall lives in **three** places that move together: the row below, the entry in
the topic file its heading links to, and that file's own `## Contents` index.
Appending an entry and forgetting the index is the easy mistake: the reference then
advertises fewer pitfalls than it holds, and the newest ones are invisible to anyone who
reads the index instead of scrolling - the same shape as changing a harness without changing
the harness's README. `tests/test_catalog_links.py` (in the `windows-shell-dev` skill) fails on a
row, an entry or an index line without its two partners, on a link that does not resolve, and on
a pointer written as prose whose file or cited title is not where it says.

The mechanical bugs are flagged by `analyze_batch.py`; the semantic ones are review rules.
Full symptom/cause/fix with before-and-after for each is in the topic files - read one when a
finding needs context or when writing new code.

### How cmd reads a line ([references/cmd-parsing.md](references/cmd-parsing.md))

| # | Pitfall | Analyzer code | Severity |
|---|---------|---------------|----------|
| 1 | Delayed expansion eats `!` - and a quoted `^` on any command that holds one (a `for /f` options string excepted) | `delayed-bang` / `delayed-caret` | WARN |
| 2 | Redirect glued to a value (` 1>>`) | `redirect-var-glue` | WARN |
| 3 | Explicit `<nul` overrides a pipe | `pipe-nul-override` | WARN |
| 5 | A lone quote in input kills the script - at a prompt, and in an argument loop (`if "%~1"==""`) | `quote-odd` (prompts only) | INFO |
| 6 | Bare parens inside ( ) blocks: crash and truncation - a `)` that arrives in a `%VAR%` value counts too | `block-early-close` / `block-paren-literal` / `paren-unbalanced` | ERROR / WARN |
| 13 | Unguarded expansion ops (`:~`, `:=`) on an empty variable — a plain undefined `%v%` just expands to nothing | (review) | — |
| 23 | A caret followed by trailing whitespace is not a line continuation | `caret-trailing-ws` | WARN |
| 27 | Batch that writes batch — and `echo`'s other forms: emitted `goto`/`call` are data | (jump scan strips echo/rem text) | — |
| 30 | One level of quoting is stripped before a re-parsing child sees it | (review) | — |
| 31 | `&` and `\|` bind to a single-line `IF` | (review) | — |
| 32 | Caret-escaped operators outside a `for /f` clause become literal arguments | (review) | — |
| 33 | `::` comments inside a ( ) block | `comment-in-block` | WARN |
| 35 | A variable named like a dynamic one shadows it | (review) | — |
| 36 | A piped validator never sees the value it is validating | `pipe-validate` | ERROR |
| 38 | Variable names are case-insensitive: two names differing only by case are one variable | `var-case-collision` | ERROR |
| 44 | `2>nul` cannot suppress a failed redirection — and the failure sets no errorlevel, so `if errorlevel 1` after `> file` never fires | (review) | — |
| 48 | A `for /f "delims=<allowed>"` validator passes anything after a `;` — give it an `eol=` that is one of the allowed characters; a space in the list goes last, or the loop never runs | `for-delims-space` (the space); the `;` is review | WARN |
| 51 | `""` inside a helper's command string is not an escaped quote | (review) | — |
| 53 | `call` parses its arguments a second time — `%` is consumed and quoted `^` doubled; hand values over by name, and let a child `cmd` expand them itself. A pipe side that is an internal command expands a `%NAME%` pair once more | `call-reparse` | WARN |
| 54 | An inline `rem` comments out the rest of the line — `&`, `\|` and a block's `)` included; a `rem` anywhere in a piped block leaves the whole block unrun; but a `/?` in rem's first word prints REM's help and runs what follows `&`, and a caret that ends the line in that word joins the next line to the comment | `rem-eats-paren` / `rem-in-piped-block` | ERROR |
| 79 | A `for /f` fills consecutive letters from its variable, as many as `tokens=` names: `tokens=1,2 %%h` gives `%%h` and `%%i`, and a `%%l` there is the text `%l` - the line goes wrong without an error | `for-token-var` | WARN |
| 86 | `set "v=%~1"` on an argument quoted inside (`/x:"a&b"`) re-pairs the quotes and runs the text after `&` - read each argument through an `echo on` + `rem # @%1@` capture (jeb), the `#` keeping a `/?` in it inert, `%*` too | (review) | — |
| 92 | `if "!x:"=!"==""` is a syntax error (cmd pairs the quotes before delayed expansion) and ends the batch - strip in `set "y=!x:"=!"`, then test `y` | (review) | — |
| 94 | `%date%`, `%time%` and `%CD%` inside a ( ) block are pasted in when the block is parsed, so a `)` in the value ends it and cmd aborts - read them late (`!date! !time!`), or copy them into a quoted variable first and read the copy as `!TS!` (a `%TS%` in the block breaks the same way) | `percent-dynamic-in-block` | WARN |
| 96 | Percent expansion runs on comment lines too: a `%~` without a parameter number in a `::` or `rem` line ends the batch - double `%` in values written into generated files, comments included | (review) | — |
| 97 | `forfiles /p "X\"` fails when the path ends in a backslash (an escaped quote to its parser) - run it from inside the folder with `pushd` | (review) | — |
| 98 | `echo` text ends at an operator, so `echo A \|\| echo B` prints `A ` with the space - wrap it `(echo A)` | (review) | — |

### Control flow, exit codes and input ([references/cmd-control-flow.md](references/cmd-control-flow.md))

| # | Pitfall | Analyzer code | Severity |
|---|---------|---------------|----------|
| 4 | Stale `set /p` re-runs the last choice | `setp-stale` / `setp-stale-confirms` | INFO |
| 7 | errorlevel captured inside a block | (review) | — |
| 10 | Broken goto/call targets and duplicate labels | `goto-undefined` / `call-undefined` / `label-duplicate` / `label-shadow` | ERROR / WARN |
| 14 | ASCII sort picks the wrong "latest" version | (review) | — |
| 29 | Falling through into a `call`ed routine ends the script - from its own `call` above it, or from any code that runs into its label | `call-fallthrough` / `run-into-call` | ERROR / WARN |
| 37 | `goto` out of a `call`ed routine leaves the call stack one frame deep | (review) | — |
| 39 | `set /p` cannot tell EOF from Enter, so an unbounded input loop spins forever | (review) | — |
| 40 | `shift` renumbers `%0`, so `%~dp0` stops naming the script | `shift-selfpath` | ERROR |
| 41 | errorlevel is clobbered by the next command — and `del` always clears it | (review) | — |
| 42 | `set /a` is 32-bit signed: it saturates a variable but errors on a literal | (review) | — |
| 43 | A missing `for /f` token expands to empty, not to nothing | (review) | — |
| 47 | `cd` into a tool folder does not put it on PATH | (review) | — |
| 49 | `choice` returns 0 on Ctrl+C, so an `if errorlevel 2` confirmation means Yes | (review) | — |
| 50 | `if errorlevel 1` is "1 or higher", so a negative exit code reads as success | (review) | — |
| 55 | `del` reports success even when the file is still there — an `&&` counter or `\|\|` fallback never sees the failure; test `if exist` afterwards | (review) | — |
| 60 | `for` and `if exist` read `*` and `?` in a name as wildcards — a typed `*.cmd` became a real file's name, and a `????` name damaged by the code page still "exists"; refuse `! * ? % ^` first, and tell a file from a folder by its attribute | (review) | — |
| 64 | A pipeline hides its first stage's failure — `findstr ... \| find /c` counts an error as 0; `findstr` exits 2 on bad input, a 512-byte `/g:` line among them | (review) | — |
| 77 | Every `goto`/`call` scans the file (about 16-20 ms per jump at 600 KB), and a `for /l` left early runs on silently - wait briefly with one bounded `for /l` in a called routine, bound a wait of seconds by the clock, and keep per-prompt routines just after their caller | (review) | — |
| 83 | `set /p` from a file takes a line with no expansion, so it is the safe way to read one line of untrusted text - but it does not end the line at a bare LF, so two LF lines arrive as one | (review) | — |
| 84 | A first `for /f` line of about 8,200 characters prints the environment and leaves the loop's `setlocal` open, so delayed expansion seems off from then on - cap or refuse long lines before the loop | (review) | — |
| 95 | `choice` returns 255 at end of input, which `if errorlevel 2` takes as the highest answer - guard `if errorlevel 3` first, or put the destructive answer on index 1 | (review) | — |
| 100 | `forfiles` exits 1 for "no file matched" and for an error alike, and `/d` compares calendar dates - log the code, count `if exist` | (review) | — |
| 118 | cmd reads a running batch file from disk at a byte offset, so a file rewritten while it waits on a child is read on from the old offset in the new text (pieces of lines run, the child starts twice), and a deleted one ends with `The batch file cannot be found.` and exit 1 - never rewrite a running script, and put the child's launch and everything after it, `exit /b` included, in one `( )` block | (review) | — |
| 119 | Keys typed ahead stay in the console's input: `set /p` takes them as its answer (two typed ahead answered two prompts), while `choice`, `pause` and `timeout /t 0 /nobreak` drop them - `timeout /t 0 /nobreak >nul 2>&1 \|\| goto :no_console` before a first menu or a risky question drops them on purpose and tells a console from input redirected from `nul` or a pipe | (review) | — |
| 120 | A batch that relaunches itself in the same console runs everything above its relaunch gate in both `cmd`s (a question there is asked twice and takes type-ahead), the second inherits the first's variables, a gate marker cleared above the gate relaunches without end, and `%~f0` names no file after a quoted start through PATH - keep the top silent, clear the marker only at the gate, test `if exist "%~f0"` first | (review) | — |
| 121 | `start "" /b` with a program that cannot be found does not fail: a modal "cannot find" message box held it (no return after 60 s), so an unattended run stalls - look an optional tool up first (`for %%x in (tool.exe) do if "%%~$PATH:x"==""`, about 1 ms) and leave the feature off | (review) | — |
| 124 | `cmd /c file` (a test runner, PowerShell's `$LASTEXITCODE`) hands back what the last statement cmd ran returned, not `errorlevel`: an `exit /b N` that ends the script, with any command after it in the same block, an enclosing block or `&` chain, exits 0 while a `call`er reads N, and so does a script that ends in `echo`, `pause`, `goto :eof` or a bare `exit /b` after a failure - make `exit /b N` the last command of its statement or `goto` out of the block first, and end every path on its own `exit /b %errorlevel%` line | (review) | — |
| 125 | After Ctrl+C ends a running program, cmd asks *Terminate batch job (Y/N)?* only when it reads its next statement or starts the next `for` turn: the rest of the `( )` block or `&` chain runs first, a second program and a delete included, and the stopped program's exit code (-1073741510 for `ping`) gets past `if errorlevel 1` - test `!errorlevel!` right after the program and `goto` out of the block, and give every `set /p` a default first | (review) | — |

### Console, encodings and files ([references/console-and-files.md](references/console-and-files.md))

| # | Pitfall | Analyzer code | Severity |
|---|---------|---------------|----------|
| 11 | Line-ending and encoding damage | `eol-mixed` / `eol-cr` / `eol-lf` / `bom` / `nul-byte` / `eol-final` | ERROR / WARN / INFO |
| 12 | Quote-hostile and non-ASCII text through cmd | `non-ascii` (summary) | INFO |
| 34 | `findstr /x` and `$` fail on LF-only input | (review) | — |
| 52 | A `set /p` prompt longer than the console line puts the caret inside the question | `prompt-width` | WARN |
| 61 | A message printed just before a `cls` is erased, not scrolled up — hold it in the routine that prints, gated off for a command-line run | (review) | — |
| 71 | `type` of a UTF-8 file goes to the console as raw chunks (80 bytes, then ~4 KB), and a chunk that ends inside a `█` draws a `?` - a pipe reassembles it, so a driver never sees it; write such a picture as UTF-16 LE with a BOM, which `type` converts whole | (review) | — |
| 78 | A `start /b` child keeps cmd's console and handles: a piped runner waits for it, a redirect file stays open in it, CTRL+C is ignored, and cmd turns VT off around foreground programs - draw with cell writes, test with files | (review) | — |
| 80 | A PowerShell started while a classic console is at code page 65001 switches the window to the raster font Terminal, and box lines show as `?` - start it at 437, go back to 65001 once its first statement ran | (review) | — |
| 85 | `findstr` (and `sort`) given a file name opens it through the ANSI code page, so a path in another alphabet does not open - read it as redirected input, `(findstr ... <"file")`, in a block | (review) | — |
| 89 | `for /f` over a UTF-16 file reads nothing, and a UTF-8 BOM sticks to the first token - read through `type`, strip up to three non-ASCII characters from the first key | (review) | — |
| 91 | `mode cols,lines` in a Windows Terminal tab resizes only the hidden pseudo console, so a screen taller than the tab comes out rows off (an animator draws over the menu) - skip `mode` when the buffer holds under 300 lines | (review) | — |
| 93 | A child run with `>nul` still reads the keyboard: a tool's question waits unseen and takes the next key - give such children `<nul` | (review) | — |
| 108 | `sed -i` from Git Bash rewrites a CRLF script as LF - edit through `crlf_edit.py` (`replace_all.py`), report the bytes after | (review) | — |
| 122 | Under ConPTY a quick second press on the same cell arrives as `DOUBLE_CLICK` (right after the click that activated the window too), a held move inside the pressed cell just after the press as `MOUSE_MOVED` + `DOUBLE_CLICK` (Windows Terminal 1.25 too; classic conhost sent `MOUSE_MOVED` only), and a wheel notch fills the high word of `dwButtonState` (+128 or -128, not 120) - read `dwEventFlags` first, take only the wheel's sign, count a double click only on a record that is not a move, and draw no confirming target within a cell of the click that acted | (review) | — |
| 123 | The click that activates a console window: classic conhost swallowed it (a focus-in, no press, a record with no button at the release) and Windows Terminal 1.24 delivered it before the focus-in, so "ignore the first press after a focus-in" eats the next real click and never the activating one - act on no press read while unfocused, hold each click about 100 ms and drop it if a focus-in follows, and take focus afresh at each read, since `set /p` eats focus records | (review) | — |

### Embedded PowerShell (Windows PowerShell 5.1) ([references/embedded-powershell.md](references/embedded-powershell.md))

| # | Pitfall | Analyzer code | Severity |
|---|---------|---------------|----------|
| 15 | reg.exe from PowerShell mangles quotes | (review) | — |
| 45 | A hidden PowerShell child that prompts hangs the parent forever | (review) | — |
| 46 | PowerShell 5.1 reads a UTF-8 `.ps1` without a BOM as ANSI | (review) | — |
| 57 | A PowerShell read error does not reach `catch` unless it is terminating — the worker exits 0 with an empty result; an empty input file raises no error even then, so refuse empty text in the worker too | (review) | — |
| 72 | PowerShell keeps a `[byte]` across `-shl`, so `$b[$i] -shl 8` wraps to 0 - widen to `[int]` before shifting (an SRV port of 41234 read as 18) | (review) | — |
| 74 | An alias wins over a function of the same name: `function rd` written to read a file runs Remove-Item and deletes it, and modules add aliases as they load - prefix helper names and check them with `Get-Alias -Name` | `ps-alias-function` (extract_ps), the alias hook | ERROR |
| 75 | `New-Object IO.FileStream(..., 1, 'DeleteOnClose')` binds the `bool useAsync` overload, so the file stays - pass `[IO.FileOptions]::DeleteOnClose` and the other enums typed | (review) | — |
| 76 | Windows PowerShell 5.1 cannot parse `$a[$i, $j]` inside a method call's arguments (`$sb.Append($a[$y, $x])`) - assign it first or wrap it in `( )` | `ps-index-in-call` (extract_ps) | ERROR |
| 87 | `Out-File -FilePath` takes wildcards, so a `[ ]` in the path writes nothing (exit 0 under SilentlyContinue) - use `-LiteralPath` | (review) | — |
| 88 | `Add-Type` cannot compile when `[IO.Path]::GetTempPath()` leaves the ANSI code page (an 8.3 TEMP does not help) - compile in a fresh folder under `%SystemRoot%\Temp`, removed after (a non-administrator cannot compile in that Temp itself) | (review) | — |
| 101 | PowerShell `-like '[LOG]...'` is a character class - `.StartsWith()` or an escaped regex | (review) | — |
| 109 | A failed `[int]::TryParse` leaves 0, and 0 passes an at-least-0 check - test the boolean, or an age floor deletes everything | (review) | — |
| 110 | A batch's `powershell` is Windows PowerShell 5.1: the ternary `? :`, `??`, `??=`, `&&` and `\|\|` are parse errors there and `Join-String` does not exist, while a check under `pwsh` 7 passes them - write the 5.1 form | `ps-not-in-51` (extract_ps) | ERROR |
| 111 | In Windows PowerShell 5.1 a native tool's stderr redirected inside PowerShell (`2>&1`, `2>$null`) becomes errors: `$?` turns false on exit 0 and `$ErrorActionPreference='Stop'` throws on the first warning - merge or drop it inside the child (`cmd /d /c "tool 2>&1"`) or give that call `Continue`, and test `$LASTEXITCODE`; `pwsh` 7.2+ hides it | (review) | — |
| 112 | Since the December 2025 update for CVE-2025-54100, Windows PowerShell 5.1's `Invoke-WebRequest`, and `curl` and `wget`, its aliases there, ask a security question before they parse a page unless `-UseBasicParsing` is given: an error under `-NonInteractive`, a hang in a hidden window - pass `-UseBasicParsing` on every call, write `curl.exe` for curl's own options, and start hidden workers with `-NonInteractive` | `ps-51-differs` (extract_ps) | WARN |
| 113 | In Windows PowerShell 5.1 a native tool's binary stdout that PowerShell captures, pipes or redirects with `>` is turned into text and corrupted (`adb exec-out screencap -p > s.png` in a worker), while 7.4+ keeps the bytes of a `>` or a pipe into another program - let the tool write the file (`adb pull`, `curl.exe -o`) or redirect inside `cmd /d /c` | (review) | — |
| 114 | A batch started from PowerShell 7 (a `pwsh` prompt, a harness under `pwsh`, an agent's shell) inherits 7's `PSModulePath` through cmd, so its `powershell` 5.1 finds 7's modules first: `Get-Date` and most cmdlets still run, but the Security cmdlets (`Get-ExecutionPolicy`, `ConvertTo-SecureString`, `Get-Acl`) cannot be loaded, `Get-FileHash`, `New-Guid` and four more are not recognized and 7.7.0's `Expand-Archive` unpacks nothing, while the one-liner can still exit 0 - `set "PSModulePath="` in the batch before calling `powershell`, or remove it from a runner's child environment | (review) | — |
| 115 | In Windows PowerShell 5.1 `@($l)` throws *Argument types do not match* when `$l` is a `List[object]` made by `New-Object` - in a `foreach` header, an assignment, `@($l).Count`, a `finally`; the parser accepts it, the default error action skips only that statement (exit 0) and `Stop` ends the script (exit 1) - use `$l.ToArray()`, `foreach ($x in $l)` or `::new()` | (review) | — |
| 116 | An elevated Windows PowerShell 5.1 turns SeDebugPrivilege on while it starts, so every program it starts with a native command or `[Diagnostics.Process]::Start`, a batch and all it starts included, runs with *Debug programs* enabled - call `try { [Diagnostics.Process]::LeaveDebugMode() } catch {}` right before the start; without the `try` a token that lacks the privilege throws, and under `Stop` the child never starts | (review) | — |
| 117 | Windows PowerShell 5.1's `-eq` (even `-ceq`), `-contains`, `-in`, `switch` and `@{}` keys compare linguistically: `'Maß'` equals `'Mass'`, and a soft hyphen or U+FFFD is ignored - compare names with `[string]::Equals($a, $b, [StringComparison]::OrdinalIgnoreCase)` and `OrdinalIgnoreCase` dictionaries, and read a batch as cmd does: Latin-1 (28591), split at LF only | (review) | — |

### Windows administration ([references/windows-admin.md](references/windows-admin.md))

| # | Pitfall | Analyzer code | Severity |
|---|---------|---------------|----------|
| 8 | Non-idempotent powercfg / duplicate schemes | (review) | — |
| 17 | Generated .reg files: escape backslashes and quotes, never strip | (review) | — |
| 19 | `setx` truncates PATH and flattens `REG_EXPAND_SZ` | (review) | — |
| 20 | A wrong identifier fails quietly — absent is not success; a CIM cmdlet's empty answer can also mean its service is down: for a CDXML cmdlet queried by one exact value only `ObjectNotFound` means none, while a wildcard query or a `Get-CimInstance -Filter` that matches nothing returns nothing without an error, so there only an error-free run under `Stop` means none | (review) | — |
| 21 | A CIM namespace is only as good as its worst provider | (review) | — |
| 26 | Localized command output is not a data source | (review) | — |
| 56 | A `reg query` read with `tokens=1,3` cannot see the value's type — a REG_SZ `0x1` passes a DWORD gate | (review) | — |
| 59 | Stop a background process by its PID, never by its window title — under Windows Terminal the title belongs to WindowsTerminal.exe | (review) | — |
| 65 | A scheduled task's helper — quote the exe inside `/TR` (`"\"%dir%\x.exe\" args"`), and keep it under `%ProgramFiles%`, not `%ProgramData%` | (review) | — |
| 66 | A REG_MULTI_SZ needs its own compare and its own backup — `reg query` shows the strings joined by `\0` and `reg add` takes them the same way (`\??\C:` stays literal), but a `.reg` needs `hex(7)`: compare the joined text, back up through a PowerShell read; a DWORD/SZ-only wrapper leaves a comment as the undo | (review) | — |
| 67 | A boot entry is stale by its device and loader, never by its name — the store holds more than the menu (WinRE, DebugTool, resume): judge only the boot manager's DisplayOrder, never the running entry, through the WMI provider; `\\?\GLOBALROOT` + the entry's NT path tests its loader with no P/Invoke; `BcdDeviceUnknownData` means the disk is gone | (review) | — |
| 68 | Session Manager's start-up list has four kinds of line — `BootExecute`: the default `autocheck autochk *` (or `/q /v *`), a queued check (`\??\` volume, `/p`, `/r`, `/m`, NT's `/m:D`, the `* /p` form), an exclusion `/k:`, and third-party native images; classify by shape with substitution tests, never a plain `for` over a `*` | (review) | — |
| 81 | `netsh int ip reset` overwrites `Tcpip\Parameters` and `DHCP\Parameters`, so hand-tuned TCP/IP values vanish - `reg export` both keys (checked) and `netsh -c interface dump` first, and refuse the reset without them | (review) | — |
| 90 | Controlled Folder Access never trusts PowerShell, so its undo files can be missing while cmd's redirects land - when cmd can still write, name it in the warning | (review) | — |
| 103 | `wevtutil el` counts channels (about 1,200), not logs with events (84) - report cleared of total, held records, and the refused names | (review) | — |
| 104 | An elevation check that runs only after the script's own relaunch misses an already-elevated window - compare with the owner SID of the session's Explorer | (review) | — |
| 105 | A scheduled-task lookup by name alone hits other vendors' folders - path and name, and the full path in the undo file | (review) | — |
| 106 | `sc config start= auto` writes plain Automatic over Automatic (Delayed Start) - map `Start=2` + `DelayedAutostart=1` to `delayed-auto` | (review) | — |

### Safety and honest reporting ([references/script-safety.md](references/script-safety.md))

| # | Pitfall | Analyzer code | Severity |
|---|---------|---------------|----------|
| 9 | Download "succeeded" on a partial file | (review) | — |
| 16 | `%RANDOM%` backup-name collisions | (review) | — |
| 18 | Unconditional `[OK]` — dishonest status reporting | (review) | — |
| 22 | A backup that can't tell "unreadable" from "unset" is a deletion script | (review) | — |
| 24 | A fixed-name backup is destroyed by the second run | (review) | — |
| 25 | A generated undo script must restore the important thing first | (review) | — |
| 28 | An accepted-value set stated in more than one place drifts — compare every copy item by item, a README pasted into the prompt included | (review) | — |
| 62 | A confirmation by number acts on whatever has that number now — pass a fingerprint of the list shown and refuse on a change, or when it is missing | (review) | — |
| 99 | A delete sweep after `pushd` runs wherever `pushd` left you - `if not defined`, resolve with `%~f`, refuse a bare drive and a root before it | (review) | — |

### adb and Android ([references/adb-android.md](references/adb-android.md))

| # | Pitfall | Analyzer code | Severity |
|---|---------|---------------|----------|
| 58 | A tool's exit 0 means it answered, not that it worked — `adb connect`, `adb sideload`, `fastboot getvar`, `tasklist`; match the tool's own success line | (review) | — |
| 63 | Session state belongs to one target — stamp it, compare before each capture, and read a failed check as "cannot tell", not "changed" | (review) | — |
| 69 | On Android, "installed" is per user, and a dump lists a system app twice — `pm list` merges users from Android 13 without `--user 0`; `dumpsys package` repeats updated system apps under `Hidden system packages:`; a third-party `pm uninstall --user 0` is final (no `install-existing`); exit-info is Android 11+ and its ` reason=N ` needs the leading space | (review) | — |
| 70 | Wireless debugging's QR pairing is a protocol, the picture only starts it - the code is `WIFI:T:ADB;S:<name>;P:<password>;;`, the phone then announces `S` under `_adb-tls-pairing._tcp` and waits for `adb pair <ip:port> <P>` (one-shot, Android 11+); draw it light-on-black with a quiet zone, and do not depend on adb's own discovery to find `S`: send the mDNS query yourself from an ordinary port so the phone answers by unicast (a NAT'd VM, a VPN or a guest Wi-Fi still never deliver it; a typed `ip:port` does); where multicast fails, ask the phone's IP directly with a QU question - Android replies by unicast | (review) | — |
| 82 | A Windows UDP socket fails its next `Receive` with `WSAECONNRESET` after an ICMP port unreachable, so a question sent to many hosts loses the live answers - turn `SIO_UDP_CONNRESET` off first | (review) | — |

### Test environments and claims ([references/testing-and-claims.md](references/testing-and-claims.md))

| # | Pitfall | Analyzer code | Severity |
|---|---------|---------------|----------|
| 73 | A GNU `find` ahead of `System32` (Git Bash, MSYS, an agent's shell) reads `find /c /v ""` as a search of `/c` and walks the C: drive - a runner that spawns cmd pins `%SystemRoot%\System32` first on the child's PATH; replay a stalled driver at its original path | (review) | — |
| 102 | A driver built from a fixed list of routine bodies breaks when the routine gains a `call` - extend every list the same day, assert the labels before the run | (review) | — |
| 107 | A "documented" claim must point at the sentence - fetch and quote, or call it a measurement | (review) | — |
| 126 | A runner that called `SetConsoleCtrlHandler(NULL, TRUE)`, or started its child with `CREATE_NEW_PROCESS_GROUP`, hands "ignore Ctrl+C" to cmd and to everything cmd starts: the key and a generated Ctrl+C did nothing, with no `^C` and no *Terminate batch job* question - prove the delivery with a control case first, and have a host of your own call `SetConsoleCtrlHandler(NULL, FALSE)` before it starts the child | (review) | — |
