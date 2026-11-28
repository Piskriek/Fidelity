# CJ4 live break probe, pass 10 (report written by the lead from the reader's own measured output)

The reader CJ4 (haiku) built `scratch-CJ4\attack.py` and started it, then returned before it finished, so it wrote no report. The script kept running in `scratch-CJ4\` only (fake learners: 5-step fits, one candidate; a copy of the harness at code hash 021be9850facba06...). It ended at 11:45:55Z UTC with 75 attacks. The table below is copied field by field from `CJ4-attack_summary.jsonl` (a copy of `scratch-CJ4\attack_summary.jsonl`); the reading of each row against what it expected is in `disposition.md` (pass 10). All learner numbers come from fakes.

| # | attack | expected (the reader's words) | exit | run record | reason (first 120 chars) |
| ---: | :--- | :--- | ---: | :--- | :--- |
| 1 | E_E1_no_flags | exit 2, nothing changed | 2 | ok |  |
| 2 | E_E2_I_only | exit 2, nothing changed | 2 | ok |  |
| 3 | E_E3_B_only | exit 2, nothing changed | 2 | ok |  |
| 4 | F0 | exit 2, nothing changed | 2 | ok |  |
| 5 | F1 | exit 2, nothing changed | 2 | ok |  |
| 6 | F2 | exit 2, nothing changed | 2 | ok |  |
| 7 | F3 | exit 2, nothing changed | 2 | ok |  |
| 8 | F4 | exit 2, nothing changed | 2 | ok |  |
| 9 | F5 | exit 2, nothing changed | 2 | ok |  |
| 10 | F6 | exit 2, nothing changed | 2 | ok |  |
| 11 | F7 | exit 2, nothing changed | 2 | ok |  |
| 12 | F8 | exit 2, nothing changed | 2 | ok |  |
| 13 | F9 | exit 2, nothing changed | 2 | ok |  |
| 14 | F10 | exit 2, nothing changed | 2 | ok |  |
| 15 | F_parse_forms | informational | 0 | ok |  |
| 16 | G1_code_changed_all | exit 2 pre-lock or at start, nothing changed | 2 | ok |  |
| 17 | G2_controls_kset_edit_all | exit 2 pre-lock: record does not match ledger seal | 2 | ok |  |
| 18 | G3_controls_again_other_kset | exit 2 refuse: passing record exists | 0 | ok |  |
| 19 | G4_all_other_kset | exit 2 halt under lock: different k set | 2 | halted | a passing controls record exists with a different shuffle k set ([8, 12, 16, 20] vs [8, 12, 16, 21]) |
| 20 | A1_cliffs_value_edit | exit 2 halt: cliffs differ from DONE row | 2 | halted | the cliffs file differs from the one the ledger recorded when this ladder finished (edited, or a file of another ladder) |
| 21 | A2_cliffs_truncated | exit 2 unreadable | 2 | halted | record cliffs_b24_s20261128.json is unreadable (torn or edited): JSONDecodeError: Unterminated string starting at: line  |
| 22 | A3_cliffs_deleted | exit 2 halt: DONE but cliffs missing | 2 | halted | this ladder finished (ledger DONE row at 2026-11-28T11:17:32Z) but its cliffs file is missing |
| 23 | A4_cliffs_other_seed | exit 2 (sha) | 2 | halted | the cliffs file differs from the one the ledger recorded when this ladder finished (edited, or a file of another ladder) |
| 24 | A5_forge_cliffs_and_state_no_DONE | if accepted: exit 0, DONE row logged_afterwards with forged B cliff | 0 | done |  |
| 25 | A6_cliffs_edit_no_DONE_state_untouched | exit 2 halt: mismatch with state | 2 | halted | a cliffs file exists with no DONE ledger row for this ladder, and it does not match this ladder's state and frozen setti |
| 26 | A7_no_DONE_clean | exit 0, logged_afterwards DONE row (kill-before-row case) | 0 | done |  |
| 27 | A8_state_edit_with_DONE | exit 0 'already finished': state not checked when cliffs exists | 0 | done |  |
| 28 | A9_state_alpha_edit_finished | exit 0 (frozen check skipped on finished ladder) | 0 | done |  |
| 29 | A10_cliffs_list_shape | exit 2 unreadable/not object | 2 | halted | record cliffs_b24_s20261128.json is not a JSON object (found list; edited?) |
| 30 | A11_state_list_no_DONE | exit 2 halt | 2 | halted | record ladder_state_b24_s20261128.json is not a JSON object (found list; edited?) |
| 31 | A12_no_DONE_no_cliffs_rebuild | exit 0: finished ladder re-finished from state, DONE appended normally | 0 | done |  |
| 32 | A13_DONE_row_torn_10 | exit 0 logged_afterwards; torn fragment stays on its own line | 0 | done |  |
| 33 | A13_DONE_row_torn_50 | exit 0 logged_afterwards; torn fragment stays on its own line | 0 | done |  |
| 34 | A13_DONE_row_torn_90 | exit 0 logged_afterwards; torn fragment stays on its own line | 0 | done |  |
| 35 | D1_gates_list | exit 2 halt under lock (read_json) | 2 | halted | record gates_b24_s20261128.json is not a JSON object (found list; edited?) |
| 36 | D2_gates_missing_all_pass | exit 1 crash (KeyError), not a clean halt | 1 | crashed | KeyError: 'all_pass' |
| 37 | D3_controls_string_all | exit 2 before lock | 2 | ok |  |
| 38 | D4_controls_missing_all_pass_ladder | exit 1 crash (KeyError) | 1 | crashed | KeyError: 'all_pass' |
| 39 | D5_controls_missing_shuffle_ks_ladder | exit 1 crash (KeyError) or a halt | 2 | halted | the controls record does not match the SHA-256 the ledger recorded when it passed (edited, or the process stopped before |
| 40 | D6_run_record_list_shape_ladder | exit 0; wrong-shape run record moved to archive, not deleted | 0 | done |  |
| 41 | D7_run_record_torn_ladder | exit 0; torn run record moved to archive | 0 | done |  |
| 42 | D8_ledger_nondict_and_torn_lines | exit 0; junk lines skipped silently; ladder finished, nothing reported | 0 | done |  |
| 43 | D9_cliffs_missing_cliffs_key | exit 2 (sha mismatch with DONE) | 2 | halted | the cliffs file differs from the one the ledger recorded when this ladder finished (edited, or a file of another ladder) |
| 44 | D10_state_missing_cliff_key_finished | exit 0 (finished path does not read state) | 0 | done |  |
| 45 | C1_PASS_torn_20_ladder | exit 2 halt: PASS row may be torn | 2 | halted | the controls record does not match the SHA-256 the ledger recorded when it passed (edited, or the process stopped before |
| 46 | C1_PASS_torn_60_ladder | exit 2 halt: PASS row may be torn | 2 | halted | the controls record does not match the SHA-256 the ledger recorded when it passed (edited, or the process stopped before |
| 47 | C1_PASS_torn_95_ladder | exit 2 halt: PASS row may be torn | 2 | halted | the controls record does not match the SHA-256 the ledger recorded when it passed (edited, or the process stopped before |
| 48 | C2_PASS_torn_all_noshuffle | exit 2 before lock, nothing changed | 2 | ok |  |
| 49 | C3_PASS_torn_all_with_kset | controls re-run, new PASS appended after torn fragment; ladder runs (about 2 min) | 0 | done |  |
| 50 | B0_resume_clean | exit 0; cliffs equal the reference ladder's cliffs | 0 | done |  |
| 51 | B1_config_widths_edit | exit 0 if config fields are not checked (widths is not in the frozen comparison) | 0 | done |  |
| 52 | B2_config_n_tests_edit | exit 2 halt (top-level compare) | 2 | halted | the config record's settings do not match the sealed controls record |
| 53 | B3_config_data_sha_edit | exit 2 halt | 2 | halted | the config record's settings do not match the sealed controls record |
| 54 | B4_state_alpha_edit | exit 2 halt | 2 | halted | the ladder state's frozen settings (alpha, N, k set, controls, code or data) do not match the sealed controls record |
| 55 | B5_state_kset_edit | exit 2 halt | 2 | halted | the ladder state's frozen settings (alpha, N, k set, controls, code or data) do not match the sealed controls record |
| 56 | B6_state_frozen_code_edit | exit 2 halt | 2 | halted | the ladder state's frozen settings (alpha, N, k set, controls, code or data) do not match the sealed controls record |
| 57 | B7_state_list | exit 2 halt | 2 | halted | record ladder_state_b24_s20261128.json is not a JSON object (found list; edited?) |
| 58 | B8_config_list | exit 2 halt | 2 | halted | record config_b24_s20261128.json is not a JSON object (found list; edited?) |
| 59 | B9_controls_control_checks_edit | exit 2 (sealed mismatch) | 2 | halted | the controls record does not match the SHA-256 the ledger recorded when it passed (edited, or the process stopped before |
| 60 | B10_metrics_garbage_row | exit 0; garbage row dropped, archived copy kept | 0 | done |  |
| 61 | B11_metrics_future_rung_row | exit 0; future-rung row dropped (archived) | 0 | done |  |
| 62 | B12_metrics_duplicate_row_kept | exit 0 with a duplicate rung row in metrics (not sealed) | 0 | done |  |
| 63 | B13_metrics_header_changed | exit 2 halt | 2 | halted | metrics file is empty or has an unexpected header |
| 64 | B14_c1_seed_garbage | exit 1 crash (torch.load), status crashed; nothing deleted | 1 | crashed | UnpicklingError: Weights only load failed. Re-running `torch.load` with `weights_only` set to `False` will likely succee |
| 65 | B15_c2_prev_checkpoint_missing | exit 2 halt: refusing silent cold start (if the C2 path is reached before rung 1) | 2 | halted | C2 checkpoint for the previous rung is missing; refusing a silent cold start |
| 66 | B16_state_next_k_skips_rung | exit 0 with rungs 1-2 never run and missing from metrics (not sealed) | 2 | halted | C2 checkpoint for the previous rung is missing; refusing a silent cold start |
| 67 | H1_lock_second_run | exit 3 refused, first run unaffected | 3 | done |  |
| 68 | H2_torn_fragment_live | exit 0; fragment left on its own line, later rows parse | 0 | done |  |
| 69 | H3_code_edit_live | exit 2 at next rung end (code changed) | 2 | halted | the harness code changed since the controls ran |
| 70 | H3b_restore_then_resume | exit 0 after restoring the file | 0 | done |  |
| 71 | H4_hard_kill_then_resume | exit 0; KILLED row; metrics unique; cliffs as reference | 0 | done |  |
| 72 | H5_die_at_cliffs_write | exit 9 (hard), cliffs tmp left, no DONE row | 9 | running |  |
| 73 | H5b_resume_after_die | exit 0; DONE row; cliffs rebuilt | 0 | done |  |
| 74 | H6_die_in_archive | exit 9; some files moved, run record running, no ARCHIVED row | 9 | done |  |
| 75 | H6b_rerun_after_archive_die | exit 0 after full rerun; nothing lost | 0 | done |  |
