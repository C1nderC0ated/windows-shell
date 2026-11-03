"""Renumber an agent's tests_new.ps1 placeholders (`# 9NN.`) into the harness sequence and print the mapping.

    python renumber_tests.py <tests_new.ps1> <first_number> <out.ps1> [<readme_snippets.md> <out.md>]

Headers `# 9NN. text` become `# N. text` in order of appearance (N = first_number, first_number+1, ...).
Every other `9NN` that stands alone as a number (not inside a longer number) and matches a renumbered
placeholder is rewritten too, in the test text ('test 901:') and in the README snippets (`Test 901`,
`| 901 |`, a bold credit). Bytes (BOM, line endings) are kept. The mapping is printed as JSON on the last
line, so a caller can parse it.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from crlf_edit import read, write  # noqa: E402


def main(argv):
    if len(argv) < 4:
        print(__doc__)
        return 2
    src, first, out = argv[1], int(argv[2]), argv[3]
    text, meta = read(src)
    heads = re.findall(r"(?m)^# (9\d\d)\. ", text)
    mapping = {}
    n = first
    for h in heads:
        if h not in mapping:
            mapping[h] = str(n)
            n += 1
    if not mapping:
        print("no # 9NN. headers found in", src)
        return 1

    def rewrite(s):
        for old, new in mapping.items():
            s = re.sub(r"(?<![0-9])" + old + r"(?![0-9])", new, s)
        return s

    write(out, rewrite(text), meta)
    print("tests: %s -> %s (%d test(s), numbers %d-%d)" % (src, out, len(mapping), first, n - 1))
    if len(argv) >= 6:
        rtext, rmeta = read(argv[4])
        write(argv[5], rewrite(rtext), rmeta)
        print("snippets: %s -> %s" % (argv[4], argv[5]))
    print(json.dumps(mapping))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
