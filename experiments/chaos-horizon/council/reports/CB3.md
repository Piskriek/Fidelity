<!-- Recovered verbatim from the session record (hand-back message at transcript line 2215, 2026-11-28T08:20:43.385Z UTC). Reader launched at line 2180 as "Code council CB3: operator mirror read". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CB3 operator review written to C:\Fidelity\experiments\chaos-horizon\council\CB3-operator.md. Read only BRIEF.md and run.py; nothing run, no git, no network. Helper modules, vendor\ and gate0\ were not checked.

Top findings (High):
1. run.py:245-246: the stale-file glob is a prefix match. `gates_b24_s2*` matches `gates_b24_s20261128.json`, so a new seed "2" (or any prefix of the default seed) deletes the default run's gates, controls, metrics, cliffs, ladder state and checkpoints.
2. run.py:245-250, 400, 600: `--phase all`, the natural start and resume command, runs prepare first, which deletes ladder_state, metrics and cliffs. A paused run restarts from zero, and the "already finished" guard at run.py:400 is unreachable. The deletion is logged only to commands.log.
3. BRIEF.md:218-220 vs run.py:600: nothing enforces the council gate before the ladder; `--phase all` runs the ladder straight after the gates.

Answers to the operator questions:
- --max-minutes pauses only between rungs (run.py:567). The first check comes after the C1 seed selection (12 fits) and rung 0 (12 C2 fits), so the first pause can overrun by about 10 minutes; later rungs are about 4-5 minutes each (BRIEF.md:185, 215).
- A second copy is refused with exit 3 before any run record is written (run.py:139-141, 598).
- After a power cut the lock remains; the next start clears it if the pid is dead (run.py:139-143). A reused pid can refuse with no hint to delete it. The CSV is not fsynced before the state file (run.py:442, 563), so resume can silently skip lost rows.
- Held-out: CSV split is always "test" (run.py:444); selection and controls use validation (run.py:454, 502-508, 322-325); gate 2 reads test labels only (run.py:270-273). The cliffs file tags everything "measured-heldout", including the Bayes cliff (run.py:582).

Other items: no manual pause or stop command (Ctrl-C records "crashed"; Stop-Process leaves the lock and status "running"); edge_share becomes noise past about b+5 (run.py:442); stale cliffs/next_k fields survive a restart (run.py:90-99); progress goes to stdout only; run.py:9 says run.json, not run_b24_s<seed>.json; BRIEF.md:67, 73, 75, 158 name folders run.py never creates.

Full table of 16 rows with severities and file:line citations is in the report file.
