---
name: batch-testing
description: "Testing large Windows batch scripts - a static PowerShell harness (Run-Tests.ps1 style) that asserts invariants, driver tests that run an extracted routine against stubs, mutation testing, probes of cmd behaviour that do not lie, and integrating several agents' edits to one script (snapshot bundles, hunk transplant, trimmed test runners). Use when adding or fixing tests for a .cmd or .bat project, checking a fix, planning parallel work on one script, or when a test passes or fails for no clear reason."
---

# Testing large batch scripts

Part of the windows-shell plugin. Before you edit a .cmd, a .bat or the project's test harness from here, load the `windows-shell-dev` skill (listed as `windows-shell:windows-shell-dev`) as well: its byte rules (every file keeps the line endings, BOM and encoding it has - a .cmd or .bat is CRLF without a BOM, while a `.ps1` harness may be LF or carry a BOM, which 5.1 needs for non-ASCII text, pitfall 46, so leave both; edit through `crlf_edit.py`; `analyze_batch.py` after every edit to a .cmd or .bat) and its wrap-up list (the README's counts, the harness README updated in the same pass) apply to every change. The scripts named here live in that core skill, and the commands below call them at `${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/` (filled in when the skill is loaded; opened as a plain file, they are in `../windows-shell-dev/scripts/` next to this skill's folder). Pitfalls cited by number are in the `batch-pitfalls` skill.

---

## Testing and the harness

Projects at this scale benefit from a static harness (often `tests/Run-Tests.ps1`,
dependency-free, stock PowerShell 5.1) that asserts invariants: every label resolves, key
settings round-trip, presets are valid, status reporting stays honest. `analyze_batch.py`
is the batch-side half of that harness: it ports the structural checks and adds the
cmd-specific lints. The harness runs under Windows PowerShell 5.1, so the 5.1 rules in the
`embedded-powershell` skill bind it too (no `? :`, `??`, `??=`, `${x}?.` or `${x}?[]`, `&&`, `||`
or `Join-String`, and no 7-only parameters such as `ConvertFrom-Json -AsHashtable` or
`ForEach-Object -Parallel`; assign `ConvertFrom-Json` before piping it), and a pass under `pwsh` 7
proves nothing about them. A mature harness (the reference guards well over a hundred invariants)
converges on these patterns:

- **Helpers, not frameworks.** `Invoke-Test 'name' { ... }` with
  `Assert-True $cond 'message'`, plus `Read-Lines` and `Get-RoutineBody -Label 'X'` to
  pull one `:label` routine's body. When an action spans sub-labels, scan from the top-level `:Label` to the
  next top-level label (skipping those starting with `_`).
- **Parse facts out of the script; don't hard-code them.** "The validator recognises keys
  A,B,C" drifts; a test that *extracts* the recognised set from the validator and checks the
  example preset against it tracks the script forever.
- **Guard behaviours, not line numbers.** "`:CreateRegBackup` has an `[ERROR]` branch before
  its `[OK]`", not "line 812 says X".
- **Assert against code, never prose.** A static test greps text, and a well-commented
  script talks *about* the thing under test. `-notmatch 'setx'` fails because a banner
  explains that setx is avoided - annoying but visible. The dangerous direction:
  `-match 'Get-ScheduledTask'` **passes with the implementation deleted**, because the
  routine's comment names the cmdlet. The same bites `IndexOf(a) -lt IndexOf(b)` ordering
  checks, more confusingly: a comment mentioning the command hands you the comment's index,
  and the test fails on correct code - a routine explaining *why it avoids* something is the
  classic case. Strip echoes and plain comments first, for matching and for positions alike:

  ```powershell
  # a plain comment: rem, a blank, a first word without " ^ % or /?, no caret at the end; any other rem is code
  $PlainRem = '^(?i)(?!.*\^$)rem[ \t](?>[ \t,;=]*)(?:[^ \t,;=&|<>"^%/]|/(?!\?))*(?:[ \t,;=&|<>]|$)'
  $code = @($body | Where-Object { $_.Trim() -notmatch '^(?i)echo\b' -and $_.Trim() -notmatch $PlainRem }) -join "`n"
  ```

  A prose-satisfied positive assertion is green forever and guards nothing. Strip only plain
  comments: when `rem`'s first word holds an unquoted `/?`, cmd runs what follows `&` on the
  line, so a filter that drops every line starting with `rem` hides `rem x/? & reg add ...` from
  a `-notmatch` (pitfall 54). The driver runner uses the same pattern. This filter reads lines,
  not statements: `echo x ^` above `rem & reg add ...` runs reg add while both lines are
  stripped, and `echo.x\..\x.cmd` runs `x.cmd`. So a `-notmatch` safety check joins what cmd
  joins and keeps an echo that chains (`&`, `|` or `)` outside quotes and `^` pairs) or whose
  word holds a `\` or `/`, as the runner does
  ([references/driver-harness.md](references/driver-harness.md)).
- **A declaration is not a call.** `-match 'DeviceIoControl'` passes while the extern
  signature exists, even if nothing invokes it - the P/Invoke block names every API it
  imports (same for `SendMessageTimeout`, `RmGetList`). Assert the invocation form
  (`[Type]::Method\(`), never the bare name. This bit three tests across two sessions, twice
  *after* the rule above was written down; mutation testing caught it every time, reading
  never did.
- **Pin the polarity of anything that maps a fact to advice.** Proving a probe *runs* says
  nothing about whether it maps the answer the right way round; inverted, it gives
  confidently backwards guidance - worse than "unknown". Assert the mapping.
- **Pin the branch you rely on, not the existence of *a* branch.** `-match '"%VAR%"=='`
  stays true while any comparison on `VAR` survives, so deleting the specific early return
  slips through. Assert the exact branch.
- **Pin a guard's exit, not its condition.** A test that finds `if "!_bak!"=="0" (` and
  the `[ERROR]` echo under it stays green when the `goto` or `exit /b 1` that makes it a
  refusal is deleted: the screen says "aborting" and the overwrite runs anyway. One audit
  found 18 tests in a mature harness passing that way, among them a drive-root refusal in
  front of `del /s`, two no-backup aborts and a critical-process block. Assert that the
  block holds its exit, on code lines only (`$PlainRem` as above):

  ```powershell
  function Test-BlockExit([string[]]$Lines, [string]$Open, [string]$Exit) {
      $c = @($Lines | ForEach-Object { $_.Trim() } | Where-Object { $_ -notmatch '^(?i)echo\b' -and $_ -notmatch $PlainRem })
      $n = 0
      for ($i = 0; $i -lt $c.Count; $i++) { if ($c[$i] -notmatch $Open) { continue }; $n++; $ok = $false
          for ($j = $i + 1; $j -lt $c.Count -and $c[$j] -ne ')'; $j++) { if ($c[$j] -match $Exit) { $ok = $true } }
          if (-not $ok) { return 0 } }
      return $n   # how many such blocks, all with their exit
  }
  ```
- **Read lines the way cmd reads them.** A raw-line check misjudges cmd. A caret at a line's end
  joins the next line, so `if defined X ^` above `goto :eof` is one conditional jump. cmd runs
  `call:Label` and `goto:Label`, so a line-anchored `^call :Label` misses a call behind `if`,
  after `&`, on the same line as a `(`, and one written without the space. A check that reads
  one label's body misses a line moved into a routine that label calls: follow the calls. So
  join caret continuations, split at `&`, `&&`, `|` and `||` (a redirect such as `2>&1` is a
  token of its own), track `( )` blocks, drop echo text and plain comments, and read the file one
  character per byte, split at LF. A key-wait guard over embedded PowerShell must also match
  `$Host.UI.RawUI.ReadKey`, `[System.Console]::ReadKey` and `pause`. In PowerShell's syntax
  tree, `$local:x`, `$script:x`, `$global:x`, `$private:x` and `$variable:x` are the same
  variable as `$x` at the top of a `powershell -Command` payload, yet each has its own
  `UserPath`, and `VariablePath.UnqualifiedPath` is not public in 5.1 (it reads `$null`).
  Compare `UserPath` with those prefixes removed where `IsVariable` is true (measured on
  5.1.26100). A method looked up by a computed name, such as
  `GetMethod('SetConsoleCtrl'+'Handler')`, passes any name search: pin the whole text, or a
  hash, of a payload that must stay as measured.
- **Helpers that `return ,$array` do not survive a pipeline - assign first, always.** The
  comma operator defeats unrolling, so any pipeline fed by the call itself receives the
  array as **one object**. A `Where-Object` then passes or drops the whole array at once, so a
  filter meant to strip comments keeps every line or none; and `@( )` around the result holds
  one element, so `-join` stringifies it to the literal `System.String[]`, every `-match` reads
  garbage and every `-notmatch` passes vacuously (both measured on 5.1.26100):

  ```powershell
  $b = Get-RoutineBody -Label 'X'; $b | Where-Object {...}   # fine - assignment unwraps
  Get-RoutineBody -Label 'X' | Where-Object {...}            # BROKEN - one String[] in
  @('A','B') | ForEach-Object { Get-RoutineBody -Label $_ }  # BROKEN - String[] each
  ```

  Assign to a variable first, or concatenate:
  `(Get-RoutineBody ...) + (Get-RoutineBody ...)`. Four tests across four sessions; the rule is *assign first*, not "remember which
  shapes are safe".
- **Pair every `-notmatch` with proof the haystack is real.** A negative assertion passes on
  an empty string, a stringified array or a typo'd routine name - the three commonest ways a
  test dies quietly. One `Assert-True ($body.Length -gt 0)` in front makes the vacuous pass a
  failure that names itself.
- **A sub-label that doesn't start with `_` ends the routine body.** `Get-RoutineBody`
  stops at the next real entry point, so a routine whose work lives past `:Foo_ask` or
  `:OA_HaveSrc` gives a stub, and the test fails bewilderingly or passes on almost nothing.
  A label that starts with `_` ends the body too when any line `call`s it: call targets are
  entry points, so a `goto`-only step stays in the parent and a new `call :_step` cuts the
  parent off there. Concatenate the pieces
  (`@(Get-RoutineBody -Label 'Foo') + @(Get-RoutineBody -Label 'Foo_ask')`) and say why in
  a comment, or the next person "simplifies" it back.
- **A trimmed runner includes a function only from the header, the helper block, or a test
  you named.** `build_runner.py` keeps everything before `# 1. `, one helper block (by
  default `function Get-WorkerPayload` through the close of `$script:FakeNone`), the `# N.`
  slices you list, and the summary. A function written between `# N.` and the next header
  belongs to test N: one harness defined two helpers that way, and a later test run alone
  failed because its helper was never defined. Include that earlier number. This is
  how a harness of this shape is cut. It is not a per-test filter, and it is not a rule for
  every PowerShell file.
- **You cannot drive an interactive script by piping stdin to it.** `pause` drains the
  redirected stream, so the run sails past the first prompt and every later `set /p`
  returns instantly at EOF - which looks exactly like the menu bug you were reproducing
  (pitfall 39: `set /p` cannot tell EOF from Enter, so an unbounded loop spins forever).
  Extract the routine into a driver instead: pull `:the_menu` through to the next real label,
  stub its jump targets and `cls` with echo markers, feed *that* a keystroke list, and count
  redraws. That proved both halves of one fix: the pre-fix shape spun forever and was killed
  at 60 s; the fixed one drew once and exited on the first key.
- **A driver must not be able to run the real thing.** Build it through one runner that
  refuses any line holding a real system command (`reg`, `dism`, `bcdedit`, `powershell`, `pwsh`, ...)
  and throws before the file is written. Lines that only hand a command to a stubbed routine
  (`call :RunLive "dism ..."`) pass an `-Allow` pattern anchored through the closing quote (a
  loose one lets `... & dism` through); `echo` lines that chain nothing are exempt. Read the
  child's output asynchronously or its timeout never fires. Assert every stub substitution
  applied before the run, and where a driver answers a `set /p`, print a marker in its place
  and answer Enter, a stray key and a lower-case `y` too. Runner, rules and cases, and the
  rules for tests that drive a program in a real console:
  [references/driver-harness.md](references/driver-harness.md).
- **One `[PASS]`/`[FAIL]` line per test, exit code 0/1**, so the harness drops into any CI
  or pre-ship check.

Invariants worth guarding in any project of this shape - each regresses silently and none
shows in a diff:

- **The bytes of every shipped text file** (ASCII/CRLF/no BOM). `analyze_batch.py` checks
  them, but it is a dev-machine tool; the PowerShell harness runs on the target box. Loop
  over the files and assert how many you checked, so a broken path cannot shrink the scope.
- **Menu item ↔ dispatch parity.** Every key a menu prints has a branch, every branch has a
  printed key, and the numbers stay contiguous with the conditional rows on, off and each one
  alone: a row printed behind `if` is exactly how a menu comes to read 1 2 3 4 6. Renumbering
  is when this breaks, and an option that silently does nothing looks fine in source.
  `menuscan.py` checks `set /p` menus for all of it (it found that 4→6 skip on a real
  screen; `choice /c` menus and rows drawn by a `call`ed helper are outside its reach), so
  keep the harness's own parity test too, avoiding two assumptions: the dispatch does not
  always live in `:X_ask`, and the variable is not always the one you expect. Two conventions
  no scan can judge: which key is Back (`0` everywhere in one script, the last number in
  another - match the script), and that a feature belongs in one menu, never two.
- **No state change outside its wrapper.** If the project funnels registry writes (or
  service edits, file replacements) through one backed-up helper, assert that nothing calls
  the raw command elsewhere - including smuggled through a `:Run` helper. That line is where
  the backup, the honesty and the failure tally live, and bypassing it looks ordinary.

**Add a test for every fix or feature, and mutation-test the test:** re-break the code in a
throwaway copy and confirm the detector fires. A test green on both versions tests nothing.
Every trap above was found this way and by nothing else - each looked correct and passed on
good code. Mutate the *file under test*, not a neighbouring routine, or you prove nothing;
and after any edit re-check that the copy you mutate is byte-identical to the copy you
validated. Four ways a mutation lies:

- **It did not apply.** A wrong anchor - a backslash eaten by a shell, a quoting slip, a
  string that no longer matches - changes nothing, the harness passes, and it reads exactly
  like "the guard did not fire"; you then rewrite a test that was fine. One
  `assert text != before` in the mutation script makes it loud. Four mutations in one session
  no-opped this way before that assert went in.
- **It changed bytes, not the property.** Swapping two characters for two others leaves a
  width check passing, and it is right to. So does deleting a guard that a later check repeats:
  a new quote refusal sat in front of a `for /f "delims=<allowed chars>"` loop, a quote is not in
  the allowed set, and `a"b.example.com` was refused with or without the line (measured). Mutate
  by putting back the code the fix replaced (the line that stripped quotes), which accepts it; if
  that mutant survives, the test is the problem.
- **It removed some instances, not all.** Deleting one of two lines that mention the thing
  leaves the assertion satisfied by the survivor. In both of these the test is correct and
  the mutation is the bug, so check the mutation before touching the test.
- **The flip side: the assertion is too weak.** A bare `-match` is satisfied by one
  occurrence, so deleting three of four octet checks, or routing one of five commands past
  its wrapper, stays green - real regressions. When a property appears N times, assert the
  count. The mirror case is a check that reports: a test that gives it only the input it must
  fail on stays green when the check fires every time. Add a case where it must stay silent (the
  worker answered, the setting is already off), assert there is no `[FAIL]`, and mutate the check
  both ways, deleted and always on. A too-narrow mutation is your bug; a too-weak assertion is
  the test's. Decide which before touching anything.

**A copy that fails has not yet proved the test.** Judge each broken copy with more verdicts than
killed and survived, and never count as proved a failure that wrote no failure line (a compile
error, a host that did not start, a timeout, a cut-off run):

| Verdict | When |
|---|---|
| VOID | the test also fails on the unedited base. Run every test a copy is judged on against the base first, as many times as the most-repeated copy |
| PROVED | the run fails with the test's whole expected message, anchored at both ends, at the expected step |
| WRONG REASON | the run fails with another message. Refuse expects such as `.` or `.*`, and write a fragment expect out as the whole message |
| CONTROL BROKEN | the same copy fails a run its change must leave alone. A copy that breaks more than its rule can fail the named test with the very message expected, and only a control run shows it |
| NOT BUILT | the copy does not compile. Build every copy before any run, and report these apart |
| SURVIVED | the run passes: the test misses the change |

A test that fails only on its static text pin has not shown that it catches the behaviour: give
each such copy a twin with that one assertion turned into a no-op, so the run case must fail on
its own. A partial run (some copies, one host, no base) exits non-zero, and so does a wrapper that
runs several suites unless it wrote its own pass stamp. Windows PowerShell 5.1's `Add-Type` stops
on the compiler warning CS0162 as on an error (*Warning as Error: Unreachable code detected*), so a
C# mutant whose constant condition leaves code unreachable (`if (true) return 1; return 2;`,
`if (false) { ... }`, a `const bool`) never builds and fails every run for that unrelated reason.
Write the condition with a variable (`bool classic = false;`), which builds. `-IgnoreWarnings`
builds it too, but a copy must compile the way the product loads it (measured on 5.1.26100).

**Build and hold the copies by machine.** Hash the source tree and snapshot it. Make every copy
from the snapshot by exact-once replacement that refuses an old text found 0 or 2+ times, an edit
that changes nothing, a lone CR in the old or new text, line-end counts that do not add up, and an
edit to a file no run of that copy reads (`crlf_edit.py replace` refuses the first two, and an edit
that adds lone LF endings to a CRLF file). Write each copy's diff from its built bytes. Hold every
built copy read-only for the run (open it with `FileShare.Read`, so another process can read it
but a write, delete or rename fails), hash it before and after each attempt, and at the end hash
and list the source tree again: void the result if anything changed, appeared or vanished. Lock
the run's tag, so a second run cannot delete a live one. Measured in dry runs of such a runner
(Windows PowerShell 5.1): before the hold, a watcher wrote the named change into a comment-only
copy during the base run and every copy came out proved; an old text ending in a lone CR left a
bare LF in a CRLF file, and the diff hid it; a file added under the tree mid-run went unnoticed
until the tree was listed again; and a second run with the same tag deleted a live run's folder.

**A pass counts only for the bytes it ran on.** Two delegated full passes had ended 17 s before
the helper source's last write and 1 s after the main script's (measured against the files' write
times). Stamp every run with SHA-256 hashes of the files under test and of the test tools, taken
before and after it, and accept a pass only when both match the bytes you claim. Run a frozen copy
(a branchless commit, or a `git archive` export) that edits cannot reach mid-run, and port
test-tool fixes to every branch's copy of the tools. After the last edit, run the whole suite once
more: a full run whose one failure was fixed and then rerun alone is not a clean run of the
shipped bytes. Prove a mechanical mass edit from the diff: inventory the sites by machine first,
pair each removed line of `git diff -U0` with its replacement byte for byte, list the intended
exceptions, and confirm with `--numstat` that the only other additions are the new routine. Keep
run evidence and hashes in a durable folder, not `%TEMP%`: run folders and frozen copies there
vanished across a reboot.

**Measure cmd behaviour in cmd, and check the probe before believing it.** Several catalog
entries exist because a confident belief was wrong, so settle a doubt with a two-line probe
- and know how a probe lies:

- **A tool rewrote it.** A shell heredoc that collapses `\\` to `\` once turned `!v:\=\\!`
  into a no-op and the result looked like a new pitfall. Print the probe's bytes before
  trusting a surprising answer - the same rule as asserting a mutation applied.
- **The echo parsed what it printed.** `echo %~1` runs the value through one more parse, so
  the carets and `!` under measurement change on the way to the screen. Capture into a
  variable with delayed expansion off and print it with `set NAME` (pitfall 53 was nearly
  written up wrong this way).
- **The wrong `find`.** A cmd started from Git Bash inherits Git's `usr\bin` near the front
  of PATH, so `find` and `sort` are the GNU tools (`where find` lists
  `C:\Program Files\Git\usr\bin\find.exe` first) and a test of `find /v ""` measures the
  wrong program. Probe from PowerShell or a plain cmd window.
- **chcp ate the test's input.** `chcp` reads a redirected stdin to its end, so in a driver
  fed answers from a file every later `set /p` got nothing - which looks like a code-page
  bug. Give it its own `chcp 65001 >nul <nul`; `set /p` then reads the file fine at 65001. At
  a real console `chcp` leaves typed-ahead keys alone.
- **A stub swallowed control.** A `.cmd` standing in for a tool is not transparent: a script
  that runs `adb ...` without `call` jumps into the stub and never returns (pitfall 29).
  Inside `for /f ('...')` a stub is fine (a child runs it); everywhere else use a small
  compiled `.exe`, which returns like the real tool. In Windows PowerShell 5.1,
  `Add-Type -TypeDefinition $cs -OutputAssembly adb.exe -OutputType ConsoleApplication`
  builds one; `pwsh` 7.1 and later stop with a terminating error on `ConsoleApplication`
  (Microsoft Learn, Add-Type: "As of PowerShell 7.1, `ConsoleApplication` and
  `WindowsApplication` aren't supported"), so build the stub with `powershell.exe`. One that
  keeps state between calls (a setting written, then read back) and can refuse, silently
  ignore, or act as a dropped connection covers every branch of an honest-status check.
- **The failing stand-in did not fail.** A probe needs a command that fails on purpose. One
  used `find "zzz-not-there" "%~f0"`, which succeeded: the probe file itself contains
  the string, on that very line. The run then "showed" that `call :sub || x` ignores a
  failure, which was false. `cmd /d /c exit 1` fails every time; print the errorlevel it
  leaves before measuring what follows.
- **The probe file was LF.** A generic file writer (an editor tool, PowerShell's `-join
  "`n"`) emits LF, and LF is what makes `goto` miss labels (pitfall 11). Write `.cmd`
  probes with CRLF, the same bytes as the script, and check them before reading results.
- **The scan saw one line.** Python's `read_text()` and `open()` turn CRLF into `\n`, so
  `.split("\r\n")` returns the whole script as one line and a review scan reports
  nothing. Read bytes (`read_bytes().decode(...)`) or split on `\n`, and assert the line
  count before trusting an empty result.
- **The session's sandbox answered differently.** In the tool's process tree `if exist
  "file.txt\"` was true for a plain file anywhere under the user's `AppData` (`Local` and
  `Roaming`; `%TEMP%` and the scratch folder are in it) and false under Downloads, Documents,
  Desktop, ProgramData and Windows. `Test-Path -LiteralPath` gave the same answers, so it is not
  a cmd quirk. A process started through WMI said no for every one of those files, as did a
  normal cmd window the user ran, which matches the trailing-backslash rule. When a probe
  contradicts documented behaviour, have it rerun outside the sandbox - the user can run it -
  before writing it up, and prefer a test that is right either way: `%%~aF` starting with `d`
  for a folder, on a path with no trailing backslash (pitfall 60 has the code). It bit again in
  code, not a probe: a folder check written as `if exist "!p!\"` failed its own sandboxed test.

  A coding agent's write-restricted sandbox can also run commands as another user. One ran them
  as a separate non-administrator account that could write in the worktree and `%TEMP%` and was
  restricted in file deletes and some child processes: ten tests that execute code failed there
  before any change, the same ten on two dates, while a test that compiles C# passed. Recorded there
  too, without logs: WMI queries and `taskkill` answered *Access denied* while `Stop-Process`
  worked, and a self-elevating script asked Windows to elevate. Record which tests fail inside
  such a sandbox on the untouched code and count only new failures as yours, let test tooling
  fall back from `taskkill` to `Stop-Process`, never start a self-elevating script from the
  sandbox, and report which checks still need a run outside it.

---

## Several agents on one file

A round of ten features on one 8,700-line script was built in a day by agents working in parallel.
What made it work, and what it cost where it was missing:

- **A sandbox each, a snapshot inside it.** Every agent gets a full copy of the project with a
  `snapshot\` of the pristine files and works only there. Nobody touches the master or the author's
  working copy, and nothing an agent runs may change the machine (tests on scratch folders only; service,
  task and registry commands as canned answers in a driver).
- **A contract before the first agent starts.** One file names the rules (bytes, house style, opt-in,
  backup first, honest labels, terse screens), the deliverables, the shared helpers with their exact
  interface, and for each agent its menu slots, variable names, preset keys and the anchors it may edit.
  Two agents that extend the same routine get distinct anchors and the goto rewiring written down. A gap
  in the contract costs a review round later; a missing menu slot costs a collision.
- **The bundle is an edit script, not an edited file.** Each agent delivers `edit_script.py` (re-creates
  its script from the snapshot through `crlf_edit`), `tests_new.ps1` with placeholder numbers (`# 9NN.`),
  `edit_tests.py` for changes to existing tests, `README_SNIPPETS.md` and `BUNDLE.md` (what it did, what it
  left out and why, a mutation table). The reviewer's first step is a faithfulness replay: run the script on
  a fresh snapshot copy and compare bytes with the sandbox. A difference is a hand edit the script does not
  carry, and that is the version that would be lost.
- **Integration transplants hunks with context.**
  `python "${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/apply_diff.py" snapshot edited master --apply --insert-fallback`
  applies one sandbox's changes to the master as context-anchored hunks and refuses a
  stale anchor without writing anything; with the fallback, insertions that several bundles make at the
  same anchor (routines before a header block, data rows at the end of the file) still land, each named in
  the report. `renumber_tests.py` turns `# 9NN.` into the harness sequence. Land one bundle at a
  time: apply, append its tests before the summary block, run the analyzer, the PowerShell lint and a
  parse check, then its new tests plus the tests it changed plus a core set, and keep a copy of the master
  per bundle.
- **Run tests trimmed; the full harness once.**
  `python "${CLAUDE_PLUGIN_ROOT}/skills/windows-shell-dev/scripts/build_runner.py" Run-Tests.ps1 out.ps1 --extra tests_new.ps1 1 99 125`
  builds a runner with only the listed tests and the harness's helper block, so a
  mutation run takes seconds. Four agents each running a 200-test harness on one laptop took 34 to 47
  minutes a run instead of 10, timed out driver tests at random, and once crashed the machine (bug check
  0x7A under eight concurrent runs). Fixers and reviewers run trimmed; the one full run is the integration
  gate, alone. While several runs share the CPU, re-run a failed driver or console test alone at the
  stock limit before counting it as a failure (a console rig's failure three times, since under load it
  can read like a real bug), and say in the run log which ones were re-run
  ([references/driver-harness.md](references/driver-harness.md)).
- **Heavy runs on the user's own PC: contain them, run one at a time, clean only what is yours.** Start each
  heavy console test run in a job object with kill-on-close, a `BELOW_NORMAL_PRIORITY_CLASS` (0x4000)
  limit and an affinity limit that leaves about half the logical processors free. Its children and
  grandchildren then run BelowNormal on the allowed processors, exit codes pass through, and whatever
  still runs ends when the job's last handle closes (measured on Windows 11 24H2, build 26100, with
  Windows PowerShell 5.1.26100). Run heavy runs one at a time under one lock file at a fixed path that
  every heavy run and rig opens with `FileShare.None` and keeps open; a killed holder frees it at once.
  Take the lock before any side effect, and let a run started inside the holder's own process tree go
  ahead instead of waiting. Clean up only the folders and processes the run created, holding process
  handles, not PIDs. Build the rig's scratch paths from `%TEMP%`, which keeps the 8.3 form when the
  profile path has a space, and refuse any path with a space: `[IO.Path]::GetTempPath()`,
  `[IO.Path]::GetFullPath()` and `$PSScriptRoot` return the long form (pitfall 88).
- **Review with lenses, and verify the fixes.** One reviewer per bundle, in a fixed order (faithfulness,
  static checks, the tests plus two breakages of its own, a line-by-line adversarial read with a list of
  lenses, a count of the new screen lines), found real defects in every bundle; a review of the fixes found
  three defects in the fixer's own verdicts and docs. A second review is owed where a blocker or major
  was found; a minors-only review needs the fix, not a second reviewer.
- **Keep the pipeline resumable.** A stopped run (network drop, crash, usage limit) resumes with cached
  results only up to the first interrupted call in start order. Issue agents in waves with a fixed order,
  save each verdict to a file as it arrives, and prefer a hand-written continuation fed from those files
  over a resume that would re-run finished agents.
