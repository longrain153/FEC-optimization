#!/usr/bin/env python3
"""Write RTL test vectors from the golden model spc_poc.spc_soft_decode().

Each line: <llr hex> <extr hex>, both N*QW bits packed, edge j at bits [j*QW +: QW]
(5-bit two's complement). Sets: the directed cases of test_bitexact.py, the three
random generators, and AWGN-channel frames at several Eb/N0.

    python rtl/gen_vectors.py [out_file] [--per-set 20000] [--seed 0]
"""
import argparse
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from spc_poc import N, QW, QMAX, channel, spc_encode, spc_soft_decode  # noqa: E402
from spc_hw_model import cn_compress, cn_expand_signmag  # noqa: E402

SYM = False    # --sym: symmetric alphabet [-15, 15] (spc_sym_model; -16 -> -15), 4-bit magnitude packing
APPROX = None  # --approx DELTA: expected from spc_approx_model (NON-bit-exact variant)
IN_SM = False  # --in-sm: input column as {sign, mag[4:0]} per edge (6 bit), spc_cn_opt2 IN_SM=1
SM = False   # --sm: expected output in (sign, magnitude) form, as spc_cn_opt OUT_SM=1

LO, HI = -QMAX, QMAX - 1
MASK = (1 << QW) - 1


def pack(vals):
    w = 0
    for j, v in enumerate(vals):
        w |= (v & MASK) << (j * QW)
    return w


def directed():
    return [
        [0] * N, [LO] * N, [HI] * N, [LO] * (N - 1) + [5],
        [7] * 3 + [2] + [9] * 10 + [2] + [9] * (N - 15),
        [2] + [9] * (N - 2) + [-2], [1] + [6] * (N - 1), [-3] + [8] * (N - 1),
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default="vectors.hex")
    ap.add_argument("--per-set", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--sm", action="store_true",
                    help="expected column in sign-magnitude form (edge j = {sign, mag[3:0]}) from spc_hw_model")
    ap.add_argument("--sym", action="store_true",
                    help="symmetric alphabet [-15,15] (spc_sym_model); with --in-sm input is {sign, mag[3:0]} (5 bit)")
    ap.add_argument("--approx", type=int, default=None,
                    help="expected column from spc_approx_model with this DELTA (rtl/spc_cn_approx.v)")
    ap.add_argument("--in-sm", action="store_true",
                    help="input column as {sign, |LLR| (5 bit)} per edge, 6 bit (spc_cn_opt2 IN_SM=1)")
    ap.add_argument("--stim", default=None,
                    help="power stimulus only: 'uniform' or 'awgn:<EbN0 dB>' (--per-set vectors)")
    a = ap.parse_args()
    global SM, IN_SM, APPROX, SYM
    APPROX = a.approx
    SYM = a.sym
    SM = a.sm
    IN_SM = a.in_sm
    rng = random.Random(a.seed)
    if a.stim:
        vecs = []
        for _ in range(a.per_set):
            if a.stim == "uniform":
                vecs.append([rng.randint(LO, HI) for _ in range(N)])
            else:
                cw = spc_encode([rng.randint(0, 1) for _ in range(N - 1)], rng)
                vecs.append(channel(cw, float(a.stim.split(":")[1]), rng))
        write(a.out, vecs)
        return
    vecs = directed()
    gens = [
        lambda: [rng.randint(LO, HI) for _ in range(N)],
        lambda: [rng.choice([LO, -2, -1, 0, 1, 2, HI]) for _ in range(N)],
        lambda: [rng.randint(-3, 3) for _ in range(N)],
    ]
    for g in gens:
        vecs += [g() for _ in range(a.per_set)]
    for snr in (2.0, 4.0, 6.0):
        for _ in range(a.per_set):
            cw = spc_encode([rng.randint(0, 1) for _ in range(N - 1)], rng)
            vecs.append(channel(cw, snr, rng))
    write(a.out, vecs)


def expected(v):
    if APPROX is not None:
        from spc_approx_model import approx_signmag, approx_soft_decode
        if SM:
            return [(s << (QW - 1)) | m for s, m in approx_signmag(v, APPROX)]
        return approx_soft_decode(v, APPROX)
    g = spc_soft_decode(v)
    if not SM:
        return g
    sm = cn_expand_signmag(cn_compress(v))
    assert [-m if s else m for s, m in sm] == g      # same numbers as the golden
    return [(s << (QW - 1)) | m for s, m in sm]


def pack_in(vals):
    if not IN_SM:
        return pack(vals)
    mw = QW - 1 if SYM else QW
    w = 0
    for j, v in enumerate(vals):
        w |= (((1 if v < 0 else 0) << mw) | abs(v)) << (j * (mw + 1))
    return w


def write(out, vecs):
    if SYM:
        from spc_sym_model import to_sym
        vecs = [to_sym(v) for v in vecs]
    hexw = (N * QW + 3) // 4
    hexi = (N * (QW + 1 if IN_SM and not SYM else QW) + 3) // 4
    with open(out, "w") as f:
        for v in vecs:
            f.write(f"{pack_in(v):0{hexi}x} {pack(expected(v)):0{hexw}x}\n")
    print(f"wrote {len(vecs)} vectors to {out}")


if __name__ == "__main__":
    main()
