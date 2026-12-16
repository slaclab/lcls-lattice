#!/usr/bin/env python3
"""Compare two element-table text files by name and by numeric value."""
import argparse
import math
import sys
from collections import Counter


def read_table(path):
    """Return (header, rows) where rows is a list of (name, [floats]) in file order."""
    header, rows = None, []
    with open(path) as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                header = [h.strip() for h in line.lstrip("#").split(",")]
                continue
            parts = [p.strip() for p in line.split(",")]
            try:
                vals = [float(p) for p in parts[1:]]
            except ValueError as e:
                sys.exit(f"{path}:{lineno}: bad number ({e})")
            rows.append((parts[0], vals))
    return header, rows


def close(a, b, rel_tol, abs_tol):
    return math.isclose(a, b, rel_tol=rel_tol, abs_tol=abs_tol)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file1")
    ap.add_argument("file2")
    ap.add_argument("--rtol", type=float, default=1e-2, help="relative tolerance")
    ap.add_argument("--atol", type=float, default=0.0,
                    help="absolute tolerance (useful for values near zero)")
    ap.add_argument("--check-order", action="store_true",
                    help="also require names to appear in the same order")
    args = ap.parse_args()

    h1, r1 = read_table(args.file1)
    h2, r2 = read_table(args.file2)
    ok = True

    # ---- Name checks ----
    c1, c2 = Counter(n for n, _ in r1), Counter(n for n, _ in r2)
    dups1 = [n for n, c in c1.items() if c > 1]
    dups2 = [n for n, c in c2.items() if c > 1]
    only1 = sorted(set(c1) - set(c2))
    only2 = sorted(set(c2) - set(c1))

    if dups1: ok = False; print(f"Duplicate names in {args.file1}: {dups1}")
    if dups2: ok = False; print(f"Duplicate names in {args.file2}: {dups2}")
    if only1: ok = False; print(f"Only in {args.file1}: {only1}")
    if only2: ok = False; print(f"Only in {args.file2}: {only2}")

    if args.check_order and not (only1 or only2):
        n1, n2 = [n for n, _ in r1], [n for n, _ in r2]
        if n1 != n2:
            ok = False
            for i, (a, b) in enumerate(zip(n1, n2)):
                if a != b:
                    print(f"Order differs at row {i+1}: {a} vs {b}")
                    break

    if h1 and h2 and len(h1) != len(h2):
        ok = False
        print(f"Column count differs: {len(h1)} vs {len(h2)}")

    # ---- Numeric checks (on names present exactly once in both) ----
    d1, d2 = dict(r1), dict(r2)
    cols = (h1 or [])[1:]
    n_bad = 0
    max_rel = 0.0
    for name in (n for n, _ in r1 if n in d2 and c1[n] == 1 and c2[n] == 1):
        v1, v2 = d1[name], d2[name]
        if len(v1) != len(v2):
            ok = False
            print(f"{name}: different number of values ({len(v1)} vs {len(v2)})")
            continue
        for i, (a, b) in enumerate(zip(v1, v2)):
            denom = max(abs(a), abs(b))
            rel = abs(a - b) / denom if denom else 0.0
            max_rel = max(max_rel, rel)
            if not close(a, b, args.rtol, args.atol):
                ok = False
                n_bad += 1
                col = cols[i] if i < len(cols) else f"col{i+1}"
                print(f"{name:12s} {col:20s} {a:+.6e} vs {b:+.6e}  rel.err={rel:.3e}")

    print(f"\nMax relative difference: {max_rel:.3e}  (rtol={args.rtol:g}, atol={args.atol:g})")
    print(f"Numeric mismatches: {n_bad}")
    print("RESULT:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
