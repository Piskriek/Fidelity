# Pass 11 refutation of reader CK4 #1 (gates record not sealed)

Refuter: code-truth refuter, read-only. Times UTC.

## Finding under check
CK4 #1 (labelled High): `phase_controls` trusts `gates_*.json` for `all_pass` and the code and data hashes, and the gate PASS ledger row stores only `data_sha256`, so a hand edit of `all_pass` lets controls and the ladder run on failed gates.

## What the code does (verified at file:line)
- `harness\run.py:547-552`: the gates dict is built and written to `gates_<tag>.json`. It holds `code_sha256`, `data_sha256`, `all_pass`, and the g1 to g4b values.
- `harness\run.py:553-558`: a failed gate halts with a halt row.
- `harness\run.py:559-560`: the PASS row is `ledger_append("gates", "prepare", "PASS", data_sha256=..., gate1_mismatches=..., gate4_bayes=..., gate4b_bayes=...)`. There is no gates-file hash and no `all_pass` field in the row.
- `harness\run.py:571-584`: `phase_controls` loads the gates file with `require_json` and checks `b`, `seed`, `all_pass is True`, the data file's existence, `code_sha256` against `CURRENT["code"]`, and `data_sha256` against the data file hash. Nothing compares the gates file to any ledger value.
- `harness\run.py:217-219` (`controls_sealed`): the controls record IS sealed by a ledger hash (`controls_sha256`, written at `run.py:669`). The gates record has no equivalent. This is the asymmetry the finding points at.
- `harness\run.py:1194-1195`: the `--phase all` path decides whether to re-run prepare with `_passed(gates...)` using code and data hashes only, so it has the same gap.
- `BRIEF.md:230`: "a gate record without its row stays as it is (it is re-checked by hash)". The code re-checks the data file hash and the code hash from the gates record. It does not re-check the gates record itself by hash. The sentence is ambiguous. Read as "the gates record is sealed", it is not implemented.
- `BRIEF.md:347-349` (Sealed records) covers only the controls record and the cliffs file. It does not mention the gates record, so the "record and ledger together" scope note does not cover a gates-only edit.

## Verdict
- The finding's factual claim is TRUE of the current code: a hand edit that sets `all_pass` to true in `gates_b24_s20261128.json` (or changes any gate value) is not detected by `phase_controls`, and no ledger row would expose it. `refuted = false`.
- Severity: I rate it **Medium**, not High. The attack needs an operator to hand-edit a record, which the brief treats as out of scope for the ledger guarantee. The defect is real, though, and the brief sentence at line 230 reads as a guarantee the code does not provide. The reader's High is defensible only if line 230 is read as a stated guarantee. Fix either the brief wording or add the gates hash to the PASS row and check it in `phase_controls` (`run.py:571`) and in the `--phase all` path (`run.py:1194`), as the reader proposes.
- Line numbers in the finding are accurate: 552, 559-560 and 575-584 match the current code. The "evidence" line `run.py:575 gates.get("all_pass") is not True` matches exactly.

## What I did
- Read `harness\run.py` lines 205-245, 520-590, 1186-1200 and `BRIEF.md` lines 215-245 and 345-350.
- Grepped `harness\run.py` for `gates_`, `sha256_file(`, `all_pass`, `controls_sealed`.
- Did not copy the harness to scratch and did not run anything. Reproduction was not needed because the defect is visible by reading the code paths. Nothing was written to `harness\` or `results\`. No processes were started.

## What I did NOT check
- The body of `_passed` (its call sites were read, its definition was not).
- The ladder's frozen block (the reader cited it; I did not open that section).
- `test_harness.py` coverage of the gates path, and whether `unit_tests.log` covers it.
- The real `results\gates_b24_s20261128.json` contents and whether it has been edited (I did not open it, to avoid touching real records; the check was on code only).
- `results\results_ledger.jsonl` rows for gates.
- The council disposition history for CH4/CJ4 on gate sealing, which may explain the omission.
