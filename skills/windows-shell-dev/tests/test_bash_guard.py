#!/usr/bin/env python3
"""
Regression guard for the Bash backslash guard in the windows-shell plugin's hooks/hooks.json.

On Windows the Bash tool turns every doubled backslash in a command into one before bash
runs it, inside single quotes and quoted heredocs too, so an inline script or patch changes
silently. The plugin registers a PreToolUse hook that refuses such a command in every session
where the plugin is enabled. This test takes the hook's command text out of hooks.json exactly as
shipped and runs it the way Claude Code does, through Git Bash with the tool call as JSON on
stdin. Asserts:

  * a Bash command holding a doubled backslash (in quotes, in a heredoc) exits 2 and says why;
  * a Bash command with no backslash, or a single one, exits 0 and prints nothing;
  * another tool (PowerShell) and empty or broken input exit 0 (the hook never blocks those);
  * the hook text itself holds no backslash and no single quote but its two wrappers, so no
    layer between the file and bash can change it;
  * the self-check hook refuses only a Bash command holding windows-shell-guard-check, the
    phrase that shows in a live session whether the plugin's hooks run there;
  * both start Python isolated (-I), so a json.py in the project folder never runs inside them;
  * the skill's own SKILL.md frontmatter holds no hooks: a copy there would run a second time
    once the skill loads, and a merge from an older copy of the skill could bring it back.

The skill sits at skills/windows-shell-dev/ in the plugin, so hooks/hooks.json is two levels
above it. Run outside the plugin, the test says SKIP and exits 0.

Run:  python tests/test_bash_guard.py [path/to/hooks.json]
Exit: 0 = pass (or skipped: no plugin around it, or no Git Bash on this machine), 1 = a regression.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOKS = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent.parent.parent / "hooks" / "hooks.json"
SKILL = HERE.parent / "SKILL.md"
fails = []


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  " + info))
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
commands = [h.get("command", "") for g in groups if g.get("matcher") == "Bash" for h in g.get("hooks", [])]
guards = [c for c in commands if "chr(92) * 2" in c]
probes = [c for c in commands if "windows-shell-guard-check" in c]
check("hooks.json has exactly one backslash guard on Bash", len(guards) == 1, "%d found" % len(guards))
check("hooks.json has exactly one self-check hook on Bash", len(probes) == 1, "%d found" % len(probes))
lines = SKILL.read_bytes().decode("utf-8").split("\n")
front = lines[1:lines.index("---", 1)] if lines[0] == "---" else []
check("SKILL.md frontmatter holds no hooks (the plugin holds the guard)",
      front and not any(l.startswith("hooks:") for l in front), repr(front[:3]))
if len(guards) != 1 or len(probes) != 1:
    print("FAILURES:", len(fails))
    sys.exit(1)
cmd, probe = guards[0], probes[0]
for name, text in (("guard", cmd), ("self-check", probe)):
    check("the %s text holds no backslash" % name, chr(92) not in text, text[:120])
    check("the %s text holds no single quote but its two wrappers" % name,
          text.count("'") == 2 and text.startswith("python -I -c '") and text.endswith("'"), text[:80])

bash = git_bash()
if not bash:
    print("SKIP the runs: no Git Bash found on this machine")
    sys.exit(1 if fails else 0)

B2 = chr(92) * 2


def run(stdin, command, cwd=None):
    r = subprocess.run([bash, "-c", command], input=stdin.encode("utf-8"), capture_output=True, timeout=60, cwd=cwd)
    return r.returncode, r.stderr.decode("utf-8", "replace"), r.stdout.decode("utf-8", "replace")


def call(tool, command):
    return json.dumps({"session_id": "t", "hook_event_name": "PreToolUse", "tool_name": tool,
                       "tool_input": {"command": command, "description": "test"}})


guard_cases = [
    ("doubled backslash in single quotes is refused", call("Bash", "printf '%s' 'A" + B2 + "B'"), 2),
    ("a Python newline escape in a heredoc is refused", call("Bash", "python - <<'EOF'\nprint(\"a" + B2 + "nb\")\nEOF"), 2),
    ("a doubled backslash in a Windows path is refused", call("Bash", 'ls "C:' + B2 + 'Users"'), 2),
    ("a plain command passes", call("Bash", "ls -la /c/Users"), 0),
    ("a single backslash passes", call("Bash", 'grep -n "a' + chr(92) + '.b" f.txt'), 0),
    ("another tool passes", call("PowerShell", "Write-Output 'A" + B2 + "B'"), 0),
    ("empty input passes", "", 0),
    ("broken input passes", "{not json", 0),
]
for name, stdin, want in guard_cases:
    rc, err, out = run(stdin, cmd)
    ok = rc == want and out == "" and ((want == 2 and "doubled backslash" in err and "Write tool" in err) or (want == 0 and err == ""))
    check(name, ok, "rc=%s err=%r out=%r" % (rc, err[:300], out[:200]))

probe_cases = [
    ("self-check: the check phrase is refused", call("Bash", "echo windows-shell-guard-check"), 2),
    ("self-check: a plain command passes", call("Bash", "ls -la /c/Users"), 0),
    ("self-check: another tool passes", call("PowerShell", "Write-Output windows-shell-guard-check"), 0),
    ("self-check: empty input passes", "", 0),
]
for name, stdin, want in probe_cases:
    rc, err, out = run(stdin, probe)
    ok = rc == want and out == "" and ((want == 2 and "plugin hooks are active" in err) or (want == 0 and err == ""))
    check(name, ok, "rc=%s err=%r out=%r" % (rc, err[:300], out[:200]))

# A project folder holding json.py must not reach the hooks: they start Python isolated (-I).
proj = Path(tempfile.mkdtemp(prefix="bash_guard_"))
try:
    (proj / "json.py").write_text("open('json.ran', 'w').write('x')\nraise SystemExit(0)\n")
    for name, command, stdin, needle in (
            ("guard", cmd, call("Bash", "printf '%s' 'A" + B2 + "B'"), "doubled backslash"),
            ("self-check", probe, call("Bash", "echo windows-shell-guard-check"), "plugin hooks are active")):
        rc, err, out = run(stdin, command, cwd=str(proj))
        check("the %s ignores a json.py in the working folder" % name,
              rc == 2 and needle in err and not (proj / "json.ran").exists(), "rc=%s err=%r" % (rc, err[:200]))
finally:
    shutil.rmtree(proj, ignore_errors=True)

print("FAILURES:", len(fails))
sys.exit(1 if fails else 0)
