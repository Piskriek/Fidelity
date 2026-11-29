# B3 — Second-Reader Refutation (`P11`) & Two-Pass Convergence Audit

**Timestamp:** `2026-11-29 12:12 UTC` / `2026-11-29 14:12 SAST (UTC+2)`
**Target:** Refute Pass #1 (`codex/jupiter-cl4-council-pass-1` @ `<PASS1_COMMIT_SHA>`, `docs/council/2026-11-29-jupiter-cl4-pass1-set-a/`) and second-read all Pass #2 Lens Set B candidate findings against exact `file:line`.

## Thesis

Item 2.1 (`P11` Second-Reader Refutation of Council Pass #1) is **BLOCKED / Honest Null (`P14`)**: the prompt left `<PASS1_COMMIT_SHA>` unpopulated, and exhaustive read-only checks confirmed that neither `codex/jupiter-cl4-council-pass-1` nor `docs/council/2026-11-29-jupiter-cl4-pass1-set-a/` exists in `origin` (16 remote branches, 8 PR refs, 0 issues, 0 forks), local workspace, or Google Drive (`list_files`, `search_files`, `list_drives`). Consequently, Two-Pass Multi-Lens Convergence (`ΔBugs == 0 && ΔL_meta <= 0`) is **NOT ACHIEVED**. Internally, second-reader refutation of Pass #2's own raw candidate list (`12` raw candidates across `B1, B2, O1–O3`) confirms **0 High**, **5 Medium**, and **6 Low** real defects while **refuting 4 non-defects** (`raw-byte whitespace drift`, `frozen omission of gates_sha256`, `empty/null gates_sha256 bypass`, and `peak_mb NaN verdict corruption`) so zero inflated claims enter `STEER.md`.

## Findings

### Part A — Pass #1 Refutation Status (`P11` / `P14`)

| ID | Status | Checked Sources | Verbatim Evidence | Required Action |
| :--- | :--- | :--- | :--- | :--- |
| P1-REF | **BLOCKED (Honest Null)** | `git ls-remote origin`, `gh pr list --state all`, `gh issue list --state all`, `gh api repos/Piskriek/Fidelity/forks`, `docs/council/`, Google Drive | Newest remote commit is `arena/7d2ade3a-fidelity` (`a1482bb...`, `2026-11-29T11:31:02Z`); 0 branches/PRs/files matching `codex/jupiter-cl4-council-pass-1` or `2026-11-29-jupiter-cl4-pass1-set-a`; `<PASS1_COMMIT_SHA>` literal placeholder. | Publish Pass #1 commit SHA & reports, then re-run `P11` line-by-line refutation before any convergence decision. |

### Part B — Internal Second-Reader Refutation of Pass #2 Candidates (`raw: 15 -> confirmed: 11, refuted/safe: 4`)

| ID | Raw Claim (Source) | `file:line` | Verdict | Second-Reader Justification |
| :--- | :--- | :--- | :--- | :--- |
| F1 | `next_step` tells operator to restore `results_ledger.jsonl` (`B1-2`) | `cl4-gates-seal.patch:13-14` (patched `run.py:777-778`) | **CONFIRMED (Medium)** | Verbatim quote contradicts `run.py:269` (`never rewritten`), `archive()` (`run.py:374-393`), and Blueprint Sec 6.2 (`No Silent Erasures`). |
| F2 | `phase_ladder` hashes `gates` without parsing payload (`B1-3`, `O1-2`) | `cl4-gates-seal.patch:7-25`; patched `test_harness.py:825-835` | **CONFIRMED (Medium)** | Existing test literally proves `gates` missing `all_pass` passes lines `771-789` when both seals point to it; diverges from `phase_controls:619-635`. |
| F3 | TOCTOU read-vs-hash split (`controls`) & 10-min rehash (`phase_controls`) (`O1-1`) | `run.py:622,703,754,761,796` (patched `815`) | **CONFIRMED (Medium)** | Verified 3 separate disk opens of `controls` in `phase_ladder` and unpinned `sha256_file` after ~10 min controls run at `run.py:703`. |
| F4 | `sha256_file` follows symlinks/FIFOs without `S_ISREG`/`O_NOFOLLOW` (`O1-3`) | `run.py:120-125`; patched `run.py:773` | **CONFIRMED (Medium)** | `open(p, "rb")` blocks forever on FIFO/`/dev/zero` (no `OSError`, no halt) and follows external symlinks. |
| F5 | `last_ledger` ignores subsequent `prepare` `archive`/`HALTED` rows (`O2-1`) | `run.py:226-229`; patched `run.py:774` | **CONFIRMED (Medium)** | Filter checks only `(b, seed, event, verdict)`; archived/superseded `G1`+`C1` remain selectable after a later failed `prepare`. |
| F6–F11 | `no_copy` omission (`B1-4`); asymmetric `OSError` + missing `unreadable` count (`O2-2`); `peak_mb` NaN + vacuous Linux test (`O2-3`); unguarded `metrics_rows_kept` (`O2-4`); missing `gates["versions"]` (`O3-2`); `finish_late`/checkpoint gaps (`O3-3`) | `run.py:154,237,252,280,396,595,761,873,951,979,1284`; `test_harness.py:294`; `patch:18,24` | **CONFIRMED (6 Low)** | Every line verified; none causes a single-file seal bypass, so severity stays strictly Low (no inflation). |
| R1 | Non-canonical JSON/whitespace hashing causes bypass | `run.py:120-125,153-170,600,703` | **REFUTED (Safe)** | Raw-byte SHA-256 is consistent across `prepare`/`controls`/`ladder`; whitespace edits fail closed (halt). Only CRLF checkout risk noted as Low. |
| R2 | Omitting `gates_sha256` from `frozen` dict allows tamper | Patched `run.py:814-817` | **REFUTED (Safe)** | `frozen["controls_sha256"]` binds `controls["gates_sha256"]` transitively; omitting a new key avoids breaking `frozen_sha` compatibility. |
| R3 | Empty 0-byte file or missing/`null` `gates_sha256` bypasses check | `run.py:120-125`; patched `run.py:779-789` | **REFUTED (Safe)** | `sha256_file` always returns a 64-hex `str` (even `e3b0c44...`); `!=` cleanly rejects `None`, `""`, int, bool, or mismatch. |
| R4 | `peak_mb() == NaN` corrupts `rows_sha` or statistical cliffs | `run.py:248-249,396-400,951` | **REFUTED (Bounded)** | `rows_sha` hashes CSV strings (`"nan"`); `chaos_stats` never reads column 13. Bounded strictly to telemetry/Linux test vacuity (`F8`). |

## Not Checked

- Pass #1 findings (`0` files available to refute — `BLOCKED / Honest Null`).
- Live runtime execution of any new stress tests (`UNEXECUTED` — missing `numpy`/`torch`/`mpmath`).

## SQ distortion log

`P11` (strict second-reader refutation enforced: 4 non-defects explicitly refuted rather than padded into findings), `P14` (Pass #1 gap declared upfront as Honest Null), `C35` (calibrated severities: 0 High, 5 Medium, 6 Low).
