# Sol Phase 7 — Living Workshop: live 2-cycle dogfooding proof

> Generated programmatically by `benchmarks/workshop_dogfood_proof.py` from `E:\ClaudeTemp\sol-phase7-workshop\results.json`. No number is typed by hand.

## Provenance

| Item | Value |
| :--- | :--- |
| `commit_sha` | `0e2d33b71ad93919f242564d98263634e358f536` |
| `git_dirty` | `False` |
| `mode` | `live` |
| `argv` | `python -X utf8 benchmarks/workshop_dogfood_proof.py --live --out E:\ClaudeTemp\sol-phase7-workshop` |
| `python_version` | `3.12.10` |
| `claude_version` | `2.1.330 (Claude Code)` |
| `claude_logged_in` | `True` |
| `claude_auth_method` | `claude.ai` |
| `worker_model` | `sonnet` |
| `distiller_model` | `sonnet` |
| `voice_b` | `opus (hardened, effort medium)` |
| `voice_c` | `qwen3.5:9b (blind advisory)` |
| `ollama_digest` | `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90` |
| `out_dir` | `E:\ClaudeTemp\sol-phase7-workshop` |
| `started_utc` | `2026-11-30T12:46:42Z` |
| `finished_utc` | `2026-11-30T12:47:35Z` |
| `finished_sast` | `2026-11-30 14:47:35 SAST (UTC+2)` |
| status | complete |

## Claim strength (Check 15)

| Part | Claim strength | What it does NOT show |
| :--- | :--- | :--- |
| Workshop mechanics (gate, cold archive, re-veil, Ma, Present-State Lock) | **Deterministic checks on one live run** (each property is asserted by code over the run's own files) | That the properties hold for other tasks, longer horizons or adversarial session logs beyond the unit tests |
| Cycle-2 benefit of the cycle-1 rule | **Single live draw (n = 1), not a controlled comparison** | Any causal or statistical claim: no cycle-2 run without the rule was made |
| Human approval | **Mechanism only**: `--human-confirm` was passed by the harness on the owner's standing instruction | A human judgement of the card's content |

## Headline metrics (machine-read by `docs/paper/reproduce_tables.py`)

| key | value |
| :--- | ---: |
| `live_calls_total` | 6 |
| `live_calls_ceiling` | 15 |
| `c1_attempts` | 1 |
| `c1_prompt_tokens` | 575 |
| `c1_free_headroom_ratio` | 0.6547 |
| `c1_first_attempt_checks` | 10/10 |
| `c1_final_passed` | True |
| `c1_cold_archived_transcripts` | 1 |
| `c1_probe_transcript_used` | True |
| `c1_promoted_rules` | 3 |
| `c1_voice_b_approve` | True |
| `c1_voice_c_status` | clear |
| `c1_meta_action` | meta.w01:built |
| `c1_proposal_status` | pending_human_approval |
| `gate_boot_with_pending_exit` | 6 |
| `gate_approve_without_confirm_exit` | 6 |
| `gate_card_unchanged` | True |
| `init_without_confirm_exit` | 6 |
| `c2_route_method` | consolidate_single |
| `c2_mounted_rules` | 3 |
| `c2_all_cycle1_rules_mounted` | True |
| `c2_meta_checksum_match` | True |
| `c2_prompt_tokens` | 670 |
| `c2_window_tokens` | 48000 |
| `c2_max_output_tokens` | 16000 |
| `c2_free_headroom_ratio` | 0.6527 |
| `c2_shared_48char_windows` | 0 |
| `c2_transcript_lines_in_packet` | 0 |
| `c2_longest_common_substring_chars` | 12 |
| `c1_transcript_bytes` | 937 |
| `c2_first_attempt_checks` | 7/7 |
| `c2_attempts` | 1 |
| `qwen_prompt_tokens` | 670 |
| `qwen_window_tokens` | 8192 |
| `qwen_max_output_tokens` | 1024 |
| `qwen_free_headroom_ratio` | 0.7932 |
| `qwen_check` | 5/7 |
| `final_mana_tier` | 0 |
| `final_mana_state` | SANDBOX_ONLY |
| `final_status_healthy` | True |

## Cycle 1 — boot, work, debrief

- Boot `6202c3f0d9cc20b3…`: route `new` (fresh workspace, no skill memory yet), 575 prompt tokens of a 48000-token window, free headroom 0.6547; cold-separation audit {'cold_transcripts_scanned': 0, 'diagnostic_markers': 0, 'shared_windows': 0, 'window_chars': 48}.
- Attempts (executed checks, separate `python -I` process): #1 PASS 10/10.
- Cold archive: 1 transcript(s) -> `49879834628060ec…` (1068 bytes, failure_transcripts[0]).
- No worker attempt failed, so the archived transcript is the harness's naive-solution probe (labelled as such inside the blob), not a worker failure.
- Candidate group 0: **promoted**
  - Serialise with object keys sorted lexicographically at every nesting level, so equal mappings yield identical bytes regardless of insertion order.
  - Use compact separators with no whitespace, and emit non-ASCII text as raw UTF-8 bytes rather than \u escapes.
  - Refuse with ValueError any non-finite float, non-string mapping key, or value type outside dict, list, str, int, float, bool and None, instead of coercing it.
  - voice_b: executed True, approve True, risk `none`; rationale: I approve. The three rules are general and can each be tested: sort keys at every level, use compact separators with raw UTF-8, and raise ValueError for non-finite floats, non-string keys or unsupported types. None of them quotes a case value, id or input->output mapping, and there are no failing cases they could have leaked from. None depends on a particular value, so they aren't narrow patches. 
  - voice_c: executed True, approve True, risk `none`; rationale: The candidate rules precisely define the four canonicalization aspects mentioned in the task specification (key order, separators, encoding, and type refusal) without contradiction or over-specificity. The phrasing is unambiguous and consistent with standard JSON canonicalization practices.
- Meta-Cartridges: `meta.w01` built (core `a5ad174d180e2793…`)
- Mana: SANDBOX_ONLY (SANDBOX_ONLY) -> SANDBOX_ONLY (SANDBOX_ONLY).

**Anti-Meta-Ego gate (measured on the CLI):**

- Debrief staged proposal `bea0c4e56564f43adb5487d5` with status `pending_human_approval`.
- `boot --proposal-id <pending>` exit 6: `REFUSED (OrientationGateError): boot refused: orientation proposal bea0c4e56564f43adb5487d5 is pending_human_approval; only a human-approved proposal (approve --human-confirm) may be booted`
- `orientation approve` without `--human-confirm` exit 6: `REFUSED (OrientationGateError): approving an orientation change needs an explicit --human-confirm`
- `orientation init` a second time without `--human-confirm` exit 6.
- Live card before `84e19cdbc9b27fa6…`, after `84e19cdbc9b27fa6…`: unchanged = True.

## Cycle 2 — clean re-veil

- Boot `849c27e958fd4849…`: route `consolidate_single` -> `skill.k01.main`, 3 mounted rule(s); all cycle-1 rules mounted: True.
- Meta-Cartridge checksum written by debrief 1 {'meta.w01': 'a5ad174d180e2793dfb849991d56b41bb51eab61bab74d3dd4e1e3904f3606f4'} vs selected at boot 2 {'meta.w01': 'a5ad174d180e2793dfb849991d56b41bb51eab61bab74d3dd4e1e3904f3606f4'}: match = True (boot re-verified it under the Present-State Lock).
- Ma: 670 prompt tokens + 16000 reserved of 48000; free headroom 0.6527 (>= 0.30 required).
- Leak audit of the cycle-2 packet (prompt + JSON) against the 1 cycle-1 raw transcript(s) (937 bytes): shared 48-char windows 0; transcript lines of >= 16 chars found 0; longest common substring 12 chars (ordinary shared words, below the 48-char window); `Traceback` in packet False; `FAIL ` in packet False.
- **What this audit can and cannot show.** In this run the archived transcript was the harness probe; it reached no distiller, no reviewer and no candidate rule (the distiller saw only the task and the passing code). The zero-overlap result therefore shows that boot does not copy cold-archive content into a packet; it does not test isolation of a transcript that did reach the distiller or a candidate rule, which is covered by the unit tests only.
- Attempts: #1 PASS 7/7.

## Portability check (same task, `--target qwen`, local `qwen3.5:9b`)

- Packet 670 prompt tokens of an 8192-token window, free headroom 0.7932; one answer, checks 5/7 (passed False). One draw; not a model comparison.

## Calls

- Counted live calls: 6 of the 15 ceiling; by role {'chorus_voice_b': 1, 'chorus_voice_c': 1, 'distiller': 1, 'worker': 2, 'worker_qwen_portability': 1} (Voice B adapter retries inside the CLI debrief are not visible to this counter; see below).

## Final `status`

```json
{
 "boots": 3,
 "cartridges": {
  "meta_cartridges": 1,
  "meta_skill_children": 1,
  "skill_cartridges": 1,
  "skills_with_rules": 1
 },
 "cold_archive": {
  "blobs": 2,
  "workshop_failure_transcripts": 1
 },
 "debriefs": 2,
 "healthy": true,
 "integrity": {
  "core_checksums": {
   "meta.w01": "a5ad174d180e2793dfb849991d56b41bb51eab61bab74d3dd4e1e3904f3606f4"
  },
  "meta_hierarchy_verified": true
 },
 "ledger": {
  "head_seq": 24,
  "verified": true
 },
 "mana": {
  "earned_tier": 0,
  "head_seq": 24,
  "name": "SANDBOX_ONLY",
  "rationale": "earned SANDBOX_ONLY (streak 2, 2 qualifying passes over 1 families, 0 verified generalizations, Jubilee None)",
  "slowdown": false,
  "state": "SANDBOX_ONLY",
  "streak": 2,
  "tier": 0
 },
 "orientation": {
  "core_checksum": "84e19cdbc9b27fa69659dd189e3f50f367c3262e54f4208146a805a4ea9b5afe",
  "file_sha256": "b5b8f1075ef207601f4aa331ad0eaca650f5719100cfa4bab6f31311edcba77d",
  "focus": "Sol core hashing and canonical serialisation invariants (Neptune ledger, Saturn checksums)",
  "verified": true
 },
 "proposals": {
  "approved": 0,
  "pending_human_approval": 1,
  "stale": 0
 },
 "workspace": "E:\\ClaudeTemp\\sol-phase7-workshop\\workspace"
}
```

## Not checked / stated limitations

- One live run of two cycles: no variance, no significance, no control run without the cycle-1 rule.
- The cue lexicon (`sol.workshop.WORKSHOP_CUE_LEXICON`) is hand-written by the same author as the tasks.
- The 48-character window check cannot see a leaked fragment shorter than 48 characters. Boot packets are also marker-checked and promoted rules pass the Mars literal check, which covers short literals there; debrief outputs get the window check only. The longest common substring is reported above.
- Debrief trusts the session log's record of which attempt passed; here that record was produced by executing the checks in a separate process, but the CLI does not re-run them.
- Token counts are `ceil(bytes / 3)` estimates, not a tokenizer.
- Voice B / Voice C calls made inside the CLI debrief are counted from the debrief record (one per executed voice); an adapter-level Voice B structured-output retry there would not be visible to the harness counter, so three calls per candidate were reserved under the ceiling before the debrief ran.
- The brief's cycle 1 asks the debrief to refresh the parent Meta-Cartridge; this run built it (meta.w01:built) because the fresh workspace had no parent yet; the refresh path is covered by the unit tests only.
- `--human-confirm` is an unauthenticated flag: it keeps every automated path (debrief, propose) from changing the card, not an actor with shell access to the workspace.
- No multi-week or multi-user longitudinal use was run.


## Referee lock record (sq-distortion-check v9.6, Tier-3 two-pass alternating convergence; hand-appended after the PASS, not produced by `--evidence-only`)

Every Referee was a fresh, zero-history, read-only `claude -p --model opus --effort high` subprocess (tools `Read,Grep,Glob`
only, never `--bare`, CLI `2.1.330`, `claude auth status` `loggedIn: true`), cwd `E:\fidelity-sol-phase7`. Findings were
verified at `file:line` before the single fix pass (P11). Prompts, patches and raw verdicts: `E:\ClaudeTemp\p7-referee`.

| Step | Run | Result |
| :--- | :--- | :--- |
| Code commit before the live run | `0e2d33b` (clean tree, `git_dirty: False`) | live run 2026-11-30T12:46:42Z-12:47:35Z (14:46:42-14:47:35 SAST, UTC+2) |
| Evidence + preprint commits | `f801d5a`, `275d733` (release-readiness) | `reproduce_tables.py --verify` exit 0 |
| Check 12 before review | 481 tests, OK (skipped=2), 411.660 s, exit 0, at `275d733` | 0 warnings, 0 CR bytes |
| Pass 1 - Lens Set A (claim strength; numeric parity; workshop data flow; Phase 1-6 boundary) | HEAD `275d733`; finished 2026-11-30T13:02:56Z / 2026-11-30 15:02:56 SAST (UTC+2); `claude-opus-5-5`, 30 turns, 357.1 s | **FAIL**, 0 High / 5 Medium / 9 Low |
| Pass 2 - Lens Set B (verbatim requirements; skill compliance; role-mirror; LaTeX/citations and edge cases) | HEAD `275d733`; finished 2026-11-30T13:11:18Z / 2026-11-30 15:11:18 SAST (UTC+2); `claude-opus-5-5`, 53 turns, 481.4 s | **FAIL**, 0 High / 5 Medium / 6 Low |
| Fix pass (one cycle) | `6388925` (+ `0e9803a`, release-readiness regenerated by the committed generator) | 10 Medium + 15 Low addressed |
| Check 12 after the fix | 487 tests, OK (skipped=2), 407.050 s, exit 0, at `0e9803a` | 449 prior + 38 Phase 7 tests; 0 warnings, 0 CR bytes |
| `reproduce_tables.py --verify` after the fix | 51 registered claims, 93/93 arithmetic checks | exit 0 |
| Convergence re-check (diff-only, `275d733..0e9803a`) | HEAD `0e9803a`; finished 2026-11-30T13:31:17Z / 2026-11-30 15:31:17 SAST (UTC+2); `claude-opus-5-5`, 48 turns, 352.2 s | **PASS**, 0 High / 0 Medium / 9 Low |

Convergence: no open High or Medium finding (ΔBugs = 0 at High/Medium; ΔL_meta: 10 Medium -> 0). The fix pass changed
`sol/workshop.py` code paths that did not fire in the live run (debrief validation order, refusal redaction, archive-wide
window check, failure record, approval cross-check, card diff, drive refusal, size cap) and re-rendered this document's
disclosure text from the unchanged `results.json`; every recorded live number is unchanged (confirmed by the re-check).

**PDF build (P14):** probe at 2026-11-30T13:31:42Z (15:31:42 SAST): `Get-Command pdflatex, xelatex, lualatex, tectonic` ->
not found for all four; `where.exe pdflatex` -> "INFO: Could not find files for the given pattern(s)." The PDF compilation
is UNEXECUTED.

**Open Low findings (accepted, not fixed; one fix cycle only):**

- **R-L1** (`docs/paper/sol_fractal_continual_learning.md:7`, `docs/paper/reproduce_tables.py:28`): the abstract ("binds each headline number") and the docstring ("every headline number is registered") go further than the code; some setup numbers (60 skills, 6 metas, 4096/256), Phase 4 Sol F/S, "16 training routes", the 30/32 and 15/32 replay rates and the cycle-2 checksum match are not registered claims (they are membership-checked only); Appendix A's first sentence still says "reproduced".
- **R-L2** (`docs/paper/sol_fractal_continual_learning.md:162`): the paper states that no LaTeX engine is installed without citing a recorded probe; the probe output is recorded in this lock record above.
- **R-L3** (`docs/paper/sol_fractal_continual_learning.md:35`): the paper says the Present-State Lock covers "every back-quoted path"; only back-quoted paths with the extensions in `_REF_IN_TEXT_RE` are checked.
- **R-L4** (`sol/workshop.py` debrief): a failure after promotion (e.g. a Voice B rationale quoting 48+ characters of a failure record, caught by the final report audit) still leaves promoted rules and no debrief record; a `.failed.json` is written and the workspace stays bootable.
- **R-L5** (`sol/workshop.py` `card_diff`): a proposal that only reorders lines shows "(no change)" although its checksum differs; `approve` reports its diff after applying.
- **R-L6** (`sol/workshop.py` `status`): a `.failed.json` is counted as a debrief; the refusal message abbreviates the file name.
- **R-L7** (`sol/workshop.py` `MAX_TRANSCRIPT_CHARS`): the cap counts characters, not encoded bytes, so via the Python API a cold blob could still exceed the 4 MiB read cap (the CLI's 4 MiB log cap roughly bounds it).
- **R-L8** (`sol/workshop.py` debrief window checks): failure records are window-checked in their JSON-escaped form, so a verbatim copy spanning a quote, backslash or newline can be missed.
- **R-L9** (this document's provenance): the text was re-rendered at the fix commit from the unchanged `results.json`, and the provenance table names only the live-run commit; this lock record states it.

**Not checked (P14), union of the three Referees' disclosures:**

- 0 CR bytes in the committed files and 0 warnings beyond what the unittest log shows (log: Ran 481 tests, OK (skipped=2), exit=0 at 275d733)
- Behaviour of the new debrief, approval and drive checks at runtime (failure-record writing under real I/O errors, Windows drive-relative paths); I checked them only by reading the code and the test logic
- Compiling the .tex with any LaTeX engine; I found no compile errors by reading, but overfull boxes and layout are unverified
- Earlier-phase raw results files (E:\ClaudeTemp\sol-phase4*/5*/6*): numbers were checked only against the committed evidence docs, as the brief requires.
- Hand-recomputing every new Phase 4B and Phase 5 mean ± SD check. I spot-checked 4B sol A_heldout (0.938/0.688 -> 0.813 vs 0.812), 4B global F SD (0.41295 vs 0.412) and 4B fragmentation (8/9 -> 8.5 ± 0.707)
- Internals of sol.meta_cartridge.check_cold_separation (the marker regex), sol.router.HierarchicalMetaRouter.snapshot/route, sol.council.check_invariant_leakage and advisory_context_from (blindness of Voice C) beyond their call sites.
- Neptune ledger hash-chain verification and per-row contents of E:\ClaudeTemp\sol-phase7-workshop\workspace\neptune\ledger.jsonl; cartridge, meta and index checksums on disk were not recomputed.
- PDF compilation (pdflatex is disclosed as not installed; UNEXECUTED).
- Phase 1-6 behavioural backward compatibility beyond confirming that all 12 changed files are new (`new file mode` in diff.patch)
- Running `docs/paper/reproduce_tables.py --verify` and `docs/paper/md_to_tex.py --check` (no code execution; I only read the code and the committed outputs)
- Running `reproduce_tables.py --verify`, `md_to_tex.py --check` or the unit suite: the byte equality of the .tex with md_to_tex.convert(md), and of generated_tables.json/.tex with a fresh regeneration, was not executed (read-only). generated_tables.md matches the paper's block by inspection.
- Running benchmarks/release_readiness.py, or confirming its recorded state hashes and merged tree oid against the real repository
- Running the test suite, `reproduce_tables.py --verify` or `md_to_tex.py`: I relied on suite_fix.txt (487 tests OK, skipped=2, exit=0, head=0e9803a), which includes the faithful-paper verify test and the new mutation tests
- That byte-for-byte regeneration of generated_tables.* and the .tex from the edited .md is deterministic; inferred from the passing verify test
- That the 449 prior tests are exactly the pre-Phase-7 set (I only checked counts: 481 total, 32 Phase 7 tests)
- The Windows runtime behaviour in B-L1, which I reasoned from Python 3.12 ntpath semantics without executing it
- The content of the cited external papers (Chen et al. arXiv:2610.25858 authors and findings, the BIRD/BFCL/ScienceWorld description, GEM's metric definitions); B-M2 relies on general knowledge of GEM
- The contents of external references (Chen et al. arXiv:2610.25858, BFCL PMLR pages, etc.) and whether the paper's summary of Chen et al.'s findings is accurate.
- Whether ClaudeReferee / ClaudeCliAdapter made hidden retries during the live debrief (true live call count)
- Whether Voice B or Voice C would actually quote failure text in practice (R-L4 trigger likelihood)
- Whether results.json changed between the live run and now (no git or mtime access). I checked only that the doc hunks change disclosure text and that the doc values match results.json
- Whether the committed phase7-workshop-evidence.md is byte-identical to `render_doc(results.json)`
- Whether the raw boot_prompt.md/boot_packet.json files for cycle2 and cycle2_qwen match results.json leak-audit values (not re-computed by hand).
- docs/sol/release-readiness.md and the merge-tree claims (Lens Set B / outside Lens A scope).
- git facts in release-readiness.md (origin/main 4c5730e, 43 commits ahead, 78 files, merged tree oid, merge-tree exit 0) and the claim that main was untouched
- tests/test_phase7_workshop_paper.py content: the mutation test for --verify and the mock 2-cycle test were not read in detail. The suite log shows 32 Phase 7 tests, 481 total, OK (skipped=2), exit 0.

Locked: 2026-11-30T13:32:15Z UTC / 2026-11-30 15:32:15 SAST (UTC+2).
