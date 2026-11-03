#!/usr/bin/env python3
"""
Regression guard for the pitfall catalog and for every relative link in the windows-shell plugin.

A pitfall lives in three places that move together: its row in skills/batch-pitfalls/SKILL.md
(under the heading that links to its topic file), its "## N. Title" entry in that topic file
under skills/batch-pitfalls/references/, and the "N. [Title](#anchor)" line in that file's own
Contents index. Appending an entry and forgetting the index, or filing a row under the wrong
topic, is the easy mistake. Asserts:

  * the table rows, the entries and the index lines all number 1..N, each number exactly once;
  * a row's topic heading links to the file that holds its entry;
  * each index line names its entry's title and links to the heading's anchor in that file;
  * every relative link in the plugin's Markdown files resolves: the file exists, and an
    anchor names a heading in it (GitHub's slug rules);
  * no text in the plugin cites a pitfall number beyond N ("Pitfall" too), and every "catalog of
    M" in the Markdown and in plugin.json says M = N;
  * no "---" rule sits right under a line of text, which CommonMark renders as a heading;
  * a pointer written as prose still lands: a bare file name is a file of its own skill,
    "(x.md, "Title")", "[x](target), "Title"" and "the `name` skill, "Title"" name text that
    file or skill holds, "the `name` skill" names a skill of the plugin, and "the skill's X
    section" a heading of its own SKILL.md. Splitting one skill into four left six such
    pointers aimed at text that had moved to a sibling, and the link check cannot see them.

The test lives in skills/windows-shell-dev/tests/; run outside the plugin it says SKIP.

Run:  python tests/test_catalog_links.py
Exit: 0 = pass (or skipped), 1 = a broken row, entry, index line, link or citation.
"""

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent.parent.parent
CAT = PLUGIN / "skills" / "batch-pitfalls"
fails = []

GROUP = re.compile(r"^### .*\(\[references/([\w.-]+)\]\(references/([\w.-]+)\)\)\s*$")
ROW = re.compile(r"^\| (\d+) \|")
ENTRY = re.compile(r"^## ((\d+)\. (.+?))\s*$")
INDEX = re.compile(r"^(\d+)\. \[(.+)\]\(#([^)]+)\)\s*$")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
HEADING = re.compile(r"^#{1,6} (.+?)\s*$")
CITE = re.compile(r"\bpitfalls? (\d+)(?:\s*(?:-|to)\s*(\d+))?", re.I)


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  " + info))
    if not cond:
        fails.append(name)


def slug(text):
    s = re.sub(r"[^\w\- ]", "", text.strip().lower())
    return s.replace(" ", "-")


def read(p):
    return p.read_bytes().decode("utf-8")


def headings(text):
    out, fence = set(), False
    for line in text.split("\n"):
        if line.startswith("```"):
            fence = not fence
        elif not fence:
            m = HEADING.match(line)
            if m:
                out.add(slug(m.group(1)))
    return out


if not CAT.is_dir():
    print("SKIP: not inside the windows-shell plugin (no %s)" % CAT)
    sys.exit(0)

# --- rows by topic file ---------------------------------------------------------------------
row_file, group = {}, None
for line in read(CAT / "SKILL.md").split("\n"):
    g = GROUP.match(line)
    if g:
        check("topic heading links its own file name: %s" % g.group(1), g.group(1) == g.group(2), line)
        group = g.group(1)
        continue
    r = ROW.match(line)
    if r:
        n = int(r.group(1))
        check("pitfall %d has one table row" % n, n not in row_file)
        check("pitfall %d's row sits under a topic heading" % n, group is not None)
        row_file[n] = group

# --- entries and index lines per topic file -----------------------------------------------------
entry_file, entry_title = {}, {}
files = sorted((CAT / "references").glob("*.md"))
check("the catalog has topic files", bool(files))
for f in files:
    text = read(f)
    entries, index = {}, {}
    for line in text.split("\n"):
        e = ENTRY.match(line)
        if e:
            n = int(e.group(2))
            check("pitfall %d has one entry" % n, n not in entry_file and n not in entries, f.name)
            entries[n] = (e.group(3), slug(e.group(1)))
            continue
        i = INDEX.match(line)
        if i:
            n = int(i.group(1))
            check("%s: pitfall %d has one index line" % (f.name, n), n not in index)
            index[n] = (i.group(2), i.group(3))
    nums = list(entries)
    check("%s: entries in ascending order" % f.name, nums == sorted(nums), repr(nums))
    check("%s: index and entries name the same pitfalls" % f.name, sorted(index) == sorted(entries),
          "index only %s, entries only %s" % (sorted(set(index) - set(entries)), sorted(set(entries) - set(index))))
    for n, (title, anchor) in index.items():
        if n in entries:
            check("%s: index line %d names its entry's title" % (f.name, n), title == entries[n][0],
                  "%r vs %r" % (title, entries[n][0]))
            check("%s: index line %d links its entry's anchor" % (f.name, n), anchor == entries[n][1],
                  "%r vs %r" % (anchor, entries[n][1]))
    for n in entries:
        entry_file[n] = f.name
        entry_title[n] = entries[n][0]

N = max(entry_file) if entry_file else 0
check("the entries number 1..%d" % N, sorted(entry_file) == list(range(1, N + 1)), repr(sorted(entry_file))[:120])
check("the table rows number 1..%d" % N, sorted(row_file) == list(range(1, N + 1)), repr(sorted(row_file))[:120])
for n in sorted(set(row_file) & set(entry_file)):
    check("pitfall %d's row heads to the file that holds its entry" % n, row_file[n] == entry_file[n],
          "%s vs %s" % (row_file[n], entry_file[n]))

# --- every relative link in the plugin resolves, every citation is in range ----------------------
anchors = {}
for md in sorted(PLUGIN.rglob("*.md")):
    text = read(md)
    anchors[md.resolve()] = headings(text)
for md in sorted(PLUGIN.rglob("*.md")):
    text = read(md)
    rel = md.relative_to(PLUGIN).as_posix()
    for target in LINK.findall(text):
        if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):
            continue
        path, _, anchor = target.partition("#")
        dest = (md.parent / path).resolve() if path else md.resolve()
        ok = dest.exists()
        if ok and anchor and dest.suffix == ".md":
            ok = anchor in anchors.get(dest, set())
        check("%s: link %s resolves" % (rel, target), ok)
for f in sorted(list(PLUGIN.rglob("*.md")) + list(PLUGIN.rglob("*.py"))):
    for m in CITE.finditer(read(f)):
        hi = int(m.group(2) or m.group(1))
        if int(m.group(1)) > N or hi > N:
            check("%s: cites %r within 1..%d" % (f.relative_to(PLUGIN).as_posix(), m.group(0), N), False)
for f in sorted(list(PLUGIN.rglob("*.md")) + list(PLUGIN.rglob("plugin.json"))):
    for m in re.finditer(r"\bcatalog of (\d+)\b", read(f), re.I):
        check("%s: %r states the catalog's size, %d" % (f.relative_to(PLUGIN).as_posix(), m.group(0), N),
              int(m.group(1)) == N)
for md in sorted(PLUGIN.rglob("*.md")):
    lines, fence = read(md).split("\n"), False
    start = lines.index("---", 1) + 1 if lines[0] == "---" and "---" in lines[1:] else 0
    for n in range(start, len(lines)):
        if lines[n].lstrip().startswith("```"):
            fence = not fence
        elif not fence and lines[n] == "---" and n > start and lines[n - 1].strip():
            check("%s:%d: a --- right under text makes that text a heading" % (md.relative_to(PLUGIN).as_posix(), n + 1),
                  False)

# --- plain-text pointers ----------------------------------------------------------------------------
SKILLS = PLUGIN / "skills"
BARE_MD = re.compile(r"(?<![\w/.-])([\w-]+\.md)\b")
FILE_CITE = re.compile(r"(?<![\w/.-])`?([\w-]+\.md)`?, (?:\"([^\"]+)\"|([A-Z][^()\"]*?)\))")
LINK_CITE = re.compile(r"\]\(([^)\s#]+)(?:#[^)\s]*)?\), \"([^\"]+)\"")
SKILL_REF = re.compile(r"`([\w-]+)` skill\b(?:, \"([^\"]+)\")?")
SECTION = re.compile(r"\b(?:the|this) skill's ([\w-]+) section\b", re.I)


def prose(text):
    """Text outside code fences, lines joined, so a pointer may wrap."""
    keep, fence = [], False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            fence = not fence
        elif not fence:
            keep.append(line.strip())
    return " ".join(keep)


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[*`]", "", s)).strip().lower()


def holds(path, title):
    return path.is_file() and norm(title) in norm(prose(read(path)))


def sections(text):
    """The ## headings, as slugs: what "the skill's X section" can name (a ### is a sub-part)."""
    out, fence = set(), False
    for line in text.split("\n"):
        if line.startswith("```"):
            fence = not fence
        elif not fence and line.startswith("## "):
            out.add(slug(line[3:]))
    return out


skill_dirs = sorted(p for p in SKILLS.iterdir() if (p / "SKILL.md").is_file())
owners = {}
for md in PLUGIN.rglob("*.md"):
    if SKILLS in md.parents:
        owners.setdefault(md.name, set()).add(SKILLS / md.relative_to(SKILLS).parts[0])
pointers = 0
for md in sorted(PLUGIN.rglob("*.md")):
    rel = md.relative_to(PLUGIN).as_posix()
    own = SKILLS / md.relative_to(SKILLS).parts[0] if SKILLS in md.parents else None
    text = prose(read(md))
    for m in SKILL_REF.finditer(text):
        pointers += 1
        dest = SKILLS / m.group(1)
        check("%s: the `%s` skill exists" % (rel, m.group(1)), dest in skill_dirs)
        if m.group(2):
            check("%s: the `%s` skill holds %r" % (rel, m.group(1), m.group(2)),
                  holds(dest / "SKILL.md", m.group(2)))
    for path, title in LINK_CITE.findall(text):
        pointers += 1
        dest = (md.parent / path).resolve()
        if dest.exists():
            check("%s: %s holds %r" % (rel, path, title), holds(dest, title))
    if own is None:
        continue
    for name in BARE_MD.findall(LINK.sub(" ", text)):
        if name != "SKILL.md" and name in owners:
            pointers += 1
            check("%s: bare %s is a file of the %s skill (else link it)" % (rel, name, own.name),
                  own in owners[name], "it is in " + ", ".join(sorted(p.name for p in owners[name])))
    for m in FILE_CITE.finditer(text):
        pointers += 1
        here = sorted(own.rglob(m.group(1)))
        title = m.group(2) or m.group(3)
        check("%s: (%s, %r) names text of the %s skill" % (rel, m.group(1), title, own.name),
              bool(here) and holds(here[0], title))
    for m in SECTION.finditer(text):
        pointers += 1
        check("%s: %r is a section of the %s skill" % (rel, m.group(0), own.name),
              any(m.group(1).lower() in s for s in sections(read(own / "SKILL.md"))))

print("checked %d pitfalls in %d topic files, the links of %d Markdown files and %d plain-text pointers"
      % (N, len(files), len(anchors), pointers))
print("FAILURES:", len(fails))
sys.exit(1 if fails else 0)
