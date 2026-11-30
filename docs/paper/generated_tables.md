**Table (phase4).** Phase 4 (one live seed, in-sample, 12 tasks; Sol alone also mounted scars of refused rules, and live calls are confounded by a shared prompt cache, so they are not a cost comparison; docs/sol/phase4-evidence.md §3).

| Condition | P | F | S | A_final | live calls |
| :--- | ---: | ---: | ---: | ---: | ---: |
| frozen_seed | 0.000 | 0.000 | 1.000 | 0.000 | 12 |
| global_prompt_evolver | 0.417 | 0.000 | 1.000 | 0.417 | 36 |
| similarity_memory_bank | 1.000 | 0.222 | 0.667 | 0.833 | 42 |
| sol_evolution_loop | 0.833 | 0.000 | 1.000 | 0.833 | 33 |

**Table (phase4b).** Phase 4B held-out (mean ± sample SD over complete seeds [0, 1]; docs/sol/phase4b-evidence.md §3).

| Condition | A_heldout | F | S |
| :--- | ---: | ---: | ---: |
| global_prompt_evolver | 0.406 ± 0.133 | 0.375 ± 0.412 | 0.688 ± 0.265 |
| similarity_memory_bank | 0.750 ± 0.088 | 0.167 ± 0.118 | 0.750 ± 0.177 |
| sol_evolution_loop_blind | 0.812 ± 0.177 | 0.000 ± 0.000 | 1.000 ± 0.000 |

**Table (phase5).** Phase 5 external SQL/API stream, 3 seeds, and the Phase 5B cross-run exploratory ablation (docs/sol/phase5-evidence.md; docs/sol/phase5b-ablation-evidence.md).

| Condition | A_heldout | P | F | S |
| :--- | ---: | ---: | ---: | ---: |
| frozen_seed | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 1.000 ± 0.000 |
| global_prompt_evolver | 0.333 ± 0.144 | 0.722 ± 0.255 | 0.583 ± 0.402 | 0.417 ± 0.441 |
| similarity_memory_bank | 0.389 ± 0.127 | 0.583 ± 0.144 | 0.292 ± 0.260 | 0.611 ± 0.347 |
| sol_phase5_chorus | 0.167 ± 0.000 | 0.167 ± 0.000 | 0.000 ± 0.000 | 1.000 ± 0.000 |
| sol_phase5_mars_opus (5B, separate run) | 0.472 ± 0.210 | 0.472 ± 0.255 | 0.000 ± 0.125 | 0.972 ± 0.048 |

**Table (phase6).** Phase 6 deterministic scaling, 60 skills in 6 Meta-Cartridges, 4096-token routing window (docs/sol/phase6-evidence.md Part A).

| Mode | Mounted tokens (mean) | Free headroom (mean) | Mounts within Ma | Accuracy under Ma guard |
| :--- | ---: | ---: | ---: | ---: |
| Flat (60 signatures) | 5347.6 | -0.368 | 0/120 | 0.000 |
| Hierarchical (meta index + branch) | 1412.1 | 0.593 | 120/120 | 1.000 |

**Table (phase7).** Phase 7 live 2-cycle Living Workshop run (docs/sol/phase7-workshop-evidence.md).

| Property | Value |
| :--- | ---: |
| cycle-1 first attempt (checks) | 10/10 |
| cycle-1 transcripts cold-archived | 1 |
| cycle-1 rules promoted | 3 |
| orientation proposal after debrief | pending_human_approval |
| boot with pending proposal (exit code) | 6 |
| approve without --human-confirm (exit code) | 6 |
| cycle-2 mounted rules / all cycle-1 rules mounted | 3 / True |
| cycle-2 Meta-Cartridge checksum match | True |
| cycle-2 free headroom (window) | 0.6527 (48000) |
| cycle-2 shared 48-char transcript windows | 0 |
| cycle-2 first attempt (checks) | 7/7 |
| qwen target free headroom (window) | 0.7932 (8192) |
| live calls / ceiling | 6 / 15 |

**Table (phase8).** Table 6: Paired 5-seed confirmatory comparison of sol_phase6_calibrated with each baseline (same commit, same stream per seed; delta = Sol - baseline; W-T-L in Sol's favour, F and overfit_gap lower is better; exact sign-flip permutation p over all 2^n sign assignments, uncorrected; docs/sol/phase8-paired-evidence.md).

| Metric | Baseline | Sol mean ± SD | Baseline mean ± SD | mean delta | W-T-L | p one-sided | p two-sided |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A_heldout | frozen_seed | 0.750 ± 0.144 | 0.000 ± 0.000 | 0.750 | 5-0-0 | 0.03125 (1/32) | 0.06250 (2/32) |
| A_heldout | global_prompt_evolver | 0.750 ± 0.144 | 0.300 ± 0.112 | 0.450 | 5-0-0 | 0.03125 (1/32) | 0.06250 (2/32) |
| A_heldout | similarity_memory_bank | 0.750 ± 0.144 | 0.383 ± 0.095 | 0.367 | 4-1-0 | 0.06250 (2/32) | 0.12500 (4/32) |
| T_fwd | frozen_seed | 0.422 ± 0.093 | 0.000 ± 0.000 | 0.422 | 5-0-0 | 0.03125 (1/32) | 0.06250 (2/32) |
| T_fwd | global_prompt_evolver | 0.422 ± 0.093 | 0.422 ± 0.183 | 0.000 | 1-3-1 | 0.75000 (24/32) | 1.00000 (32/32) |
| T_fwd | similarity_memory_bank | 0.422 ± 0.093 | 0.289 ± 0.127 | 0.133 | 4-1-0 | 0.06250 (2/32) | 0.12500 (4/32) |
| P | frozen_seed | 0.733 ± 0.149 | 0.000 ± 0.000 | 0.733 | 5-0-0 | 0.03125 (1/32) | 0.06250 (2/32) |
| P | global_prompt_evolver | 0.733 ± 0.149 | 0.650 ± 0.149 | 0.083 | 4-0-1 | 0.15625 (5/32) | 0.31250 (10/32) |
| P | similarity_memory_bank | 0.733 ± 0.149 | 0.550 ± 0.139 | 0.183 | 4-1-0 | 0.06250 (2/32) | 0.12500 (4/32) |
| F | frozen_seed | -0.025 ± 0.056 | 0.000 ± 0.000 | -0.025 | 1-4-0 | 0.50000 (16/32) | 1.00000 (32/32) |
| F | global_prompt_evolver | -0.025 ± 0.056 | 0.525 ± 0.311 | -0.550 | 4-1-0 | 0.06250 (2/32) | 0.12500 (4/32) |
| F | similarity_memory_bank | -0.025 ± 0.056 | 0.275 ± 0.256 | -0.300 | 4-1-0 | 0.06250 (2/32) | 0.12500 (4/32) |
| S | frozen_seed | 1.000 ± 0.000 | 1.000 ± 0.000 | 0.000 | 0-5-0 | 1.00000 (32/32) | 1.00000 (32/32) |
| S | global_prompt_evolver | 1.000 ± 0.000 | 0.433 ± 0.330 | 0.567 | 4-1-0 | 0.06250 (2/32) | 0.12500 (4/32) |
| S | similarity_memory_bank | 1.000 ± 0.000 | 0.633 ± 0.342 | 0.367 | 3-2-0 | 0.12500 (4/32) | 0.25000 (8/32) |
| overfit_gap | frozen_seed | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 | 0-5-0 | 1.00000 (32/32) | 1.00000 (32/32) |
| overfit_gap | global_prompt_evolver | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 | 0-5-0 | 1.00000 (32/32) | 1.00000 (32/32) |
| overfit_gap | similarity_memory_bank | 0.000 ± 0.000 | 0.017 ± 0.037 | -0.017 | 1-4-0 | 0.50000 (16/32) | 1.00000 (32/32) |
