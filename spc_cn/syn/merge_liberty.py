#!/usr/bin/env python3
"""Merge several Liberty files (same units/corner) into one, so Yosys/ABC can
map against the union of their cells. Header comes from the first file; later
files contribute templates (deduplicated by name) and cells.
usage: merge_liberty.py [--exclude REGEX] out.lib in1.lib[.gz] in2.lib[.gz] ...
--exclude drops matching cells (e.g. the ORFS ASAP7 don't-use list:
'x1p|xp|^SDF|^ICG').
"""
import gzip
import re
import sys


def read(p):
    op = gzip.open if p.endswith(".gz") else open
    with op(p, "rt") as f:
        return re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)


def top_groups(text):
    """Yield (kind, name, text) of the library's direct child groups."""
    i = text.index("{") + 1
    depth, start = 0, None
    head_re = re.compile(r"(\w+)\s*\(([^)]*)\)\s*\{")
    while i < len(text):
        if depth == 0:
            m = head_re.match(text, i)
            if m:
                start, kind, name = i, m.group(1), m.group(2).strip().strip('"')
                i = m.end()
                depth = 1
                continue
        ch = text[i]
        if depth > 0:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    yield kind, name, text[start:i + 1]
        i += 1


def main():
    args = sys.argv[1:]
    excl = None
    if args[0] == "--exclude":
        excl = re.compile(args[1])
        args = args[2:]
    out, ins = args[0], args[1:]
    base = read(ins[0])
    if excl:
        for k, n, g in list(top_groups(base)):
            if k == "cell" and excl.search(n):
                base = base.replace(g, "")
    seen = {(k, n) for k, n, _ in top_groups(base)}
    extra = []
    for p in ins[1:]:
        for k, n, g in top_groups(read(p)):
            if excl and k == "cell" and excl.search(n):
                continue
            if (k, n) not in seen:
                seen.add((k, n))
                extra.append(g)
    end = base.rstrip().rindex("}")
    with open(out, "w") as f:
        f.write(base[:end] + "\n" + "\n".join(extra) + "\n}\n")
    print(f"{out}: {sum(1 for k, _ in seen if k == 'cell')} cells")


if __name__ == "__main__":
    main()
