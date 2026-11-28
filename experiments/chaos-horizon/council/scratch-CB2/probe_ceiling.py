import sys
sys.path.insert(0, "C:/Fidelity/experiments/chaos-horizon/harness")
import numpy as np
import chaos_bayes as cb
b = 24
N = 1 << b
# exact expected Bayes accuracy over all cells, weighted by the cell's probability under phi ~ U[0, 1/2)
for k in (16, 34, 44):
    acc = 0.0
    tot_w = 0.0
    for start in range(0, N + 1, 1 << 20):
        m = np.arange(start, min(start + (1 << 20), N + 1), dtype=np.int64)
        _, post = cb.bayes_predict(m, b, k)
        # cell probability under phi ~ U[0, 1/2): (phi(hi) - phi(lo)) / 0.5
        step = 2.0 ** -b
        lo = cb._phi_of_x(m * step - step / 2)
        hi = cb._phi_of_x(m * step + step / 2)
        w = (hi - lo) / 0.5
        acc += float(np.sum(w * np.maximum(post, 1 - post)))
        tot_w += float(np.sum(w))
    print("k=%d exact Bayes ceiling = %.6f  (weight sum %.9f)" % (k, acc / tot_w, tot_w))
