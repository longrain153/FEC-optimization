#!/usr/bin/env python3
"""Regression for the NON-bit-exact symmetric-quantization variant (spc_sym_model.py).

On the symmetric alphabet [-15, 15] the CN is the golden spc_soft_decode();
check that every internal magnitude fits 4 bits (outputs in [-14, 14]), that the
hardware-structured models (tree, merge2, tournament) still agree, and that the
quantizer maps exactly -16 -> -15 and nothing else.
"""
import random
import sys

from spc_poc import N, spc_soft_decode
from spc_hw_model import hw_soft_decode, tournament_2min, tree_2min
from spc_sym_model import qu_sym, to_sym


def main():
    assert [qu_sym(x) for x in range(-20, 21)] == [max(-15, min(15, x)) for x in range(-20, 21)]
    assert to_sym(list(range(-16, 16))) == [-15] + list(range(-15, 16))
    rng = random.Random(7)
    n = 0
    for _ in range(100000):
        llr = [rng.randint(-15, 15) for _ in range(N)] if rng.random() < 0.6 else \
              [rng.choice([-15, -2, -1, 0, 1, 2, 15]) for _ in range(N)]
        g = spc_soft_decode(llr)
        mag = [abs(x) for x in llr]
        m1, m2, ix = tree_2min(mag)
        if max(abs(x) for x in g) > 14 or m1 > 15 or m2 > 15 or hw_soft_decode(llr) != g \
                or tournament_2min(mag) != (m1, m2, ix):
            print("FAIL", llr); sys.exit(1)
        n += 1
    print(f"ALL PASS: {n} vectors on [-15, 15]")


if __name__ == "__main__":
    main()
