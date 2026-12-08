# Console, encodings and files

Line endings, BOMs and code pages, non-ASCII text and control bytes, findstr and type on real files, the console's width and screen, child processes that share it, mouse and focus input in each terminal, and tools that rewrite files. Part of the `batch-pitfalls` catalog; the numbers are the catalog's own.

## Contents

11. [Line-ending and encoding damage](#11-line-ending-and-encoding-damage)
12. [Quote-hostile and non-ASCII text through cmd](#12-quote-hostile-and-non-ascii-text-through-cmd)
34. [`findstr /x` and `$` fail on LF-only input](#34-findstr-x-and--fail-on-lf-only-input)
52. [A `set /p` prompt longer than the console line puts the caret inside the question](#52-a-set-p-prompt-longer-than-the-console-line-puts-the-caret-inside-the-question)
61. [A message printed just before a `cls` is erased before anyone reads it](#61-a-message-printed-just-before-a-cls-is-erased-before-anyone-reads-it)
71. [`type` of a UTF-8 file reaches the console in raw chunks, and a split character is a `?`](#71-type-of-a-utf-8-file-reaches-the-console-in-raw-chunks-and-a-split-character-is-a-)
78. [A `start /b` child shares the console and keeps cmd's handles](#78-a-start-b-child-shares-the-console-and-keeps-cmds-handles)
80. [A PowerShell started while a classic console is at code page 65001 switches it to a raster font](#80-a-powershell-started-while-a-classic-console-is-at-code-page-65001-switches-it-to-a-raster-font)
85. [`findstr` cannot open a named file whose path leaves the ANSI code page](#85-findstr-cannot-open-a-named-file-whose-path-leaves-the-ansi-code-page)
89. [`for /f` reads a UTF-16 file as nothing, and a UTF-8 BOM sticks to the first token](#89-for-f-reads-a-utf-16-file-as-nothing-and-a-utf-8-bom-sticks-to-the-first-token)
91. [`mode cols,lines` in Windows Terminal resizes the hidden console, not the tab](#91-mode-colslines-in-windows-terminal-resizes-the-hidden-console-not-the-tab)
93. [A child with its output in nul still reads the keyboard](#93-a-child-with-its-output-in-nul-still-reads-the-keyboard)
108. [`sed -i` from Git Bash rewrites a CRLF script as LF](#108-sed--i-from-git-bash-rewrites-a-crlf-script-as-lf)
122. [Under ConPTY a quick second press on a cell arrives as `DOUBLE_CLICK`, and a wheel turn fills the button state](#122-under-conpty-a-quick-second-press-on-a-cell-arrives-as-double_click-and-a-wheel-turn-fills-the-button-state)
123. [The click that activates a console window is swallowed by classic conhost and delivered by Windows Terminal](#123-the-click-that-activates-a-console-window-is-swallowed-by-classic-conhost-and-delivered-by-windows-terminal)

---

## 11. Line-ending and encoding damage

**Symptom.** After editing in the wrong tool, the script behaves erratically or
a label stops being found — with no visible change in the text.

**Cause.** A tool rewrote CRLF to LF, added a UTF-8 BOM, or normalised trailing
whitespace. cmd is sensitive to all three; LF line endings can make `goto` miss a
label (measured: most LF-only layouts lost one, while a few stray lone LFs in a
CRLF file did not reproduce it), and a leading BOM corrupts the first line.

**Detection.** `eol-mixed` (ERROR), `eol-lf` (WARN), `bom` (WARN), `eol-cr` (ERROR) and
`nul-byte` (WARN). Also run `crlf_edit.py report FILE` for the full byte picture. CR-only endings
make the whole file one line: cmd drops the CRs, so `@echo off`, `echo A`, `echo B` printed
`offecho Aecho B`. A NUL byte breaks the label search: a `goto` whose search passed a line that
starts with a NUL printed `The system cannot find the batch label specified`, and one whose label
had a NUL right after the colon did not finish within 20 s. A UTF-16 save, which puts a NUL after
every ASCII character, did not run at all (all measured on build 26100).

**Fix.** Edit through `crlf_edit.py` (or any Python opened with `newline=""`) so
line endings and encoding are preserved exactly. Never let a GUI editor
"clean up" the file. Keep it CRLF, no BOM — and match the file's *existing*
character repertoire: an ASCII-pure script stays ASCII-pure, while a script
that intentionally uses UTF-8 box-drawing menus (`┏━┓`) or emoji stays UTF-8.
"Normalising" either direction is damage. The analyzer's `non-ascii` INFO is
one summary per file for exactly this triage: confirm the non-ASCII lines are
the intentional ones, not a smart-quote that crept in.

**Control bytes are code to cmd.** Measured on build 26100 (System32 cmd.exe, code page 437, CRLF
files written byte by byte, `echo` markers as the commands): Ctrl-Z (0x1A) ends a line, so the text
after it runs as a new command, after a `rem` too; VT (0x0B) and FF (0x0C) are delimiters, so
`<VT>command` runs; and a CR not followed by LF is dropped, so `echo text<CR>rem & command` runs
`command` although .NET's `ReadAllLines` shows a separate `rem` line, and `ec<CR>ho` runs `echo`.
Refuse every byte below 0x20 except tab and the CRLF line ends, plus 0x7F (policy: it printed as
is) and any CR outside a CRLF pair, in scripts, data files and generated drivers; a byte search for
`[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]|\r(?!\n)` finds all of them but a lone LF, which `eol-lf` and
`eol-mixed` report. Make the ESC that colour codes need at run time instead of keeping it in the
file: `for /f %%e in ('echo prompt $E^| cmd') do set "E=%%e"`.

---

## 12. Quote-hostile and non-ASCII text through cmd

**Symptom.** Real-world data breaks the plumbing: a Steam path under
`C:\Users\O'Brien` kills the PowerShell one-liner that creates a shortcut; a
program name with non-ASCII characters gets mangled crossing the cmd boundary
and comparisons against it fail; an entry name containing `[ ] * ?` misfires a
wildcard-matching API onto a different value.

**Cause.** Splicing data into *code*. An apostrophe ends a PowerShell
single-quoted string; a quote ends a cmd quoted argument; the console code
page mangles non-ASCII as it round-trips; `!` gets eaten under delayed
expansion. Any character that means something to any layer the value crosses
is a landmine.

**Detection.** `non-ascii` (INFO, one summary per file) helps confirm
intentional non-ASCII vs strays. The quoting failures are a runtime effect —
this is a convention, not a lint.

**Fix.** Stage risky values through **environment variables** instead of
splicing them into the command text, and read them on the other side as data:

```bat
:: before  (an apostrophe in %_STEAMDIR% ends the '...' string and crashes)
powershell -NoProfile -Command "$s = New-Object -ComObject WScript.Shell; $lnk = $s.CreateShortcut('%_STEAMDIR%\steam.lnk'); ..."

:: after   (the value never touches the code text)
set "TOOL_SLDIR=%_STEAMDIR%"
powershell -NoProfile -Command "$s = New-Object -ComObject WScript.Shell; $lnk = $s.CreateShortcut((Join-Path $env:TOOL_SLDIR 'steam.lnk')); ..."
```

Do the string work in .NET, never echo the value back through cmd, and use
literal-safe APIs (e.g. `[Microsoft.Win32.Registry]::SetValue`) so names that
*look like* wildcards cannot misfire.

**Showing a non-ASCII name is its own problem.** When a screen must print an adapter, program or
folder name, the letters can be lost on the way in, and not at display:
- `reg query`, `dir /b` and other console tools convert their output to the **console code
  page** when it goes into a pipe, which is how `for /f ('...')` reads it. A letter that code page
  lacks arrives as `?`, or as a similar letter the page has (Windows' best-fit mapping). Measured
  with a Russian interface and code page 437 for non-Unicode programs: `Беспроводная сеть`
  arrived as `???????????? ????`, while `Łódź` arrived as `Lódz` and `český` as `cesky`. The
  second kind holds no `?`, so a value without `?` is not proof of a clean read; a `?` is proof
  of damage, since Windows forbids it in a name. `for %%F in ("dir\*.json")` returns the real
  names with no conversion (8 of 8 at 437), for files only; `dir /b` also lists folders.
- A worker that writes its answer with `Out-File -Encoding ASCII`, or cleans it with
  `-replace '[^\x20-\x7e]','?'`, loses the letters itself. A UTF-8 file read by `for /f` under
  437 comes back as mojibake instead.

Switch the console to UTF-8 only around the read, and put the saved code page back afterwards.
Workers write UTF-8 without a BOM: a BOM glues itself to the first field. In Windows PowerShell
5.1 `-Encoding UTF8` writes one (`Out-File`, `Set-Content`), so write with `[IO.File]::WriteAllText`
or `WriteAllLines` and `(New-Object System.Text.UTF8Encoding($false))` (pitfall 46); `pwsh` 7's
`utf8` has no BOM, so a test under 7 does not show the problem. Displaying is the easy
part: cmd writes the console in UTF-16, so `echo !name!` shows the letters under any code page.
Measured in the classic console and in Windows Terminal. `type` of a UTF-8 file is the exception
and needs 65001 while it runs.

```bat
:: no "!" in this pair: it must also run with delayed expansion off
:Utf8On
if defined _cpSaved goto :eof
set "_cpRaw="
for /f "tokens=2 delims=:" %%p in ('chcp') do for /f "delims=. " %%q in ("%%p") do set "_cpRaw=%%q"
if not defined _cpRaw goto :eof
for /f "eol=0 delims=0123456789" %%c in ("%_cpRaw%") do set "_cpRaw="
if not defined _cpRaw goto :eof
if "%_cpRaw%"=="65001" goto :eof
set "_cpSaved=%_cpRaw%"
chcp 65001 >nul
goto :eof
:Utf8Off
if not defined _cpSaved goto :eof
chcp %_cpSaved% >nul
set "_cpSaved="
goto :eof
```

This pair works under `setlocal DisableDelayedExpansion`, the mode a read needs to keep a `!`
in the value (pitfall 1). A pair written with `!_cpRaw!` does nothing there and says nothing:
the `!` stays literal text, the digit check fails, the helper returns, and the code page stays
437. Measured at 437 with a Cyrillic folder name holding a `!`: the `!` form left 437 and a
damaged value; the form above gave 65001 during the read, 437 after, and the whole value. If the
value still holds a `?` after the read, it is damaged: fall back to a default.

Two more places where UTF-8 text breaks, both measured:
- **A generated .bat written at 65001 is UTF-8, and a double-click runs it at the default code
  page.** cmd decodes each line with the code page in force when it reads it, so a restore file
  wrote `Телефон` to the phone as `╨ó╨╡...` and still printed `[OK]`. Put `chcp 65001 >nul`
  near the top, before any line that can hold such text, and restore the saved page on the way out.
- **`fc` damages UTF-8 text.** Under 65001 it breaks every letter with a byte in 0x80-0x9F,
  which is half of Cyrillic and most of CJK; under 437 it breaks them all. Diff UTF-8 files
  with something that reads them as UTF-8.

`set /p` reading typed Cyrillic under 65001 and `more` showing a UTF-8 file were both fine on
Windows 11, in the classic console and in Windows Terminal.

chcp's text is localized, but its number is not. Some languages end the line with a period
(`Aktive Codepage: 850.`). If no plain number comes out, skip the switch rather than guess. A
test of this needs a console for chcp to act on. A hidden console, or a child started with
`CreateNoWindow`, has one.

**A switch kept for the whole run outlives the script.** The code page belongs to the console,
not to the batch file: `setlocal`, `endlocal`, `exit /b`, the end of the file and the exit of a
nested `cmd` do not put it back. Measured: after `chcp 437`, a script that ran `chcp 65001 >nul`
and `exit /b` (also one run as a nested `cmd /c`) left `chcp` reporting 65001. Started from an
open console, such a script leaves every later command in that window at 65001. Save the number
before the first `chcp 65001` (digits only, as above) and restore it in the one routine every
exit already calls - normal exit, startup abort, closed input. Ctrl+C and closing the window
skip that routine.

---

## 34. `findstr /x` and `$` fail on LF-only input

**Symptom.** An exact-match filter matches nothing at all, so every lookup reports
"absent". Substring matching over the same data works fine.

**Cause.** Not what it looks like: findstr *does* split LF-only input into lines. `^`
anchors match, `/n` numbers every line, and a substring search finds what you expect. What
it will not do is **end** a line: `$` matches only a position immediately before a CR, and
`/x` is the same as `^` plus `$`. On LF-only input there is no CR, so both fail on every
line. Piped output from a cross-platform tool - adb, ssh, git, WSL - arrives exactly that
way.

Measured on `abc<LF>def<LF>ghi<LF>` against the same text with CRLF:

| search | LF-only | CRLF |
|---|---|---|
| `/n "."` (line count) | 3 lines | 3 lines |
| `/c:"def"` (substring) | match | match |
| `/r /c:"^def"` | match | match |
| `/r /c:"def$"` | **no match** | match |
| `/x /c:"def"` | **no match** | match |

One wrinkle worth knowing before you test this by hand: redirected and piped input can pick
up a trailing CRLF that the source does not have, so the **last** line may match `/x` when
none of the others do. That is what makes the failure look intermittent rather than total.

The trap is that the naive fix makes it worse. Given a substring match with a
prefix-collision bug (`com.foo` matching the line for `com.foobar`), tightening it to `/x`
looks like a one-character fix - and on an LF-only stream it converts a *false positive*
into *every lookup failing*, which is the more damaging direction.

**Detection.** Check the bytes before trusting an anchored match - count CR against LF in
the captured output rather than assuming.

**Fix.** Normalise to CRLF first, then anchor. `find /v ""` re-terminates every line:

```bat
:: exact, and correct under both LF-only and CRLF
adb shell pm list packages < nul 2>nul | find /v "" | findstr /x /c:"package:%PKG%" >nul
```

Measured both ways: `/x` alone matched nothing on LF-only input; with `find /v ""` in
front it matched correctly under both.

---

## 52. A `set /p` prompt longer than the console line puts the caret inside the question

**Symptom.** The user starts typing and their answer appears in the *middle of the question*,
overwriting it. `Also open Windows Disk Cleanup...` becomes `Alyerergergergerg Disk Cleanup...`
after a few keystrokes. Other prompts on the same screen behave perfectly, which is what makes
it look like a problem with that one menu item.

**Cause.** cmd positions the `set /p` input caret at *(prompt length mod console width)*. When
the prompt is longer than the line it expects the text to have wrapped, so it places the caret
that far into the next row. If nothing visibly wrapped, "that far into the next row" is that
far into the row the question is still sitting on. The offsets below are measured; *why* the
text did not wrap is inferred: the window and the width cmd calculates with disagree. In the
case this came from, that began when a `mode con` call moved from before any output to after
it — a terminal that ignores the resize is the other likely way to get there.

The arithmetic is exact, which makes it confirmable from a screenshot. With
`mode con: cols=100`:

| prompt length | caret lands at |
|---|---|
| 102 | column 2 |
| 103 | column 3 |
| 106 | column 6 |
| 79 | end of the prompt — correct |

**Detection.** `analyze_batch.py` reports `prompt-width` (WARN). It reads the limit out of the
script's own `mode con: cols=N` line rather than assuming one, so it follows a change to that
line instead of going stale, and it stays silent in a script that never resizes — that script
could be running in any terminal, and guessing a width would invent findings. Colour variables
are counted as zero columns, since a prompt's variables are almost always ANSI escapes; that
can only under-estimate a prompt, so it never invents a finding that way either. Both shapes
are read, `set /p "VAR=text"` and `set /p VAR="text"`; the `set /p VAR=<file` read-from-file
idiom has no prompt and is not matched.

By hand: measure the visible text between `=` and the closing quote, and compare it against the
width the script asks for. On the script this was found in, fourteen of 111 prompts were over.

**Fix.** Keep the question short and put the explanation on its own `echo` line above it. This
is better writing anyway: the parenthetical that pushed the prompt over the limit is usually the
part the user most needs to read, and it gets a full line instead of being crammed onto the end
of a question.

```bat
rem  before - 102 columns, so the caret lands at column 2
set /p "_cm=Also open Windows Disk Cleanup (cleanmgr) for the system drive? The tool does not wait for it. (Y/N): "

rem  after - the explanation gets its own line, the question is 70 columns
echo   Cleanup opens in its own window; the tool does not wait for it.
set /p "_cm=Also open Windows Disk Cleanup (cleanmgr) for the system drive? (Y/N): "
```

A script that never calls `mode con` has no declared limit, so keep prompts under about 78
columns — that survives an 80-column window too.

Worth knowing when you move a `mode con` call. Resizing at the very top, before anything
prints, is what most scripts were written against; deferring it (so an unattended run does not
clear the caller's console, say) is a reasonable change on its own, but it changes when the
window and the buffer agree on a width — and in the case this came from, that was the change
that turned a cosmetic wrap into a question being typed over.

---

## 61. A message printed just before a `cls` is erased before anyone reads it

**Symptom.** The user answers Y and the menu comes straight back, with nothing said. The script
did print an `[ERROR]` or a `[WARN]`; it was on screen for one command.

**Cause.** A routine prints the message and returns, and its caller jumps to a screen whose first
command is `cls`:

```bat
:PresetBegin
if not exist "!tmp!" (echo [ERROR] Could not create the backup & exit /b 1)
...
call :PresetBegin light
if errorlevel 1 goto MenuPresets     :: :MenuPresets starts with cls
```

`cls` empties the buffer; it does not scroll the text up. Measured in a classic console host
(120 x 9001 buffer): after `echo MSG & cls` the text was in none of the 9,001 rows. Windows
Terminal is built to clear its scrollback on `cls` too (microsoft/terminal PR 5627); not measured.
The routine cannot see that its caller clears the screen, and the caller cannot see that anything
was printed, so both look right. One audit found this in both of two production scripts: a backup
folder that could not be made, an undo file that could not be updated, a verdict line, the errors
of a multi-step setup.

**Detection.** Review: for each `[ERROR]`/`[WARN]` echo, follow every caller to the next prompt or
`pause` and ask whether a `cls` comes first. `analyze_batch.py` cannot see it, because the print
and the `cls` sit in different routines; a driver can
([driver-harness.md](../../batch-testing/references/driver-harness.md), "A message the next screen wipes").

**Fix.** Hold in the routine that prints, where the failure is known, and gate the hold off for a
run with nobody at it:

```bat
echo [ERROR] Could not create the preset backup in "!BACKUP_DIR!".
if not defined _CLIANY pause
exit /b 1
```

Here `_CLIANY` is set for any command-line option; a script with no command-line mode holds
always. The gate matters: in a hidden console that nothing types into (as under a scheduled task;
Task Scheduler itself was not run) `pause` was still waiting after 6 s, while with stdin redirected
from a file, NUL or a pipe it returned at once. A timed hold does not replace the gate: `timeout`
refuses redirected input, and `choice /t` waited on an open pipe with no data. The other fix is to
print the message after the redraw.

---

## 71. `type` of a UTF-8 file reaches the console in raw chunks, and a split character is a `?`

**Symptom.** Box drawing or a QR code `type`d from a UTF-8 file under `chcp 65001` shows a `?`
(Windows Terminal: a replacement glyph) at one or two spots, different from run to run of the
tool, while the file itself is right and a test that captured the output through a pipe passed.

**Cause** (measured on build 26100 by reading the pipe one write at a time). For a file without a
UTF-16 BOM, cmd's `type` copies the bytes to its output as they come: a first write of 80 bytes,
then pieces of about 4 KB. A console decodes each write on its own, so a write that ends inside a
3-byte character - `█` is `E2 96 88` - leaves fragments that the console draws as `?`, and the
next write starts with the rest. A pipe reassembles the writes, which is why a driver never sees
it. Only a text of multi-byte characters is exposed: ASCII art cannot split.

**Fix.** Write the file as UTF-16 LE with a BOM (`[Text.Encoding]::Unicode` in PowerShell): cmd's
`type` recognises the BOM and converts the text itself, whole characters only (measured: the writes
end on character boundaries). Through a pipe that text comes out in the console code page cmd had
when it started: a `chcp` inside the same cmd does not change the page it converts with (measured:
`chcp 65001 & type u16.txt` piped out CP437 bytes from a 437 console, and a second cmd started
afterwards converted to UTF-8), so a driver sets the console page before it launches cmd. On the
console itself no conversion happens. `for /f "usebackq delims=" %%L in ("file") do echo(%%L` is whole as well, one write per
line, but it skips empty lines and lines starting with `;`, so it suits a picture with a quiet zone
and not a free text.

---

## 78. A `start /b` child shares the console and keeps cmd's handles

**Symptom.** One of three: a test runner that reads a driver's output through a pipe never sees
the end; reading the driver's redirect file fails with *being used by another process*; a helper
in the background that writes escape sequences prints `←[95m` as text now and then.

**Cause** (measured unless marked).

- `start /b` starts the child in cmd's console and hands it cmd's inheritable handles. A driver
  whose output a runner pipes passes the pipe on, so the runner's `ReadToEnd` waits for the
  background child to exit; a driver whose output cmd redirected to a file leaves that file open,
  for writing, in the child.
- CTRL+C reaches the child but is ignored unless it enables CTRL+C processing; CTRL+BREAK still
  ends it (documented under `start /b`).
- cmd turns VT processing off on the shared screen buffer while a foreground program runs, and on
  again afterwards: a mode sampler saw the output mode drop from `0x0007` to `0x0003` (and mouse
  input added to the input mode: cmd writing back the mode it started with, below) for exactly the
  time a foreground child ran. Escape sequences a background process writes in that window print
  raw. Also reported by eryksun on the Python bug tracker; not in Microsoft's documentation.
- With `<nul >nul 2>&1` on the `start` line the child's standard handles are nul, and the console
  stays shared: `$Host.UI.RawUI` still reads and writes the screen.

**Fix.** Run a driver that starts a long-lived child with its output in files, read them with
`FileShare.ReadWrite`, and post the child's stop signal in a `finally` so a failed assertion does
not leave it running. Draw from a background process with cell writes (`WriteConsoleOutput`,
PowerShell's `RawUI.SetBufferContents`): they need no VT mode and never move the cursor. The whole
pattern is in [console-animation.md](../../embedded-powershell/references/console-animation.md).

**The input mode is shared too, and cmd writes its own back.** QuickEdit (0x40), mouse input (0x10)
and processed input (0x1) belong to the console, not to a process. Measured in a hidden classic
console (Windows PowerShell 5.1, build 26100), where a new console starts at 0x1f7: cmd keeps the
mode it found at its own start, less mouse input, between programs, and sets exactly that start
mode while each program it runs with the console as input is running. So QuickEdit that a helper
cleared came back for good at the batch's next external program, and a helper that polls to clear
it cannot keep it off; a cmd started after the change kept the changed mode. To hold a mode for a
session, a wrapper saves it, sets `(mode | 0x80) & ~0x50` (0x80 is the extended-flags bit), runs
`cmd /d /s /c` on the script in the same console, waits, and restores the saved mode only if the
console still holds the one it set: two processes that each save and restore race, and a helper's
restore that landed after the launcher's left QuickEdit off in 10 of 10 runs. Keep mouse input on
only while reading the mouse: with it on and QuickEdit off, Windows Terminal 1.25 gave six posted
wheel notches to the program and its tab did not scroll, while the classic console scrolled and
passed none.

**Every process on the console gets each Ctrl+C.** Measured in a hidden classic console with
`GenerateConsoleCtrlEvent` sent while a batch ran (at a `set /p` the same call raised no question,
[console-animation.md](../../embedded-powershell/references/console-animation.md#testing-it)).
`SetConsoleCtrlHandler(NULL, TRUE)` passes to the children started after it: a batch that a wrapper
started after that call never asked *Terminate batch job (Y/N)?* and ran to its end, and
`[Console]::TreatControlCAsInput = $true` clears processed input on the shared console, so start the
child first and change Ctrl+C handling after (a test runner that hands the same down is pitfall 126).
A cmd that waits for a child batch asks its own
question once the child ends, so the user answers twice; `call :run 3<&0 4>&1 <nul >nul`, with the
child's line in `:run` ending in `0<&3 1>&4`, gave one question, since the waiting cmd's question
read N from nul and printed nowhere (with `<CON` instead, a PowerShell child could not set the
console mode). While processed input is off, Ctrl+C is a key record with character 3, and one left queued
is the next `set /p`'s data: the prompt showed `^CY` and `if "!x!"=="Y"` was false (one real-key run
each in the classic console and in Windows Terminal).

---

## 80. A PowerShell started while a classic console is at code page 65001 switches it to a raster font

**Symptom.** In a classic console window (conhost), box-drawing lines turn into `?` once a
PowerShell helper starts, even one started with `start "" /b ... <nul >nul 2>&1` that never writes
to the console. Block characters such as `█ ░ ▒ ▓` still show. The cells hold the right characters
(`ReadConsoleOutput` returns them); only the window draws them wrong. Windows Terminal draws text
with the font from its own settings instead.

**Cause** (measured on Windows 11 24H2's conhost with Windows PowerShell 5.1, a window on the
default font). The window starts in Consolas, and `chcp 65001` keeps Consolas. About half a second
after powershell.exe starts while the code page is 65001, the font becomes the raster font
Terminal 8x12, which has no heavy box characters. At code page 437 nothing changes. Called
directly, `SetConsoleOutputCP`, `SetConsoleCP`, .NET's `Console.OutputEncoding` and
`InputEncoding`, and cmd's `chcp` leave the font alone, and so does a switch to 65001 made after
PowerShell's first statement has run. A DosTips forum user reported the same symptom without a
cause.

**Fix.** Start the PowerShell while the code page is 437 and go back to 65001 only once it is up.
For a helper that keeps running, let its first statement make a marker file and have the batch
wait for it, with a bound, before it draws the next screen. A call that runs to completion can be
wrapped: `chcp 437`, the call, `chcp 65001`, as long as its own console output needs no UTF-8.

---

## 85. `findstr` cannot open a named file whose path leaves the ANSI code page

```bat
findstr /b /c:"Successfully paired" "%TOOL_TMP%\pair.txt" >nul && goto paired
```

With the scratch folder under a user folder named in Cyrillic, on a Windows whose system locale is
English (ANSI code page 1252), this `findstr` finds nothing in a file that holds the line, and the
script reports a failure that did not happen: an `adb pair` that worked came out as "pairing failed".
Measured on Windows 11 (26100): the same file read as redirected input, `findstr ... <"file"`, is
found; `type` and `for /f "usebackq"` read it as well; `chcp 65001` does not help. `findstr`
evidently opens a file named on its command line through the ANSI code page, so a path with a
character outside it does not open. A Russian system locale (code page 1251) covers Cyrillic, so the
same user name works there: the failure follows the system locale ("Language for non-Unicode
programs"), not the display language. A machine with a Russian display and an English system locale
is exactly the one that breaks.

`%TEMP%`, `%USERPROFILE%` and every folder under them carry the user's name, so every scratch file a
script writes there is exposed.

`sort.exe` given a path fails the same way, and so does `findstr /g:` with a strings file; `find`, `more`,
`fc` and `certutil` open such paths (measured the same way).

**Fix.** Read the file as redirected input, where cmd opens it with the Unicode API and `findstr`
only reads a handle - and put the command in a block:

```bat
(findstr /b /c:"Successfully paired" <"%TOOL_TMP%\pair.txt") >nul 2>&1 && goto paired
for /f "tokens=3" %%s in ('^(findstr /b /c:":: DEVICE " ^<"%%BAKFILE%%"^) 2^>nul') do set "dev=%%s"
"%SystemRoot%\System32\sort.exe" /r <"%TOOL_TMP%\keys.txt" >"%TOOL_TMP%\rank.txt"
```

The block is for a missing file: a failed input redirect prints *The system cannot find the file
specified.* past a `2>nul` on the same command, before or after the `<`, and only a redirect around a
block catches it. The block keeps everything else: errorlevel, `&&` and `||`, output to the console
or to a file, and an `if` or `for ... do` in front still controls the whole chain (measured: a false
`if` runs neither branch). One place takes no block: the left side of a pipe. An external program
there runs in the same cmd, but a block runs in a child cmd with delayed expansion off, where a
`!var!` path stays unexpanded - write `findstr ... <"!f!" | more` there. Mind what else changes: no
file name in the output, so `/m` or several files at once need another shape; redirected input is
limited to 8,191 bytes per line by Dave Benham's list of FINDSTR limitations (dostips.com), though a
9,000-byte line gave no false `/b` match here; and the same list reports a hang on Windows 7 when
the last line has no line feed (it read fine on Windows 11). A `sort` that wrote with `/o` and was
followed by an `if not exist` fallback needs `|| del` of the output, since `>` creates the file even
when `sort` fails. To test it, hand the folder name to the script through the environment, the way
`TEMP` arrives: a name typed into the .bat is read in the console's code page and is not the same test.

---

## 89. `for /f` reads a UTF-16 file as nothing, and a UTF-8 BOM sticks to the first token

**Symptom.** A settings file saved by Windows PowerShell 5.1's `>` (UTF-16 LE with a BOM) reads as
empty, and the script says the file has no valid lines. One saved as UTF-8 with a BOM loses its
first directive as an "unknown key" that prints with three odd characters in front. PowerShell 7's
`>` writes UTF-8 without a BOM (Microsoft Learn, about_Character_Encoding), so a test file made
there shows neither problem.

**Cause.** `for /f` over a file reads bytes in the console code page: UTF-16's zero bytes cut every
line, and a UTF-8 BOM (`EF BB BF`) is three characters in an OEM or ANSI code page, one on a UTF-8
console.

**Detection.** Review: a `for /f` that reads a settings or list file by name instead of through
`type`, or a first key that is checked with no strip. Test the reader with three files: UTF-8 with a
BOM, UTF-16 LE with a BOM (what Windows PowerShell's `>` writes) and plain ASCII.

**Fix.** Read through `type`, which converts a UTF-16 file that has a BOM, and drop up to three
leading characters outside printable ASCII from the first key only, when no valid key starts with
one:

```bat
for /f "eol=# tokens=1,* delims==" %%A in ('type "%%CFG%%" 2^>nul') do ( ... )
```

The doubled percent signs let the child read the path from the environment. With a BOM, the first
line's `#` is no longer first, so `eol=#` misses it: after the strip, skip a key that starts with
`#`. Measured on build 26100 with a menu-driven tweaker's own reader: UTF-8 with a BOM, a BOM before a comment
line and UTF-16 LE with a BOM all read as their directives. When no line was read at all, say the
file may not be plain text, rather than pointing at the key list. `type` converts UTF-16 only when it
is little-endian and starts with its BOM. A big-endian file passes through unconverted: with its
BOM (Notepad's *Unicode big endian*) `for /f` reads one junk key, which the strip leaves empty, and
without one it reads nothing.

The strip is pitfall 48's whitelist loop run on one character at a time: printable ASCII is the
delimiter list (the space last, `eol=` one of its characters), so only a character outside it yields
a token. Call it once, for the first line's key, with delayed expansion on:

```bat
:BomStrip
rem  First key only: drop up to three leading characters outside printable ASCII.
set "_n=0"
:_bsNext
if not defined _k goto :eof
set "_c=!_k:~0,1!" & set "_odd="
for /f "eol=A delims=^!#$%%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\]^_`abcdefghijklmnopqrstuvwxyz{|}~ " %%c in ("!_c!") do set "_odd=1"
if not defined _odd goto :eof
set "_k=!_k:~1!"
set /a _n+=1
if !_n! lss 3 goto _bsNext
goto :eof
```

Measured on build 26100 at code pages 437, 866, 1252, 1251 and 65001, through the `type` loop above:
a UTF-8 BOM before `power=1` and before a `#` comment, plain ASCII, and UTF-16 LE with a BOM all gave
the key `power` (and the comment was skipped); a key disabled with `;` and one starting with `^` kept
that character; at 65001 the BOM is one character and the loop removed just that one. A `"` cannot be
a delimiter, so a first key that starts with one loses it too; KEY=VALUE keys do not.

Never strip "any character that is no letter or digit": that also strips a `;` or `+` someone put
in front of a line to disable it, and the line goes live. At code page 65001 the BOM is one
character, and `if /i` compares the way Windows sorts, which gives it no weight:
`if /i "!k!"=="!k:~1!"` is true only when the first character is such a mark. Measured: true for
U+FEFF, U+00AD, U+200D and U+2060; false for every printable ASCII character, tab, space and
U+200B. Strip the first character only then.

---

## 91. `mode cols,lines` in Windows Terminal resizes the hidden console, not the tab

**Symptom.** In a Windows Terminal tab shorter than the script's `mode` size, a screen taller than
the tab comes out rows off. Cells another process writes (a logo animation) land on the menu below
the logo, and a prompt can be drawn over a menu row. The same script in a classic console window is
fine. A screen that fits the tab can still outgrow it: a menu that asks again in place after an
empty answer adds one line per Enter.

**Cause.** The tab hosts the script in a pseudo console (ConPTY). `mode 100,37` resizes that hidden
console, and ConPTY asks the terminal to follow with `CSI 8;37;100 t`; the tab kept its own size (a
user's 120x30 tab). Measured on build 26100 in a 120x30 pseudo console: after `mode 100,37` the
console reported a 100x37 window at row 0, and after 34 lines its cursor sat on row 34 while the tab
had scrolled. Text streamed line by line still lands. Anything ConPTY places by row lands at the
console's row in the tab's coordinates, off by however far the tab scrolled: cells written with
`WriteConsoleOutput` or `SetBufferContents`, or a repainted prompt. A `cls` is sent as an erase and
a CRLF per console row, which scrolls the tab further. The console did not scroll, so nothing in it
can see the damage: an animator's anchor check passes.

**Fix.** Resize only a classic console. A pseudo console holds exactly the rows the tab shows (no
scrollback); a classic window holds hundreds (9001 by default on Windows 10 and 11, 300 on older
versions). Read the buffer height before resizing and skip `mode` below 300 lines. `mode con` lists
the line count first; take the first number after a colon:

```bat
set "NOMODE=" & set "_conl="
for /f "tokens=1,* delims=:" %%a in ('mode con 2^>nul') do if not defined _conl for /f "tokens=1" %%c in ("%%b") do (
    set "_conl=%%c"
    for /f "delims=0123456789" %%d in ("%%c") do set "_conl="
)
if defined _conl if !_conl! LSS 300 set "NOMODE=1"
if not defined NOMODE mode 100,37
```

Delayed expansion must be on. A classic window whose buffer was set below 300 lines keeps its size
too, which is harmless; when the read fails, `mode` runs as before. `WT_SESSION` is no test: a classic
window started from a tab inherits it. The class of `GetConsoleWindow()` is exact
(`PseudoConsoleWindow`), but needs P/Invoke. A real-console snapshot reads the console's cells and
looked right while the tab showed two logos, so test what the tab shows. Run the case in a pseudo
console of the tab's size, and replay the VT stream through a small terminal model with scrollback
([console-animation.md, Testing it](../../embedded-powershell/references/console-animation.md#testing-it)).
Fix every script in the project that resizes: a menu-driven tweaker kept
its `mode con: cols=100 lines=36` after an ADB front-end in the same project got this check, and four
days later ten empty Enters at a menu that fits a 30-row tab put its rain animation on the menu text.

---

## 93. A child with its output in nul still reads the keyboard

**Symptom.** A step that runs a tool as `cmd /s /c "net stop cryptSvc" >nul 2>&1` seems to hang. The
tool asked a question (net stop asks before it stops a service others depend on), the question went to
`nul` with its output, and the next key the user types answers it, often the default *No*.

**Cause.** `>nul` redirects only the output: the child inherits the parent's standard input, which is
the console. Measured: a child `cmd /d /c "set /p q=Continue? " >nul 2>&1` waited with nothing on
screen, and the next line typed was taken as its answer; with `<nul` added it returned at once.

**Fix.** Give every child that is not meant to ask anything `<nul`, in the shared runner too:
`cmd /s /c "!_cmd!" <nul >nul 2>&1`. A question then reads end-of-input and the tool takes its default
or fails, which the exit code reports. Where a known question is avoidable, avoid it, but check
that the way round works: stopping the dependent service first does nothing for AppLocker's
AppIDSvc (it depends on CryptSvc), which runs as a protected service since Windows 10. Microsoft
documents that no unprotected process, an administrator's included, may send a protected service a
control such as stop. Give nearly every adb call `<nul` (an interactive `adb shell` must not have
it), so it cannot take the next `set /p`'s input. A menu-driven tweaker's shared runner lacked it
until 2026-10-22.

---

## 108. `sed -i` from Git Bash rewrites a CRLF script as LF

**Symptom.** A one-word edit, `sed -i 's/GAMEBAR EDGE/GAMEBAR RAWINPUT EDGE/' script.cmd`, left a
9,600-line script with LF endings: the analyzer's `eol-lf` warning fired, the hunk-transplant tool refused
every later change ("line endings differ"), and a `goto` in a driver test would have missed its label
(pitfall 11). Measured 2026-10-29; the master was restored from the copy taken before the edit.

**Cause.** Git for Windows' sed reads the file in text mode and writes its output with LF; `-i` then
replaces the file with that output. The edit itself was right; the bytes around it were not.

**Fix.** Never run `sed -i`, `perl -pi` or any whole-file writer that normalises on a `.cmd`, a harness
or a shipped text file. Make the change through `crlf_edit.py` (`replace_all.py <file> <old> <new>
<count>` edits every occurrence with a count check and keeps the bytes), run `crlf_edit.py report`
afterwards, and keep a copy of the master before each hand edit, so a slip costs a restore.

---

## 122. Under ConPTY a quick second press on a cell arrives as `DOUBLE_CLICK`, and a wheel turn fills the button state

**Symptom.** A console screen driven by mouse clicks misses some: a quick second click on a button
does nothing, a wheel turn acts as a click, and in Windows Terminal a helper lost almost every real
click while every injected test click passed.

**Cause.** A mouse record's `dwButtonState` means what its `dwEventFlags` say. Measured on Windows
11 24H2 (build 26100) in Windows' own pseudo console (`CreatePseudoConsole`, no window), with SGR
mouse input written to it, a logger in input mode 0x98 and a double-click time of 500 ms:

| Input written | What the logger read |
|---|---|
| a click, then a press on the same cell 272-273 ms later, with or without a focus-out before the click and a focus-in after it | the press flagged 2, `DOUBLE_CLICK` |
| a press on the next cell (261 ms), on the same cell after 982 ms, or after focus records alone | flags 0 |
| a press, then a move with the button held inside that cell 54 ms later | the move flagged 3, `MOUSE_MOVED` + `DOUBLE_CLICK` |
| one wheel notch up, one down | flags 4, `MOUSE_WHEELED`; `dwButtonState` 0x00800000 and 0xFF800000 |

Focus-out, click, focus-in is the order in which Windows Terminal delivers the click that activates
its window (pitfall 123). The wheel's high word is +128 or -128, not 120, with no button bit, yet a
non-zero test reads it as a press. With a real pointer, a press, a 2-pixel move inside the cell and
a release came as flags 0, 1, 0 in classic conhost and 0, 3, 0 in Windows Terminal 1.25. Classic
conhost's own double-click pairing was not measured.

**Fix.** Read the flags first. A wheel record is never a press: take the direction from the high
word's sign, not its size. A move is a move whatever else is set, and `DOUBLE_CLICK` counts as a
second click only on a record that is not a move. A handler that acts only on presses with flags 0
ignores, under ConPTY, the click right after an activating click and any quick re-click on the same
cell: choose that on purpose. Draw no confirming target within a cell of the click that just acted:
a second click slower than the double-click time arrives unflagged and answers whatever the next
screen put under the pointer.

```csharp
// before - any button bit is a press, and any flag cancels the pending click
if (m.dwButtonState != 0) Press(m);
if (m.dwEventFlags != 0) pending = null;

// after - MOUSE_MOVED 1, DOUBLE_CLICK 2, MOUSE_WHEELED 4
uint f = m.dwEventFlags;
if ((f & 4) != 0) Wheel((short)(m.dwButtonState >> 16) > 0 ? 1 : -1);   // the sign only
else if ((f & 1) != 0) Move(m);
else if ((m.dwButtonState & 1) != 0) Press(m, (f & 2) != 0);   // left button; true: DOUBLE_CLICK
```

---

## 123. The click that activates a console window is swallowed by classic conhost and delivered by Windows Terminal

**Symptom.** A console screen driven by mouse clicks acts on a click that was only meant to bring
its window forward, or ignores the first real click after every return to the window.

**Cause.** The hosts deliver that click differently. Measured once per row with a real pointer on
Windows 11 24H2 (build 26100): input mode 0x98 (mouse input on, QuickEdit off), a logger writing
every record with millisecond times, an explicit `conhost.exe` against Windows Terminal 1.24:

| Activation | Classic conhost | Windows Terminal 1.24 |
|---|---|---|
| a click in the window | focus-in 7 ms after the press, no press record, one record with no button and no flags at the release | press, release, focus-in 14 ms after the release |
| a click on the title bar, or a program bringing the window forward | focus-in only | focus-in only |

A deliberate second click arrived whole in both, and neither host sent mouse records to a window
that was not in front. So "ignore the first press after a focus-in" eats that deliberate click and
never the activating one. Focus records also go to whichever program reads the input next: with
injected records, a `set /p` between two runs of a helper read and dropped them, and a helper that
kept "unfocused" from its last run then refused every click until the answer was typed.

**Fix.** Act on no press read while unfocused, ignore a release with no press before it, and hold
each click about 100 ms after its release, dropping it if a focus-in comes first (a design sized on
the one 14 ms gap, not a measured bound). Take focus afresh at each read: in classic conhost compare
`GetForegroundWindow()` with `GetConsoleWindow()` and treat 0 as focused (a hidden test desktop
returned 0). Under Windows Terminal `GetConsoleWindow()` is not the window on screen (its class is
`PseudoConsoleWindow`, pitfall 91), so only the focus records within the read can tell. Under
ConPTY the next press on the same cell within the double-click time arrives as `DOUBLE_CLICK`
(pitfall 122).

```csharp
// before - classic conhost never delivered the activating click, so this eats the next one,
// and Windows Terminal delivered it before the focus-in, so this never sees it
if (focusIn) skipNextPress = true;

// after - in classic conhost, focus taken afresh at each read; a held click waits for a focus-in
IntPtr fg = GetForegroundWindow();
bool focused = fg == IntPtr.Zero || fg == GetConsoleWindow();
// focus record: focused = bSetFocus; a focus-in drops the held click
// press: down = focused;  release: if (down) hold the click with its time; down = false
// a click held 100 ms with no focus-in since: act on it
```

---
