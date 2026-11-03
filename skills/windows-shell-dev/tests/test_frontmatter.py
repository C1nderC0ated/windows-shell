#!/usr/bin/env python3
"""
Regression guard for the frontmatter of every SKILL.md in the windows-shell plugin.

Claude Code reads a value it cannot parse by quoting it and trying again, but a strict YAML parser
(PyYAML, and possibly the claude.ai upload) rejects the file instead: an unquoted description
holding ": " is a nested mapping to it. Three descriptions shipped that way in a build of 1.1.0.
Dependency-free stand-in for a strict parser, checking the rules these files need:

  * the frontmatter opens on line 1 and closes at the next "---" line;
  * every line is "key: value" on one line (no block scalars, no nesting);
  * a value is either a double-quoted string that is valid JSON (a JSON string is a valid YAML
    double-quoted scalar) or a plain scalar: not starting with a YAML indicator, holding no ": "
    and no " #", not ending in ":";
  * name equals the skill's folder name (lower case, digits, hyphens, at most 64 characters);
  * description is there, at most 1,024 characters, without "<" or ">".

Run:  python tests/test_frontmatter.py
Exit: 0 = pass (or skipped outside the plugin), 1 = a frontmatter a strict parser would reject.
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parent.parent
KEY = re.compile(r"^([a-z][\w-]*): (.+)$")
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
INDICATORS = tuple("-?:,[]{}#&*!|>'\"%@`")
fails = []


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  " + info))
    if not cond:
        fails.append(name)


def scalar(raw):
    """The value a strict parser reads, or None when it would reject it."""
    if raw.startswith('"'):
        try:
            value = json.loads(raw)
        except ValueError:
            return None
        return value if isinstance(value, str) else None
    if raw.startswith(INDICATORS) or ": " in raw or " #" in raw or raw.endswith(":"):
        return None
    return raw


files = sorted(SKILLS.glob("*/SKILL.md"))
if not (SKILLS.name == "skills" and files):
    print("SKIP: not inside the windows-shell plugin (no skills folder above %s)" % HERE)
    sys.exit(0)
for md in files:
    skill = md.parent.name
    lines = md.read_bytes().decode("utf-8").split("\n")
    check("%s: frontmatter opens on line 1" % skill, lines[0] == "---", repr(lines[0][:40]))
    end = lines.index("---", 1) if "---" in lines[1:] else None
    check("%s: frontmatter closes" % skill, end is not None)
    if lines[0] != "---" or end is None:
        continue
    values = {}
    for n, line in enumerate(lines[1:end], 2):
        m = KEY.match(line)
        check("%s:%d is one 'key: value' line" % (skill, n), bool(m), repr(line[:60]))
        if not m:
            continue
        value = scalar(m.group(2))
        check("%s:%d %s parses as a YAML scalar (quote it as a JSON string)" % (skill, n, m.group(1)),
              value is not None, repr(m.group(2)[:80]))
        check("%s: %s appears once" % (skill, m.group(1)), m.group(1) not in values)
        values[m.group(1)] = value
    name, desc = values.get("name"), values.get("description")
    check("%s: name is the folder's name" % skill, name == skill, repr(name))
    check("%s: name is lower case, digits and hyphens, at most 64" % skill,
          bool(name) and bool(NAME.match(name)) and len(name) <= 64, repr(name))
    check("%s: description is there" % skill, bool(desc))
    if desc:
        check("%s: description is at most 1024 characters" % skill, len(desc) <= 1024, str(len(desc)))
        check("%s: description holds no < or >" % skill, "<" not in desc and ">" not in desc)

print("checked the frontmatter of %d skills" % len(files))
print("FAILURES:", len(fails))
sys.exit(1 if fails else 0)
