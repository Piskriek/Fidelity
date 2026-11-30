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
