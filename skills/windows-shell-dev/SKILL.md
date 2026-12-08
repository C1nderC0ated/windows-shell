---
name: windows-shell-dev
description: "Core of the windows-shell plugin. Author, review, debug, and extend large Windows batch/cmd scripts (.bat and .cmd files) and the PowerShell embedded inside them - menu-driven tools, tweakers and optimizers, ADB or registry front-ends, installers, and similar multi-hundred-line scripts. Use this whenever the user is working on a sizable .cmd or .bat file, uploads a batch project as a zip, or mentions batch/cmd bugs, delayed expansion, goto or label validation, or CRLF-preserving edits - even if they only say \"fix my script\", \"debug my .bat\", or \"add a feature to my tool\". Provides the review-analyze-fix-feature-validate-package workflow, the byte rules every edit follows, and the bundled scripts (static analyzer, menu scanner, byte-safe editors, real-parser PowerShell validation) that the plugin's other skills call."
---

# Windows shell development (batch/cmd + embedded PowerShell)

This skill is for **large, interactive Windows batch scripts**: hundreds or thousands of
lines, a menu, PowerShell for the hard parts, maintained over many versions. At that size
the failure mode is not a compile error; it is a bug that hides on one menu path and fires
*after* a side effect already happened. Everything below exists to surface those first.

Two things make the domain unforgiving:

- **cmd's parser is quirky.** Delayed expansion, redirects, parentheses and quoting all
  fail silently. The `batch-pitfalls` skill is the [collected list](../batch-pitfalls/SKILL.md).
- **The file's bytes matter.** CRLF, no BOM and (usually) pure ASCII are load-bearing; an
  editor that "cleans up" the file can break a `goto` with no visible change.

## When this applies

Any sizable `.cmd`/`.bat`: optimizers, tweakers, ADB/registry front-ends, installers, menu
tools; the PowerShell embedded in them; any `tests/Run-Tests.ps1`-style harness. If the user
hands over a batch project (often a zip with a README), start here.

**Calling the bundled scripts.** They live in this skill's folder, not in the user's project,
so a bare `python scripts/x.py` fails from the project folder. Every command below uses the
full path of the skill folder (already filled in when you read this) and is run from the
project folder, in Git Bash and in PowerShell alike. That is why each command is one line: a
trailing `\` continues a line only in bash. PowerShell, whose continuation character is the
backtick, passes the `\` to the command as a literal argument and starts a new command on the
next line: a parse error when that line begins with an option such as `--json` (`Missing
expression after unary operator '--'`), a second, separate command otherwise (measured on
5.1.26100: `python x.py \` and `script.cmd` became two commands). Use `python`, not
`python3`: on Windows `python3` is often a Microsoft Store stub that prints nothing useful, or
is not installed at all. One name failing proves nothing: if `python` is not found, try `py -3`
(the Windows launcher), then `python3` (a Linux or macOS box without `python`), and call Python
missing only when all three fail.

**The plugin's other skills.** `embedded-powershell` (PowerShell inside a .bat: the 5.1 rules,
quoting and JSON traps, what `Add-Type` costs at startup, a logo or spinner animated while a
prompt waits, and validating one-liners), `batch-testing` (harnesses, drivers, mutation testing,
several agents on one script) and `batch-pitfalls` (the catalog of 126 pitfalls; load it for a
review or an audit, and before a feature that deletes files, downloads, writes backups or undo
files, or touches the registry, services, scheduled tasks, PATH, boot entries or adb, since most
of its rows are review rules the analyzer cannot flag). Load the one the task reaches; this skill
holds the scripts the others name and call.

---

## The non-negotiables

Each habit prevents a specific, painful failure.

**Preserve the bytes.** Line endings (CRLF), BOM state (none) and the file's *existing*
encoding must come out identical. Projects differ - one script is ASCII-pure, another
uses UTF-8 box-drawing and emoji on purpose - so the rule is "change nothing you weren't
asked to", never "normalise". LF endings can make `goto` miss a label; a leading BOM
corrupts the first line. Edit through `scripts/crlf_edit.py` or Python opened with
`newline=""`, never through anything that rewrites line endings. See
[Editing safely](#editing-safely). The same holds for every tool that writes the whole file: `sed -i` from Git Bash turned a CRLF script
into LF in one edit (pitfall 108), and only a copy taken before the edit saved the day.

**Validate after every edit.** Run `scripts/analyze_batch.py` after each change: a rename
that fixes one `goto` can dangle another, and catching it one edit later is cheap. It exits
nonzero on real breakage, so it doubles as a pre-ship gate.

**Match the script's conventions exactly.** Learn its idioms first - ANSI colour variables,
`choice /c YN` confirmations, label naming, menu structure - and make new code
indistinguishable from what is there. Consistency keeps a 4000-line script maintainable;
clever deviations are noise the author has to decode.

**Prefer flat, label-based flow over deep nesting.** Batch punishes deep `( )` nesting
(the errorlevel and paren pitfalls). Intermediate labels (`:menu_ask`, `:menu_confirm`) are
clearer and avoid re-running slow probes. When a block gets awkward, split it.

**A backup that a second run overwrites is not a backup.** Re-running after an update is a
feature of these tools, so an action must never copy the current file over the pristine one
it saved last time. Keep the beside-the-file copy **write-once**, put the per-run snapshot
somewhere randomized, and make restore prefer the pristine copy. The registry side usually
has this via an idempotent skip; the file side is where it gets forgotten. Pitfall 24.

**Keep features opt-in, reversible and idempotent.** Write a backup before a registry flip
(a UTF-16 `.reg` of the prior state), set absolute values on "on", and make a second run change
nothing. Undo replays what was captured; it never runs the opposite command. Capture each value
before you change or delete it, on the "off" and "reset" paths too, then put back exactly that:
the old value, or a delete where the capture says there was none. A capture that cannot tell an
unreadable value from an unset one turns the undo into a deletion script (pitfall 22), and a
generated undo script restores the most important thing first (pitfall 25). One audit found four wrong
turns: "on" enabled three debug loggers that stock has off, "stock" wrote an explicit `true`
where `default` clears the override, `appops reset` also dropped grants the user had made, and
"off" deleted a list the user had set with nothing captured. Where a script asks before a
change, every path to that change asks: picking a list item or a file is not a Y, and a question
about a side step ("Create a restore point first?") is not the Y for the change - one preset path
asked only that, so N applied the preset anyway.

**Be honest about what does something.** In comments and docs: say when a tweak is placebo
or OEM-dependent, add nothing you can't justify, and don't let existing comments overstate.
In output: never print an unconditional `[OK]`. Count failures in `_FAILS` (propagated across
`endlocal`), print `[FAIL]` inline at the failing write, end every gated action through one
shared `:Summary` that branches `[OK]`/`[WARN]`, and gate on elevation (`_ELEV`) so a
non-admin run says so. Pitfall 18 has the pattern. A read-back of the key you just wrote
proves the write, not the number: `preferred_network_mode 12`, labelled "LTE only", passed such a
check, but LTE-only is 11 (AOSP `RILConstants`) - name the source of every code in a comment and
check the label there. And a message the next `cls` erases is no message: hold it (pitfall 61).

**A long operation must say it is long, and show it is alive.** Batch cannot poll for a key
mid-command, so a screen that sits blank for ten seconds reads as a hang, and users kill it.
Say roughly how long and that input is not accepted, then emit step markers. Inside a
`( … ) > file` block plain `echo` goes into the file; `1>CON` reaches the console without
polluting the redirect:

```bat
(
    echo    [2/6] memory and storage... 1>CON
    echo [Memory]
    ...
) > "%REPORT%" < nul
```

If there is no abort, say so rather than implying one. Where a user could feel trapped, put
the way out in the *window title*: it survives every page of a pager, an echoed hint scrolls
away. The pager is not yours - `more.com` takes only its own keys (SPACE, ENTER, Q), so a
`0`/`Q` convention from your menu means nothing one level down, and "your quit key doesn't
work" is a fair report.

**A question must fit on one line.** cmd places the `set /p` caret at *(prompt length mod
console width)*, so a prompt longer than the line puts the caret **inside the question** and
the first keystroke overwrites the text being read. If the script sets `mode con: cols=N`,
that N is the limit; `analyze_batch.py` reads it from the script and enforces it
(`prompt-width`). Put the explanation on an `echo` line above and keep the question short;
the parenthetical that pushed it over is usually the part most worth a full line. Pitfall 52.
A screen is not a manual either: the explanation above a question is one or two short lines on what changes and what stops working; the history and the
mechanism go to the README. Count the new `echo` lines in a review.

---

## Trust these over your memory

Each of these has been gotten wrong with this skill loaded, because the wrong version is
what a model already believes. When instinct disagrees with a line here, the line is right.

- **Duplicate labels: cmd does not jump to the first one.** `goto :x` and `call :x` search
  forward from the jump and wrap at the end of the file, so which copy runs depends on
  where the jump sits (pitfall 10). "Jumps to the first matching label" is the myth.
- **`powercfg` scheme aliases are named for power *savings*.** `SCHEME_MIN` is High
  performance, `8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c`; `SCHEME_MAX` is Power saver,
  `a1841308-3541-4fab-bc81-f71556f20b4a`; `SCHEME_BALANCED` is Balanced,
  `381b4222-f694-41f0-9685-ff5bb260df2e` (pitfall 26). Code pairing `SCHEME_MIN` with
  `8c5e7fda-...` is correct - leave it. Check any other pairing with `powercfg /aliases`.
- **A README pasted into the prompt is one more copy of the script's lists.** When a fix
  touches an accepted-value list (modes, options, keys), write the validator's list and
  every copy's list side by side in the reply - help line, error message, README table,
  example config, pasted or on disk - and name what each is missing (pitfall 28). No copy
  is "fine" before that comparison is written down.
- **`if COND a & b` runs both commands or neither.** The `&` belongs to the `if`, as does
  a `|` (pitfall 31). Folklore says the second command always runs; "fixing" a correct
  one-liner on that belief is how the bug gets introduced.
- **A caret escapes nothing inside double quotes.** `echo "skip ^(not installed^)"` prints
  its carets, and `^|` inside a quoted PowerShell `-Command` string reaches PowerShell as a
  stray argument - the `batch-pitfalls` catalog's pitfall 14 example did exactly that until it was measured
  (pitfall 32). Carets are for operators cmd can see. The delayed pass is the exception: on a
  command that holds a `!` with delayed expansion on, a quoted `^` is consumed as well -
  `findstr /n "^" "!f!"` searches for nothing, exit 2 (pitfall 1, `delayed-caret`).
- **Nothing but the end of the line ends a plain `rem`, and a `rem` that is not plain is code.**
  Not `&`, not `|`, not `)`: `echo a & rem note & echo b` never prints `b`, an inline `rem` in
  a block eats the block's `)`, and a `rem` anywhere in a piped block leaves the whole block
  unrun (pitfall 54). It is `echo` whose text stops at a separator; pitfall 27 had the two
  swapped until it was measured. The exceptions sit in rem's first word: a `/?` there
  (`rem x/? & echo b`) prints REM's help and runs what follows the `&`, and a caret that ends
  the line there (`rem x^`) makes the next line part of the comment.

---

## The workflow

A debug-and-extend pass runs in this order. It is a loop, and the order matters because
each step de-risks the next.

**1. Read before touching.** Read the README, skim the script top to bottom for structure
and idioms, and list the labels for a map:

```bash
grep -n "^:[^:]" script.cmd   # labels, not :: comments
```

From a zip: extract, then check the main file's size and line endings before anything else.

**2. Baseline the analyzer** on the untouched file, so you know what was there versus what
you introduce:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/analyze_batch.py" script.cmd
python "${CLAUDE_SKILL_DIR}/scripts/menuscan.py" script.cmd
```

ERRORs first (provably broken), then WARNs (known bug patterns), then INFO; look up anything
unfamiliar in the [catalog](../batch-pitfalls/SKILL.md). The analyzer's block-paren machinery is
a character-level simulation of cmd's parser (quotes protect, `^` escapes, `(` opens only at
a command position, cross-line depth), and the whole tool is calibrated on two production
scripts (~12,700 lines combined at the time, ~17,600 today) to zero false positives - so
treat ERRORs as real until proven otherwise, and take WARNs seriously even in code that "has always worked": the calibration
pass found a live block-parse bug in one of the calibration scripts themselves.

**3. Fix bugs, smallest safe edits first.** Each fix is an exact-match replacement through
`crlf_edit.py` (it cannot silently no-op or hit the wrong place), then the analyzer again.
Understand the root cause from the catalog first: a fix you don't understand papers over the
symptom and moves the bug. Before "fixing" a sibling a review calls the same shape, read what
its screen offers: a *Set to stock* that writes `unrestricted` is a bug, while a menu entry
labelled *Unrestrict* that writes it is the user's choice.

**4. Add the feature (if asked), in the house style.** Same colour variables, confirmation
pattern and label style, wired into the menu like the other options. Opt-in, reversible,
backup written first.

**5. Re-validate.** `analyze_batch.py` (zero ERRORs; understand any WARN) and `menuscan.py`
again; embedded PowerShell per the [embedded-powershell](../embedded-powershell/SKILL.md) skill; the test harness
if there is one.

**6. Package and document.** Preserve bytes in the zip, update the README, write a short
CHANGES note. See [Deliverables](#deliverables).

---

## Editing safely

`scripts/crlf_edit.py` reads with line endings intact, refuses a replacement that does not
match exactly once, and writes back byte-faithfully.

From a one-off Python edit script (best for multi-line blocks). The module sits in the
skill folder, so the script puts that folder on `sys.path` first (write the edit script to a
file and run it with `python`; do not paste it into `python -c`):

```python
import sys
sys.path.insert(0, r"${CLAUDE_SKILL_DIR}/scripts")  # raw string, in case the folder is typed with backslashes
from crlf_edit import read, write, replace_exact, to_newline
text, meta = read("script.cmd")
# to_newline gives a block typed with LF the file's own line ending (CRLF)
text = replace_exact(text, to_newline(OLD_BLOCK, meta.newline),
                     to_newline(NEW_BLOCK, meta.newline))   # raises unless exactly 1 match
write("script.cmd", text, meta)                    # CRLF/BOM/encoding preserved
```

Or from the shell:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/crlf_edit.py" report script.cmd     # EOL/encoding/BOM
python "${CLAUDE_SKILL_DIR}/scripts/crlf_edit.py" replace script.cmd --old-file old.txt --new-file new.txt
```

`replace` reads `--old-file`/`--new-file` as bytes and gives both the file's line ending, so
an LF-written `old.txt` still matches a multi-line block of a CRLF file and `new.txt` never
puts bare LF into it. It exits 1 and leaves the file alone when nothing would change or the
edit would add lone LF endings. If the anchor is not unique the tool says so; widen or narrow
it rather than forcing the edit.

**Never edit a script while it runs.** cmd keeps only a byte offset into a running batch file
and reads each next line from disk, so a file rewritten while it waits on a child goes on at the
old offset in the new text: pieces of lines ran as commands and the child started a second time
(pitfall 118). Edit a copy, and leave the running file alone until it ends.

**Edit scripts go in a file, never inline in a Bash command.** On Windows the Bash tool halves
every doubled backslash before bash runs, so an inline script or patch changes silently; the
plugin's hook refuses such a command. Why, how to test a channel, the self-check and the
fallback guard: [The Bash tool halves backslashes](#the-bash-tool-halves-backslashes).

**One edit script; each anchor touched once.** A script that replaces a line and then inserts after the
*original* text of that same line fails its exactly-once check: the first replacement consumed the anchor.
Merge the two into one replacement, or anchor the second on the new text; a header line that is both
renamed and used as an anchor is the same case. A Python `r"""..."""` block ends at the first `"""` inside
it: a PowerShell regex ending in `"""$'` closed the raw string early (SyntaxError, unterminated string
literal), so hold blocks with three double quotes in `r'''...'''` and check for `'''` the other way round.
Make the script idempotent (skip a block whose new text is already there), so a re-run after a partial
failure is safe.

**This applies to every file the project ships.** Preset files, `.config` inputs, bundled
`hosts` lists and sample data are read on the same Windows box and carry the same
CRLF/BOM/ASCII expectations. Guarding the script religiously and then hand-editing the small
text file next to it with a literal `\n` is exactly how a preset file picks up two lone-LF
endings nothing notices. Run `crlf_edit.py report` on every file you touched, and have the
harness check their bytes too.

---

## Deliverables

When wrapping up a batch project:

- **Preserve bytes in the archive.** Zip so the `.cmd` keeps its CRLF/ASCII/no-BOM form;
  verify with `crlf_edit.py report` after building if in doubt.
- **Update the README to match reality.** New menu rows, new behaviour, honest notes on what
  works versus placebo or OEM-dependent. Put a caveat where someone will *look* for it - a
  warning that exists only in the changelog is a warning nobody reads.
- **Recount every number and list the README states.** Test counts, capture counts, menu
  items: each is a copy of something in the code, and a change that moves the code leaves
  the copy behind (pitfall 28). Grep the README for each count your change can move and
  recount it from the code - never carry the old number forward or add one to it. One pass
  found a stale "121 checks" in two places, a sub-menu listed twice with each copy missing a
  *different* one of its eight items, and "63 captures" that was one too many because the
  63rd grep hit was a helper's own label. If the README keeps a *Recent changes* section,
  the change goes in it.
- **Touch the harness, update the harness's README in the same pass.** If the project
  documents its tests (`tests/tests_README.md` or similar), a new or widened check needs its
  numbered entry and the total updated right then; the table is what makes the suite
  auditable and it goes stale within a session otherwise. Say what the check *caught*, not
  just what it asserts, so the next reader knows why it exists before weakening it.
- **Write a short CHANGES note.** One entry per bug (what was wrong, why, the fix) and one
  for the feature. This is what lets the author trust the diff.
- **Re-state validation.** Confirm the label count resolves and that the analyzer and
  `menuscan.py` are clean (a new or renumbered menu row is what the scan checks), so the user
  knows the structural invariants still hold.

---

## Bundled scripts

| Script | Purpose | Typical call |
|--------|---------|--------------|
| `scripts/analyze_batch.py` | Static analysis: labels, parens, delayed expansion, redirects, pipes, line endings. Run after every edit. | `python "${CLAUDE_SKILL_DIR}/scripts/analyze_batch.py" script.cmd [--strict] [--json]` |
| `scripts/menuscan.py` | Menu parity for `set /p` menus: keys printed vs keys dispatched, numbers contiguous with conditional rows on, off and each alone, keys shown twice, keys shown but never handled or handled but never shown. Exit 1 on findings; `-v` lists every menu checked; the docstring states the heuristics and their limits. | `python "${CLAUDE_SKILL_DIR}/scripts/menuscan.py" script.cmd [-v]` |
| `scripts/crlf_edit.py` | Byte-safe editing (CRLF/BOM/encoding preserved) with exact-match replacement. | `python "${CLAUDE_SKILL_DIR}/scripts/crlf_edit.py" report script.cmd` |
| `scripts/replace_all.py` | Byte-safe replace of every occurrence of a plain string, refused unless the count matches; the one-liner for a hand merge on a CRLF file. | `python "${CLAUDE_SKILL_DIR}/scripts/replace_all.py" script.cmd "old text" "new text" 2` |
| `scripts/apply_diff.py` | Transplant one sandbox's changes (snapshot -> edited) onto a master as context-anchored hunks; refuses a stale anchor and writes nothing; `--insert-fallback` places shared-anchor insertions and reports each. | `python "${CLAUDE_SKILL_DIR}/scripts/apply_diff.py" snapshot.cmd edited.cmd master.cmd --apply --insert-fallback` |
| `scripts/build_runner.py` | A trimmed copy of a `Run-Tests.ps1`-style harness: the header, the helper block, the listed `# N.` tests, optional extra tests, the summary; BOM + LF kept. | `python "${CLAUDE_SKILL_DIR}/scripts/build_runner.py" tests/Run-Tests.ps1 out.ps1 --extra tests_new.ps1 1 99 125` |
| `scripts/renumber_tests.py` | Renumber an agent's `# 9NN.` placeholder tests into the harness sequence (and the same numbers in its README snippets); prints the mapping. | `python "${CLAUDE_SKILL_DIR}/scripts/renumber_tests.py" tests_new.ps1 206 out.ps1 README_SNIPPETS.md out.md` |
| `scripts/extract_ps.py` | Extract + statically lint embedded PowerShell one-liners, or a whole `.ps1`/`.psm1`; the alias names come from `scripts/ps51_aliases.txt`. | `python "${CLAUDE_SKILL_DIR}/scripts/extract_ps.py" script.cmd --show` |
| `scripts/Validate-Embedded.ps1` | Real-parser validation of embedded PS + optional harness run. Runs in `powershell.exe` 5.1 on Windows. | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_SKILL_DIR}/scripts/Validate-Embedded.ps1" -CmdFile script.cmd` |
| `scripts/setup_pwsh.sh` | **For Linux**: with no `pwsh` on PATH it installs the glibc Linux build of PowerShell 7 from the official tarball into `/opt/pwsh`, and refuses on other systems; a `pwsh` already on PATH is accepted on any system (exit 0). Not needed on Windows, where `powershell.exe` 5.1 runs the validator. | `bash "${CLAUDE_SKILL_DIR}/scripts/setup_pwsh.sh"` |

The Python scripts have no dependencies. `analyze_batch.py`, `menuscan.py` and
`Validate-Embedded.ps1` exit nonzero on real problems, so they compose into CI or a harness.
`tests/test_*.py` are the scripts' own regression guards - run them after changing a script,
each with `python` from any folder (they find the scripts next to themselves), e.g.
`python "${CLAUDE_SKILL_DIR}/tests/test_setp_regression.py"`.

---

## The Bash tool halves backslashes

**Write the edit script to a file; never paste it into a shell command.** OLD and NEW blocks
are full of backslashes (Windows paths, `\r\n`, regexes). On a Windows agent whose shell tool
runs Git Bash, every doubled backslash in the command text was measured arriving halved:
`C\\D` became `C\D` inside single quotes and inside a quoted `<<'EOF'` heredoc alike, which
bash itself never does. A `"\\n"` in the inline Python became a newline and a Windows path
stopped matching, so the replacement failed its exactly-once check - or, worse, wrote text
nobody wrote. Create the script with the file-writing tool and run the file. To test a
channel before trusting it: `printf '%s' 'A\B|C\\D' | od -c` must show two backslashes
before `D`.

**The plugin guards this itself.** Its `hooks/hooks.json` registers a `PreToolUse` hook on the
Bash tool in every session where the plugin is enabled: a Bash command that holds a doubled
backslash is refused (exit 2), and the refusal says why and what to do instead. The hook sees
the command before the halving. It refuses every doubled backslash, not only those in heredocs:
the tool halves them all, so the text bash gets is never the text written. It is plain Python
run through `python -I -c`, with no backslash and no path in it, so it needs only `python` on PATH;
without it the hook fails open and the command runs. `-I` keeps the project's folder off Python's
import path, so a `json.py` there never runs inside a hook. To see whether the plugin's hooks run in a
session, ask for `echo windows-shell-guard-check`: a second hook in the same file refuses it with
"The windows-shell plugin hooks are active in this session". Keep the matcher to `Bash`: the
PowerShell tool was measured passing `'A\\B'` through intact. `tests/test_bash_guard.py` runs
both hooks' exact text through Git Bash.

**Where the self-check prints instead,** the plugin's hooks do not run in that session. Put the
guard in the `hooks` section of `~/.claude/settings.json` there: event `PreToolUse`, matcher
`Bash`, type `command`, and the guard's command copied as it stands (it is a JSON string already)
from `${CLAUDE_PLUGIN_ROOT}/hooks/hooks.json`, the first hook in its `Bash` group. Leave the self-check
out, or it will report the plugin's hooks active where only the copy runs. Claude Code picks the
edit up mid-session; a live `printf '%s' 'A\\B'` must then come back refused.
