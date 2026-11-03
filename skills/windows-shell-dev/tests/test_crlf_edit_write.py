#!/usr/bin/env python3
"""
Regression guard for crlf_edit.write.

It used to open the target for writing before encoding the text, so an encoding
error left the file at 0 bytes. The case that hit it was common: a harness file
saved as UTF-8 with a BOM and an all-ASCII body (detected as "ascii"), where the
BOM itself could not be written as ASCII. Asserts, in a temporary folder:

  * a BOM'd ASCII CRLF file edits and keeps its BOM, its CRLF and its bytes;
  * non-ASCII text into a file that was ASCII raises ValueError and leaves the
    file byte for byte as it was, with no temporary file left behind;
  * a UTF-8 file without a BOM keeps its non-ASCII text and gets no BOM.

Run:  python tests/test_crlf_edit_write.py
Exit: 0 = pass, 1 = a regression.
"""

import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.dont_write_bytecode = True
from crlf_edit import read, write, replace_exact  # noqa: E402

fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


with tempfile.TemporaryDirectory() as d:
    d = Path(d)

    f = d / "bom_ascii.ps1"
    f.write_bytes(b"\xef\xbb\xbf" + b"line one\r\nline two\r\n")
    text, meta = read(f)
    write(f, replace_exact(text, "two", "2"), meta)
    check(f.read_bytes() == b"\xef\xbb\xbf" + b"line one\r\nline 2\r\n",
          f"BOM'd ASCII file: got {f.read_bytes()!r}")

    g = d / "ascii.cmd"
    orig = b"@echo off\r\necho hi\r\n"
    g.write_bytes(orig)
    text, meta = read(g)
    try:
        write(g, replace_exact(text, "hi", "hé"), meta)
        fails.append("non-ASCII into an ASCII file did not raise")
    except ValueError:
        pass
    check(g.read_bytes() == orig, f"refused write changed the file: {g.read_bytes()!r}")
    check(not list(d.glob("*.tmp")), "a temporary file was left behind")

    h = d / "utf8.md"
    h.write_bytes("café\nline\n".encode("utf-8"))
    text, meta = read(h)
    write(h, replace_exact(text, "line", "ligne"), meta)
    check(h.read_bytes() == "café\nligne\n".encode("utf-8"), f"UTF-8 file: got {h.read_bytes()!r}")

if fails:
    print("FAIL test_crlf_edit_write:")
    for m in fails:
        print("  -", m)
    sys.exit(1)
print("PASS test_crlf_edit_write: BOM'd ASCII kept, a refused write leaves the file, UTF-8 round-trips")
