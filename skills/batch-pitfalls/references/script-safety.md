# Safety and honest reporting

Status that tells the truth, backups and undo that survive a second run, confirmations, downloads, lists kept in several places, and delete sweeps. Part of the `batch-pitfalls` catalog; the numbers are the catalog's own.

## Contents

9. [Download "succeeded" on a partial file](#9-download-succeeded-on-a-partial-file)
16. [`%RANDOM%` backup-name collisions](#16-random-backup-name-collisions)
18. [Unconditional `[OK]` — dishonest status reporting](#18-unconditional-ok--dishonest-status-reporting)
22. [A backup that can't tell "unreadable" from "unset" is a deletion script](#22-a-backup-that-cant-tell-unreadable-from-unset-is-a-deletion-script)
24. [A fixed-name backup is destroyed by the second run](#24-a-fixed-name-backup-is-destroyed-by-the-second-run)
25. [A generated undo script must restore the important thing first](#25-a-generated-undo-script-must-restore-the-important-thing-first)
28. [An accepted-value set stated in more than one place drifts](#28-an-accepted-value-set-stated-in-more-than-one-place-drifts)
62. [A confirmation by number acts on whatever has that number now](#62-a-confirmation-by-number-acts-on-whatever-has-that-number-now)
99. [A delete sweep after `pushd` runs wherever `pushd` left you](#99-a-delete-sweep-after-pushd-runs-wherever-pushd-left-you)

---

## 9. Download "succeeded" on a partial file

**Symptom.** A mid-transfer failure leaves a truncated file that passes the
"did it download?" check and gets installed, corrupting whatever consumed it.

**Cause.** The code checks only file *existence* after `Invoke-WebRequest`. A
partial write still exists, so existence is the wrong signal.

**Detection.** Not static. A review rule: any download gated on `if exist`
alone is suspect.

**Fix.** Gate on the child process exit code, and delete any leftover before the
existence check so a stale file can't masquerade as success:

```bat
del /q "%out%" 2>nul
powershell -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; try { Invoke-WebRequest -UseBasicParsing -Uri $env:URL -OutFile $env:OUT } catch { exit 1 }"
if errorlevel 1 ( echo download failed & goto :cleanup )
if not exist "%out%" ( echo download failed & goto :cleanup )
```

The worker is written for Windows PowerShell 5.1, the batch's `powershell`
(pitfall 110). Its `-UseBasicParsing` belongs there: Microsoft Learn's 5.1
`Invoke-WebRequest` page says the switch is needed where Internet Explorer is
not installed, and that since the December 9, 2025 update for CVE-2025-54100
the cmdlet asks a script-execution-risk confirmation that only this switch
avoids (pitfall 112). An `-OutFile` download alone did not ask when measured,
but the same call with `-PassThru`, or one whose response the worker reads, did,
so the switch stays on every call. PowerShell 7 accepts the switch and ignores it; since 6.0
the cmdlet does basic parsing only. `-NonInteractive` turns any prompt that is
left into an error, so the worker exits 1 instead of waiting for an answer
(pitfall 45). And `%out%` must not hold `[` or `]`: 5.1 resolves `-OutFile` as
a wildcard path, the trap of pitfall 87. Only PowerShell 7.1 made it work like
`-LiteralPath` (Microsoft Learn, *Differences between Windows PowerShell 5.1
and PowerShell 7.x*).

---

## 16. `%RANDOM%` backup-name collisions

**Symptom.** One action's undo file silently overwrites another's: two registry
values under the same key are backed up in the same pass, and only one `.reg`
survives. The restore then only half-works.

**Cause.** `%RANDOM%` is 0–32767, and there are three ways two names collide. Only the
last is the birthday problem people expect:

- **Inside a `for` body it is expanded once**, when the loop is parsed, so every pass gets
  the *same* number — a certain collision, not a likely one. (A `goto` loop re-parses each
  pass and does not have this problem.)
- **Each new cmd process seeds from the clock** (`srand(time(NULL))`, one-second
  resolution — Raymond Chen, *Why cmd.exe's %RANDOM% isn't so random*). Processes started
  within the same second draw the identical sequence: a helper run through `cmd /c` or
  `start`, or two copies of the script.
- **Separate lines in one process** do draw different numbers. There the birthday problem
  is the whole risk: small for any two names, real over a long run.

Measured: four passes of a `for /l` body printed `19306` every time while `!RANDOM!` gave
four different values, and four `cmd /c` children started back to back all printed the
same doubled value, `1930625382`.

**Detection.** Review rule: a generated file name built from `%RANDOM%` inside a `for` body
(an `if` block within one included), or in a script that runs helpers in child processes or
can run twice at once. A single `%RANDOM%` on a top-level line is the mild case.

**Fix.** Put something in the name that differs between the things being backed up — a
counter, the value name — rather than trusting the number:

```bat
:: before  (inside a for loop: one number for every pass)
set "_bkp=%BACKUP_DIR%\undo_%RANDOM%.reg"

:: after  (delayed expansion on)
set /a "_bkn+=1"
set "_bkp=%BACKUP_DIR%\undo_!_bkn!_!RANDOM!.reg"
```

Doubling to `%RANDOM%%RANDOM%` (~30 bits) is still worth doing on a top-level line, but it
fixes neither of the first two causes: inside a loop both halves are frozen together, and
a child started in the same second draws the same pair.


**When a name must never replace a file** (an undo file), check it as well: draw until no
file has the name, and give each session its own sequence, since two copies of a script
started in the same second draw the same numbers whatever the line:

```bat
:: once per session (delayed expansion on): skip 0-99 draws, by the clock's hundredths
set "_skip=0"
set /a "_skip=1%time:~-2%-100" 2>nul
for /l %%i in (1,1,!_skip!) do set "_x=!RANDOM!"

:: each name
:fresh
set "_bkp=%BACKUP_DIR%\undo_!RANDOM!!RANDOM!.reg"
if exist "!_bkp!" goto fresh
```

A scratch folder is claimed with `md "!d!" >nul 2>&1 || set "d="`: `md` fails when the
folder exists, so a second window never shares the first one's. An audit of a menu-driven tweaker
measured the same-second case with the script's own lines: three windows inside one second
drew the same log, animation folder and probe file names, and the same undo names whenever
they had made the same number of draws before.

---

## 18. Unconditional `[OK]` — dishonest status reporting

**Symptom.** An action prints `[OK]` even though registry writes failed, the
download broke, or the script was never elevated. The user trusts a green line
that means nothing; the failure surfaces much later as "the tweak didn't
stick."

**Cause.** A final `echo [OK]` with no branch. Failures inside `call`ed
subroutines are invisible to the caller; `endlocal` wipes any counter that
tried to track them; non-elevated runs "succeed" because nothing checked.

**Detection.** Review-level: grep for `echo` lines containing `[OK]` and check
each is gated. Mechanical linting can't see intent — this is the pattern to
*build*, mirrored from a mature ~2700-line optimizer:

**Fix — the honest-reporting pattern.**

- Every risky write reports **inline** `[FAIL]` at the site and increments a
  `_FAILS` counter; the counter is propagated across scope ends:
  `endlocal & set "_FAILS=%_FAILS%"`.
- Every gated action **resets** `_FAILS` at its start and ends by calling one
  shared `:Summary` routine — never a raw `echo [OK]`.
- `:Summary` branches: `[OK]` only when `%_FAILS%`==0, `[WARN] n of m writes
  failed` otherwise — and tailors the message to `%_ELEV%`.
- **Elevation honesty:** the admin probe sets `_ELEV=1`; declining UAC sets
  `_ELEV=0` explicitly (no silent "continuing anyway"), and service/boot
  actions gate their final status on it with a `[WARN]` branch.
- A `_RUNTRACK` flag scopes *which* child exit codes count as failures, and
  `:Summary` clears it — so benign nonzero exits during cleanup don't cry
  wolf.

Two ways the pattern still fails:

- **A `[FAIL]` you print yourself always counts.** `_ELEV` and `_RUNTRACK` decide which exit
  codes of child tools count. Applied to your own verdict (`if "%_ELEV%"=="0" set /a _FAILS+=1`
  after `[FAIL] found 3 but disabled none`), they let an elevated run end in `[OK] applied` under
  the `[FAIL]` (measured with a stub worker). Count it unconditionally, and name "run as
  Administrator" as the cause only when `_ELEV` is 0.
- **Declining everything is not success.** When every question was answered N, nothing ran, yet
  `:Summary` sees `_FAILS` at 0 and prints `[OK] ... applied`. A closing sentence ("the pop-ups
  stop after you sign out") after a skipped or unreadable step says the same falsehood. Set a
  flag where a change is attempted and test it first.
- **The success line ran before the file was known to be there.** `call :Write > "!f!"` then
  `echo Saved` prints Saved when the file is missing or empty. Test `if not exist` and a size
  of 0 before that line, and count a `[FAIL]`. Measured 2026-10-30 on a leftover report.

A test harness should lock this in (counter resets, `:Summary` call sites,
inline `[FAIL]` presence) — see the `batch-testing` skill.

---

## 22. A backup that can't tell "unreadable" from "unset" is a deletion script

**Symptom.** The worst one there is: the backup reports success, and restoring it
**destroys** the thing it was supposed to protect.

**Cause.** Backup code reads a current value and records it. The read fails — the
device is unplugged, the service is down, the key is on a hive you can't touch —
and returns *empty*. Now look at what "empty" means to the writer:

```bat
set "_val="
for /f "delims=" %%v in ('adb shell settings get %_ns% %_key% 2^>nul') do set "_val=%%v"
if "!_val!"=="" set "_val=null"
if /i "!_val!"=="null" (
    >>"%_out%" echo settings delete %_ns% %_key%     &rem  <-- DELETE on restore
)
```

That mapping is correct *when the read worked*: a key with no value should be
deleted on restore, not set to empty. It is catastrophic when the read **failed**,
because the two are indistinguishable at this point — and they were distinguishable
one line earlier: `settings get` prints the literal word `null` for a key that is not
set, and `if "!_val!"==""` throws that away before anyone can use it. The failure is
the quiet one. Unplug the cable, run Backup, get "Backup complete.", and you now hold
a file whose sole content is instructions to erase every managed setting.

The general shape, well beyond adb: **a read that fails silently, mapped to a
value that means "remove it".** Registry backups (`reg query` on a missing hive),
config dumps, anything with a "not set" sentinel.

**Detection.** Not lintable — the code is *correct* on its face; the bug is a
missing precondition. Ask of every backup routine: *what does this write if every
read returns nothing, and would I hand that file to a user?*

**Fix.** Six guards, and the first is the one that matters:

1. **Prove the source is reachable before reading anything**, and refuse otherwise.
   Check once, up front:

   ```bat
   set "_dvst="
   for /f "delims=" %%d in ('adb get-state 2^>nul') do set "_dvst=%%d"
   if /i not "%_dvst%"=="device" ( echo Backup refused - no device. & goto menu )
   ```

   Necessary, and not sufficient: a long backup can lose the device *during* the run,
   and a phone that is still rebooting answers `adb get-state` with `device` while its
   settings service is not up yet. Both land in the same trap, one key at a time.

2. **Use the tool's own "unset" marker when it has one.** Android's `settings get`
   prints the literal word `null` for a key with no value (AOSP's settings command
   does `println(result)` on a `null` string), and sends read failures to stderr — so
   `null` means unset, and an *empty* capture means the read failed, with one exception
   below:

   ```bat
   set "_val="
   for /f "delims=" %%v in ('adb shell settings get %_ns% %_key% 2^>nul') do set "_val=%%v"
   if not defined _val (
       >>"%_out%" echo rem %_ns% %_key% - unreadable at backup time, left as it is
   ) else if /i "!_val!"=="null" (
       >>"%_out%" echo settings delete %_ns% %_key%
   ) else (
       >>"%_out%" echo settings put %_ns% %_key% '!_val!'
   )
   ```

   The exception is a key that holds the empty string. `println("")` prints an empty
   line, `for /f` skips it, and the capture is empty exactly as for a failed read: the
   backup leaves a real value out, and an editor that refuses an unreadable key refuses
   a phone that answered (Android leaves `secure enabled_accessibility_services` at `""`
   once the last service is off). When, and only when, the capture is empty, ask once
   more and let the phone print the proof:

   ```bat
   set "_mark="
   if not defined _val for /f "delims=" %%m in ('adb shell "settings get %_ns% %_key% >/dev/null && echo _OK" 2^>nul') do set "_mark=%%m"
   ```

   A `_mark` starting with `_OK` (compare the first three characters: an older adb ends
   the line in CR) means the key holds `""`, so the restore line is
   `settings put %_ns% %_key% ''`; no `_OK` means the read failed. The phone's shell
   checks the exit status, so this works where adb hands back none (Android 6 and
   older). Read the value itself with `for /f delims^=^ eol^= %%v`: the default
   `eol=;` drops a value that starts with `;`, which would then pass for `""`.

   Not every tool gives you one: `getprop` answers an unset property with an empty
   line, which is exactly what a failed read looks like, so there guard 1 is all you
   have. Check which case you are in before you write the restore line.

   If the restore file is itself a batch file, the value you echo into it becomes code
   there: a `%` in it is consumed when the file runs, and a `"` can turn the rest of the
   line into syntax (pitfall 27) — worse again if the line hands it to a `call`
   (pitfall 53).

3. **Prove the file is real before claiming it exists.** Not `if exist` alone —
   the header may have been written while every value append was blocked (antivirus
   and Controlled Folder Access guard exactly the folders backups live in). Check for
   a line that only a successful capture produces:

   ```bat
   set "_bkok=0"
   if exist "%BAKFILE%" findstr /b /c:"call :do_cmd" "%BAKFILE%" >nul 2>&1 && set "_bkok=1"
   ```

4. **Mark a key captured only after it was.** A "first capture wins" mark
   (`if defined SEEN_%~1 exit /b 0`) is right: undo must restore the original, not the
   previous value. A mark set before the read and never dropped is the bug: a failed first read
   leaves it behind, the retry is skipped, the key never gets a restore line, and the finished
   undo still reports success. Have the capture return 1 when it wrote no restore line, and set
   the mark on success only:

   ```bat
   if defined SEEN_%~1 exit /b 0
   call :capture %~1 && set "SEEN_%~1=1"
   exit /b 0
   ```

   End the capture's success path with an explicit `exit /b 0`: a bare `exit /b` returns the
   errorlevel the last command left, and `&&` then reads a good capture as a failure. Measured
   with a stub phone that is down for the first call and up for the next two: mark first, never
   dropped, 0 restore lines; mark set on success only, 1. The same goes for any done-mark, such
   as a first-run flag: set it after the step, or drop it when the step fails.

5. **One mark per value, when one capture records several.** A routine that records an app's
   two background app-ops and its Doze allowlist entry under one mark cannot drop that mark on
   a partial failure: the retry would read all three again and append a second restore line for
   the two it already had, recorded after the change. An undo file runs top to bottom, so the
   later line wins and puts the changed value back. Mark each value on its own, read only the
   unmarked ones, and return 1 while any is missing. Measured with a stub phone that answered
   the app-ops and not the allowlist, then everything: one restore line per value.
6. **A capture helper borrowed from another screen needs its own setup.** In an ADB front-end, two
   app screens called the app-check screen's capture helper, which wrote its answers into that
   screen's scratch folder. That folder exists only while that screen is open, so from anywhere
   else every read failed with *The system cannot find the path specified*, the helper wrote three
   "did not answer" comments without asking the phone, and the calling screen still said Undo could put
   the exemption back. Give a shared helper its own setup (create its folder, or take it as an
   argument), and have its callers change nothing when it returns "not recorded".

A backup a user *believes* they have is worse than one they know failed: they act
on the belief, and they find out at the moment they can least afford to.

---

## 24. A fixed-name backup is destroyed by the second run

**Symptom.** The undo works once. Run the same action a second time, then restore —
and you get back the *modified* file, not the original. To the user this looks like
the restore silently did nothing, because in effect it copied the change over itself.

**Cause.** Two things that are individually reasonable. The backup lives beside the
file under a fixed name (`hosts.bak`, `app.asar.bak`, `boot.config.bak`), and the
action copies to it unconditionally on every run. The first run saves the pristine
original; the second run saves *what the first run wrote*. If the action is one users
are told to repeat — "re-run this after a Discord update reverts it" — the destructive
path is the documented workflow, not an edge case.

This is the same bug class an idempotence guard already prevents on the registry side
(re-applying a value that is already at the target must skip *before* writing a
backup, or the redundant apply buries the true-original undo). Scripts that learned
that lesson for `reg add` routinely still have it for files.

**Detection.** Grep every backup target for a fixed name and ask one question of each:
*is this action meant to be run twice?* If yes, it is already broken. Check the
restore side too — it commonly prefers the beside-the-file copy, which is precisely the
poisoned one, and a "newest first" fallback picks the most recently poisoned of the
rest.

**Fix.** Split the two jobs the backup was doing.

```bat
rem  BEFORE - one copy, fixed name, unconditional
copy /y "%_HOSTS%" "%_HOSTS%.bak" >nul 2>&1 && set "_hbak=1"

rem  AFTER - write-once pristine original, plus a randomized per-run snapshot
if not exist "%_HOSTS%.bak" copy /y "%_HOSTS%" "%_HOSTS%.bak" >nul 2>&1
copy /y "%_HOSTS%" "!_hbakdoc!" >nul 2>&1 && set "_hbak=1"
if exist "%_HOSTS%.bak" set "_hbak=1"
```

The gate is satisfied by *either*, deliberately: a pristine original already on disk is
a **better** undo than a fresh copy of the current file, not a worse one. Then make the
restore prefer the write-once copy, and if it falls back to the snapshots, take the
**oldest** — the newest is the most recently modified state, which is usually something
this script itself applied.

---

## 25. A generated undo script must restore the important thing first

**Symptom.** The restore ran, the machine crashed or the window was closed part-way,
and afterwards the single thing you most needed back is still not back — even though
most of the script executed.

**Cause.** The generated `.bat` was written in logical order: set all the values, then
activate. That puts the one irreplaceable action last, so any interruption skips
exactly it. And a partial run is not exotic here — these scripts restore machine state,
which is precisely the situation where a machine is already misbehaving. In one real
case the restore of a power scheme crashed during the value writes and never reached
its trailing `powercfg -setactive`, so the user was left on the plan they were trying
to escape.

**Cause, restated as a rule.** Generated undo artifacts have a different failure model
from ordinary scripts. Assume they will be interrupted.

**Detection.** Review rule — no lint can know which line matters most. For each
generator, name the one action whose absence would leave the user worst off (the
activate, the service start, the file put back) and check it is emitted first.

**Fix.** Order by importance, not by data flow, and make it idempotent so the
belt-and-braces repetition is free:

```bat
rem  the plan itself goes back FIRST - a partial run still leaves you on it
powercfg -setactive {scheme}

powercfg -setacvalueindex {scheme} {sub} {setting} {value}
...

rem  again at the end, because changed values only take effect on activation
powercfg -setactive {scheme}
```

While you are writing the generator: emit a comment instead of a guess for anything you
could not capture (a setting the scheme never had explicitly should stay at its
default, not be invented), and make the trailing `pause` conditional
(`if "%~1"=="" pause`) so the file is pleasant to double-click *and* callable from the
tool without blocking a menu.

---

## 28. An accepted-value set stated in more than one place drifts

**Symptom.** A user is told an option does not exist when it does, or is offered one that
gets rejected. Nothing crashes; the tool simply describes itself wrongly - and people
believe the description over the behaviour, because the description is what they can see.

**Cause.** The set of values a feature accepts is almost never written once. A typical
menu-driven script states it in five places: the on-screen help line, the validator, the
**error message** the validator prints, the README table, and the bundled example config.
Adding a value touches the validator and usually the help line, because those sit next to
each other. The error message is a string a few lines further down; the README and the
example file are different files entirely.

Three real instances found in a single review pass, across two projects:

- A compile-mode screen whose help line and validator both listed **six** modes while its
  error message printed **five** - silently dropping the one the README called recommended.
- A preset example documenting three of four accepted values for a registry knob, and
  describing one of the three using *another value's* meaning.
- A preset example still listing three provider names after the validator had gained an
  entirely new form of input.

**Detection.** Whenever you touch any copy of a value set (help line, validator, error
message, README, example config), list the set from the validator and compare every other
copy against it item by item, including files the user didn't mention. A copy that arrives
as text in the conversation counts exactly like a file: a README pasted into the prompt "for
context" is one of the copies, and the easiest one to skip, because nothing sends you to open
it. Never report a copy as correct without that comparison, and when you do call one correct,
show it - the validator's list next to that copy's list - so an unchecked copy cannot pass
for a checked one. To find the copies, grep for the value *set*, not for the key: search a
distinctive member of it - one provider name, one mode - and expect several hits across the
script, the README and any bundled config. Finding fewer places than you changed means you
have not finished. Worth automating where a harness exists: pull the accepted set out of the
validator, pull it out of each place that describes it, and assert the sets are equal.
Lists of what other code writes drift the same way: a cleanup that deletes temp files by
name, a profile that saves "the curated keys", an undo that captures what the screens write. One
audit found two scratch files missing from a cleanup (so `rd` without `/s` left the folder the
README said Exit removes) and seven written keys missing from a profile list; a script that
diffed the write sites against the list found exactly those. Extract both from the source and
assert the first is inside the second, and assert how many write sites you found.
A menu the README enumerates is a value set too: count its items against the menu, one by
one, in the table and in any prose that lists them.

**Fix.** Name the validator as the single source of truth, where the copies live:

```bat
:: The accepted set lives in THREE places - the "Valid modes" line above, the for-loop
:: whitelist, and this error - and they have to say the same thing. This one used to list
:: five of the six. The loop is the source of truth; keep both texts equal to it.
    echo [!] Invalid mode. Use one of: speed, speed-profile, verify, quicken,
    echo     everything, everything-profile.
```

Then reconcile every copy in the same pass, README table and example config included -
exactly as a pitfall row, its reference entry and that file's index all move together. A
tool that lies about its own options is a documentation bug with a user-facing symptom,
which is the kind that gets reported as "it doesn't work".

---

## 62. A confirmation by number acts on whatever has that number now

**Symptom.** The screen says `About to remove: C:\old`. The user answers Y and a different entry
goes; only the "Removed: ..." line afterwards names it.

**Cause.** The list was drawn from one read, the user typed a number against it, and the worker
that acts reads the state again and takes entry N of the new read. Anything that changes the list
in between moves the numbers: an installer rewriting PATH, a second window. It is a check-then-use
race (CWE-367). Measured on a model, a text file standing in for PATH: list
`C:\tools;C:\old;D:\keep`, the user confirms #2, an installer prepends `C:\newinstall`, and the
worker removes `C:\tools`.

**Detection.** Review: a verb that takes a position from the screen (remove #N, disable item N)
beside a worker that re-reads the state before acting. A verb that acts on content is not affected.

**Fix.** The list pass also returns a fingerprint of what it read; the act pass recomputes it and
refuses on a mismatch with its own exit code, and the screen redraws so the user picks again.
Hash the raw value, not the displayed text (pitfall 12):

```powershell
$sg = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::Unicode.GetBytes([string]$raw))).Replace('-','')
if ($mode -eq 'list') { $sg | Out-File -LiteralPath $env:W_SIG -Encoding ASCII; ...; exit 0 }
if (-not $env:W_SIG_IN -or $env:W_SIG_IN -ne $sg) { exit 3 }   # changed, or no fingerprint: refuse
```

A check written `if ($env:W_SIG_IN -and ...)` is skipped when the list pass produced no
fingerprint, and a skipped check is the old bug. Measured on the model: a changed list was
refused with nothing removed; an unchanged list was removed; a missing fingerprint was refused.
On the batch side, exit 3 means "changed": say so, and do not blame elevation.

---

## 99. A delete sweep after `pushd` runs wherever `pushd` left you

**Symptom.** A clean-up routine did `pushd "!dir!"` and then `forfiles /s ... del`. With `dir` empty, a
bare drive (`C:`) or a drive root the sweep ran in the current folder or across the drive (found in a code
review, 2026-10-28).

**Cause.** `pushd ""` succeeds without moving (pitfall 97), `pushd C:` goes to that drive's current folder,
`pushd C:\` to its root, and forfiles deletes relative to wherever it is. A text check of the root
(`if "!dir:~2!"=="\"`) is passed by `C:\Windows\..` and `C:\.`.

**Fix.** Before any `pushd` that precedes a delete: `if not defined dir goto skip`; resolve the path
(`for %%P in ("!dir!") do set "dir=%%~fP"` collapses `.` and `..`); then refuse a bare drive
(`if "!dir:~2!"==""`) and a root (`if "!dir:~2!"=="\"`); keep the age floor and the mask on the forfiles
line, and never `del /s` from a routine that can be handed a folder it did not create.

---
