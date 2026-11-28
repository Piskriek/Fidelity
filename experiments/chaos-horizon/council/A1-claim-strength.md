# A1 claim-strength review of BRIEF.md (lens: claim strength and evidence)

**Overall:** The math holds. The bit rule, the 2^k identity, σ = 0.195 %, the 50.73 % line, 16,000 = 200 × 80, the test count (28 = 23 + 5) and the SAST conversion all check out. The overreach is in the information-ceiling bound, the word "confirms", the causal claim for G11/G12, and "measured" tags with no saved command.

**What I checked**
- Read BRIEF.md in full. Re-derived the identity 4x(1−x) = sin²(2πφ) and the bit rule x_k > 1/2 ⇔ b_{k+1} ≠ b_{k+2}. Both hold.
- `fidelity_fractal.py` 9–26, 45, 89–95, 268, 960–962, 1065–1082: imports, command list, null template and float validation as cited. `:45` is the name list, not the placeholder.
- `test_fidelity_fractal.py` 205–229: `:213` does assert that a 2,000-deep array is rejected.
- `FIDELITY_AI_MODE.md` 159 and `light_being_kernel.mjs` 1–30.
- Grep of the main-branch `tools/` and `docs/` for learner, loss, train and VSA terms: no hits in `fidelity_fractal.py`. Glob for `fidelity_fractal*` in `C:\Fidelity` and `tools/` in `D:\fidelity-repo`: none found.

**Not checked:** I did not run any test, probe or script. I did not read the Codex branch or its diff. I did not check `setup_fidelity_local_model.py:143-144`, the `D:\fidelity-twin` absence, the owner quote at line 11 against the record, `probe_torch.py`, or any nvidia-smi or Get-CimInstance output.

| # | severity | BRIEF line | finding | suggested fix |
| :--- | :--- | :--- | :--- | :--- |
| 1 | High | 67–68 | "no method can beat chance beyond k ≈ b − 2" is stated as a bound. It is an information-count argument. The oracle (§5) shows one construction reaching that level, not that no learner can exceed it. The map x = sin²(πφ) is also two-to-one (φ and 1−φ give the same x), and the φ-resolution of a b-bit x depends on the local slope, so "b bits of φ" is not uniform. | Write: "[inference] a learner's accuracy should plateau near k ≈ b − 2; the oracle attains that level, it does not bound all methods." Drop "no method can". |
| 2 | Medium | 50 | "Codex's work confirms G10." The check covered the diff hunks the author read. It does not confirm absence on the branch. | "The diff shows no learner code" and name the diff read. |
| 3 | Medium | 32 (G10) | `light_being_kernel.mjs:13` ("neither host computes a loss") is about the WoW addon hosts, not the Python tools or the Codex branch. The grep only covered `main`. | Cite the grep command for `main`. Scope the claim to `main`. Mark the branch "not seen". |
| 4 | Medium | 34 (G12) | "Cause of G11" is stated as fact. `:89–95` shows no depth bound of its own and a `RecursionError` catch, which supports the reading, but no test isolates the recursion limit. The depth probe (2000/10000/100000/1000000) has no command or output saved. | Mark as "[inference from code]", or run the probe with a recorded command and the Python version. |
| 5 | Medium | 60 | "0 mismatches (measured, this session)" has no script path or log. Under C35 a "measured" tag needs the command. | Save the script and a `commands.log` line before using the tag. |
| 6 | Medium | 101–103 | Two thresholds: controls use 50 % + 3σ (≈ 50.59 %), the ladder uses p < 1e-4 (≈ 50.73 %). "Fails p < 1e-4" is ambiguous. "Near 2 %" is a union-bound ceiling (at most about 2 %). | Use one threshold, or justify both. Define the cliff plainly. Say "at most about 2 %". |
| 7 | Medium | 66 | "Labels … cannot drift." Labels are exact integer bits, but a coding error can still mislabel. | "Labels are computed from exact integer bits; the check at line 60 tests this." |
| 8 | Medium | 33 (G11) | "The one failure is real" and "27 of 28 pass" are reported with a timing but no saved output. The test count is correct (28 by static count), and `:213` supports the failing assertion. | Save the unittest output to `commands.log`. |
| 9 | Low | 64 | "Chance is exactly 50 % at every k" is true for the population with φ uniform (checked). Test-split accuracy will vary. | "50 % in the population; a split varies by about ±0.2 %." |
| 10 | Low | 55–58 | The §3 heading says "(verified)" but the section mixes verified algebra with [inference] bullets. | Tag each bullet, not the section. |
| 11 | Low | 31 (G9) | "Stdlib-only document tools" omits the optional external model command (`fidelity_fractal.py:1074, 1080`, and the header at lines 5–7). | Add "with an optional external model command". |
| 12 | Low | 32 (G10) | "Four Floats are `null` placeholders" cites `:45` (names). The null template is at `:268`. `FIDELITY_AI_MODE.md:159` says Node 4 accepts estimates or null. | Cite `:268` and quote the doc. |
| 13 | Low | 40–47 | "Most likely remain" is a labelled inference based on diff hunks I could not see. It is tagged correctly. | Run the test once the branch is pushed. |
| 14 | Low | 23–28 (G1, G2, G6) | "Measured" rows cite outputs ("Get-CimInstance output", "nvidia-smi output") that are not saved in the folder. | Save these outputs to `results/commands.log` or the council folder. |
| 15 | Low | 45 | "Recount: 10 × 2 + 1 = 21" is correct arithmetic, but the probe list it counts from is not cited. | Cite the guide line. |
