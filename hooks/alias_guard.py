#!/usr/bin/env python3
"""PreToolUse hook of the windows-shell plugin: refuse a PowerShell function named like an alias.

PowerShell runs an alias before a function of the same name, so a helper written as
`function rd($p) { ... }` to read a file never runs: every call to rd runs Remove-Item and
deletes the file, past the Recycle Bin. Claude Code sends the tool call as JSON on stdin; the hook
denies it when it would add such a definition:

  * Write, Edit or MultiEdit of a .ps1, .psm1, .cmd or .bat file, when the file would then hold
    more of them than it does now - in its text without comments, or in its code alone, so
    uncommenting one counts and a comment that quotes one does not;
  * a PowerShell tool command (comments left out), the script of a -EncodedCommand included;
  * the parts of a Bash command that PowerShell or a script file receives: a command that runs
    powershell or pwsh or redirects into a script file, the commands piped together with one, a
    heredoc fed to one of those or to an interpreter whose heredoc or command line names a script
    file, and the quoted text of those commands. A bash function, a search or a commit message
    is not PowerShell and passes;
  * an MCP tool that runs a command or PowerShell, or writes or edits such a file.

The alias names (scripts/ps51_aliases.txt) and what counts as a definition (the body's { follows
the name, so prose passes) come from the core skill's extract_ps.py, which the analyzer uses too.
A definition whose line holds alias-shadow-ok passes: a fixture that defines one on purpose and
never runs. A file that exists but cannot be read counts as empty, so the change is judged on its
own text. Anything unexpected (no input, broken JSON, a missing analyzer, an error in the hook)
lets the call through, and the command in hooks.json ends in `exit 0`: a broken guard must never
block work.
"""
import base64
import bisect
import collections
import json
import locale
import os
import re
import shlex
import sys

MARK = "alias-shadow-ok"
KINDS = {".ps1": "ps", ".psm1": "ps", ".cmd": "batch", ".bat": "batch"}
EXT = r"\.(?:ps1|psm1|cmd|bat)"
HINT_RE = re.compile(r"(?i)\b(?:powershell|pwsh)\b|" + EXT + r"\b")
KEYWORD_HINT_RE = re.compile(r"(?i)function|filter|workflow")
SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "skills", "windows-shell-dev", "scripts")
QUOTES = str.maketrans("\u2018\u2019\u201a\u201b\u201c\u201d\u201e", "''''\"\"\"")
DEVICE_RE = re.compile(r"(?i)^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?$")
READ_MAX = 20 * 1024 * 1024
BATCH_COMMENT_RE = re.compile(r"(?im)^[ \t]*@?(?:rem(?![^\s.:/\\(])|::(?![\w-]+~))[^\n]*")
ENCODED_RE = re.compile(r"(?i)(?:(?<![\w-])-|(?<![\w/])//?|[\u2013\u2014])(?:e|ec|en\w*)\s+['\"]?([A-Za-z0-9+/]{8,}={0,2})")
HEREDOC_RE = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]*)'|\"([^\"\n]*)\"|\\?([A-Za-z_][\w.-]*))")
WRITE_RE = re.compile(r"(?i)(?:>>?|\btee\b(?:\s+-a)?)\s*(?:\"[^\"\n]*" + EXT + r"\"|'[^'\n]*" + EXT
                      + r"'|[^\s'\";&|<>]*" + EXT + r"\b)")
VAR_WRITE_RE = re.compile(r"(?:>>?|\btee\b(?:\s+-a)?)\s*\"?\$")
ASSIGN_RE = re.compile(r"[A-Za-z_]\w*=")
SKIP_ARG_RE = re.compile(r"^(?:-.*|\d+[smhd]?)$")
PS_NAMES = {"powershell", "pwsh"}
INTERPRETERS = {"python", "python3", "py", "perl", "node", "ruby", "php", "bash", "sh"}
LEAD_WORDS = {"sudo", "env", "exec", "time", "timeout", "nohup", "command", "builtin", "nice", "xargs",
              "winpty", "stdbuf", "do", "then", "else", "elif", "if", "while", "until", "!"}
TAIL_RE = re.compile(r"(?i)(?<![\w$-])(?:function|filter|workflow)\s+(?:(?:global|script|local|private):)?"
                     r"([A-Za-z_][A-Za-z0-9_-]*)\s*$")
HEAD_RE = re.compile(r"(?i)\s*(?:(?:global|script|local|private):)?([A-Za-z_][A-Za-z0-9_-]*)\s*[({]")
MCP_ACTS = ("powershell", "pwsh", "process", "command", "terminal", "shell", "exec", "run", "script", "interact")
CODE_KEYS = {"command", "code", "script", "input", "commands", "cmd"}
CONTENT_KEYS = {"content", "contents", "text", "data", "body", "file_text", "new_content", "newcontent"}
PATH_KEYS = {"file_path", "filepath", "path", "file", "filename", "relative_path", "relativepath", "target_file", "targetfile"}
OLD_KEYS = ("old_string", "old_str", "oldtext", "old_text", "old", "search")
NEW_KEYS = ("new_string", "new_str", "newtext", "new_text", "new", "replace")


def norm(text):
    return str(text or "").replace("\r\n", "\n").replace("\r", "\n")


def file_kind(path):
    """"ps", "batch" or None. Windows drops trailing dots and spaces and the ::$DATA stream name,
    so x.ps1. and x.ps1::$DATA are x.ps1."""
    p = str(path or "").strip().rstrip(". ")
    if p.lower().endswith("::$data"):
        p = p[:-7].rstrip(". ")
    return KINDS.get(os.path.splitext(p)[1].lower())


def hinted(text):
    return bool(HINT_RE.search(text))


def decoded(text):
    """(offset, script) of each -EncodedCommand payload (base64 of UTF-16LE) in a text that names
    PowerShell; the offset is the switch's. /enc and a dash other than - are read too."""
    low = text.lower()
    if "powershell" not in low and "pwsh" not in low:
        return []
    found = []
    for m in ENCODED_RE.finditer(text):
        try:
            found.append((m.start(), norm(base64.b64decode(m.group(1), validate=True).decode("utf-16-le"))))
        except ValueError:
            continue
    return found


def definitions(ep, text, marked=None, spans=None):
    """(name, command, module, line) of each alias-named definition in text, a -EncodedCommand's
    script included. Lines in marked (by default those holding alias-shadow-ok) are left out, and
    with spans, so are definitions that start outside them."""
    payloads = decoded(text)
    if not payloads and not KEYWORD_HINT_RE.search(text):
        return []
    if marked is None:
        marked = {i for i, line in enumerate(text.split("\n")) if MARK in line}
    starts = [0] + [m.end() for m in re.finditer("\n", text)]
    hits = list(ep.alias_definitions(text))
    for pos, script in payloads:
        hits += [(pos,) + h[1:] for h in ep.alias_definitions(script)]
    found = []
    for pos, name, command, module in hits:
        n = bisect.bisect_right(starts, pos) - 1
        if n not in marked and (spans is None or any(a <= pos < b for a, b in spans)):
            found.append((name, command, module, n + 1))
    return found


def views(ep, text, kind):
    """The text without comments, and for a script its code alone (strings blanked too); a batch
    file's comments are its rem and :: lines. Line breaks stay, so every line keeps its number."""
    if kind == "batch":
        return [BATCH_COMMENT_RE.sub(lambda m: " " * len(m.group()), text)]
    try:
        return [ep.mask_script(text, strings=False), ep.mask_script(text)]
    except RecursionError:   # nesting too deep to read: judge the raw text
        return [text]


def added(ep, before, after, kind):
    """Definitions after a change beyond those before it, counted per name in each view."""
    marked = [{i for i, line in enumerate(t.split("\n")) if MARK in line} for t in (before, after)]
    new = {}
    for vb, va in zip(views(ep, before, kind), views(ep, after, kind)):
        have = collections.Counter(d[0].lower() for d in definitions(ep, vb, marked[0]))
        for d in definitions(ep, va, marked[1]):
            if have[d[0].lower()]:
                have[d[0].lower()] -= 1
            else:
                new.setdefault((d[0].lower(), d[3]), d)
    return list(new.values())


def readings(path):
    """The file's text as an editor may have read it: UTF-16 by its BOM, else UTF-8 (strict, then
    with replacement characters), the ANSI code page and Latin-1. [""] when the file is missing,
    unreadable, a device name or larger than READ_MAX."""
    path = os.path.expanduser(str(path))
    try:
        if DEVICE_RE.match(os.path.basename(path.rstrip("\\/"))) or os.path.getsize(path) > READ_MAX:
            return [""]
        with open(path, "rb") as f:
            raw = f.read()
    except (OSError, ValueError):
        return [""]
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return [norm(raw.decode("utf-16", "replace"))]
    texts = []
    for enc, errors in (("utf-8-sig", "strict"), ("utf-8-sig", "replace"),
                        (locale.getpreferredencoding(False), "strict"), ("cp1252", "strict"), ("latin-1", "strict")):
        try:
            t = norm(raw.decode(enc, errors))
        except (UnicodeDecodeError, LookupError):
            continue
        if t not in texts:
            texts.append(t)
    return texts


def apply(text, edits):
    """The text after the edits, or None when an old_string is not in it. Curly and straight quotes
    may stand for each other, as the Edit tool allows."""
    for e in edits:
        old, new = norm(e.get("old_string")), norm(e.get("new_string"))
        if not old:
            if text:
                return None
            text = new
            continue
        if old not in text and old.translate(QUOTES) in text.translate(QUOTES):
            text, old, new = text.translate(QUOTES), old.translate(QUOTES), new.translate(QUOTES)
        if old not in text:
            return None
        count = e.get("expected_replacements")
        many = e.get("replace_all") is True or (isinstance(count, (int, float)) and count > 1)
        text = text.replace(old, new) if many else text.replace(old, new, 1)
    return text


def edit_change(ep, path, kind, edits):
    """New definitions the edits put into the file. When no reading of the file holds every
    old_string, the edits are judged alone: what their new text adds, a new text that ends in
    `function NAME` (its body is in the file), and a rename whose new text starts with an alias
    and a ( or { where the old one started with another name."""
    texts = readings(path)
    for before in texts:
        after = apply(before, edits)
        if after is not None:
            return added(ep, before, after, kind)
    olds = [norm(e.get("old_string")) for e in edits]
    news = [norm(e.get("new_string")) for e in edits]
    found = added(ep, "\n".join(olds), "\n".join(news), kind)
    for old, new in zip(olds, news):
        for look in (TAIL_RE.search, HEAD_RE.match):
            m_new, m_old = look(new), look(old)
            name = m_new.group(1) if m_new else ""
            if (name.isascii() and name.lower() in ep.ALIASES and MARK not in new
                    and not (m_old and m_old.group(1).lower() == name.lower())):
                found.append((name,) + ep.ALIASES[name.lower()] + (None,))
    return found


def write_change(ep, path, kind, content, append=False):
    before = readings(path)[0]
    return added(ep, before, before + norm(content) if append else norm(content), kind)


def bash_spans(cmd):
    """(start, end) of each part of a Bash command that PowerShell or a script file may receive: a
    command that runs powershell or pwsh (through cmd /c too) or redirects into a script file and
    the commands piped together with it, a heredoc fed to one of those or to an interpreter when the
    heredoc or the interpreter's command line names a script file, and the quoted text of an
    interpreter's command line. Comments and everything else - a bash function, a search, a commit
    message - are left out."""
    n, i, seg = len(cmd), 0, 0
    quoted, segments, piped, heredocs, pending = [], [], [], [], []
    while i < n:
        c = cmd[i]
        if c == "\\":
            i += 2
        elif c == "'" or cmd.startswith("$'", i):
            ansi = c == "$"
            j = k = i + (2 if ansi else 1)
            while j < n and cmd[j] != "'":
                j += 2 if ansi and cmd[j] == "\\" else 1
            quoted.append((k, min(j, n)))
            i = j + 1
        elif c == '"':
            j = i + 1
            while j < n and cmd[j] != '"':
                j += 2 if cmd[j] == "\\" else 1
            quoted.append((i + 1, min(j, n)))
            i = j + 1
        elif cmd.startswith("$((", i):   # arithmetic: its << is a shift, not a heredoc
            j = cmd.find("))", i + 3)
            i = n if j < 0 else j + 2
        elif c == "#" and (i == 0 or cmd[i - 1] in " \t\n;&|()"):
            j = cmd.find("\n", i)
            i = n if j < 0 else j
        elif cmd.startswith("<<<", i):   # a here-string: its word is ordinary text
            i += 3
        elif cmd.startswith("<<", i) and HEREDOC_RE.match(cmd, i):
            m = HEREDOC_RE.match(cmd, i)
            word = next(g for g in m.groups()[1:] if g is not None)
            pending.append((word, m.group(1) == "-", len(segments)))
            i = m.end()
        elif c in "\n;|(){}" or (c == "&" and cmd[i - 1:i] != ">" and cmd[i + 1:i + 2] != ">"):
            segments.append((seg, i))
            piped.append(c == "|" and cmd[i + 1:i + 2] != "|" and cmd[i - 1:i] != "|")
            i += 1
            if c == "\n" and pending:
                for word, tabs, owner in pending:
                    start = i
                    while i < n:
                        end = cmd.find("\n", i)
                        end = n if end < 0 else end
                        hit = (cmd[i:end].lstrip("\t") if tabs else cmd[i:end]) == word
                        if hit:
                            heredocs.append((owner, start, i))
                        i = end + 1
                        if hit:
                            break
                    else:
                        heredocs.append((owner, start, n))
                pending = []
            seg = i
        else:
            i += 1
    segments.append((seg, n))
    piped.append(False)
    bare = list(cmd)
    for a, b in quoted:
        bare[a:b] = " " * (b - a)
    bare = "".join(bare)
    hint, kinds = hinted(cmd), {}
    for k, (a, b) in enumerate(segments):
        try:
            words = shlex.split(cmd[a:b], posix=True)
        except ValueError:
            words = bare[a:b].split()
        lead = False
        while words and (words[0].lower() in LEAD_WORDS or ASSIGN_RE.match(words[0]) or (lead and SKIP_ARG_RE.match(words[0]))):
            lead = lead or words[0].lower() in LEAD_WORDS
            words.pop(0)
        base = os.path.basename(words[0].replace("\\", "/")).lower() if words else ""
        base = base[:-4] if base.endswith(".exe") else base
        low = cmd[a:b].lower()
        if (base in PS_NAMES or (base == "cmd" and ("powershell" in low or "pwsh" in low))
                or (base.startswith("$") and hint)):
            kinds[k] = "ps"
        elif WRITE_RE.search(cmd[a:b]) or (VAR_WRITE_RE.search(cmd[a:b]) and hint):
            kinds[k] = "ps"
        elif base in INTERPRETERS or (base == "uv" and "run" in words):
            kinds[k] = "interpreter"
    group = []
    for k in range(len(segments)):   # a pipeline that runs PowerShell or writes a script: all of it
        group.append(k)
        if not piped[k]:
            if any(kinds.get(x) == "ps" for x in group):
                kinds.update((x, "ps") for x in group)
            group = []
    starts = [a for a, b in segments]
    active = [segments[k] for k, kind in kinds.items() if kind == "ps"]
    if hint:
        active += [q for q in quoted if kinds.get(bisect.bisect_right(starts, q[0]) - 1) == "interpreter"]
    for owner, a, b in heredocs:
        line = cmd[segments[owner][0]:segments[owner][1]]
        if kinds.get(owner) == "ps" or (kinds.get(owner) == "interpreter" and (hinted(cmd[a:b]) or hinted(line))):
            active.append((a, b))
    return active


def strings_of(o, key=""):
    """(key, text) of every string in a tool's input, nested ones included, keys in lower case."""
    if isinstance(o, str):
        yield key.lower(), o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield from strings_of(v, str(k))
    elif isinstance(o, list):
        for v in o:
            yield from strings_of(v, key)


def dicts_of(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from dicts_of(v)
    elif isinstance(o, list):
        for v in o:
            yield from dicts_of(v)


def mcp_change(ep, tool, inp):
    """New definitions an MCP tool call would make: a write or edit of a script file, whatever its
    arguments are called (path / file_path / relative_path; content / file_text; old_string,
    old_str or an edits list of oldText / newText), or a command it runs (a Windows command tool
    often runs PowerShell, so every command counts)."""
    pairs = list(strings_of(inp))
    path = next((v for k, v in pairs if k in PATH_KEYS and file_kind(v)), "")
    kind = file_kind(path)
    if kind:
        where = "this change to " + os.path.basename(path.rstrip("\\/"))
        edits = []
        for d in dicts_of(inp):
            keys = {str(k).lower(): v for k, v in d.items()}
            old = next((keys[k] for k in OLD_KEYS if isinstance(keys.get(k), str)), None)
            new = next((keys[k] for k in NEW_KEYS if isinstance(keys.get(k), str)), None)
            if old is not None and new is not None:
                edits.append({"old_string": old, "new_string": new, "replace_all": keys.get("replace_all") is True,
                              "expected_replacements": keys.get("expected_replacements")})
        if edits:
            return edit_change(ep, path, kind, edits), where
        keys = {str(k).lower(): v for k, v in inp.items()}
        content = next((v for k, v in pairs if k in CONTENT_KEYS), None)
        mode = str(keys.get("mode") or keys.get("command") or "write").lower()
        if content is not None and mode in ("write", "rewrite", "append", "create", "overwrite"):
            return write_change(ep, path, kind, content, mode == "append" or keys.get("append") is True), where
        return [], where
    if any(w in tool.lower() for w in MCP_ACTS):
        text = "\n".join(norm(v) for k, v in pairs if k in CODE_KEYS)
        return definitions(ep, ep.without_comments(text)), "this " + tool + " call"
    return [], ""


def check(ep, tool, inp):
    """(new alias-named definitions, what the refusal calls the change) for one tool call."""
    if tool in ("Write", "Edit", "MultiEdit"):
        path = str(inp.get("file_path") or "")
        kind, where = file_kind(path), "this change to " + os.path.basename(path.rstrip("\\/"))
        if not kind:
            return [], where
        if tool == "Write":
            return write_change(ep, path, kind, inp.get("content")), where
        edits = inp.get("edits") if tool == "MultiEdit" else [inp]
        if not isinstance(edits, list):
            return [], where
        return edit_change(ep, path, kind, [e for e in edits if isinstance(e, dict)]), where
    if tool == "PowerShell":
        return definitions(ep, ep.without_comments(norm(inp.get("command")))), "this PowerShell command"
    if tool == "Bash":
        command = norm(inp.get("command"))
        return (definitions(ep, command, spans=bash_spans(command)) if hinted(command) else []), "this Bash command"
    if tool.startswith("mcp__"):
        return mcp_change(ep, tool, inp)
    return [], ""


def reason(where, found):
    rows = []
    for name, command, module, line in found:
        at = f"line {line}" if line else "in the edit"
        loads = f" once the {module} module has loaded" if module else ""
        gone = ", which deletes what it is given, past the Recycle Bin" if command == "Remove-Item" else ""
        rows.append(f"  - {name} ({at}) is an alias of {command}{loads}{gone}")
    return (f"Blocked by the windows-shell plugin: {where} defines a PowerShell function named like an "
            "alias. PowerShell runs an alias before a function of the same name, so the function would "
            "never run and every call would run the alias's command instead:\n" + "\n".join(rows) + "\n"
            "Rename each function to a Verb-Noun name no alias uses (Read-TextFile instead of rd, for "
            "example), change its calls to match, and check a new name with Get-Alias -Name in "
            "powershell -NoProfile. A definition meant to collide (a test fixture that never runs) "
            f"passes when its line holds {MARK}.")


def main():
    try:
        d = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}")
        tool, inp = str(d.get("tool_name") or ""), d.get("tool_input") or {}
        if not isinstance(inp, dict):
            return
        sys.dont_write_bytecode = True   # nothing may be written into the plugin's folder
        sys.path.insert(0, SCRIPTS)
        import extract_ps as ep
        found, where = check(ep, tool, inp)
        found = list({(d[0].lower(), d[3]): d for d in found}.values())
    except Exception:
        return
    if found:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason(where, found)}}))


if __name__ == "__main__":
    main()
