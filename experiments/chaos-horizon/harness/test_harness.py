"""Unit tests for the chaos-horizon harness.
Run: C:\\MarbleGp\\tools\\python312\\python.exe -I -B <this folder>\\test_harness.py -v
(-I keeps the current folder off sys.path, so `-m unittest test_harness` cannot find it; the file adds its own folder.)"""
import math
import os
import random
import sys
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import mpmath
import numpy as np

import chaos_bayes as cb
import chaos_data as cd
import chaos_stats as cs


class Labels(unittest.TestCase):
    def test_vectorised_matches_integer_rule(self):
        rng = random.Random(1)
        ns = [cd.draw_n(rng) for _ in range(300)]
        top = cd.top64(ns)
        for k in range(0, cd.MAX_LABEL_K + 1):
            self.assertEqual(cd.labels(top, k).tolist(), [cd.label_exact(n, k) for n in ns], f"k={k}")

    def test_rule_matches_direct_iteration(self):
        rng = random.Random(2)
        with mpmath.workprec(400):
            for _ in range(60):
                n = cd.draw_n(rng)
                x = mpmath.sin(mpmath.pi * mpmath.mpf(n) / mpmath.mpf(2) ** 300) ** 2
                for k in range(45):
                    self.assertEqual(cd.labels(cd.top64([n]), k)[0], 1 if x > 0.5 else 0, f"k={k}")
                    x = 4 * x * (1 - x)

    def test_k_out_of_range_raises(self):
        with self.assertRaises(ValueError):
            cd.labels(cd.top64([1]), cd.MAX_LABEL_K + 1)

    def test_top_label_k62(self):
        rng = random.Random(12)
        ns = [cd.draw_n(rng) for _ in range(200)]
        self.assertEqual(cd.labels(cd.top64(ns), 62).tolist(), [cd.label_exact(n, 62) for n in ns])

    def test_n_range_gives_phi_below_half(self):
        rng = random.Random(3)
        tops = cd.top64([cd.draw_n(rng) for _ in range(5000)])
        self.assertTrue(np.all(tops < np.uint64(1 << 63)))          # bit 1 of phi is 0
        frac_quarter = float(np.mean(tops >= np.uint64(1 << 62)))    # phi >= 1/4
        self.assertAlmostEqual(frac_quarter, 0.5, delta=0.03)       # uniform on [0, 1/2), not [1/4, 1/2)


class Rounding(unittest.TestCase):
    def test_fast_path_matches_mpmath(self):
        rng = random.Random(4)
        for b in (16, 24, 32):
            ns = [cd.draw_n(rng) for _ in range(400)]
            fast, _ = cd.x_hat_cells(ns, b)
            self.assertEqual(fast.tolist(), [cd.x_hat_mp(n, b) for n in ns], f"b={b}")

    def test_cells_in_range(self):
        rng = random.Random(5)
        m, _ = cd.x_hat_cells([cd.draw_n(rng) for _ in range(2000)] + [0], 24)
        self.assertTrue(m.min() >= 0 and m.max() <= 1 << 24)
        self.assertEqual(int(m[-1]), 0)


class Splits(unittest.TestCase):
    def test_split_deterministic_and_ratio(self):
        got = [cd.split_of(m, 7) for m in range(70000)]
        self.assertEqual(got[:50], [cd.split_of(m, 7) for m in range(50)])
        share = {s: got.count(s) / len(got) for s in cd.SPLITS}
        self.assertAlmostEqual(share["train"], 4 / 7, delta=0.01)
        self.assertAlmostEqual(share["val"], 1 / 7, delta=0.01)
        self.assertAlmostEqual(share["test"], 2 / 7, delta=0.01)

    def test_small_dataset_is_disjoint_and_meets_quotas(self):
        ds = cd.build_dataset(24, 11, {"train": 2000, "val": 500, "test": 1000}, batch=1024)
        self.assertEqual(sum(cd.cell_overlap(ds).values()), 0)
        self.assertEqual({s: ds.splits[s].m.size for s in cd.SPLITS}, {"train": 2000, "val": 500, "test": 1000})


class Stats(unittest.TestCase):
    def test_exact_small_cases(self):
        self.assertAlmostEqual(cs.binom_two_sided_p(0, 10), 2 / 1024, places=12)
        self.assertAlmostEqual(cs.binom_two_sided_p(10, 10), 2 / 1024, places=12)
        self.assertEqual(cs.binom_two_sided_p(5, 10), 1.0)
        self.assertAlmostEqual(cs.binom_two_sided_p(2, 10), 2 * (1 + 10 + 45) / 1024, places=12)

    def test_line_at_65536_matches_council_value(self):
        # B4: the two-sided p < 1e-4 line starts 499 above n/2 at n = 65,536
        self.assertLess(cs.binom_two_sided_p(32768 + 499, 65536), 1e-4)
        self.assertGreaterEqual(cs.binom_two_sided_p(32768 + 498, 65536), 1e-4)
        self.assertLess(cs.binom_two_sided_p(32768 - 499, 65536), 1e-4)
        # the brief's figures (council CK3 #9): 504 above half at the four-k line, 502 at the one-k line
        for above, line in ((504, 0.02 / 236), (502, 0.02 / 221)):
            self.assertLess(cs.binom_two_sided_p(32768 + above, 65536), line)
            self.assertGreaterEqual(cs.binom_two_sided_p(32768 + above - 1, 65536), line)

    def test_shape_checks_raise_input_error(self):                        # council CJ2 #6, #7, CK6 #2
        with self.assertRaises(cs.InputError):
            cs.auc(np.array([0.1, 0.9, 0.5]), np.array([1, 0]))
        with self.assertRaises(cs.InputError):
            cs.test_vs_chance(np.array([1, 0, 1]), np.array([1, 2]))
        with self.assertRaises(cs.InputError):
            cs.test_vs_chance(np.array([2, 0]), np.array([1, 2]))

    def test_cluster_equals_normal_for_singletons(self):
        rng = np.random.default_rng(6)
        c = rng.random(10000) < 0.52
        z, p = cs.cluster_z_p(c, np.arange(10000))
        self.assertAlmostEqual(z, (c.mean() - 0.5) / (0.5 / math.sqrt(10000)), places=9)

    def test_cluster_widens_for_shared_cells(self):
        c = np.repeat(np.array([1, 0] * 50, dtype=bool), 20)        # 100 cells of 20 identical outcomes
        _, p_cluster = cs.cluster_z_p(c, np.repeat(np.arange(100), 20))
        _, p_flat = cs.cluster_z_p(c, np.arange(c.size))
        self.assertEqual(p_cluster, p_flat)                         # mean exactly 0.5 -> both 1.0
        c2 = np.repeat(np.array([1] * 55 + [0] * 45, dtype=bool), 20)
        _, pc = cs.cluster_z_p(c2, np.repeat(np.arange(100), 20))
        _, pf = cs.cluster_z_p(c2, np.arange(c2.size))
        self.assertGreater(pc, pf)

    def test_se_half(self):
        self.assertAlmostEqual(cs.se_half(np.arange(400)), 0.5 / 20, places=12)
        self.assertAlmostEqual(cs.se_half(np.repeat(np.arange(100), 4)), 0.5 / 10, places=12)

    def test_auc_rejects_nan(self):
        with self.assertRaises(FloatingPointError):
            cs.auc(np.array([np.nan, 0.3, 0.9, 0.1]), np.array([1, 0, 1, 0]))

    def test_guards(self):
        with self.assertRaises(ValueError):
            cs.se_half(np.array([], dtype=np.int64))
        with self.assertRaises(ValueError):
            cs.cluster_z_p(np.ones(50, dtype=bool), np.zeros(50))          # one cluster
        with self.assertRaises(FloatingPointError):                                    # one class (CH2 #6)
            cs.auc(np.array([0.2, 0.7]), np.array([1, 1]))

    def test_auc_and_bacc(self):
        y = np.array([0, 0, 1, 1])
        self.assertEqual(cs.auc(np.array([0.1, 0.2, 0.8, 0.9]), y), 1.0)
        self.assertEqual(cs.auc(np.array([0.9, 0.8, 0.2, 0.1]), y), 0.0)
        self.assertEqual(cs.auc(np.array([0.5, 0.5, 0.5, 0.5]), y), 0.5)
        self.assertEqual(cs.balanced_accuracy(np.array([1, 1, 1, 1]), y), 0.5)


class Bayes(unittest.TestCase):
    def test_posterior_matches_fine_grid(self):
        b = 6
        for m in (0, 1, 17, 32, 63, 64):
            lo = math.asin(math.sqrt(max(0.0, (m - 0.5) / 2 ** b))) / math.pi
            hi = math.asin(math.sqrt(min(1.0, (m + 0.5) / 2 ** b))) / math.pi
            grid = np.linspace(lo, hi, 200001)[:-1] + (hi - lo) / 400002
            for k in (0, 3, 7, 12):
                fr = (grid * 2.0 ** k) % 1.0
                want = float(np.mean((fr > 0.25) & (fr < 0.75)))
                _, post = cb.bayes_predict(np.array([m]), b, k)
                self.assertAlmostEqual(float(post[0]), want, delta=2e-4, msg=f"m={m} k={k}")

    def test_posterior_at_high_k_matches_mpmath(self):
        # CA1 finding 11: float64 Bayes claimed valid to k = 44; check posteriors there against 200-bit arithmetic.
        b = 24
        rng = random.Random(9)
        cells = np.array([rng.randrange(1, 1 << b) for _ in range(40)], dtype=np.int64)
        for k in (30, 38, 44):
            _, post = cb.bayes_predict(cells, b, k)
            with mpmath.workprec(200):
                for m, p in zip(cells.tolist(), post.tolist()):
                    lo = mpmath.asin(mpmath.sqrt(mpmath.mpf(2 * m - 1) / 2 ** (b + 1))) / mpmath.pi
                    hi = mpmath.asin(mpmath.sqrt(mpmath.mpf(2 * m + 1) / 2 ** (b + 1))) / mpmath.pi

                    def g(t):
                        y = t * mpmath.mpf(2) ** k
                        w = mpmath.floor(y)
                        return (w / 2 + min(max(y - w - mpmath.mpf(1) / 4, 0), mpmath.mpf(1) / 2)) / mpmath.mpf(2) ** k
                    want = float((g(hi) - g(lo)) / (hi - lo))
                    self.assertAlmostEqual(p, want, delta=1e-6, msg=f"m={m} k={k}")

    def test_end_cells(self):
        b = 24
        for m, k in ((0, 0), (0, 5), (1 << b, 0), (1 << b, 5)):
            pred, post = cb.bayes_predict(np.array([m]), b, k)
            self.assertTrue(0.0 <= float(post[0]) <= 1.0, f"m={m} k={k}")
        # x_hat = 0 means phi near 0: frac(2^k phi) < 1/4, label 0; x_hat = 1 means phi near 1/2: for k >= 1
        # frac(2^k phi) is near 0 (just below 1), label 0; at k = 0, phi near 1/2 is in (1/4, 3/4), label 1
        self.assertEqual(int(cb.bayes_predict(np.array([0]), b, 3)[0][0]), 0)
        self.assertEqual(int(cb.bayes_predict(np.array([1 << b]), b, 0)[0][0]), 1)
        self.assertEqual(int(cb.bayes_predict(np.array([1 << b]), b, 3)[0][0]), 0)

    def test_accuracy_matches_exact_log(self):
        # gate0/bayes_exact.log: b = 16, k = 16 -> 0.722059 (exact sum). Sampled phi must agree within 4 SE.
        rng = random.Random(8)
        ns = [cd.draw_n(rng) for _ in range(60000)]
        m, _ = cd.x_hat_cells(ns, 16)
        pred, _ = cb.bayes_predict(m, 16, 16)
        acc = float((pred == cd.labels(cd.top64(ns), 16)).mean())
        self.assertAlmostEqual(acc, 0.722059, delta=4 * math.sqrt(0.25 / 60000))


class Models(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import chaos_models
        cls.cm = chaos_models

    def test_coin_is_fair_and_deterministic(self):
        keys = np.arange(200000)
        c = self.cm.coin(keys, 5)
        self.assertAlmostEqual(float(c.mean()), 0.5, delta=0.005)
        self.assertEqual(c.tolist()[:100], self.cm.coin(keys[:100], 5).tolist())

    def test_lookup_learns_threshold_and_coins_empty_bins(self):
        x = np.linspace(0, 1, 4096, endpoint=False)
        y = (x >= 0.5).astype(np.int8)          # threshold on a bin edge, so every bin is pure
        lk = self.cm.Lookup(8, 1).fit(x, y)
        self.assertEqual(float((lk.predict(x)[0] == y).mean()), 1.0)
        empty = self.cm.Lookup(20, 1).fit(np.array([0.1]), np.array([1], dtype=np.int8))
        pred, score = empty.predict(np.array([0.9, 0.1]))
        self.assertIn(int(pred[0]), (0, 1))
        self.assertEqual(float(score[0]), 0.5)
        self.assertEqual((int(pred[1]), float(score[1])), (1, 1.0))      # the one seen bin predicts its label

    def test_sparse_lookup_matches_dense_counts(self):
        rng = np.random.default_rng(10)
        x = np.round(rng.random(5000) * 2 ** 24) / 2 ** 24
        y = (rng.random(5000) < 0.3).astype(np.int8)
        for bits in (4, 12, 24):
            lk = self.cm.Lookup(bits, 2).fit(x, y)
            bins = np.minimum((x * (1 << bits)).astype(np.int64), (1 << bits) - 1)
            tot = np.bincount(bins, minlength=1 << bits)
            ones = np.bincount(bins, weights=y.astype(float), minlength=1 << bits)
            _, score = lk.predict(x)
            self.assertTrue(np.allclose(score, ones[bins] / tot[bins]), f"bits={bits}")

    def test_lookup_guards_and_seeded_init(self):
        import torch
        with self.assertRaises(RuntimeError):
            self.cm.Lookup(8, 1).predict(np.array([0.5]))
        empty = self.cm.Lookup(8, 1).fit(np.array([], dtype=np.float64), np.array([], dtype=np.int8))
        pred, score = empty.predict(np.array([0.3, 0.6]))
        self.assertEqual(score.tolist(), [0.5, 0.5])
        torch.rand(7)                                            # disturb the global generator
        a = self.cm.make_mlp(16, torch.float32, seed=5)
        torch.rand(3)
        b = self.cm.make_mlp(16, torch.float32, seed=5)
        self.assertTrue(all(torch.equal(p, q) for p, q in zip(a.parameters(), b.parameters())))

    def test_memoriser_seen_and_unseen(self):
        mem = self.cm.Memoriser(3).fit(np.array([5, 5, 5, 9]), np.array([1, 1, 0, 0], dtype=np.int8))
        pred, _ = mem.predict(np.array([5, 9, 1234567]))
        self.assertEqual(pred[:2].tolist(), [1, 0])
        self.assertEqual(int(pred[2]), int(self.cm.coin(np.array([1234567]), 3)[0]))

    def test_c1_apply_clips(self):
        import torch
        model = torch.nn.Sequential(torch.nn.Linear(1, 1)).double()
        with torch.no_grad():
            model[0].weight.fill_(0.0)
            model[0].bias.fill_(5.0)                      # always outputs 5 -> clipped to 1
        y = self.cm.c1_apply(model, np.array([0.2, 0.7]), 3)
        self.assertEqual(y.tolist(), [1.0, 1.0])
        self.assertEqual(self.cm.c1_apply(model, np.array([0.2]), 0).tolist(), [0.2])


class RunControl(unittest.TestCase):
    """Lock and file-matching behaviour of run.py, in a temporary results folder."""

    def setUp(self):
        import tempfile
        import run as R
        self.R = R
        self.tmp = tempfile.mkdtemp(prefix="chaos_runctl_")
        self.saved = R.RESULTS
        R.RESULTS = self.tmp

    def tearDown(self):
        import shutil
        self.R.RESULTS = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_os_lock_refuses_second_holder_and_frees_on_release(self):
        fd = self.R.acquire_lock(24, 1)
        with self.assertRaises(SystemExit) as cm:
            self.R.acquire_lock(24, 1)
        self.assertEqual(cm.exception.code, 3)
        self.R.release_lock(fd)
        fd2 = self.R.acquire_lock(24, 1)              # free again after release
        self.R.release_lock(fd2)

    def test_peak_memory_is_measured(self):
        mb = self.R.peak_mb()
        self.assertTrue(math.isfinite(mb), f"peak_mb returned {mb}")
        self.assertGreater(mb, 1.0, f"peak_mb returned {mb}")

    def test_json_serializers_reject_nan(self):
        with self.assertRaises(ValueError):
            self.R.json_bytes({"not_json": float("nan")})
        with self.assertRaises(ValueError):
            self.R.ledger_append("test", "test", "SYNTHETIC", value=float("nan"))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "results_ledger.jsonl")))

    def test_sha256_and_json_reader_reject_symlink_and_fifo(self):
        target = os.path.join(self.tmp, "target.json")
        with open(target, "wb") as fh:
            fh.write(b'{"ok": true}')
        symlink = os.path.join(self.tmp, "symlink.json")
        try:
            os.symlink(target, symlink)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation is not available on this platform")
        self.assertRaises(OSError, self.R.sha256_file, symlink)
        saved = dict(self.R.CURRENT)
        self.R.CURRENT.update(locked=False, phase="plan")
        try:
            with self.assertRaises(SystemExit) as cm:
                self.R.read_json("symlink.json")
            self.assertEqual(cm.exception.code, 2)
            if hasattr(os, "mkfifo"):
                fifo = os.path.join(self.tmp, "gate.fifo")
                os.mkfifo(fifo)
                self.assertRaises(OSError, self.R.sha256_file, fifo)
                with self.assertRaises(SystemExit) as cm:
                    self.R.read_json("gate.fifo")
                self.assertEqual(cm.exception.code, 2)
        finally:
            self.R.CURRENT.clear()
            self.R.CURRENT.update(saved)

    def test_metrics_rows_kept_halts_on_invalid_utf8_and_nul(self):
        path = os.path.join(self.tmp, "metrics.csv")
        saved = dict(self.R.CURRENT)
        self.R.CURRENT.update(locked=False, phase="ladder")
        try:
            for payload in (b"header\n\xff\n", b"header\nfield\x00value\n"):
                with open(path, "wb") as fh:
                    fh.write(payload)
                with self.assertRaises(SystemExit) as cm:
                    self.R.metrics_rows_kept(path, 1)
                self.assertEqual(cm.exception.code, 2)
        finally:
            self.R.CURRENT.clear()
            self.R.CURRENT.update(saved)

    def test_ledger_reader_oserror_exits_two_without_writing(self):
        from unittest.mock import patch
        ledger = os.path.join(self.tmp, "results_ledger.jsonl")
        with open(ledger, "wb") as fh:
            fh.write(b"{}\n")
        saved = dict(self.R.CURRENT)
        self.R.CURRENT.update(locked=False, phase="plan")
        real_open = self.R._open_regular_binary

        def fail_ledger(p, **kwargs):
            if p == ledger:
                raise PermissionError("synthetic ledger read failure")
            return real_open(p, **kwargs)

        try:
            with patch.object(self.R, "_open_regular_binary", side_effect=fail_ledger):
                with self.assertRaises(SystemExit) as cm:
                    self.R.ledger_rows(count_unreadable=True)
            self.assertEqual(cm.exception.code, 2)
            self.assertEqual(Path(ledger).read_bytes(), b"{}\n")
        finally:
            self.R.CURRENT.clear()
            self.R.CURRENT.update(saved)

    def test_gate_recovery_never_restores_ledger_and_includes_no_copy(self):
        seed = self._small_world()
        self._edit_json(f"gates_b24_s{seed}.json", lambda r: r.update(note="synthetic edit"))
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
        next_step = self._run_record(seed)["next_step"]
        self.assertNotIn("restore the results ledger", next_step.lower())
        self.assertIn("never replace results_ledger.jsonl", next_step)
        self.assertIn("if no archive folder holds the exact copy", next_step)

    def test_ladder_rechecks_pinned_gate_bytes_before_cliffs(self):
        from unittest.mock import patch
        seed = self._small_world()
        self._use_fake_gate_ladder()
        gate_path = os.path.join(self.tmp, f"gates_b24_s{seed}.json")
        real_open = self.R._open_regular_binary
        gate_reads = {"count": 0}

        def edit_on_second_gate_read(p, **kwargs):
            if p == gate_path:
                gate_reads["count"] += 1
                if gate_reads["count"] == 2:
                    with open(gate_path, "ab") as fh:
                        fh.write(b" ")
            return real_open(p, **kwargs)

        with patch.object(self.R, "_open_regular_binary", side_effect=edit_on_second_gate_read):
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
        self.assertGreaterEqual(gate_reads["count"], 2)
        self.assertIn("sealed gates or controls record changed", self._run_record(seed)["reason"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, f"cliffs_b24_s{seed}.json")))

    def test_last_ledger_invalidates_gate_and_control_pass_after_prepare(self):
        seed = self._small_world()
        self._append_ledger_row({"b": 24, "seed": seed, "event": "archive", "phase": "prepare",
                                 "verdict": "ARCHIVED"})
        self._append_ledger_row({"b": 24, "seed": seed, "event": "halt", "phase": "prepare",
                                 "verdict": "HALTED"})
        self.assertIsNone(self.R.last_ledger(24, seed, "gates", "PASS"))
        self.assertIsNone(self.R.last_ledger(24, seed, "controls", "PASS"))
        self.assertFalse(self.R.gates_sealed(24, seed))
        self.assertFalse(self.R.controls_sealed(24, seed))
        self._seal("gates", f"gates_b24_s{seed}.json", seed)
        self.assertTrue(self.R.gates_sealed(24, seed))
        self.assertIsNone(self.R.last_ledger(24, seed, "controls", "PASS"))
        self._seal("controls", f"controls_b24_s{seed}.json", seed)
        self.assertTrue(self.R.controls_sealed(24, seed))

    def test_last_ledger_ignores_refusal_halts_but_accepts_explicit_invalidation(self):
        seed = self._small_world()
        self._append_ledger_row({"b": 24, "seed": seed, "event": "halt", "phase": "controls",
                                 "verdict": "HALTED", "reason": "non-destructive guard refusal"})
        self._append_ledger_row({"b": 24, "seed": seed, "event": "halt", "phase": "prepare",
                                 "verdict": "HALTED", "reason": "non-destructive guard refusal"})
        self.assertTrue(self.R.gates_sealed(24, seed))
        self.assertTrue(self.R.controls_sealed(24, seed))
        self._append_ledger_row({"b": 24, "seed": seed, "event": "halt", "phase": "prepare",
                                 "verdict": "HALTED", "reason": "post-archive failing artifact",
                                 "invalidates_seal": True})
        self.assertIsNone(self.R.last_ledger(24, seed, "gates", "PASS"))
        self.assertIsNone(self.R.last_ledger(24, seed, "controls", "PASS"))

    def test_paused_ladder_resumes_after_prepare_and_controls_guard_refusals(self):
        seed = self._small_world(47)
        restore = self._fake_learners()
        state_path = os.path.join(self.tmp, f"ladder_state_b24_s{seed}.json")
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
            paused_state = Path(state_path).read_bytes()
            self.assertEqual(self._main("--phase", "controls", "--shuffle-k", "8,12,16,20",
                                        "--seed", str(seed)), 2)
            self.assertIn("a ladder (in progress or finished) exists", self._run_record(seed)["reason"])
            self.assertFalse(self._ledger()[-1].get("invalidates_seal", False))
            self.assertEqual(self._main("--phase", "prepare", "--seed", str(seed)), 2)
            self.assertIn("a ladder (in progress or finished) exists", self._run_record(seed)["reason"])
            self.assertFalse(self._ledger()[-1].get("invalidates_seal", False))
            self.assertEqual(Path(state_path).read_bytes(), paused_state)
            self.assertTrue(self.R.gates_sealed(24, seed))
            self.assertTrue(self.R.controls_sealed(24, seed))
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
            self.assertEqual(self._run_record(seed)["status"], "paused")
            self.assertTrue(any(r.get("event") == "state" for r in self._ledger()))
        finally:
            restore()

    def test_gates_seal_halt_reports_unreadable_ledger_lines(self):
        seed = self._small_world()
        self._edit_json(f"gates_b24_s{seed}.json", lambda r: r.update(note="synthetic edit"))
        with open(os.path.join(self.tmp, "results_ledger.jsonl"), "ab") as fh:
            fh.write(b"{torn\n")
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
        self.assertIn("1 unreadable line(s)", self._run_record(seed)["reason"])

    def test_controls_midrun_gate_change_halt_has_no_copy_and_invalidates_seal(self):
        import hashlib
        from unittest.mock import patch
        class FastLogistic:
            def fit(self, x, y):
                return self

            def predict(self, x):
                return np.zeros(x.size, dtype=np.int8), np.zeros(x.size, dtype=np.float64)

        seed = self._small_world(48)
        T = f"b24_s{seed}"
        gate_name = f"gates_{T}.json"
        gate_path = os.path.join(self.tmp, gate_name)
        controls_name = f"controls_{T}.json"
        controls_path = os.path.join(self.tmp, controls_name)
        old_controls = Path(controls_path).read_bytes()
        original_gate = Path(gate_path).read_bytes()
        read_verified = self.R.read_verified_json
        gate_reads = {"count": 0}

        def change_gate_on_second_read(name, phase):
            if name == gate_name:
                gate_reads["count"] += 1
                if gate_reads["count"] == 2:
                    # Model a new PASS seal after the controls archive, so only the explicit halt marker can invalidate it.
                    Path(controls_path).write_bytes(old_controls)
                    self._append_ledger_row({"b": 24, "seed": seed, "event": "controls", "phase": "controls",
                                             "verdict": "PASS",
                                             "controls_sha256": hashlib.sha256(old_controls).hexdigest()})
                    with open(gate_path, "ab") as fh:
                        fh.write(b" ")
            return read_verified(name, phase)

        import chaos_models as _cm
        restore_models = (_cm.train_mlp, _cm.mlp_predict, _cm.c1_predict, _cm.Logistic)
        _cm.train_mlp = lambda model, *args, **kwargs: model
        _cm.mlp_predict = lambda model, x: (np.zeros(x.size, dtype=np.int8), np.zeros(x.size))
        _cm.c1_predict = lambda model, x, k: (np.zeros(x.size, dtype=np.int8), np.zeros(x.size))
        _cm.Logistic = FastLogistic
        saved_current = dict(self.R.CURRENT)
        self.R.CURRENT.update(phase="controls", b=24, seed=seed, code=self.R.START_CODE_HASH, locked=True)
        try:
            with patch.object(self.R, "read_verified_json", side_effect=change_gate_on_second_read):
                with self.assertRaises(SystemExit) as cm_exit:
                    self.R.phase_controls(24, seed, (), fresh=True)
            self.assertEqual(cm_exit.exception.code, 2)
            self.assertEqual(gate_reads["count"], 2)
            self.assertIn("gates record changed while controls were running",
                          self._run_record(seed)["reason"])
            self.assertIn("if no archive folder holds the exact copy", self._run_record(seed)["next_step"])
            self.assertIn("do not replace results_ledger.jsonl", self._run_record(seed)["next_step"])
            self.assertTrue(self._ledger()[-1].get("invalidates_seal") is True)
            self.assertIsNone(self.R.last_ledger(24, seed, "controls", "PASS"))

            # Exercise the other real post-archive failing-artifact halt at :839.
            Path(gate_path).write_bytes(original_gate)
            real_archive = self.R.archive
            real_write_json = self.R.write_json

            def archive_then_reseal(files, phase):
                archived = real_archive(files, phase)
                if phase == "controls":
                    Path(controls_path).write_bytes(old_controls)
                    self._append_ledger_row({"b": 24, "seed": seed, "event": "controls", "phase": "controls",
                                             "verdict": "PASS",
                                             "controls_sha256": hashlib.sha256(old_controls).hexdigest()})
                return archived

            def write_failing_controls(name, obj):
                if name == controls_name:
                    obj["all_pass"] = False
                return real_write_json(name, obj)

            with patch.object(self.R, "archive", side_effect=archive_then_reseal), \
                    patch.object(self.R, "write_json", side_effect=write_failing_controls):
                with self.assertRaises(SystemExit) as cm_exit:
                    self.R.phase_controls(24, seed, (), fresh=True)
            self.assertEqual(cm_exit.exception.code, 2)
            self.assertIn("a negative control left the band", self._run_record(seed)["reason"])
            self.assertTrue(self._ledger()[-1].get("invalidates_seal") is True)
            self.assertIsNone(self.R.last_ledger(24, seed, "controls", "PASS"))
            self.assertFalse(self.R.read_json(controls_name)["all_pass"])
        finally:
            self.R.CURRENT.clear()
            self.R.CURRENT.update(saved_current)
            (_cm.train_mlp, _cm.mlp_predict, _cm.c1_predict, _cm.Logistic) = restore_models

    def test_prepare_gate_python_version_mismatch_halts_controls(self):
        seed = self._small_world()
        gate_name = f"gates_b24_s{seed}.json"
        other_py = "3.11.2" if self.R.runtime_versions()["python"] == "3.12.10" else "3.12.10"
        self._edit_json(gate_name, lambda r: r["versions"].update(python=other_py))
        self._seal("gates", gate_name, seed)
        self.assertEqual(self._main("--phase", "controls", "--shuffle-k", "8,12,16,20", "--seed", str(seed)), 2)
        self.assertIn("versions differ", self._run_record(seed)["reason"])

    def test_ladder_rejects_zero_byte_gates(self):
        seed = self._small_world()
        gate_path = os.path.join(self.tmp, f"gates_b24_s{seed}.json")
        with open(gate_path, "wb") as fh:
            fh.write(b"")
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
        self.assertIn("unreadable", self._run_record(seed)["reason"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, f"ladder_state_b24_s{seed}.json")))

    def test_ladder_rejects_null_and_empty_gate_fingerprints(self):
        for seed, value in ((41, None), (42, "")):
            with self.subTest(value=value):
                self._small_world(seed)
                control_name = f"controls_b24_s{seed}.json"
                self._edit_json(control_name, lambda r, v=value: r.update(gates_sha256=v))
                self._seal("controls", control_name, seed)
                self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
                self.assertIn("gates record SHA-256", self._run_record(seed)["reason"])

    def test_ladder_rejects_duplicate_divergent_gates_pass(self):
        seed = self._small_world(43)
        self._append_ledger_row({"b": 24, "seed": seed, "event": "gates", "phase": "prepare",
                                 "verdict": "PASS", "gates_sha256": "0" * 64})
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
        self.assertIn("latest non-invalidated gates PASS seal", self._run_record(seed)["reason"])

    def test_ladder_rejects_sealed_gates_without_all_pass(self):
        for seed, change in ((44, lambda r: r.pop("all_pass")), (46, lambda r: r.update(all_pass=False))):
            with self.subTest(seed=seed):
                self._small_world(seed)
                gate_name = f"gates_b24_s{seed}.json"
                control_name = f"controls_b24_s{seed}.json"
                self._edit_json(gate_name, change)
                self._seal("gates", gate_name, seed)
                gate_sha = self.R.sha256_file(os.path.join(self.tmp, gate_name))
                self._edit_json(control_name, lambda r: r.update(gates_sha256=gate_sha))
                self._seal("controls", control_name, seed)
                self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
                self.assertIn("gates did not pass", self._run_record(seed)["reason"])
                self.assertFalse(os.path.exists(os.path.join(self.tmp, f"ladder_state_b24_s{seed}.json")))

    def test_finished_ladder_rechecks_metrics_and_every_checkpoint(self):
        seed = self._small_world(45)
        restore = self._fake_learners()
        T = f"b24_s{seed}"
        metrics_path = os.path.join(self.tmp, f"metrics_{T}.csv")
        bmlp_path = os.path.join(self.tmp, f"b_mlp_{T}_k0.pt")
        try:
            import hashlib
            import json
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)
            original_metrics = Path(metrics_path).read_bytes()
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)  # a real int resume point is valid
            state_path = os.path.join(self.tmp, f"ladder_state_{T}.json")
            original_state_bytes = Path(state_path).read_bytes()
            state = json.loads(original_state_bytes)
            original_next_k = state["next_k"]
            state["next_k"] = True
            bool_state_bytes = self.R.json_bytes(state)
            Path(state_path).write_bytes(bool_state_bytes)
            latest_state = [r for r in self._ledger()
                            if r.get("event") == "state" and r.get("frozen_sha256") == state["frozen_sha256"]][-1]
            self._append_ledger_row({**latest_state, "next_k": True,
                                     "state_sha256": hashlib.sha256(bool_state_bytes).hexdigest()})
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
            self.assertIn("missing a valid resume point", self._run_record(seed)["reason"])
            Path(state_path).write_bytes(original_state_bytes)
            self._append_ledger_row({**latest_state, "next_k": original_next_k,
                                     "state_sha256": hashlib.sha256(original_state_bytes).hexdigest()})
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)
            with open(metrics_path, "ab") as fh:
                fh.write(b"damaged,row\n")
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
            self.assertIn("finished ladder metrics rows differ", self._run_record(seed)["reason"])
            Path(metrics_path).write_bytes(original_metrics)
            self.assertTrue(os.path.exists(bmlp_path))
            os.replace(bmlp_path, bmlp_path + ".aside")
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
            self.assertIn(f"checkpoint b_mlp_{T}_k0.pt could not be read", self._run_record(seed)["reason"])
        finally:
            if os.path.exists(bmlp_path + ".aside"):
                os.replace(bmlp_path + ".aside", bmlp_path)
            restore()

    def test_verdict_rule(self):
        v = self.R.verdicts
        base = {"A1_lookup": 5, "A2_logistic": 1, "C1_regrow": 12, "C2_curriculum": 10, "B_mlp": 10}
        out = v(base, 24)
        self.assertEqual(out["C1_regrow"]["verdict"], "KEEP")             # 2 rungs later
        self.assertEqual(out["C2_curriculum"]["verdict"], "PRUNE")        # tie
        out = v({**base, "C1_regrow": 11, "C2_curriculum": 9}, 24)
        self.assertEqual(out["C1_regrow"]["verdict"], "INCONCLUSIVE")     # 1 rung later
        self.assertEqual(out["C2_curriculum"]["verdict"], "PRUNE")        # earlier
        out = v({**base, "C1_regrow": "censored above 34"}, 24)
        self.assertEqual(out["C1_regrow"]["verdict"], "INCONCLUSIVE")
        self.assertEqual(out["C1_regrow"]["direction"], "candidate outlasted B")

    def _small_world(self, seed=5):
        """Data, gates and controls records for a tiny run in the temporary results folder (current code hash)."""
        import json
        ds = cd.build_dataset(24, seed, {"train": 3000, "val": 1000, "test": 2000}, batch=4096)
        data = os.path.join(self.tmp, f"data_b24_s{seed}.npz")
        with open(data, "wb") as fh:
            np.savez(fh, **{f"{s}_m": ds.splits[s].m for s in cd.SPLITS},
                     **{f"{s}_top": ds.splits[s].top for s in cd.SPLITS})
        code, dh = self.R.code_hash(), self.R.sha256_file(data)
        for name, rec in ((f"gates_b24_s{seed}.json", {"b": 24, "seed": seed, "all_pass": True, "code_sha256": code,
                                                       "data_sha256": dh, "versions": self.R.runtime_versions()}),
                          (f"controls_b24_s{seed}.json", {"b": 24, "seed": seed, "all_pass": True, "code_sha256": code,
                                                          "data_sha256": dh, "control_checks": 26,
                                                          "shuffle_ks": [8, 12, 16, 20],
                                                          "versions": self.R.runtime_versions()})):
            with open(os.path.join(self.tmp, name), "w", encoding="utf-8") as fh:
                json.dump(rec, fh)
        self._edit_json(f"controls_b24_s{seed}.json", lambda r: r.update(
            gates_sha256=self.R.sha256_file(os.path.join(self.tmp, f"gates_b24_s{seed}.json"))))
        self._seal("gates", f"gates_b24_s{seed}.json", seed)              # the seals a passing prepare and
        self._seal("controls", f"controls_b24_s{seed}.json", seed)        # controls run write
        return seed

    def _seal(self, event, name, seed):
        import json
        key = {"gates": "gates_sha256", "controls": "controls_sha256"}[event]
        with open(os.path.join(self.tmp, "results_ledger.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"b": 24, "seed": seed, "event": event, "verdict": "PASS",
                                 key: self.R.sha256_file(os.path.join(self.tmp, name))}) + "\n")

    def _append_ledger_row(self, row):
        import json
        with open(os.path.join(self.tmp, "results_ledger.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")

    def _ledger(self):
        import json
        with open(os.path.join(self.tmp, "results_ledger.jsonl"), encoding="utf-8") as fh:
            return [json.loads(line) for line in fh]

    def _run_record(self, seed):
        import json
        with open(os.path.join(self.tmp, f"run_b24_s{seed}.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def _edit_json(self, name, change):
        import json
        p = os.path.join(self.tmp, name)
        with open(p, encoding="utf-8") as fh:
            rec = json.load(fh)
        change(rec)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(rec, fh)

    def test_edited_controls_k_set_is_refused(self):                     # council CH4 #2
        seed = self._small_world()
        self._edit_json(f"controls_b24_s{seed}.json", lambda r: r.update(shuffle_ks=[8, 12, 16, 21]))
        before = self._listing()
        self.assertEqual(self._main("--phase", "all", "--seed", str(seed)), 2)       # pre-lock: nothing written
        self.assertEqual(self._listing(), before)
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
        self.assertIn("SHA-256 the ledger recorded", self._run_record(seed)["reason"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, f"ladder_state_b24_s{seed}.json")))

    def test_edited_frozen_alpha_is_refused(self):                       # council CH4 #1
        seed = self._small_world()
        restore = self._fake_learners()
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
            self._edit_json(f"ladder_state_b24_s{seed}.json", lambda r: r.update(alpha=0.01))
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
            self.assertIn("frozen settings", self._run_record(seed)["reason"])
            self._edit_json(f"ladder_state_b24_s{seed}.json",
                            lambda r: (r.update(alpha=r["frozen"]["alpha"]), r["frozen"].update(alpha=0.01)))
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
        finally:
            restore()
        self.assertTrue(any(r["event"] == "ladder_start" for r in self._ledger()))

    def test_torn_state_halts_cleanly_and_missing_state_does_not_restart(self):     # council CH4 #3, #4
        seed = self._small_world()
        restore = self._fake_learners()
        state = os.path.join(self.tmp, f"ladder_state_b24_s{seed}.json")
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
            with open(state, "rb") as fh:
                good = fh.read()
            with open(state, "wb") as fh:
                fh.write(good[: len(good) // 2])                                  # torn
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
            self.assertIn("unreadable", self._run_record(seed)["reason"])
            with open(state, "rb") as fh:
                self.assertEqual(fh.read(), good[: len(good) // 2])               # left as it was
            os.replace(state, state + ".aside")                                   # missing
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
            self.assertIn("ladder state is missing", self._run_record(seed)["reason"])
        finally:
            restore()

    def test_killed_run_is_logged_and_late_finish_is_recorded(self):    # council CH3 F6, F7
        import json
        seed = self._small_world()
        restore = self._fake_learners()
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)
        finally:
            restore()
        rows = self._ledger()                                  # as if the process died after writing the cliffs file
        with open(os.path.join(self.tmp, "results_ledger.jsonl"), "w", encoding="utf-8") as fh:
            for r in rows:
                if not (r["event"] == "ladder" and r["verdict"] == "DONE"):
                    fh.write(json.dumps(r) + "\n")
        self._edit_json(f"run_b24_s{seed}.json", lambda r: r.update(status="running", pid=999999))
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)
        rows = self._ledger()
        self.assertTrue(any(r["event"] == "killed" and r["previous_pid"] == 999999 for r in rows))
        late = [r for r in rows if r["event"] == "ladder" and r["verdict"] == "DONE"]
        self.assertEqual(len(late), 1)
        self.assertTrue(late[0].get("logged_afterwards"))
        self.assertEqual(self._run_record(seed)["status"], "done")
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)       # a second call adds nothing
        self.assertEqual(len([r for r in self._ledger() if r["event"] == "ladder"]), 1)

    def _fake_learners(self, nan=False):
        import torch
        import chaos_models as cm
        saved = (cm.select_classifier, cm.select_c1)

        def fake_cls(*a, seed, start=None, **k):
            m = cm.make_mlp(16, torch.float32, seed=seed)
            if nan:
                with torch.no_grad():
                    m[0].bias.fill_(float("nan"))
            return {"val_acc": 0.5, "width": 16, "lr": 1e-3, "model": m, "candidates": 1}

        def fake_c1(x_tr, x_va, *, seed):
            return {"val_mse": 0.01, "val_rmse": 0.1, "width": 16, "lr": 1e-3,
                    "model": cm.make_mlp(16, torch.float64, seed=seed), "candidates": 1}
        cm.select_classifier, cm.select_c1 = fake_cls, fake_c1
        return lambda: (setattr(cm, "select_classifier", saved[0]), setattr(cm, "select_c1", saved[1]))

    def _main(self, *args):
        import sys as _sys
        saved = _sys.argv
        _sys.argv = ["run.py", *args]
        try:
            self.R.main()
            return 0
        except SystemExit as e:
            return e.code
        finally:
            _sys.argv = saved

    def _listing(self):
        out = {}
        for root, _, files in os.walk(self.tmp):
            for f in files:
                p = os.path.join(root, f)
                out[os.path.relpath(p, self.tmp)] = os.path.getsize(p)
        return out

    def test_main_refusals_change_nothing(self):
        seed = self._small_world()
        before = self._listing()
        self.assertEqual(self._main("--phase", "controls", "--seed", str(seed)), 2)          # no k set
        self.assertEqual(self._main("--phase", "all", "--shuffle-k", "0", "--seed", str(seed)), 2)
        self.assertEqual(self._main("--phase", "ladder", "--fresh", "--seed", str(seed)), 2)
        self.assertEqual(self._main("--phase", "prepare", "--b", "16", "--seed", str(seed)), 2)   # CH3 F11
        self.assertEqual(self._main("--phase", "ladder", "--shuffle-k", "16", "--seed", str(seed)), 2)   # CI2 #5
        self.assertEqual(self._listing(), before)

    def test_torn_ledger_line_does_not_swallow_the_next_row(self):       # council CI2 #2, CI4 #1, CI6 #1
        import json
        p = os.path.join(self.tmp, "results_ledger.jsonl")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"b": 24, "seed": 7, "event": "gates"}) + "\n" + '{"b": 24, "seed": 7, "ev')
        saved = dict(self.R.CURRENT)
        self.R.CURRENT.update(b=24, seed=7, code="c" * 64)
        try:
            self.R.ledger_append("controls", "controls", "PASS", controls_sha256="x")
        finally:
            self.R.CURRENT.clear()
            self.R.CURRENT.update(saved)
        rows, bad = self.R.ledger_rows(count_unreadable=True)
        self.assertEqual(bad, 1)                                          # the torn fragment, kept on its own line
        self.assertTrue(any(r.get("verdict") == "PASS" for r in rows))   # the new row is readable

    def test_unreadable_run_record_is_archived_not_lost(self):
        name = os.path.join(self.tmp, "run_b24_s7.json")
        with open(name, "w", encoding="utf-8") as fh:
            fh.write("[1, 2]")                                            # valid JSON, wrong shape
        saved = dict(self.R.CURRENT)
        self.R.CURRENT.update(b=24, seed=7, code="c" * 64)
        try:
            self.R.run_state("ok", "test")
        finally:
            self.R.CURRENT.clear()
            self.R.CURRENT.update(saved)
        archived = [os.path.join(r, f) for r, _, fs in os.walk(self.tmp) for f in fs
                    if "unreadable-run-record" in r and f == "run_b24_s7.json"]
        self.assertTrue(archived)
        with open(archived[0], encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "[1, 2]")
        self.assertIn("previous_record_unreadable", self._run_record(7))

    def test_broken_controls_record_is_refused_before_the_lock(self):    # council CH4 #3, CI5 #4
        seed = self._small_world()
        ctl = os.path.join(self.tmp, f"controls_b24_s{seed}.json")
        for broken in ('{"all_pass": tr', "[1, 2, 3]"):
            with open(ctl, "w", encoding="utf-8") as fh:
                fh.write(broken)
            before = self._listing()
            self.assertEqual(self._main("--phase", "all", "--seed", str(seed)), 2)
            self.assertEqual(self._listing(), before)

    def test_config_top_level_edit_and_foreign_controls_halt(self):    # council CI5 #2, CH4 #8
        import json
        seed = self._small_world()
        restore = self._fake_learners()
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
            cfg = f"config_b24_s{seed}.json"
            with open(os.path.join(self.tmp, cfg), "rb") as fh:
                good = fh.read()
            self._edit_json(cfg, lambda r: r.update(alpha=0.01))
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
            self.assertIn("config record", self._run_record(seed)["reason"])
            with open(os.path.join(self.tmp, cfg), "wb") as fh:
                fh.write(good)
            ctl = os.path.join(self.tmp, f"controls_b24_s{seed}.json")
            self._edit_json(f"controls_b24_s{seed}.json", lambda r: r.update(seed=seed + 1))
            with open(os.path.join(self.tmp, "results_ledger.jsonl"), "a", encoding="utf-8") as fh:   # re-sealed
                fh.write(json.dumps({"b": 24, "seed": seed, "event": "controls", "verdict": "PASS",
                                     "controls_sha256": self.R.sha256_file(ctl)}) + "\n")
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
            self.assertIn("another b or seed", self._run_record(seed)["reason"])
        finally:
            restore()

    def test_edited_or_deleted_cliffs_file_halts(self):                 # council CI2 #1, CI5 #3
        seed = self._small_world()
        restore = self._fake_learners()
        cliffs = os.path.join(self.tmp, f"cliffs_b24_s{seed}.json")
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)
            with open(cliffs, "rb") as fh:
                good = fh.read()
            self._edit_json(f"cliffs_b24_s{seed}.json", lambda r: r["cliffs"].update(C1_regrow=30))
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
            self.assertIn("differs from the one the ledger recorded", self._run_record(seed)["reason"])
            with open(cliffs, "wb") as fh:
                fh.write(good)
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)     # the real file is accepted
            os.replace(cliffs, cliffs + ".aside")
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
            self.assertIn("cliffs file is missing", self._run_record(seed)["reason"])
        finally:
            restore()
        self.assertEqual(len([r for r in self._ledger() if r["event"] == "ladder"]), 1)   # never a second DONE row
        done = [r for r in self._ledger() if r["event"] == "ladder"][0]
        self.assertIn("anti_correlation_k", done["cliffs_record"])                      # CJ3 #2: the full record

    def test_finished_ladder_state_edit_halts(self):                    # council CJ5 #1, CJ4 A8/A9
        import json
        seed = self._small_world()
        restore = self._fake_learners()
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)
            state = f"ladder_state_b24_s{seed}.json"
            with open(os.path.join(self.tmp, state), "rb") as fh:
                good = fh.read()
            self._edit_json(state, lambda r: r.update(alpha=0.5))                     # with a DONE row
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
            self.assertIn("frozen settings", self._run_record(seed)["reason"])
            with open(os.path.join(self.tmp, state), "wb") as fh:
                fh.write(good)
            rows = self._ledger()                                                       # without a DONE row
            with open(os.path.join(self.tmp, "results_ledger.jsonl"), "w", encoding="utf-8") as fh:
                for r in rows:
                    if not (r["event"] == "ladder" and r["verdict"] == "DONE"):
                        fh.write(json.dumps(r) + "\n")
            self._edit_json(state, lambda r: r["frozen"].update(shuffle_ks=[8, 12]))
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
            self.assertIn("frozen settings", self._run_record(seed)["reason"])
            self.assertFalse(any(r["event"] == "ladder" for r in self._ledger()))      # no DONE row was added
        finally:
            restore()

    def test_start_without_dash_B_writes_nothing(self):                  # council CJ3 #5, CJ4 #1, CJ5 #2
        import shutil
        import subprocess
        import sys as _sys
        import tempfile
        box = tempfile.mkdtemp(prefix="chaos_noB_")
        try:
            os.makedirs(os.path.join(box, "harness"))
            for name in ("run.py", "chaos_data.py", "chaos_stats.py", "chaos_bayes.py", "chaos_models.py"):
                shutil.copy2(os.path.join(HERE, name), os.path.join(box, "harness", name))
            p = subprocess.run([_sys.executable, "-I", os.path.join(box, "harness", "run.py"), "--phase", "prepare"],
                               capture_output=True, text=True, timeout=300)
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertFalse(os.path.exists(os.path.join(box, "harness", "__pycache__")))
            self.assertFalse(os.path.exists(os.path.join(box, "results")))
        finally:
            shutil.rmtree(box, ignore_errors=True)

    def test_missing_record_before_the_lock_exits_cleanly(self):       # council CI4 #5
        saved = dict(self.R.CURRENT)
        self.R.CURRENT.update(locked=False)
        try:
            with self.assertRaises(SystemExit) as cm:
                self.R.read_json("controls_b24_s404.json")
            self.assertEqual(cm.exception.code, 2)
        finally:
            self.R.CURRENT.clear()
            self.R.CURRENT.update(saved)

    def test_torn_seal_row_halt_names_the_unreadable_line(self):         # council CI2 #2 follow-up
        seed = self._small_world()
        p = os.path.join(self.tmp, "results_ledger.jsonl")
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text.rstrip("\n")[:-15])                                       # the PASS row torn by a crash
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
        self.assertIn("unreadable line", self._run_record(seed)["reason"])

    def _put(self, name, data: bytes):
        with open(os.path.join(self.tmp, name), "wb") as fh:
            fh.write(data)

    def _get(self, name) -> bytes:
        with open(os.path.join(self.tmp, name), "rb") as fh:
            return fh.read()

    def test_paused_ladder_record_edits_halt(self):     # council CJ4 B1, B12, B14, B16; CK2 #1, CK4 #2, #3, CK5 #1, #2
        seed = self._small_world()
        restore = self._fake_learners()
        T = f"b24_s{seed}"
        names = (f"config_{T}.json", f"metrics_{T}.csv", f"c1_seed_{T}.pt", f"ladder_state_{T}.json",
                 f"c2_{T}_k0.pt", f"b_mlp_{T}_k0.pt", f"data_{T}.npz")
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
            good = {n: self._get(n) for n in names}
            metrics = good[f"metrics_{T}.csv"].decode()
            first = metrics.splitlines()[1]
            cases = (
                ("config widths", lambda: self._edit_json(f"config_{T}.json", lambda r: r.update(widths=[1])),
                 "config record"),
                ("duplicated metrics row", lambda: self._put(f"metrics_{T}.csv", (metrics + first + "\r\n").encode()),
                 "metrics rows of the completed rungs differ"),
                ("metrics value edited", lambda: self._put(f"metrics_{T}.csv", metrics.replace(
                    first, first.replace(first.split(",")[5], "0.999999", 1), 1).encode()),
                 "metrics rows of the completed rungs differ"),
                ("garbage C1 seed", lambda: self._put(f"c1_seed_{T}.pt", b"junk"), f"checkpoint c1_seed_{T}.pt"),
                ("C2 checkpoint swapped", lambda: self._put(f"c2_{T}_k0.pt", good[f"c1_seed_{T}.pt"]),
                 f"checkpoint c2_{T}_k0.pt"),                 # (the fakes give B and C2 byte-identical checkpoints)
                ("unneeded B MLP checkpoint missing", lambda: os.unlink(os.path.join(self.tmp, f"b_mlp_{T}_k0.pt")),
                 f"checkpoint b_mlp_{T}_k0.pt"),
                ("cliff edited", lambda: self._edit_json(f"ladder_state_{T}.json",
                                                         lambda r: r["cliff"].update(C2_curriculum=2)),
                 "last saved it"),
                ("resume point moved", lambda: self._edit_json(f"ladder_state_{T}.json",
                                                               lambda r: r.update(next_k=r["next_k"] + 2)),
                 "last saved it"),
                ("data file missing", lambda: os.replace(os.path.join(self.tmp, f"data_{T}.npz"),
                                                         os.path.join(self.tmp, "data_aside.npz")),
                 "data file is missing"),
            )
            for label, damage, words in cases:
                damage()
                self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2, label)
                self.assertIn(words, self._run_record(seed)["reason"], label)
                for n, data in good.items():
                    self._put(n, data)
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)        # the real files resume
        finally:
            restore()

    def test_crash_between_state_row_and_file_resumes(self):           # the seal never strands a good run
        import json
        seed = self._small_world()
        restore = self._fake_learners()
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
            last = [r for r in self._ledger() if r["event"] == "state"][-1]
            with open(os.path.join(self.tmp, "results_ledger.jsonl"), "a", encoding="utf-8") as fh:
                fh.write(json.dumps({**last, "next_k": last["next_k"] + 1, "state_sha256": "f" * 64}) + "\n")
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)
        finally:
            restore()

    def _use_fake_gate_ladder(self):
        restore = self._fake_learners()
        self.addCleanup(restore)

    def _assert_ladder_gate_halt(self, seed):
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 2)
        self.assertEqual(self._run_record(seed)["status"], "halted")
        self.assertIn("gates", self._run_record(seed)["reason"])
        self.assertEqual(self._ledger()[-1]["event"], "halt")
        self.assertEqual(self._ledger()[-1]["phase"], "ladder")

    def test_ladder_refuses_edited_gates_on_resume(self):             # council CL4 #1, E8
        seed = self._small_world()
        self._use_fake_gate_ladder()
        gate_name = f"gates_b24_s{seed}.json"
        gate_path = os.path.join(self.tmp, gate_name)
        with open(gate_path, "rb") as fh:
            original_gate = fh.read()
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
        names = [f"{prefix}_b24_s{seed}.{ext}" for prefix, ext in
                 (("ladder_state", "json"), ("metrics", "csv"), ("config", "json"))]
        before = {}
        for name in names:
            with open(os.path.join(self.tmp, name), "rb") as fh:
                before[name] = fh.read()
        states_before = sum(r["event"] == "state" for r in self._ledger())
        self._edit_json(gate_name, lambda r: r.update(note="edited after controls"))
        with open(gate_path, "rb") as fh:
            edited_gate = fh.read()
        self._assert_ladder_gate_halt(seed)
        self.assertEqual(sum(r["event"] == "state" for r in self._ledger()), states_before)
        for name, contents in before.items():
            with open(os.path.join(self.tmp, name), "rb") as fh:
                self.assertEqual(fh.read(), contents)
        with open(gate_path, "rb") as fh:
            self.assertEqual(fh.read(), edited_gate)                  # the evidence is left in place
        with open(gate_path, "wb") as fh:
            fh.write(original_gate)                                  # restore only this synthetic fixture
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)

    def test_ladder_refuses_missing_gates_before_start(self):
        seed = self._small_world()
        self._use_fake_gate_ladder()
        gate = os.path.join(self.tmp, f"gates_b24_s{seed}.json")
        os.replace(gate, gate + ".aside")                            # retain the synthetic missing file
        self._assert_ladder_gate_halt(seed)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, f"ladder_state_b24_s{seed}.json")))

    def test_ladder_refuses_unreadable_gates(self):
        from unittest.mock import patch
        seed = self._small_world()
        self._use_fake_gate_ladder()
        actual_open = self.R._open_regular_binary
        gate_path = os.path.join(self.tmp, f"gates_b24_s{seed}.json")

        def fail_gate_read(name, **kwargs):
            if name == gate_path:
                raise PermissionError("synthetic gate read failure")
            return actual_open(name, **kwargs)

        with patch.object(self.R, "_open_regular_binary", side_effect=fail_gate_read):
            self._assert_ladder_gate_halt(seed)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, f"ladder_state_b24_s{seed}.json")))

    def test_ladder_refuses_resealed_gates_not_used_by_controls(self):
        seed = self._small_world()
        self._use_fake_gate_ladder()
        gate_name = f"gates_b24_s{seed}.json"
        self._edit_json(gate_name, lambda r: r.update(all_pass=False))
        self._seal("gates", gate_name, seed)                          # valid new seal, but not the controls' gate
        self.assertTrue(self.R.gates_sealed(24, seed))
        self._assert_ladder_gate_halt(seed)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, f"ladder_state_b24_s{seed}.json")))

    def test_ladder_refuses_gates_without_pass_seal(self):
        import json
        seed = self._small_world()
        self._use_fake_gate_ladder()
        ledger_path = os.path.join(self.tmp, "results_ledger.jsonl")
        retained = [r for r in self._ledger() if not (r.get("event") == "gates" and r.get("verdict") == "PASS")]
        with open(ledger_path, "w", encoding="utf-8") as fh:
            for row in retained:
                fh.write(json.dumps(row) + "\n")
        self.assertIsNone(self.R.last_ledger(24, seed, "gates", "PASS"))
        self._assert_ladder_gate_halt(seed)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, f"ladder_state_b24_s{seed}.json")))

    def test_ladder_refuses_unsealed_gates_even_if_controls_match(self):
        seed = self._small_world()
        self._use_fake_gate_ladder()
        gate_name, ctl_name = f"gates_b24_s{seed}.json", f"controls_b24_s{seed}.json"
        self._edit_json(gate_name, lambda r: r.update(note="edited"))
        gate_sha = self.R.sha256_file(os.path.join(self.tmp, gate_name))
        self._edit_json(ctl_name, lambda r: r.update(gates_sha256=gate_sha))
        self._seal("controls", ctl_name, seed)
        self.assertTrue(self.R.controls_sealed(24, seed))
        self.assertFalse(self.R.gates_sealed(24, seed))
        self._assert_ladder_gate_halt(seed)

    def test_ladder_refuses_controls_without_gate_fingerprint(self):
        seed = self._small_world()
        self._use_fake_gate_ladder()
        ctl_name = f"controls_b24_s{seed}.json"
        self._edit_json(ctl_name, lambda r: r.pop("gates_sha256"))
        self._seal("controls", ctl_name, seed)
        self.assertTrue(self.R.controls_sealed(24, seed))
        self._assert_ladder_gate_halt(seed)

    def test_ladder_rechecks_gates_after_completion(self):
        seed = self._small_world()
        self._use_fake_gate_ladder()
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)
        cliffs = os.path.join(self.tmp, f"cliffs_b24_s{seed}.json")
        with open(cliffs, "rb") as fh:
            original_cliffs = fh.read()
        done_before = sum(r["event"] == "ladder" and r["verdict"] == "DONE" for r in self._ledger())
        self._edit_json(f"gates_b24_s{seed}.json", lambda r: r.update(note="edited after completion"))
        self._assert_ladder_gate_halt(seed)
        with open(cliffs, "rb") as fh:
            self.assertEqual(fh.read(), original_cliffs)
        self.assertEqual(sum(r["event"] == "ladder" and r["verdict"] == "DONE" for r in self._ledger()), done_before)

    def test_gates_seal_versions_and_missing_fields(self):            # council CK4 #1, CK5 #3, CK6 #3
        seed = self._small_world()
        g = f"gates_b24_s{seed}.json"
        self._edit_json(g, lambda r: r.update(all_pass=True, note="edited"))      # an edit breaks the seal
        self.assertEqual(self._main("--phase", "controls", "--shuffle-k", "8,12,16,20", "--seed", str(seed)), 2)
        self.assertIn("gates record does not match", self._run_record(seed)["reason"])
        self._edit_json(g, lambda r: r.pop("all_pass"))
        self._seal("gates", g, seed)                                               # sealed, but no all_pass field
        self.assertEqual(self._main("--phase", "controls", "--shuffle-k", "8,12,16,20", "--seed", str(seed)), 2)
        self.assertIn("gates did not pass", self._run_record(seed)["reason"])
        self._edit_json(g, lambda r: r.update(all_pass=True))
        self._seal("gates", g, seed)
        c = f"controls_b24_s{seed}.json"
        gate_sha = self.R.sha256_file(os.path.join(self.tmp, g))
        self._edit_json(c, lambda r: r.update(versions={**self.R.runtime_versions(), "torch": "0.0.0"},
                                               gates_sha256=gate_sha))
        self._seal("controls", c, seed)
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
        self.assertIn("library versions differ", self._run_record(seed)["reason"])

        other_py = "3.11.2" if self.R.runtime_versions()["python"] == "3.12.10" else "3.12.10"
        self._edit_json(c, lambda r: r.update(versions={**self.R.runtime_versions(), "python": other_py},
                                               gates_sha256=gate_sha))
        self._seal("controls", c, seed)
        self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
        self.assertIn("library versions differ", self._run_record(seed)["reason"])

    def test_ledger_line_with_broken_bytes_is_counted_not_read(self):  # council CJ5 #5, CK6 #5
        p = os.path.join(self.tmp, "results_ledger.jsonl")
        with open(p, "wb") as fh:
            fh.write(b'{"b": 24, "event": "gates"}\n{"b": 24, "note": "\xff\xfe"}\n[1, 2]\n')
        rows, bad = self.R.ledger_rows(count_unreadable=True)
        self.assertEqual((len(rows), bad), (1, 2))

    def test_k_set_reuse_needs_the_same_data_file(self):               # the owner's "k-set data-hash check"
        seed = self._small_world()
        with open(os.path.join(self.tmp, f"data_b24_s{seed}.npz"), "ab") as fh:
            fh.write(b"\0")                                                          # the data file changed
        before = self._listing()
        self.assertEqual(self._main("--phase", "all", "--seed", str(seed)), 2)     # refused before the lock
        self.assertEqual(self._listing(), before)
        self.assertFalse(any(r.get("event") == "k_set_reused" for r in self._ledger()))

    def test_input_guard_failure_halts_not_crashes(self):              # council CJ2 #5
        seed = self._small_world()
        restore = self._fake_learners()
        saved = self.R.visible

        def broken(*a, **k):
            raise self.R.GuardError("planted guard failure")
        self.R.visible = broken
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
        finally:
            self.R.visible = saved
            restore()
        rec = self._run_record(seed)
        self.assertEqual(rec["status"], "halted")
        self.assertIn("input guard failed", rec["reason"])

    def test_ladder_pause_resume_finish_and_ledger(self):
        import json
        seed = self._small_world()
        restore = self._fake_learners()
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 0)
        finally:
            restore()
        with open(os.path.join(self.tmp, f"cliffs_b24_s{seed}.json"), encoding="utf-8") as fh:
            cliffs = json.load(fh)
        self.assertIn("verdicts_vs_B", cliffs)
        with open(os.path.join(self.tmp, "results_ledger.jsonl"), encoding="utf-8") as fh:
            events = [json.loads(line)["event"] for line in fh]
        self.assertIn("pause", events)
        self.assertIn("ladder", events)
        with open(os.path.join(self.tmp, f"metrics_b24_s{seed}.csv"), encoding="utf-8") as fh:
            keys = [tuple(line.split(",")[:4]) for line in fh.read().splitlines()[1:]]
        self.assertEqual(len(keys), len(set(keys)))                                       # no duplicate rows

    def test_crash_in_rung0_then_resume_archives_partial_rows(self):
        import json
        import chaos_models as cm
        seed = self._small_world()
        restore = self._fake_learners()
        real_mlp_predict = cm.mlp_predict
        calls = {"n": 0}

        def boom(model, x):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("planted crash in rung 0")
            return real_mlp_predict(model, x)
        cm.mlp_predict = boom
        try:
            with self.assertRaises(RuntimeError):
                self._main("--phase", "ladder", "--seed", str(seed))
            cm.mlp_predict = real_mlp_predict
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
        finally:
            cm.mlp_predict = real_mlp_predict
            restore()
        archived = [os.path.join(r, f) for r, _, fs in os.walk(self.tmp) for f in fs
                    if "archive_" in r and f.startswith("metrics_")]
        self.assertTrue(archived, "the partial rung-0 metrics file was not archived")
        with open(os.path.join(self.tmp, "results_ledger.jsonl"), encoding="utf-8") as fh:
            events = [json.loads(line)["event"] for line in fh]
        self.assertIn("crash", events)
        self.assertIn("archive", events)

    def test_ladder_state_is_read_and_fingerprinted_once(self):
        from unittest.mock import patch
        seed = self._small_world(49)
        restore = self._fake_learners()
        state_name = f"ladder_state_b24_s{seed}.json"
        state_path = os.path.join(self.tmp, state_name)
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
            read_verified = self.R.read_verified_json
            sha_or_halt = self.R.sha256_or_halt
            verified_reads, state_rehashes = [], []

            def count_verified(name, phase):
                if name == state_name:
                    verified_reads.append((name, phase))
                return read_verified(name, phase)

            def count_sha(p, *args, **kwargs):
                if os.path.basename(p) == state_name:
                    state_rehashes.append(p)
                return sha_or_halt(p, *args, **kwargs)

            with patch.object(self.R, "read_verified_json", side_effect=count_verified), \
                    patch.object(self.R, "sha256_or_halt", side_effect=count_sha):
                self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
            self.assertEqual(verified_reads, [(state_name, "ladder")])
            self.assertEqual(state_rehashes, [])
            self.assertTrue(os.path.exists(state_path))
        finally:
            restore()

    def test_all_reuses_controls_with_one_verified_under_lock_read(self):
        from unittest.mock import patch
        seed = self._small_world(50)
        read_verified = self.R.read_verified_json
        control_reads = []

        def count_verified(name, phase):
            if name == f"controls_b24_s{seed}.json":
                control_reads.append((name, phase))
            return read_verified(name, phase)

        with patch.object(self.R, "read_verified_json", side_effect=count_verified), \
                patch.object(self.R, "phase_ladder", return_value=None), \
                patch.object(self.R, "_passed", return_value=True):
            self.assertEqual(self._main("--phase", "all", "--seed", str(seed)), 0)
        plan_reads = [call for call in control_reads if call[1] == "plan"]
        self.assertEqual(plan_reads, [(f"controls_b24_s{seed}.json", "plan")])

    def test_all_reuses_k_set_and_skips_passed_phases(self):
        import json
        seed = self._small_world()
        restore = self._fake_learners()
        try:
            self.assertEqual(self._main("--phase", "all", "--seed", str(seed), "--max-minutes", "1e-9"), 4)
        finally:
            restore()
        with open(os.path.join(self.tmp, "results_ledger.jsonl"), encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh]
        self.assertTrue(any(r["event"] == "k_set_reused" and r["shuffle_ks"] == [8, 12, 16, 20] for r in rows))
        self.assertFalse(any(r["event"] in ("gates", "controls") and "experiment" in r   # both were skipped (the
                             for r in rows))                                           # world's seal row has no
                                                                                       # "experiment" key)

    def test_k_set_change_needs_fresh_and_code_change_is_named(self):
        import json
        seed = self._small_world()
        self.assertEqual(self._main("--phase", "controls", "--shuffle-k", "16", "--seed", str(seed)), 2)
        self.assertTrue(self.R.gates_sealed(24, seed))
        self.assertTrue(self.R.controls_sealed(24, seed))
        self.assertFalse(self._ledger()[-1].get("invalidates_seal", False))
        with open(os.path.join(self.tmp, f"run_b24_s{seed}.json"), encoding="utf-8") as fh:
            self.assertIn("different shuffle k set", json.load(fh)["reason"])
        ctl = os.path.join(self.tmp, f"controls_b24_s{seed}.json")
        with open(ctl, encoding="utf-8") as fh:
            rec = json.load(fh)
        rec["code_sha256"] = "0" * 64                                        # as if the code had changed
        with open(ctl, "w", encoding="utf-8") as fh:
            json.dump(rec, fh)
        with open(os.path.join(self.tmp, "results_ledger.jsonl"), "a", encoding="utf-8") as fh:   # re-sealed, so
            fh.write(json.dumps({"b": 24, "seed": seed, "event": "controls", "verdict": "PASS",  # the code-change
                                 "controls_sha256": self.R.sha256_file(ctl)}) + "\n")           # path is tested
        before = self._listing()
        self.assertEqual(self._main("--phase", "all", "--seed", str(seed)), 2)
        self.assertEqual(self._listing(), before)

    def test_nan_output_halts_not_crashes(self):
        import json
        seed = self._small_world()
        restore = self._fake_learners(nan=True)
        try:
            self.assertEqual(self._main("--phase", "ladder", "--seed", str(seed)), 2)
        finally:
            restore()
        with open(os.path.join(self.tmp, f"run_b24_s{seed}.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["status"], "halted")

    def test_shuffle_k_parsing(self):
        self.assertIsNone(self.R.parse_shuffle_ks(None, 24))
        self.assertEqual(self.R.parse_shuffle_ks("16", 24), (16,))
        self.assertEqual(self.R.parse_shuffle_ks("20,8,12,16,16", 24), (8, 12, 16, 20))
        for bad in ("", "1,,2", "abc", "0", "35", "8,40"):
            with self.assertRaises(SystemExit) as cm:
                self.R.parse_shuffle_ks(bad, 24)
            self.assertEqual(cm.exception.code, 2, bad)

    def test_archive_moves_and_never_deletes(self):
        names = ("controls_b24_s9.json", "metrics_b24_s9.csv")
        for name in names:
            with open(os.path.join(self.tmp, name), "w") as fh:
                fh.write("x")
        folder = self.R.archive([os.path.join(self.tmp, n) for n in names], "test")
        self.assertTrue(all(os.path.exists(os.path.join(folder, n)) for n in names))
        self.assertFalse(any(os.path.exists(os.path.join(self.tmp, n)) for n in names))
        self.assertIsNone(self.R.archive([], "test"))

    def test_files_for_matches_exact_seed_only(self):
        for name in ("gates_b24_s2.json", "gates_b24_s20.json", "gates_b24_s20261128.json", "c2_b24_s2_k3.pt",
                     "gates_b24_s2.json.tmp"):
            open(os.path.join(self.tmp, name), "w").close()
        got = sorted(os.path.basename(f) for f in self.R.files_for(("gates_", "c2_"), 24, 2))
        self.assertEqual(got, ["c2_b24_s2_k3.pt", "gates_b24_s2.json"])
        got_tmp = sorted(os.path.basename(f) for f in self.R.files_for(("gates_",), 24, 2, include_tmp=True))
        self.assertEqual(got_tmp, ["gates_b24_s2.json", "gates_b24_s2.json.tmp"])


if __name__ == "__main__":
    unittest.main()
