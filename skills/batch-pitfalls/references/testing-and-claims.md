# Test environments and claims

Tools a test shell puts first on PATH, drivers built from fixed lists, and what makes a claim documented. Part of the `batch-pitfalls` catalog; the numbers are the catalog's own.

## Contents

73. [A GNU namesake ahead of System32 turns `find /c /v ""` into a walk of the drive](#73-a-gnu-namesake-ahead-of-system32-turns-find-c-v--into-a-walk-of-the-drive)
102. [A driver built from a fixed list of routine bodies breaks when the routine gains a helper](#102-a-driver-built-from-a-fixed-list-of-routine-bodies-breaks-when-the-routine-gains-a-helper)
107. [A "documented" claim must point at the sentence](#107-a-documented-claim-must-point-at-the-sentence)
126. [A runner that ignores Ctrl+C hands that to the batch and everything it starts](#126-a-runner-that-ignores-ctrlc-hands-that-to-the-batch-and-everything-it-starts)

---

## 73. A GNU namesake ahead of System32 turns `find /c /v ""` into a walk of the drive

**Symptom.** A routine, or a harness driver that runs it, never finishes, with no error; killed, it
leaves a `find.exe` busy for minutes. It happens on one machine or from one shell only.

**Cause** (measured on 2026-10-11, Git for Windows 2.x, findutils 4.10). Git Bash and MSYS put their
`usr\bin` ahead of `System32`, and every child inherits that PATH: a harness started from such a shell
hands its child `cmd` a `find` that is GNU findutils, which reads `find /c /v ""` as "search the
directory `/c`", the C: drive, and walks all of it. `sort` and `timeout` are GNU there too and fail
fast with an option error; `find` is the one that hangs. Git for Windows' default install puts only
`Git\cmd` on PATH, so most users never see it; a developer's shell, or a harness launched from an
agent's Bash tool, does. It looked like two tests hanging on a machine, with the previous day's files
as well, until the drivers were replayed at their original paths with `echo on`.

**Fix.** A test runner that spawns `cmd` sets the child's PATH to `%SystemRoot%\System32;` plus the
rest, whatever shell started it (one line on the ProcessStartInfo). A rig sets PATH to the stub
folder, `%SystemRoot%\System32` and `%SystemRoot%\System32\WindowsPowerShell\v1.0` (where
`powershell.exe` 5.1 lives; PowerShell 7's folder has no `powershell.exe`) only. Both also remove
`PSModulePath` from the child's environment (`$psi.EnvironmentVariables.Remove('PSModulePath')`
next to the PATH line): started from PowerShell 7, or run under `pwsh`, a runner hands 7's module
folders on through `cmd`, and the batch's `powershell` 5.1 then loses part of its commands, the
Security cmdlets and `Get-FileHash` among them (Microsoft Learn, about_PSModulePath; pitfall 114).
In a tool meant for other people's PCs, one line at startup settles the PATH for every
command at once - `set "PATH=%SystemRoot%\System32;%PATH%"` while delayed expansion is off, or with
late reads once it is on - for the tool's own process only, never `setx`; a harness test can pin the
line, its place and a run of it. And a replay of a stalled driver needs its folder back at the
original path: moved, the routine takes an early error exit and the stall is not reproduced.

---

## 102. A driver built from a fixed list of routine bodies breaks when the routine gains a helper

**Symptom.** A test built a `:LeftoverCheck` driver from `$labels = @('LeftoverCheck', '_lcBcd', ...)`.
After `call :_lcOwnedScan` was added to the routine the driver died with "cannot find the batch label
specified - _lcOwnedScan", in the master and in every sandbox copy of the harness (2026-10-28).

**Cause.** The driver copies only the bodies it was told about; a new `call` inside one of them has no
target in the driver file.

**Fix.** When a routine gains a `call`, extend every driver list that includes that routine the same day
and give the new worker line its swap rule (`if ($s.Contains('$env:TOOL_LCO_RES')) { $drvBody += 'rem
skipped in this driver'; continue }`). Have the test assert, before it runs, that every `call :X` in the
collected bodies has its label in the list, so the next miss names itself. Patch every sandbox copy of
the harness at once, or each agent "fixes" it differently. A driver that rewrites `set /p`
into `set "var=!TOOL_ANS!"` can miss a label a second way. Y then runs the real `call`. If that
label was not copied, cmd writes `The system cannot find the batch label specified` on stderr
and still exits 0. A harness that treats stderr as a failure reports the driver as failed.
Stub the missing label (`:LeftoverSave` then `goto :eof`) when the slice calls it and does not
contain it. Measured 2026-10-30 on a leftover check's save question.

---

## 107. A "documented" claim must point at the sentence

**Symptom.** A verdict said Microsoft documents that a missing `SystemResponsiveness` value stops MMCSS.
The page says nothing of the kind, and the verdict had to be withdrawn in review (2026-10-28).

**Cause.** A confident memory of a page stood in for the page.

**Fix.** When a documentation claim decides an edge case, fetch the page and quote the line in the note.
Otherwise write "not documented; measured by <tool> only" and treat it as a measurement, with the
measurement's limits.

---

## 126. A runner that ignores Ctrl+C hands that to the batch and everything it starts

**Symptom.** Under a test harness, an agent's shell or a CI job, Ctrl+C does nothing to the script
under test: the program it started runs to its end, no `^C` shows, and cmd never asks *Terminate
batch job (Y/N)?*. A test of the script's Ctrl+C path then passes or fails for a reason that is
not in the script, and the same script stops at once in a console the user opened.

**Cause.** Ignoring Ctrl+C is an attribute that a process hands to its children.
`SetConsoleCtrlHandler(NULL, TRUE)` sets it, and a process created with
`CREATE_NEW_PROCESS_GROUP` starts with it set; Ctrl+Break is not covered (Microsoft Learn,
SetConsoleCtrlHandler, "Parameters", and CreateProcess, "Remarks"). cmd keeps what it was handed
and passes it on. Measured on cmd 10.0.26100 in a pseudoconsole, with a launcher that started
`cmd /d /c` on a batch running `ping -n 6`:

| The launcher | Ctrl+C key | generated Ctrl+C | generated Ctrl+Break |
|---|---|---|---|
| called `SetConsoleCtrlHandler(NULL, FALSE)` first | `ping` ended and the question came | the same | not run |
| called `SetConsoleCtrlHandler(NULL, TRUE)` first | nothing: `ping` ran its five seconds, no question | nothing | the question came, once `ping` had ended by itself |
| used `CREATE_NEW_PROCESS_GROUP` | nothing | nothing | not run |

**Detection.** Review rule: a Ctrl+C test with no control case in the same setup, and a host that
starts the script under test from a process that ignores Ctrl+C or with a new process group. No
static check sees it: the batch is the same either way, and what started it decides.

**Fix.** Prove the delivery first: in the same setup, a batch with a long `ping` and nothing else
must show `^C` and the question before any other Ctrl+C result counts. A host of your own calls
`SetConsoleCtrlHandler(NULL, FALSE)` before it starts the child, which restores normal handling
(the same page), and starts it without `CREATE_NEW_PROCESS_GROUP`. Send the key the way a terminal
does, as byte 3 into a pseudoconsole: a generated Ctrl+C leaves a waiting `set /p` reading
([console-animation.md](../../embedded-powershell/references/console-animation.md#testing-it)).
Where the question comes once the key arrives is pitfall 125.

---
