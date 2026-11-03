---
name: embedded-powershell
description: "PowerShell embedded in Windows batch/cmd scripts - powershell -Command one-liners, worker scripts a .bat starts, values handed over in environment variables, Windows PowerShell 5.1 compatibility (no PowerShell 7 syntax), quoting through cmd, native-tool stderr, JSON arrays in 5.1, alias and parse traps, what Add-Type (compiled C#) costs at startup, a background PowerShell that animates a logo or spinner while the batch waits at a prompt, and validating one-liners with the real parser. Use whenever you write, fix or review PowerShell that lives inside a .cmd or .bat file or a worker script one starts, or add an animation to a batch screen."
---

# Embedded PowerShell in Windows batch scripts

Part of the windows-shell plugin. Before you edit a .cmd, a .bat or a worker script from here, load the `windows-shell-dev` skill (listed as `windows-shell:windows-shell-dev`) as well: its byte rules (every file keeps the line endings, BOM and encoding it has - a .cmd or .bat is CRLF without a BOM, and a worker `.ps1` that holds non-ASCII text needs its BOM, pitfall 46; edit through `crlf_edit.py`; `analyze_batch.py` after every edit to a .cmd or .bat) and its wrap-up list apply to every change. The scripts named here live in that core skill, and the commands below call them at `${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/` (filled in when the skill is loaded; opened as a plain file, they are in `../windows-shell-dev/scripts/` next to this skill's folder).

Pitfalls cited by number are in the `batch-pitfalls` skill. Its [Embedded PowerShell topic file](../batch-pitfalls/references/embedded-powershell.md) holds the catalog's PowerShell traps, including ones this page does not cite: a `.ps1` without a BOM read as ANSI (pitfall 46), a hidden child that prompts and hangs the parent (pitfall 45), `Add-Type` from a temp path outside the ANSI code page (pitfall 88), `[` and `]` in an `Out-File -FilePath` path (pitfall 87). Three more involve PowerShell but sit with their topic: a PowerShell started while a classic console is at code page 65001 switches the window to a raster font (pitfall 80), Controlled Folder Access stops a worker's writes but not necessarily cmd's (pitfall 90), and a CIM cmdlet's empty answer can mean its service is down (pitfall 20). Read the topic file's Contents before you write or debug a worker.

---

## Embedded PowerShell

Batch tools shell out to PowerShell for registry work, timestamps, web requests and .NET
calls. Those one-liners live inside cmd quoting, so they break easily and hide in plain
sight. Validate in two passes:

```bash
python "${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/extract_ps.py" script.cmd --show    # fast static lint: balance, alias-named helpers, 5.1 index trap, 7-only syntax
```

**On Windows** (the normal case) nothing needs installing: Windows PowerShell 5.1,
`powershell.exe`, is built in and runs the validator. `-ExecutionPolicy Bypass` applies to
this one process only; without it a default Windows refuses to run a `.ps1`.

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/Validate-Embedded.ps1" -CmdFile script.cmd -Harness tests/Run-Tests.ps1 -RunHarness
```

Exit codes: 0 valid, 1 a snippet or the harness is bad, 2 a named file does not exist. A line
`WARNING: no embedded PowerShell found` means nothing was parsed (the file has none, or its
`-Command` body is not written in double quotes) - it is not a pass. Inside a snippet `\"` is
read as a quote, the way `powershell.exe` reads its command line. When its output goes to a
pipe (Git Bash, an agent's shell tool) the script writes UTF-8, so the parser's localized
messages stay readable; the console encoding is restored on exit.

**On Linux** (a sandbox with no `pwsh`) install the Linux build first. The script refuses on
Windows and macOS (it installs a Linux binary into `/opt/pwsh`):

```bash
bash "${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/setup_pwsh.sh"    # Linux only; idempotent; installs to /opt/pwsh
/opt/pwsh/pwsh -NoProfile -File "${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/Validate-Embedded.ps1" -CmdFile script.cmd -Harness tests/Run-Tests.ps1 -RunHarness
```

Only PowerShell's own parser proves a one-liner valid; the second pass is the real check. Write
the one-liners for Windows PowerShell 5.1, the `powershell.exe` a batch starts: the ternary
`? :`, `??` and `&&`/`||` between commands are parse errors there (measured on 5.1.26100), and
`Join-String` (new in 6.2) does not exist, which shows only when the line runs. A check under
`pwsh` 7 passes all four; `extract_ps.py` reports them as `ps-not-in-51` (pitfall 110) without
running any PowerShell, so a Linux sandbox catches them too.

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
  double quote (one would end the `set` quoting), so the build asserts it; the child `findstr`
  names the path variable, so the tool's own path is not re-parsed (pitfall 53). Run it with
  `-File`, redirect its output to a file, and show that file's first lines when it fails.
- **Name helpers so no alias can take the call.** PowerShell runs an alias before a function of
  the same name, and 5.1 has 153 of them: an animator's `function RI` (read the round number) was
  Remove-Item, and deleted the file it meant to read on every call. Prefix helper names (`AnRead`)
  and let `extract_ps.py` report any `ps-alias-function` (pitfall 74). It also reports the 5.1
  parse trap `$sb.Append($a[$y, $x])` as `ps-index-in-call` (pitfall 76).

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
