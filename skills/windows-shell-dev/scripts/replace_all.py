"""Byte-safe replace of every occurrence of OLD by NEW in a file, refusing unless the count matches.

    python -I replace_all.py <file> <old> <new> <expected_count>

Line endings, BOM state and encoding are preserved through crlf_edit (never use sed -i on a CRLF file from
Git Bash: it rewrote a whole script as LF). OLD and NEW are plain strings (no escapes are interpreted).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from crlf_edit import read, write  # noqa: E402  (crlf_edit.py sits next to this script)


def main(argv):
    if len(argv) != 5:
        print(__doc__)
        return 2
    path, old, new, want = argv[1], argv[2], argv[3], int(argv[4])
    text, meta = read(path)
    n = text.count(old)
    if n != want:
        print("refused: %d occurrence(s) of %r, expected %d" % (n, old, want))
        return 1
    write(path, text.replace(old, new), meta)
    print("replaced %d occurrence(s) in %s" % (n, path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
