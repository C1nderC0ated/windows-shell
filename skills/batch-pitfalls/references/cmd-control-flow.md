# Control flow, exit codes and input

Labels, goto and call, `shift` and `%0`, errorlevel and exit codes, set /p and choice, keys typed ahead, set /a, for loops, wildcards in names, picking the newest version folder, finding a command (the current folder before PATH), starting a program that is missing, a batch file rewritten or relaunched while it runs, and cleanup commands that report the wrong thing. Part of the `batch-pitfalls` catalog; the numbers are the catalog's own.

## Contents

4. [Stale `set /p` re-runs the last choice](#4-stale-set-p-re-runs-the-last-choice)
7. [errorlevel captured inside a block](#7-errorlevel-captured-inside-a-block)
10. [Broken goto/call targets and duplicate labels](#10-broken-gotocall-targets-and-duplicate-labels)
14. [ASCII sort picks the wrong "latest" version](#14-ascii-sort-picks-the-wrong-latest-version)
29. [Falling through into a `call`ed routine ends the script](#29-falling-through-into-a-called-routine-ends-the-script)
37. [`goto` out of a `call`ed routine leaves the call stack one frame deep](#37-goto-out-of-a-called-routine-leaves-the-call-stack-one-frame-deep)
39. [`set /p` cannot tell EOF from Enter, so an unbounded input loop spins forever](#39-set-p-cannot-tell-eof-from-enter-so-an-unbounded-input-loop-spins-forever)
40. [`shift` renumbers `%0`, so `%~dp0` stops naming the script](#40-shift-renumbers-0-so-dp0-stops-naming-the-script)
41. [errorlevel is clobbered by the next command — and `del` always clears it](#41-errorlevel-is-clobbered-by-the-next-command--and-del-always-clears-it)
42. [`set /a` is 32-bit signed: it saturates a variable but errors on a literal](#42-set-a-is-32-bit-signed-it-saturates-a-variable-but-errors-on-a-literal)
43. [A missing `for /f` token expands to empty, not to nothing](#43-a-missing-for-f-token-expands-to-empty-not-to-nothing)
47. [`cd` into a tool folder does not put it on PATH](#47-cd-into-a-tool-folder-does-not-put-it-on-path)
49. [`choice` returns 0 on Ctrl+C, so an `if errorlevel 2` confirmation means Yes](#49-choice-returns-0-on-ctrlc-so-an-if-errorlevel-2-confirmation-means-yes)
50. [`if errorlevel 1` is "1 or higher", so a negative exit code reads as success](#50-if-errorlevel-1-is-1-or-higher-so-a-negative-exit-code-reads-as-success)
55. [`del` reports success even when the file is still there](#55-del-reports-success-even-when-the-file-is-still-there)
60. [`for` and `if exist` read `*` and `?` in a name as wildcards](#60-for-and-if-exist-read--and--in-a-name-as-wildcards)
64. [A pipeline hides its first stage's failure, and `findstr` has error exits](#64-a-pipeline-hides-its-first-stages-failure-and-findstr-has-error-exits)
77. [Every `goto` and `call` scans the file, so a wait loop pays a scan per turn](#77-every-goto-and-call-scans-the-file-so-a-wait-loop-pays-a-scan-per-turn)
83. [`set /p` from a file reads a line as it is, but a bare LF does not end it](#83-set-p-from-a-file-reads-a-line-as-it-is-but-a-bare-lf-does-not-end-it)
84. [A first `for /f` line of about 8,200 characters prints the environment and leaves the loop's `setlocal` open](#84-a-first-for-f-line-of-about-8200-characters-prints-the-environment-and-leaves-the-loops-setlocal-open)
95. [`choice` returns 255 at end of input, and `if errorlevel` reads it as the last answer](#95-choice-returns-255-at-end-of-input-and-if-errorlevel-reads-it-as-the-last-answer)
100. [`forfiles` exits 1 for "no file matched" and for an error alike, and `/d` compares calendar dates](#100-forfiles-exits-1-for-no-file-matched-and-for-an-error-alike-and-d-compares-calendar-dates)
118. [A batch file rewritten while it runs is read on from the old byte offset](#118-a-batch-file-rewritten-while-it-runs-is-read-on-from-the-old-byte-offset)
119. [Keys typed ahead stay queued for `set /p`, while `choice`, `pause` and `timeout /t 0 /nobreak` drop them](#119-keys-typed-ahead-stay-queued-for-set-p-while-choice-pause-and-timeout-t-0-nobreak-drop-them)
120. [A batch that relaunches itself runs the lines above its relaunch gate twice](#120-a-batch-that-relaunches-itself-runs-the-lines-above-its-relaunch-gate-twice)
121. [`start` with a program that cannot be found waits on a message box](#121-start-with-a-program-that-cannot-be-found-waits-on-a-message-box)
124. [`exit /b N` with a command after it in the same block or line makes `cmd /c` exit 0, while a `call`er still reads N](#124-exit-b-n-with-a-command-after-it-in-the-same-block-or-line-makes-cmd-c-exit-0-while-a-caller-still-reads-n)
125. [After Ctrl+C, cmd finishes the block or line it is in before it asks to terminate the batch job](#125-after-ctrlc-cmd-finishes-the-block-or-line-it-is-in-before-it-asks-to-terminate-the-batch-job)

---

## 4. Stale `set /p` re-runs the last choice

**Symptom.** The user presses Enter on a menu without typing anything and the
script re-runs whatever they picked last time — sometimes something
destructive like a reboot or a reset.

**Cause.** `set /p CHOICE=` leaves `CHOICE` untouched on an empty Enter. If
`CHOICE` still holds the previous value, the dispatch below re-fires it.

**Detection.** Two tiers. `setp-stale` (INFO, per line) flags an uncleared
prompt whose value *drives dispatch* — a computed `goto`/`call` or comparisons
against 2+ distinct values — where a stale value re-runs the last action.
Plain Y/N confirms are rolled into one `setp-stale-confirms` summary per file
(a stale `Y` + bare Enter auto-confirms; lower risk, but real). A clear on the
prompt line itself counts: `set "kb=" & set /p kb="..."` is recognised.

**Fix.** Clear the variable immediately before every prompt, so a bare Enter
means "no choice":

```bat
:: before
:menu
set /p CHOICE=Select: 
goto :do_%CHOICE%

:: after
:menu
set "CHOICE="
set /p CHOICE=Select: 
if not defined CHOICE goto :menu
goto :do_%CHOICE%
```

The compound one-liner form does the same and also absorbs a phantom empty
line handed to `set /p` right after a slow probe (the "press-twice" bug —
re-prompt *without* redrawing on empty input so the redraw doesn't re-run the
probes):

```bat
:menu_ask
set "kb=" & set /p kb="  Choose An Option >> "
if not defined kb goto menu_ask
```

---

## 7. errorlevel captured inside a block

**Symptom.** A check that reads `%errorlevel%` inside a parenthesised block
always sees the *old* value, so error handling never triggers (or always does).

**Cause.** `%errorlevel%` is expanded when the whole block is *parsed*, before
any command in the block runs. So it reflects the state before the block, not
the command just above it.

**Detection.** Not reliably static (depends on intent). Watch for `%errorlevel%`
used inside `( ... )` blocks during review.

**Fix.** Use delayed expansion (`!errorlevel!`) so it's read at run time, or
test with `if errorlevel N`, or restructure to flat labels:

```bat
:: before  (sees errorlevel from before the block)
( adb connect %ip%
  if %errorlevel%==0 echo connected )

:: after
setlocal enabledelayedexpansion
( adb connect %ip%
  if !errorlevel!==0 echo connected )
```

---

## 10. Broken goto/call targets and duplicate labels

**Symptom.** A menu option "does nothing," or the script ends with 'cannot find
the batch label'. With duplicates, edits to the "wrong" copy of a label appear to
have no effect.

**Cause.** `goto :typo` with no matching label makes cmd print an error and end
the script. With two `:setup` labels, goto/call find whichever comes first
searching forward from the jump and wrapping at end of file, so the result
depends on where the jump is. Measured, including the details that decide what
the user actually sees:

- The error is `The system cannot find the batch label specified - typo`.
  Whatever is left of the current line or ( ) block still runs before the
  script ends.
- Inside a `call`ed routine, a failed `goto` ends only that routine: control
  returns to the caller with errorlevel 1, as if by `exit /b 1`.
- `call :typo` prints the same error, sets errorlevel 1 and carries on with the
  next line — the menu option "does nothing" apart from that one error line.

**What cmd counts as a label.** More lines than a search for `^:` finds, and fewer names. cmd
splits the file at LF only, and `goto` and `call` take a line as a label when its first character
is `:`, or when its first character, whatever it is, is followed only by delimiters before the
colon: space, tab, `,` `;` `=`, VT, FF or a lone CR, plus 0xFF at code page 437, 0xA0 at 1252, and
at 65001 NBSP, U+3000 and the other Unicode spaces U+0085, U+1680, U+180E, U+2000 to U+200A,
U+2028, U+2029, U+202F and U+205F (27 candidates tried). That character is the line's very first:
blanks and then `x:x` define nothing. At 65001 a multi-byte character counts as one, but one
outside the BMP counts as two; at 437 every byte is a character. After the colon the same
delimiters are skipped. The name then ends at a space or tab, `<`, `>`, `|`, `+`, `&`, `:` or CR,
and at nothing else, so `,` `;` `=` `.` `-` `(` `)` `"` `!` `%`, VT and FF stay in it. A caret
takes the next character as it is: that character neither ends the name nor is skipped, and `^^`
is one caret, so `:Pa^use` is label `Pause`, `:x^ y` is not label `x`, and `:^^x` is label `^x`.
The match folds A-Z only: a name that differs in the case of a non-ASCII letter is another label.
Measured on build 26100 at code page 437 unless named, one CRLF file per shape, with `goto x`
above the shape and the real `:x` below it (`<CR>` is a lone CR, `<TAB>` a tab):

| `goto x` jumped to | `goto x` went on to the real `:x` |
|---|---|
| `.:x`, `x:x`, `x :x`, `(:x`, `":x`, `@:x`, `%:x`, `&:x`, `\|:x`, `):x`, `,:x`, `x;:x`, `x=:x`, `<TAB>:x`, `x<CR>:x`, `@ :x`, `^ :x`, three blanks and `:x` | `xx:x`, `ab:x`, `@@:x`, `x::x`, `x.:x`, `x!:x`, `x@:x`, `x):x`, `^^:x`, two blanks and `x:x`, `<TAB>x:x`, `xx<CR>:x`, `echo x<CR>:x` |
| `: x`, `:,x`, `:;x`, `:=x`, `:^x`, `:X`, `:<CR>x`, `:x y`, `:x<TAB>y`, `:x+y`, `:x:y`, `:x&y`, `:x<y`, `:x>y`, `:x\|y`, `:x ^` | `:x.y`, `:x-y`, `:x,y`, `:x;y`, `:x=y`, `:x(`, `:x)y`, `:x"`, `:x!y`, `:x%y`, `:+x`, `:&x`, `: :x`, `:x^ y`, `:x^&y`, `:^ x`, `:^^x`, `:x^` ending the line |

`call :Pause` found `:Pa^use`, and printed the error above with only `:Pause,x`, `:Pause(` or
`:Pa^^use` in the file. A line over 8,191 bytes is read in pieces of 8,192 bytes of the file: a
`:x` 8,192 or 8,193 characters into an ASCII `rem`, `::` or `echo` line, or 16,384 or 16,385 into
an `echo` line, took the jump from the real label, and so did one 8,192 bytes into a line that held
ten two-byte characters (8,182 characters in), at 437 and at 65001. Falling into a label-shaped
line runs it: `.:x`, `x:x` and `":x` printed `The system cannot find the drive specified.`, and
`x :y` printed `'x' is not recognized...`.

**Detection.** `goto-undefined` / `call-undefined` (ERROR) and `label-duplicate`
(ERROR). These are provably wrong from static reading and should always be zero
before shipping. A computed target (`goto :do_%CHOICE%`) is judged by its fixed
prefix: it is reported only when no label starts with `do_`, because only then
does it fail whatever the variable holds. Guarded by
`tests/computed_jump_regression.cmd`. The analyzer finds labels by cmd's rule above, pieces of
long lines included, so a jump to `@:x` lands and a `call :Pause` with only `:Pause,x` in the file
is reported. A line that only cmd reads as a label, such as a comment written `: menu notes` or a
`.:menu`, is `label-shadow` (WARN) where a jump's search reaches it before the real label: the
search starts after the jump's statement, runs to the end of the file and wraps. Such a comment
right above or below the real label is left alone, since landing on either runs the same code. A
`call :x` whose next line that is not blank or a comment is such a line lands on it, which is
`call-fallthrough` (pitfall 29). `label-duplicate` counts only label lines a reader sees as labels.
The analyzer reads the file as UTF-8, the view of code page 65001, with each byte that is not UTF-8
kept as a character of its own, so labels that differ only in such bytes stay apart. It takes the
65001 delimiters at every code page, and does not model 0xFF at 437, 0xA0 at 1252 or a non-ASCII
first character at 437. Guarded by `tests/labelrule_regression.cmd`.

**Fix.** Rename to resolve the typo or the collision. Re-run the analyzer after
*every* edit so a rename never leaves a dangling jump. `goto :eof` is a built-in
and always valid. Check labels and duplicates by cmd's rule above, on the file's bytes split at
LF; the simplest guard is a script of printable ASCII, tab and CRLF with no line over 8,191
bytes.

---

## 14. ASCII sort picks the wrong "latest" version

**Symptom.** A tool that finds "the newest app-* folder" silently starts
patching an **old** version — but only after the app updates across a digit
rollover. It worked for months first.

**Cause.** `dir /o-n` (and plain string sort) compares character by character:
`app-1.0.9` sorts *after* `app-1.0.10` because `9 > 1`. Any versioned folder
or file pick based on name order has this time bomb.

**Detection.** Review rule: any `dir /o-n`/`/on` (or first-match `for`) used to
choose among versioned names.

**Fix.** Version-sort in PowerShell with a real `[version]` cast and take the
top entry:

```bat
:: before
for /f "delims=" %%D in ('dir /b /o-n "%_droot%\app-*"') do ( set "_appdir=%%D" & goto :got )

:: after (true semantic version ordering)
set "TOOL_DROOT=%_droot%"
for /f "delims=" %%D in ('powershell -NoProfile -Command "Get-ChildItem -Directory (Join-Path $env:TOOL_DROOT '') -Filter 'app-*' | Sort-Object {[version]($_.Name -replace '^app-','')} -Descending | Select-Object -First 1 -ExpandProperty Name"') do set "_appdir=%%D"
```

No carets on those pipes: they sit inside the double-quoted `-Command` string, where cmd
already treats them as text, and a caret inside quotes is passed on literally (pitfall 32).
This example used to write `^|` there. Measured, that form fails — PowerShell reports
`A positional parameter cannot be found that accepts argument` and nothing is returned —
while the form above picks `app-1.0.10`, where `dir /o-n` picks `app-1.0.9`.

---

## 29. Falling through into a `call`ed routine ends the script

**Symptom.** The script exits silently moments after startup, right after a step that
visibly worked. Everything past a certain point is unreachable - a main menu that "never
opens", but only on the common path. An unusual route still reaches it, which makes the
whole thing look like an environment problem rather than a code one.

**Cause.** A routine is `call`ed from the line directly above its own label:

```bat
call :pick_device

:pick_device
...
exit /b 0
```

The `call` runs the routine and returns. Execution then continues onto the next line -
which is the label - and runs the body a **second** time. That pass was not entered by
`call`, so its `exit /b` leaves whatever context the `call` line runs in - at top level,
where this shape usually sits, that ends the batch file (inside another `call`ed routine it
returns from *that* routine instead). Side effects inside the routine happen twice too; a
device picker prompted twice before quitting.

**Detection.** Lintable, and now checked: `analyze_batch.py` reports `call-fallthrough`
(ERROR) when the first non-blank, non-comment line after a `call :X` *is* `:X`, or any line cmd
reads as label `X` (pitfall 10): a comment written `: X notes` there takes the call, and the routine
`:X` further down never runs. Guarded by `tests/callfall_regression.cmd` and
`tests/labelrule_regression.cmd`. Only that unambiguous shape is flagged - with anything
executable in between the author plainly meant control to arrive there, and guessing would
only add noise. Re-run against the pre-fix source of the script this came from and it fires
on the exact line.

The same happens when *other* code runs into a `call`ed routine. A restore picker printed its
list of backups, and a routine added later sat between the list and the question: the list ran
into it, its `goto :eof` ended the batch (the picker had been entered with `goto`), and no backup
could be chosen. It shipped that way. `run-into-call` (WARN) reports a `call`ed label when the
statement above it can end without a `goto` or `exit`; a computed `call :h_%k%` counts for every
label it can reach. The statement is read as cmd reads it:
- An if/else, a block or a group is a wall only when every branch jumps.
- `&&`, `||`, a lone `if` and a `for` leave the jump conditional.
- `^&` in echo text, a goto inside quotes and a goto behind an inline `rem` are text.
- Banner lines (`:====`, `@rem`) are skipped.

`tests/runinto_regression.cmd` holds 37 shapes, each also run alone in real cmd. On the two
calibration scripts the rule reports nothing; on the shipped copy with the bug, it reports that one
label. A WARN, not an ERROR: one routine running into the next on purpose (a shared tail) is
legitimate.

By hand, sanity-check reachability too: if a label is only ever reached from one unusual
path, ask what was supposed to reach it from the normal one. Here the main menu was
reachable *only* via a no-device -> wireless-setup -> back detour, which is why it read as
"works over Wi-Fi, closes over USB" rather than as a bug.

**Fix.** Jump over the routine.

```bat
call :pick_device
goto detect_device      :: without this, :pick_device runs twice and its exit /b kills the script

:pick_device
```

Related, same symptom from the other direction: invoking another `.bat` **without**
`call` transfers control permanently and never returns.

---

## 37. `goto` out of a `call`ed routine leaves the call stack one frame deep

**Symptom.** "Exit" stops exiting. The user picks Exit from a menu, the goodbye banner
prints — and the script resumes *inside* an action they abandoned several screens ago,
at its confirmation prompt. It takes two Exits to leave. Only happens after a particular
earlier step, which makes it look random.

**Cause.** cmd pops a call frame on `goto :eof`, on `exit /b`, on running off the end of
the file, and on a `goto` whose label does not exist — and on **nothing else**. A bare
`goto` to a label that does exist, inside a `call`ed routine, jumps away and leaves the
frame pending forever:

```bat
:RequireFile
if exist "%1" goto :eof
echo [ERROR] missing
goto MenuApps          :: <- jumps out; the frame from "call :RequireFile" is still open
```

The next `exit /b` anywhere in the script — including `:ExitScript`'s — is consumed
returning into that abandoned frame instead of ending the batch file. One stuck frame per
occurrence, and they accumulate.

**Detection.** For every label reached by `call`, check its body for a bare `goto` to a
label outside itself. Restrict the target set to the script's menu/exit labels to keep the
signal clean.

**Fix.** A subroutine returns a *status*; the caller owns the jump.

```bat
:RequireFile
if exist "%~1" exit /b 0
echo [ERROR] missing
exit /b 1

:: caller
call :RequireFile "boot.config"
if errorlevel 1 goto MenuApps
```

Returning a status is also what lets a multi-step caller (a preset, a batch run) depend on
the routine without being stranded part-way through with no summary.

---

## 39. `set /p` cannot tell EOF from Enter, so an unbounded input loop spins forever

**Symptom.** Run interactively: perfect. Run from a scheduler, a pipe that ran out, a CI
step, or plain `script.cmd < nul`: one core pinned at 100% until something kills it. No
output, no error.

**Cause.** The standard menu shape re-asks when nothing was entered:

```bat
:MenuX_ask
set /p "sel=Choose: "
if not defined sel goto MenuX_ask
```

At EOF `set /p` returns **instantly**, leaves the variable unchanged (here: still unset),
and sets errorlevel 1. On a bare Enter it does *exactly the same*. There is no signal to
distinguish them, so the loop has no exit condition at all once stdin is exhausted.

**Detection.** Find every backward `goto` whose cycle contains a `set /p` and no other way
out. A redraw does not make a cycle safe. Take the common shape where an empty or unknown
answer falls through to `goto Menu`: at EOF the redraw *is* the loop, and it runs forever with
a `cls` in it. The same goes for a "blank = back" prompt whose parent menu redraws.

**Fix.** Bounded patience rather than a guess about the terminal. Count *consecutive*
empty reads and give up once they can only be coming from an exhausted stream. At EOF the
limit is reached in milliseconds; a person would have to press Enter a hundred times without
typing anything.

Reset the count on a **real answer**, not on a screen draw. Resetting on a draw works only
while every empty answer re-asks without redrawing. In the `goto Menu` shape above, the reset
runs on every lap and the count never reaches the limit. With the reset on a real answer, one
call after every prompt covers both shapes:

```bat
set "sel=" & set /p "sel=Choose: "
call :NoInput sel || goto ExitScript
if not defined sel goto MenuX_ask

:NoInput
:: %1 = the variable set /p just filled
if defined %~1 (set "_NOIN=0" & exit /b 0)
set /a _NOIN+=1
if %_NOIN% LSS 100 exit /b 0
exit /b 1
```

`:NoInput` returns a status rather than jumping — see pitfall 37. That leaves one hole: a
prompt inside a `call`ed routine. There `goto ExitScript` runs the exit code inside the call,
and its `exit /b` returns to the caller, which carries on. `exit` without `/b` stops
everything, but it also closes the console the user started the script from. To stop every
batch level at once and leave that console open, end with a deliberate syntax error:

```bat
:ExitScript
echo [ERROR] No input - stdin looks closed.
call :_halt 2>nul
exit /b 1
:_halt
()
```

Measured both ways from a nested `call`. After the syntax error nothing more of the script ran
and the interactive cmd took its next command. After `exit` the interactive cmd was gone.
The `exit /b 1` is never reached. It stops the routine visibly falling into `:_halt`, which
`analyze_batch.py`'s `call-fallthrough` check reports.

---

## 40. `shift` renumbers `%0`, so `%~dp0` stops naming the script

**Symptom.** Bundled files are looked for in `C:\` instead of beside the script. Every
"file not found" is a lie about where it looked. Appears the moment the script is given
*any* argument — including an internal relaunch marker it passes to itself.

**Cause.** `shift` renumbers **all** parameters, `%0` included. After one shift, `%0` is
whatever argument moved into slot 0, and `%~dp0` of `/preset:light` is just the current
drive root.

```bat
:parse
set "a=%~1"
if not defined a goto done
shift
goto parse
:done
set "SCRIPT_DIR=%~dp0"     :: no longer this script
```

The loop tests a copy, not `"%~1"`, for the reason in pitfall 5.

**Detection.** Any `%~dp0` / `%~f0` / `%0` textually *after* a `shift` in the same script.

**Fix.** Capture the script's own location at the very top, before anything parses
arguments, and use the captured value everywhere afterwards:

```bat
set "SCRIPT_DIR=%~dp0"
set "_SELFPATH=%~f0"
```

---

## 41. errorlevel is clobbered by the next command — and `del` always clears it

**Symptom.** A guard that "trusts the child's exit code" never fires. The line reads
correctly and is dead: the failure branch it protects is unreachable.

**Cause.** `errorlevel` holds whatever the last command that *sets* it left there. External
programs always set it; many internal commands reset it to 0 on success, but not all —
`echo` leaves it alone. `del` in particular returns 0 whether or not it deleted anything —
verified for both a missing and an existing file, and for one that is held open or
read-only (pitfall 55). So an intervening cleanup silently resets the code being tested:

```bat
powershell -Command "...; exit 1"
if errorlevel 1 del "%out%" >nul 2>&1   :: del succeeds -> errorlevel now 0
if errorlevel 1 goto :failed            :: dead line, can never fire
```

Only the `if not exist` that follows was doing any work — which is fine until the `del`
itself is blocked (antivirus holding a freshly written file), at which point a partial
download installs.

**And the file extension changes the answer.** In a `.cmd` file — but not a `.bat` — the
internal commands `set`, `path`, `prompt`, `assoc`, `ftype` and `dpath` reset errorlevel to
**0** on success. Measured, after `cmd /c exit 7`: in `x.bat` all six leave errorlevel at 7;
in `x.cmd` all six make it 0, while `echo` and `rem` leave it alone in both. (SS64 documents
the same list, sourced to Mark Zbikowski.) So a script that reports failures correctly as
`.bat` reports every one of them as success the day it is renamed `.cmd`:

```bat
some.exe
set "_stage=post-run cleanup"      :: in a .cmd this alone clears the code
if errorlevel 1 goto :failed       :: dead line in a .cmd, live in a .bat
```

The capture below is immune to it — `%errorlevel%` is expanded before the `set` runs — which
is one more reason to branch on the copy rather than on the live value.

**Detection.** Two consecutive `if errorlevel` tests with any command between them; and in a
`.cmd`, any `set` between the command and its check.

**Fix.** Capture the code the instant it matters, then branch on the copy:

```bat
powershell -Command "..."
set "_rc=%errorlevel%"
if not "%_rc%"=="0" del "%out%" >nul 2>&1
if not "%_rc%"=="0" goto :failed
```

---

## 42. `set /a` is 32-bit signed: it saturates a variable but errors on a literal

**Symptom.** An idempotence check decides two clearly different values are equal and skips
a write. Or a running total silently stops accumulating one item.

**Cause.** `set /a` is 32-bit **signed**, and it fails in two different ways depending on
where the out-of-range number comes from:

```bat
set /a x=4294967295          :: "Invalid number." - x is not assigned (keeps any old value)
set "v=4294967295"
set /a x=v                   :: saturates: x = 2147483647
```

Dereferencing saturates at `INT_MAX`; a literal errors and assigns nothing. So any two
values at or above 2^31 compare *equal* after `set /a`, and a large literal drops the
whole term.

**Detection.** Any `set /a` whose operand can exceed 2^31 — DWORD registry data
(`0xffffffff` is 4294967295), byte counts, sizes in bytes.

**Fix.** Keep the units small enough to fit (sum kilobytes, not bytes), stage the value
through a **variable** so an oversized input caps rather than vanishes, and when equality
above 2^31 actually matters, fall back to comparing the raw text:

```bat
if "!_cur!"=="2147483647" if "!_tgt!"=="2147483647" (
    if /i not "!_curtok!"=="!_data!" goto :write     :: both saturated - compare as text
)
```

---

## 43. A missing `for /f` token expands to empty, not to nothing

**Symptom.** A "rebuild it and compare" validator accepts a malformed value — `1.2.3.`
passes an IPv4 check that splits on dots and reassembles four parts.

**Cause.** With `tokens=1-4`, a token that does not exist is substituted with an **empty
string**, not left as literal text and not skipped. So the rebuild of a three-part value
is `1.2.3.` + empty = `1.2.3.` — identical to the input, and the check passes:

```bat
for /f "tokens=1-4 delims=." %%a in ("1.2.3.") do (
    if "%%a.%%b.%%c.%%d"=="1.2.3." echo looks like four parts   :: it is three
)
```

**Detection.** Any rebuild-and-compare that does not separately require the last token to
be non-empty.

**Fix.** Require the final token explicitly, first, and chain the rest onto it so the
later tests never see an empty operand:

```bat
for /f "tokens=1-4 delims=." %%a in ("!v!") do ^
  if not "%%d"=="" if "%%a.%%b.%%c.%%d"=="!v!" if %%a LEQ 255 set "_ok=1"
```

---

## 47. `cd` into a tool folder does not put it on PATH

**Symptom.** A script that ships its own helper binary in a subfolder reports the binary as
missing on *some* machines, while working everywhere the author tested. The error message
sends the user off to install a tool they already have, sitting right there in the folder.

**Cause.** The usual shape is `if exist tools\ cd tools` followed by bare `tool.exe ...`
calls. That resolves only because cmd searches the **current directory** before PATH - and
that behaviour is switchable. When `NoDefaultCurrentDirectoryInExePath` is set (hardened
builds and managed enterprise images do set it) the current directory is dropped from the
search, and every bare call fails at once.

It fails *totally*, which is the confusing part: not one feature degrading, but the very
first probe reporting the tool absent, so the script never starts.

**Detection.** Grep for a `cd` into a bundled folder followed by bare invocations of a
binary that lives there. Reproduce it directly - the variable is honoured per-process, so
setting it in the parent shell is enough:

```bat
set "NoDefaultCurrentDirectoryInExePath=1"
call your_script.cmd          :: bundled tool now "not found"
```

**Fix.** Say where the tool is instead of relying on the search order. One line covers
every later call, however many there are:

```bat
if exist tools\ cd tools
:: %CD% is correct here because this is a TOP-LEVEL statement - cmd expands it when the
:: line runs, i.e. after the cd. Inside a ( ) block it would expand at parse time and
:: still name the old directory, which is the classic way to "fix" this and change nothing.
if exist tool.exe set "PATH=%CD%;%PATH%"
```

Capturing the full path once (`set "TOOL=%CD%\tool.exe"`) and calling `"%TOOL%"` is the
stricter form and worth it for a handful of call sites; the PATH line is what you want when
the script already has hundreds of bare calls, because it fixes them all without touching
any of them.

---

## 49. `choice` returns 0 on Ctrl+C, so an `if errorlevel 2` confirmation means Yes

**Symptom.** A destructive action runs although the user tried to abort it: they pressed
Ctrl+C at the confirmation, answered **N** to cmd's "Terminate batch job (Y/N)?", and the
action went ahead anyway.

**Cause.** Documented contract: `choice` sets errorlevel to the **index** of the key pressed
(1-based), `255` on an error, and **0 on Ctrl+C or Ctrl+Break**. A two-way confirmation
usually tests only the second index and lets Yes fall through:

```bat
choice /c:YN /n
if errorlevel 2 goto :no      :: N
:: falls through = Yes
```

`if errorlevel n` is "n or higher" (pitfall 50), so that Yes branch is really "0 or 1" — and
Ctrl+C lands in it. Declining to terminate the batch resumes at the line after `choice`,
which is the Yes path. Note the other two exits are safe here: an error (255) and a `/t`
timeout (the `/d` default's index) both satisfy `errorlevel 2`. Measured: `choice` with stdin
at EOF returns 255, i.e. the no branch.

**Detection.** For every `choice`, read the branches under it. Each index needs its own test,
and the fall-through has to be the *safe* one.

**Fix.** Test the index you want and let everything else fall to the safe side:

```bat
choice /c:YN /n
if errorlevel 2 goto :no      :: N
if errorlevel 1 goto :yes     :: Y
goto :no                      :: 0 = Ctrl+C, and anything else
```

---

## 50. `if errorlevel 1` is "1 or higher", so a negative exit code reads as success

**Symptom.** A tool that failed is reported as fine. DISM is the usual one: it returns
HRESULTs, which arrive as negative numbers.

**Cause.** `if errorlevel <n>` is documented as true when the exit code is *equal to or
greater than* n. A negative code is less than 1, so the failure branch never fires and the
`else` runs:

```bat
dism /online /cleanup-image /restorehealth
if errorlevel 1 ( echo failed ) else ( echo OK )    :: -2146498529 prints OK
```

Measured after an exit code of `-2146498529`: `if errorlevel 1` silent; `if not errorlevel 0`
fires; `if %errorlevel% neq 0` fires; `if not "%_rc%"=="0"` fires; `||` fires.

**Detection.** Any `if errorlevel 1` guarding a program that can return an HRESULT — DISM,
SFC wrappers, MSI custom actions, .NET tools that return `Marshal.GetHRForException`. Test it
with `cmd /c exit -1` rather than a real failure.

**Fix.** Compare against zero instead of ordering against 1:

```bat
some.exe
set "_rc=%errorlevel%"
if not "%_rc%"=="0" goto :failed
```

`||` is equally correct and shorter for one-liners. `if not errorlevel 0` is true only for
*negative* codes, so it catches these and misses every positive one — use it to add a second
branch, never as the only test.

The same range reading breaks a test meant for one code. A relaunch that exits 3 for "on a
network drive" and branches with `if errorlevel 3` also takes that branch for 9009, which cmd sets
when the program is not found: a PC without PowerShell was told it ran from a network drive, and a
crash code left with no message through `if not errorlevel 1`. Save the code and compare it
exactly: `if "!_rc!"=="3"`, `if "!_rc!"=="0"`, everything else a failure.

---

## 55. `del` reports success even when the file is still there

**Symptom.** A cleanup that counts what it removed - `del "%%F" >nul 2>&1 && set /a _n+=1` -
prints "removed N files" with N equal to the number of files it tried, including the ones an
open handle (antivirus, an indexer, a running program) or the read-only attribute left in
place. The failure branch of `del ... || echo failed` never runs. Nothing says so, because
the output was silenced, and the next run finds the same files again.

**Cause.** `del` returns success whether or not it deleted anything, so neither `&&`/`||`
nor `if errorlevel` can see a failure (pitfall 41 has the errorlevel half). Measured on
Windows 11 build 26100, each cell its own `cmd /d /c` run in a scratch folder, the counter
being `<command> >nul 2>&1 && set /a n+=1`; the held file was opened by a second process
with no sharing:

| File is | `del` | `del /f /q` | `ren` | `move /y` | `del`, then `if not exist` |
|---|---|---|---|---|---|
| free | counted, gone | counted, gone | counted | counted | counted |
| held open, no sharing | **counted, still there** | **counted, still there** | not counted | not counted | not counted |
| read-only | **counted, still there** | counted, gone | counted | counted | not counted |
| missing | counted | counted | not counted | not counted | counted |

`del ... || set "n=FALLBACK"` never took the `||` branch in any row. SS64's `del` page says
the same (errorlevel 0 whether the delete works or fails); Microsoft's `del` page gives no
exit code. `ren` and `move` do report a held file, but they rename a read-only file without
complaint, so they stand in for `del` only where the file is being moved away.

**Detection.** Review only: `del` followed by `&&` or `||` on the same line, a `set /a`
counter fed by a `del`, a "removed N" message. The analyzer does not flag it.

**Fix.** Ask the file system afterwards, and say which files stayed:

```bat
:: before - counts every file, whatever happened to it
del "%%F" >nul 2>&1 && set /a _n+=1

:: after - the file is gone or it is not
del "%%F" >nul 2>&1
if exist "%%F" echo     [WARN] still there: "%%F"
if not exist "%%F" set /a _n+=1
```

Over a free, a held and a read-only file the first form counts 3 with two files left on
disk; the second counts 1 and names both. With `del /f` it counts 2 and names only the held
one. A file that was already missing also counts as gone; test `if exist` before the `del`
as well when "removed by this run" matters. When the point is to move a file away (rotating
a log, setting a backup aside), `ren`/`move` with `&&` is a real test: the held file is not
counted.

---

## 60. `for` and `if exist` read `*` and `?` in a name as wildcards

**Symptom.** A prompt asks for a program name and the tool acts on another one: typed `*.cmd`,
it wrote a setting for `b.cmd`, a file that happened to be in the current folder. A restore menu
lists `Preset_custom_????_1.json`; `if exist` says it is there, and the worker that reads it finds
nothing. A pasted folder, or `C:\logs\*.log`, passes a "the file exists" check, and the next step
fails with a message about something else.

**Cause.** Both take a pattern. A plain `for` treats `*` and `?` in its set as wildcards, even in
quotes (Microsoft's `for` page: "You can use wildcard characters (* and ?) to specify a file
set."), and `if exist` answers for a pattern and for a folder. Measured on build 26100, in a folder
holding `a.cmd`, `b.cmd` and `zz1.exe`:

| Typed | `for %%I in ("!v!") do set "v=%%~nxI"` leaves |
|---|---|
| `*.cmd` | `b.cmd` (the body ran twice; the last match wins) |
| `zz?.exe` | `zz1.exe` |
| `nomatch?.exe`, `C:\no\such\*.cmd` | the whole typed text: the body never ran, errorlevel was left as it was |
| `Wow!.exe` | `Wow.exe` (pitfall 1) |
| `C:\Games\` | empty |

`if exist` was true for `ab?.txt` and `a*` beside `abc.txt`, false for `zz?.txt`, and true for a
folder. Windows forbids `*` and `?` in a name, so one in a path is a pattern or damage, and the
code page does the damage (pitfall 12): a Cyrillic name listed through `for /f ('dir /b')` at 437
arrives as `????.json`, `if exist` on that is true because the pattern matches the real file, and
PowerShell `-LiteralPath` on the same text finds nothing.

**Detection.** Review rule: `for %%X in ("!v!")` or `if exist` on a typed or pasted value, or on
a name taken from a piped listing. Test with `Wow!.exe`, `*.cmd` and `zz?.exe` in a folder where
`*.cmd` matches a real file, and with a folder path.

**Fix.** Strip `"` (pitfall 5), refuse `! * ? % ^` with the padded loop of pitfall 48, take the
base name, and check that something is left (a trailing backslash leaves nothing):

```bat
set "_exe=!_exe:"=!"
if not defined _exe goto :ask
set "_bad="
for /f "tokens=1* delims=^*?%%!" %%a in ("x!_exe!x") do if not "%%b"=="" set "_bad=1"
if defined _bad (echo   Use a plain name - no wildcards, percent signs, carets or exclamation marks.& goto :ask)
for %%I in ("!_exe!") do set "_exe=%%~nxI"
if not defined _exe goto :ask
```

`%` and `^` do this loop no harm; they are refused because a later `call` or command line would
drop or double them (pitfall 53). To tell a file from a folder, refuse `*` and `?` first, then read
the attribute of a path with no trailing backslash: `for %%F in ("!p!") do set "v=%%~aF"` - empty
means missing, a first letter `d` means a folder. Do not use `if exist "!p!\"` for that: it
answers differently in some sandboxes (the `batch-testing` skill, "The session's sandbox answered differently").
Take names from a folder with `for %%F in ("%dir%\*.json")`, which hands them over with no
code-page conversion, and copy them with delayed expansion off (pitfall 1).

---

## 64. A pipeline hides its first stage's failure, and `findstr` has error exits

**Symptom.** A preview says "Would change: nothing" while the two files differ. A snapshot step
prints "Done:" over 0-byte files. The first command had failed both times and nothing said so.

**Cause.** `a | b` leaves b's status and b's input, so a's failure arrives as empty text.
Measured on build 26100:

- `findstr /l /x /v /g:now.txt backup.txt | find /c /v ""` printed 0 for identical files, for an
  empty `now.txt` and for a `now.txt` line of 512 bytes or more. The error text goes to stderr,
  not into the pipe.
- `type missing.txt 2>nul | find /v "" | sort > snap.txt` left status 0 and a 0-byte file;
  `type missing.txt` alone leaves 1.
- `findstr` exits 0 when it prints a line, 1 when it prints none, and 2 on bad input: an empty or
  missing `/g:` file (`FINDSTR: No search strings`), a `/g:` line or `/c:` string of 512 bytes or
  more (`Search string too long`; 511 works, the limit on Windows 7 and later per SS64). A missing
  searched file is exit 1, the same as "no difference". Microsoft's `findstr` page documents
  neither the exit codes nor the limit.

**Detection.** Review rule: a `|` whose left side can fail and whose right side (`find /c`,
`sort`, `findstr`) is read as "nothing found".

**Fix.** Give `findstr` its own output file and status, check the inputs, then count:

```bat
for %%F in ("%now%" "%backup%") do if not exist %%F (echo no verdict & goto done)
for %%F in ("%now%") do if %%~zF EQU 0 (echo no verdict & goto done)
findstr /l /x /v /g:"%now%" "%backup%" >"%diff%" 2>nul
if errorlevel 2 (echo no verdict & goto done)
for /f %%n in ('find /c /v "" ^<"%diff%"') do echo %%n lines differ
:done
```

Measured: identical files gave 0 lines differ, one changed line 1, and an empty, a 512-byte and a
missing `now.txt` all "no verdict". A comparison of lines that can be that long is safer in
PowerShell, with a `HashSet` over both files. For a snapshot, write the first command's output to
a file, test its status, and only then sort or filter it.

When the first stage runs a command on another machine (an `adb shell` listing, a remote query),
its exit code does not prove the list is complete, and Android 6 and older report 0 for every
shell command (pitfall 58). End the remote command with a line only a finished command prints,
and require it before any "not installed":

```bat
adb shell "pm list packages && echo _END" <nul 2>nul | find /v "" >"%TMPF%"
findstr /c:"_END" "%TMPF%" >nul 2>&1 || goto no_answer
findstr /x /c:"package:%PKG%" "%TMPF%" >nul 2>&1 || goto not_installed
```

The `find /v ""` stays: it turns adb's LF-only lines into CRLF, which `findstr /x` needs
(pitfall 34). Measured in an ADB front-end with a stub phone that dropped after one package: without the
marker the other seven were "skip (not installed)" under an `[OK]` summary; with it, seven counted
failures.

---

## 77. Every `goto` and `call` scans the file, so a wait loop pays a scan per turn

**Symptom.** A short wait or poll loop in a large script takes far longer, and burns more CPU,
than its count suggests; the same loop in a small test file is instant.

**Cause** (measured 2026-10-12 on a 600 KB file). `goto` and `call` look for their label from the
jump onward and wrap at the end of the file, reading the lines on the way (pitfall 10). A backward
`goto` cost about 16 ms there, and a `call` from the top to a label at the end about 20 ms. A `goto`
loop is therefore a wait whose step is a scan of the whole file. Leaving a `for /l` early with
`goto` or `exit /b` does not stop it either: the remaining iterations run on silently, at 1-2 µs
each (300 000 of them took 0.3-0.5 s). The other quiet result is a count that never starts.
`for /l %%i in (1,1,0)` runs the body zero times, because the start is already past the end.
`set /a` reads an unset variable as 0, so `for /l %%i in (1,1,!_n!)` on an empty list does not
run and does not error. Measured 2026-10-30. That loop does not need a guard against running
backwards.

**Fix.** Put a routine that every prompt calls right after its caller, so the call scans a few
lines forward. Write a short bounded wait as one `for /l` in a called routine that leaves with
`exit /b`:

```bat
:_animWait
for /l %%i in (1,1,3000) do if not exist "!_AN!\%~1" exit /b 0
exit /b 1
```

An `if exist` on a file that is still there cost about 110 µs on the test PC, so 3000 looks are
about a third of a second there, and the silent tail after an early exit is a few milliseconds.

**A count is not a duration.** The cost of a look moves with the load. Measured on build 26100 in
a hidden console, 60,000 looks on a missing file took 7.6 to 8.7 s in one set of runs and 9.9 to
37.5 s in another at 56-100% CPU load. A wait of seconds, such as for a helper's ready file, needs
more:

- Bound it by the clock. Read hundredths since midnight from `!time!`'s digit positions after
  `set "TIME="`: an inherited `TIME` variable freezes `!time!` (pitfall 35), and two reads 0.3 s
  apart under `TIME=12:00:00,00` were the same. Put a 1 in front of each pair and take 100 off,
  because `set /a 08` is `Invalid number` (a leading 0 means octal); ` 8:09:07,08` then gives
  2934708. Only the `HH:MM:SS,cc` layout was tried. Keep a backstop for a clock that does not move.
- Leave through nested loops, each behind a flag. From the file appearing to cmd's exit, one flat
  `for /l (1,1,60000)` left with `exit /b 0` took 62-79 ms, because its remaining passes still
  run; two levels of 600 and 100, each behind `if not defined _h`, took 5-8 ms, in 6 of 6 pairs at
  about 17% load.
- Sleep with `ping -n 2 127.0.0.1 >nul`, about a second in an earlier measurement, with stdin
  closed too. `timeout /t 2 <nul` exits at once: `ERROR: Input redirection is not supported`.
- Have the helper write `failed` as well as `ready`, and look for both, so a failure ends the wait
  instead of the bound.

```bat
set "TIME="
set "_t=!time: =0!"
set /a "_cs=((1!_t:~0,2!-100)*3600+(1!_t:~3,2!-100)*60+(1!_t:~6,2!-100))*100+1!_t:~9,2!-100"
set "_h="
:: the counts are only a backstop; the deadline check (a fresh _cs per outer pass) is not shown
for /l %%o in (1,1,600) do if not defined _h for /l %%i in (1,1,100) do if not defined _h if exist "!_AN!\ready" set "_h=1"
```

A helper that writes its marker with `[IO.File]::WriteAllText` needs a cmdlet behind it:
Constrained Language Mode refuses the method (`Cannot invoke method. Method invocation is supported
only on core types in this language mode.`), and `Set-Content -LiteralPath` wrote the marker. Tried
only with `$ExecutionContext.SessionState.LanguageMode='ConstrainedLanguage'` set in the session,
not under an App Control or AppLocker policy:

```powershell
catch{try{[IO.File]::WriteAllText($p,'')}catch{try{Set-Content -LiteralPath $p -Value ''}catch{}}}
```

---

## 83. `set /p` from a file reads a line as it is, but a bare LF does not end it

**Symptom.** A value read with `set /p v=<file` holds two lines run together, or the token taken
from it is the second line's.

**Cause.** `set /p` reads the first line of its input with no expansion at all: `!`, `^` and `%`
arrive as they are. That makes it a safe way to take one line of untrusted text, where a `for /f`
variable copied with delayed expansion on is expanded a second time (pitfall 1). It ends the line
at CR LF and drops them, but it does not end it at a lone LF. Measured on build 26100: a file
holding `Pixel 8<LF>second<LF>` came back as `Pixel 8<LF>second`, while `Pixel 8<LF>` alone came
back as `Pixel 8`, and `Pix!USERNAME!el ^x<CR><LF>` came back unchanged. An empty file, or one
whose first line is blank, leaves the variable as it was, so clear it first. A CR inside the line
stays.

Windows programs write CR LF, so the answer of `adb.exe` itself (`adb pair`, `adb connect`) reads
cleanly. What a phone prints through `adb shell` has LF only.

**Fix.** Use `set /p` for one line that a Windows program wrote. Read a phone's output with
`for /f`, copy each line with delayed expansion off, check it in a routine that turns expansion
back on, and pass the result out through a file, which `set /p` then reads:

```bat
type nul >"!T!\ip.txt"
for /f "delims=" %%l in ('echo ::^& adb shell ip route ^<nul 2^>nul') do (
    setlocal DisableDelayedExpansion
    set "_line=%%l"
    call :check_line          :: expansion on, writes ip.txt when the line passes
    endlocal
)
set "ip=" & set /p ip=<"!T!\ip.txt"
```

`<nul set /p "=text"` as a prompt has one more habit: it drops leading spaces, so an indented
progress line cannot start that way. End the line before with `echo`, then print the dots.

The `echo ::^&` in front of the command is pitfall 84's guard; run the loop from a called routine
as well.

---

## 84. A first `for /f` line of about 8,200 characters prints the environment and leaves the loop's `setlocal` open

**Symptom.** A screen that reads a phone's output or a file line by line suddenly prints every
environment variable, the user's own included. From then on it behaves as if delayed expansion were
off: `!var!` shows as text, a redirect to `"!T!\x.txt"` fails, and a wait loop that counts with
`!n!` never ends.

**Cause.** Measured on build 26100 with the usual safe-copy loop:

```bat
for /f "delims=" %%l in ('type f.txt') do (
    setlocal DisableDelayedExpansion
    set "_line=%%l"
    call :check_line
    endlocal
)
```

When the first line the loop reads is 8,200 characters or more, cmd prints the environment, as a
bare `set` would, and drops the rest of the loop: the body runs for no line at all. The `setlocal`
it had already run stays open, so the code after the loop runs with delayed expansion off. A first
line of 8,100 characters works. The same long line in second place, after a short one, is skipped
quietly, and the loop goes on with the next line.

Who writes the lines decides whether this is reachable: a phone answering `adb shell`, a file a user
edits, a network list. A loop reached by `goto` has no `exit /b` to close the stray `setlocal`, so
the damage lasts until the script ends.

**Fix.** Both parts:

- Put the loop in a called routine. `exit /b` closes every `setlocal` the routine left open.
- Give the command a harmless first line, so an overlong line is never the first one:
  `('echo ::^& adb shell ip route ^<nul 2^>nul')`. Make sure the marker cannot pass the routine's
  own checks: `::` holds no character an IP address, a name or a model allows.
- Let the body read the marker. `skip=` past it, say `skip=2` to drop the marker and a header line,
  makes the long line the body's first again, and the loop ends as before: measured inside a called
  routine, `skip=2` read 0 lines of the file and no `skip` read every short one. Have the routine's
  check turn the marker and the header away instead.

A file read with `in ("file")` cannot take the marker; read it through `('echo ::^& type "file"')`
instead, with the path from a variable the child expands itself (pitfall 53).

---

## 95. `choice` returns 255 at end of input, and `if errorlevel` reads it as the last answer

**Symptom.** A confirm shaped `[C] Cancel  [Y] Yes` runs the action when the script's input is a
closed or exhausted pipe. An ADB front-end's cache wipe did, on a rooted phone (2026-10-25).

**Cause.** Microsoft documents `choice` as returning 0 on Ctrl+C and 255 on an error, which end of
input is. `if errorlevel 2` is "2 or more", so 255 takes the branch of the highest answer. Every other
prompt of that script put Cancel on the higher index, where 255 lands on the safe side.

**Fix.** Guard the top first, `if errorlevel 3 goto cancel` before `if errorlevel 2 goto do`, or put
the destructive answer on index 1 with `if errorlevel 2 goto cancel` and `if not errorlevel 1 goto
cancel`. Review every `choice` whose highest key is the dangerous one: the `set /p` no-input guard
does not cover `choice`.

---

## 100. `forfiles` exits 1 for "no file matched" and for an error alike, and `/d` compares calendar dates

**Symptom.** A sweep that counted forfiles' exit code as a failure printed `[FAIL]` on an empty folder.
A "files older than 7 days" sweep removed a file dated exactly today minus seven at one minute past
midnight: the comparison is by date, not by 24-hour periods.

**Cause.** forfiles returns 1 both when nothing matches and when an argument is invalid; `/d -N` is a
date comparison. The default `/m` mask is `*` (`forfiles /?`).

**Fix.** Log the exit code and do not count it; count what `if exist` afterwards disproves (pitfall 55);
word the screen "N days old or older (by date)", or accept the day-based reading knowingly.

---

## 118. A batch file rewritten while it runs is read on from the old byte offset

**Symptom.** A script waits on a child (a session it starts, an installer, a copy of itself), its
file is rewritten meanwhile, and when the child ends the script goes wrong: `'o' is not recognized
as an internal or external command`, a piece of some line run as a command, or the child started a
second time. A script deleted meanwhile ends with `The batch file cannot be found.` and exit code 1.

**Cause.** cmd keeps only a byte offset into a running batch file and reads each next line from the
file when it needs it. Measured on build 26100: `parent.cmd` ran `echo A`, `cmd /d /c child.cmd`,
`echo B`, `echo C` and `exit /b 0`, and the child replaced it with `copy /y` from a new version with
a pad line on top and `NEW-` markers:

| New version | The parent, after the child |
|---|---|
| a 34-byte pad | printed `NEW-A`, started the child again, then `NEW-B` and `NEW-C` |
| a 40-byte pad | `'o' is not recognized...`, then `NEW-A` and the child again |
| no pad, the same length, `B` and `C` changed to `Q` and `R` | printed `Q` and `R` |

cmd reads a `( )` block, and one line with its `&` chain, whole before it runs it. With the child,
`echo B`, `echo C` and `exit /b 0` in one block, pads of 1, 34, 40, 78 and 119 bytes, a same-length
version and an appended tail all gave `B`, `C` and exit 0; with the `exit /b` after the block's `)`,
the parent read stale lines again. No block survives a deleted file: the next line read, `goto :eof`
or `exit /b` printed `The batch file cannot be found.`, and a block ending in `exit /b 7` exited 1.

**Fix.** Never rewrite, patch or merge into a batch file that is running; work on a copy. Put the
launch of a child the script waits on and everything after it, `exit /b` included, in one block, or
on the launching line, and keep that `exit /b` the last command there (pitfall 124); a Ctrl+C then
gets its question only after the block (pitfall 125). A routine that
launches the child needs its own lines after the child in a
block as well, and the caller's exit on the `call` line: `call :run & if defined RC exit /b !RC!`.
With a plain `:run`, that line read stale lines and exited with the new file's value.

```bat
:: before - echo B and exit /b are read from the file after the child ends
cmd /d /c child.cmd
echo B
exit /b 0

:: after - the block is read whole before the child starts
(
    cmd /d /c child.cmd
    echo B
    exit /b 0
)
```

---

## 119. Keys typed ahead stay queued for `set /p`, while `choice`, `pause` and `timeout /t 0 /nobreak` drop them

**Symptom.** A question is answered before it is shown: a key pressed while the step before was
still working becomes the answer to the next `set /p`. Keys typed ahead at a `choice` vanish
instead, and the prompt waits.

**Cause.** The console input buffer outlives each program, so keys queued while one program runs
wait for the next one that reads, and each reader treats them its own way. Measured on build 26100
in a windowless console, with the keys written into its input buffer (`WriteConsoleInput`), not
typed:

| Reader | Keys queued before it started |
|---|---|
| `set /p` | taken as if typed at its prompt: `y` Enter `n` Enter answered two prompts in turn, shown as `Q1? y` and `Q2? n`. A queued Esc cleared only the line before it: Esc `ab` Enter gave `ab`, `ab` Esc `cd` Enter gave `cd` |
| `choice` | dropped, with and without `/t`; it waited for a new key or its timeout. Of two keys that came while it waited, it took the first and dropped the second |
| `pause` | dropped; it waited for a new key |
| `timeout /t 0 /nobreak` | dropped; it returned 0 at once |
| `chcp`, `mode con`, `cls`, `title`, `cmd /d /c rem`, `reg query`, `whoami`, `forfiles`, `fltmc`, `powershell -NoProfile -NonInteractive -Command exit` | left, all six key records |

`timeout` also refuses redirected input: with stdin from `nul` or a pipe it printed
`ERROR: Input redirection is not supported, exiting the process immediately.` and set errorlevel 1
(pitfall 61). In a windowless console it ran.

**Fix.** Drop type-ahead on purpose where an early key would do harm: before the first menu and
before a risky question, not before every prompt (twelve calls took 1.48 s in one run). One line
drops the keys and also tells a console from input redirected from `nul` or a pipe:

```bat
timeout /t 0 /nobreak >nul 2>&1 || goto :no_console
```

A child that reads the keyboard is pitfall 93; a variable left over from the last `set /p` is
pitfall 4.

---

## 120. A batch that relaunches itself runs the lines above its relaunch gate twice

**Symptom.** A script that restarts itself in a fresh `cmd` in the same console asks its first
question twice, and an answer typed ahead for a later question is used up there. Or it relaunches
without end, or runs nothing when started by its quoted name from another folder.

**Cause.** The first `cmd` runs everything above the gate and relaunches; the second runs it all
again. Measured on build 26100 in a windowless console, with `set /a CNT+=1` and a question above
the gate:

```bat
set /p "ANS=Continue? (Y/N): "
if not defined RL_MARK (
    set "RL_MARK=1"
    cmd /d /s /c ""%~f0" %*"
    exit /b
)
set "RL_MARK="
```

- The question was asked twice. With three answers written into the console's input before the
  start, the first cmd's top took the first, the second cmd's top the second, and the body's
  question the third (pitfall 119). The second cmd inherits the first one's environment as it
  stands: `CNT` was 1 in the first and 2 in the second.
- With the marker cleared above the gate, by `set "RL_MARK="` or by
  `for /f "delims==" %%v in ('set RL_') do set "%%v="`, every cmd relaunched again, until a cap in
  the probe stopped it.
- `%~f0` is built from the name the script was started by. Started as `"relA.cmd"`, quoted, from
  another folder through PATH, it named `relA.cmd` in the current folder: the relaunch printed
  `is not recognized as an internal or external command`, and nothing below the gate ran.
  Unquoted, it was right. Started as `"relA"`, quoted and without the extension, it named a file
  `relA` that does not exist; the relaunch still worked from the script's own folder and failed
  through PATH.

**Fix.** Keep the top free of questions, output and changes, and set what it reads rather than
trust it to be unset. Set the marker only in the relaunch and clear it only at the gate. Test
`if exist "%~f0"` first, and when it fails, run in place and say why:

```bat
if not exist "%~f0" (echo script path not found, running in place & goto :body)
if not defined RL_MARK (
    set "RL_MARK=1"
    cmd /d /s /c ""%~f0" %*"
    exit /b
)
set "RL_MARK="
:body
set /p "ANS=Continue? (Y/N): "
```

Measured: the quoted start through PATH and the quoted start without the extension printed the
message and ran the body once. The relaunch and its `exit /b` share one block because the first cmd
reads its file again when the second ends (pitfall 118). An elevation check around a relaunch is
pitfall 104.

---

## 121. `start` with a program that cannot be found waits on a message box

**Symptom.** On a PC without an optional helper's program, a batch that starts the helper with
`start "" /b` and waits for its ready file sits out its whole bound, or never moves on. In an
unattended run, or on a desktop nobody watches, nothing says why.

**Cause.** `start` does not fail on a program it cannot find: Windows shows a modal "cannot find"
message box. Measured earlier on build 26100, on a separate hidden desktop:
`start "" /b nosuchprog -Command "exit 0" <nul >nul 2>&1` had not returned after 60 s (2 of 2
runs), and a second probe found the box, a `#32770` dialog titled with the program's name with an
OK button, and `start` still waiting after 5 s. Only `start "" /b` was tried, not `start /min` or
`start /min /wait`.

**Fix.** Look an optional tool up before each `start`, and leave the feature off when it is
missing:

```bat
:: before - when powershell.exe cannot be found, start waits on a message box
start "" /b powershell -NoProfile -NonInteractive -Command "..."

:: after
for %%x in (powershell.exe) do if "%%~$PATH:x"=="" goto :no_helper
start "" /b powershell -NoProfile -NonInteractive -Command "..."
```

The lookup cost 0.4 to 1.1 ms in a fresh cmd (paired medians of 30 runs). It searches PATH only,
which is narrower than cmd's own search: it skips the current folder (pitfall 47), it came back
empty for a program in a quoted PATH entry that cmd still ran, and it does not read App Paths
(`start` with a program found only there was not tried). So
it can turn a feature off on a PC where the tool would have run, but it never starts a missing one.
Never let a test start a program that does not exist: on a test desktop nobody closes the box. A
hidden child that asks a question is pitfall 45.

---

## 124. `exit /b N` with a command after it in the same block or line makes `cmd /c` exit 0, while a `call`er still reads N

**Symptom.** A tool reports a failure with `exit /b 3`, and a batch that `call`s it reads 3, but a
program that starts it and reads its exit code gets 0: a test runner using `cmd /c`, anything that
starts the `.cmd` itself, PowerShell's `$LASTEXITCODE` after `& .\tool.cmd`. Tried by hand with
`call tool.cmd` and `echo %errorlevel%` the script is right, so the 0 shows only where the code is
acted on.

**Cause.** `exit /b N` sets `errorlevel` to N, and `errorlevel` is what a `call`ing batch reads. A
cmd started for the file hands back something else: what the last statement it ran returned, a
statement being one line with its whole `&` chain, or one whole `( )` block. `exit /b N` returns N
when it is the last command of its statement. When more commands follow it in that statement, cmd
drops them and the statement returns 0. The same holds without `exit /b N`: `echo`, `pause`,
`goto :eof` and a bare `exit /b` return 0 and leave `errorlevel` alone, so a script that ends on
one of them after a failure exits 0 with `errorlevel` still set. Only the statement that ends the
file's run counts. Inside a routine reached with `call :label` the same lines do no harm:
`exit /b N` there returns to the `call`, and the `call` returns `errorlevel`.

Measured on cmd 10.0.26100, `.cmd` and `.bat` alike. The process column is `cmd /d /c "file"`,
`cmd /d /s /c ""file""`, the file started directly and Windows PowerShell 5.1's `& file`, which
all agreed; the caller column is a batch's `call "file"` and `cmd /d /c call "file"`:

| The file ends its run with | process | caller |
|---|---|---|
| `exit /b 7` on a line of its own | 7 | 7 |
| `exit /b 7` as the last command of a block, of `echo a & exit /b 7`, of `if x exit /b 7` | 7 | 7 |
| a block with `echo`, `rem` or a second `exit /b 7` on a line after `exit /b 7` | 0 | 7 |
| `exit /b 7 & echo x`, `( exit /b 7 ) & echo x`, `( exit /b 7 ) \|\| echo x` | 0 | 7 |
| an `if` block ending in `exit /b 7`, inside a `for` body or a block that goes on | 0 | 7 |
| a program that exits 7, then `echo Done`, `pause` or `goto :eof` | 0 | 7 |
| `call :sub` returning 7, then a bare `exit /b` or `goto :eof` | 0 | 7 |
| `call :sub` returning 7 as the last line, or followed by `exit /b %errorlevel%` | 7 | 7 |

A blank line after `exit /b` in a block does not count, nor do lines after the block's `)`, and
`exit /b 7 && echo x` gave 7.

**Detection.** Review rule: an `exit /b` with a code that ends the script, not one that returns
from a `call :label`, and is not the last command of its statement (a command on a later line of
the same block or of a block around it, after `&` or `||` on its line, or after the `)` on the
block's last line); and a script whose last statement after a failure is `echo`, `pause`,
`goto :eof` or a bare `exit /b`. The analyzer does not flag it. A run shows it: start a failing
path both ways, `cmd /d /c "tool.cmd bad"` and `call tool.cmd bad`, and compare `%errorlevel%`
after each.

**Fix.** Let `exit /b N` be the last command cmd runs in its statement, or leave the block first:

```bat
:: before - cmd /c exits 0: the for body goes on after the inner block
for %%f in (*.cfg) do (
    if not exist "%%f.bak" (
        echo [FAIL] no backup for %%f
        exit /b 2
    )
    copy "%%f" "%%f.new" >nul
)

:: after - leave the block, and exit on a line of its own
for %%f in (*.cfg) do (
    if not exist "%%f.bak" (
        echo [FAIL] no backup for %%f
        goto :fail
    )
    copy "%%f" "%%f.new" >nul
)
exit /b 0

:fail
exit /b 2
```

End every path of the script itself the same way, with `exit /b %errorlevel%` or a code kept in a
variable on a line of its own, not with `goto :eof`, a bare `exit /b` or a closing `echo`. A starter
that cannot change the script reads the caller's value with `cmd /d /c call "file"`, or through a
two-line batch: `call "file"`, then `exit /b %errorlevel%` (both gave 7 in every row above).

---

## 125. After Ctrl+C, cmd finishes the block or line it is in before it asks to terminate the batch job

**Symptom.** The user presses Ctrl+C to stop a long copy, download or `adb` call. The program
ends, and the script carries on: the commands after it in the same `( )` block or `&` chain run, a
second program among them, and only then does *Terminate batch job (Y/N)?* appear. A cleanup or a
delete placed after the copy has happened before the user can answer.

**Cause.** Ctrl+C ends the running program and leaves cmd a note. cmd acts on the note only when
it goes to read its next statement from the file, or to start the next turn of a `for` loop. A
block, or a line with its `&` chain, is one statement that cmd reads whole before it runs it
(pitfall 118), so the rest of it runs first. Measured on cmd 10.0.26100 in a pseudoconsole, with
the key sent as byte 3 while `ping -n 6 127.0.0.1 >nul` ran:

| After the stopped program comes | What ran before the question |
|---|---|
| a new line of the file, at top level or inside a `call :sub` | nothing: the question came at once |
| nothing, it was the file's last line | nothing: the question still came |
| two `echo` lines in the same block | both |
| `& echo x` on the same line | the `echo` |
| a second program and an `echo` in the same block | both: the second program ran its full two seconds |
| the rest of a `for` body, with two more turns to go | the rest of that turn: the question came before the next turn |
| `echo` and `exit /b 5` in the same block | both: the question came after them, and after N the exit code was 5 |

Answering N went on with the next statement, and Y ended cmd with exit code 255. A `for /l` loop
behaved like the list form, and a Ctrl+C raised with `GenerateConsoleCtrlEvent` gave the same for a
running program. The stopped `ping` left
`errorlevel` -1073741510, which `if errorlevel 1` does not see (pitfall 50).

A prompt behaves differently. The key at a `set /p` ended the read and left the variable as it
was (pitfall 4), and the question came at the prompt in 17 of 19 runs. In the other two, with one
or two lines left in the file, those lines ran and the script ended without a question.

**Detection.** Review rule: a destructive or irreversible command after a program the user may
stop, in the same block or `&` chain or later in the same `for` turn, with no test of that
program's exit code between the two; and a `set /p` whose next lines act on its variable with no
default set right before the prompt. The analyzer does not flag either.

**Fix.** Test the program's exit code before the next step and leave the block when it is not 0,
with delayed expansion on (pitfall 7). The question then comes at the first line cmd reads after
the `goto`, and the step is not run:

```bat
:: before - Ctrl+C during the download ends curl, and the old copy is deleted anyway
(
    curl.exe -sSL -o "%NEW%" "%URL%"
    del "%OLD%"
)

:: after - a stopped or failed download leaves the block before the delete
(
    curl.exe -sSL -o "%NEW%" "%URL%"
    if not !errorlevel!==0 goto :stopped
    del "%OLD%"
)
```

Measured with `ping` and with `curl.exe` as the program: each left -1073741510 when stopped, the
guarded line did not run, the question came, and N went on at `:stopped`. Unguarded, the line
after curl ran before the question, and with nothing pressed the block ran to its end. A program that handles Ctrl+C
itself picks its own exit code, so check what the one in use returns. Pitfall 118's block, the
child and everything after it, holds the question back in the same way: keep the block and test
the code inside it. Before a `set /p`, set the variable to a safe default.

---
