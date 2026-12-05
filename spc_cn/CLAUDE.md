# SPC check-node decoder: working rules

Read HANDOVER.md first: context, status, open questions and backlog.

- `spc_poc.py` is the frozen golden model. Never edit it.
- Iterate in `spc_hw_model.py` (or new variant files). It imports constants from `spc_poc.py`; keep it that way.
- After every change run `python test_bitexact.py`; it must print `ALL PASS`. Never weaken or delete existing tests; add a directed case for each corner found.
- A deliberately non-bit-exact variant (symmetric quantization, approximate 2-min) gets its own file, its own golden and its own test. Existing one: approximate min2 = `spc_approx_model.py` + `test_approx.py` (must print ALL PASS) + `rtl/spc_cn_approx.v`; symmetric quantization = `spc_sym_model.py` + `test_sym.py` + `rtl/spc_cn_opt2.v` SYM=1.
- Tie-break is first occurrence (`<=` in `merge`, left = lower index). LLR = 0 is positive. Magnitudes need 5 bits because |-16| = 16.
- Keep HANDOVER.md Sections 6, 8 and 9 current when results or decisions change.
