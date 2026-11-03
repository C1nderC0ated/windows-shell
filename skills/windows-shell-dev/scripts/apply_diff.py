"""Transplant the changes a sandbox made (snapshot -> edited) onto a master copy as context-anchored hunks.

    python -I apply_diff.py <snapshot> <edited> <master> [--apply] [--context N] [--insert-fallback]

Without --apply it only reports: each hunk, whether its anchor (the unchanged lines around the change plus
the old lines) occurs exactly once in the master. With --apply it writes the master with every hunk applied,
or stops at the first hunk that does not anchor and changes nothing. Bytes (CRLF/BOM/encoding) of the master
are preserved through crlf_edit.

--insert-fallback is for several bundles that add code at the same place: an insertion-only hunk (no old
lines) whose full anchor is not found exactly once is placed by its trailing context alone (unique in the
master; the new lines go right before it), else by its leading context alone (unique; the new lines go right
after it); an insertion at the end of the snapshot is appended at the end of the master. Each fallback is
named in the report, so a reviewer sees where the master's text differed from the snapshot's.
"""
import difflib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from crlf_edit import read, write  # noqa: E402  (crlf_edit.py sits next to this script)


def lines_of(path):
    text, meta = read(path)
    eol = meta.newline
    had_bom = text.startswith("\ufeff")
    body = text[1:] if had_bom else text
    return body.split(eol), eol, meta, had_bom


def find_all(hay, needle):
    if not needle:
        return []
    n = len(needle)
    return [k for k in range(len(hay) - n + 1) if hay[k:k + n] == needle]


def transplant(a, b, m, ctx=3, fallback=False):
    """Return (out_lines, report_lines, ok). a = snapshot, b = edited, m = master (lists of lines)."""
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    hunks = [(t, i1, i2, j1, j2) for t, i1, i2, j1, j2 in sm.get_opcodes() if t != "equal"]
    merged = []
    for h in hunks:  # merge a hunk whose leading context would reach into the previous hunk's old lines
        if merged and h[1] - merged[-1][2] < ctx:
            t, i1, i2, j1, j2 = merged[-1]
            merged[-1] = ("replace", i1, h[2], j1, h[4])
        else:
            merged.append(h)
    out = list(m)
    report = []
    ok = True
    for n, (tag, i1, i2, j1, j2) in enumerate(merged, 1):
        pre = a[max(0, i1 - ctx):i1]
        post = a[i2:i2 + ctx]
        old_block = pre + a[i1:i2] + post
        new_block = pre + b[j1:j2] + post
        hits = find_all(out, old_block)
        if len(hits) == 1:
            k = hits[0]
            out[k:k + len(old_block)] = new_block
            report.append("hunk %d: ok  snapshot L%d-%d %s -> %d line(s)" % (n, i1 + 1, i2, tag, j2 - j1))
            continue
        insertion = i1 == i2
        at_end = i2 >= len(a) or (i2 == len(a) - 1 and a[-1] == "")
        if fallback and insertion:
            new = b[j1:j2]
            if at_end:
                k = len(out) - 1 if (out and out[-1] == "") else len(out)
                out[k:k] = new
                report.append("hunk %d: APPEND at end by fallback (%d new line(s); the snapshot's last lines are no longer last)" % (n, len(new)))
                continue
            ph = find_all(out, post) if post else []
            if len(ph) == 1:
                out[ph[0]:ph[0]] = new
                report.append("hunk %d: INSERT before its trailing context by fallback (%d new line(s), master L%d)" % (n, len(new), ph[0] + 1))
                continue
            ph = find_all(out, pre) if pre else []
            if len(ph) == 1:
                k = ph[0] + len(pre)
                out[k:k] = new
                report.append("hunk %d: INSERT after its leading context by fallback (%d new line(s), master L%d)" % (n, len(new), k + 1))
                continue
        ok = False
        first = a[i1][:100] if i1 < len(a) else "<eof>"
        report.append("hunk %d: CONFLICT - anchor found %d time(s): snapshot lines %d-%d (%s), first old line: %r" % (n, len(hits), i1 + 1, i2, tag, first))
    return out, report, ok


def main(argv):
    if len(argv) < 4:
        print(__doc__)
        return 2
    snap, edited, master = argv[1], argv[2], argv[3]
    apply_it = "--apply" in argv
    fallback = "--insert-fallback" in argv
    ctx = int(argv[argv.index("--context") + 1]) if "--context" in argv else 3
    a, eol_a, _, _ = lines_of(snap)
    b, eol_b, _, _ = lines_of(edited)
    m, eol_m, meta_m, bom_m = lines_of(master)
    if not (eol_a == eol_b == eol_m):
        print("line endings differ:", repr(eol_a), repr(eol_b), repr(eol_m))
        return 1
    out, report, ok = transplant(a, b, m, ctx, fallback)
    for r in report:
        print(r)
    print("%d hunk(s); %s" % (len(report), "all placed" if ok else "CONFLICTS - nothing written"))
    if apply_it and ok:
        write(master, ("\ufeff" if bom_m else "") + eol_m.join(out), meta_m)
        print("written:", master)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
