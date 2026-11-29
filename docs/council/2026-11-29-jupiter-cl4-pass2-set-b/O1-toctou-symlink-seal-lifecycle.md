# O1 — TOCTOU, Symlink/Path-Swap & Seal-Lifecycle Adversarial Attack (Role-Mirror)

**Timestamp:** `2026-11-29 12:12 UTC` / `2026-11-29 14:12 SAST (UTC+2)`
**Thesis to defend:** `cl4-gates-seal.patch` seals only a single point-in-time hash read of `gates_{T}.json` while leaving TOCTOU windows across `phase_controls`/`phase_ladder`, symlink/FIFO traps in `sha256_file`, and an unparsed `gates` payload gap.

## Thesis

Acting strictly as a hostile role-mirror reader of `experiments/chaos-horizon/harness/run.py` (`9411d34`) + `cl4-gates-seal.patch` (`a1482bb`), I confirm that the patch closes single-file offline edits to `gates_{T}.json` before ladder entry, but leaves four structural seams open: (1) a 10-minute TOCTOU window in `phase_controls` (`run.py:622->703`) plus a 3-open read-vs-hash split on `controls` and entry-only `gates` checks in `phase_ladder` (`patched run.py:754,761,773,815` vs `1115,1144`); (2) unparsed `gates_{T}.json` payload in `phase_ladder` (proven by `patched test_harness.py:825-835`); (3) `sha256_file` (`run.py:120-125`) opening symlinks/FIFOs without `S_ISREG`/`O_NOFOLLOW`; and (4) discarded `write_json` digests (`run.py:713->721, 1126->1129`). Concession: single-file tamper of `gates`, `controls`, or `--phase all` skip behavior (`run.py:1298-1305`) all fail closed; `frozen` (`patched run.py:814-817`) binds `gates_sha256` transitively via `controls_sha256`.

## Findings

| ID | Severity | `file:line` | Verbatim Evidence & Attack Vector | Concrete Check / Fix |
| :--- | :--- | :--- | :--- | :--- |
| O1-1 | **Medium** | `run.py:622,703,713,721,754,761,796` (patched `754,761,815,1115,1144`) | **TOCTOU chain:** (a) `phase_controls:622` verifies `gates_sealed`, runs ~10 min of controls, then `:703` writes `"gates_sha256": sha256_file(path(f"gates_{T}.json"))` without pinning the verified hash—a mid-controls edit poisons `controls_{T}.json` with an unsealed hash (wasting ~10 min before patched ladder halts). (b) `phase_ladder:754` parses `controls = require_json(...)`, then `:761` (`controls_sealed`) and `:815` (`frozen`) re-open & re-hash from disk (read-vs-hash split). (c) `gates_sha` is checked only at ladder entry (`:771-789`), never per rung or pre-`cliffs` (unlike `code_unchanged` at `:1115,1144`), and `:713->721`, `:1126->1129` discard `write_json`'s returned SHA and re-hash disk. | Add a `read_verified_json(name)` helper that reads raw bytes once, hashes those exact bytes, and calls `json.loads` on them; pin `gates_sha` at `phase_controls:622` and re-check `gates_sha`/`controls_sha` pre-`cliffs`; reuse `write_json` return SHAs at `:713` and `:1126`. |
| O1-2 | **Medium** | `cl4-gates-seal.patch:7-25` (patched `run.py:771-789`); patched `test_harness.py:825-835` | **Unparsed `gates` payload:** Patch hashes `gates_{T}.json` (`sha256_file`) without `require_json` or field checks. In patched `test_harness.py:825-834`, `gates` has `all_pass` popped, is sealed, and `controls["gates_sha256"]` is pointed to it: `--phase controls` halts (`"gates did not pass"`), while `--phase ladder` passes all 3 new gate checks (`:771-789`) and only halts later on `versions` (`:790`). | Parse `gates` bytes in `phase_ladder` and enforce `gates.get("all_pass") is True`, `b`, `seed`, `code_sha256 == CURRENT["code"]`, and `data_sha256 == controls.get("data_sha256")`, matching `phase_controls:619-635`. |
| O1-3 | **Medium** | `run.py:120-125`; `cl4-gates-seal.patch:9` (patched `run.py:773`) | **Symlink & FIFO DoS / escape:** `sha256_file` executes `with open(p, "rb") as fh: for block in iter(lambda: fh.read(1 << 20), b""):` with no `os.lstat` / `stat.S_ISREG` / `O_NOFOLLOW`. Replacing `gates_{T}.json` with a symlink to a FIFO or `/dev/zero` blocks/spins forever (never raises `OSError`, never writes a halt row); a symlink to an external/archived file passes without path confinement. | Reject symlinks and non-regular files in `sha256_file` (and `read_json`): verify `os.lstat(p)` has `stat.S_ISREG(st.st_mode)` and open with `O_NOFOLLOW` where available, raising `OSError` so callers halt cleanly. |
| O1-4 | **Info (Conceded Safe)** | `run.py:1298-1305`; patched `run.py:814-817` | Under `--phase all`, a resealed `gates` mismatched with sealed `controls` skips `prepare`/`controls` (`_passed` does not compare `controls["gates_sha256"]`) but halts fail-closed inside `phase_ladder:784`. `frozen` (`:814-817`) transitively commits `gates_sha256` via `controls_sha256`. | No fix required for bypass; optionally check `controls.get("gates_sha256") == gates_sha` in `main:1301` so `--phase all` refreshes controls instead of halting late. |

## Not Checked

- Live FIFO/symlink runtime execution in `test_harness.py` (`UNEXECUTED` — missing `numpy`/`torch`/`mpmath`).
- Windows NTFS reparse-point / junction behavior on the Sol machine (`UNEXECUTED`).

## SQ distortion log

`P1` (exact quotes from `run.py:120-125,622,703,754-817`), `P11` (explicit concessions on fail-closed `--phase all` and transitive `frozen` binding), `Check 3`/`Check 5` (seams and boundary attacks grounded strictly in observed code).
