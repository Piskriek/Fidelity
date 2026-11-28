# CK5 #3 code-truth refutation (pass 11)

Verdict: refuted=false. The finding is TRUE of the current code. Severity: Medium (agree with reader).

## What the code does (checked by reading, not by running)

- Controls record: `harness/run.py:651-661` writes `code_sha256`, `data_sha256`, `settings` (with `threads`, but no interpreter or library versions) and `rows`. No `torch`, `numpy`, `mpmath` or `python` field.
- Controls seal: `run.py:668-669` writes the controls SHA-256 to the ledger; `controls_sealed()` at `run.py:709` checks it.
- Ladder first start: `run.py:761-773` builds `cfg_expected`, which includes `"python": sys.version.split()[0]`, `"numpy": np.__version__`, `"torch": torch.__version__`, `"mpmath": mpmath.__version__` taken from the interpreter running now.
- The comparison against the config record happens only if the file already exists: `run.py:774-782` (`if os.path.exists(path(cfg_name))`). On the first ladder start the config file is absent, so nothing is compared.
- The config is then written from the current versions: `run.py:812-813`.
- The `frozen` block (`run.py:734-737`) and its SHA (`run.py:738`) contain only n_tests, alpha, control_checks, shuffle_ks, controls_sha256, code_sha256, data_sha256. No library versions, so the frozen check at `run.py:748-758` cannot see a version change either.
- The comment at `run.py:760` ("any hand edit or a change of library version halts") is therefore true only on a restart after a config exists, not on the first start after controls. The comment overstates the guard.
- The controls phase (`run.py:564-672`) runs under the then-current torch; `torch.set_num_threads(1)` at `run.py:569`. Nothing in the controls path records the version.

Result: a torch (or numpy/mpmath/python) change between the sealed controls and the first ladder start is not detected. The ladder then runs under a library the controls never checked, and its config records the new version as if it were the sealed one. The reader's failure scenario follows from this trace. I did not reproduce the live C2 run (see below), so the "exit 0; config records 2.4.0" part rests on the reader's report.

## Severity note

- Medium is fair. It can plausibly yield cliffs from a library that the controls did not certify, which is a wrong-result path, and the operator would not be warned.
- The code comment at `run.py:760` states a guarantee the code does not give on first start. If the lead's rule treats a broken stated guarantee as High, this would be High. I did not find that guarantee in BRIEF.md (grep for "version" at BRIEF.md lines 32, 34, 183, 230 returns no library-version rule), so I keep it at Medium.

## Suggested check for the fix owner

The reader's proposed fix (write versions into the controls record and compare at ladder start) closes this. The comment at `run.py:760` should be corrected whatever the fix, or made true by the fix.

## What I did not check

- Did not run the reader's live C2 reproduction or any harness command. No controls or ladder was run, no code was changed, and no files under `harness\` or `results\` were written.
- Did not open `drive.py` (the `--torch-version` override) or the reader's `scratch-CK5-v3` copy, so I cannot confirm how the simulated version was injected.
- Did not inspect `results\results_ledger.jsonl` or `results\commands.log` for the reader's exit-0 and config-2.4.0 evidence.
- Did not run unit tests (`harness\test_harness.py`); I did not check whether any test covers version mismatch.
- Did not check `chaos_models.py` or `chaos_data.py` for version-dependent behaviour, and did not open any `.jsonl` session transcript.
- Did not check whether `controls_sealed()` (`run.py:211`) or `require_json` (`run.py:237`) hash or compare more than the file bytes; I read only the call sites.
