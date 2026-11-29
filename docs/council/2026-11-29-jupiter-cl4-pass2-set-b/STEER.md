# STEER — Jupiter CL4 #1 Pre-Flight Council Pass #2 (Lens Set B)

**Timestamp:** `2026-11-29 12:13 UTC` / `2026-11-29 14:13 SAST (UTC+2)`
**Reviewer role:** Independent Council Reviewer #2 (Referee-only, `P10`) on session branch `arena/3e6b4a54-fidelity` (base `main` @ `4c5730e5cc9e3b6c60c8e3d0e83a3ac7930d1e31`; platform branch name is fixed, so `codex/jupiter-cl4-council-pass-2` cannot be created).
**Frozen targets verified:**
- Pre-flight bundle: `arena/7d2ade3a-fidelity` @ `a1482bbfe604a796bc008201af15fcae95c1edc3`
  - `experiments/jupiter-preflight/cl4-gates-seal.patch`: SHA-256 `213722932ea89908f0a55dd071e0ef1edb699e28618aaa16a1760116941048b7` (10,504 bytes — **MATCH**; `git apply --check` + `py_compile` pass on `/tmp` copy of `9411d34`, producing byte-identical post-patch `run.py` `fc5da616...` and `test_harness.py` `056e07fc...`).
  - `experiments/jupiter-preflight/evidence.jsonl`: 36 events, 0 chain errors, tip `bb903bf9c183fa960bb263e51c72a34e857d59ce11239509b48441f7f4b071bb` (**MATCH**; 30/30 repo artifact refs and 579/579 tree manifest files verified).
- Target harness: `claude/chaos-horizon` @ `9411d34fb03633f402d756bf81927399bbfa2532`.
- Council Pass #1: `codex/jupiter-cl4-council-pass-1` @ `<PASS1_COMMIT_SHA>` (`docs/council/2026-11-29-jupiter-cl4-pass1-set-a/`) — **ABSENT (`P14` Honest Null / BLOCKED)**.

## Vector

**Two-Pass Multi-Lens Convergence (`ΔBugs == 0 && ΔL_meta <= 0`) is NOT ACHIEVED.**

Two independent gates remain open:
1. **Procedural Gate (`P11` / `P14` BLOCKER):** Council Pass #1 (`codex/jupiter-cl4-council-pass-1` @ `<PASS1_COMMIT_SHA>`) has not been pushed to `origin`, any PR/issue/fork, local disk, or Google Drive. Zero Pass #1 findings could be second-reader refuted; one independent pass cannot satisfy Blueprint Sec 6.1 gate #2 (*"Execute two clean council passes with zero new defects"*).
2. **Confirmed Pass #2 Lens Set B Defects (after `B3` second-reader refutation: `0` High, `5` Medium, `6` Low confirmed; `4` non-defects refuted):**
   - `cl4-gates-seal.patch` genuinely closes Pass 12 `CL4 #1`'s core single-file offline tamper gap (`B1-5`, `O3-4`), and the pre-flight bundle's provenance chain is bit-for-bit clean (`B2-4`).
   - However, **5 Medium** defects block `0 High / 0 Medium` Mode B convergence:
     1. **F1 (`B1-2`):** `cl4-gates-seal.patch:12-14` (patched `run.py:776-778`) — `next_step` tells the operator to `"put back the gates record and results ledger from the same passing prepare run"`, contradicting the append-only ledger contract (`run.py:269`, `BRIEF.md:234`, Blueprint Sec 6.2 *No Silent Erasures*) and referencing a ledger archive `archive()` (`run.py:374-393`) never creates.
     2. **F2 (`B1-3`, `O1-2`):** `cl4-gates-seal.patch:7-25` (patched `run.py:771-789`), proven by `cl4-gates-seal.patch:165-177` (patched `test_harness.py:825-835`) — `phase_ladder` hashes `gates_{T}.json` without parsing it or verifying `all_pass is True`, `b`, `seed`, `code_sha256`, and `data_sha256` (diverging from `phase_controls:619-635`).
     3. **F3 (`O1-1`):** `run.py:622,703,713,721,754,761,796` (patched `754,761,815,1115,1144`) — TOCTOU seams: `phase_controls` verifies `gates_sealed` at `:622` then re-hashes disk 10 min later at `:703` without pinning; `phase_ladder` reads `controls` at `:754` then re-hashes disk at `:761` and `:815` (read-vs-hash split); `gates_sha` is checked only at entry, never pre-`cliffs`; `write_json` digests at `:713` and `:1126` are discarded.
     4. **F4 (`O1-3`):** `run.py:120-125` (`sha256_file`), called at `cl4-gates-seal.patch:9` (patched `run.py:773`) — plain `open(p, "rb")` without `os.lstat` / `stat.S_ISREG` / `O_NOFOLLOW` hangs indefinitely on a FIFO/`/dev/zero` symlink (DoS, no halt row) and follows external symlinks.
     5. **F5 (`O2-1`):** `run.py:226-229` (`last_ledger`), called at `cl4-gates-seal.patch:10` (patched `run.py:774`) — filters only `(b, seed, "gates", "PASS")`, ignoring subsequent `prepare` `ARCHIVED`/`HALTED` invalidations if archived `G1`+`C1` files are restored.
   - **6 Low** items (worth folding in cleanly while amending the patch):
     - `F6` (`B1-4`): `cl4-gates-seal.patch:18-19,24-25` omit `no_copy` (`run.py:814-815`).
     - `F7` (`O2-2`): Asymmetric `OSError` guards (`run.py:252-256,761,804,815,857,998,1284` vs patched `:772-778`) and omitted `unreadable` ledger line warning at patched `:779-783` (vs `:762-766`).
     - `F8` (`O2-3`): `peak_mb() == NaN` on Linux (`run.py:396-400,951`) leaves `< 500 MB` unmeasured on Linux and renders `test_peak_memory_is_measured` (`test_harness.py:294-298`) a vacuous 0-assertion pass on Linux.
     - `F9` (`O2-4`, `O2-5`): Unguarded UTF-8/NUL CSV read in `metrics_rows_kept` (`run.py:237-238`); `json_bytes`/`ledger_append` (`run.py:154,280`) omit `allow_nan=False` and lack `-text` `.gitattributes` CRLF protection.
     - `F10` (`O3-1`): `gates_{T}.json` (`run.py:595-600`) omits `versions` (unlike `controls`), allowing `prepare (3.12.10) -> controls (3.11.2)` without halting; unit test only mutates `"torch"`.
     - `F11` (`O3-2`, `O3-3`): `load_checkpoint` (`run.py:979`) hashes outside `try/except`; `finish_late` (`patched run.py:892-895`) skips `metrics`/checkpoints; boundary tests lack 0-byte `gates`, `None`/`""` `gates_sha256`, duplicate `gates PASS`, and `"python"` mismatch cases.

## First step

1. **Publish Council Pass #1** (`codex/jupiter-cl4-council-pass-1` + exact commit SHA) and run `P11` second-reader refutation against every Pass #1 High/Medium finding.
2. **Cut a single surgical revision of `cl4-gates-seal.patch`** (in the builder/pre-flight branch, NOT by Referee #2) that resolves `F1–F5` cleanly:
   - Fix `cl4-gates-seal.patch:13-14` (`patched run.py:777-778`) so `next_step` never instructs restoring `results_ledger.jsonl` (and add `no_copy` to `:782, 788`).
   - Add a `read_verified_json` helper (`os.lstat` + `stat.S_ISREG` + `O_NOFOLLOW` where supported, single read -> SHA-256 -> `json.loads`) used for `controls` and `gates` in `phase_controls` (`:619-622, 703`) and `phase_ladder` (`:754-789`), verifying `gates` payload (`all_pass is True`, `b`, `seed`, `code_sha256`, `data_sha256`), pinning `gates_sha` across `phase_controls`, reusing `write_json` return SHAs (`:713, 1126`), and re-checking `gates_sha` pre-`cliffs` (`:1144`).
   - Guard `sha256_file` (`run.py:120-125`) against symlinks/non-regular files (`S_ISREG`, `O_NOFOLLOW`).
   - Define and enforce post-`HALTED` ledger invalidation in `last_ledger` / `gates_sealed` (`run.py:226-229, 252-256`) and add the `unreadable` count hint (`:762-766`) to the gates seal halt.
   - Add unit tests covering `F1–F5` plus 0-byte `gates`, `None`/`""` `gates_sha256`, duplicate ledger rows, `"python": "3.11.2"` vs `"3.12.10"`, and non-vacuous `test_peak_memory_is_measured` handling.

## Forbidden until verified

- **Do NOT edit `claude/chaos-horizon`, Claude's PR, or `arena/7d2ade3a-fidelity`** from a Referee session (`P10`).
- **Do NOT run the live control sweep (`k = 8, 12, 16, 20`) or the `b = 24` ladder** on Windows/RTX 3080 until `F1–F5` are patched, re-tested, and cleared by **two consecutive clean independent council passes (Set A + Set B, `0 High`, `0 Medium`)**.
- **Do NOT start writing Janus / Venus->Saturn->Earth memory-engine code** (Sol Blueprint Sec 6.1 gates #1–#4, Creative Intuition Entry 002 Coherence-Before-Bandwidth Gate).
- **Do NOT claim `ΔBugs == 0 && ΔL_meta <= 0` convergence** while Pass #1 is absent (`P14`) or while any confirmed Medium finding (`F1–F5`) remains open.

## The check that settles it

1. Pass #1 commit SHA is published and every Pass #1 High/Medium finding is classified `CONFIRMED` or `REFUTED` with verbatim `file:line` quotes (`P11`).
2. Revised `cl4-gates-seal.patch` applies cleanly to `9411d34`, passes the expanded `python -I -B -m unittest discover -s experiments/chaos-horizon/harness -v` suite on both Linux (with explicit skip/POSIX `getrusage` for `peak_mb`) and target Windows `Python 3.12.10` (`Check 12` executed, 0 vacuous passes).
3. Two consecutive independent council rounds (fresh Lens Set A + fresh Lens Set B) confirm **`0` High and `0` Medium** defects (`ΔBugs == 0 && ΔL_meta <= 0`), and `node tools/council.mjs check <round-dir>` exits `0` (`HEALTHY (closed)`) on both rounds.
