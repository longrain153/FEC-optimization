#!/usr/bin/env python3
"""Regression for the NON-bit-exact approximate CN (spc_approx_model.py).

Checks the model against an independent formulation (golden 2-min math with
min2 replaced by min1 + DELTA), sign-magnitude form vs two's complement, and
that it equals the golden whenever the true min2 equals min1 + DELTA (after the
15 clamp). Run after changing spc_approx_model.py or rtl/spc_cn_approx.v.
"""
import random
import sys

from spc_poc import N, QMAX, ofs, spc_soft_decode
from spc_approx_model import approx_signmag, approx_soft_decode

LO, HI = -QMAX, QMAX - 1


def reference(llr, d):
    mag = [abs(x) for x in llr]
    sgn = [x < 0 for x in llr]
    ts = sum(sgn) % 2
    m1 = min(mag)
    idx = mag.index(m1)
    return [(-1 if (ts ^ sgn[j]) else 1) * (min(ofs(m1 + d), 15) if j == idx else ofs(m1)) for j in range(N)]


def main():
    rng = random.Random(3)
    n = 0
    for d in (1, 2, 3):
        for _ in range(30000):
            llr = [rng.randint(LO, HI) for _ in range(N)] if rng.random() < 0.5 else \
                  [rng.choice([LO, -2, -1, 0, 1, 2, HI]) for _ in range(N)]
            a = approx_soft_decode(llr, d)
            if a != reference(llr, d) or a != [-m if s else m for s, m in approx_signmag(llr, d)]:
                print("MISMATCH", d, llr); sys.exit(1)
            mag = sorted(abs(x) for x in llr)
            if min(ofs(mag[0] + d), 15) == ofs(mag[1]) and a != spc_soft_decode(llr):
                print("SHOULD EQUAL GOLDEN", d, llr); sys.exit(1)
            n += 1
    # all -16: min1 = 16 -> o2 clamps to 15
    assert max(abs(x) for x in approx_soft_decode([LO] * N, 3)) == 15
    print(f"ALL PASS: {n} vectors (DELTA = 1, 2, 3)")


if __name__ == "__main__":
    main()
