# windows-shell

A Claude Code plugin for large Windows batch and cmd scripts (`.cmd`, `.bat`) and the PowerShell
inside them: menu-driven tools, tweakers, ADB and registry front-ends, installers. Four skills and
two guard hooks; each skill loads only when a task reaches it.

## What it does

- **`windows-shell-dev`**: the core. A review, fix, feature and validate workflow for big `.cmd`
  and `.bat` files, the rules that keep their bytes intact, a static analyzer, a menu scanner,
  byte-safe editing tools and their regression tests. The other skills name and call its scripts.
- **`embedded-powershell`**: the PowerShell a batch tool runs: Windows PowerShell 5.1 rules and
  what differs from PowerShell 7 (the analyzer flags what 5.1 rejects and what it runs
  differently), quoting through cmd, native-tool stderr, JSON arrays, what `Add-Type` costs at
  startup, an animation drawn while a prompt waits, and validating one-liners with the real parser.
- **`batch-testing`**: static harnesses, driver tests against stubs, mutation testing, probes
  that do not lie, and several agents working on one script.
- **`batch-pitfalls`**: a catalog of 126 pitfalls, most of them measured, with symptom, cause and
  fix, in eight topic files; the majority are review rules no analyzer can flag.
- **A backslash guard**, always on while the plugin is enabled: it refuses a Bash command that
  holds a doubled backslash, because on Windows the Bash tool halves every doubled backslash before
  bash runs, so an inline script or patch changes silently. Write the script to a file and run the file.
- **An alias guard**, always on as well: it refuses a PowerShell function named like an alias,
  because PowerShell runs the alias instead. A `function rd` written to read files runs
  Remove-Item and deletes them, past the Recycle Bin. It watches the `.ps1`, `.psm1`, `.cmd` and
  `.bat` files Claude writes or edits, PowerShell commands, the parts of Bash commands that reach
  PowerShell, and MCP tools that run commands or write files. A comment, a search, a commit
  message or another language's function that only looks like a definition passes.

## Install

**Claude Code** 2.1.275 or later, in a session:

```
/plugin install windows-shell --marketplace C1nderC0ated/windows-shell
```

Or in two steps, which also works on older versions:

```
/plugin marketplace add C1nderC0ated/windows-shell
/plugin install windows-shell@windows-shell
```

**Claude apps** (claude.ai and the desktop app): under Customize > Plugins, choose Add > Add
marketplace and enter `C1nderC0ated/windows-shell`. Or download `windows-shell-plugin.zip` from the
[latest release](https://github.com/C1nderC0ated/windows-shell/releases/latest) and choose Add >
Upload plugin. Hooks run in Claude Code and Cowork, not in chat.

**Needs** Windows with Python 3: the hooks call `python`, and without it they let every command
through. On Windows the Bash tool runs Git Bash, which the backslash guard watches. The bundled
tests run on Windows.

## Check that the hooks run

Ask Claude to run `echo windows-shell-guard-check` **with the Bash tool**. If it comes back refused
with "The windows-shell plugin hooks are active in this session", the plugin's hooks run in that
session. If the text is printed, they do not; there, copy the guard (the first hook in
`hooks/hooks.json`, without the self-check) into `~/.claude/settings.json`. Through the PowerShell
tool the text is always printed: the backslash guard watches only the Bash tool, the one that
halves backslashes.

To check the alias guard, ask Claude to write `function rd { }` into a new file `alias-check.ps1`.
It should come back refused with "Blocked by the windows-shell plugin". If the file is written
instead, the alias guard does not run in that session; delete the file, which only defines a
function and never runs.

**Another copy of `windows-shell-dev`.** If a skill named `windows-shell-dev` is already installed
some other way (a standalone upload, or another plugin that bundles a copy), disable or remove that
copy and any `skillOverrides` entry that names it: the plugin's core skill has the same name, and
with both enabled an agent may load either one.

## Data

Nothing is sent anywhere: the hooks read the tool call, and the file an edit changes, on their own
machine, and the scripts work on local files.

## Credits and license

Thanks to mamoru, whose adaptation of an earlier version contributed the `${CLAUDE_SKILL_DIR}`
script paths, the Windows PowerShell 5.1 version of `Validate-Embedded.ps1`, the safety refusals and
`to_newline` in `crlf_edit.py`, the Linux-only `setup_pwsh.sh`, the CRLF test fixtures, and the rule
that embedded PowerShell is written for 5.1.

Copyright (C) 2026 C1nderC0ated. Licensed under the GNU General Public License v3.0; see
[LICENSE](LICENSE).
