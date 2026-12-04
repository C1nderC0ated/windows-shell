# How cmd reads a line

Expansion, quoting and carets, parentheses and blocks, redirects and pipes, rem and echo, and how call, for and if parse what they are given. Part of the `batch-pitfalls` catalog; the numbers are the catalog's own.

## Contents

1. [Delayed expansion eats `!`](#1-delayed-expansion-eats-)
2. [Redirect glued to a value (` 1>>`)](#2-redirect-glued-to-a-value--1)
3. [Explicit `<nul` overrides a pipe](#3-explicit-nul-overrides-a-pipe)
5. [A lone quote in input kills the script](#5-a-lone-quote-in-input-kills-the-script)
6. [Bare parens inside ( ) blocks: crash and truncation](#6-bare-parens-inside---blocks-crash-and-truncation)
13. [Unguarded expansion ops on an empty variable](#13-unguarded-expansion-ops-on-an-empty-variable)
23. [A caret followed by trailing whitespace is not a line continuation](#23-a-caret-followed-by-trailing-whitespace-is-not-a-line-continuation)
27. [Batch that writes batch — and `echo`'s other forms](#27-batch-that-writes-batch--and-echos-other-forms)
30. [One level of quoting is stripped before a re-parsing child sees it](#30-one-level-of-quoting-is-stripped-before-a-re-parsing-child-sees-it)
31. [`&` and `|` bind to a single-line `IF`](#31--and--bind-to-a-single-line-if)
32. [Caret-escaped operators outside a `for /f` clause become literal arguments](#32-caret-escaped-operators-outside-a-for-f-clause-become-literal-arguments)
33. [`::` comments inside a ( ) block](#33--comments-inside-a---block)
35. [A variable named like a dynamic one shadows it](#35-a-variable-named-like-a-dynamic-one-shadows-it)
36. [A piped validator never sees the value it is validating](#36-a-piped-validator-never-sees-the-value-it-is-validating)
38. [Variable names are case-insensitive: two names differing only by case are one variable](#38-variable-names-are-case-insensitive-two-names-differing-only-by-case-are-one-variable)
44. [`2>nul` cannot suppress a failed redirection](#44-2nul-cannot-suppress-a-failed-redirection)
48. [A `for /f "delims=<allowed>"` validator passes anything after a `;`](#48-a-for-f-delimsallowed-validator-passes-anything-after-a-)
51. [`""` inside a helper's command string is not an escaped quote](#51--inside-a-helpers-command-string-is-not-an-escaped-quote)
53. [`call` parses its arguments a second time](#53-call-parses-its-arguments-a-second-time)
54. [An inline `rem` comments out the rest of the line — `&`, `|` and a block's `)` included](#54-an-inline-rem-comments-out-the-rest-of-the-line----and-a-blocks--included)
79. [A `for /f` names its tokens with consecutive letters, so a skipped letter is no variable](#79-a-for-f-names-its-tokens-with-consecutive-letters-so-a-skipped-letter-is-no-variable)
86. [An argument quoted inside, `/x:"a&b"`, breaks `set "v=%~1"`](#86-an-argument-quoted-inside-xab-breaks-set-v1)
92. [A quote inside a substitution breaks an `if`, and the batch ends](#92-a-quote-inside-a-substitution-breaks-an-if-and-the-batch-ends)
94. [`%date%` inside a block ends it when the value holds a parenthesis](#94-date-inside-a-block-ends-it-when-the-value-holds-a-parenthesis)
96. [cmd expands percent signs on comment lines, and a percent-tilde ends the batch](#96-cmd-expands-percent-signs-on-comment-lines-and-a-percent-tilde-ends-the-batch)
97. [`forfiles /p` fails on a path that ends in a backslash](#97-forfiles-p-fails-on-a-path-that-ends-in-a-backslash)
98. [`echo` text ends at an operator, so the space before `||` is printed](#98-echo-text-ends-at-an-operator-so-the-space-before--is-printed)

---

## 1. Delayed expansion eats `!`

**Symptom.** Text with an exclamation mark prints wrong: `[!] ADB not found!` shows
as a bare `[`, and a diagnostic like `mState != IDLE` prints as `mState = IDLE`
— which silently *inverts* the meaning of the check you're showing the user.

**Cause.** Under `setlocal enabledelayedexpansion`, `!` is the delayed-expansion
sigil. cmd tries to expand `!whatever!` and consumes the `!` characters (and
whatever it thinks is between them). This happens in `echo`, in `set`, anywhere
the line is parsed with delayed expansion active.

**Detection.** `delayed-bang` (WARN) flags a literal `!` in echoed text when the
file enables delayed expansion anywhere. Real references are ignored, including
pseudo-arrays and substring/substitution forms (`!_nm[%%I]!`, `!_sst[%sel%]!`,
`!_p4:~0,58!`, `!_hx:~-8!`), as are already-escaped `^!`/`^^!`. Note quotes do
NOT protect `!` — delayed expansion fires inside quoted text too.

**Fix.** Escape a literal `!` as `^^!` inside a delayed-expansion block (the
double caret survives both the normal and the delayed parse pass); outside such
blocks a single `!` is fine. Inside double quotes the normal pass leaves carets
alone, so there it is a single `^!` — `echo "done^^!"` prints `"done^"`.

```bat
:: before  (prints "mState = IDLE" - meaning flipped!)
echo    mState != IDLE  means the device is awake

:: after
echo    mState ^^!= IDLE  means the device is awake
```

**The same rule bites when you *capture* a value, and there it corrupts data rather than
display.** A `for /f` that reads a value into a variable eats any `!` the value contains —
and if that value is on its way into a generated backup, the shortened text is what gets
written, and what a later restore puts back over the real setting. Escaping is no help
here: the text comes from outside the script, so there is nothing to pre-escape.

```bat
:: device holds  Hi!There!

:: before - _val ends up as "Hi", and the backup records that
setlocal enabledelayedexpansion
for /f "delims=" %%v in ('adb shell settings get global key') do set "_val=%%v"

:: after - read with delayed expansion OFF, switch it on for the manipulation
setlocal DisableDelayedExpansion
for /f "delims=" %%v in ('adb shell settings get global key') do set "_val=%%v"
setlocal EnableDelayedExpansion
:: ...use !_val! here; endlocal twice, or let exit /b pop both scopes
```

Worth knowing how rare it is before you spend effort on it: a scan of all three Android
settings namespaces on a real device (1297 keys) found **zero** values containing `!`. The
bug is real and the fix is cheap, but it is a correctness backstop, not a live fire.

**A second hop re-opens it.** Capturing the value safely once is not the end of it. *Any*
`set "X=%%v"` that runs with delayed expansion on re-expands a `!` the FOR variable carries,
because the FOR variable is substituted before the delayed pass. The usual culprits are small
tidy-up copies of a value you already hold: dropping a trailing CR with
`for /f "delims=" %%v in ("!X!") do set "X=%%v"`, or keeping only its first token. Measured in
an ADB tool: a package name `com.odd!USERNAME!x`, captured correctly, came out of such a CR-strip
as the PC user's name. Do the copy with delayed expansion off as well. Inside a loop body that works
per iteration, while the `for` line itself, parsed with it still on, can use `!LIST!`:

```bat
for /f "usebackq tokens=1,* delims=:" %%a in ("!LIST!") do (
    setlocal DisableDelayedExpansion
    set "_v="
    for /f "delims=" %%v in ("%%b") do set "_v=%%v"
    call :check_v
    endlocal
)
```

The inner `for /f` drops the CR and keeps the `!`; `:check_v` turns delayed expansion back on
and reads `!_v!`, which is never parsed again.

Three more copies of this kind, all measured. The base-name copy
`for %%I in ("!v!") do set "v=%%~nxI"` turned a typed `Wow!.exe` into `Wow.exe`. A name read
from disk does the same with nothing typed: `for %%F in ("%dir%\*.preset") do set "n=%%~nxF"`
stored the file `Hi!There.preset` as `HiThere.preset` (`!` is legal in a file name). And an
argument is a capture too: `set "a=%~1"` turned `/x:a!b!c` into `/x:ac`. With delayed expansion
off for the copy, all three kept every `!`. Read the arguments before
`setlocal EnableDelayedExpansion` (the loop is under pitfall 5).

**Getting it back out.** The value captured with delayed expansion off still has to reach the
caller, whose scope has it on. `endlocal & set "v=%v%"` does not: the `set` runs after `endlocal`,
in the caller's scope, and its delayed pass eats the `!` and the `^`. Measured: `a!b!c ^x 50%OS%`
came back as `ac x 50%OS%`. Two ways that keep it whole, both measured:

```bat
:: 1. through a file: write it from a FOR variable with delayed expansion off, read it with set /p
setlocal DisableDelayedExpansion
for /f "delims=" %%a in ("%v%") do >"%TEMP%\hb.txt" echo(%%a
endlocal
set "v=" & set /p "v=" <"%TEMP%\hb.txt"
:: 2. print it where it is: turn delayed expansion off inside the loop body, then echo the FOR variable
for /f "delims=" %%b in ('type list.txt') do (setlocal DisableDelayedExpansion & echo   %%b& endlocal)
```

`set /p` takes the line as it is, `!`, `^` and `%OS%` included; the same `echo %%b` without the
toggle printed `keep!this!text ^and` as `keeptext and`. A restore or preset picker can use the file
both ways: the names are listed from it and the picked line is read back with `set /p`, so the
number picks the line that was shown.

**Quotes do not shield a caret from the delayed pass either.** The normal pass leaves a quoted `^`
alone (the trust-list rule), but the delayed pass runs on every *command* that holds a `!` once
delayed expansion is on, and there every `^` is an escape, quoted or not. Measured on build 26100:

```bat
setlocal EnableDelayedExpansion
:: prints "ab" X - the quoted caret is gone
echo "a^b" !x!
:: findstr receives "" : FINDSTR: No search strings, exit 2
findstr /n "^" "!F!"
:: fine: no ! on the command, so no delayed pass
findstr /n "^" "%F%"
:: fine: a ! in a redirect target does not count (redirections are split off first)
echo "a^b" >"!F!.out"
:: fine: the ! is on the other side of the pipe (each side is a command of its own)
echo !x!| findstr "^x"
```

The unit is the command: a command without a `!` skips the pass, a redirect target's `!` does not
count, each side of a pipe is a command of its own (both sides are expanded, and the caret
survives on the side without the `!`), and `setlocal DisableDelayedExpansion` inside a block turns
the pass off for the lines after it. `^^` comes out as `^` only on a command that has the pass; on
one that does not, it stays `^^`, so doubling is right only when the `!` is certain to be there.
The safer fix is to keep the `!var!` off that command - expand it into a plain variable on its own
line, use `%var%`, or pick a pattern without a caret (`findstr /n /r "." file` numbers the non-empty
lines). A `for /f` options string is the exception: it is parsed in the normal pass only, so
`"delims=^!#^_ "` lists `^`, `!`, `#` and `_` as delimiters, carets included (measured: a value of
`^` alone yields no token). The IN set and the DO clause do get the pass -
`for %%c in ("a^b" !x!) do ...` iterates over `"ab"`. The first version of this entry claimed the
opposite about the options string, from the plain-command measurement alone, and a working line in
a tweaker was reported as a bug on that basis; a sibling shape is a new claim and gets its own probe.

Found in an ADB tool by a driver that asserted the routine's stderr was empty: the error-excerpt line
`findstr /n "^" "!TOOL_TMP!\qr_err.txt"` had read correctly for two sessions and failed on the one
path that ran it. The first probes changed the file argument and the `!var!` together, and three
matrices "proved" an absolute-path quirk; the same line with `%~dp0` worked, and that difference
was the finding. One variable per probe, and when a result says a widely used idiom is broken,
suspect the probe first.

**Filling an array from file names.** `for /f ... do set "a[!n!]=%%F"` loses a `!` and every `^` in
the names: the line holds a `!`, so the whole line, `%%F`'s text included, goes through delayed
expansion. Write the names to a file with delayed expansion off, then read them back with `set /p`,
which takes each line as it is:

```bat
setlocal DisableDelayedExpansion
>"%_list%" (for /f "delims=" %%F in ('dir /b "%%DIR%%\*.bat" 2^>nul') do echo(%%F)
endlocal
for /f %%n in ('find /c /v "" ^< "%%_list%%"') do set "n=%%n"
<"!_list!" (for /l %%I in (1,1,!n!) do set "a[%%I]=" & set /p "a[%%I]=")
```

`!a[%%I]!` then expands to the name whole: an expanded value is not scanned again. Measured on
a tweaker's four restore pickers (2026-10-22): `a!b^c`, `x&y %OS%` and Cyrillic names came back
intact and each named its file; the `%%F` form turned `a!b^c` into `abc`, which named no file.

**Text from a device or a tool.** The same copy turns a `!NAME!` in a phone's answer into this PC's
variable: an ADB tool's load line showed the PC's name as the CPU load (2026-10-25). Read it with
delayed expansion off: a `setlocal DisableDelayedExpansion` before the loop, or in the outer loop's
body before a nested `for /f ... in ("%%i")`. One inside the nested loop's own body comes too late,
as that inner set was expanded while delayed expansion was on (measured). Then show it from the FOR
variable with it still off, or from the variable with it on, which does not scan an expanded value
again. A value the routine must hand back goes out as a constant chosen inside, never as the text.

**Detection.** `delayed-caret` (WARN) flags a quoted `^` on a command that holds a `!`, skipping
`^^`, `^!`, a caret inside a `!var:^=x!` substitution and a `for /f` options string, with
`setlocal DisableDelayedExpansion` regions tracked per routine (a label or `exit /b` starts over in
the file's state). Calibrated on the two production scripts, both clean.

---

## 2. Redirect glued to a value (` 1>>`)

**Symptom.** A settings backup or log silently drops exactly the single-digit
values — every `0`/`1` toggle gets written with no value, so a restore reads
nothing back.

**Cause.** `echo %val%>>file` — when `%val%` expands to a single digit, cmd sees
` 1>>file` and parses the `1` as *stream handle 1* (stdout), not as text. The
digit is consumed by the redirect and never reaches the file.

**Detection.** `redirect-var-glue` (WARN) flags a `%var%` glued directly onto
`>>` / `>` in an echo. (A hardcoded ` 1>>` is left unflagged on purpose, because
it is indistinguishable from a legitimate handle redirect like `2>nul` — the fix
below, redirect-first, is the habit that makes both safe.)

**Fix.** Put the redirect *first*, so nothing can be glued onto it:

```bat
:: before  (drops single-digit values)
echo %_dirtyratio%>>"%backup%"

:: after  (redirect-first: value is always written)
>>"%backup%" echo %_dirtyratio%
```

---

## 3. Explicit `<nul` overrides a pipe

**Symptom.** A whole class of device/state probes returns nothing, so
downstream logic misfires: "could not detect refresh rate" aborts a setup that
was fine, a status field shows blank, or — worst — a safety guard that was
supposed to detect the foreground app reads empty and the guard becomes a no-op.

**Cause.** `adb shell ... | findstr "pattern" <nul`. The `<nul` was meant to feed
the *producer* (some tools block waiting on stdin), but it landed after
`findstr`. An explicit `<` redirect overrides the pipe, so `findstr` reads from
`nul`, sees end-of-file immediately, and matches nothing.

**Detection.** `pipe-nul-override` (WARN) flags `<nul` appearing after a pipe
into `findstr`/`find`/`more`/`sort`.

**Fix.** Attach `<nul` to the command that actually needs it, before the pipe —
or drop it if nothing on the line reads stdin:

```bat
:: before  (findstr reads nul, never matches)
adb shell dumpsys display | findstr "refresh" <nul

:: after
adb shell dumpsys display <nul | findstr "refresh"
```

---

## 5. A lone quote in input kills the script

**Symptom.** Typing a single `"` at any prompt closes the entire console window
— not a handled error, the whole script dies.

**Cause.** `if %CHOICE%==9 (...)` with `CHOICE` set to `"` expands to
`if "==9 (...)`, which is a syntax error that aborts the batch. Any unquoted
comparison against user input has this hole.

**Detection.** `quote-odd` (INFO) flags lines with an odd number of quotes.
The two standard quote-handling substitutions are recognised as well-formed
and not flagged: the *strip* idiom `set "_gd=%_gd:"=%"` (input sanitising —
the defense this pitfall calls for) and the *escape* idiom
`set "_sd=!_sd:"=\"!"` (see pitfall 17). There is no perfect static check for
"can user input reach this comparison," so the fix is a convention, not a
lint. `findstr /c:"="` contains the strip idiom (colon, quote, equals). The analyzer
removes that unit before it counts quotes, so the balanced line is reported `quote-odd`.
To see whether text contains an equals sign, use `for /f "delims=="` and compare the token
with the original line. That INFO was measured on a Doze parser, 2026-10-30.

**Fix.** Always quote *both sides* and use delayed expansion so the value is
inserted as data, not spliced into syntax:

```bat
:: before  (a lone " crashes the parse)
if %CHOICE%==9 goto :quit

:: after
if "!CHOICE!"=="9" goto :quit
```

**The same hole in an argument loop.** `if "%~1"=="" goto done` is how most scripts walk `%1`,
`%2`, ... Quoting both sides does not save it, and there is no `!var!` route: the argument is
pasted into the line before the line is parsed. `%~1` drops a quote only when the argument
starts with one, so an inner quote ends the string early. Measured through `cmd /d /s /c`:

| Argument | `if "%~1"==""` loop |
|---|---|
| `/preset:light`, `/preset:"light"`, `"/preset:my preset"` | runs |
| `/preset:"my preset"`, `/dns:"a,b"`, `/x:"a;b"`, `/x:"a=b"` | `... was unexpected at this time.`, exit 255 |
| `/x:"R&D"`, and the same with `<`, `>` or a pipe | `& was unexpected at this time.` (it names the operator), exit 255 |
| `a"b` | `The syntax of the command is incorrect.`, exit 255 |

A caller that quotes only the value gets 255 instead of the script's own usage-error code, and
`quote-odd` does not flag the line: its quotes are even. Test a copy, and take the quotes out
of the copy, with delayed expansion off (pitfall 1):

```bat
setlocal DisableDelayedExpansion
:argLoop
set "a=%~1"
if not defined a goto argDone
shift
set "a=%a:"=%"
if not defined a goto argDone
:: handle the option held in a
goto argLoop
:argDone
setlocal EnableDelayedExpansion
```

The space, comma, semicolon, `=` and lone-quote rows then loop once, with the quotes removed
(`/preset:my preset`, `ab`). The copy is still the argument pasted into a line, so a `&`, `|`,
`<` or `>` between two quote pairs still acts: `/x:"R&D"` left `a=/x:` and ran `D""`, and
`/x:"a>f.txt"` created `f.txt`. Read the copy quoted (`"%a%"`) or late (`!a!`). A caller that
quotes the whole option, `"/x:R&D"`, is safe, because `%~1` strips that pair. Do not hand
untrusted text to a batch file as an argument: it arrives as raw command-line text (Microsoft's
PowerShell quoting-rules page says the same).

---

## 6. Bare parens inside ( ) blocks: crash and truncation

**Symptom.** Two flavours of the same parse rule:

- *Crash:* the script aborts mid-routine with `X was unexpected at this time.`
  — often *after* a side effect already happened (e.g. the hosts file was
  modified, then the batch died before printing "done").
- *Silent truncation:* echoed output loses text from the first `)` onward, and
  the rest of the block runs *outside* it — in an `if` block, whatever the
  condition was. Measured with both a true and a false condition: the remaining
  lines *and* the `else` body ran, because a line that starts with `)` outside
  a block is ignored, so cmd skips the block's real `)` / `) else (` line.
  Nastier still, an output-grouping block `( ... ) > file` closes early
  *without its redirect*, so everything sprays to the console and the file is
  never written — it stays missing, or keeps the previous run's contents. A
  5000-line ADB tool shipped exactly this: its diagnostic-report block opened
  at one line, was meant to close 85 lines later into `) > "%REPORT%" < nul`,
  and a `(deci-degrees C)` in an echo 36 lines in detached the whole thing.

**Cause.** Inside *any* paren block — one-line `if () else ()`, a multi-line
`if (`, a `for ... do (` body, or a bare `(` output group — cmd treats a bare
`)` as the block terminator **even in the middle of echo text**. The opening
`(` is harmless (it only opens a block at a command position: line start,
after `&`/`|`/`(`, after `do`/`else`/`in`, or after an if-condition), which is
what makes a paired `(like this)` *look* legal. After the accidental close,
only `do`/`else`/`&`/`|`/`)`/redirects may follow; anything else is the crash.

The `(` and its accidental closing `)` need not be on the same line. A bare
`(` in one echo and a bare `)` in a *later* echo pair up just as destructively —
the report block above has this too:

```bat
    echo  (Each entry = something keeping a wakelock right now.
    echo   PARTIAL_WAKE_LOCK is the usual battery drain.)
```

The `)` at the end of the second line closes the block, truncating everything
after it — even though the two lines look like an ordinary parenthetical
spread across two echoes.

**Detection.** A character-level simulation of cmd's block parsing (quotes
protect, `^` escapes, command-position opens, cross-line depth):
`block-early-close` (ERROR) — an illegal token follows an in-block close, the
crash class; `block-paren-literal` (WARN) — a command inside a block emitted a
bare `(` (an `echo`, an unquoted `set x=(y)`, a `call :f (a)`, …) whose
matching `)` later closes the block, the truncation class (the `(` and `)` may
be on the same line or different lines — the pending `(` is carried across
lines until the block closes; a `)` sitting at a structural close position like
`) > file` on its own line is the intended close and is *not* flagged; blocks
opened by a quoted comparison like `if "a"=="b" (` are tracked too);
`paren-unbalanced` (ERROR) — net depth at end of file isn't zero.

**Fix.** Escape literal parens inside blocks as `^(` and `^)` — both of them,
consistently; escaping only the `)` works but reads as an accident waiting for
the next edit. Remember the *next* bare `)` becomes the new early-closer, so
fix the whole block in one pass, not one paren per crash.

```bat
:: before  (block closes early at the ) in "(reset)")
if exist "%hosts%.bak" ( echo restored ) else ( echo no backup (reset) )

:: after
if exist "%hosts%.bak" ( echo restored ) else ( echo no backup ^(reset^) )
```

```bat
:: before  (the ) after "C" closes the group - report file comes out empty)
(
    echo [Battery]
    for /f "delims=" %%i in ('adb shell dumpsys battery ^<nul') do echo  %%i (deci-degrees C)
    echo [more sections...]
) > "%REPORT%" < nul

:: after
    ... do echo  %%i ^(deci-degrees C^)
```

```bat
:: before  (cross-line pair: the ) on the second echo closes the block)
    echo  (Each entry = something keeping a wakelock right now.
    echo   PARTIAL_WAKE_LOCK is the usual battery drain.)

:: after
    echo  ^(Each entry = something keeping a wakelock right now.
    echo   PARTIAL_WAKE_LOCK is the usual battery drain.^)
```

It isn't only `echo`. The classic *set-in-block* gotcha is the same rule: an
unquoted value with parens leaves the block one `)` short. Quoting the whole
assignment is the idiomatic fix (it also protects `&`, `|`, `<`, `>`, and
spaces in the value), and is why a quoted `set "x=(y)"` inside a block is
perfectly safe while the unquoted form is not:

```bat
:: before  (the ) in "(x86)" closes the if-block, aborting on the next token)
if defined pf (
    set ProgFiles=C:\Program Files (x86)
)

:: after  (quote the assignment - parens are now inert)
if defined pf (
    set "ProgFiles=C:\Program Files (x86)"
)
```

**A `%VAR%` that holds a `)` does the same.** cmd expands `%VAR%` before it parses the block, so
the paren comes from the value, not from the line. `%ProgramFiles%` is `C:\Program Files (x86)`
under a 32-bit cmd, and a user name may hold `&` or `)`. Measured, with
`D=C:\Program Files (x86)\MyTool`:

```bat
if 1==1 (
    echo [%D%] after              :: stops: \MyTool] was unexpected at this time.
    echo "[%D%] after"            :: fine - the paren is inside quotes
)
```

Quotes cmd cannot see do not count. In `/TR "\"%D%\x.exe\" --a"` (pitfall 65) `\"` is the C
runtime's escape, not cmd's, so to cmd the quotes only toggle and the expanded path sits outside
them: a `)` stops the block as above, and an `&` in `C:\Users\A&B\Tool` cuts the argument and
runs `B\Tool\x.exe\" ...` as a command. Build such a value with delayed expansion, which cmd does
not parse again, and pass it quoted:

```bat
:: Q is a backslash and a quote
set "Q=\""
set "TR=!Q!!D!\x.exe!Q! --res 5000"
schtasks /Create /F /TN "Tool" /SC ONLOGON /RL HIGHEST /TR "!TR!"
```

Measured inside a block with `D=C:\Program Files (x86)\A&B\MyTool`: the argument arrives
whole.

---

## 13. Unguarded expansion ops on an empty variable

**Symptom.** The whole script aborts the moment a config/preset file contains a
line like `key=` (empty value) — or the value quietly comes out as garbage like
`~0,-1`. Every other line works; this one kills the run.

**Cause.** Start with what an undefined variable does in a **batch file**: a
plain `%_v%` expands to nothing. It is never printed literally — `%_v%` survives
as text only when typed at an interactive prompt or in a `cmd /c` command line,
which is where that myth comes from. The empty expansion crashes nothing by
itself; the line fails only if what is left no longer parses:

```bat
echo %BS%   text        :: prints "   text" - fine
if "%x%"=="1" goto a    :: becomes  if ""=="1" goto a  - fine; this is why the quotes matter
if %x%==1 goto a        :: becomes  if ==1 goto a  -> "goto was unexpected at this time.", script aborts
```

Substring and substitution expansions (`%_v:~0,-1%`, `%_v:x=y%`) do worse. On
an undefined variable cmd deletes only the `%_v:` part and keeps the rest as
literal text, and the leftover closing `%` pairs with the next `%` on the line,
deleting everything in between. Measured, with `_v` undefined:

```bat
echo [%_v:~0,-1%]                        :: [~0,-1]
set "_q=%_v:"=%"                         :: _q is  "=  - the quote-strip idiom just injected a quote
echo [%_v:~0,1%] then %OS% tail          :: [~0,1OS tail
if "%_v:~-1%"==" " set "_v=%_v:~0,-1%"   :: The syntax of the command is incorrect. - aborts
```

Delayed expansion changes *when* this bites, not *whether*. `!_v:...!` on an undefined
variable leaves the same literal text behind. It cannot abort anything — the line was
parsed before the expansion ran — so the leftover lands in the variable instead, and the
variable is now **defined**, which also defeats every later `if defined` check on it.
Measured, `_v` undefined, delayed expansion on:

```bat
set "_s=!_v: =!"                         :: _s is [ =]  - "strip the spaces" defined it
set "_s=!_v:~0,-1!"                      :: _s is [~0,-1]
set "_s=!_v:"=!"                         :: _s is ["=]  - the same injected quote
echo [!_v:~0,1!] then !OS! tail          :: [~0,1OS tail
```

**Detection.** Semantic — review rule. Grep for `:~` and `:=`-style expansions
and check each is guarded when the value can be empty — and check *where* the
guard sits (see Fix). For a plain `%var%`, look for unquoted comparisons.

**Fix.** Guard every substring/substitution expansion whose input can be
empty — on its **own line**, or with delayed expansion. `%...%` is expanded and
the whole line parsed before an `if defined` on that line runs, so a same-line
guard only helps when the garbage still parses: `if defined _v set "_v=%_v:~0,-1%"`
is fine (it becomes a harmless `set "_v=~0,-1"` that never runs), but the same
guard in front of the trim below still aborts.

```bat
:: before  (on "key=" this is a syntax error and the whole script aborts)
if "%_v:~-1%"==" " set "_v=%_v:~0,-1%"

:: after - the guard on its own line
if not defined _v goto :trim_done
if "%_v:~-1%"==" " set "_v=%_v:~0,-1%"
:trim_done

:: or, with delayed expansion on - still guarded, but the guard may share the line
if defined _v if "!_v:~-1!"==" " set "_v=!_v:~0,-1!"
```

For a plain `%var%` in a comparison, quote both sides (pitfall 5).

---

## 23. A caret followed by trailing whitespace is not a line continuation

**Symptom.** A long command split across lines with `^` silently stops splitting.
The first half runs alone; the second half runs as its own command — often
harmlessly, occasionally not.

**Cause.** `^` escapes the *next character*. At end-of-line that character is the
newline, which is what makes it a continuation. Add a single trailing space and
the caret escapes the **space** instead; the newline ends the command as usual.
The difference is invisible in every editor that does not render whitespace, and
it survives copy-paste, review, and diff.

**Detection.** Trivially lintable, and now checked: `analyze_batch.py` reports
`caret-trailing-ws`. Guarded by `tests/caret_ws_regression.cmd`.

**Fix.** Strip trailing whitespace. It is worth doing across the whole file as a
matter of hygiene, precisely because this is the one place where invisible
characters change behaviour — and while you are there, note that trailing spaces
*inside* quotes (`set "pad=x   "`) are load-bearing and end with `"`, so a plain
right-strip never touches them.

---

## 27. Batch that writes batch — and `echo`'s other forms

**Symptom.** The analyzer (or a reviewer) reports `goto-undefined` /
`call-undefined` on lines that are obviously working as intended:

```bat
>>"%_out%" echo call :do_cmd "settings put %_ns% %_key% '!_sv!'"
echo(Use goto :menu to go back
echo ok & rem see :Cleanup for the rest
@rem goto :legacy_path - kept for reference
```

The referenced labels exist in the **generated** file, or nowhere at all
because the text is a comment. A backup feature that writes a standalone
restore `.bat` puts `goto`/`call :label` text on `echo` lines; comments name
routines constantly. On a real ~8400-line ADB front-end the naive scan
produced 5 confident false ERRORs — worse than it sounds, because a
known-false ERROR makes the exit code permanently red and quietly costs you
the per-edit gate.

**Cause.** Matching `goto`/`call` against whole lines, and recognising only
one spelling of `echo`. Three forms turn text that looks like a jump into data
or comment:

| Form | Why it is missed |
|---|---|
| `echo(text` | The paren-delimiter twin of `echo.`; a regex expecting `echo` + space/dot skips it. The corpus uses it ~29 times (`echo(!var!\| findstr ...`) |
| `cmd & rem note` | An inline `rem` comments out the rest of the **line**, but `is_comment()` only sees line-leading comments |
| `@rem text` | A comment to cmd, invisible to `is_comment()` because of the `@` |

**Detection / fix (mechanical).** `strip_echoed()` blanks echo- and rem-emitted
text before the jump scan, and the two end in different places. An `echo` ends
at the first unquoted, unescaped `&`, `|` or `)`, so `echo hi & goto :next` and
`echo(text| findstr x || goto :next` still fire; `^&` stays literal and `2>&1`
shields nothing. A plain `rem` ends only at the end of the line — `&`, `|` and
`)` are part of the comment — so `echo x & rem note & goto :next` never jumps.
Measured: `echo first & rem note & echo X` prints `first` and nothing else.
Two shapes in rem's first word are not plain (pitfall 54): `rem x/? & echo b`
shows REM's help and runs `echo b`, and `rem x^` ending a line joins the next
line to the comment.
Both keywords count only where a command starts, so `call :lorem ipsum` holds
no rem. Guarded both ways by `tests/test_labels_echo_regression.py` — every
suppression case in the fixture sits beside a live control, and the pair was
verified to fail against the pre-fix analyzer (3 false positives, 0 missed).
What the end-of-line rule does inside blocks is pitfall 54.

**Three review rules stay yours, not the analyzer's:**

- **The generated file is real cmd — lint the OUTPUT too.** Everything in
  this catalog applies to it: its own labels, `:eof` discipline, honest
  counters, an `[OK]`/`[WARN]` summary, and pitfall 25's restore ordering.
  Generate a sample and run the analyzer on it as part of validation; if the
  generator feeds a data pipeline, gate its artifacts too.
- **Emitted parens still hit the OUTER parse.** An `echo` that runs inside a
  `( )` block is parsed by cmd before it prints, so a bare `)` in the emitted
  text ends the enclosing block (pitfall 6). The block simulator keeps
  flagging those on purpose — that is not a false positive.
- **A value you write into the file is code there — and echoed lines are still scanned by
  static-analysis test harnesses.** The generated file gets its own
  percent pass when it runs, so a `%` in captured data must be written `%%`. Measured
  with a stub standing in for adb: `Over%20the%20Horizon`, written as-is, was restored as
  `Over0the0Horizon`, because `%2` was read as the restore file's own (empty) second
  argument. `!` is live too if the generated file enables delayed expansion. A `"` is
  the one to refuse rather than escape: it ends the quoting on the emitted line, and an
  `&`, `|`, `<` or `>` after it becomes syntax that runs when the user restores — emit a
  comment naming the skipped value instead. Hand the value over in a variable, not
  as a `call` argument: the first line of the example above is that shape, and `call`
  parses its arguments a second time (pitfall 53). The analyzer reports that emitted shape
  as `call-reparse`. Finally, `analyze_batch.py` blanks `echo` text in `check_labels`, but a
  project's own static harness may not: one that strips `-Command "..."` payloads but still
  scans batch `>> "!bat!" echo ...` lines for `goto :label`, `call :label` or the variable
  names it watches reads a generator's echoed lines as code. Either generate the `.bat` from
  PowerShell (`Set-Content -LiteralPath`) or keep pure-cmd `.bat` generators flat (no internal
  `:label` jumps, and none of the harness's watched variable names, on `echo` lines). Give that
  `Set-Content` an explicit `-Encoding Ascii`, or `Oem` for letters outside ASCII that the OEM
  code page holds (`Ascii` turns them into `?`, pitfall 46). Without one, Windows PowerShell 5.1
  writes the ANSI code page and `pwsh` 7 writes UTF-8 without a BOM, while cmd reads a `.bat` in
  the console code page, by default the OEM one.

---

## 30. One level of quoting is stripped before a re-parsing child sees it

**Symptom.** A "clear this value" action reports success and clears nothing. In one ADB
front-end this silently broke four separate features at once, each printing its normal
done message.

**Cause.** cmd removes one level of quoting when it builds a child's argv. Programs that
*rejoin* their arguments and hand them to another parser - `adb shell`, `ssh`, `wsl`,
`docker exec`, `su -c` - then pass the value on **bare**. Empty quotes are the worst case:
they do not survive as an empty argument, they vanish, so the far side gets one argument
fewer.

```
adb shell setprop KEY ""
  -> cmd argv:     shell setprop KEY
  -> phone runs:   setprop KEY                 (one argument)
  -> phone prints: usage: setprop NAME VALUE   (stderr, swallowed by >nul)
```

A quoted value with no spaces survives by luck - `"*:S"` is one token either way - which is
exactly why this hides: some of the quoted lines do work.

**Detection.** For every `adb shell` / `ssh` / `wsl` line, ask what the **far** shell
receives, not what cmd sees. Quotes only matter when they are load-bearing: an empty
string, or a value containing spaces. Then test against a real target - set a scratch
value, run the clear, read it back. Nothing else settles it.

**Fix.** Quote for the *receiving* shell, or hand the whole remote command over as a single
double-quoted argument:

```bat
:: before - never clears anything
adb shell setprop debug.hwui.renderer "" <nul

:: after - '' survives the round trip and arrives as a real empty argument
adb shell setprop debug.hwui.renderer '' <nul

:: also correct - whole remote command is one argument, quoted inside for the far shell
adb shell "settings put secure sysui_qs_tiles '%VALUE%'" <nul
```

Measured on hardware: `""` left the property untouched, `''` cleared it.

---

## 31. `&` and `|` bind to a single-line `IF`

**Symptom.** None - and that is the point. This entry exists because the folklore says the
opposite, so people "fix" correct code and introduce a bug doing it.

**Cause.** In `if COND cmd1 & cmd2` the `& cmd2` belongs to the `if`'s command, not to the
line. The same holds for a pipe. Both measured:

```bat
if 1==2 echo A & echo B                          :: prints nothing
if "%lp%"=="2" type x | find /v "" > out.txt     :: false branch does NOT truncate out.txt
if cond set "x=1" & exit /b 0                    :: leaves whenever cond is true
```

That second form is the one that matters in practice: swapping a plain redirect for a
pipeline inside a one-line `if` is safe, because the false branch runs neither half.
`if cond set "x=1" & exit /b 0` leaves whenever cond is true, because `exit` belongs to the
`if`. Parenthesize when only the assignment should be conditional. Leave a correct one-liner
alone when the second command should share the condition, as in
`if "!sel!"=="9" set "_suload=" & goto StartupMgr`. The false branch runs neither command.
Measured again on build 26100, 2026-10-30. The folklore that the second command always runs
is still wrong.

**Detection.** Do not reason about this from memory in either direction - it is two lines
to measure, and the answer decides whether a file gets clobbered.

**Fix.** Nothing to fix. If you want the grouping obvious to the next reader, make it
explicit rather than restructuring the logic:

```bat
if "%lp%"=="1" ( adb shell pm list packages | find /v "" > "%LIST%" )
```

---

## 32. Caret-escaped operators outside a `for /f` clause become literal arguments

**Symptom.** A filtered command prints errors from the *far* machine instead of results:
`/system/bin/sh: findstr: inaccessible or not found`, `can't open nul`.

**Cause.** Inside `for /f ('...')` the pipe and redirects must be escaped - `^|`, `^<`,
`^>` - because the clause is parsed twice. Such lines get copy-pasted elsewhere, and out in
the open the caret does what it always does: makes the next character literal. The operator
stops being an operator and is handed to the child as ordinary text.

```bat
:: inside a for /f IN clause - carets REQUIRED
for /f "delims=" %%i in ('adb shell dumpsys power ^<nul 2^>nul ^| findstr /C:"WAKE"') do ...

:: the same line pasted at top level - now wrong
adb shell dumpsys power ^<nul 2^>nul ^| findstr /C:"WAKE"
   -> adb receives:  dumpsys power <nul 2>nul | findstr /C:WAKE
   -> the ANDROID shell runs that, and has neither findstr nor a nul device
```

The rule has one exception, and it breaks code in the opposite direction: **inside double
quotes a caret escapes nothing.** cmd already treats a quoted `|` as text, and the caret is
handed on literally. A `for /f` that runs `powershell -Command "a | b"` needs no caret, and
`"a ^| b"` gives PowerShell a stray `^` argument - measured: `A positional parameter cannot
be found that accepts argument`, and no output. Escape the operators cmd can see; leave the
ones inside quotes alone.

**Detection.** Grep for a caret-escaped operator on a line that is not a `for /f` IN
clause - `^\s*[a-z].*\^[|<>]`, excluding `for /f` lines. Every hit is either this bug or a
deliberate literal. Inside a `for /f` clause, check the other way round: a `^` between
double quotes is a bug.

**Fix.** Drop the carets so the operators are real again - or better, where the far side can
do the work, filter there:

```bat
adb shell "dumpsys power 2>/dev/null | grep -E 'PARTIAL_WAKE_LOCK'" <nul
```

---

## 33. `::` comments inside a ( ) block

**Symptom.** `The system cannot find the drive specified.` printed once or twice from a
block that otherwise behaves - or the whole script aborting with `) was unexpected at this
time.`

**Cause.** `::` is not a comment keyword - it is a label that can never be jumped to.
Inside a parenthesised block, the line after a label is always parsed as a command.
Measured:

| Inside the block | Result |
|---|---|
| one `::` line, then a command | harmless |
| two `::` lines in a row | the second runs as a command - `::` looks like a drive, so: `The system cannot find the drive specified.` |
| `::` directly before the closing `)` | the `)` is parsed as the command: `) was unexpected at this time.` and the script aborts |

**Detection.** Lintable, and now checked: `analyze_batch.py` reports `comment-in-block`
(WARN) for a `::` line while the block simulation says depth is non-zero. Guarded by
`tests/callfall_regression.cmd`. It flags every `::` in a block, the harmless single line
included: that one breaks as soon as someone adds a second comment line or deletes the
command below it, and `rem` has no such rule.

Reading block depth from the *parser simulation* rather than from indentation is the whole
trick, and it is not optional: plenty of correct `::` lines are indented under the
`if not X goto skip` idiom, which is not a block at all. A first attempt at this check used
indentation as the signal and returned a page of noise. On a real 8700-line script the
depth-based rule found ten genuine instances and zero false positives.

**Fix.** Use `rem` inside blocks - on a line of its own, and not in a block that is piped
(pitfall 54: a `rem` runs to the end of the line, `)` included, and a piped block is folded
onto one line) - or hoist the comment above the block, which usually reads better anyway
and is safe everywhere:

```bat
:: the explanation lives out here...
if not "%_fail%"=="0" (
    rem ...and rem is what goes in here
    echo   Failures listed below:
)
```

---

## 35. A variable named like a dynamic one shadows it

**Symptom.** `%CD%` stops being the current directory - for the rest of the run, and inside
every child process the script starts.

**Cause.** `CD`, `DATE`, `TIME`, `RANDOM`, `ERRORLEVEL` and friends are *dynamic*
pseudo-variables: cmd synthesises them only when no real environment variable of that name
exists. `set "CD=320"` creates a real one, and it wins from then on - and being a genuine
environment variable, it is inherited:

```bat
set "CD=320"
echo %CD%                :: 320
cmd /c echo %%CD%%       :: 320  - the child sees it too
```

A menu that reads a DPI into `CD`, or a diff screen that reads a choice into `cd`, does
exactly this. It is usually latent - nothing in the script reads `%CD%` as a path - which
is what makes it a trap for whoever edits it next, or for a generated script that runs in a
child process and does.

**Detection.** Grep the script's scratch-variable names against the dynamic list.

**Fix.** Rename. `CDPI`, `ckd` - anything not on that list.

---

## 36. A piped validator never sees the value it is validating

**Symptom.** A charset check that "allows nothing but digits and dots" accepts
`1.1.1.1&some-command` — *and runs the command*. The validator returns "valid" and the
injected text has already executed. Reachable from a typed prompt and from any file the
script parses.

**Cause.** cmd runs each side of a pipe in a **child process**, and it builds that child's
command line from the *already-expanded* text — which the child then parses again,
operators and all. Delayed expansion does not protect it: `!v!` is substituted before the
child line is built, so the `&` arrives as an operator.

```bat
set "v=1.1.1.1&some-command"
echo(!v!| findstr /r /x /c:"[0-9.]*" >nul   :: child runs: echo(1.1.1.1 & some-command
                                            :: findstr is handed a clean "1.1.1.1" -> valid
```

The value never reaches `findstr` at all. A comment claiming "no metacharacter can survive
this" is exactly the shape to distrust — the metacharacter is consumed one layer earlier.

**Detection.** Grep for a variable echoed into a pipe: `echo(!v!|`, `echo %v%|`. Any
*validation* built that way is suspect; piping a **literal** is fine.

**Fix.** Validate in-shell, with no child. `for /f "delims=<allowed>"` yields a token only
when the string contains a character that is *not* a delimiter, and the value stays quoted
inside the `( )` set, so it is data throughout. Give it an `eol=` that is one of the allowed
characters, or everything after a `;` walks straight through it — **pitfall 48**, which is
the hole this exact snippet used to have:

```bat
set "_bad="
for /f "eol=0 delims=0123456789." %%X in ("!v!") do set "_bad=1"
if defined _bad exit /b 1
if not defined v exit /b 1      :: an empty value produces no token either
```

When a real regex is unavoidable, write the value to a file first and point `findstr` at
the file — the redirect happens in this shell, where the value is inert.

**The caret is the sixth character to refuse.** A stray `^` (a dead key) passes a guard that
refuses `& | < >` and the quote, and it passes the piped check too: the child `cmd` drops a
trailing caret and reads `a^b` as `ab` before `findstr` sees the text. The variable still holds
the caret, and it bites at the next unquoted `%v%`, because a caret at the end of a line
continues the line. Measured on build 26100, with the value typed through `set /p`:

```bat
echo X=%v%                 :: X=0.5echo SECOND-LINE-RAN - the next line became arguments
call :show %v%             :: the line after it becomes the arguments of :show
if %v% LSS 80 goto low     :: v=320^ gives "80 was unexpected at this time.", exit 255
```

In the middle of a value, `1^2` passed a digit check and was used as `12`. Refuse it in the
guard helper, `if not "!%~1:^=_!"=="!%~1!" exit /b 1`, rather than strip it. The pipe-free
`for /f "eol=0 delims=0123456789."` check refuses a caret with no extra line.

**Retrofitting a script that already has dozens of these.** Converting every probe is the
clean end state, but the patterns differ — plain charsets convert in a line, numeric ranges
and decimals need their range logic rewritten too, and that is real regression risk spread
across screens nobody is going to re-test by hand. The cheaper move is to put a *pipe-free*
gate in front of the existing probe:

```bat
call :_safechk VAL || goto bad      :: rejects & | < > ^ and " using only quoted string compares
echo(!VAL!| findstr /r /x /c:"..." >nul || goto bad
```

Once the gate has run, the value provably cannot contain a metacharacter, so the pipe below
it is safe and the regex keeps working unchanged. On a 8700-line menu script this closed ten
prompts in ten one-line insertions, with the guard helper already written and proven at
seven other call sites.

The analyzer recognises this shape. `check_pipe_validate` resolves such helpers out of the
file (not by name): a routine that rejects each of `&`, `|`, `<`, `>` by quoted comparison —
`if not "!%~1:&=_!"=="!%~1!" exit /b 1` and so on — **and** strips and compares the double
quote. A probe on a variable such a helper has just cleared, within the same routine, is not
reported. A helper missing any one of the five does not count, and its probes stay flagged.
The analyzer does not require the caret line yet; add it anyway.

The quote is on that list because of the `%VAL%` form. Measured with `1.1.1.1"`:
`echo(%VAL%| findstr ...` turns everything after the quote into echo text, so findstr never
runs, `echo` succeeds, the `||` branch is skipped and the value is accepted. The `!VAL!` form
rejects the same value, because the pipe was split before the value was substituted.

Where you can, still prefer dropping the pipe: pure batch (`for /f "eol=<allowed char>
delims=<allowed>"` over a quoted value, with the `eol=`, see pitfall 48) re-parses nothing,
so there is no list of characters to get right. Gate the many, convert the few that matter
most — the ones whose value ends up on a command line.

---

## 38. Variable names are case-insensitive: two names differing only by case are one variable

**Symptom.** A screen renders nothing until a key is pressed. A path variable is empty at
the point of use even though the line that sets it clearly ran. A feature is silently
inert with no error anywhere.

**Cause.** cmd environment variables are case-**insensitive**. A pair that reads like two
slots — the file and the value it holds, the input and the output — is one slot, and
assigning either clobbers the other:

```bat
set "_susig=%TEMP%\sig_%RANDOM%.txt"   :: the path
set "_SUSIG="                          :: "clear the value" - actually blanks the path
```

Everything downstream then receives an empty path. In the case this came from, the empty
path left the PowerShell child's `Out-File` with no path argument at all, and its prompt for
the missing mandatory parameter waited in a **minimized** window (see pitfall 45), so the
whole screen waited on input that could not arrive. A `$null` value does not prompt.
Measured on 5.1.26100: `Out-File -FilePath $env:X` with `X` unset fails at binding (*Cannot
bind argument to parameter 'FilePath' because it is null*), and an empty string fails the
same way. PowerShell prompts only when the parameter is missing from the command, as when
cmd expands an empty `%var%` out of the `-Command` text; under `-NonInteractive` that prompt
is an error instead (*Cannot process command because of one or more missing mandatory
parameters: FilePath*).

**Detection.** Static and cheap: collect every `set "NAME=` in the script, group by
lower-cased name, and flag any group holding more than one spelling. Worth running once
over an existing script — the first run on a mature one found a second latent pair.

**Arrays and `set /a` fold too.** `set "_r[%%j]=..."` and `set "_R[%%j]=..."` write the same
elements, and `set /a _N+=1` counts in `_n`. A wireless-ADB screen kept each phone's connection rank
in `_whR[k]` and its list of rows in `_whr[n]`: every rank landed on a row, and nothing printed an
error. `_r` and `_r[1]` stay two variables, so `analyze_batch.py` groups array names apart from plain
ones, and it reads `set /a` targets too. Measured: `arr[1]` set after `ARR[1]` leaves one value, and
`set /a CNT+=1` raises `cnt`. The first version of the check saw neither form and passed that screen
clean.

**PowerShell folds case too.** Its variable names ignore case and `foreach` opens no scope, so a
loop variable inside a function is the parameter that differs from it only by case:
`function F($B) { foreach ($b in 1..3) {}; $B }` returned 3 for `F 'x'`, and so did the same
function with a `[string]$B` parameter (measured on 5.1.26100). Name loop variables apart from the
parameters and variables around them.

**Fix.** Give them distinct names, not distinct casing: `_susigf` (file) and `_susigv`
(value). The same rule covers a routine's locals versus its caller's — a `setlocal` may
shadow the collision harmlessly today and stop doing so after an edit.

---

## 44. `2>nul` cannot suppress a failed redirection

**Symptom.** A logging helper prints `The system cannot find the path specified.` on every
call — dozens of lines per run — and no amount of `2>nul` on the line silences it. The
real output is buried.

**Cause.** When the redirection itself cannot be set up, the message comes from the
**command processor** while it is preparing the redirect — *before* the command's own
stderr exists. So the command's stderr redirection has nothing to do with it. Verified:
neither trailing `2>nul` nor putting the redirections first suppresses it.

```bat
>>"%LOGFILE%" echo hello              :: folder missing -> error to the console
>>"%LOGFILE%" echo hello 2>nul        :: same
>>"%LOGFILE%" 2>nul echo hello        :: same
```

**Detection.** Review rule: every redirect target whose folder the script does not create
itself, or creates somewhere that can fail — a folder under Documents is exactly what
Controlled Folder Access guards. At runtime the tell is one identical error line per write.

**Fix.** Redirect the **call**, not the command. Move the write one level deeper and put
`2>nul` on the `call` — that scope does cover it, and unlike `( ... ) 2>nul` it introduces
no parenthesised block for a `)` in the path or the message to close early (pitfall 6):

```bat
:Log
set "_LOGLN=%~1"
call :_LogWrite 2>nul
goto :eof

:_LogWrite
>>"%LOGFILE%" echo [%date% %time%] !_LOGLN!
goto :eof
```

Better still, verify the directory once at startup and say so, rather than failing per
call — a missing log folder usually means the backup folder is missing too.

**On the right side of a pipeline, a failed redirect is fatal.** A plain `echo x >"!f!"` or
grouped `(echo x | find /v "") >"!f!"` whose target cannot be opened (sharing violation,
access denied, missing folder) prints the OS message and continues with errorlevel 0. A
pipeline whose right side cannot open its `>` target (`adb ... | find /v "" >"!f!"`) aborts
the entire batch file immediately with exit code 255, before `||` or the next line can run
(measured on build 26100, found in an audit). Write the output in two plain steps,
`adb ... >"!f!.raw" 2>nul` then `find /v "" <"!f!.raw" >"!f!" 2>nul`, or put the redirect
outside a parenthesised group.

**And a failed redirect sets no errorlevel.** The same failure is also invisible to the code
that follows it: cmd reports the message and leaves errorlevel exactly as it was. Measured on
Windows 11 build 26100, each case its own CRLF probe:

| Before | Command | errorlevel after | Target |
|---|---|---|---|
| `cmd /d /c exit 5` | `>"%D%\no_such_dir\f.txt" echo new` | 5 | not created |
| `cmd /d /c exit 0` | `>"%D%\ro.txt" echo new` (read-only file) | 0 | old text kept |
| `cmd /d /c exit 0` | `copy /y "%D%\src.txt" "%D%\ro.txt"` | 1 | old text kept |

So `if errorlevel 1` after a redirect never fires, and the screen says it worked. One
optimizer reset the `hosts` file that way: `( echo ... ) > "%_HOSTS%"`, then
`if errorlevel 1 (warn) else ([OK])`, which printed `[OK]` on a hosts file antivirus had made
read-only. Write to a temp file, then let `copy` (which does set errorlevel) put it in place,
and branch on its captured code:

```bat
set "_tmp=!TEMP!\tool_%RANDOM%%RANDOM%.txt"
( echo line one
  echo line two ) > "!_tmp!"
copy /y "!_tmp!" "%TARGET%" >nul 2>&1
set "_rc=!errorlevel!"
del "!_tmp!" >nul 2>&1
if not "!_rc!"=="0" ( echo [WARN] not written ) else ( echo [OK] written )
```

A temp file that could not be written makes the `copy` fail too, so one check covers both.

---

## 48. A `for /f "delims=<allowed>"` validator passes anything after a `;`

**Symptom.** A charset check that "allows nothing but digits and dots" accepts
`1.1.1.1;&whatever` and hands it on. The same validator rejects `1.1.1.1&whatever`, so it
looks like it works — the hole is exactly one character wide and nobody types it by accident.

**Cause.** `for /f` reads its input as *lines*, and it ignores a line whose first character,
**after the leading delimiters are skipped**, is the `eol` character. `eol` defaults to `;`.
In a validator the whitelist *is* the delimiter set, so for a value like `1.1.1.1;&x` the
loop skips every allowed character, finds the `;`, treats the rest as a comment, and never
runs its body — and the body is what sets the "bad" flag:

```bat
set "_bad="
for /f "delims=0123456789." %%X in ("!v!") do set "_bad=1"
if defined _bad exit /b 1        :: never fires for 1.1.1.1;&x
```

Measured with `delims=0123456789.`: `1.1.1.1&x` rejected, `1.1.1.1;&x` **accepted**, `;x`
**accepted**, `1.1.x;y` rejected (the `x` comes before the `;`), and an empty value accepted,
because an empty line has no token either.

**Which way it fails depends on which flag the body sets.** A loop that sets a *bad* flag
fails **open** — the shape above, and the dangerous one. A loop that sets an *ok* flag fails
**closed**: the `;` value never reaches the body, so ok is never set and the value is
rejected. Both shapes turn up in the same script, which is why testing one of them proves
nothing about the other.

**Detection.** Grep for `for /f "` … `delims=` with no `eol=` in the same options string.
Then test with a `;` **after a legal prefix** — a bare metacharacter is rejected and tells
you nothing.

**Fix.** Give the loop an `eol` that is one of the allowed characters, so it can never be the
first character after the leading delimiters:

```bat
set "_bad="
for /f "eol=0 delims=0123456789." %%X in ("!v!") do set "_bad=1"
if defined _bad exit /b 1
if not defined v exit /b 1
```

Measured with `eol=0`: `1.1.1.1;&x`, `;x` and `1.1.x;y` all rejected; `1.1.1.1` and `0.0.0.0`
still accepted. Two traps to avoid: `"eol="` does **not** reliably turn the feature off (it
takes whatever character follows, often the quote or space), and an `eol` character that is
*not* in the whitelist just moves the hole onto that character. Empty stays accepted either
way, so keep the `if not defined` line.

**A trailing CR passes too.** `for /f` drops one CR at the end of the line it reads, and the
string form `("!v!")` is a line like any other. So a value that ends in CR, such as a name a phone
announced with a stray CR after it, has no disallowed character left for the loop to find. Measured:
`abc<CR>` passed `delims=` letters. Append an allowed character inside the quotes, `in ("!v!a")` or
`in ("!ip!0")`: the CR is then in the middle, where the check sees it, and a clean value still passes.

**A space in the list goes last.** Inside the options string a space ends the `delims=` value
unless it is the last character before the closing quote. Another option may follow the space
(and then the space itself is *not* a delimiter); any other text stops the loop. Measured on
build 26100, value `Pixel&7`, whitelist letters, digits and `._+-`:

| Options string | Result |
|---|---|
| `"eol=a delims=...0123456789 ._+-"` (space in the middle) | `._+-" was unexpected at this time.` - errorlevel left as it was (0), body never run, the script carries on |
| `"eol=a delims=...0123456789._+- "` (space last) | `Pixel&7` flagged, `Pixel 7` accepted |
| `"delims= #"` (space first) | `#" was unexpected at this time.` |
| `"delims=# tokens=1"`, `"delims= eol=x"`, `"delims=# usebackq"` | run; the text after the space is the next option |

The first shape fails open for every value, not just one character, and its error line is
erased by a menu's `cls` (pitfall 61). `analyze_batch.py` flags it as `for-delims-space` (WARN)
when the text after the space is not another option.

**Refusing characters instead of allowing them.** A program or file name can hold any letter,
so a whitelist would reject real names. Put the characters you refuse in `delims=` and pad the
value on both sides:

```bat
set "_bad="
for /f "tokens=1* delims=^*?%%!" %%a in ("x!v!x") do if not "%%b"=="" set "_bad=1"
if defined _bad goto :refuse
```

A refused character splits the text, so `%%b` is non-empty exactly when `v` held one of
`^ * ? % !`. Without the `x`es it is not: `for /f` skips delimiters at the start of the text, and
a delimiter at the end leaves `%%b` empty. Unpadded, the loop passed `!x`, `x!`, `*abc`, `abc*`,
`?abc` and `abc?`, and a leading `;` became the end-of-line mark and hid `;a*b`. Measured on build
26100: `&`, `;`, `,`, `=`, spaces, parentheses and `"` pass as data, and nothing runs.

- The `!` in the options string is a plain delimiter: that string is not delayed-expanded
  (`for /f "!OPT!"` fails with `!OPT!" was unexpected at this time.`), while the `!v!` in the IN
  clause is. That is how the value is read without a `%v%`.
- One `^` is enough. Put it first: last, the analyzer reads `^"` as an escaped quote and reports
  `quote-odd`.
- Delayed expansion must be on. With it off the loop reads the text `x!v!x` and refuses every
  value, so a missing `setlocal` shows at once.
- `if not "%v%"=="!v!"` is the tempting shorter test. It sees a `!` but not `^ * ? %`, and a `"`
  in the value stops the script.

---

## 51. `""` inside a helper's command string is not an escaped quote

**Symptom.** Every action whose path contains a space quietly does nothing, while the
on-screen line and the log both look correct. In the worst case one of them deletes files
somewhere else entirely.

**Cause.** A helper that takes a whole command line as `%1`, called with the inner quotes
doubled:

```bat
call :Run "del /f /s /q ""%ProgramData%\NVIDIA Corporation\Downloader\*.*"""
...
:Run
set "_cmd=%~1"
cmd /s /c "%_cmd%"
```

`%~1` removes the outer pair only, so the doubled quotes reach the child. To cmd, `""` is not
an escaped quote — it is an empty quoted string followed by a *new* quoted region, so quoting
toggles off exactly where the author wanted it on. The path is then unquoted and splits at
its first space into two names: `C:\ProgramData\NVIDIA` and `Corporation\Downloader\*.*`
(relative to the current directory).

What happens next is worth knowing precisely, because the destructive case is conditional.
Measured with `del /f /s /q`:

| the relative remainder | result |
|---|---|
| does not resolve | "The system cannot find the path specified", exit 1, **nothing deleted** |
| resolves | deletes it **and** the first name — recursively, `/s` — and exits **0** |

So the usual outcome is a command that silently does nothing while its wrapper logs OK or
FAIL; the destructive outcome needs a directory matching the text after the first space to
exist under the current directory, and then it takes the *sibling* of the intended folder
with it. External tools show the split more plainly: `wevtutil cl ""Windows PowerShell""`
reaches wevtutil as two arguments and fails outright.

**Detection.** Grep the call sites for `""` inside a quoted argument, and the helper for
`set "_cmd=%~1"` with no un-doubling. Do not judge it by the echoed line: the helper usually
prints `%_cmd%`, where the doubled quotes are still invisible to the eye.

**Fix.** Collapse the doubled quotes once, in the helper, so every existing call site is
fixed at the same time:

```bat
:Run
set "_cmd=%~1"
:: "" -> "  (a note after the set on its own line would land in the value: set takes all up to the last quote)
set "_cmd=!_cmd:""="!"
cmd /s /c "%_cmd%"
```

Measured with that line in place: the intended files were deleted and the sibling folder was
untouched. Passing the command as separate arguments and quoting them inside the helper is
the cleaner design, but it means touching every call site.

The helper has a second hazard of its own: the command reaches it as a `call` argument, so
cmd parses it a second time (pitfall 53). A `%` the command should see has to be written
`%%%%` at the call site — measured, `"echo 100%%"` arrives as `echo 100` — and a quoted `^`
arrives doubled.

---

## 53. `call` parses its arguments a second time

**Symptom.** A restore puts back a different value from the one it backed up — and only for
some values. A ringtone URI saved as `...?title=Over%20the%20Horizon` comes back as
`...?title=Over0the0Horizon`; a value with a caret in it comes back with two. Ordinary text
round-trips perfectly, so the backup passes every test written with ordinary text. The same
happens to any value a script hands to a subroutine: `50%` arrives as `50`.

Paths are data too. A Windows user name may hold a `%` or a `^`, and every path under the
profile carries it. In a system-cleanup tool, `call :Run "del /f /s /q ""!TEMP!\*.*"""` ran,
for a user `Bo%b & Co`, on the temp folder of a user `Bob & Co`: another account's files,
deleted by an elevated script. A `call set` in the same tool's Documents capture sent the
backups and the log into that account's Documents. For `Bo^b & Co` the doubled caret named a
folder that did not exist, so nothing was cleaned, and the backup folder's `md` created
`C:\Users\Bo^^b & Co`.

**Cause.** `call` does not hand over the text it was given. It doubles every caret, then
runs the line through percent expansion and special-character parsing a second time; that
second parse reduces unquoted carets back to one, but quoted carets stay doubled. So a value
that arrives through `%var%` or `!var!` is expanded once to become an argument, and then
parsed again as if you had typed it. Measured, capturing the argument raw in the callee
(delayed expansion off, printed with `set`, so the callee adds no parse of its own):

| value in the caller | `call :cap "!v!"` delivers | handed over in a variable |
|---|---|---|
| `50%` | `50` | `50%` |
| `a^b` | `a^^b` | `a^b` |
| `%OS%` | `Windows_NT` | `%OS%` |
| `...?title=Over%20the%20Horizon` | `...?title=Over0the0Horizon` | unchanged |
| `x!y` | `x!y` | `x!y` |

It is `call` itself, not labels: `call other.cmd "!v!"` delivered `50` and `a^^b` as well,
and `call :cap "%v%"` gave the same as the `!v!` form for the first four rows. Unquoted, the
caret survives and the percent does not: `call :cap !v!` gave `a^b` and `50`. `%2` in the
URI is read as the caller's second argument, empty here. `!` survives: the second parse does
not repeat delayed expansion on the arguments. dbenham's description of cmd's parser
documents these steps as phase 6, "CALL processing/Caret doubling".

A `%` you write into a call argument yourself goes through the same second parse. Measured
in a batch file: `call :cap "echo 100%%"` delivered `echo 100`, and it took `100%%%%` to
deliver `100%` — which is how a `:Run` helper (pitfall 51) quietly loses a percent sign.

Measure it the way the table was measured. `echo %~1` in the callee parses the value once
more — and under delayed expansion also eats a `!` — so a first attempt at this table
blamed `call` for what the `echo` did.

**Detection.** `analyze_batch.py` reports `call-reparse` (WARN) for the generated-file form:
an `echo`ed `call :label` or `call x.cmd` whose arguments contain any variable expansion —
expanded now (`%v%`, `!v!`, `%~1`) or written for the generated file to expand (`%%v%%`,
`^!v^!`), since both put a value through the second parse. A bare call, literal arguments
and a variable *name* (`call :apply VAR`) are clean. Guarded by
`tests/callreparse_regression.cmd`, which holds three emitters an ADB front-end shipped,
verbatim. On the current versions of both calibration scripts, and on three older copies of
one of them, the check reports nothing.

A direct call in the script itself (`call :x "!v!"`) has the same problem, but it is a bug
only when the value can hold a `%` or a `^`, which a lint cannot know. That stays a review
rule: check every `call` whose arguments carry data the script did not write itself — a
captured value, user input, a line from a file, anything from `for /f` — and every path under
the user profile or the script's own folder (`%TEMP%`, `%LOCALAPPDATA%`, Documents, `%~dp0`),
because the user name is in it. A project's own harness can make that rule mechanical:
- rebuild the set of path variables from the script's own `set` lines, counting a variable
  filled by name (`set "x=!%~1!"`) as one of them;
- fail when any `call` argument reads one.

**Fix.** Pass by reference: put the value in a variable, `call` without it, and read it in
the callee — the same idea as pitfall 12's hand-off through the environment:

```bat
:: before - the value is parsed a second time on its way in
call :apply "!_cmd!"

:: after - nothing re-parses it
set "APPLY_CMD=!_cmd!"
call :apply
...
:apply
setlocal EnableDelayedExpansion
adb shell "!APPLY_CMD!" <nul
endlocal
exit /b
```

In a generated file, emit the same two lines — `set "APPLY_CMD=<value>"`, then
`call :apply` — and do the one escape left, for the file's own percent pass: write each `%`
as `%%`. Refuse a value that holds a `"` (pitfall 27). Undoing the doubling inside the
callee (`!v:^^=^!`) is the fragile alternative: it cannot know how many `call`s the value
went through, and it cannot bring back a `%` that is already gone.

**A helper that many callers share** takes the variable's NAME and reads it late. The
argument is then a name, which the second parse cannot damage:

```bat
set "_msg=Backup written: !_bkp!"
call :LogVar _msg
...
:LogVar
setlocal EnableDelayedExpansion
set "_line=!%~1!"
>>"!LOGFILE!" echo [%date% %time%] !_line!
exit /b
```

A `:Run` helper (pitfall 51) needs the same treatment inside it. If it logs its command with
`call :Log "EXEC: !_cmd!"`, the log loses the `%` even when the command itself is safe.

**A child `cmd` parses once more.** A `:Run`-style helper that executes its command with
`cmd /s /c "!_cmd!"` has the child parse that command line again. A single `%` and a quoted `^`
survive this: measured, a delete in a folder `Bo%b^x!y & (z)` came through. A `%NAME%` pair
that names a defined variable is expanded, though: measured, a delete in a folder `a%OS%b`
missed. To avoid that, let the child expand the command itself:

```bat
cmd /d /v:on /s /c "^!_cmd^!" >nul 2>&1
```

Here is how that works:
- `/v:on` turns on delayed expansion in the child.
- The parent's own delayed expansion turns the quoted `^!` into a plain `!`, so the child
  receives the literal `!_cmd!`.
- The child inherits `_cmd` with the rest of the environment, and expands it after its own
  parse. No character of the value is parsed at all.

Inside quotes one caret does it. Unquoted it takes `^^!`, and two carets inside quotes break
it: measured, `"^^!x^^!"` printed `"^"`.

The cost is that pipes, redirects and `&&` inside the variable are now plain text
(`echo a| findstr a` just echoed the line). Keep commands that need operators on a
re-parsing path, and give them no outside data. Measured exit codes match `cmd /s /c`: 0 on
success, 1 for a missing folder and for a failing command.

**`call set` is the same second parse.** `call set "X=%X%"` expands the references inside a
value, such as a registry answer `%USERPROFILE%\Documents`. It also re-parses a value that is
already expanded, which loses its `%` and doubles its `^`. Give it only the values it is for:

```bat
if "%DOCS:~0,1%"=="%%" call set "DOCS=%DOCS%"
```

Stripping a prefix is not a job for `call set`. `call set "_d=!_d:!SystemRoot!\=!"` is a
second parse, and a harness that allows the Documents line and no other `call set` fails on
it. Expand the prefix in a `for /f` and substitute with that variable:

```bat
set "_dspre=!SystemRoot!\"
for /f "delims=" %%a in ("!_dspre!") do set "_dstmp=!_dmpdir:%%a=!"
```

Measured: `C:\Windows\` comes off `C:\Windows\Minidump` and leaves `Minidump`. A folder on
another drive is unchanged, because the prefix is not there.

The same second parse is why a profile path must not sit inside a `call`'s arguments —
**including through a `for` metavariable (`%%~o`)**. Putting `!AppData!` into the `for` set,
`for %%o in ("!AppData!\Opera Software") do call :_bcOffer opera "%%~o"`, does NOT protect
the path: cmd substitutes `%%~o` before `call` runs, and `call` then parses its argument line
a second time, expanding `%OS%` in `Bo%OS%b^x` to `BoWindows_NTb` and doubling `^` to `^^`
(measured on build 26100). Hand the path in a variable and let the callee read it late with
`!_bcod!`:

```bat
set "_bcod=!AppData!\Opera Software" & set "_bcon=Opera" & call :_bcOffer opera
```

**Test with the value outside the driver.** A test driver that writes the path into its own
text runs its own percent pass first, and loses the `%` before the code under test ever sees
it. Hand the value in through an environment variable that the harness sets. In the driver,
read it as `%USERPROFILE%` with delayed expansion off, or as `!V!`.

**A pipe is one more parse, for internal commands.** A pipe side that is an internal command
(`type`, `echo`) or a block runs in its own `cmd /c`, which expands a `%NAME%` pair inside
text that was already substituted. An external program on a pipe side saw the value
unchanged, consistent with cmd starting it directly. Measured on build 26100, counting the
3 lines of a file in a folder named `pct_a%OS%b`:

| Line | Count |
|---|---|
| `type "!Q!" 2>nul \| find /c /v ""` | 0 - `type` looked in `pct_aWindows_NTb` |
| `findstr /n "^^" "!Q!" 2>nul \| find /c /v ""` | 3 |
| `for /f %%c in ('type "%%Q%%" 2^>nul ^\| find /c /v ""')` | 0 |
| `for /f %%c in ('sort "%%Q%%" 2^>nul ^\| find /c /v ""')` | 3 |
| `for /f %%c in ('find /c /v "" ^<"%%Q%%"')` | 3 |

The `for /f` child already reads the path late, from its environment (`%%Q%%`); the pipe adds
the second pass. Drop the pipe: `find` and `findstr` take the file through a redirect, which
the shell opens with the path as it is.

---

## 54. An inline `rem` comments out the rest of the line — `&`, `|` and a block's `)` included

**Symptom.** Three failures that look unrelated:

- A command after a comment on the same line never runs: `echo x & rem note & goto :next`
  falls through instead of jumping.
- A one-line block with a comment in it - `if defined _cfg (call :apply & rem see :apply)` -
  and the rest of the script is gone: nothing after that line runs, no message, exit code
  255.
- A `( ... ) | findstr` block with a `rem` line in it prints nothing at all, while the same
  block redirected to a file works.

**Cause.** `rem` is not an ordinary command whose text ends at a separator. cmd recognises
it while it parses the line and treats everything after it, to the end of the line, as the
comment - `&`, `|`, `)` and redirects included (a `rem` whose first word is not plain text is
the exception, below). `echo` is the other way round (pitfall 27):
its text ends at the first unquoted `&`, `|` or `)`. Measured, each case in its own file
under `cmd /d /c`:

| Line(s) | Result |
|---|---|
| `echo first & rem note & echo X` | prints `first` and nothing else |
| `echo x & rem note \| findstr /n "^"` | prints `x` without a line number: the pipe is part of the comment |
| `(echo in-block & rem note & echo Y)` | nothing, and nothing after this line either: the `)` is part of the comment, so the block never closes. Exit 255, no message |
| `if 1==2 (` / `echo a & rem note )` / `echo b` / `)` | `b` is not printed: the eaten `)` closed nothing, and the next `)` closed the block |
| `rem closing )` or `@rem closing )` on a line of its own in a block | the `)` is comment here too and closes nothing |
| `rem.note & echo X` | prints `X`: `rem.` is a different form, and its comment does end at `&` |

A piped block is a second way into the same trap. cmd runs each side of a pipe in a new
`cmd.exe`, and it hands a block to that child as ONE line with the block's lines joined by
`&` - captured with `echo %%cmdcmdline%%` inside a piped block, the child's command line
was `cmd.exe /S /D /c" ( echo %cmdcmdline% & echo second )"`. A `rem` anywhere in the
block therefore comments out the rest of that one line, the block's closing `)` included.
The child's block never closes, and the child runs **nothing** from it, not even the lines
before the `rem`. Measured: no output, no message, and the script carries on as though the
block had worked. The same result on the right-hand side of a pipe (`echo x | ( ... )`), for
a `rem` in a block nested inside the piped one, for a `rem` on the block's last line, and in
a piped `for ... do ( ... )` body. The same block redirected to a file instead, or with the
comment moved above it, ran normally, and `||` is not a pipe: a block followed by
`|| echo failed` is not folded.

SS64's `rem` page describes the first half: a `rem` inside brackets wipes out everything
after it, the closing bracket included. Microsoft's `rem` page says a pipe or redirection
character cannot be used in a comment. SS64's delayed-expansion page says both sides of a
pipe run in a new `cmd.exe`. The fold, and what a `rem` does to it, are from the
measurements above.

**A `rem` that is not plain is code.** All of the above holds for a `rem` whose first word is
plain text. Measured on build 26100, one CRLF file per shape under `cmd /d /s /c`, input from
`nul`:

| Line(s) | Result |
|---|---|
| `rem x/? & echo RAN`, also after `if 1==1` and inside `( )` blocks; `rem /?`, `rem @/?`, `rem a/b/?`, `rem http://x/?` and `rem x^/?` | REM's help, then `RAN`: a `/?` in rem's first word, once carets are removed, prints the help and runs what follows the `&` |
| `rem %v% & echo RAN` with `v=x/?`, or `rem %v%` with `v=/? & echo RAN` | the same: `%v%` is expanded first |
| `rem x/? y & echo RAN`, `rem C:/? note & echo RAN` | `y was unexpected at this time.` and `note was unexpected at this time.`: the batch ends, exit 255 |
| `rem "/?"`, `rem x"/?"`, `rem //?`, `rem x,/?`, `rem see docs/?`, `rem Y/N?` | comments, nothing runs |
| `rem x^`, or `rem %v%` with `v=abc^`, then a line | the next line is part of the comment; `rem x ^`, the caret a word of its own, does not join |
| `:B ^`, then a line | the next line does not run when execution falls into `:B`, and runs when `goto B` lands there |
| `echo x ^`, an empty line, then `& echo RAN` | `x ` and `RAN`: a caret before an empty line joins the line after it |
| `echo.\..\x.cmd` (or `echo` followed straight by `\ : + / [ ]`), `echo.x\..\x.cmd`, `echo:x\..\x.cmd`, `echo.x/..\x.cmd`, `rem.\..\x`, `rem\..\x`, `call:Log:\..\x`, with an `x.cmd` in the current folder | `x.cmd` runs, and the script never comes back: the word is read as a path, wherever its `\` or `/` comes |

A comment filter that drops every line matching `^rem\b`, in a static test or a driver's guard,
therefore lets `rem x/? & <command>` through. Write comments as `rem`, a space and plain text with
no `/?`, no `%` and no caret at the end, and make filters and drivers treat any other `rem` line as
code.

**Detection.** `analyze_batch.py` reports both from its block simulation, as ERRORs:

- `rem-eats-paren` - an inline `rem` inside an open block whose comment holds a `)` that is
  not the comment's own (a comment's own balanced `( )` is fine). A line-leading
  `rem x )` eats its `)` as well, but nobody meant that one to close anything, so it is
  not reported.
- `rem-in-piped-block` - any `rem`, line-leading or inline, in a block on either side of a
  single `|`, nested blocks included. A redirect between the `)` and the pipe
  (`) 2>&1 | more`) does not hide it; `||` does not count.

A `goto` or `call` after an inline `rem` is not a jump, and the jump scan knows it
(pitfall 27). Guarded by `tests/rem_regression.cmd`, with a SAFE twin for each shape a
careless version would flag. On the current versions of both calibration scripts, and on
two older copies of one of them, both checks report nothing - and neither script has a
piped block, so the pipe rule is exercised only by the fixture.

**Fix.** Put the comment on a line of its own, or above the block. Never put a `rem` after a
command inside a block, and never put one anywhere in a block that is piped:

```bat
:: before - the rem eats the ')', and nothing after this line ever runs
if defined _cfg (call :apply & rem see :apply for the format)

:: after
rem see :apply for the format
if defined _cfg (call :apply)

:: before - the child runs nothing from this block
(
    rem list every service
    sc query state= all
) | findstr /i "SERVICE_NAME"

:: after - the comment is outside the block
rem list every service
(
    sc query state= all
) | findstr /i "SERVICE_NAME"
```

---

## 79. A `for /f` names its tokens with consecutive letters, so a skipped letter is no variable

**Symptom.** A value built inside a `for /f` body comes out with a literal `%l` or a piece of a
variable name in it, and nothing reports an error. Measured: the hex lookup
`for /f "tokens=1,2" %%h in ("!_anh! !_anl!") do set "rgb=!rgb!/!hx:~%%h,1!!hx:~%%l,1!"` built
`rgb:6_anhx:~%l,1/...`. The console ignored that colour sequence, so a palette slot the script
meant to restore kept its changed colour.

**Cause.** `tokens=` says how many variables the loop fills, and they take consecutive letters from
the one it names: `tokens=1,2 %%h` fills `%%h` and `%%i`, and `tokens=1-3 %%a` fills `%%a` to
`%%c`. `for /?` shows it with `tokens=2,3* ... %i`, where `%j` and `%k` are *implicitly declared
via the tokens= option*. Any other `%%x` in the body is not a loop variable. In a batch file `%%`
is a literal percent, so `%%l` reaches the command as the text `%l`; inside `!hx:~%l,1!` that is
no valid substring, and delayed expansion dropped the `!` marks and kept the text (measured).

**Fix.** Use the letters in order, one per token the spec fills, and test the line by running it:
a test that only finds the `for` line passes with the wrong letter. `analyze_batch.py` reports
`for-token-var` (WARN) for a `%%letter` in a `for /f` body on the same line that the spec does not
fill and that no `for` on that line or in the 40 lines above binds, so an outer loop's letter is
fine. A body in a `( )` block on the lines below is not read; review those.

**Options held in a variable hide the count.** `for /f "skip=1 %OPT%" %%a in (...)` is read by
neither the analyzer nor the eye as `tokens=1,2`. Measured in an ADB tool: a hub read `adb devices` with
`OPT` set to `tokens=1,2 delims=<TAB>` on most PCs and `tokens=1-3` where no TAB could be made, and
its body copied `set "_wx3=%%c"`. On the TAB path `%%c` was no variable, `_wx3` held the text `%c`,
and every device was counted as one the screen could not read. Give every value such a variable
can take the same number of tokens (`tokens=1-3 delims=<TAB>`, with `%%c` simply empty), and run
the loop on each path.

---

## 86. An argument quoted inside, `/x:"a&b"`, breaks `set "v=%~1"`

**Symptom.** `script.cmd /preset:"my preset"` works, but `script.cmd /preset:"a&echo X"` prints
`X"` - the text after `&` ran as a command - and the option reaches the parser as `/preset:`. A
`|` in such a value runs the `set` in a pipe child, so the variable stays empty and the argument
loop ends as if there were none: an unattended run falls into the interactive menu. A `^` in the
value disappears.

**Cause.** `%~1` strips quotes only from around the whole argument. When they sit inside
(`/preset:"a&b"`), `%~1` keeps them, and `set "v=%~1"` becomes `set "v=/preset:"a&b""`: the
argument's first quote closes the outer one and the `&` lands outside. `set v=%1` without quotes
fixes that case but opens the other: an argument whose `&` arrived unquoted (a caller that
escaped it as `^&`) runs. `if "%~1"==...` and `set "all=%*"` have the same problem.

**Detection.** Review rule: `set "x=%~1"`, `set "x=%*"` or `if "%~1"==` in a script that takes
values from its command line, unless every value is a fixed keyword.

**Fix.** Read each argument through `echo`, which prints a `rem` line as written and runs none of
it (jeb's capture, dostips.com), with a fixed word between `rem` and the argument (below). With
`prompt` set to one character the file's last line is `#rem # @<argument>@ ` (one trailing space):

```bat
setlocal
set "prompt=#"
> "%ARGF%" (
    echo on
    for %%# in (1) do rem # @%1@
    @echo off
)
endlocal
```

Read that line with `for /f "usebackq delims="` while delayed expansion is off, then, with it
on, cut up to the first `@`, drop the trailing space and the last `@`, strip quotes if the value
is wanted bare, and hand it back with a `for /f` that keeps `!`, `&` and quotes as text:

```bat
for /f delims^=^ eol^= %%V in ("!raw!") do endlocal & set "arg=%%V"
```

Measured on build 26100, each run through `cmd /d /s /c`: `/preset:"a&echo INJECTED"`,
`/dns:"1.1.1.1|echo PIPED"`, `/preset:"a^b"`, `a)b`, an escaped `a^|b` and `a^&echo.ESC`, a `!` and
a `%TEMP%` in a value, an unclosed quote and `""` all came back as written, and nothing ran. The one
text it changes is the `for` variable's own name inside an argument (`%#`). Capture `%*` the same
way, quotes kept, for a rerun of the script. Name the file afresh in the loop (a test that slices
the loop then works too), delete it after each read, and keep the plain read as a fallback for a
TEMP that cannot be written.

**Why the `#`.** A `rem` whose first word holds `/?` prints REM's help and runs what follows `&`
on its line (pitfall 54), and without the `#` the argument is that first word. Measured with
`rem @%1@`: `/?`, `a/?`, `/preset:a/?` and `"a b"/?` put REM's help into the file and came back as
`REM [comment]`, and `a/?^&echo.INJECTED` ran the `echo` and came back as its output,
`INJECTED@`. With the `#` all of them came back as written, and nothing ran. Where `/?` should
show the script's help, test the captured value. Do not test `if "%~1"=="/?"` before the capture:
it is the `if` of the Cause, and `/preset:"a&echo INJ2"` ended the batch there with
`& was unexpected at this time.`, as did `"a b"/?` with `The syntax of the command is incorrect.`

---

## 92. A quote inside a substitution breaks an `if`, and the batch ends

**Symptom.** A check meant to drop double quotes from a value, `if "!x:"=!"=="" ...`, stops the whole
script: cmd prints `=!"=="" (echo empty) else (echo not empty) was unexpected at this time.` and no
later line runs. A probe that copies the routine prints nothing at all.

**Cause.** cmd pairs the quotes of a line when it parses it, before delayed expansion runs, so the
quote inside `!x:"=!` closes the first string and the `if` no longer has its shape. A syntax error
in an `if` ends batch processing. Measured on build 26100.

**Fix.** Do the substitution in a `set`, which takes everything up to the last quote on its line,
then test the result:

```bat
set "y=!x:"=!"
if not defined y goto :eof
```

`set "x=a"b"` followed by that `set` gives `ab`, and a value of only quotes leaves `y` undefined.
Any `if` with a quote written inside its `!...!` breaks the same way; the value's own quotes do not.

---

## 94. `%date%` inside a block ends it when the value holds a parenthesis

**Symptom.** A report writer shaped `( echo header %date% %time% ... ) > "%FILE%"` prints
`<time> was unexpected at this time.`, writes no file and ends the batch: a double-clicked window
closes with no clean-up. It happens on every PC whose short-date format puts the weekday in
parentheses (`yyyy/MM/dd'('ddd')'`, a popular Japanese Windows tip), and three writers in an ADB tool
had it (2026-10-25).

**Cause.** `%date%`, `%time%` and `%CD%` are pasted in when the line is parsed, and a `( )` block is
parsed whole, so a `)` in the value closes the block early; a `&` in it runs the rest of the line as
a command. A parent process can also set a `date=` or `time=` environment variable, which shadows
the dynamic value, so the text is not even the PC's own. Inside quotes (`set "TS=%date%"`) the text
is safe.

**Detection.** `analyze_batch.py` reports `percent-dynamic-in-block` (WARN) for an unquoted `%date%`,
`%time%` or `%CD%` inside a block; guarded by `tests/dynblock_regression.cmd`. On the shipped
ADB tool it found the three writers and nothing else.

**Fix.** Read them late: `echo header !date! !time!` inserts the text after the block is parsed
(delayed expansion must be on; without it the line prints `!date!`). A quoted copy taken before the
block, `set "TS=%date% %time%"`, is safe only when the block reads it late too, as `!TS!`: a `%TS%`
there is pasted in at parse time and ends the block the same way, and the analyzer does not flag it.
Measured on build 26100 with `TS=2026/11/03(Tue) 12:00:00.00`: `( echo header %TS% )` stopped the
batch with `12:00:00.00 was unexpected at this time.` (exit 255), `!TS!` printed the line, and a
value that ends in `)` printed without it (`header 2026/11/03(Tue`) and no error. A tweaker's log
line took the same change at top level, where the hazard was a shadowing variable from the parent:
`echo [%date% %time%]` ran its `&`.

---

## 96. cmd expands percent signs on comment lines, and a percent-tilde ends the batch

**Symptom.** A generated restore `.bat` stops at a `::` comment that quotes a value: `The following
usage of the path operator in batch-parameter substitution is invalid`, exit 255, every later line
skipped, and the tool that ran it reports "255 failed writes". Writing `%~` in a `rem` or `::`
comment of the script itself ends the script the same way (it happened while writing the fix's
comment).

**Cause.** Percent expansion is the first phase and runs on every line, labels and comments included.
A `%~` that is not followed by modifier letters and a parameter number is a fatal parse error:
`%~x`, `%~dp` and `%~f` die, `%~dp0` lives. Measured in a `::` line under `cmd /d /v:off /s /c`:
`%~ `, `%~x`, `%~f` and `%~dp` fatal; `%~1`, `%~dp0`, `%1`, `%*`, `%PATH%`, a lone `%`, `!VAR!`, `&`
and `|` harmless.

**Fix.** Double every `%` in a value written into a generated file, comments included, as the live
lines already do (`set "_e=!_e:%%=%%%%!"`). In the script's own comments spell it out
("percent-tilde").

---

## 97. `forfiles /p` fails on a path that ends in a backslash

**Symptom.** A sweep of old folders, `forfiles /p "!TEMP!" /m x_* /d -1 /c "..."`, does nothing on a
PC whose TEMP is a drive root (`R:\`) or was set with a trailing separator, and the folders pile up.
`>nul 2>&1` hides the error.

**Cause.** `"R:\"` ends in `\"`, which forfiles.exe's argument parser reads as an escaped quote:
`Invalid argument/option` and a word of the /c string (`'@isdir==TRUE'` for the sweep above). Two
trailing backslashes work. Appending `.` fixes one backslash and breaks two (`X\\.` is "directory name
is invalid").

**Fix.** Run it from inside the folder: `if defined TEMP pushd "!TEMP!" 2>nul && (forfiles /m x_* /d -1
/c "..." >nul 2>&1 & popd)`. `pushd` is internal and strips the quotes itself; a missing folder skips
the sweep quietly. The `if defined` matters: `pushd ""` succeeds without moving, so with no TEMP the
sweep would run in the current folder. Measured with no, one, two and three trailing backslashes and
a drive root.

---

## 98. `echo` text ends at an operator, so the space before `||` is printed

**Symptom.** A driver line `call :x && echo A=[!v!] || echo A=no` printed `A=[mytool] ` with a
trailing space, and a harness compare with `-ceq` or `-contains` failed on correct code
(first run, 2026-10-28).

**Cause.** `echo` prints everything up to the operator that ends its command, the separating space
included. Only `&`, `&&`, `|`, `||` and a block's `)` end the text, and a space before them belongs to it
(pitfall 27 has the other half: what `echo` does to a `goto` it prints).

**Fix.** Put the echo in parentheses, `&& (echo A=[!v!]) || echo A=no`, or trim in the test. Measured.

---
