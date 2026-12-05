# Handover: SPC Check-Node Decoder — Hardware-Friendly Optimization

Owner: Yun Long · Handover date: 2026-12-04 · Status: **Phase 1 done (bit-exact Python model verified); RTL alignment not started**

## 1. TL;DR

- `spc_poc.py` is the **original golden model** (unchanged). It simulates one LDPC check node (CN) as a length-29 single-parity-check (SPC) code with a 5-bit offset-min-sum (OMS) decoder, mirroring `spc_dec.sv`.
- `spc_hw_model.py` is a **hardware-structured rewrite** of `spc_soft_decode()` with five optimizations (tree 2-min, simplified select, offset hoisting, sign-magnitude output, saturation removal).
- `test_bitexact.py` proves the rewrite is **bit-exact** to the golden model: 8 directed cases + 300,000 random vectors, 0 mismatches.
- `SPC_CN_Hardware_Optimizations.pdf` is the English design note explaining each optimization.
- Next step: confirm the open questions in Section 8 with the `spc_dec.sv` owner, then build RTL co-simulation vectors (Section 9).

## 2. Folder contents

| File | Role | Edit? |
|---|---|---|
| `spc_poc.py` | Original PoC: encoder, AWGN channel, 5-bit quantizer, golden `spc_soft_decode()`, BER sweep | **No.** Golden reference; keep byte-identical |
| `spc_hw_model.py` | Optimized, RTL-shaped model: `merge`, `tree_2min`, `cn_compress`, `cn_expand_signmag`, `hw_soft_decode`, `hw_hard_decision` | Yes, main iteration target |
| `test_bitexact.py` | Regression: hw model vs golden, directed + random | Yes, add cases; never weaken |
| `SPC_CN_Hardware_Optimizations.pdf` | Design note (5 pages, English) | Regenerate if content changes |
| `make_design_note.py` | ReportLab script that builds the PDF | Yes |
| `HANDOVER.md` | This file | Keep updated |
| `CLAUDE.md` | Short rules for Claude Code when iterating in this folder | Yes |
| `rtl/spc_cn_baseline.v` | Baseline RTL: literal translation of golden `spc_soft_decode()` (sequential scan), parameter `SEG` = pipeline cut spacing | Yes |
| `rtl/tb_spc_cn.v`, `rtl/gen_vectors.py` | Icarus testbench; golden vectors (hex) and power stimuli | Yes |
| `spc_sym_model.py`, `test_sym.py` | NON-bit-exact symmetric quantization [-15,15]; RTL is `spc_cn_opt2.v` SYM=1 | Yes |
| `spc_approx_model.py`, `test_approx.py`, `rtl/spc_cn_approx.v` | NON-bit-exact approximate min2 (min1 + DELTA): own golden, own test, RTL | Yes |
| `rtl/spc_cn_opt2.v` | Further variants: MERGE (2-comparator merge), TOURN (tournament min2), IN_SM (sign-magnitude input), OUT_SM | Yes |
| `rtl/spc_cn_opt.v` | Optimized RTL of `spc_hw_model.py`; OUT_SM (sign-magnitude output), CUT (optional pipeline) | Yes |
| `report/SPC_CN_Phase1_Report.pdf` | Phase-1 summary (9 pages, simple English): goal, baseline, tournament, interface / delta / symmetric options. Built by `report/make_figures.py` then `report/make_phase1_report.py` (reads `syn/rpt/*.json`) | Regenerate if results change |
| `syn/` | Yosys synthesis, `sta.py` (NLDM STA), `power_est.py` (power); results in `syn/REPORT.md`, `syn/COMPARE_7nm.md` (Chinese) | Yes |

`spc_dec.sv` (the RTL) is **not** in this folder. It lives with the RTL team.

## 3. Quick start

Requirements: Python 3.8+ (tested on 3.13). No packages needed for the models and tests; `matplotlib` is optional (`--plot`); `reportlab` only for rebuilding the PDF.

```bash
python test_bitexact.py                 # must print "ALL PASS" (about 10 s)
python test_bitexact.py --vectors 1000000 --seed 7
python spc_hw_model.py                  # one random vector, golden vs hw
python spc_poc.py                       # BER sweep, 20000 frames/point (about 7 s)
python spc_poc.py --snr 4.0             # one frame in detail
python spc_poc.py --plot                # BER/FER curve (needs matplotlib)
pip install reportlab && python make_design_note.py   # rebuild the PDF
```

## 4. Background: what the golden model computes

System parameters (`spc_poc.py`): N = 29 (zip-LDPC check degree dc), QW = 5, LLR alphabet [-16, 15], OFFSET = 1, BPSK + AWGN, LLR = 2·rx/σ² rounded and saturated.

CN update per edge j (offset-min-sum):

```
L_ext[j] = (XOR_{i != j} s_i) * max(min_{i != j} |L_i| - OFFSET, 0)
```

The golden `spc_soft_decode()` computes it as:

1. `mag`, `sgn` from each LLR (LLR = 0 is treated as **positive**).
2. `total_sign` = XOR of all signs.
3. Sequential scan for `min1`, `min2`, `min1_idx`; strict `<` so the **first occurrence wins ties**.
4. Per edge: `me = min1` if `mag[j] > min1`, else `min2` if `j == min1_idx`, else `min1`; sign `total_sign ^ sgn[j]`; apply `ofs()`; saturate with `qu()`.

`spc_decode()` then forms APP = qu(chan + extr) and decides 1 if APP < 0.

Single-SPC behaviour: when parity fails, the least reliable bit gets the largest opposing push (min2 - OFFSET) and flips only if `min2 - OFFSET > min1` (Wagner-style decoding). The offset makes this more conservative: ties at APP = 0 resolve to bit 0.

## 5. Work done: the five bit-exact optimizations

Details and RTL sketches are in the PDF. Summary for N = 29:

| # | Change | Saving | Where in `spc_hw_model.py` |
|---|---|---|---|
| 1 | Sequential 2-min → compare-merge tree, `<=` so left (lower index) wins ties | Critical path 29 serial stages → 5 merge levels | `merge`, `tree_2min` |
| 2 | Drop the `mag[j] > min1` compare; select is `(j == min1_idx) ? min2 : min1`; one-hot decode of idx in RTL | 29 magnitude comparators; 29 eq-compares → one decoder | `cn_expand_signmag` |
| 3 | Apply offset to min1/min2 once, before the mux | 29 → 2 subtract-and-clamp units | `cn_compress` (`o1`, `o2`) |
| 4 | CN outputs (sign, magnitude); VN adder absorbs the sign | 29 negators (moved into VN add/sub) | `cn_expand_signmag` |
| 5 | Remove extrinsic saturation (|out| ≤ 15 always); hard decision = MSB of 6-bit sum | 29 + 29 saturators | `hw_soft_decode`, `hw_hard_decision` |

Compressed CN state (`cn_compress`): o1(4) + o2(4) + idx(5) + total_sign(1) + 29 signs = **43 bits** vs 145 bits uncompressed (45 bits if magnitudes stay 5-bit, see 7.3).

## 6. Verification status

`test_bitexact.py`, seed 0, run 2026-12-04, Python 3.13: **ALL PASS**.

| Test set | Vectors | Purpose |
|---|---|---|
| Directed (8 cases) | 8 | All 0, all -16, all +15, min2 = 16 path, ties (incl. edges 0 and 28), min1 = 1, single negative |
| Uniform [-16, 15] | 100,000 | General coverage |
| {-16, -2, -1, 0, 1, 2, 15} | 100,000 | Dense ties, zeros, saturation |
| Uniform [-3, 3] | 100,000 | Offset clamping to 0 |

Each vector checks both the extrinsic outputs and that the hard decision without APP saturation equals the saturated one.

RTL (2026-12-05): `rtl/spc_cn_baseline.v` PASS on 120,008 golden vectors for SEG = 29/10/8/7/5; synthesized netlists (Nangate45 SEG=8, ASAP7 SEG=15) also match the golden model in gate-level simulation (0 mismatches, ~4,000 cycles each).

Baseline synthesis at 330 MHz (details: `syn/REPORT.md`). Parallelism 1024 = 1024 valid data per cycle (337.9 GBd), i.e. ceil(1024/29) = 36 CN instances:

| Library | Pipeline | Timing (`syn/sta.py`) | Per CN | Power per CN | 36 CN (1024 LLR/cycle) |
|---|---|---|---|---|---|
| Nangate45 1.1 V (typ only) | SEG=7 (5 segments, latency 6) | WNS +0.235 ns @10% uncert. | 10,455 GE, 8,343 µm², 926 FFs | 6.2–7.0 mW | 376 kGE, 222–253 mW |
| ASAP7 0.7 V RVT | SEG=10 (3 segments, latency 4) | SS: WNS +0.015 ns @10% uncert. | 9,851 GE, 575 µm², 609 FFs | 0.42–0.52 mW (TT) | 355 kGE, 15–19 mW |

Timing was re-checked with `syn/sta.py` (NLDM STA with clk->Q, setup, wire load, 10% clock uncertainty); the first-pass cuts chosen from ABC delay (Nangate45 SEG=8, ASAP7 SEG=15) had too little margin / failed at ASAP7 SS. Key finding: in the baseline, the pipeline registers dominate (~50% of Nangate45 area, 63–68% of power), because every cut must carry all 145 LLR bits for the `mag[j] > min1` test. Power is from a pre-layout estimator (`syn/power_est.py`, zero-delay, no clock tree; ASAP7 has no wire load), not a sign-off tool.

Optimized RTL vs baseline, ASAP7 7 nm, 330 MHz, 36 CN (details: `syn/COMPARE_7nm.md`). `rtl/spc_cn_opt.v` implements `spc_hw_model.py`; RTL PASS on 120,008 vectors and gate-level 0 mismatches for OUT_SM = 0/1, CUT = 0/1:

| Version | Pipeline | SS WNS (10% uncert.) | GE per CN | 36 CN GE | 36 CN power |
|---|---|---|---|---|---|
| Baseline SEG=10 | 3 segments, latency 4 | +0.015 ns | 9,851 | 355 k | 15.3–18.7 mW |
| Opt, 2's-complement out (same interface) | none, latency 2 | +0.891 ns | 6,178 (−37%) | 222 k | 9.5–11.9 mW (−36%) |
| Opt, sign-magnitude out | none, latency 2 | +0.927 ns | 5,472 (−44%) | 197 k | 9.1–10.6 mW (−40~43%) |

Further bit-exact options (`rtl/spc_cn_opt2.v`, details `syn/OPT_SPACE_7nm.md`), ASAP7, same interface as baseline: 2-comparator merge (`merge2`) −6% area vs `spc_cn_opt`; tournament min2 (`tournament_2min`: 1-min tree + min of the 5 direct losers) −12% area / −10% power, cumulative vs baseline −45% area / −42% power, SS WNS +0.258 ns. With sign-magnitude input (6 bit/edge) and output: −56% area / −53% power vs baseline. Both new structures are checked against `tree_2min` in `test_bitexact.py`.

Approximate min2 (NON-bit-exact, min2 = min1 + DELTA; `spc_approx_model.py`, `test_approx.py`, `rtl/spc_cn_approx.v`; details `syn/APPROX_MIN2_7nm.md`): vs the bit-exact tournament version −14% area / −13% power at the same interface, SS WNS back to +0.98 ns; vs baseline −53% / −49%. Single-SPC BER cannot judge it (DELTA ≥ 2 even lowers single-SPC FER, but the min-edge message differs in ~80–90% of frames); needs full zip-LDPC BER/FER with a DELTA sweep.

Symmetric quantization [-15, 15] (NON-bit-exact quantizer only; CN algorithm unchanged; `spc_sym_model.py`, `test_sym.py`, `spc_cn_opt2.v` SYM=1; details `syn/SYM_QUANT_7nm.md`): CN area only −1~5%, power flat at 4 dB / −6~11% at 6 dB, because synthesis already exploits that MSB=1 only for 16. Single-SPC BER/FER identical (0 CN output changes). Main value: a sign-magnitude message stays 5 bit (instead of 6). Tournament + SM in/out + SYM: −57% area / −54% power vs baseline.

Baseline BER/FER reference (`python spc_poc.py`, seed 1, 20000 frames/point). Use it to detect unintended changes to the golden model or the channel:

| Eb/N0 [dB] | BER | FER |
|---|---|---|
| 1.0 | 5.807e-02 | 8.104e-01 |
| 2.0 | 3.816e-02 | 6.379e-01 |
| 3.0 | 2.221e-02 | 4.153e-01 |
| 4.0 | 1.005e-02 | 2.046e-01 |
| 5.0 | 3.429e-03 | 7.090e-02 |
| 6.0 | 7.690e-04 | 1.615e-02 |
| 7.0 | 1.121e-04 | 2.350e-03 |
| 8.0 | 3.448e-06 | 1.000e-04 |

## 7. Design decisions and invariants (do not break silently)

1. **Golden model is frozen.** `spc_poc.py` stays unchanged; `spc_hw_model.py` imports N, OFFSET, QMAX from it so constants cannot drift. Any intentional behaviour change (e.g., symmetric quantization) goes into a new, clearly named variant plus its own golden, never into `spc_poc.py`.
2. **Tie-break = first occurrence.** The merge uses `a1 <= b1` with `a` = left/lower-index operand. Changing to `<` breaks `min1_idx` bit-exactness (values of min1/min2 are unaffected).
3. **Bit-width caveat: |-16| = 16.** The alphabet is asymmetric, so magnitudes need 5 bits unsigned for bit-exactness. The value reaches the output: 28 × (-16) + one 5 gives min2 = 16 and output 15 (covered by a directed test). Clamping inputs to [-15, 15] allows 4-bit magnitudes but is **not** bit-exact.
4. **LLR = 0 is positive** (`sgn = 0`). The RTL must use the same convention.
5. **Odd tree nodes pass through** in the Python model. In RTL, pad 29 → 32 with the maximum magnitude; results are identical.

### Known quirks of the original PoC (kept on purpose, not bugs to fix in the golden)

- No LLR scaling: LLR = 2·rx/σ² saturates at ±15/-16 for most samples above ~6 dB, so OFFSET = 1 has a different relative weight at each SNR than in the real platform.
- Eb/N0 ignores code rate 28/29 (≈0.15 dB).
- BER denominator counts all 29 bits, parity included.
- `spc_encode(data28, rng)`: `rng` is unused.
- The final `qu(val)` in `spc_soft_decode` never triggers.

## 8. Open questions for the `spc_dec.sv` owner

| # | Question | Why it matters |
|---|---|---|
| Q1 | Tie-break for `min1_idx`: first or last occurrence? | Only source of idx mismatch in co-sim |
| Q2 | Input range: asymmetric [-16, 15] or symmetric [-15, 15]? Magnitude width 4 or 5 bits? | Bit-exactness and data-path width (7.3) |
| Q3 | Sign of LLR = 0? | Sign mismatches on zero inputs |
| Q4 | Is OFFSET applied in the same quantized scale (1 LSB of 5-bit)? Is there an LLR scaling stage before the CN? | Offset meaning; golden may need a scaling front end |
| Q5 | CN output interface: two's complement or (sign, magnitude)? Is CN state stored compressed, with o1/o2 or raw min1/min2? | Decides whether optimizations 3 and 4 can be adopted as-is |
| Q6 | Where is APP saturated (write-back only, or also for decisions)? | Optimization 5 scope |
| Q7 | Pipelining target: clock frequency, allowed latency, where to cut the 5-level tree? | Merge-node style (2 vs 3 comparators) |

## 9. Next steps (suggested backlog, in order)

1. **Answer Q1–Q7** and record the answers here (Section 8 → a "Resolved" column).
2. **RTL co-simulation vectors.** Add `dump_vectors.py` that writes input LLRs and expected outputs as hex, one vector per line, from `test_bitexact.py`'s generators plus the directed cases. Suggested columns: `llr[0..28]` (5-bit two's complement hex), `min1 min2 min1_idx total_sign`, `extr[0..28]`. Comparing intermediate values (min1/min2/idx) localizes mismatches much faster than outputs alone.
3. **Symmetric-quantization variant** (if Q2 says so): `spc_hw_model_sym.py` + golden variant + BER comparison vs the table in Section 6.
4. **LLR scaling front end** so OFFSET has a fixed meaning; sweep the scale factor.
5. **Full LDPC evaluation** of non-bit-exact ideas (single-min with min2 ≈ min1 + δ; partial m2 tracking). A single SPC cannot show their effect; they need the full zip-LDPC decoder BER/FER.
6. ~~Optimized RTL vs baseline~~ done 2026-12-05 (`syn/COMPARE_7nm.md`). Open: net benefit of sign-magnitude output needs the VN adder in the comparison; a sign-off STA/power run (real PDK, P&R) should replace the in-house estimators.
7. **Area/timing estimates** per option (comparator counts, tree depth after padding to 32) to back the PDF's savings table with synthesis numbers.

## 10. How to iterate safely

1. Change `spc_hw_model.py` (or add a new variant file).
2. Run `python test_bitexact.py`; it must print `ALL PASS`. A deliberately non-bit-exact variant gets its own test and its own golden instead.
3. Add a directed case for every bug or corner found (vector + expected behaviour).
4. If the change affects the design note, update `make_design_note.py` and rebuild the PDF.
5. Update Sections 6, 8 and 9 of this file.

## 11. History

- 2026-12-04: Reviewed `spc_poc.py`; explained the CN math, the 2-min trick, Wagner-style behaviour, and the offset edge case (flip only if min2 - OFFSET > min1).
- 2026-12-04: Proposed hardware-friendly structure; verified bit-exact on 300,000 vectors; noted the |-16| = 16 width issue.
- 2026-12-04: Wrote the English design note (PDF); packaged this handover with the frozen golden model, optimized model and regression test.
- 2026-12-05: Symmetric-quantization variant (model, test, RTL option, 7 nm cost); `syn/SYM_QUANT_7nm.md`.
- 2026-12-05: Phase-1 summary report `report/SPC_CN_Phase1_Report.pdf`.
- 2026-12-05: Approximate-min2 variant (model, test, RTL, 7 nm cost); `syn/APPROX_MIN2_7nm.md`.
- 2026-12-05: Further bit-exact CN options (merge2, tournament min2, SM input) in `rtl/spc_cn_opt2.v`; `syn/OPT_SPACE_7nm.md`.
- 2026-12-05: Optimized RTL `rtl/spc_cn_opt.v`; ASAP7 comparison: no internal pipeline needed, −37% area and −36% power at the same interface.
- 2026-12-05: Baseline RTL (`rtl/spc_cn_baseline.v`), bit-exact in RTL and gate-level sim; Yosys synthesis + power estimate at 330 MHz on Nangate45 and ASAP7, parallelism 1024 data/cycle = 36 CN instances (`syn/REPORT.md`).
