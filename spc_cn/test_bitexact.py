#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bit-exact regression: spc_hw_model.hw_soft_decode vs the golden
spc_poc.spc_soft_decode. Run this after EVERY change to spc_hw_model.py.

    python test_bitexact.py                     # 300,000 random vectors + directed cases
    python test_bitexact.py --vectors 1000000 --seed 7

Exit code 0 = all pass, 1 = mismatch (first failing vector is printed).
"""
import argparse
import random
import sys

from spc_poc import N, QMAX, qu, spc_soft_decode
from spc_hw_model import BIG, hw_hard_decision, hw_soft_decode, merge, merge2, tournament_2min, tree_2min

LO, HI = -QMAX, QMAX - 1   # [-16, 15]


def check(llr, tag):
    g = spc_soft_decode(llr)
    h = hw_soft_decode(llr)
    if g != h:
        print(f"MISMATCH [{tag}]")
        print("  llr   :", llr)
        print("  golden:", g)
        print("  hw    :", h)
        sys.exit(1)
    # hard decision without APP saturation must equal the saturated one
    gd = [1 if qu(c + e) < 0 else 0 for c, e in zip(llr, g)]
    if gd != hw_hard_decision(llr):
        print(f"HARD-DECISION MISMATCH [{tag}]  llr={llr}")
        sys.exit(1)
    # alternative 2-min structures (rtl/spc_cn_opt2.v) must give the same state
    mag = [abs(x) for x in llr]
    ref = tree_2min(mag)
    if tournament_2min(mag) != ref or tree_2min_with(merge2, mag) != ref:
        print(f"2-MIN STRUCTURE MISMATCH [{tag}]  llr={llr}  tree={ref}  "
              f"tournament={tournament_2min(mag)}  merge2={tree_2min_with(merge2, mag)}")
        sys.exit(1)


def tree_2min_with(mrg, mag):
    nodes = [(m, BIG, i) for i, m in enumerate(mag)]
    while len(nodes) > 1:
        nxt = [mrg(nodes[k], nodes[k + 1]) for k in range(0, len(nodes) - 1, 2)]
        if len(nodes) % 2:
            nxt.append(nodes[-1])
        nodes = nxt
    return nodes[0]


def directed():
    cases = {
        "all zero": [0] * N,
        "all -16": [LO] * N,
        "all +15": [HI] * N,
        "28x-16 + one 5 (min2 = 16 -> output 15)": [LO] * (N - 1) + [5],
        "tie at min, first wins": [7] * 3 + [2] + [9] * 10 + [2] + [9] * (N - 15),
        "tie at min at edges 0 and N-1": [2] + [9] * (N - 2) + [-2],
        "min1 = 1 (offset clamps to 0)": [1] + [6] * (N - 1),
        "single negative (parity fails)": [-3] + [8] * (N - 1),
    }
    for tag, llr in cases.items():
        assert len(llr) == N, tag
        check(llr, tag)
    # tie-break: index must be the FIRST occurrence
    assert tree_2min([5, 2, 2, 9])[2] == 1
    assert tournament_2min([5, 2, 2, 9]) == (2, 2, 1)       # duplicate min1 -> min2 = min1
    assert tree_2min_with(merge2, [5, 2, 2, 9]) == tree_2min_with(merge, [5, 2, 2, 9])
    # |-16| = 16 really reaches the output
    assert max(abs(x) for x in hw_soft_decode([LO] * (N - 1) + [5])) == 15
    print(f"directed: {len(cases)} cases + 4 asserts  PASS")


def random_sets(n_vec, rng):
    gens = [
        ("uniform [-16,15]", lambda: [rng.randint(LO, HI) for _ in range(N)]),
        ("ties/zeros/saturated", lambda: [rng.choice([LO, -2, -1, 0, 1, 2, HI]) for _ in range(N)]),
        ("small [-3,3]", lambda: [rng.randint(-3, 3) for _ in range(N)]),
    ]
    per = n_vec // len(gens)
    for tag, g in gens:
        for _ in range(per):
            check(g(), tag)
        print(f"random : {per:>9,d} vectors  {tag:<22s} PASS")
    return per * len(gens)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vectors", type=int, default=300000)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    directed()
    total = random_sets(a.vectors, random.Random(a.seed))
    print(f"ALL PASS: 0 mismatches in {total:,d} random vectors")


if __name__ == "__main__":
    main()
