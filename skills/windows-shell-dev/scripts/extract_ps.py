#!/usr/bin/env python3
"""
extract_ps.py - pull embedded PowerShell one-liners out of a .cmd/.bat file and
run a fast static lint on each; a .ps1 or .psm1 is read as one whole script.

Large batch tools tend to shell out to PowerShell for anything cmd can't do
cleanly (registry work, timestamps, web requests, .NET calls). Those one-liners
live inside cmd quoting, so they're easy to break and hard to see. This script
finds every `powershell ... -Command "..."` / `pwsh ... -Command "..."` and
checks bracket and quote balance as a first pass, plus traps a parse check
alone does not catch or does not explain:

  ps-alias-function  a helper defined as `function rd($p) { ... }` never runs:
                     an alias wins over a function of the same name, so `rd $f`
                     is Remove-Item and deletes $f. The names are the aliases
                     of Windows PowerShell 5.1 in ps51_aliases.txt, including
                     those an in-box module adds when it loads. A definition is
                     `function`, `filter` or `workflow` with the body's { after
                     the name (and its parameters), so prose such as "the
                     function type (script or alias)" is not one; a scope
                     (global:), an assignment to ${function:NAME} and
                     Set-Item/New-Item on a function: path count too.
  ps-index-in-call   `$sb.Append($a[$y, $x])` - a two-index lookup inside a
                     method call's arguments, after $a, ${a}, $this.grid or
                     $a[0] alike - does not parse in Windows PowerShell 5.1
                     ("Missing ']' after array index expression"); assign it
                     first or wrap it in parentheses. One inside a scriptblock
                     argument ({ $a[$_, 0] }) parses and is left alone.
  ps-not-in-51       PowerShell 6/7 code in a one-liner started with
                     `powershell` (Windows PowerShell 5.1), a parse or run-time
                     error there: the operators `? :`, `??`, `??=`, `&&`, `||`,
                     `?.` and a trailing `&`; 0b1, 1u, [uint] and 'a'..'z';
                     commands and parameters 5.1 does not have (Join-String,
                     Get-Uptime, ConvertFrom-Json -AsHashtable, -Encoding
                     utf8NoBOM...); .NET Core members. Only code is read: text
                     in quotes and comments, the `?` alias of Where-Object,
                     `$?` and wildcard arguments such as `-Filter ??` stay
                     clean; a bare ?? or ? argument right after a variable
                     (`Get-ChildItem $d ??`) still reads as the operator.
  ps-51-differs      code 5.1 runs but runs differently: Invoke-WebRequest
                     without -UseBasicParsing (a security question since the
                     December 2025 update; -OutFile alone does not ask), curl
                     and wget (Invoke-WebRequest there), Export-Csv without
                     -NoTypeInformation, .Split('ab'), Start-Sleep 0.5,
                     $IsWindows, "`e[0m", -replace with a scriptblock and more.
                     references/ps51-vs-ps7.md in the embedded-powershell skill
                     lists each check with its 5.1 form.

The program decides the version: a one-liner started with pwsh (the last part
of a path, not a folder named PowerShell) skips ps-not-in-51 and
ps-51-differs. ps-alias-function and ps-index-in-call use the 5.1 rules there
as well, so an alias 7 dropped (curl, wget) is still reported.

A .ps1 or .psm1 gets the checks over the whole file, each problem reported on
its own line; strings, here-strings and comments are not read as code, except
that ps-alias-function reads strings and here-strings (code a script writes
out) but not comments, and the escape check reads double-quoted text; a
command written over several lines (backticks, a here-string argument) is read
whole. A script that says `#Requires -Version 7` (or 6, or -PSEdition Core)
skips ps-not-in-51 and ps-51-differs. A function Join-String or Get-Uptime the
file defines, a 7-only command it probes with Get-Command first, and a parameter
it sets in $PSDefaultParameterValues are not reported. There is no balance check
for a whole script: the real parser below reports that.

It is intentionally lint-only and dependency-free so it runs anywhere. For a
real parse run Validate-Embedded.ps1 in powershell.exe 5.1 on Windows: a .cmd
or .bat as -CmdFile; a .ps1 or .psm1 as -Harness, with the same path for the
required -CmdFile. Under pwsh 7 (setup_pwsh.sh on Linux) that parse accepts
what ps-not-in-51 reports, and no parse sees ps-51-differs, so run both.

Usage:
    python extract_ps.py FILE [--json] [--show]      # FILE: .cmd/.bat, or .ps1/.psm1
"""

import argparse
import bisect
import fnmatch
import json
import re
import sys
from pathlib import Path

# Matches:  powershell [flags] -Command "....."   (also pwsh, -c, /c)
# Captures the double-quoted command body, treating \" as an escaped quote so a
# command containing \"literal quotes\" isn't truncated mid-string. Batch
# one-liners keep the whole command on one logical line, which is what these
# scripts do. The program is the last powershell or pwsh word before -Command, and
# the last part of a path (a folder named PowerShell is not it), so in
# start "pwsh" powershell ... the program is powershell, and
# C:\PROGRA~1\PowerShell\7\pwsh.exe starts with pwsh.
PROG = r'\b(?:powershell|pwsh)(?:\.exe)?\b(?![\\/])'
INVOKE_RE = re.compile(
    r'(?i)' + PROG + r'"?(?:(?!' + PROG + r')[^"\r\n])*?\s(?:-Command|-c|/c)\s+"((?:[^"\\]|\\.)*)"')


ALIAS_FILE = Path(__file__).resolve().parent / "ps51_aliases.txt"


def load_aliases(path=ALIAS_FILE):
    """{name: (command, module)} from ps51_aliases.txt; module is "" for an alias there from the start."""
    table = {}
    for line in path.read_text(encoding="ascii").splitlines():
        if line.strip() and not line.startswith("#"):
            name, command, *module = line.split()
            table[name] = (command, module[0] if module else "")
    return table


ALIASES = load_aliases()
# A definition is function, filter or workflow, the name (a scope such as global: may precede it),
# an optional parameter list, then the body's {. Spaces, line breaks, comments, a backtick line
# continuation and a line break written out in a string (`n, \n) may sit between the name, the
# parameters and the body, and a caret may escape the parentheses in a batch line. The name may
# stand on a later line than the keyword only when the keyword starts its statement, as PowerShell
# allows (5.1 parses function<newline>rd { } as rd); prose that ends a line with "function" above
# a foreach loop does not start one. Prose such as "the function type (script or alias)" has no
# body, a {0} format placeholder is not one, and a parameter list without a $ belongs to another
# language (JavaScript's function write(s) {...}). Code written out line by line may put the { on a
# later line or in a later string, so a name with $ parameters that ends its line or string counts
# too when the keyword opens its line or string (opens_line), which a message such as "Unknown
# filter type ($t)" does not. An assignment to $function:NAME and Set-Item / New-Item on a
# function: path define one as well. Every gap is bounded by GAP_MAX characters, so no text can
# make the search slow.
KEYWORD_RE = re.compile(r"(?i)(?:(?<![\w$-])|(?<=\\[nrt])|(?<=`[nrt]))(?:function|filter|workflow)(?=[ \t<#`\\\r\n])")
SCOPE = r"(?:(?:global|script|local|private):)?"
NAME = r"([A-Za-z_][A-Za-z0-9_-]*)"
NAME_RE = re.compile(r"(?i)" + SCOPE + NAME)
FUNC_VAR_RE = re.compile(r"(?i)\$\{?function:" + SCOPE + r"\\?" + NAME + r"\}?\s*\+?=(?!=)")
FUNC_ITEM_RE = re.compile(r"(?i)(?<![\w-])(?:set-item|new-item|si|ni)\b[^;|\n]{0,200}?['\"]?function:\\?" + SCOPE + NAME)
FUNC_NAME_RE = re.compile(r"(?i)(?<![\w-])(?:new-item|ni)\b[^;|\n]{0,200}?-path\s+['\"]?function:\\?['\"]?(?=\s)"
                          r"[^;|\n]{0,200}?-name\s+['\"]?" + NAME)
PLACEHOLDER_RE = re.compile(r"\{\d+(?:,\s*-?\d+)?(?::[^{}\n]*)?\}")
COMMENT_RE = re.compile(r"<#.*?#>|#[^\n]*", re.S)
SPACE_RE = re.compile(r"\s*")
INLINE_RE = re.compile(r"[ \t]*")
PAREN_RE = re.compile(r"[()]")
GAP_MAX = 4000


def skip_gap(s, i, inline=False):
    """Index past what may sit between a definition's parts from s[i]: spaces, comments, a backtick
    line continuation and a written-out line break (`n, \\n). With inline (between a keyword that
    does not start its statement and the name) a bare line break ends the gap: the name sits on
    the keyword's line, or after a comment or a continuation. None when the gap runs past GAP_MAX
    characters."""
    start = i
    while i < len(s) and i - start <= GAP_MAX:
        i = (INLINE_RE if inline else SPACE_RE).match(s, i).end()
        if s.startswith("<#", i):
            j = s.find("#>", i + 2, start + GAP_MAX)
            if j < 0:
                return None
            i = j + 2
        elif s.startswith("#", i):
            j = s.find("\n", i, start + GAP_MAX)
            if j < 0:
                return None
            i = j + 1
        elif s[i:i + 1] in ("`", "\\") and s[i + 1:i + 2] in ("\r", "\n", "n", "r", "t"):
            i += 2
        else:
            break
    return i if i - start <= GAP_MAX else None


def starts_statement(s, pos):
    """The keyword at s[pos] starts its statement: only spaces stand between it and the start of
    its line, a ; or a {."""
    k = pos - 1
    while k >= 0 and s[k] in " \t":
        k -= 1
    return k < 0 or s[k] in ";{\r\n"


ECHO_END_RE = re.compile(r"(?i)(?<![\w-])@?echo[.:]?$")


def opens_line(s, pos):
    """The keyword at s[pos] opens what written-out code is: a statement (starts_statement), a
    string, the text after a written-out line break (`n, \\n), or an echo line. A message that names
    a filter or function mid-sentence ("Unknown filter type ($t)") does not."""
    k = pos - 1
    while k >= 0 and s[k] in " \t":
        k -= 1
    if k < 0 or s[k] in ";{\r\n" + SQ + DQ or (s[k] in "nrt" and k > 0 and s[k - 1] in "`\\"):
        return True
    return ECHO_END_RE.search(s, max(0, k - 5), k + 1) is not None


def paren_pairs(s):
    """{index of each "(": the index after its matching ")"}, one pass over the text."""
    pairs, stack = {}, []
    for m in PAREN_RE.finditer(s):
        if m.group() == "(":
            stack.append(m.start())
        elif stack:
            pairs[stack.pop()] = m.end()
    return pairs


def alias_definitions(code):
    """(offset, name, command, module) of each definition in code whose name is an alias. Text in
    strings counts: a definition there may be code a script writes out or runs. Callers that must
    not count comments blank them first (without_comments)."""
    found, pairs = [], None
    for m in KEYWORD_RE.finditer(code):
        i = skip_gap(code, m.end(), inline=not starts_statement(code, m.start()))
        nm = NAME_RE.match(code, i) if i is not None and i > m.end() else None
        j = skip_gap(code, nm.end()) if nm else None
        if j is not None and code.startswith(("(", "^("), j):   # a parameter list (^( in a batch line)
            pairs = paren_pairs(code) if pairs is None else pairs
            p = j + code.startswith("^", j)
            end = pairs.get(p)
            inside = COMMENT_RE.sub("", code[p + 1:end - 1]).strip(" \t\r\n^") if end else ""
            if end is None or (inside and "$" not in inside):
                continue
            tail = INLINE_RE.match(code, end).end()
            if "$" in inside and (tail == len(code) or code[tail] in "\r\n" + SQ + DQ) and opens_line(code, m.start()):
                found.append((m.start(), nm.group(1)))   # written out: the body comes on a later line
                continue
            j = skip_gap(code, end)
        if j is not None and code.startswith("{", j) and not PLACEHOLDER_RE.match(code, j):
            found.append((m.start(), nm.group(1)))
    for rx in (FUNC_VAR_RE, FUNC_ITEM_RE, FUNC_NAME_RE):
        found += [(m.start(), m.group(1)) for m in rx.finditer(code)]
    return [(pos, name) + ALIASES[name.lower()] for pos, name in sorted(set(found))
            if name.isascii() and name.lower() in ALIASES]


CALL_RE = re.compile(r"(?:\.|::)[A-Za-z_]\w*\(")

# PowerShell 7 syntax that Windows PowerShell 5.1 rejects (measured with the 5.1.26100 parser).
# `??` counts as the operator only after a space or the end of a value and before a value, so a
# wildcard such as ??.log or a variable named ${a?} is not one.
CHAIN_RE = re.compile(r"&&|\|\|")
COALESCE_RE = re.compile(r"(?:(?<=\s)|(?<=[)\]}'\"]))\?\?(=?)(?=[\s$('\"\[@\d]|$)")
QMARK_RE = re.compile(r"(?<=\s)\?(?=\s)")
COLON_RE = re.compile(r"(?<=\s):(?=\s)")
JOIN_STRING_RE = re.compile(r"(?i)(?<![\w-])Join-String(?![\w-])")
COMMAND_START = "|;{(=&"   # a word after one of these, or at the start, is a command name
NOT_IN_51 = {
    "??": "if ($null -ne $a) { $a } else { $b }",
    "??=": "if ($null -eq $a) { $a = $b }",
    "? :": "if (cond) { a } else { b } (wrapped in $( ) unless it is the right side of an assignment)",
    "&&": "a; if ($?) { b } (after a native tool that ran: if ($LASTEXITCODE -eq 0) { b })",
    "||": "a; if (-not $?) { b } (after a native tool that ran: if ($LASTEXITCODE -ne 0) { b })",
}
SQ = "'\u2018\u2019\u201a\u201b"   # what PowerShell takes as a single quote: ' and the curly ones
DQ = '"\u201c\u201d\u201e'         # and as a double quote


def mask_single_quoted(s):
    """Blank out the inside of PowerShell single-quoted strings ('' is a quote inside one)."""
    out, i, n = [], 0, len(s)
    while i < n:
        if s[i] != "'":
            out.append(s[i]); i += 1; continue
        out.append("'"); i += 1
        while i < n:
            if s[i] == "'" and i + 1 < n and s[i + 1] == "'":
                out.append("  "); i += 2; continue
            if s[i] == "'":
                out.append("'"); i += 1; break
            out.append(" "); i += 1
    return "".join(out)


VAR_RE = re.compile(r"\$(?:\{[^{}]*\}|[\w:]+)(?:\.\w+)*")


def index_in_call(code, spans=False):
    """Spots of an index with a comma, `$name[a, b]`, at the top level of a method call's argument
    list (with spans=True, their (start, end) offsets in code). The variable may be ${name}, a
    member chain ($this.grid) or already indexed ($a[0][1, 2]), and a hashtable literal @{ } in the
    arguments does not shield it; one inside a scriptblock argument or nested parentheses parses
    in 5.1 and is left alone."""
    s = mask_single_quoted(code)
    hits = []
    for m in CALL_RE.finditer(s):
        i, stack = m.end(), []
        while i < len(s):
            c = s[i]
            if c in "({":
                stack.append("@" if c == "{" and s[i - 1:i] == "@" else c)
            elif c in ")}":
                if not stack:
                    break
                stack.pop()
            elif c == "$" and all(k == "@" for k in stack):
                v = VAR_RE.match(s, i)
                k = v.end() if v else i + 1
                while k < len(s) and s[k] == "[":
                    j, bd, paren, comma = k + 1, 1, 0, False
                    while j < len(s) and bd > 0:
                        ch = s[j]
                        if ch == "[":
                            bd += 1
                        elif ch == "]":
                            bd -= 1
                        elif ch in "({":
                            paren += 1
                        elif ch in ")}":
                            paren -= 1
                        elif ch == "," and bd == 1 and paren == 0:
                            comma = True
                        j += 1
                    k = j
                    if comma:
                        hits.append((i, j) if spans else code[i:j])
                        break
                i = k
                continue
            i += 1
    return hits


def mask_code(s, dq=None):
    """Blank out what is not code, keeping the length: the inside of '...' ('' is a quote
    inside one; curly quotes count), of \\"...\\" (a double-quoted string as a cmd line writes
    it) and of a curly-quoted one, <# ... #> comments, and a # comment through the end. With a
    list dq, the (start, end) of each double-quoted string's text is added to it."""
    out, i, n = [], 0, len(s)
    while i < n:
        if s[i] in SQ:
            j = i + 1
            while j < n and not (s[j] in SQ and not (j + 1 < n and s[j + 1] in SQ)):
                j += 2 if s[j] in SQ else 1
            out.append(s[i] + " " * (min(j, n) - i - 1) + (s[j] if j < n else ""))
            i = j + 1
        elif s[i] in DQ[1:]:
            j = i + 1
            while j < n and s[j] not in DQ[1:]:
                j += 1
            out.append(s[i] + " " * (min(j, n) - i - 1) + (s[j] if j < n else ""))
            if dq is not None:
                dq.append((i + 1, min(j, n)))
            i = j + 1
        elif s.startswith('\\"', i):
            j = s.find('\\"', i + 2)
            j = n if j < 0 else j
            out.append('\\"' + " " * (j - i - 2) + ('\\"' if j < n else ""))
            if dq is not None:
                dq.append((i + 2, j))
            i = j + 2
        elif s.startswith("<#", i):
            j = s.find("#>", i + 2)
            j = n if j < 0 else j + 2
            out.append(" " * (j - i))
            i = j
        elif s[i] == "#" and (i == 0 or s[i - 1].isspace() or s[i - 1] == ";"):
            out.append(" " * (n - i))
            break
        else:
            out.append(s[i])
            i += 1
    return "".join(out)[:n]


RETURN_END_RE = re.compile(r"(?i)(?<![\w$-])(?:return|in)$")   # return takes a pipeline, and so does foreach's in


def starts_command(s, pos):
    """A word at s[pos] is a command name: it starts the text, a line, or follows one of
    COMMAND_START, the keyword return or the in of a foreach header (spaces between)."""
    k = pos - 1
    while k >= 0 and s[k] in " \t":
        k -= 1
    return k < 0 or s[k] in COMMAND_START + "\r\n" or RETURN_END_RE.search(s, max(0, k - 5), k + 1) is not None


def after_value(s, pos):
    """True when the code before pos ends with a value (a variable, a literal, a closing bracket
    or quote): a ?? or ? there is an operator. After a command name or a -Parameter it is a
    wildcard argument, as in `Get-ChildItem -Filter ??`."""
    before = s[:pos].rstrip()
    if not before:
        return False
    if before[-1] in ")]}'\"":
        return True
    word = before.split()[-1]
    return word[0] in "$(@[" or word[0].isdigit()


def statement_end(s):
    """Index of the ; or | that ends the statement s starts (outside brackets), or of the } that
    closes its block; len(s) when neither comes."""
    depth = 0
    for i, c in enumerate(s):
        if c in "([{":
            depth += 1
        elif c in ")]}":
            if depth == 0 and c == "}":
                return i
            depth = max(depth - 1, 0)
        elif c in ";|" and depth == 0:
            return i
    return len(s)


def not_in_51(code):
    """PowerShell 7 constructs in a one-liner, each named once, in the order of NOT_IN_51."""
    s = mask_code(code)
    found = set(m.group(0) for m in CHAIN_RE.finditer(s))
    found.update("??" + m.group(1) for m in COALESCE_RE.finditer(s) if after_value(s, m.start()))
    for m in QMARK_RE.finditer(s):
        # a ternary needs a value before the ? and a lone `:` in the same statement; the ? alias
        # of Where-Object (`| ? { ... }`) and a ? argument have neither (`class A : B` is its
        # own statement)
        if not after_value(s, m.start()):
            continue
        rest = s[m.end():]
        if COLON_RE.search(rest[:statement_end(rest)]):
            found.add("? :")
    names = [k for k in NOT_IN_51 if k in found]
    if any(starts_command(s, m.start()) for m in JOIN_STRING_RE.finditer(s)):
        names.append("Join-String")
    return names


# --- More that Windows PowerShell 5.1 lacks, or does differently --------------------------------
# ps-not-in-51 also covers 7-only syntax, commands, parameters, types, literals and .NET members that
# 5.1 rejects when it parses the line or when that statement runs. ps-51-differs is code that runs
# in 5.1 but does something else than in 7. Each 5.1 behaviour was measured on 5.1.26100 (the 7 side
# is from Microsoft Learn); references/ps51-vs-ps7.md in the embedded-powershell skill has the list.
RUNS_51 = "Windows PowerShell 5.1, which `powershell` runs"


def accelerator_51(m):
    if "semver" in m.group().lower():
        return "[version], after cutting any -prerelease or +build label off the string (it takes dotted numbers only)"
    return "the full .NET name: [uint32], [uint16], [int16], [uint64]"


# ?. and ?[] after ${name}, after ), or after a member or index of a value ($a.b?.c, $a[0]?.c); a bare
# $name? is a variable named name? in both versions, and a wildcard such as [0-9]?.log is no value
NULLCOND_RE = re.compile(r"(?:\$\{[^{}\n]+\}|\))\?(?:\.[A-Za-z_]|\[)"
                         r"|(?:\$[\w:]+|[)}])(?:\.[A-Za-z_]\w*|\[[^\[\]\n]*\])+\?(?:\.[A-Za-z_]|\[)")
SYNTAX_7 = [   # (pattern on code, what it is ({0} is the match), the 5.1 form, or a function of the match)
    (NULLCOND_RE, "the null-conditional ?. or ?[] (7.1)", "if ($null -ne $x) { $x.Name }"),
    (re.compile(r"(?<!&)&[ \t]*(?=[;}\r\n]|$)"), "a trailing & that runs the pipeline as a job (6.0)",
     "Start-Job { ... }"),
    (re.compile(r"(?:::|\.)\w+\[[A-Za-z_][\w.]*(?:\s*,\s*[A-Za-z_][\w.]*)*\]\s*\("),
     "a generic method call [T]::M[T]() or $x.M[T]() (7.3)",
     "typed arguments, so 5.1 infers the type ([Linq.Enumerable]::Distinct([int[]]$ids)), or [int[]]@() for "
     "[Array]::Empty[int]()"),
    (re.compile(r"(?i)(?<![\w$-])enum\s+\w+\s*:\s*\w+"), "an enum with a base type (6.2)", "an enum without one"),
    (re.compile(r"(?ai)\[(?:uint|ushort|short|ulong|semver)(?:\[\])?\]"), "{0}, a type accelerator from PowerShell 6,",
     accelerator_51),
    (re.compile(r"(?<![\w.$-])0b[01]+\b"), "{0}, a binary literal (7.0),", "[Convert]::ToInt32('1010', 2)"),
    # after an assignment, ( , [ +, or a comparison: a native argument such as -t 10s or --timeout=60s is text
    (re.compile(r"(?i)(?:\$[^\s=]*\s*=(?!=)|(?<![\w-])=(?!=)|[(,\[+]|-(?:eq|ne|gt|ge|lt|le|band|bor|bxor|shl|shr)\s)"
                r"\s*(?:0x[0-9a-f]+|\d+)(?:uy|us|ul|u|y|s|n)\b"), "a numeric suffix from 6.2 or later",
     "a cast: [uint32]1, [byte]255, [bigint]10"),
]
NET_CORE_RE = re.compile(r"(?ai)\[(?:System\.)?(Convert\]::(?:To|From)HexString|IO\.Path\]::(?:GetRelativePath|Join"
                         r"|TrimEndingDirectorySeparator|Exists)|Math\]::Clamp|OperatingSystem\]::Is\w+|Random\]::Shared)\b")
NET_CORE_51 = {   # NET_CORE_RE member -> the 5.1 form ([OperatingSystem]::Is...: nothing to test)
    "convert]::tohexstring": "[BitConverter]::ToString($b).Replace('-', '')",
    "convert]::fromhexstring": "[Convert]::ToByte($h.Substring($i, 2), 16) for each pair of digits",
    "io.path]::getrelativepath": "Resolve-Path -Relative, which works from the current location",
    "io.path]::join": "[IO.Path]::Combine($a, $b)",
    "io.path]::trimendingdirectoryseparator": "$p.TrimEnd('\\'), but not on a drive root",
    "io.path]::exists": "Test-Path -LiteralPath $p",
    "math]::clamp": "[Math]::Min([Math]::Max($v, $lo), $hi)",
    "random]::shared": "New-Object Random, or Get-Random",
}
LEADING_PIPE_RE = re.compile(r"(?m)^[ \t]*\|(?!\|)")
COMMANDS_7 = {   # command -> (version, the 5.1 way)
    "get-uptime": ("6.0", "(Get-Date) - (Get-CimInstance Win32_OperatingSystem).LastBootUpTime"),
    "remove-service": ("6.0", "sc.exe delete NAME"),
    "remove-alias": ("6.0", "Remove-Item Alias:NAME"),
    "test-json": ("6.1", "ConvertFrom-Json inside try/catch, which also takes unquoted and single-quoted names; "
                         "no 5.1 form checks a -Schema"),
    "get-error": ("7.0", "$Error[0] | Format-List * -Force"),
    "get-securerandom": ("7.4", "$b = New-Object byte[] 4; [Security.Cryptography.RandomNumberGenerator]::Create()"
                                ".GetBytes($b); [BitConverter]::ToUInt32($b, 0)"),
    "start-threadjob": ("6.0", "Start-Job, or the ThreadJob module from the PowerShell Gallery"),
    "convertto-clixml": ("7.5", "[System.Management.Automation.PSSerializer]::Serialize($x)"),
    "convertfrom-clixml": ("7.5", "[System.Management.Automation.PSSerializer]::Deserialize($s)"),
    "convertfrom-markdown": ("6.1", "nothing in-box"),
    "show-markdown": ("6.1", "nothing in-box"),
}
WEB_7 = {"skipcertificatecheck", "skiphttperrorcheck", "resume", "form", "statuscodevariable", "maximumretrycount",
         "retryintervalsec", "sslprotocol", "noproxy", "authentication", "token", "responseheadersvariable",
         "skipheadervalidation", "httpversion", "allowunencryptedauthentication", "connectiontimeoutseconds",
         "operationtimeoutseconds", "allowinsecureredirect", "preserveauthorizationonredirect",
         "preservehttpmethodonredirect", "unixsocket", "custommethod"}
CSV_7 = {"usequotes", "noheader", "includetypeinformation", "quotefields"}
PARAMS_7 = {   # cmdlet -> parameters 5.1 does not have
    "convertfrom-json": {"ashashtable", "depth", "noenumerate", "datekind"},
    "convertto-json": {"asarray", "escapehandling"},
    "split-path": {"leafbase", "extension"},
    "get-content": {"asbytestream"}, "set-content": {"asbytestream"}, "add-content": {"asbytestream"},
    "foreach-object": {"parallel", "throttlelimit"},
    "sort-object": {"top", "bottom", "stable"},
    "out-string": {"nonewline"},
    "test-connection": {"targetname", "tcpport", "timeoutseconds"},
    "get-date": {"asutc", "unixtimeseconds"},
    "start-process": {"environment"},
    "invoke-webrequest": WEB_7, "invoke-restmethod": WEB_7,
    "export-csv": CSV_7, "convertto-csv": CSV_7,
    "join-path": {"additionalchildpath"},
    "move-item": set(),
    "select-string": {"raw", "noemphasis"},
    "tee-object": {"encoding"},
    "get-random": {"shuffle"},
}
CMD_NAMES = {c: c for c in PARAMS_7}
CMD_NAMES.update({a: target.lower() for a, (target, module) in ALIASES.items() if target.lower() in PARAMS_7})
CMD_NAMES["%"] = "foreach-object"
# ASCII only: with (?i) alone, re also takes U+017F for s and U+0131 for i, which no lookup knows
CMD_RE = re.compile(r"(?ai)(?<![\w$.-])(" + "|".join(sorted(map(re.escape, CMD_NAMES), key=len, reverse=True))
                    + r")(?![\w.-])")
CMD7_RE = re.compile(r"(?ai)(?<![\w$.-])(" + "|".join(map(re.escape, COMMANDS_7)) + r")(?![\w.-])")
NEXT_RE = re.compile(r"[ \t]*(.?)", re.S)
SKIP_NEXT = ("", "=", "{", "}", ")", ";", "*", "\r", "\n")   # a hashtable key, switch label or enum member
DEF_NAME_RE = re.compile(r"(?ai)(?<![\w$-])(?:function|filter)\s+(?:(?:global|script|local|private):)?([\w-]+)")
PROBE_RE = re.compile(r"(?ai)Get-Command\s+(?:-Name\s+)?['\"]?([\w-]+)")   # code that checks first
DEFAULT_KEY_RE = re.compile(r"['\"]([\w*?-]+):([A-Za-z]+)['\"]")
CFJ_RE = re.compile(r"(?i)[ \t)]*\|\s*ConvertFrom-Json\b")
CURL_51 = {
    "curl": f"ps-51-differs: curl is Invoke-WebRequest in {RUNS_51}, and curl.exe in 7: curl's own options -s, -L, "
            "-X and -f fail in 5.1 (-o binds -OutFile by chance) - write curl.exe",
    "wget": f"ps-51-differs: wget is Invoke-WebRequest in {RUNS_51}, and 7 has no wget: its own options fail in 5.1 "
            "(-O binds -OutFile by chance) - write curl.exe -L -o FILE URL, or Invoke-WebRequest -UseBasicParsing",
}
PROGRESS_RE = re.compile(r"(?i)(?<![\w$-])-ProgressAction\b")   # a common parameter from 7.4, any command
ENCODING_7_RE = re.compile(r"(?ai)['\"]?(?:utf8NoBOM|utf8BOM|ansi|\d{3,5}|windows-\d{3,4})\b")
ENCODING_RE = re.compile(r"(?i)(?<![\w-])-Encoding(?::\s*|\s+)")
READERS = {"get-content", "gc", "cat", "type", "import-csv", "ipcsv", "select-string", "sls", "import-clixml"}
ENCODING_READ_51 = {
    "utf8nobom": "-Encoding UTF8, which reads UTF-8 with or without a BOM",
    "utf8bom": "-Encoding UTF8",
    "ansi": "-Encoding Default",
}
ENCODING_WRITE_51 = {
    "utf8nobom": "[IO.File]::WriteAllText($path, $text, (New-Object System.Text.UTF8Encoding($false)))",
    "utf8bom": "-Encoding UTF8, which writes the BOM",
    "ansi": "-Encoding Default",
}
RANGE_RE = re.compile(r"(['\"])([A-Za-z])\1\s*\.\.\s*(['\"])([A-Za-z])\3")
SPLIT_RE = re.compile(r"\.Split\(\s*(?:'([^'\n]{2,})'|\\?\"((?:`.|[^\"`\\\n$]){2,})\\?\"|\[(?:System\.)?Environment\]::NewLine)"
                      r"\s*\)", re.I)
UFORMAT_RE = re.compile(r"(?i:-UFormat)\s+['\"]?%s(?![A-Za-z])")
UFORMAT_BATCH_RE = re.compile(r"(?i:-UFormat)\s+\\?['\"]?(%{1,2})s(?![A-Za-z])")   # cmd turns %% into %
SLEEP_RE = re.compile(r"(?i)(?:Start-Sleep|sleep)(?![\w-])(?:\s+-s\w*)?\s+\d*\.\d*[1-9]\d*")
# $IsLinux, $IsMacOS and $IsCoreCLR read $null in 5.1 too, but $null is the right answer on 5.1
AUTOVAR_RE = re.compile(r"(?ai)\$(?:IsWindows|PSStyle|PSNativeCommandUseErrorActionPreference"
                        r"|PSNativeCommandArgumentPassing)\b")
AUTOVAR_51 = {
    "iswindows": "drop the test: a batch's PowerShell runs on Windows",
    "psstyle": "[char]27 escapes, or Write-Host -ForegroundColor",
    "psnativecommanduseerroractionpreference": "test $LASTEXITCODE after the native call",
    "psnativecommandargumentpassing": "arguments the Legacy passing keeps whole: no empty string, no embedded quote "
                                      "(hand data over in a file or an environment variable)",
}
PSSTYLE_SET_RE = re.compile(r"(?i)\$PSStyle(?:\.\w+)+\s*=(?!=)")
VERSION_AWARE_RE = re.compile(r"(?i)\$PSVersionTable|PSEdition")   # such a script guards $IsWindows itself
REPLACE_SB_RE = re.compile(r"(?i)-[ci]?replace\s+(?:'[^'\n]*'|\"[^\"\n]*\"|\S+)\s*,\s*\{")
NET_NULL_RE = re.compile(r"(?ai)\[(?:System\.)?(?:Environment\]::Process(?:Id|Path)|DateTime\]::UnixEpoch"
                         r"|Text\.Encoding\]::Latin1)\b")
NET_51 = {   # NET_NULL_RE member -> the 5.1 form
    "processid": "$PID",
    "processpath": "(Get-Process -Id $PID).Path",
    "unixepoch": "[DateTimeOffset]::FromUnixTimeSeconds(0).UtcDateTime",
    "latin1": "[Text.Encoding]::GetEncoding(28591)",
}
REDIRECT_RE = re.compile(r"(?i)RedirectStandard(?:Output|Error|Input)\s*=\s*\$true")
SHELLEXEC_RE = re.compile(r"(?i)UseShellExecute\s*=\s*\$false")
ESCAPE_7_RE = re.compile(r"(?<!`)`(?:e|u\{([0-9A-Fa-f]{1,6})\})")


def command_args(s, i):
    """(lower-case parameter names, words, end) of the command whose name ends at s[i]: its words at
    its own nesting level, up to the |, ; or line break that ends it or the bracket that closes
    around it. A bracketed group counts as one word, and so does a string (the masks keep the
    quote marks)."""
    depth, j = 0, i
    while j < len(s):
        c = s[j]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            if depth == 0:
                break
            depth -= 1
        elif c in "|;\n" and depth == 0:
            break
        j += 1
    flat, depth = [], 0
    for c in s[i:j]:
        if c in "([{":
            if depth == 0:
                flat.append("X" + c)   # X( X[ X{: a bracketed group, one word
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif depth == 0:
            flat.append(c)
    words = re.sub(r"'[^'\n]*'|\"[^\"\n]*\"", "S", "".join(flat)).split()
    params = [w[1:].split(":")[0].lower() for w in words if re.match(r"-[A-Za-z]", w)]
    return params, words, j


VALUE_PARAMS = ("credential", "erroraction", "ea", "errorvariable", "ev", "warningaction", "wa", "warningvariable",
                "wv", "informationaction", "infa", "informationvariable", "iv", "outvariable", "ov", "outbuffer",
                "ob", "pipelinevariable", "pv")


def join_path_count(words):
    """How many paths a Join-Path's words give it (more than 2 needs PowerShell 6): a parameter's
    value (-ErrorAction SilentlyContinue) is no path, and an array written $a, $b is one argument."""
    joined = []
    for w in words:
        if joined and joined[-1].endswith(","):
            joined[-1] += w
        else:
            joined.append(w)
    count, skip = 0, False
    for w in joined:
        lw = w.lower()
        if skip:
            skip = False
        elif lw in ("-path", "-childpath"):
            count, skip = count + 1, True
        elif lw.startswith("-") and ":" not in lw and any(v.startswith(lw[1:]) for v in VALUE_PARAMS):
            skip = True
        elif not lw.startswith("-"):
            count += 1
    return count


def has_param(params, name):
    """params holds the parameter name or an abbreviation of it (one too short to be unique is a
    parameter error in PowerShell anyway)."""
    return any(name.startswith(p) for p in params)


def statement_words(s, pos):
    """The words of the statement that holds s[pos], up to pos: back to the nearest | ; { ( or line
    break, at most 2000 characters back."""
    lo = max(0, pos - 2000)
    start = max(s.rfind(c, lo, pos) for c in "|;{(\n") + 1
    return s[max(start, lo):pos].split()


def statement_command(s, pos):
    """The command (lower case) of the statement that holds s[pos]: its first word that is not an
    assignment, a cast or a call operator."""
    for w in statement_words(s, pos):
        if not (w.startswith(("$", "[")) or w in ("=", "+=", "&", ".")):
            return w.lower()
    return ""


def defaults_given(raw):
    """(command pattern, parameter) pairs, lower case, that the code sets in $PSDefaultParameterValues
    ('Invoke-WebRequest:UseBasicParsing', '*:Encoding'): 5.1 then gives them to every matching call."""
    if "psdefaultparametervalues" not in raw.lower():
        return set()
    return {(c.lower(), p.lower()) for c, p in DEFAULT_KEY_RE.findall(raw)}


def rules_51(raw, masked, dq, flat=None, batch=False):
    """(offset, problem) for what 5.1 lacks or does differently, beyond not_in_51's operators: raw is
    the code, masked the same text with strings and comments blanked (offsets match), dq the spans
    of double-quoted text, flat the masked text with line continuations and the line breaks inside
    strings and comments blanked too (a command keeps the parameters on its later lines), and batch
    says the code is a .cmd or .bat line, written the way cmd reads it: %% for % and \\" for "."""
    flat = masked if flat is None else flat
    out = []
    defined = {n.lower() for n in DEF_NAME_RE.findall(masked)}
    probed = {n.lower() for n in PROBE_RE.findall(raw)}
    defaults = defaults_given(raw)

    def code_at(pos):
        return masked[pos:pos + 1] == raw[pos:pos + 1]

    def given(cmd, params, name):
        return has_param(params, name) or any(p == name and fnmatch.fnmatchcase(cmd, c) for c, p in defaults)

    for rx, what, instead in SYNTAX_7:
        for m in rx.finditer(masked):
            out.append((m.start(), f"ps-not-in-51: {what.format(m.group())} does not exist in {RUNS_51} - "
                                   f"write {instead(m) if callable(instead) else instead}"))
    for m in NET_CORE_RE.finditer(masked):
        instead = NET_CORE_51.get(m.group(1).lower(), "nothing: a batch's PowerShell runs on Windows")
        out.append((m.start(), f"ps-not-in-51: {m.group()} (.NET Core) does not exist in {RUNS_51} - write {instead}"))
    for m in LEADING_PIPE_RE.finditer(masked):
        k = m.start() - 1
        while k >= 0 and masked[k] in " \t\r\n":
            k -= 1
        if k >= 0 and masked[k] not in "`|":
            out.append((m.end() - 1, f"ps-not-in-51: a line that starts with | to go on with the pipeline (7.0) does "
                                     f"not parse in {RUNS_51} - end the line before with the |"))
    for m in CMD7_RE.finditer(masked):
        name = m.group(1).lower()
        if starts_command(masked, m.start()) and name not in defined and name not in probed:
            version, instead = COMMANDS_7[name]
            out.append((m.start(), f"ps-not-in-51: {m.group(1)} (PowerShell {version}) does not exist in {RUNS_51} - "
                                   f"use {instead}"))
    for m in CMD_RE.finditer(flat):
        if not starts_command(flat, m.start()) or NEXT_RE.match(flat, m.end()).group(1) in SKIP_NEXT:
            continue
        cmd = CMD_NAMES[m.group(1).lower()]
        params, words, end = command_args(flat, m.end())
        if m.group(1).lower() == "foreach" and next((w for w in words if not w.startswith("-")), "").startswith("X("):
            continue   # the foreach statement, a workflow's foreach -parallel too, not ForEach-Object
        written = {w[1:].split(":")[0].lower(): w.split(":")[0] for w in words if re.match(r"-[A-Za-z]", w)}
        for p in sorted(set(params) & PARAMS_7[cmd]):
            out.append((m.start(), f"ps-not-in-51: {m.group(1)} {written[p]} is a PowerShell 6/7 parameter; "
                                   f"{RUNS_51}, stops that statement with a parameter error"))
        if cmd == "join-path" and join_path_count(words) > 2:
            out.append((m.start(), f"ps-not-in-51: Join-Path with a third path needs PowerShell 6; {RUNS_51}, takes "
                                   "two - nest it: Join-Path (Join-Path $a $b) $c"))
        if cmd == "move-item" and "filter" in params:
            out.append((m.start(), f"ps-51-differs: Move-Item -Filter - {RUNS_51}, ignores the filter and moves "
                                   "every item; pipe Get-ChildItem -Filter ... into Move-Item"))
        if cmd in ("export-csv", "convertto-csv") and not (given(cmd, params, "notypeinformation") or "nti" in params):
            out.append((m.start(), f"ps-51-differs: {m.group(1)} without -NoTypeInformation - {RUNS_51}, writes a "
                                   "#TYPE line first; add -NoTypeInformation"))
        if cmd == "invoke-webrequest" and m.group(1).lower() in CURL_51:
            out.append((m.start(), CURL_51[m.group(1).lower()]))
        elif cmd == "invoke-webrequest" and not given(cmd, params, "usebasicparsing") \
                and (has_param(params, "passthru") or not has_param(params, "outfile")):
            out.append((m.start(), f"ps-51-differs: {m.group(1)} without -UseBasicParsing - {RUNS_51}, asks a "
                                   "security question before it parses the response (since the December 2025 "
                                   "update; -OutFile alone does not ask), an error under -NonInteractive and a hang "
                                   "in a hidden window; add -UseBasicParsing"))
        if cmd == "get-content" and not given(cmd, params, "encoding") and CFJ_RE.match(flat, end):
            out.append((m.start(), f"ps-51-differs: {m.group(1)} without -Encoding into ConvertFrom-Json - {RUNS_51}, "
                                   "reads a UTF-8 file without a BOM as ANSI; add -Encoding UTF8"))
    for m in PROGRESS_RE.finditer(masked):
        out.append((m.start(), f"ps-not-in-51: -ProgressAction is a common parameter from PowerShell 7.4; {RUNS_51}, "
                               "stops that statement with a parameter error (Write-Output prints it as data) - set "
                               "$ProgressPreference = 'SilentlyContinue' before the command"))
    for m in ENCODING_RE.finditer(flat):
        v = ENCODING_7_RE.match(raw, m.end())
        owner = statement_command(flat, m.start()) if v else ""
        if not v or owner in defined or owner.endswith(".ps1"):
            continue   # the script's own function or helper script has its own -Encoding
        name = v.group().strip("'\"")
        page = name.lower().replace("windows-", "")
        if owner in READERS:
            instead = ENCODING_READ_51.get(name.lower(), f"[IO.File]::ReadAllText($path, [Text.Encoding]::GetEncoding({page}))")
        else:
            instead = ENCODING_WRITE_51.get(name.lower(),
                                            f"[IO.File]::WriteAllText($path, $text, [Text.Encoding]::GetEncoding({page}))")
        out.append((m.start(), f"ps-not-in-51: -Encoding {name} does not exist in {RUNS_51} (it has UTF8 with a "
                               f"BOM, Unicode, Ascii, Default, Oem...) - use {instead}"))
    if not SHELLEXEC_RE.search(masked):
        for m in REDIRECT_RE.finditer(masked):
            out.append((m.start(), "ps-not-in-51: RedirectStandard... = $true without UseShellExecute = $false - on "
                                   ".NET Framework, which 5.1 runs on, UseShellExecute is $true by default and "
                                   "Start() throws; set it to $false"))
    for m in RANGE_RE.finditer(raw):
        if code_at(m.start()) and code_at(m.end() - 1):
            a, b = m.group(2), m.group(4)
            out.append((m.start(), f"ps-not-in-51: a character range '{a}'..'{b}' needs PowerShell 6; {RUNS_51}, "
                                   f"throws - write [char[]]({ord(a)}..{ord(b)})"))
    for m in SPLIT_RE.finditer(raw):
        sep = m.group(1) if m.group(1) is not None else m.group(2)
        if sep is not None and batch:   # what PowerShell gets once cmd has read the line
            sep = sep.replace('\\"', '"').replace("%%", "%")
        if not code_at(m.start()) or (sep is not None and len(re.sub(r"`.", "x", sep)) < 2):
            continue
        out.append((m.start(), f"ps-51-differs: .Split() with several characters - {RUNS_51}, splits at each "
                               "character (.NET Framework has no Split(string)); write .Split([string[]]'ab', "
                               "'None') for the sequence, or [char[]]'ab' to say it is a set"))
    for m in (UFORMAT_BATCH_RE if batch else UFORMAT_RE).finditer(raw):
        if not code_at(m.start()):
            continue
        words = [w.lower() for w in statement_words(flat, m.start())]
        after = words[words.index("get-date") + 1:] if "get-date" in words else []
        dated = any(w.startswith("-d") or not w.startswith("-") for w in after)
        instead = "([DateTimeOffset]$date).ToUnixTimeSeconds()" if dated else "[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()"
        lone = " (and in a batch file cmd drops a lone %)" if batch and m.group(1) == "%" else ""
        out.append((m.start(), f"ps-51-differs: Get-Date -UFormat %s is not Unix time in {RUNS_51} (local time, "
                               f"with a fraction){lone} - use {instead}"))
    for m in SLEEP_RE.finditer(flat):
        if starts_command(flat, m.start()):
            out.append((m.start(), f"ps-51-differs: Start-Sleep with a fraction of a second - {RUNS_51}, rounds it "
                                   "to whole seconds (0.5 is 0); use -Milliseconds"))
    for m in () if VERSION_AWARE_RE.search(masked) else AUTOVAR_RE.finditer(masked):
        key = m.group()[1:].lower()
        if key == "psstyle" and PSSTYLE_SET_RE.match(masked, m.start()):
            out.append((m.start(), f"ps-not-in-51: setting a member of $PSStyle fails in {RUNS_51}, where $PSStyle is "
                                   "$null (the property cannot be found), and under Stop the worker ends there - drop "
                                   "it, or write [char]27 escapes"))
        else:
            out.append((m.start(), f"ps-51-differs: {m.group()} is a PowerShell 6/7 variable; in {RUNS_51}, it reads "
                                   f"$null and setting it does nothing - {AUTOVAR_51[key]}"))
    for m in REPLACE_SB_RE.finditer(masked):
        out.append((m.start(), f"ps-51-differs: -replace with a scriptblock - {RUNS_51}, inserts the scriptblock's "
                               "text; use [regex]::Replace($s, $p, { param($m) ... })"))
    for m in NET_NULL_RE.finditer(masked):
        member = m.group().split("::")[-1].lower()
        out.append((m.start(), f"ps-51-differs: {m.group()} is .NET Core only; in {RUNS_51}, it reads $null - use "
                               f"{NET_51[member]}"))
    for a, b in dq:
        for m in ESCAPE_7_RE.finditer(raw, a, b):
            if m.group(1) is None:
                form = "$([char]27)"
            elif int(m.group(1), 16) > 0xFFFF:
                form = f"$([char]::ConvertFromUtf32(0x{m.group(1)}))"
            else:
                form = f"$([char]0x{m.group(1)})"
            out.append((m.start(), f"ps-51-differs: the {m.group()[:2]} escape is PowerShell 6+; {RUNS_51}, prints the "
                                   f"letters - write {form}"))
    return sorted(out)


def balance(s):
    """Return dict of bracket balance over the code alone (mask_code), so a bracket or an
    apostrophe in quoted text or a comment, such as \\"$([char]27)[32m\\", counts for nothing; an
    odd count of single quotes is a string that never closes."""
    code = mask_code(s)
    return {
        "()": (code.count("("), code.count(")")),
        "{}": (code.count("{"), code.count("}")),
        "[]": (code.count("["), code.count("]")),
        "single_quotes_even": sum(code.count(q) for q in SQ) % 2 == 0,
    }


def alias_problem(name, command, module):
    where = f"an alias of {command} once the {module} module loads" if module else f"a built-in alias of {command}"
    return (f"ps-alias-function: function {name} is {where}, and an alias wins - a call to {name} "
            f"runs {command}, never the function")


def index_problem(spot):
    return (f"ps-index-in-call: {spot} inside a method call's arguments does not "
            f"parse in Windows PowerShell 5.1 - assign it first or wrap it in ( )")


def not51_problem(name):
    if name == "Join-String":
        return ("ps-not-in-51: Join-String (PowerShell 6.2) does not exist in Windows "
                "PowerShell 5.1, which `powershell` runs - use the -join operator")
    return (f"ps-not-in-51: {name} is PowerShell 7 syntax and does not parse in "
            f"Windows PowerShell 5.1, which `powershell` runs - write {NOT_IN_51[name]}")


def lint_snippet(code, ps51=True):
    """Problems in one -Command body; ps51 is False when the one-liner starts pwsh (7)."""
    b = balance(code)
    problems = []
    for pair, (o, c) in (("()", b["()"]), ("{}", b["{}"]), ("[]", b["[]"])):
        if o != c:
            problems.append(f"unbalanced {pair}: {o} open vs {c} close")
    if not b["single_quotes_even"]:
        problems.append("odd number of single quotes")
    for _, name, command, module in alias_definitions(without_comments(code)):
        problems.append(alias_problem(name, command, module))
    for spot in index_in_call(code):
        problems.append(index_problem(spot))
    if ps51:
        dq = []
        masked = mask_code(code, dq)
        own_join = JOIN_DEF_RE.search(masked)
        problems += [not51_problem(name) for name in not_in_51(code) if not (own_join and name == "Join-String")]
        for _, problem in rules_51(code, masked, dq, batch=True):
            if problem not in problems:
                problems.append(problem)
    return problems


SCRIPT_SUFFIXES = (".ps1", ".psm1")
REQUIRES_6_RE = re.compile(r"(?im)^[ \t]*#requires[ \t].*?-(?:version[ \t]+(?:[6-9]|[1-9]\d)|psedition[ \t]+core)\b")


def mask_script(s, strings=True, dq=None, flat=False):
    """Blank what is not code in a whole script, keeping its length and line breaks: the inside of
    strings ('...' and "...", curly quotes too; a backtick escapes in a double-quoted one and a
    doubled quote is a quote inside), of here-strings, <# ... #> comments and # comments; with
    strings=False the comments alone. A $( ) subexpression in a double-quoted string or here-string
    stays code. The quote marks stay, so a string still reads as a value. With a list dq, the
    (start, end) of each piece of double-quoted text (strings and here-strings) is added to it.
    With flat, the line breaks inside what is blanked and a backtick's line continuation go too, so a
    command written over several lines reads as one."""
    out, n = list(s), len(s)

    def blank(a, b):
        for k in range(a, min(b, n)):
            if flat or out[k] not in "\r\n":
                out[k] = " "

    def here_start(i):
        """s[i] opens a here-string: @ and a quote with nothing but spaces after it on its line."""
        if s[i] != "@" or i + 1 >= n or s[i + 1] not in SQ + DQ:
            return False
        end = s.find("\n", i + 2)
        return not s[i + 2:n if end < 0 else end].strip()

    def code(i, inner):
        """Mask the code from s[i]; inside a $( ) (inner), return the index of the ) that closes it."""
        depth = 0
        while i < n:
            c = s[i]
            if c == "`" and flat and s[i + 1:i + 2] in ("\r", "\n"):   # a line continuation
                e = i + (3 if s.startswith("\r\n", i + 1) else 2)
                blank(i, e)
                i = e
            elif c == "`":
                i += 2
            elif here_start(i):
                i = string(i + 1, True)
            elif c in SQ or c in DQ:
                i = string(i, False)
            elif s.startswith("<#", i):
                j = s.find("#>", i + 2)
                j = n if j < 0 else j + 2
                blank(i, j)
                i = j
            elif c == "#" and (i == 0 or s[i - 1].isspace() or s[i - 1] in ";(){}|]" + SQ + DQ):
                j = s.find("\n", i)
                j = n if j < 0 else j
                blank(i, j)
                i = j
            elif inner and c in "()":
                if c == ")" and depth == 0:
                    return i
                depth += 1 if c == "(" else -1
                i += 1
            else:
                i += 1
        return n

    def string(q, here):
        """Mask the string whose opening quote is s[q]; return the index after its closing quote. A
        here-string closes on a line that starts with its kind of quote and @."""
        double = s[q] in DQ
        quotes = DQ if double else SQ
        j = lit = (s.find("\n", q) + 1 or n) if here else q + 1
        if here and flat:
            blank(q + 1, lit)   # the line break after @" belongs to the string
        while j < n:
            c = s[j]
            if here and s[j - 1] == "\n" and c in quotes and s[j + 1:j + 2] == "@":
                break
            if double and c == "`":
                j += 2
            elif double and c == "$" and s.startswith("(", j + 1):
                if strings:
                    blank(lit, j)
                if double and dq is not None:
                    dq.append((lit, j))
                j = lit = code(j + 2, True) + 1
            elif not here and c in quotes:
                if j + 1 < n and s[j + 1] in quotes:
                    j += 2
                    continue
                break
            else:
                j += 1
        if strings:
            blank(lit, j)
        if double and dq is not None:
            dq.append((lit, min(j, n)))
        return j + (2 if here else 1)

    code(0, False)
    return "".join(out)


def without_comments(code):
    """The code with its comments blanked and its strings kept (the raw text if nesting is too deep
    to read)."""
    try:
        return mask_script(code, strings=False)
    except RecursionError:
        return code


JOIN_DEF_RE = re.compile(r"(?i)(?<![\w$-])(?:function|filter)\s+(?:(?:global|script|local|private):)?Join-String(?![\w-])")


def lint_script(text):
    """(line, problem) pairs for a whole .ps1/.psm1: alias-named functions in code and strings (not
    comments), and the 5.1 traps in code only (ps-not-in-51 and ps-51-differs left out when the
    script requires PowerShell 6 or later, and Join-String when the script defines its own)."""
    starts = [0] + [m.end() for m in re.finditer("\n", text)]
    line_of = lambda pos: bisect.bisect_right(starts, pos)
    found = [(line_of(pos), alias_problem(name, command, module))
             for pos, name, command, module in alias_definitions(without_comments(text))]
    dq = []
    try:
        masked = mask_script(text, dq=dq)
        flat = mask_script(text, flat=True)
    except RecursionError:   # nesting too deep to read: judge the raw text
        masked, flat, dq = text, text, []
    found += [(line_of(a), index_problem(text[a:b])) for a, b in index_in_call(masked, spans=True)]
    if not REQUIRES_6_RE.search(text):
        own_join = JOIN_DEF_RE.search(masked)
        for n, line in enumerate(masked.split("\n"), 1):
            found += [(n, not51_problem(name)) for name in not_in_51(line)
                      if not (own_join and name == "Join-String")]
        found += [(line_of(pos), problem) for pos, problem in rules_51(text, masked, dq, flat)]
    unique, seen = [], set()
    for f in sorted(found, key=lambda f: f[0]):
        if f not in seen:
            seen.add(f)
            unique.append(f)
    return unique


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--show", action="store_true",
                    help="print each snippet body")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):   # a pipe in the ANSI code page cannot take every character
        sys.stdout.reconfigure(errors="backslashreplace")

    raw = Path(args.file).read_bytes()
    utf16 = raw.startswith((b"\xff\xfe", b"\xfe\xff"))   # a .ps1 saved as "Unicode"
    text = raw.decode("utf-16" if utf16 else "utf-8-sig", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")   # the universal newlines read_text gave
    script = Path(args.file).suffix.lower() in SCRIPT_SUFFIXES
    # Track line numbers by searching line-by-line offsets.
    results = []
    if script:
        # One entry per line that has a problem; "line" is that line.
        lines, by_line = text.split("\n"), {}
        for line, problem in lint_script(text):
            by_line.setdefault(line, []).append(problem)
        for line, problems in sorted(by_line.items()):
            results.append({"line": line, "length": len(lines[line - 1]), "problems": problems,
                            "snippet": lines[line - 1] if args.show else None})
    for m in INVOKE_RE.finditer(text) if not script else ():
        line = text.count("\n", 0, m.start()) + 1
        code = m.group(1)
        results.append({
            "line": line,
            "length": len(code),
            "problems": lint_snippet(code, ps51=not m.group(0).lower().startswith("pwsh")),
            "snippet": code if args.show else None,
        })

    bad = sum(1 for r in results if r["problems"])
    if args.json:
        print(json.dumps({"mode": "script" if script else "one-liners", "count": len(results),
                          "with_problems": bad, "snippets": results}, indent=2))
    else:
        if script:
            print(f"Read {Path(args.file).name} as one PowerShell script: "
                  f"{bad} line(s) with static-lint problems.\n")
        else:
            print(f"Found {len(results)} embedded PowerShell command(s), "
                  f"{bad} with static-lint problems.\n")
        for r in results:
            status = "OK " if not r["problems"] else "BAD"
            print(f"  [{status}] L{r['line']}  ({r['length']} chars)")
            for p in r["problems"]:
                print(f"          - {p}")
            if args.show and r["snippet"] is not None:
                print(f"          | {r['snippet'][:160]}"
                      + ("..." if len(r['snippet']) > 160 else ""))
        if not results and not script:
            print("  (no embedded PowerShell found)")

    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
