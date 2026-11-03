"""Build a trimmed copy of a Run-Tests.ps1-style harness that runs only the listed tests, optionally with
extra test blocks from another file appended, or every test with --all.

    python build_runner.py <Run-Tests.ps1> <out.ps1> [--all] [--extra tests_new.ps1] [--helper START END] [N N ...]

A harness of this shape has no per-test filter: a test is a `# N. title` header line plus everything up
to the next header, and the file ends with a `# ---- summary` block. The output holds the harness header
(everything before the first `# 1. ` line), the helper block, the chosen tests in the order given, the
extra blocks, and the summary block, with the harness's BOM and line endings kept. The helper block is code
that later tests share but that sits between test blocks: by default the lines from the one starting
`function Get-WorkerPayload` to the `'@` that closes `$script:FakeNone = @'` (the harness it was written for);
--helper START END names other markers (START a line prefix, END the exact closing line). When START is
not in the file, no helper block is included and the output says so. A function defined between two
`# N.` headers is part of that test's slice, not of the helper block: list that test's number too, or
the runner calls a command it never defined. Exit 1 names a test number that does
not exist.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from crlf_edit import read, write  # noqa: E402

HELPER_START = "function Get-WorkerPayload"
HELPER_END_OPEN = "$script:FakeNone = @'"
HELPER_END = "'@"


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    src, out = argv[1], argv[2]
    rest = list(argv[3:])
    want_all = "--all" in rest
    extra = None
    if "--extra" in rest:
        i = rest.index("--extra")
        extra = rest[i + 1]
        del rest[i:i + 2]
    h_start, h_open, h_end = HELPER_START, HELPER_END_OPEN, HELPER_END
    if "--helper" in rest:
        i = rest.index("--helper")
        h_start, h_end = rest[i + 1], rest[i + 2]
        h_open = None
        del rest[i:i + 3]
    nums = [int(a) for a in rest if a.isdigit()]

    text, meta = read(src)
    eol = meta.newline or "\n"
    lines = text.split(eol)

    def first(pred, start=0):
        for i in range(start, len(lines)):
            if pred(lines[i]):
                return i
        return -1

    heads = [(int(m.group(1)), i) for i, ln in enumerate(lines) for m in [re.match(r"^# (\d+)\. ", ln)] if m]
    i_sum = first(lambda ln: ln.startswith("# ---- summary"))
    if i_sum < 0:
        print("no '# ---- summary' block in", src)
        return 1
    note = ""
    if want_all:
        runner = lines[:i_sum]
    else:
        hdr_end = first(lambda ln: re.match(r"^# 1\. ", ln))
        if hdr_end < 0:
            print("no '# 1. ' header in", src)
            return 1
        helper = []
        i_hs = first(lambda ln: ln.startswith(h_start))
        if i_hs >= 0:
            i_open = first(lambda ln: ln.startswith(h_open), i_hs) if h_open else i_hs
            i_he = first(lambda ln: ln == h_end, max(i_open, i_hs))
            if i_he < 0:
                print("helper block end %r not found after line %d" % (h_end, i_hs + 1))
                return 1
            helper = lines[i_hs:i_he + 1] + [""]
        else:
            note = "; no helper block (start marker %r not in the file)" % h_start
        starts = dict(heads)
        order = [i for _, i in heads] + [i_sum]
        runner = lines[:hdr_end] + [""] + helper
        for n in nums:
            if n not in starts:
                print("no test", n, "in", src)
                return 1
            s = starts[n]
            runner += lines[s:order[order.index(s) + 1]]
    if extra:
        etext, _ = read(extra)
        runner += [""] + etext.split("\n" if "\n" in etext and eol not in etext else eol)
    runner += lines[i_sum:]
    write(out, eol.join(runner), meta)
    print("runner: %s (%d lines; tests: %s%s%s)" % (out, len(runner), "all" if want_all else nums, (" + " + extra) if extra else "", note))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
