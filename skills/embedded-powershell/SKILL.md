---
name: embedded-powershell
description: "PowerShell embedded in Windows batch/cmd scripts - powershell -Command one-liners, worker scripts a .bat starts, values handed over in environment variables, Windows PowerShell 5.1 compatibility (no PowerShell 7 syntax), quoting through cmd, native-tool stderr, JSON arrays in 5.1, alias and parse traps, what Add-Type (compiled C#) costs at startup, a background PowerShell that animates a logo or spinner while the batch waits at a prompt, and validating one-liners with the real parser. Use whenever you write, fix or review PowerShell that lives inside a .cmd or .bat file or a worker script one starts, write a standalone .ps1 or .psm1 helper (the alias and 5.1 traps are the same there), or add an animation to a batch screen."
---

# Embedded PowerShell in Windows batch scripts

Part of the windows-shell plugin. Before you edit a .cmd, a .bat or a worker script from here, load the `windows-shell-dev` skill (listed as `windows-shell:windows-shell-dev`) as well: its byte rules (every file keeps the line endings, BOM and encoding it has - a .cmd or .bat is CRLF without a BOM, and a worker `.ps1` that holds non-ASCII text needs its BOM, pitfall 46; edit through `crlf_edit.py`; `analyze_batch.py` after every edit to a .cmd or .bat) and its wrap-up list apply to every change. The scripts named here live in that core skill, and the commands below call them at `${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/` (filled in when the skill is loaded; opened as a plain file, they are in `../windows-shell-dev/scripts/` next to this skill's folder). A standalone `.ps1` or `.psm1` that no batch file starts needs only this page and the pitfalls it cites: keep its encoding (a BOM when it holds non-ASCII text, pitfall 46) and run `extract_ps.py` on it.

Pitfalls cited by number are in the `batch-pitfalls` skill. Its [Embedded PowerShell topic file](../batch-pitfalls/references/embedded-powershell.md) holds the catalog's PowerShell traps, including ones this page does not cite: a `.ps1` without a BOM read as ANSI (pitfall 46), a hidden child that prompts and hangs the parent (pitfall 45), `Add-Type` from a temp path outside the ANSI code page (pitfall 88), `[` and `]` in an `Out-File -FilePath` path (pitfall 87). Three more involve PowerShell but sit with their topic: a PowerShell started while a classic console is at code page 65001 switches the window to a raster font (pitfall 80), Controlled Folder Access stops a worker's writes but not necessarily cmd's (pitfall 90), and a CIM cmdlet's empty answer can mean its service is down (pitfall 20). Read the topic file's Contents before you write or debug a worker.

---

## Embedded PowerShell

Batch tools shell out to PowerShell for registry work, timestamps, web requests and .NET
calls. Those one-liners live inside cmd quoting, so they break easily and hide in plain
sight. Validate in two passes:

```bash
python "${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/extract_ps.py" script.cmd --show    # fast static lint: bracket and quote balance (one-liners only), alias-named helpers, the 5.1 index trap, code 5.1 rejects or lacks (ps-not-in-51) and code it runs differently (ps-51-differs); a .ps1/.psm1 is read whole
```

**On Windows** (the normal case) nothing needs installing: Windows PowerShell 5.1,
`powershell.exe`, is built in and runs the validator. Without `-ExecutionPolicy Bypass` a
default Windows client (Restricted) refuses to run a `.ps1`, while Windows Server's default
(RemoteSigned) runs a local one, and a Group Policy execution policy overrides the switch
(Microsoft Learn, about_Execution_Policies). The switch sets the policy for this PowerShell
process and for every PowerShell started below it, through cmd too, since they inherit
`$env:PSExecutionPolicyPreference` (measured on 5.1.26100): a batch the harness starts runs its
own `powershell -File` under Bypass as well, so a missing `-ExecutionPolicy Bypass` there does
not show in the test. A `-Command` one-liner is not a script file, so the policy does not stop
it, and in-box modules such as Microsoft.PowerShell.Archive still load (measured under
`-ExecutionPolicy Restricted`).

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/Validate-Embedded.ps1" -CmdFile script.cmd -Harness tests/Run-Tests.ps1 -RunHarness
```

Exit codes: 0 valid, 1 a snippet or the harness is bad, 2 a named file does not exist. A line
`WARNING: no embedded PowerShell found` means nothing was parsed (the file has none, or its
`-Command` body is not written in double quotes) - it is not a pass. Inside a snippet `\"` is
read as a quote, the way `powershell.exe` reads its command line. When its output goes to a
pipe (Git Bash, an agent's shell tool) the script writes UTF-8, so the parser's localized
messages stay readable, and a `finally` gives the console its encoding back on every exit, after
an error too. `-RunHarness` runs the harness in the validator's own process: it inherits
`$ErrorActionPreference = 'Stop'` unless it sets its own, and its result is read from
`$LASTEXITCODE`, so end it with `exit 0` or `exit 1`. One that just ended was reported as failed
with an empty code, and one whose last native command exited 0 passed although a check of its own
had failed (measured on 5.1.26100).

**On Linux** (a sandbox with no `pwsh`) install PowerShell 7 first: `setup_pwsh.sh` puts its
Linux build (7.4.6 unless you name a version) into `/opt/pwsh`. When a `pwsh` is already on PATH,
on any system, the script installs nothing, prints that `pwsh` and exits 0: run that one in place
of `/opt/pwsh/pwsh` below. Only without one does it refuse Windows and macOS; on Windows run
`powershell.exe` as above even when `pwsh` is installed.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/setup_pwsh.sh"    # for Linux; idempotent; installs to /opt/pwsh unless a pwsh is on PATH
/opt/pwsh/pwsh -NoProfile -File "${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/Validate-Embedded.ps1" -CmdFile script.cmd -Harness tests/Run-Tests.ps1 -RunHarness
```

Only the 5.1 parser proves that a one-liner parses where the batch runs it: `powershell.exe`,
which runs `Validate-Embedded.ps1` on Windows. Write the one-liners for Windows PowerShell 5.1,
the `powershell.exe` a batch starts: the ternary `? :`, `??`, `??=` and `&&`/`||` between
commands are parse errors there, and so are the 7.1 null-conditionals `${a}?.x` and `${a}?[i]`
(measured on 5.1.26100). Under `pwsh` 7 the same parse accepts them all, and a harness that
passes there says nothing about 5.1. No parse at all proves that a command, a parameter or a .NET
overload exists or behaves the same in 5.1: `Join-String`, `Remove-Alias`, `-Parallel`,
`-AsByteStream`, `ConvertFrom-Json -AsHashtable` and `Join-Path a b c` fail only when the line
runs, and a `` `u{...} `` escape or `.Split('::')` runs but does something else. `extract_ps.py`
reads the code without running any PowerShell, so a Linux sandbox catches these too: it reports
what 5.1 rejects or lacks as `ps-not-in-51` (pitfall 110) and what 5.1 runs differently as
`ps-51-differs`. The full list of what differs between 5.1 and 7, and which of it `extract_ps.py`
checks, is in [references/ps51-vs-ps7.md](references/ps51-vs-ps7.md).

Eight conventions that prevent whole bug classes:

- **Keep a `-Command` string free of `"`, `!` and a lone `%`.** Hand values over in environment
  variables, write a quote as `[char]34`, double a percent sign; a harness can then lift the payload
  from the line and run it against fakes, and the cmd parser never gets a chance at it.

- **Never round-trip non-ASCII data through cmd.** Pass values to the worker in environment
  variables and do the string work in .NET: the console code page mangles non-ASCII at the
  cmd boundary, and literal-safe .NET calls avoid wildcard and `!` misfires on odd names.
- **Gate downloads on the exit code, not file existence.** A partial file still exists;
  check the exit code and delete leftovers first (pitfall 9).
- **Read the registry; never parse a tool's human-readable output.** `powercfg /query`,
  `sc query`, `net`, `tasklist` headers are localized. A parser built on their English
  wording captures *nothing* on a translated Windows and fails silently, returning an empty
  result that reads as "nothing to do". Registry value names, GUIDs and numbers are the same
  in every locale. Pitfall 26. Boot configuration is no different: read it from the BCD WMI
  provider through `Invoke-CimMethod`, never from `bcdedit /enum` text (pitfall 26 has the
  call shapes).
- **Make read errors terminating.** A worker shaped `try{...;exit 0}catch{exit 1}` exits 0
  with an empty result when `Get-Content` cannot read its file, because that error is
  non-terminating. Start it with `$ErrorActionPreference='Stop'`, and still refuse an empty
  result in batch (pitfall 57). An empty input file raises no error even then, so refuse empty
  text in the worker too. `Stop` has one catch in 5.1: a native tool whose stderr is redirected
  inside PowerShell (`2>&1`, `2>$null`) throws on its first warning line, though it succeeded.
  Merge that stderr inside the child (`cmd /d /c "tool 2>&1"`) or give that call `Continue`, and
  judge the tool by `$LASTEXITCODE` (pitfall 111).
- **Assign `ConvertFrom-Json` before you pipe or count it.** Windows PowerShell 5.1 sends a JSON
  array down the pipeline as one object, the same trap as the `return ,$array` bullet in the
  `batch-testing` skill. Measured on 5.1 with `[{"a":1},{"a":2}]`: `| Where-Object { $_.a -eq 2 }` returned both
  objects, `| ForEach-Object` ran once, and `@($json | ConvertFrom-Json).Count` was 1; after
  `$x = $json | ConvertFrom-Json`, `$x | Where-Object` and `foreach ($it in $x)` saw two
  elements. PowerShell 7 enumerates by default (Microsoft's reference; not run here), and the
  sandbox's `pwsh` from `setup_pwsh.sh` is 7 while the batch calls 5.1, so a check can pass under
  one and fail under the other.
- **A whole script can ride inside the .bat as prefixed comment lines.** An ADB front-end's QR
  encoder (197 lines of PowerShell with a C# class) was stored as
  `::QR~<line>` at the end of the file and written out once per window with
  `for /f "delims=" %%L in ('findstr /b /c:"::QR~" "%%SELF%%"') do (...)`, each line taken
  with delayed expansion off (`set "_l=%%L"`) and written with `echo(!_l:~5!` after switching it
  on, so `! % ^ & ( )` reach the file untouched. That is safe only while the script holds no
  double quote (one would end the `set` quoting), so the build asserts it, and while it stays
  pure ASCII (`echo` writes no BOM, and 5.1 reads a `.ps1` without one in the ANSI code page,
  pitfall 46); the child `findstr` names the path variable, so the tool's own path is not
  re-parsed (pitfall 53). Run it with `powershell -NoProfile -ExecutionPolicy Bypass -File` (a
  default Windows client refuses a `.ps1` otherwise), redirect its output to a file, and show that
  file's first lines when it fails.
- **Name helpers so no alias can take the call.** PowerShell runs an alias before a function of
  the same name. 5.1 starts with 151 aliases and modules add more as they load: `cfs` and `fhx`
  with the first Microsoft.PowerShell.Utility cmdlet, which `Get-Alias` itself is, so
  `(Get-Alias).Count` shows 153; `gtz` once the first `Test-Path` loads
  Microsoft.PowerShell.Management; `gcim` with CimCmdlets (measured on 5.1.26100). An animator's
  `function RI` (read the round number) was Remove-Item and deleted the file it meant to read on
  every call; a helper that read a game's mod files with `function rd($p)` deleted them all, past
  the Recycle Bin. Prefix helper names (`AnRead`) or give them a Verb-Noun name no alias uses, and
  let `extract_ps.py` report any `ps-alias-function` (pitfall 74), in a one-liner or a whole
  `.ps1`; it also reports the 5.1 parse trap `$sb.Append($a[$y, $x])` as `ps-index-in-call`
  (pitfall 76). The plugin's alias hook refuses such a definition before it is written.

**Drawing while a prompt waits** - an animated logo, a spinner beside a `set /p` - is another
process's job, and a dangerous one for the menu: it must never move the cursor, read input or
lean on VT, and the batch must stop it before it prints. The measured pattern, its file handshake
and how to test it in a real console: [references/console-animation.md](references/console-animation.md).

**Watch what `Add-Type` costs.** `Add-Type -TypeDefinition ... -Language CSharp` spawns the
C# compiler: one to two-and-a-half seconds cold, dwarfing the P/Invoke it was for. Fine
behind a menu item, not on a startup path - a header that draws on launch pays it every run.
The fix is rarely a faster detector (the fast ones are usually the unreliable ones you
avoided on purpose); run the trusted probe **once per machine** and cache the answer, keyed
on something that changes when the hardware does, so the cache invalidates itself. Never
cache a failed probe: one bad run would become permanent. One way a probe fails on one PC only
is pitfall 88: `Add-Type` cannot compile when the temp path leaves the ANSI code page (a user
name in another alphabet), and a `try`/`catch` around it turns that into a value that is
silently missing.

**What a PowerShell start costs.** Each `powershell` a batch starts pays its own start. On a PC
without .NET Framework native images (a fresh `powershell.exe` loads no `.ni.dll` but does load
`clrjit.dll`; there `%WINDIR%\assembly\NativeImages_v4.0.30319_64` held only an empty `Temp`
folder), setting `COMPlus_JITMinOpts=1`, an unsupported .NET Framework switch that skips JIT
optimisation, for one `powershell -NoProfile` start cut its wall time by a median of about 0.6 to
0.8 s and its CPU time by about 40%; it was faster in 16 of 16 interleaved pairs in each of two
runs (measured on 5.1.26100). A PC with native images has not been measured, so check the folder
and the modules (`[Diagnostics.Process]::GetCurrentProcess().Modules.ModuleName` in a fresh
`powershell -NoProfile`) and say what you found next to any start-up figure. Set the switch in that
one child's environment only - `ProcessStartInfo.EnvironmentVariables` in a launcher, or right
before the `powershell` line in a batch, with the user's own value put back right after the start -
since every .NET program started below it inherits it. Keep cmdlets out of a short start-up step:
one `New-Object` autoloaded Microsoft.PowerShell.Utility and cost a median of about a third of a
second more than `[type]::new()`, which loads no module (slower in 8 of 8 pairs).
