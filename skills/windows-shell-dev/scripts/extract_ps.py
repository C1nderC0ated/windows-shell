#!/usr/bin/env python3
"""
extract_ps.py - pull embedded PowerShell one-liners out of a .cmd/.bat file and
run a fast static lint on each.

Large batch tools tend to shell out to PowerShell for anything cmd can't do
cleanly (registry work, timestamps, web requests, .NET calls). Those one-liners
live inside cmd quoting, so they're easy to break and hard to see. This script
finds every `powershell ... -Command "..."` / `pwsh ... -Command "..."` and
checks bracket and quote balance as a first pass, plus two traps a parse check
alone does not catch or does not explain:

  ps-alias-function  a helper defined as `function ri { ... }` never runs: an
                     alias wins over a function of the same name, so `ri $f`
                     is Remove-Item (built-in aliases of Windows PowerShell 5.1).
  ps-index-in-call   `$sb.Append($a[$y, $x])` - a two-index lookup inside a
                     method call's arguments - does not parse in Windows
                     PowerShell 5.1 ("Missing ']' after array index
                     expression"); assign it first or wrap it in parentheses.
  ps-not-in-51       PowerShell 7 syntax in a one-liner started with
                     `powershell` (Windows PowerShell 5.1): the ternary `? :`,
                     `??`, `??=`, `&&` and `||` are parse errors there, and
                     Join-String (6.2) does not exist. Only code is read: text
                     in quotes and comments, the `?` alias of Where-Object,
                     `$?` and wildcard arguments such as `-Filter ??` stay
                     clean; a bare ?? or ? argument right after a variable
                     (`Get-ChildItem $d ??`) still reads as the operator. A
                     one-liner started with `pwsh` (PowerShell 7) is skipped.

It is intentionally lint-only and dependency-free so it runs anywhere. For a
real parse check, feed the same file to Validate-Embedded.ps1 under an actual
PowerShell interpreter (see setup_pwsh.sh if pwsh isn't installed); under pwsh 7
that parse accepts what ps-not-in-51 reports, so run both.

Usage:
    python extract_ps.py FILE [--json] [--show]
"""

import argparse
import json
import re
import sys
from pathlib import Path

# Matches:  powershell [flags] -Command "....."   (also pwsh, -c, /c)
# Captures the double-quoted command body, treating \" as an escaped quote so a
# command containing \"literal quotes\" isn't truncated mid-string. Batch
# one-liners keep the whole command on one logical line, which is what these
# scripts do.
INVOKE_RE = re.compile(
    r'(?i)\b(?:powershell|pwsh)\b[^"\r\n]*?\s(?:-Command|-c|/c)\s+"((?:[^"\\]|\\.)*)"')


# Built-in aliases of Windows PowerShell 5.1 (Get-Alias in a -NoProfile session, 2026-10-12),
# lower case, without % and ? (no function can take those names).
BUILTIN_ALIASES = set("""
ac asnp cat cd cfs chdir clc clear clhy cli clp cls clv cnsn compare copy cp cpi cpp curl cvpa
dbp del diff dir dnsn ebp echo epal epcsv epsn erase etsn exsn fc fhx fl foreach ft fw gal gbp
gc gci gcm gcs gdr ghy gi gjb gl gm gmo gp gps gpv group gsn gsnp gsv gu gv gwmi h history icm
iex ihy ii ipal ipcsv ipmo ipsn irm ise iwmi iwr kill lp ls man md measure mi mount move mp mv
nal ndr ni nmo npssc nsn nv ogv oh popd ps pushd pwd r rbp rcjb rcsn rd rdr ren ri rjb rm rmdir
rmo rni rnp rp rsn rsnp rujb rv rvpa rwmi sajb sal saps sasv sbp sc select set shcm si sl sleep
sls sort sp spjb spps spsv start sujb sv swmi tee trcm type wget where wjb write
""".split())
FUNC_RE = re.compile(r"(?i)\b(?:function|filter)\s+([A-Za-z_][\w-]*)")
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
    "? :": "if (cond) { a } else { b }",
    "&&": "a; if ($?) { b } (after a native tool: if ($LASTEXITCODE -eq 0) { b })",
    "||": "a; if (-not $?) { b } (after a native tool: if ($LASTEXITCODE -ne 0) { b })",
}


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


def index_in_call(code):
    """Spots of `$name[a, b]` at the top level of a method call's argument list."""
    s = mask_single_quoted(code)
    hits = []
    for m in CALL_RE.finditer(s):
        i, depth = m.end(), 0
        while i < len(s):
            c = s[i]
            if c == "(":
                depth += 1
            elif c == ")":
                if depth == 0:
                    break
                depth -= 1
            elif c == "$" and depth == 0:
                j = i + 1
                while j < len(s) and (s[j].isalnum() or s[j] in "_:"):
                    j += 1
                if j < len(s) and s[j] == "[":
                    k, bd, paren, comma = j + 1, 1, 0, False
                    while k < len(s) and bd > 0:
                        ch = s[k]
                        if ch == "[":
                            bd += 1
                        elif ch == "]":
                            bd -= 1
                        elif ch == "(":
                            paren += 1
                        elif ch == ")":
                            paren -= 1
                        elif ch == "," and bd == 1 and paren == 0:
                            comma = True
                        k += 1
                    if comma:
                        hits.append(code[i:k])
                    i = k
                    continue
            i += 1
    return hits


def mask_code(s):
    """Blank out what is not code, keeping the length: the inside of '...' ('' is a quote
    inside one), of \\"...\\" (a double-quoted string as a cmd line writes it), <# ... #>
    comments, and a # comment through the end."""
    out, i, n = [], 0, len(s)
    while i < n:
        if s[i] == "'":
            j = i + 1
            while j < n and not (s[j] == "'" and s[j + 1:j + 2] != "'"):
                j += 2 if s[j] == "'" else 1
            out.append("'" + " " * (min(j, n) - i - 1) + ("'" if j < n else ""))
            i = j + 1
        elif s.startswith('\\"', i):
            j = s.find('\\"', i + 2)
            j = n if j < 0 else j
            out.append('\\"' + " " * (j - i - 2) + ('\\"' if j < n else ""))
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


def at_command_start(s, pos):
    before = s[:pos].rstrip()
    return not before or before[-1] in COMMAND_START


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
        stop = re.search(r"[;|]", rest)
        if COLON_RE.search(rest[:stop.start()] if stop else rest):
            found.add("? :")
    names = [k for k in NOT_IN_51 if k in found]
    if any(at_command_start(s, m.start()) for m in JOIN_STRING_RE.finditer(s)):
        names.append("Join-String")
    return names


def balance(s):
    """Return dict of bracket balance, ignoring single-quoted spans (PowerShell
    single quotes don't interpret their contents)."""
    stripped = re.sub(r"'[^']*'", "", s)
    return {
        "()": (stripped.count("("), stripped.count(")")),
        "{}": (stripped.count("{"), stripped.count("}")),
        "[]": (stripped.count("["), stripped.count("]")),
        "single_quotes_even": s.count("'") % 2 == 0,
    }


def lint_snippet(code, ps51=True):
    """Problems in one -Command body; ps51 is False when the one-liner starts pwsh (7)."""
    b = balance(code)
    problems = []
    for pair, (o, c) in (("()", b["()"]), ("{}", b["{}"]), ("[]", b["[]"])):
        if o != c:
            problems.append(f"unbalanced {pair}: {o} open vs {c} close")
    if not b["single_quotes_even"]:
        problems.append("odd number of single quotes")
    for name in FUNC_RE.findall(mask_single_quoted(code)):
        if name.lower() in BUILTIN_ALIASES:
            problems.append(f"ps-alias-function: function {name} is also a built-in alias, and "
                            f"an alias wins - a call to {name} never reaches the function")
    for spot in index_in_call(code):
        problems.append(f"ps-index-in-call: {spot} inside a method call's arguments does not "
                        f"parse in Windows PowerShell 5.1 - assign it first or wrap it in ( )")
    for name in not_in_51(code) if ps51 else []:
        if name == "Join-String":
            problems.append("ps-not-in-51: Join-String (PowerShell 6.2) does not exist in Windows "
                            "PowerShell 5.1, which `powershell` runs - use the -join operator")
        else:
            problems.append(f"ps-not-in-51: {name} is PowerShell 7 syntax and does not parse in "
                            f"Windows PowerShell 5.1, which `powershell` runs - write {NOT_IN_51[name]}")
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--show", action="store_true",
                    help="print each snippet body")
    args = ap.parse_args()

    text = Path(args.file).read_text(encoding="utf-8", errors="replace")
    # Track line numbers by searching line-by-line offsets.
    results = []
    for m in INVOKE_RE.finditer(text):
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
        print(json.dumps({"count": len(results), "with_problems": bad,
                          "snippets": results}, indent=2))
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
        if not results:
            print("  (no embedded PowerShell found)")

    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
