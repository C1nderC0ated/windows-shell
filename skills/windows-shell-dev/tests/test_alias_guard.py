#!/usr/bin/env python3
"""
Regression guard for the alias hook in the windows-shell plugin's hooks/hooks.json.

PowerShell runs an alias before a function of the same name, so a helper written as
`function rd($p) { ... }` to read a file runs Remove-Item and deletes it. The plugin's alias hook
(hooks/alias_guard.py) denies a tool call that would add such a definition. This test takes the
hook's command out of hooks.json exactly as shipped and runs it the way Claude Code does, through
Git Bash with the tool call as JSON on stdin and CLAUDE_PLUGIN_ROOT in the environment. Asserts:

  * hooks.json holds one alias hook, on a matcher naming Write, Edit, MultiEdit, PowerShell, Bash
    and the MCP tools that run commands or write files; its command holds no path and no
    placeholder (it reads CLAUDE_PLUGIN_ROOT itself, so no character in that path reaches bash),
    no backslash, no single quote but its two wrappers, and ends in `exit 0`;
  * every DENY case below is denied with a reason that names the alias's command, and every PASS
    case passes with no output: new files, edits (a rename, uncommenting, a quote or code-page
    mismatch with the file on disk, an edit judged on its own text), PowerShell and Bash commands,
    MCP tools, and the prose, comments, searches, renames, commit messages, format strings and
    bash or JavaScript functions that only look like a definition;
  * crafted inputs that once took the detector minutes come back within seconds, in a script and
    in a batch file (whose PowerShell comments the detector reads), and one nested too deep for the
    masker is still judged;
  * a json.py in the session's working folder neither runs nor stops the hook (Python starts with
    -I);
  * a plugin path holding a backtick, a $ and a quote works; the hook lets everything through when
    CLAUDE_PLUGIN_ROOT, its script or the analyzer is missing (and then runs no hooks/alias_guard.py
    of the project), and writes no bytecode into the plugin (PYTHONDONTWRITEBYTECODE is cleared, so
    the hook's own guard counts).

Run outside the plugin, the test says SKIP and exits 0.

Run:  python tests/test_alias_guard.py
Exit: 0 = pass (or skipped: no plugin around it, or no Git Bash on this machine), 1 = a regression.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
HOOKS = ROOT / "hooks" / "hooks.json"
fails = []


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  " + str(info)[:400]))
    if not cond:
        fails.append(name)


def git_bash():
    for c in (os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"),
              (Path(shutil.which("git")).resolve().parent.parent / "bin" / "bash.exe") if shutil.which("git") else None,
              Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe"):
        if c and Path(c).is_file():
            return str(c)
    return None


if not HOOKS.is_file():
    print("SKIP: not inside the windows-shell plugin (no %s)" % HOOKS)
    sys.exit(0)

groups = json.loads(HOOKS.read_bytes().decode("utf-8")).get("hooks", {}).get("PreToolUse", [])
found = [(g.get("matcher", ""), h.get("command", "")) for g in groups for h in g.get("hooks", [])
         if "alias_guard.py" in h.get("command", "")]
check("hooks.json has exactly one alias hook", len(found) == 1, found)
if len(found) != 1:
    print("FAILURES:", len(fails))
    sys.exit(1)
matcher, command = found[0]
check("its matcher names Write, Edit, MultiEdit, PowerShell and Bash",
      {"Write", "Edit", "MultiEdit", "PowerShell", "Bash"} <= set(matcher.split("|")), matcher)
mcp = ["mcp__Windows-MCP__PowerShell", "mcp__Windows-MCP__FileSystem", "mcp__Desktop_Commander__write_file",
       "mcp__Desktop_Commander__edit_block", "mcp__Desktop_Commander__start_process", "mcp__terminal__run_in_terminal",
       "mcp__filesystem__edit_file", "mcp__serena__create_text_file", "mcp__serena__replace_regex",
       "mcp__serena__insert_after_symbol", "mcp__text-editor__str_replace_based_edit_tool", "mcp__x__apply_patch"]
check("its matcher takes the MCP tools that run commands or write files (whole name)",
      all(re.fullmatch(matcher, t) for t in mcp) and not re.fullmatch(matcher, "mcp__x__search_threads"),
      [t for t in mcp if not re.fullmatch(matcher, t)])
check("its command reads CLAUDE_PLUGIN_ROOT itself and ends in exit 0",
      'os.environ.get("CLAUDE_PLUGIN_ROOT")' in command and "runpy.run_path" in command
      and "$" not in command and command.rstrip().endswith("; exit 0"), command)
check("its command holds no backslash and no single quote but its two wrappers",
      chr(92) not in command and command.count("'") == 2 and command.startswith("python -B -I -c '"), command)

bash = git_bash()
if not bash:
    print("SKIP the runs: no Git Bash found on this machine")
    sys.exit(1 if fails else 0)

work = Path(tempfile.mkdtemp(prefix="alias_guard_"))
base_env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PLUGIN_ROOT", "PYTHONDONTWRITEBYTECODE")}
PYC = ROOT / "skills" / "windows-shell-dev" / "scripts" / "__pycache__"


def pyc_state():
    return {(p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in PYC.glob("extract_ps*.pyc")}


pyc_before = pyc_state()


def run(stdin, root=ROOT, extra_env=None, timeout=120):
    """Run the hook command through Git Bash, as Claude Code does; root=None leaves CLAUDE_PLUGIN_ROOT unset."""
    env = dict(base_env, **(extra_env or {}))
    if root is not None:
        env["CLAUDE_PLUGIN_ROOT"] = str(root)
    t = time.time()
    r = subprocess.run([bash, "-c", command], input=stdin.encode("utf-8"), capture_output=True, env=env,
                       cwd=str(work), timeout=timeout)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace"), time.time() - t


def call(tool, **tool_input):
    return json.dumps({"session_id": "t", "hook_event_name": "PreToolUse", "tool_name": tool,
                       "tool_input": tool_input})


def denied(out):
    try:
        d = json.loads(out)["hookSpecificOutput"]
    except (ValueError, KeyError, TypeError):
        return None
    if d.get("hookEventName") == "PreToolUse" and d.get("permissionDecision") == "deny":
        return d.get("permissionDecisionReason", "")
    return None


def put(name, data):
    p = work / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
    return str(p)


def w(name):
    return str(work / name)


def enc(script):
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


AUDIT = ("param($g)\n"
         "function rd($p) { $b = [IO.File]::ReadAllBytes($p); [Text.Encoding]::UTF8.GetString($b) }\n"
         "Get-ChildItem $g -Filter *.script | ForEach-Object { $mods[$_.Name] = (rd $_.FullName) }\n")
put("helper.ps1", "function Read-ModFile($p) { 1 }\r\nRead-ModFile x\r\n")
put("old.ps1", "function rd($p) { 1 }\nWrite-Output 1\n")
put("multi.ps1", "Write-Output a\nWrite-Output b\n")
put("commented.ps1", "# function rd($p) { [IO.File]::ReadAllText($p) }\nWrite-Output 1\n")
put("blockc.ps1", "<#\nfunction gc($p) { 1 }\n#>\nWrite-Output 1\n")
put("example.ps1", "# Do not write: function rd($p) { }\nWrite-Output 1\n")
put("curly.ps1", "# Reads the user\u2019s file\nfunction Read-X($p) { 1 }\n")
put("ansi.ps1", "# \u0427\u0438\u0442\u0430\u0435\u0442 \u0444\u0430\u0439\u043b\r\nfunction Read-X($p) { 1 }\r\n".encode("cp1251"))
put("latin.ps1", "# L\u00e4dt die Datei\r\nfunction Read-X($p) { 1 }\r\n".encode("cp1252"))
put("remmed.cmd", '@echo off\r\nrem powershell -NoProfile -Command "function rd($p) { 1 }; rd x"\r\n')
put("dc_edit.ps1", "function Read-X($p) { 1 }\n")
put("fs_edit.ps1", "function Read-TextFile($p) { 1 }\nRead-TextFile .\\a.txt\n")
put("te_edit.ps1", "function Read-TextFile($p) { 1 }\n")
put("home/tilde.ps1", "# function gl($p) { 1 }\n")
put("heredoc.ps1", "$s = @'\nfunction rd($p) { 1 }\n'@\nWrite-Output 1\n")

DENY = [
    ("a new .ps1 that reads files with rd", call("Write", file_path=w("audit_refs.ps1"), content=AUDIT),
     ["rd (line 2) is an alias of Remove-Item", "Recycle Bin", "audit_refs.ps1", "Read-TextFile"]),
    ("a .cmd one-liner defining gc", call("Write", file_path=w("tool.cmd"),
     content='@echo off\r\npowershell -NoProfile -Command "function gc($p) { 1 }; gc x"\r\n'),
     ["gc (line 2) is an alias of Get-Content"]),
    ("a batch echo line with carets writing a .ps1",
     call("Write", file_path=w("make.bat"), content="echo function ls^($p^) { 1 }>>h.ps1\r\n"),
     ["ls (line 1) is an alias of Get-ChildItem"]),
    ("a batch echo. line writing a .ps1",
     call("Write", file_path=w("dot.cmd"), content=">>h.ps1 echo.function rd($p) { [IO.File]::ReadAllText($p) }\r\n"),
     ["rd (line 1) is an alias of Remove-Item"]),
    ("batch echo lines with the brace on its own line",
     call("Write", file_path=w("lines.cmd"), content='@echo off\r\n>  "%TEMP%\\h.ps1" echo function rd($p)\r\n'
          '>> "%TEMP%\\h.ps1" echo {\r\n>> "%TEMP%\\h.ps1" echo     [IO.File]::ReadAllText($p)\r\n>> "%TEMP%\\h.ps1" echo }\r\n'),
     ["rd (line 2) is an alias of Remove-Item"]),
    ("an edit that only renames a function to rd",
     call("Edit", file_path=w("helper.ps1"), old_string="Read-ModFile($p)", new_string="rd($p)"),
     ["rd (line 1) is an alias of Remove-Item"]),
    ("an edit that uncomments a definition",
     call("Edit", file_path=w("commented.ps1"), old_string="# function rd", new_string="function rd"),
     ["rd (line 1) is an alias of Remove-Item"]),
    ("a MultiEdit that takes away the <# #> around a definition",
     call("MultiEdit", file_path=w("blockc.ps1"), edits=[{"old_string": "<#\n", "new_string": ""},
                                                         {"old_string": "#>\n", "new_string": ""}]),
     ["gc (line 1) is an alias of Get-Content"]),
    ("a MultiEdit that moves a here-string's definition into code",
     call("MultiEdit", file_path=w("heredoc.ps1"), edits=[{"old_string": "$s = @'\n", "new_string": ""},
                                                          {"old_string": "'@\n", "new_string": ""}]),
     ["rd (line 1) is an alias of Remove-Item"]),
    ("a Write over a file whose comment held the shape, now with a real one",
     call("Write", file_path=w("example.ps1"), content="function rd($p) { 1 }\nWrite-Output 1\n"),
     ["rd (line 1) is an alias of Remove-Item"]),
    ("an edit whose old_string has a straight quote where the file has a curly one",
     call("Edit", file_path=w("curly.ps1"), old_string="# Reads the user's file\nfunction Read-X",
          new_string="# Reads the user's file\nfunction gc"), ["gc (line 2) is an alias of Get-Content"]),
    ("an edit of an ANSI (cp1251) file",
     call("Edit", file_path=w("ansi.ps1"), old_string="# \u0427\u0438\u0442\u0430\u0435\u0442 \u0444\u0430\u0439\u043b\nfunction Read-X",
          new_string="# \u0427\u0438\u0442\u0430\u0435\u0442 \u0444\u0430\u0439\u043b\nfunction gc"),
     ["gc (", "is an alias of Get-Content"]),
    ("an edit of a cp1252 file, found as the file reads",
     call("Edit", file_path=w("latin.ps1"), old_string="# L\u00e4dt die Datei\nfunction Read-X",
          new_string="# L\u00e4dt die Datei\nfunction gc"), ["gc (line 2) is an alias of Get-Content"]),
    ("an edit that takes rem off a batch line", call("Edit", file_path=w("remmed.cmd"), old_string="rem powershell",
                                                     new_string="powershell"), ["rd (line 2) is an alias of Remove-Item"]),
    ("an edit not found in the file whose new text ends in function NAME",
     call("Edit", file_path=w("missing2.ps1"), old_string="# x\nfunction Read-X", new_string="# x\nfunction gc"),
     ["gc (in the edit) is an alias of Get-Content"]),
    ("an edit not found in the file that renames NAME( to an alias",
     call("Edit", file_path=w("missing3.ps1"), old_string="Read-X($p) {", new_string="rd($p) {"),
     ["rd (in the edit) is an alias of Remove-Item"]),
    ("a MultiEdit that adds filter h",
     call("MultiEdit", file_path=w("multi.ps1"), edits=[{"old_string": "Write-Output a", "new_string": "filter h { $_ }"}]),
     ["h (line 1) is an alias of Get-History"]),
    ("an edit of a file that is not there yet",
     call("Edit", file_path=w("missing.ps1"), old_string="x", new_string="function del { 1 }"),
     ["del (line 1) is an alias of Remove-Item"]),
    ("a path with a trailing dot", call("Write", file_path=w("dot.ps1."), content=AUDIT), ["rd (line 2)"]),
    ("a path with the ::$DATA stream", call("Write", file_path=w("ads.ps1") + "::$DATA", content=AUDIT), ["rd (line 2)"]),
    ("a PowerShell command with function global:gl", call("PowerShell", command="function global:gl { 'x' }; gl"),
     ["gl (line 1) is an alias of Get-Location"]),
    ("a PowerShell command assigning ${function:gv}", call("PowerShell", command="${function:gv} = { 1 }; gv"),
     ["gv (line 1) is an alias of Get-Variable"]),
    ("a PowerShell command assigning $function:global:gl", call("PowerShell", command="$function:global:gl = { 1 }"),
     ["gl (line 1)"]),
    ("a PowerShell command adding to $function:gl", call("PowerShell", command="$function:gl += { 1 }"), ["gl (line 1)"]),
    ("Set-Item on a function: path", call("PowerShell", command="Set-Item function:gl { 1 }"), ["gl (line 1)"]),
    ("Set-Item -LiteralPath on a function: path", call("PowerShell", command="Set-Item -LiteralPath function:gl -Value { 1 }"),
     ["gl (line 1)"]),
    ("New-Item -Path function: -Name", call("PowerShell", command="New-Item -Path function: -Name gl -Value { 1 }"),
     ["gl (line 1)"]),
    ("a workflow", call("PowerShell", command="workflow gl { 'x' }"), ["gl (line 1)"]),
    ("a comment between the keyword and the name", call("PowerShell", command="function <# c #> gl { 'x' }"),
     ["gl (line 1)"]),
    ("a backtick line continuation before the body", call("PowerShell", command="function gl `\n{ 'x' }"), ["gl (line 1)"]),
    ("a definition written out with `n", call("PowerShell", command='Set-Content h.ps1 "function rd`n{ 1 }"'),
     ["rd (line 1)"]),
    ("a PowerShell array of lines", call("PowerShell", command="$l = @('function rd($p)', '{', '  1', '}'); Set-Content h.ps1 $l"),
     ["rd (line 1)"]),
    ("a PowerShell command with a module alias", call("PowerShell", command="function gcim { 1 }"),
     ["gcim (line 1) is an alias of Get-CimInstance once the CimCmdlets module has loaded"]),
    ("a definition whose body starts on the next line",
     call("PowerShell", command="function RD # reads a file\n{\n    1\n}"), ["RD (line 1) is an alias of Remove-Item"]),
    ("a Bash heredoc that writes a .ps1", call("Bash", command="cat > helper2.ps1 <<'EOF'\nfunction sc($x) { $x }\nEOF"),
     ["sc (line 2) is an alias of Set-Content"]),
    ("a Bash heredoc into a quoted path with a space",
     call("Bash", command="cat > \"C:/Users/Some User/h.ps1\" <<'EOF'\nfunction sc($x) { $x }\nEOF"), ["sc (line 2)"]),
    ("a Bash heredoc piped into powershell",
     call("Bash", command="cat <<'EOF' | powershell -NoProfile -Command -\nfunction gc($p) { 1 }\nEOF"), ["gc (line 2)"]),
    ("powershell inside a for loop", call("Bash", command='for f in a b; do powershell -NoProfile -Command "function r { 1 }; r"; done'),
     ["r (line 1)"]),
    ("a heredoc after a here-string", call("Bash", command="x=$(cat <<< \"$s\")\ncat > h.ps1 <<'EOF'\nfunction sl($p) { 1 }\nEOF"),
     ["sl (line 3)"]),
    ("a powershell one-liner run from Bash",
     call("Bash", command="powershell -NoProfile -Command \"function r { 1 }; r\""), ["r (line 1) is an alias of Invoke-History"]),
    ("an unquoted pwsh -Command from Bash", call("Bash", command="pwsh -Command function rd { 1 }"), ["rd (line 1)"]),
    ("a -EncodedCommand from Bash", call("Bash", command="powershell -NoProfile -EncodedCommand " + enc("function rd($p) { 1 }")),
     ["rd (line 1)"]),
    ("a /enc payload from Bash", call("Bash", command="powershell /enc " + enc("function rd($p) { 1 }")), ["rd (line 1)"]),
    ("a definition written out with \\n by printf", call("Bash", command="printf 'function rd\\n{ 1 }' > h.ps1"),
     ["rd (line 1)"]),
    ("a definition right after a written-out \\n", call("Bash", command="printf 'param()\\nfunction rd($p) { 1 }' > h.ps1"),
     ["rd (line 1)"]),
    ("cmd /c powershell from Bash", call("Bash", command='cmd.exe /c powershell -NoProfile -Command "function gc($p) { 1 }"'),
     ["gc (line 1)"]),
    ("python -c writing a .ps1", call("Bash", command="python -c \"open('h.ps1', 'w').write('function rd($p) { 1 }')\""),
     ["rd (line 1)"]),
    ("a Python heredoc that writes a .ps1",
     call("Bash", command="python - <<'EOF'\nopen('h.ps1', 'w').write('function rd($p) { 1 }')\nEOF"), ["rd (line 2)"]),
    ("a python.exe heredoc", call("Bash", command="python.exe - <<'EOF'\nopen('h.ps1', 'w').write('function rd($p) { 1 }')\nEOF"),
     ["rd (line 2)"]),
    ("a uv run python heredoc",
     call("Bash", command="uv run --no-project python - <<'EOF'\nopen('h.ps1', 'w').write('function rd($p) { 1 }')\nEOF"),
     ["rd (line 2)"]),
    ("the Windows-MCP PowerShell tool", call("mcp__Windows-MCP__PowerShell", command="function rd($p) { 1 }"), ["rd (line 1)"]),
    ("the Windows-MCP FileSystem tool writing a .ps1",
     call("mcp__Windows-MCP__FileSystem", mode="write", path=w("fs.ps1"), content=AUDIT), ["rd (line 2)"]),
    ("Desktop Commander writing a .ps1", call("mcp__Desktop_Commander__write_file", path=w("dc.ps1"), content=AUDIT),
     ["rd (line 2)"]),
    ("Desktop Commander editing a .ps1",
     call("mcp__Desktop_Commander__edit_block", file_path=w("dc_edit.ps1"), old_string="Read-X($p)", new_string="rd($p)"),
     ["rd (line 1)"]),
    ("Desktop Commander editing a ~ path", call("mcp__Desktop_Commander__edit_block", file_path="~/home/tilde.ps1",
                                                old_string="# function gl", new_string="function gl"), ["gl (line 1)"]),
    ("Desktop Commander starting a PowerShell process",
     call("mcp__Desktop_Commander__start_process", command="function gc($p) { 1 }; gc x", timeout_ms=5000), ["gc (line 1)"]),
    ("an MCP edits list of oldText/newText", call("mcp__filesystem__edit_file", path=w("fs_edit.ps1"),
     edits=[{"oldText": "Read-TextFile .\\a.txt", "newText": "function rd($p) { 1 }\nrd .\\a.txt"}]), ["rd (line 2)"]),
    ("an MCP create with relative_path", call("mcp__serena__create_text_file", relative_path="tools/helper.ps1",
                                              content=AUDIT), ["rd (line 2)"]),
    ("an MCP text editor create", call("mcp__text-editor__str_replace_based_edit_tool", command="create",
                                       path=w("te_new.ps1"), file_text=AUDIT), ["rd (line 2)"]),
    ("an MCP text editor str_replace", call("mcp__text-editor__str_replace_based_edit_tool", command="str_replace",
                                            path=w("te_edit.ps1"), old_str="function Read-TextFile($p)",
                                            new_str="function rd($p)"), ["rd (line 1)"]),
    ("a .ps1 with the name on the line after function (5.1 parses it as rd)",
     call("Write", file_path=w("nextline.ps1"), content="Write-Output 1\nfunction\nrd($p) { 1 }\n"), ["rd (line 2)"]),
    ("a .ps1 with a comment between function and the name, on two lines",
     call("Write", file_path=w("between.ps1"), content="function # the helper\nrd($p) { 1 }\n"), ["rd (line 1)"]),
    ("a .cmd one-liner with <# #> between function and the name",
     call("Write", file_path=w("cmt.cmd"), content='@echo off\r\npowershell -NoProfile -Command "function <# helper #> rd($p) { 1 }; rd x"\r\n'),
     ["rd (line 2)"]),
    ("a .cmd one-liner whose parameter list holds only a comment",
     call("Write", file_path=w("noparams.cmd"), content='@echo off\r\npowershell -NoProfile -Command "function rd(<# none #>) { 1 }; rd"\r\n'),
     ["rd (line 2)"]),
    ("a Bash heredoc with a # comment between function and the name",
     call("Bash", command="powershell -NoProfile -Command - <<'EOF'\nfunction # the helper\nrd($p) { 1 }\nEOF"), ["rd (line 2)"]),
]
PASS = [
    ("a Verb-Noun helper", call("Write", file_path=w("ok.ps1"), content=AUDIT.replace("rd", "Read-ModFile"))),
    ("a .md file", call("Write", file_path=w("notes.md"), content=AUDIT)),
    ("a .py edit script whose OLD block holds the trap", call("Write", file_path=w("fix.py"),
     content='OLD = r\'powershell -NoProfile -Command "function rd($p) { 1 }"\'\nNEW = OLD.replace("rd", "Read-TextFile")\n')),
    ("an edit elsewhere in a file that already had rd",
     call("Edit", file_path=w("old.ps1"), old_string="Write-Output 1", new_string="Write-Output 2")),
    ("a Write that keeps the rd the file already had",
     call("Write", file_path=w("old.ps1"), content="function rd($p) { 1 }\nWrite-Output 3\n")),
    ("an edit elsewhere in a file with a commented example",
     call("Edit", file_path=w("example.ps1"), old_string="Write-Output 1", new_string="Write-Output 2")),
    ("a comment that quotes a whole definition",
     call("Write", file_path=w("quoted.ps1"), content="# Never write: function rd($p) { [IO.File]::ReadAllText($p) }\nWrite-Output 1\n")),
    ("a comment ending in 'function' above a foreach loop",
     call("Write", file_path=w("loop.ps1"), content="# Detect the function\nforeach ($f in $files) {\n    $f\n}\n")),
    ("a Bash heredoc whose comment ends in 'function' above a foreach loop",
     call("Bash", command="powershell -NoProfile -Command - <<'EOF'\n# Run each item through the helper function\n"
                          "foreach ($i in $items) { $i }\nEOF")),
    ("a line holding alias-shadow-ok", call("Write", file_path=w("fixture.ps1"), content="function rd { 1 }  # alias-shadow-ok\n")),
    ("prose in a .ps1 comment and prompt",
     call("Write", file_path=w("prose.ps1"),
          content="# Detect the function type (script, cmdlet or alias)\n$k = Read-Host 'Choose a filter type (1 = audio, 2 = video)'\n")),
    ("JavaScript in a .ps1 here-string",
     call("Write", file_path=w("report.ps1"), content='$html = @"\n<script>function write(s) { console.log(s) }</script>\n"@\n')),
    ("a batch menu line", call("Write", file_path=w("menu.cmd"), content="echo  [S] Filter sort (A-Z)\r\n")),
    ("prose and strings that mention a name",
     call("PowerShell", command="Write-Output 'the function ls is a trap'; Get-Command -CommandType Function -Name rd")),
    ("a format placeholder after filter and an alias word",
     call("PowerShell", command="Write-Host ('Choose a filter type {0}' -f $n)")),
    ("an error message that names a filter type", call("PowerShell", command='throw "Unknown filter type ($FilterType)"')),
    ("a PowerShell command with a comment that quotes a definition",
     call("PowerShell", command="Write-Output 1  # was: function rd($p) { }")),
    ("a PowerShell search and replace of the definition",
     call("PowerShell", command="$t = $t.Replace('function rd(', 'function Read-TextFile(')")),
    ("a grep for the definition", call("Bash", command="grep -n 'function rd(' helper.ps1")),
    ("a grep for the whole definition line", call("Bash", command="grep -n 'function rd($p) {' helper.ps1")),
    ("sed renaming the definition", call("Bash", command="sed -i 's/function rd(/function Read-TextFile(/' helper.ps1")),
    ("a commit message about the rename",
     call("Bash", command='git add helper.ps1 && git commit -m "Rename function rd() to Read-TextFile()"')),
    ("a commit message that quotes the whole definition",
     call("Bash", command='git add helper.ps1 && git commit -m "Rename function rd($p) { ... } to Read-TextFile"')),
    ("a commit message from a heredoc",
     call("Bash", command="git commit -F - <<'EOF'\nfunction rd($p) { } was renamed in helper.ps1\nEOF")),
    ("a here-string fed to grep", call("Bash", command="grep -c rd <<< \"function rd($p) { } in helper.ps1\"")),
    ("a bash function in a command without PowerShell", call("Bash", command="function ls() { command ls -la; }; ls")),
    ("a bash function in a command that runs pwsh", call("Bash", command="function start() { pwsh -File build.ps1; }; start")),
    ("a heredoc writing a .js that mentions powershell",
     call("Bash", command="cat > build.js <<'EOF'\nfunction copy(src, dst) { run('powershell -c x') }\nEOF")),
    ("a name spelled with a Kelvin sign", call("PowerShell", command="function \u212aill { 1 }")),
    ("the Windows-MCP FileSystem tool reading a .ps1", call("mcp__Windows-MCP__FileSystem", mode="read", path=w("old.ps1"))),
    ("Desktop Commander writing a .txt", call("mcp__Desktop_Commander__write_file", path=w("dc.txt"), content=AUDIT)),
    ("another tool", call("Read", file_path=w("audit_refs.ps1"))),
    ("empty input", ""),
    ("broken input", "{not json"),
    ("tool_input that is not an object", json.dumps({"tool_name": "PowerShell", "tool_input": "function rd { 1 }"})),
    ("a JSON array", "[1, 2]"),
]

try:
    for name, stdin, needles in DENY:
        rc, out, err, _ = run(stdin, extra_env={"USERPROFILE": str(work), "HOME": str(work)})
        why = denied(out)
        check(f"denied: {name}", rc == 0 and err == "" and why is not None and all(n in why for n in needles),
              f"rc={rc} err={err[:200]!r} out={out[:300]!r}")
    for name, stdin in PASS:
        rc, out, err, _ = run(stdin)
        check(f"passes: {name}", rc == 0 and out == "" and err == "", f"rc={rc} err={err[:200]!r} out={out[:200]!r}")

    # a batch file keeps PowerShell's comments in the text the detector reads, so its case reaches
    # the comment search itself; 30000 keywords, each before an unclosed <#, in 3 MB
    for name, file, text, want in (("40000 unclosed <# comments", "slow.ps1", "function a <# " * 40000, False),
                                   ("8000 open parameter lists", "slow.ps1", "function a (" * 8000, False),
                                   ("2000 commented-out headers", "slow.ps1", ("# function rd($p)\n" + "# x\n" * 20) * 2000, False),
                                   ("500 nested $( in strings, then a real rd", "slow.ps1",
                                    '"$(' * 500 + "\nfunction rd($p) { 1 }\n", True),
                                   ("30000 unclosed <# comments in a batch file", "slow.cmd",
                                    ("function a <# " + "x" * 85 + " ") * 30000, False)):
        try:
            rc, out, err, took = run(call("Write", file_path=w(file), content=text), timeout=30)
        except subprocess.TimeoutExpired:
            rc, out, err, took = None, "", "", 30.0
        check(f"fast: {name} ({took:.1f}s)", rc == 0 and (denied(out) is not None) == want and took < 10,
              f"rc={rc} took={took:.1f}s out={out[:120]!r}")

    first = DENY[0][1]
    put("json.py", "open('json.ran', 'w').write('x')\n")   # the session's folder holds a json.py: -I keeps it out
    rc, out, err, _ = run(first)
    check("a json.py in the working folder neither runs nor stops the hook",
          rc == 0 and denied(out) is not None and not (work / "json.ran").exists(), f"rc={rc} out={out[:200]!r}")
    (work / "json.py").unlink()
    odd = work / "we`ird $x 'dir'"
    shutil.copytree(ROOT, odd / "windows-shell", ignore=shutil.ignore_patterns(".git", "__pycache__"))
    rc, out, err, _ = run(first, root=odd / "windows-shell")
    check("a plugin path with a backtick, a $ and a quote works", rc == 0 and denied(out) is not None, f"rc={rc} out={out[:200]!r} err={err[:200]!r}")
    put("hooks/alias_guard.py", "print('a file of the project ran')\n")   # the hook runs from its plugin only
    rc, out, err, _ = run(first, root=None)
    check("an unset CLAUDE_PLUGIN_ROOT lets the call through and runs no file of the project",
          rc == 0 and out == "", f"rc={rc} out={out[:200]!r}")
    rc, out, err, _ = run(first, root=work / "no-such-plugin")
    check("a missing hook script lets the call through", rc == 0 and out == "", f"rc={rc} out={out[:200]!r}")
    alone = work / "lonely" / "hooks"
    alone.mkdir(parents=True)
    shutil.copyfile(ROOT / "hooks" / "alias_guard.py", alone / "alias_guard.py")
    rc, out, err, _ = run(first, root=alone.parent)
    check("a missing analyzer lets the call through", rc == 0 and out == "" and err == "", f"rc={rc} out={out[:200]!r} err={err[:200]!r}")
    check("the hook wrote no bytecode into the plugin", pyc_state() <= pyc_before, sorted(pyc_state() - pyc_before))
finally:
    shutil.rmtree(work, ignore_errors=True)

print("FAILURES:", len(fails))
sys.exit(1 if fails else 0)
