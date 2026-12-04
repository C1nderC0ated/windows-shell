# Windows administration

Registry, services, scheduled tasks, processes, power and boot configuration, network reset, event logs, elevation, Defender, PATH, CIM, and output that changes with the language. Part of the `batch-pitfalls` catalog; the numbers are the catalog's own.

## Contents

8. [Non-idempotent powercfg / duplicate schemes](#8-non-idempotent-powercfg--duplicate-schemes)
17. [Generated .reg files: escape backslashes and quotes, never strip](#17-generated-reg-files-escape-backslashes-and-quotes-never-strip)
19. [`setx` truncates PATH and flattens `REG_EXPAND_SZ`](#19-setx-truncates-path-and-flattens-reg_expand_sz)
20. [A wrong identifier fails quietly — absent is not success](#20-a-wrong-identifier-fails-quietly--absent-is-not-success)
21. [A CIM namespace is only as good as its worst provider](#21-a-cim-namespace-is-only-as-good-as-its-worst-provider)
26. [Localized command output is not a data source](#26-localized-command-output-is-not-a-data-source)
56. [A `reg query` read with `tokens=1,3` cannot see the value's type](#56-a-reg-query-read-with-tokens13-cannot-see-the-values-type)
59. [Stop a background process by its PID, never by its window title](#59-stop-a-background-process-by-its-pid-never-by-its-window-title)
65. [A scheduled task's helper: quote it inside `/TR`, and keep it where only admins can write](#65-a-scheduled-tasks-helper-quote-it-inside-tr-and-keep-it-where-only-admins-can-write)
66. [A REG_MULTI_SZ needs its own compare and its own backup](#66-a-reg_multi_sz-needs-its-own-compare-and-its-own-backup)
67. [A boot entry is stale by its device and loader, never by its name](#67-a-boot-entry-is-stale-by-its-device-and-loader-never-by-its-name)
68. [Session Manager's start-up list has four kinds of line](#68-session-managers-start-up-list-has-four-kinds-of-line)
81. [`netsh int ip reset` discards hand-tuned TCP/IP values, so save the keys it rewrites first](#81-netsh-int-ip-reset-discards-hand-tuned-tcpip-values-so-save-the-keys-it-rewrites-first)
90. [Controlled Folder Access stops PowerShell's writes, not necessarily cmd's](#90-controlled-folder-access-stops-powershells-writes-not-necessarily-cmds)
103. [`wevtutil el` counts channels, not logs with events](#103-wevtutil-el-counts-channels-not-logs-with-events)
104. [An elevation check that runs only after the script's own relaunch misses an already-elevated window](#104-an-elevation-check-that-runs-only-after-the-scripts-own-relaunch-misses-an-already-elevated-window)
105. [A scheduled-task lookup by name alone hits other vendors' folders](#105-a-scheduled-task-lookup-by-name-alone-hits-other-vendors-folders)
106. [`sc config start= auto` writes plain Automatic over Automatic (Delayed Start)](#106-sc-config-start-auto-writes-plain-automatic-over-automatic-delayed-start)

---

## 8. Non-idempotent powercfg / duplicate schemes

**Symptom.** Every run leaves another orphaned "Ultimate Performance" power plan
behind, and the plan you meant to activate never actually becomes active.

**Cause.** `powercfg -duplicatescheme <src>` with no destination GUID mints a
*new random* GUID each time, while `/setactive` targets a fixed canonical GUID
the clones never have. Result: clones pile up, activation is a silent no-op.

**Detection.** Not static (semantic). Flagged here so you recognise the shape:
any "create then reference by a different id" pair is a smell.

**Fix.** Give the operation a fixed destination GUID so it is idempotent —
running twice is the same as running once:

```bat
:: before
powercfg -duplicatescheme e9a42b02-d5df-448d-aa00-03f14749eb61
powercfg /setactive e9a42b02-d5df-448d-aa00-03f14749eb61

:: after (canonical dest GUID; re-runs are harmless)
powercfg -duplicatescheme e9a42b02-d5df-448d-aa00-03f14749eb61 e9a42b02-d5df-448d-aa00-03f14749eb61
powercfg /setactive e9a42b02-d5df-448d-aa00-03f14749eb61
```

---

## 17. Generated .reg files: escape backslashes and quotes, never strip

**Symptom.** A `.reg` undo file fails to import, or imports with a value whose
quotes vanished — the "backup" restores *different data* than what was there.

**Cause.** REG_SZ data written into a generated `.reg` without escaping. Inside a
`.reg` file the backslash is the escape character, so in string data every `\` must be
written `\\` and every `"` written `\"` — and every path is string data full of
backslashes. Stripping quotes to dodge the problem is silent data loss on restore. An
empty value hits pitfall 13 on top.

**Detection.** Review rule on any routine that writes `"name"="data"` lines.
The escape idiom's odd-looking quoting is recognised by `quote-odd` as
well-formed.

**Fix.** Escape with the substitution idiom, guarded for empty — backslashes **first**,
then quotes:

```bat
:: before  (a quote in !_sd! corrupts the .reg; stripping it corrupts the data)
>>"!_bkp!" echo "!_val!"="!_sd!"

:: after
if defined _sd set "_sd=!_sd:\=\\!"
if defined _sd set "_sd=!_sd:"=\"!"
>>"!_bkp!" echo "!_val!"="!_sd!"
```

The order matters. Measured on `C:\Tools\say "hi".exe`: backslashes then quotes gives
`C:\\Tools\\say \"hi\".exe`, which is right; quotes then backslashes gives
`C:\\Tools\\say \\"hi\\".exe` — the second pass doubles the backslash the first pass put in
front of each quote, so the quote is unescaped again. Value *names* are quoted strings too
and need the same treatment when they can contain either character.

This is the *escape* twin of pitfall 5's *strip* idiom: strip on the way **in**
(sanitising user input), escape on the way **out** (generating files).

---

## 19. `setx` truncates PATH and flattens `REG_EXPAND_SZ`

**Symptom.** A script edits `PATH` with `setx` and it works on the author's test
box. On a real machine, entries vanish — or everything still resolves until
Windows moves a folder, and then nothing does. Both failures land *after* the
write, and `setx` reported success.

**Cause.** Two documented behaviours of `setx`, either of which is fatal for
`PATH`:

- **A 1024-character limit.** Microsoft's `setx` reference is explicit that
  content over 1024 characters is *cropped*, and that the cropped text is what
  gets applied — so a real machine `PATH` (routinely longer) is silently
  destroyed, keeping only the front of it.
- **It expands variable references.** Running `setx` against an existing
  variable "removes any variable references and uses expanded values." A `PATH`
  is normally `REG_EXPAND_SZ` holding `%SystemRoot%`, `%ProgramFiles%` and
  friends; `setx` freezes those to literal absolute paths and downgrades the
  value to `REG_SZ`. Later OS changes stop being reflected.

Reading `%PATH%` from the live environment is the same trap from the other end:
that string is already expanded, and already merged from the machine *and* user
values — write it back to either scope and you have corrupted both.

**Detection.** Review-level. Grep for `setx` in any script that touches `PATH`.
In a harness, assert that no *executable* line invokes it (skip `echo`/`rem`, or
a banner explaining the avoidance will trip the check — see pitfall 12's cousin
in the `batch-testing` skill, "Assert against code, never prose").

**Fix.** Go through the registry, and tell the system afterwards.

```bat
rem  Scope is two distinct keys - never mix them:
rem    machine : HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment
rem    user    : HKCU\Environment

rem  READ raw, so %VAR% survives (reg query returns the unexpanded data):
reg query "HKCU\Environment" /v Path

rem  WRITE keeping the type:
reg add "HKCU\Environment" /v Path /t REG_EXPAND_SZ /d "%_new%" /f
```

Then broadcast `WM_SETTINGCHANGE` so new processes see it without a sign-out —
one embedded PowerShell line, per the env-var hand-off convention:

```
SendMessageTimeout([IntPtr]0xffff, 0x1A, [IntPtr]::Zero, 'Environment', 2, 5000, [ref]$r)
```

`0xffff` = `HWND_BROADCAST`, `0x1A` = `WM_SETTINGCHANGE`. Already-open programs
keep the old value until restarted — say so rather than implying otherwise.

Two more constraints worth building in: back the whole value up before the first
edit (a mangled `PATH` is not something a user can reconstruct), and remember a
cmd variable caps at ~8191 characters, which a legal machine `PATH` can exceed —
so do the string work in the PowerShell worker via an environment variable, not
in a batch variable.

**Comparing entries.** `C:\x` and `C:\x\` are one folder to a PATH search (measured with `cmd`
and `where $PATH:`) but two strings to `-ieq`, `-contains` and a hash key, so an "already in
PATH" check or a dedupe on raw text misses every entry that ends in a backslash - and real PATHs
mix both (4 of 14 machine entries on one PC). Trimming is not the whole fix: `TrimEnd('\')`
turns the drive root `C:\` into `C:`, which is relative to the current directory of that drive
(Microsoft's file-path page calls the mix-up "a common source of bugs that involve Windows file
paths"). Compare through one key function on both sides, and keep a root a root:

```powershell
function IsRoot([string]$x) { $x -match '\A[A-Za-z]:\\+\z' }
function PathKey([string]$x) { if (IsRoot $x) { return $x.Substring(0,2).ToUpperInvariant() + '\' }; $x.TrimEnd('\').ToLowerInvariant() }
$have = @($parts | Where-Object { (PathKey $_) -ceq (PathKey $typed) }).Count -gt 0
# dedupe: $seen[(PathKey $p)], keep the first spelling
```

A typed bare `X:` is better refused than stored.

---

## 20. A wrong identifier fails quietly — absent is not success

**Symptom.** The script says it disabled the scheduled task / blocked the rule /
stopped the service. Nothing changed. Re-running says the same thing.

**Cause.** Many Windows tools take a *name or path you have to get exactly
right*, and returning "no such thing" is not the same as failing loudly:

- `schtasks /Change /TN "..."` needs a task's **full folder path**
  (`\Microsoft\Windows\Application Experience\MareBackup`), not its name. A wrong
  path is an error — but if the call is wrapped in a runner that only counts
  failures when *not* elevated (a deliberate rule, see pitfall 18), an elevated
  run swallows it.
- The same shape appears with service short names, firewall rule groups, and any
  `reg delete` of a key that was never there.

Paths also move between Windows versions. On a Windows 11 24H2 machine (build 26100,
measured) `\...\Application Experience\Microsoft Compatibility Appraiser` no longer exists;
a task named `Microsoft Compatibility Appraiser Exp` runs the same
`compattelrunner.exe -m:appraiser.dll`, and the *Customer Experience Improvement Program*
folder is empty. Four of the five fixed `schtasks /Change /TN` paths in one optimizer had
been failing there unseen, behind an elevated `[OK]`; a lookup by name finds the renamed one.

The deeper problem is that an action against a named thing has **three**
outcomes, not two: *not present here*, *present but not changed*, and *changed*.
Collapsing the first into "done" is pitfall 18 at the identifier level — and it
is worse, because it also hides your own typo.

**Detection.** Review-level, and it is worth being suspicious specifically of
identifiers you could not verify on a live system. If you are transcribing a path
out of another tool, check what that tool actually does — a reference
implementation that matches *by name* is telling you the paths are not stable
enough to hardcode.

**Fix.** Prefer a lookup that resolves the identifier for you, and report all
three outcomes.

```powershell
# BAD: hardcoded path, silent on a typo or a different Windows edition
schtasks /Change /TN "\Microsoft\Windows\...\MareBackup" /Disable

# GOOD: find it wherever it lives, and count what really happened
$found = 0; $ok = 0
foreach ($n in $names) {
  foreach ($t in @(Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue)) {
    $found++
    try { Disable-ScheduledTask -InputObject $t -ErrorAction Stop | Out-Null; $ok++ } catch {}
  }
}
```

Hand `found`/`ok`/`checked` back to the batch and branch on them: `[SKIP]` when
nothing was present (honest — this edition simply doesn't have it), `[FAIL]` when
things were found but none changed (usually elevation), `[OK] n of m` otherwise.
The same applies to firewall work: flipping the rule group Windows already ships
beats inventing a `netsh` rule, because there is no name to get wrong and nothing
to clean up afterwards.

**An empty answer is the hardest case.** After a clear or a delete, the read-back you want is
*nothing*. A transport that has gone away also answers with nothing: a phone that dropped off
adb, a remote query that timed out. Counting that as "cleared" makes every dropped connection
a success. Make the tool prove it is still answering first, and only then count an empty
read-back as cleared. For adb, `adb shell echo MARK` must print `MARK`. A non-empty expected
value does not need this, because a dead link cannot produce it.

**The CIM cmdlets have two empty answers, and `SilentlyContinue` merges them.** A query on one
property, with no wildcard, that matches nothing is a non-terminating error of category
`ObjectNotFound`. A service that is not answering is a `CimException` of another category.
Measured on build 26100 with Windows Firewall stopped: `Get-NetAdapter -Name nosuch`,
`Get-NetIPAddress -IPAddress 203.0.113.250` and `Get-ScheduledTask -TaskName nosuchtask` threw
`ObjectNotFound`; `Get-NetFirewallRule -Group DiagTrack` and `Get-NetFirewallProfile` threw
category `NotSpecified`, `Windows System Error 1753` ("There are no more endpoints available
from the endpoint mapper"). With `-ErrorAction SilentlyContinue` both returned nothing, and one
optimizer printed "this Windows has no DiagTrack rule group" on a PC whose firewall was off. Query
with `Stop` and let only `ObjectNotFound` mean "none":

```powershell
try   { $r = @(Get-NetFirewallRule -Group DiagTrack -ErrorAction Stop) }
catch { if ($_.CategoryInfo.Category -ne 'ObjectNotFound') { 'E 0' | Out-File -LiteralPath $env:TOOL_RES -Encoding ASCII; exit 2 }; $r = @() }
```

Hand "could not look" back as its own result and print a `[FAIL]` that names the service, not a
`[SKIP]`. A wildcard query (`-Name nosuch*`) raises no error when nothing matches but still
throws when the service is down, so `Stop` covers it too. The `Get-ScheduledTask ...
SilentlyContinue` lookup earlier in this entry has the same shape.

**`Get-WinEvent -FilterHashtable` answers a log it may not read as a log without events.**
Measured on 5.1.26100 under a basic-user token (Administrators deny-only, not in Event Log
Readers): `Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624} -MaxEvents 1` raised
`NoMatchingEventsFound`, thrown under `-ErrorAction Stop`, the same error as the readable System
log queried for an Id it never logged, and a hashtable naming Security and System returned the
readable log's events with no error at all. Only the unreadable log is masked:
`Get-WinEvent -LogName Security` threw `UnauthorizedAccessException`, and a missing log in the
hashtable a terminating `EventLogException`. Read with `EventLogReader`, whose constructor throws
`UnauthorizedAccessException` for a log the token may not read and `EventLogNotFoundException` for a
missing one, while `ReadEvent()` returns `$null` when nothing matches, and hand the three back apart:

```powershell
$q = [System.Diagnostics.Eventing.Reader.EventLogQuery]::new('Security', [System.Diagnostics.Eventing.Reader.PathType]::LogName, '*[System[EventID=4624]]')
try   { $r = [System.Diagnostics.Eventing.Reader.EventLogReader]::new($q); $ev = $r.ReadEvent(); $r.Dispose() }
catch [UnauthorizedAccessException] { ... }                                   # could not read
catch [System.Diagnostics.Eventing.Reader.EventLogNotFoundException] { ... }  # no such log
# $null -eq $ev: read, and nothing matched
```

---

## 21. A CIM namespace is only as good as its worst provider

**Symptom.** A PowerShell probe that works on your machine returns nothing on a
user's. Not an error they see — the `catch{}` swallows it and the script reports
whatever the "couldn't tell" default is, forever, on that hardware.

**Cause.** The convenience cmdlets are a façade over a CIM namespace, and some
namespaces **enumerate across every registered provider**. Microsoft's own
`Get-PhysicalDisk` reference says it returns objects "visible across any
available Storage Management Providers" — so a single broken vendor provider
makes *every* cmdlet in `root\Microsoft\Windows\Storage` throw, including raw
`Get-CimInstance MSFT_PhysicalDisk`. OEM laptops ship storage agents and RAID
stacks as standard, so this is a common configuration, not an exotic one.

Observed in the field: on an HP Omen with a healthy NVMe SSD, `Get-Partition`,
`Get-PhysicalDisk` **and** raw `Get-CimInstance MSFT_PhysicalDisk` all failed
with `CimException: "Invalid property"`, while the machine itself was fine.
Every WMI-based fallback failed together, because they share the one broken
dependency — the classic mistake of "adding a fallback" that fails for exactly
the same reason as the primary.

**Detection.** Not lintable, and this is the part worth internalising: **a
cmdlet chain that parses is not a cmdlet chain that binds, and neither is one
that runs.** A static harness proves the text is present; it cannot prove the
call resolves, that a parameter set matches, or that a provider answers. Any
probe that leans on CIM needs a real-machine run — or a path that doesn't need
CIM at all.

**Fix.** Where the OS exposes a direct API for the same fact, prefer it: fewer
dependencies, no provider surface, and usually faster. For SSD-vs-spinning, the
question has a literal API — `IOCTL_STORAGE_QUERY_PROPERTY` with
`StorageDeviceSeekPenaltyProperty`, which is what Windows itself uses:

```powershell
# open the VOLUME with 0 access - query only, no read rights, no elevation needed
$h = [ToolDisk.N]::CreateFile('\\.\C:', 0, 3, [IntPtr]::Zero, 3, 0, [IntPtr]::Zero)
$q = New-Object ToolDisk.SPQ
$q.PropertyId = 7        # StorageDeviceSeekPenaltyProperty
$q.QueryType  = 0        # PropertyStandardQuery
$q.AdditionalParameters = New-Object byte[] 1
$d = New-Object ToolDisk.DSPD
if ([ToolDisk.N]::DeviceIoControl($h, 0x2D1400, [ref]$q, ..., [ref]$d, ..., [ref]$ret, [IntPtr]::Zero)) {
    if ($d.IncursSeekPenalty) { 'hdd' } else { 'ssd' }   # a seek penalty IS the spinning platter
}
```

`STORAGE_PROPERTY_QUERY` and `DEVICE_SEEK_PENALTY_DESCRIPTOR` each marshal to 12
bytes. Keep the CIM route only as a **fallback gated on the primary having
failed**, so it can turn an "unknown" into an answer but never the reverse — and
be honest that a fallback sharing the primary's dependency is not a fallback.

---

## 26. Localized command output is not a data source

**Symptom.** A parser works perfectly on the developer's machine and silently returns
nothing on a user's. Not an error — an empty result, which downstream logic reads as
"there was nothing to capture". The undo file is written, looks plausible, and restores
less than it claims.

**Cause.** The code parses a CLI tool's human-readable output, and that output is
translated. `powercfg /query` prints `Current AC Power Setting Index` in English and
something else entirely under a Russian, German or Japanese install. Same for `sc
query`, `net`, `tasklist` headers, and most of `wmic`. Matching on that wording ties
the feature to one locale, and the failure is quiet because "no lines matched" and
"nothing to report" are indistinguishable.

**Detection.** Search embedded PowerShell and `for /f` loops for English prose in a
match: `findstr /C:"Current"`, `Select-String 'Power Setting'`, `-match 'Running'`.
Anything matching a *word* rather than a symbol, number or GUID is suspect.

**Fix.** Prefer a locale-invariant source, in this order:

1. **The registry.** Power schemes, services, and most Windows settings have registry
   homes whose value names are identical in every language —
   `HKLM\SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes\{guid}\{sub}\{setting}`
   carries `ACSettingIndex` / `DCSettingIndex` regardless of display language.
2. **Structured output.** A cmdlet returning objects, or a tool's `/xml` / `/fo csv`
   mode, beats scraping its default view.
3. **Locale-invariant tokens.** If you must parse text, match GUIDs, numbers, or
   punctuation the translation cannot move — a regex for a GUID shape is safe, a regex
   for "Power Scheme GUID:" is not.

Getting the `{guid}` in that registry path right is its own trap. `powercfg`'s scheme
aliases are named for power *savings*, not performance, so they read backwards:

| Alias | GUID | Plan |
|---|---|---|
| `SCHEME_MIN` | `8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c` | High performance (minimum power savings) |
| `SCHEME_MAX` | `a1841308-3541-4fab-bc81-f71556f20b4a` | Power saver (maximum power savings) |
| `SCHEME_BALANCED` | `381b4222-f694-41f0-9685-ff5bb260df2e` | Balanced |

Verified with `powercfg /aliases` and the built-in plans' `FriendlyName` values under
`HKLM\SYSTEM\CurrentControlSet\Control\Power\User\Default\PowerSchemes\{guid}`. Those
names are resource strings, translated like everything else in this entry; the aliases and
GUIDs are not. Mixing the two up points a backup or a restore at the wrong plan, so check a
mapping with `powercfg /aliases` rather than from memory before "correcting" one.

**Boot configuration is the same case.** `bcdedit /enum` prints its labels from a language
resource (the ru-RU `bcdedit.exe.mui` holds `Идентификатор` and `Описание`), so a parser
keyed on `identifier` or `description` finds nothing on a Russian install. The BCD WMI
provider returns the same data as typed values. From an elevated Windows PowerShell 5.1:

```powershell
$u = Invoke-CimMethod -Namespace root\wmi -ClassName BcdStore -MethodName OpenStore -Arguments @{ File = '' }   # '' = the system store
$o = Invoke-CimMethod -InputObject $u.Store -MethodName OpenObject -Arguments @{ Id = '{fa926493-6f1c-4193-a414-58f0b2456d1e}' }   # {current}
try   { $desc = (Invoke-CimMethod -InputObject $o.Object -MethodName GetElement -Arguments @{ Type = [uint32]0x12000004 }).Element.String }
catch { $desc = $null }     # element not set
```

Three things the obvious route gets wrong, each measured on a scratch store made with
`bcdedit /createstore` (the system store was not opened):

- `([wmiclass]'root\wmi:BcdStore').OpenStore(...)` succeeds, but its `.Store` is a
  `ManagementBaseObject` with no methods: `.Store.OpenObject(...)` fails with "does not
  contain a method named 'OpenObject'". Go through `Invoke-CimMethod`; its results are
  `CimInstance`s that take the next call.
- `GetElement` on an element that is not set **throws** (`CimException`, "A general error
  occurred that is not covered by a more specific error code"; the same for three unset
  types) instead of returning an empty element. Treat a throw as absent.
- `{fa926493-6f1c-4193-a414-58f0b2456d1e}` is the `{current}` alias. Microsoft's TechNet
  Magazine BCD sample (July 2008) passes it to `OpenObject` as the running OS's entry, and
  `bcdedit /create` on it is refused ("You may not use the current boot entry ID for this
  operation"). `0x12000004` is the description element, from the same sample.

The empty `File` is from the `OpenStore` reference (an empty string opens the system store)
and the same sample; the probe used a file path. The provider wants Administrators plus the
Backup and Restore privileges (BCD WMI classes reference); an elevated PowerShell needed
nothing more on the scratch store.

**Prose can also change shape with the value, in one language.** toybox `uptime` (since
Android 7) prints `up 12 min,`, `up  3:45,`, `up 2 days,  3:45,` or `up 1 day, 12 min,` depending
on how long the phone has been up. A `for /f "tokens=3,4,5"` read gave `12 min, 0`,
`3:45, 0 users,`, `2 days, 3:45,` and `1 day, 12`: one shape fits, with no error. Read the number
the text is made from: `/proc/uptime` holds the seconds up, readable by `adb shell`. (The shapes
are from toybox's source, the same from 0.7.0 to current; not run on a phone.)

The related trap is anchoring: `findstr`'s `$` only fires before a CR, so output piped
from a tool that emits bare LF never matches an end-of-line anchor. Same category —
the pattern depends on something environmental you did not check.

**Is this a virtual machine?** The same rule: the firmware's system, board and BIOS strings
sit in `HKLM\HARDWARE\DESCRIPTION\System\BIOS` (`SystemManufacturer`, `SystemProductName`,
`BIOSVendor`, `BaseBoardProduct`), identical in every locale, and every hypervisor names itself
there: `QEMU` (also `Standard PC (Q35 + ICH9, 2009)` with `SeaBIOS`), `VMware`, `innotek GmbH` /
`VirtualBox`, `Microsoft Corporation` + `Virtual Machine` (Hyper-V, Azure), `Xen` + `HVM domU`,
`Parallels`, `Amazon EC2`, `Google Compute Engine`, `Apple Virtualization Generic Platform`. One
`reg query` of the key into a file and `findstr /I /C:` per word; match Xen by `HVM domU`, since a
real model name can contain the three letters, and start from `unknown` so a failed read is never
reported as "not a VM". The tempting shortcut, `Win32_ComputerSystem.HypervisorPresent`, is true on
a physical host as well once Hyper-V, WSL 2, Credential Guard or core isolation is on, so it says
"a hypervisor is involved", not "this is a guest". A tweaker can ask "proceed?" from this at startup
(one harness runs the probe on seven dumps, a Lenovo with `Xenon` and `Xeon` in its names among them).

---

## 56. A `reg query` read with `tokens=1,3` cannot see the value's type

**Symptom.** A gate meant for "the DWORD is 1" also fires for a REG_SZ that holds `0x1`, or
for a REG_QWORD 1, and writes or advises on a value the code never understood. A REG_SZ with
a space in it is read as its first word only.

**Cause.** `reg query` prints `name  type  data`, and the usual parse keeps tokens 1 and 3:

```bat
for /f "tokens=1,3" %%a in ('reg query "%KEY%" /v Flags 2^>nul') do if /i "%%a"=="Flags" set "v=%%b"
```

Token 2, the type, is thrown away, so nothing downstream can tell a number from text that
looks like one. Measured on build 26100 against `HKCU\Control Panel\Accessibility\StickyKeys`,
whose `Flags` is a REG_SZ holding `506`: `tokens=1,3` gives `506` and no type; `tokens=1-3`
gives `REG_SZ` and `506`. A tweak tool that compares the result with `0x1`, or feeds it to
`set /a`, treats the string as the number.

**Detection.** Review rule: a `tokens=1,3` (or bare `tokens=3`) parse of `reg query` output
whose result gates a write or an advisory.

**Fix.** Read the type too and require it; take the rest of the line as the data when text is
expected:

```bat
set "v="
for /f "tokens=1-3" %%a in ('reg query "%KEY%" /v Mode 2^>nul') do if /i "%%a"=="Mode" if /i "%%b"=="REG_DWORD" set "v=%%c"
if /i not "!v!"=="0x1" goto :eof

:: text: name, type, then everything after them
for /f "tokens=1,2,*" %%a in ('reg query "%KEY%" /v Text 2^>nul') do if /i "%%a"=="Text" if /i "%%b"=="REG_SZ" set "t=%%c"
```

A test that fakes the `reg query` answer should include a REG_SZ `0x1` and a REG_QWORD `0x1`:
a string case holding `1` passes a type-blind gate anyway, because `1` is not `0x1`.

---

## 59. Stop a background process by its PID, never by its window title

**Symptom.** "Press Q to stop recording" closes the user's whole Windows Terminal window,
every tab in it, or stops nothing while the background job keeps writing.

**Cause.** `taskkill /fi "WINDOWTITLE eq ..."` matches the process that owns a window with that
title. In a classic console window that is the cmd.exe, which is why it passes testing. Under
Windows Terminal it is not. Measured on build 26100: a cmd started with
`wt.exe -w new new-tab --title T cmd /d /c "ping ..."`, then a read-only
`tasklist /v /fi "WINDOWTITLE eq T*"`, matched **WindowsTerminal.exe**; the hosted cmd.exe and
PING.EXE showed the title `N/A`. A `taskkill /t /f` with that filter targets the terminal,
and the job is not matched at all.

**Detection.** Review rule: any `taskkill` or `tasklist` with a `WINDOWTITLE` filter that is
meant to find a job the script started.

**Fix.** Keep the PID from the start, and before stopping it check that the PID still belongs
to the program you started, since Windows reuses a PID once its process has exited:

```bat
powershell -NoProfile -Command "$p = Start-Process -FilePath $env:JOB_EXE -ArgumentList $env:JOB_ARGS -WindowStyle Hidden -PassThru -RedirectStandardOutput $env:JOB_OUT; [IO.File]::WriteAllText($env:JOB_PIDFILE, [string]$p.Id)" <nul
set /p pid=<"%JOB_PIDFILE%"

:: later: stop it only while that PID is still adb.exe (pitfall 58 for why the output is read)
tasklist /fi "PID eq !pid!" /fi "IMAGENAME eq adb.exe" /nh <nul >"%TEMP%\alive.txt" 2>nul
findstr /i /c:"adb.exe" "%TEMP%\alive.txt" >nul && taskkill /pid !pid! /f >nul 2>&1
```

Validate the PID file's content as digits before using it: anything can write that file.
Keep the file in a fixed place, so a run started after the window was closed can find and stop
a job that was left running.

---

## 65. A scheduled task's helper: quote it inside `/TR`, and keep it where only admins can write

**Symptom.** Two failures that show nothing at install time. `schtasks /Create` prints SUCCESS and
the task never does its job; it began the day a helper moved from `C:\ProgramData\Tool` to
`C:\Program Files\Tool`. The other shows nothing until someone uses it: a highest-privilege logon
task (`/RL HIGHEST`, or `/RU SYSTEM`) runs an exe from a folder a standard user can write.

**Cause: the space.** `/TR` is one string, and `schtasks` splits it into a program and its
arguments itself. Its own help (`schtasks /create /?`) says a path with spaces needs two sets of
quotes, one for CMD.EXE and one for SchTasks.exe, the inner set being single quotes or `\"`. It
does not check that the file exists, so the create still succeeds. Microsoft's web page for
`schtasks /create` prints `/tr c:\program files\corpapps\myapp.exe` unquoted in its remote
examples; do not copy it. Measured: `/TR "\"C:\Program Files\Tool\x.exe\" --res 5000"` reaches
schtasks as one argument, `"C:\Program Files\Tool\x.exe" --res 5000`, also for
`Program Files (x86)`. The unquoted form arrives as one argument too, so no command-line test can
show the difference: the cut happens inside schtasks (not reproduced, because creating the bad
task changes the machine). `\"` is the C runtime's escape, not cmd's: the end of pitfall 6 says
what a `)` or `&` in that path does.

**Cause: the folder.** The default ACL of `C:\ProgramData`, measured with `icacls` on build 26100:

```
BUILTIN\Users:(OI)(CI)(RX)
BUILTIN\Users:(CI)(WD,AD,WEA,WA)      add files and subfolders
CREATOR OWNER:(OI)(CI)(IO)(F)         whoever creates an item owns it, full control
```

Any user, or malware running as one, can create `C:\ProgramData\Tool` before the admin does. The
script's `if not exist ... md` then reuses it and copies the exe into a folder the squatter owns,
and the task runs the replacement elevated at the next logon. A folder the admin creates there
inherits the `Users:(CI)(WD,AD,...)` line, so a user can drop a DLL beside the exe; the
application's own folder is searched before the system folder, which Microsoft's DLL security page
calls a local privilege elevation risk for an app run with administrator privileges.
`C:\Program Files` gives Users `(RX)` only. Derived from the ACL and Microsoft's documentation;
not exploited.

**Detection.** Review rule. For every `schtasks /Create` (and `sc create`), follow the exe path back
to its folder through any variable: `%ProgramData%`, `%PUBLIC%`, `%TEMP%`, a profile folder or the
script's own folder is wrong for an elevated task, and a path that can hold a space must start with
`\"`. Pin the `set` line and the `/TR` text in a project test. After a real install, read the task
back and run it once:

```powershell
(Get-ScheduledTask -TaskName 'Tool').Actions | Format-List Execute, Arguments   # Execute = C:\Program is the cut
```

**Fix.**

```bat
:: the exe lives where only administrators can write
set "_DIR=%ProgramFiles%\Tool"
:: the exe, and only the exe, in \"; the whole value in ordinary quotes
schtasks /Create /F /TN "Tool" /SC ONLOGON /RL HIGHEST /TR "\"%_DIR%\x.exe\" --res %_res%"
```

Moving an installed tool: recreate the task with `/F`, delete the old copy, and let the remove
routine look in both homes. Under a 32-bit cmd `%ProgramFiles%` is `C:\Program Files (x86)`;
`%ProgramW6432%` names the 64-bit folder under any cmd. From PowerShell the question does not
arise: `New-ScheduledTaskAction -Execute $exe -Argument '--res 5000'` keeps the path in its own
field.

---

## 66. A REG_MULTI_SZ needs its own compare and its own backup

**Symptom.** A per-value registry wrapper that compares and backs up REG_DWORD and REG_SZ writes a
REG_MULTI_SZ fine, but its "already set" skip never fires (every run backs up and rewrites), and
the `.reg` backup it leaves holds only `; original value was REG_MULTI_SZ = ... not
auto-restorable`: the undo of the one value whose shape matters most (`BootExecute`, a service's
`DependOnService`) is a comment.

**Cause.** `reg query` prints the strings on one line joined by the two characters `\0`;
`reg add /t REG_MULTI_SZ /d` takes them in the same notation, and nothing else in the data is
special - `\??\C:` and even `\\` arrive as typed (measured on build 26100 under a throwaway HKCU
key). A `.reg` file stores the value as `hex(7)`: the strings in UTF-16LE, `00,00` after each and
one more pair at the end, which a batch `echo` cannot build from `reg query`'s text: that text
cannot show an empty string, nor how many terminators the stored value has (this PC's
`BootExecute` is 40 bytes with a single terminator; the canonical form is 42).

**Detection.** Review: a wrapper whose type switch names REG_DWORD and REG_SZ only, called with
REG_MULTI_SZ; a backup line beginning `; original value was REG_MULTI_SZ`.

**Fix.** Compare the `\0`-joined text as the call site passes it (the same notation, so a plain
string compare), and let a PowerShell line read the value from the registry and append the
hex(7) line - 25 bytes a line, `\` continuation, two-space indent, as regedit exports it:

```powershell
$v=@((Get-ItemProperty -LiteralPath ('Registry::'+$k) -Name $n).$n)
$b=New-Object System.Collections.Generic.List[byte]
foreach($s in $v){ $b.AddRange([Text.Encoding]::Unicode.GetBytes([string]$s)); $b.Add(0); $b.Add(0) }
$b.Add(0); $b.Add(0)      # the canonical double terminator, which reg add writes too
```

Measured: a hex(7) value on one 293-character line imports with `reg import` as well, and a
restore from this backup matches what `reg add` would have written. Keep the wrapper's "fewer
than four lines is no backup" refusal: a worker that writes nothing leaves the header alone.
Harness side: that `powershell` line now sits in every driver that slices the wrapper, so the
runner refuses the driver until the line is stubbed to a marker (one harness learned it that way).

---

## 67. A boot entry is stale by its device and loader, never by its name

**Symptom.** *Choose an operating system* appears at every start after a failed upgrade, a deleted
partition or a removed second Windows. A tool that lists `bcdedit /enum` and deletes by description
deletes the wrong entry - or, on a Russian Windows, nothing (pitfall 26).

**Cause.** The store holds more than the menu. On a healthy single-boot PC the loader type
(`0x10200003`) returned three objects - the running Windows, WinRE on a ramdisk, and a `DebugTool`
entry whose `SecConfig.efi` is not on the ESP - while the boot manager's DisplayOrder held one.
Judged by "does its file exist", two normal objects look stale.

**Fix.** Through the WMI provider (`root\wmi` `BcdStore`, the `Invoke-CimMethod` chain of pitfall
26): open `{bootmgr}` by its GUID `{9dea862c-5cdd-4e70-acc1-f32b344d4795}` and judge only the ids
in its DisplayOrder (`0x24000001`); resolve `{current}` through its alias GUID
`{fa926493-6f1c-4193-a414-58f0b2456d1e}` and never judge the running entry; read Timeout
`0x25000004`, DisplayBootMenu `0x26000020` (the text-mode menu, forced whatever the entry count),
DefaultObject `0x23000003` and BootSequence `0x24000002` - a one-time boot order is a queued
action of its own. Per entry read ApplicationDevice `0x11000001` and ApplicationPath
`0x12000002`. A `BcdDevicePartitionData.Path` is an NT path such as `\Device\HarddiskVolume3`, and

```powershell
[IO.File]::Exists('\\?\GLOBALROOT' + $dev.Path + $loaderPath)
```

tests the loader with no P/Invoke (measured in powershell.exe 5.1: True for `winload.efi`, False
for a missing file and for `HarddiskVolume99`). `BcdDeviceUnknownData` is Microsoft's documented
answer for a disk that is not present; a ramdisk comes back as `BcdDeviceFileData`, so anything
that is not a partition is "cannot judge" and is kept, and so is a root that exists but cannot be
listed (a locked BitLocker volume). A path under `$WINDOWS.~BT` is Setup's leftover whatever is
there. `GetElement` on an absent element throws (`CimException`, HRESULT `0xd0000225`), so wrap
each read; `OpenStore` without administrator rights returns `ReturnValue` False and a null
`Store`, no exception, so test both. Before any change `bcdedit /export`; re-point a stale default
with `bcdedit /default {current}` before `/delete`; `/delete {guid}` removes the entry from the
display order itself (`/cleanup` is the default); Microsoft warns that BitLocker may ask for its
key after a store change. What `bcdedit /timeout 0` does with two or more entries is not in
Microsoft's documentation (third-party pages say the menu is skipped), so the screen says
"normally".

---

## 68. Session Manager's start-up list has four kinds of line

**Symptom.** A disk check "scheduled for the next start" runs at every start, or a tool cancels it
by deleting `autocheck autochk *` - after which dirty volumes are never checked again (Microsoft:
do not delete that line).

**Cause.** `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\BootExecute` (REG_MULTI_SZ) is
what smss runs before Win32 exists, and four shapes share it: the default `autocheck autochk *`
(chkntfs also writes `autocheck autochk /q /v *`); a queued check - `autocheck autochk /p \??\C:`
from `chkdsk /f`, `/r \??\C:` from `/r`, `/m \??\C:` from `chkntfs /c`, Windows NT's `/m:D`, and the
Server-2003-era `autocheck autochk * /p \??\C:` with the asterisk kept; an exclusion
`autocheck autochk /k:C /k:D *` (`chkntfs /x`, a setting, not a queue); and other native images,
with or without the `autocheck` prefix, named without `.exe` (`PDBoot.exe autocheck autochk *`,
`autocheck sdnclean64.exe`), which smss skips with *Program not found* once the file has left
System32. The Windows 10/11 strings come from the sources' captures and the binaries' format
strings; a live `chkdsk`-written line was not captured, because scheduling one is a write.

**Fix.** Classify by shape, not by position: a `\??\` volume or a `/p`, `/r` or `/m` switch is
queued; `/k:` is an exclusion, kept; anything else ending in `*` is the default, kept and counted
as present; another program is kept when `System32\<name>[.exe]` exists. Rewrite through the
backed-up wrapper (pitfall 66), put the default back when it was missing, and test the switches
with substitutions - `if not "!_sap: /p=!"=="!_sap!"` on a copy padded with spaces - because a
plain `for %%t in (!args!)` reads the `*` as a file wildcard (pitfall 60). The dirty bit is a
separate thing: `Win32_Volume.DirtyBitSet` says which volume autochk checks whatever the list
holds, and only a completed chkdsk clears it, so a tool reports it and never "removes" it.

---

## 81. `netsh int ip reset` discards hand-tuned TCP/IP values, so save the keys it rewrites first

**Symptom.** After a "reset network stack" option, values set by hand - `MaxUserPort`,
`TcpTimedWaitDelay`, `DefaultTTL`, per-adapter `TcpAckFrequency` / `TCPNoDelay`, static IP settings
- are gone, and nothing saved them. Users who tune TCP with other tools find their setup undone.

**Cause.** Microsoft documents that `netsh int ip reset` overwrites
`HKLM\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters` and `...\DHCP\Parameters`, which "has the
same effect as removing and reinstalling TCP/IP". The per-adapter values live under
`Tcpip\Parameters\Interfaces`, so they go too. `netsh winsock reset` cannot be undone at all.

**Fix.** Before the reset, `reg export` both keys into the backup folder under a per-run stamp, check
each by its exit code and by the file, and refuse the reset if either is missing. Add
`netsh -c interface dump`, as Microsoft's troubleshooting guide does; it also records MTU and
addresses for `netsh -f`. Say on screen that a `.reg` brings back the whole key, including what the
reset was meant to clear. Measured on one PC: the Tcpip export held `MaxUserPort`,
`TcpTimedWaitDelay`, `DefaultTTL` and the Nagle values of five interfaces, and the dump held both
adapters' MTU.

---

## 90. Controlled Folder Access stops PowerShell's writes, not necessarily cmd's

**Symptom.** With Controlled Folder Access on and the backup folder in Documents, cmd's `>`
redirects (per-value `.reg` backups) can land while every undo file a PowerShell worker writes is
missing, and each warning names no cause.

**Cause.** Microsoft's Controlled Folder Access overview: script engines like PowerShell are not
trusted by it, and only an allowed-app entry lets them write to a protected folder. It trusts most
other apps by prevalence and reputation; whether `cmd.exe` is among them is not documented. Not
measured here (Defender was not running).

**Fix.** When a PowerShell-written file did not land, check whether cmd can still write there
(`break>` a probe file, then delete it). If it can, name Controlled Folder Access and the
allowed-app setting (Windows Security > Ransomware protection) in the warning. If it cannot, the
folder itself is the problem, and the usual message stands.

---

## 103. `wevtutil el` counts channels, not logs with events

**Symptom.** "Cleared 1199 event logs, 2 skipped" on every run, a number that never changes: the count
is of channel names, and the two "skipped" are the same two protected channels each time.

**Cause.** Windows 11 lists about 1,200 channels (1,201 measured); `Get-WinEvent -ListLog *` sees 490 of
them without `-Force`; 84 held records. `Microsoft-Windows-LiveId/Operational` and `/Analytic` refuse
`wevtutil cl` even for an administrator, as do enabled Analytic and Debug channels.

**Fix.** Report "cleared X of Y channels (Z held records)" and name the refused channels (the first
few, then "..."); count names only for the total.

---

## 104. An elevation check that runs only after the script's own relaunch misses an already-elevated window

**Symptom.** A script's other-account check compared SIDs only when the relaunch had passed `/elevated:<SID>`. A
window started with "Run as administrator", or from an elevated prompt, skipped the check, so a standard
user who typed an administrator's password got every HKCU change written to the administrator's profile
(found in a review, 2026-10-28).

**Cause.** The relaunch argument was the only place the pre-elevation identity was captured.

**Fix.** When elevated with no relaunch argument and not from the command line, take the owner SID of
this session's `explorer.exe` (`Get-CimInstance Win32_Process` filtered by the process's own `SessionId`,
then `GetOwnerSid`) and compare it with the current SID; skip quietly when Explorer is absent.

---

## 105. A scheduled-task lookup by name alone hits other vendors' folders

**Symptom.** `Get-ScheduledTask -TaskName Consolidator` (and `schtasks /TN Consolidator`) return every
task of that name. In a test with a same-named task in another vendor's folder, a telemetry worker
disabled that task too, and the undo file re-enabled it (found in a review, 2026-10-28).

**Cause.** Task names are unique per folder, not per machine.

**Fix.** Look tasks up by path and name (`-TaskPath '\Microsoft\Windows\...\' -TaskName X`, or filter
`TaskPath -like '\Microsoft\Windows\*'`), write the full path into the undo file, and let it note a
same-named task elsewhere as left alone.

---

## 106. `sc config start= auto` writes plain Automatic over Automatic (Delayed Start)

**Symptom.** An undo file that restores a service with `sc config X start= auto` turns a delayed-start
service into plain Automatic, so it starts earlier at boot than it did before the tool ran.

**Cause.** Delayed start is `Start=2` plus `DelayedAutostart=1` under the service key; `start= auto`
sets plain Automatic. The capture that wrote the undo file only looked at `Start`.

**Fix.** Map `Start=2` with `DelayedAutostart=1` to `start= delayed-auto` in the undo file. On a stock
Windows 11 24H2 DiagTrack is plain Automatic (checked), so do not claim the delayed case is the common
one; it matters for any delayed service in the list.

---
