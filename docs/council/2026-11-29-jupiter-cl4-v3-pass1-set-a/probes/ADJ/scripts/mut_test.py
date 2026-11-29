"""Probe copy only: run test_all_reuses_controls_with_one_verified_under_lock_read with the real _passed."""
import sys

src, dst = sys.argv[1], sys.argv[2]
lines = open(src, encoding="utf-8", newline="").read().split("\n")
start = next(i for i, l in enumerate(lines) if "def test_all_reuses_controls_with_one_verified_under_lock_read" in l)
i_pass = next(i for i in range(start, start + 20) if 'patch.object(self.R, "_passed", return_value=True):' in lines[i])
i_ladder = i_pass - 1
assert 'patch.object(self.R, "phase_ladder", return_value=None), \\' in lines[i_ladder], lines[i_ladder]
lines[i_ladder] = lines[i_ladder].replace("return_value=None), \\", "return_value=None):")
del lines[i_pass]
i_plan = next(i for i in range(start, start + 20) if lines[i].strip().startswith("plan_reads = "))
indent = lines[i_plan][: len(lines[i_plan]) - len(lines[i_plan].lstrip())]
lines.insert(i_plan + 1, indent + 'print("ADJ_ALL_READS", control_reads, flush=True)')
lines.insert(i_plan + 2, indent + 'print("ADJ_PLAN_READS", len(plan_reads), flush=True)')
open(dst, "w", encoding="utf-8", newline="").write("\n".join(lines))
print("mutated test")
