# adb and Android

What adb and fastboot exit codes mean (and why an exit 0 from any tool, tasklist and restore points included, means only that it answered), state that belongs to one device, packages per user, wireless pairing by QR code, and the UDP behind it. Part of the `batch-pitfalls` catalog; the numbers are the catalog's own.

## Contents

58. [A tool's exit 0 means it answered, not that it worked](#58-a-tools-exit-0-means-it-answered-not-that-it-worked)
63. [Session state belongs to one target, so it has to know which](#63-session-state-belongs-to-one-target-so-it-has-to-know-which)
69. [On Android, "installed" is per user, and a dump lists a system app twice](#69-on-android-installed-is-per-user-and-a-dump-lists-a-system-app-twice)
70. [Wireless debugging's QR pairing is a protocol; the picture only starts it](#70-wireless-debuggings-qr-pairing-is-a-protocol-the-picture-only-starts-it)
82. [A Windows UDP socket fails its next receive after an ICMP port unreachable](#82-a-windows-udp-socket-fails-its-next-receive-after-an-icmp-port-unreachable)

---

## 58. A tool's exit 0 means it answered, not that it worked

**Symptom.** A Wi-Fi step prints "You can unplug the cable now" after the connect failed. A
sideload screen reports success for a package recovery refused. A watchdog decides a process
is running when it is long gone. Each one gates on `&&`, `||` or `if errorlevel`, and each
tool returned 0.

**Cause.** These tools return 0 once they have delivered an answer, whatever the answer says:

| Command | Exit 0 also when | Decide on |
|---|---|---|
| `adb connect host:port` | refused, timed out, failed to authenticate, name not resolved | a line starting `connected to ` or `already connected to ` |
| `adb reboot <mode>` | the phone printed a refusal | `adb devices` showing the new state |
| `adb sideload file.zip` (Android 10+ recovery) | the install failed | the build fingerprint before and after |
| `adb mdns services` | nothing found, or discovery disabled | the list itself; empty means "not yet" |
| `adb mdns check` | the mDNS daemon is unavailable (`ERROR: ...` on stdout) | a line starting `mdns daemon version` |
| `adb pair host:port code` before 34.0.5 | the pairing failed (`Failed: ...` on stdout); 34.0.5+ exits 1 with a generic `protocol fault` | a line starting `Successfully paired to `; give the code on the command line and add `<nul`, since a missing code is prompted for on stdin |
| `fastboot getvar <name>` | the bootloader answered `FAILED` | a `<name>: <value>` line (on stderr) |
| `tasklist /fi ...` | nothing matched (the `INFO:` line goes to stdout, localised) | the image name or PID in the output |
| `SRSetRestorePoint`, WMI `CreateRestorePoint` | Windows skipped the point because one was made in the last 24 hours, the default (Microsoft: the function returns TRUE) | the newest restore point's sequence number, read before and after |

The adb rows are from the platform-tools 35.0.2 source: the server answers OKAY plus text for
every `connect` outcome, and recovery's sideload service says in a comment that it sends
`DONEDONE` regardless of the install result. `fastboot` prints `FAILED (...)` for a getvar it
could not read and carries on. The `tasklist` row was measured on build 26100: no match, exit
0, 64 bytes on stdout, nothing on stderr.

`Checkpoint-Computer` is documented to raise an error for the skipped point; compare the numbers
whichever way it reports. A restore-point step has a second trap: `Enable-ComputerRestore`, run
first so a point can be made, "turns on the System Restore feature" for the drive, a persistent
setting the user may have switched off on purpose. Read the state first, say it before the Y/N,
and log it. Reading can fail too: with the shadow-copy services disabled, `Get-ComputerRestorePoint`
throws "the service cannot be started because it is disabled" (measured), so give "could not
tell" its own branch.

Microsoft documents no cmdlet or WMI property that says whether protection is on for one drive.
What System Properties keeps is a registry value: the multi-string
`HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SPP\Clients\{09F7EDC5-294E-4180-AF6A-FB0E6A0E9513}`
lists the protected volumes as `\\?\Volume{guid}\:...`. On the machine this was written on it
listed C:'s volume (`Win32_Volume.DeviceID`) while protection was on, and community guides
describe the same value; it is undocumented, so a failed read must stay "could not tell", never
"off". Ask the question after the change's own Y/N, so declining the change cannot leave a
restore point and protection switched on.

**Detection.** Review rule: an `&&`, `||` or `if errorlevel` right after one of these, or a
success message printed with no check of what the tool said. Before trusting any tool's exit
code, look up what it returns on failure; "the command ran" and "the thing happened" are
different answers.

**Fix.** Capture the output and match the tool's own success line. adb and fastboot do not
translate their messages; for a Windows tool, match something that is the same in every
language, such as the image name (pitfall 26):

```bat
adb connect !ip! <nul >"%TEMP%\connect.txt" 2>&1
findstr /b /c:"connected to " /c:"already connected to " "%TEMP%\connect.txt" >nul || goto connect_failed

tasklist /fi "PID eq !pid!" /fi "IMAGENAME eq adb.exe" /nh <nul >"%TEMP%\alive.txt" 2>nul
findstr /i /c:"adb.exe" "%TEMP%\alive.txt" >nul || goto not_running
```

Where the tool cannot know the result (sideload), read the effect afterwards, and say plainly
when it cannot be known.

**The reverse: an error from a step that worked.** `Clear-RecycleBin` in Windows PowerShell 5.1
calls `SHEmptyRecycleBin`, which reports through its HRESULT (Microsoft), and then reads
`Marshal.GetLastWin32Error()` through a P/Invoke declared without `SetLastError`. A code left by
an earlier call comes out as *The system cannot find the path specified*
(`FailedToClearRecycleBin`). PowerShell issue #6743 reports it on the first `-Force` call in a new
session, whether the bin held anything or not; PowerShell 7 fixed it (PR #10909), and the 5.1 in
Windows 11 build 26100 (5.1.26100.9444) still has it, read from the cmdlet's IL without running
it. A batch tool starts a new `powershell` for each step, so the step can report a failure after
it emptied the bin, and a worker built on `-ErrorAction Stop` (pitfall 57) says "could not be
emptied". Count the bin before and after instead. Shell folder 10 (`ssfBITBUCKET`) is the user's
Recycle Bin on every drive:

```bat
start "" /min /wait powershell -NoProfile -Command "function N{ try{ (New-Object -ComObject Shell.Application).Namespace(10).Items().Count }catch{ -1 } }; $n0=N; try{ Clear-RecycleBin -Force -ErrorAction SilentlyContinue }catch{}; $n1=N; ('' + $n0 + ' ' + $n1) | Out-File -LiteralPath $env:RB_RES -Encoding ASCII"
```

Empty afterwards is `[OK]` (*already empty* when the first count was 0), items left are a
`[WARN]` with their number, and `-1` is "could not tell". Measured on build 26100: a count taken
again in the same process saw a file sent to the bin, and its restore, at once. Keep the `try`
around the cmdlet; one that throws would otherwise end the worker before it writes its answer.
The answer goes out through `Out-File -LiteralPath`: in Windows PowerShell 5.1 `-FilePath` reads
`[` and `]` in the path as wildcards, and the answer file never appears (pitfall 87).

---

## 63. Session state belongs to one target, so it has to know which

**Symptom.** After the user picks a second phone (or the same phone over Wi-Fi instead of USB),
the undo screen still lists one session file. Undo is refused ("taken from device A, which is not
attached"), or, with both attached, it prints `[OK]` and writes B's old values onto A.

**Cause.** The undo file and its "already captured" marks (one variable per key) were made for
the first target and are reused because they exist. Probed with a stub `adb` that answers by
target: A's `long_press_timeout` was 400 and B's 1500; the file kept A's header and held 1500, and
B's `font_scale` got no line because A's mark skipped it. Any cache that describes one machine,
user or drive has the same shape.

**Detection.** Review: a session-scoped file or set of marks created once
(`if not defined UNDO_FILE ...`) in a tool that can switch targets mid-session.

**Fix.** Stamp the target when the file is made, compare it before every capture, and on a
change say so, start a new file and clear the marks. A read that fails is "cannot tell", not
"changed" (pitfall 22), or a dropped cable throws the file away:

```bat
:_undo_same
set "_now="
for /f "delims=" %%s in ('adb get-serialno 2^>nul') do set "_now=%%s"
if not defined _now exit /b 0
if /i "!_now!"=="unknown" exit /b 0
if /i "!_now!"=="!_UNDO_TARGET!" exit /b 0
set "UNDO_FILE="
for /f "delims==" %%v in ('set _SEEN_ 2^>nul') do set "%%v="
exit /b 1
```

`adb get-serialno` names the transport (adb.cpp answers with the transport's serial, or
`unknown`), so one phone has several: the USB serial, `ip:port`, an mDNS name. Record a stable id
as well (`getprop ro.serialno`), so a backup taken over one route can restore over the other.
Test with a stub that answers by target.

---

## 69. On Android, "installed" is per user, and a dump lists a system app twice

**Symptom.** A tool reads a package as installed, or a removal as reversible, when it is not; or
it flags a system app as broken from the factory copy of an updated one.

**Cause** (AOSP android11 to android15, checked against the source). `pm list packages` without
`--user N` lists one user on Android 10 to 12 and merges every user from 13. `dumpsys package
packages` prints an updated system app twice: under `Packages:` and again under `Hidden system
packages:` (the factory copy, same `Package [...]` header, same indent). `pm uninstall --user 0` of a
third-party app on a one-user phone is a full delete (`Not installed by other users, full delete`),
after which `cmd package install-existing` fails, while a system app only loses its user-0 install
and comes back; `-k` keeps the data, which `pm list packages -u` then lists as a leftover.
`dumpsys activity exit-info` exists from Android 11 (API 30), keeps 16 records per app, and prints
`subreason=` next to `reason=`, so a match on `reason=N` without a leading space reads the wrong
number; 4 is a crash, 5 a native crash, 6 an ANR, 7 a failed start, 10 a force stop. Android 11 and
12 print one field per line, 13 and later three fields per line. The crash buffer (`logcat -b
crash -d`) exists from Android 5 and holds the current boot only.

**Fix.** Pass `--user 0` to every `pm list` and `pm uninstall`; stop the dump parse at the first
unindented title after `Packages:`; call a third-party removal final and offer no
`install-existing` for it; gate exit-info on `ro.build.version.sdk` 30 or more with the crash
buffer as the fallback; match ` reason=(\d+) ` and read the number, not the name.

---

## 70. Wireless debugging's QR pairing is a protocol; the picture only starts it

**Symptom.** A tool draws a pairing QR code that the phone scans without complaint, and nothing
pairs; or the phone never reads the code at all; or the search for the phone finds nothing on a PC
whose Wi-Fi came up after adb did.

**Cause** (AOSP android11 to android15 and adb 35.0.2, read; the phone side was not run here). The
code's text is `WIFI:T:ADB;S:<name>;P:<password>;;` - `T` exactly `ADB`, `S` and `P` non-empty,
none of `;`, `:` or `\` in them. After the scan the phone opens an `_adb-tls-pairing._tcp` service
whose instance name is `S` verbatim, on a fresh port, and waits with no timeout for a `pair` from a
host that knows `P` (the SPAKE2 secret; `P` must not hold `:`, because the client sends
`host:pair:<P>:<host>`). The host's part is to watch `adb mdns services` for that instance and run
`adb pair <ip:port> <P>`; adb then connects the phone by itself under its `adb-<serial>-<id>` name.
Pairing is one-shot: the phone leaves the scan screen on success, and the code is spent. The
scanner is ZXing's QR decoder with no inverted-image retry before Android 14 QPR2, so a code drawn
console style - light modules as spaces on a black window - is unreadable: draw the light modules
as `█` and the dark ones as the window's black, keep the 4-module quiet zone, and offer a
two-characters-per-module size for a camera that misses the half-block one. adb enumerates the
network adapters once when its server starts, so a search begun before Wi-Fi was up finds nothing
until `adb kill-server`, which also drops every Wi-Fi connection. Android 11 (API 30) is the floor.
`adb pair` without a code prompts on stdin, and its exit code lies before 34.0.5 (pitfall 58).

**Fix.** Make `S` and `P` from `[A-Za-z0-9-]` and `[A-Za-z0-9]`, poll `adb mdns services` for `S`
under `_adb-tls-pairing._tcp` only (another PC's pairing dialog is a pairing service too), pair
with the code on the command line and `<nul`, judge by the `Successfully paired` line, re-check
the two values after their file round trip (pitfall 48's `eol=`/`delims=` idiom), and put the way
out in the window title during the wait, with `choice /c BRQC /n /t 2 /d C` as the poll tick
(Ctrl+C returns 0: treat it as stop, pitfall 49). The search is multicast, and it is the one thing
this path needs that a typed `ip:port` does not: a VM on NAT networking (the VirtualBox, VMware and
Hyper-V default), a VPN or a guest Wi-Fi never delivers the phone's announcement, while the typed
pairing is plain unicast and works from the same VM - which is how it shows up in practice: the typed
pairing works. And adb's own discovery is only one client: on a bridged Windows 10 VM it listed
nothing at all, not even the connect service a phone advertises whenever Wireless debugging is on.
So do not depend on it: send the mDNS query yourself - a PTR question for `_adb-tls-pairing._tcp.local`
to 224.0.0.251:5353 from an ordinary port on every IPv4 interface, then SRV and A for what comes
back. A query from a port other than 5353 obliges the responder to answer by unicast to that port
(RFC 6762 section 6.7), so the answer crosses a bridge whatever its snooping does and passes the
default Windows Firewall as the reply to the PC's own multicast; `adb pair ip:port` then needs no
discovery. Measured on this PC against a service registered through Windows' own DNS client: the
instance, both IPv4 addresses and the port, in about 2 s. Windows' DNS-SD enumeration API
(`DeviceInformation.FindAllAsync` with the DNS-SD AQS) was the first idea and failed with an RPC
endpoint error on the hardened machine it was tried on; sockets have no such dependency. Make the timeout
screen say what both searches saw, whether Windows Firewall has an inbound rule for this adb.exe
(read-only: `Get-NetFirewallApplicationFilter` joined to `Get-NetFirewallRule`; a Block rule is what a
cancelled first-run prompt leaves - it matters for adb's search and the auto-connect, not for the
own query), name those causes, and ask the user where they run the tool before anything
else is changed. The pairing is only half of it: adb connects a freshly paired phone by itself only
through that same discovery, so where it is blind the phone is paired and `adb devices` stays empty,
and a user who then types the port the QR pairing used gets 10061 - the pairing port closes after
the pairing, the connect port is the other one on the phone's main screen. Finish the job the same
way: query `_adb-tls-connect._tcp` for the `adb-<serial>-<id>` name that `adb pair` printed and run
`adb connect ip:port` yourself, judged by `connected to `; and let every list that adb's cache
feeds fall back to the own query when the cache is empty, so the phone appears by name in the
code-pairing and connect screens too. One more thing the phone does: it keeps a pairing session
until it succeeds or is cancelled, so a user who presses R or reopens the screen after the scan
has a phone announcing the *earlier* code's name while the screen shows a new one - "Windows sees
1 service" and nothing pairs. Remember every code drawn in the window with its password and pair
with the earlier one when the phone waits on it; write a renamed instance (NSD appends a suffix on
a name clash) under the wanted name; and when a pairing service is seen that is none of your codes,
say so on screen once per code - a silent wait is the one thing a user cannot diagnose.
A QR encoder written by hand needs an oracle: check it against an independent library and a real
decoder, with byte mode forced on both sides, since the library picks alphanumeric mode for
upper-case-only text and the matrices then differ while both decode. One such encoder (byte mode,
versions 1-5, EC L/M) was checked that way on 21 payloads x 9 mask settings.

**Then ask the phone itself.** A multicast question can fail to arrive as surely as the
announcement: a phone in Wi-Fi power saving filters multicast, and routers drop or delay it. One
user's last screen read "adb sees 0, Windows sees 0" with the phone waiting. Unicast has none of
that. AOSP's mDNS responder (`MdnsRecordRepository.getReply`, read in the Connectivity module's main
branch) replies to the asking address *and port* whenever every answered question carries the QU
bit (class `0x8001`), under `nsd_unicast_reply_enabled`, which is on by default. It does not care
how the question arrived, and its socket (`MulticastSocket(5353)` bound to the interface) receives
unicast to the phone's own address. So send the same QU question by unicast to `<phone-ip>:5353`.
The answer comes back to that port, crosses a VM's NAT like any UDP reply, and needs no multicast
either way. The phone's IP is on its Wireless debugging screen (*IP address & Port*): let the user
type it, remember the address of every phone that paired or connected, and, when nothing else is
known, ask each other host of the PC's private /24 once every few looks. Ask `_adb-tls-connect._tcp`
in the same packet: a phone that answers with only that one has Wireless debugging on and no pairing
screen open, which the timeout screen can then say, and an address that never answers is a reach
problem (client isolation, a VPN, the wrong network) that no discovery can fix. A sweep sends to
hundreds of hosts with nothing on the port, so turn off the socket's connection-reset report first
(pitfall 82). Tested here against a stand-in that answers by the rule above; a real phone has not
been asked this way yet.

**Which phones adb counts as paired.** adb keeps the phones it paired with in
`%USERPROFILE%\.android\adb_known_hosts.pb` (AOSP `client/adb_wifi.cpp`). The file is a protobuf of
names only, `adb-<serial>-<6 random characters>`. adb appends one on every successful pair and never
removes any, so a phone that later forgot the PC is still listed. adb's own automatic reconnect
checks a connect announcement's name against this list. To ask the same in batch, search with
`findstr /L /C:"<name>"` and compare the whole matching line. Each entry is `0A <len+2> 0A <len>
<name>`, and 0A ends a line for findstr, so the line it prints is one length byte and the name. A
substring hit is no match: `adb-` alone is inside every name. Read those lines with delayed
expansion off (pitfall 1), since the length byte can be any character. Connect a listed phone as
`<name>._adb-tls-connect._tcp`: that is the serial adb's automatic connection gives it, so adb does
not list the phone twice. An Android 11+ phone that does not trust the PC answers `adb connect` with
`failed to connect to`; `failed to authenticate to` is the `adb tcpip` prompt nobody allowed.

---

## 82. A Windows UDP socket fails its next receive after an ICMP port unreachable

**Symptom.** A tool that sends one UDP question to many hosts - an mDNS sweep, a LAN probe - and then
reads the answers from the same socket gets fewer answers than it should, or none, although the
host that matters did reply. Asking one host works.

**Cause.** A host with nothing on the port answers with ICMP *port unreachable*. Windows reports
that on the socket as `WSAECONNRESET` (10054): the next `Receive` throws instead of returning the
next datagram. A loop that catches the error and waits before trying again pays that wait once per
dead host, and the live host's answer arrives after the loop has given up. Measured with a
PowerShell `UdpClient` and 79 dead loopback addresses asked before the live one: no answer read
within 1.5 s; with the report turned off, the answer was read in both runs.

**Fix.** Turn the report off before sending - `SIO_UDP_CONNRESET` with a zero input:

```powershell
$u = New-Object Net.Sockets.UdpClient 0
[void]$u.Client.IOControl(-1744830452, [byte[]]@(0, 0, 0, 0), $null)   # 0x9800000C
```

Keep the catch around `Receive` as well, and do not sleep inside it: go straight back to the
socket while data is available.

---
