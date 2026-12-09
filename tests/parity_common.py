"""Shared comparison helpers for the C-vs-Python parity tests."""
import numpy as np


def ulp_diff(a, b):
    a = np.asarray(a, dtype=np.float64).ravel()
    b = np.asarray(b, dtype=np.float64).ravel()
    ia, ib = a.view(np.int64), b.view(np.int64)
    ia = np.where(ia < 0, np.int64(-0x8000000000000000) - ia, ia)
    ib = np.where(ib < 0, np.int64(-0x8000000000000000) - ib, ib)
    return np.abs(ia - ib)


class Report:
    def __init__(self, rel_tol=1e-12):
        self.rel_tol = rel_tol
        self.rows = []

    def compare(self, label, py, cc, tol=None):
        tol = self.rel_tol if tol is None else tol
        py = np.asarray(py, dtype=np.float64).ravel()
        cc = np.asarray(cc, dtype=np.float64).ravel()
        n = py.size
        nan_py, nan_c = np.isnan(py), np.isnan(cc)
        nan_ok = bool(np.array_equal(nan_py, nan_c))
        m = ~(nan_py | nan_c)
        exact = int(np.sum(py[m] == cc[m]) + np.sum(nan_py & nan_c))
        inf_ok = bool(np.array_equal(np.isinf(py[m]), np.isinf(cc[m])))
        f = m & np.isfinite(py) & np.isfinite(cc)
        if f.any():
            scale = np.maximum(np.abs(py[f]), 1e-300)
            rel = float(np.max(np.abs(py[f] - cc[f]) / scale))
            ulp = int(np.max(ulp_diff(py[f], cc[f])))
        else:
            rel, ulp = 0.0, 0
        ok = nan_ok and inf_ok and rel <= tol
        self.rows.append((label, n, exact, ulp, rel, nan_ok and inf_ok, ok, tol))
        return ok

    def print(self):
        print(f"{'function':<44}{'n':>8}{'exact':>9}{'max ulp':>9}{'max rel':>11}{'tol':>9}  nan/inf  result")
        for label, n, exact, ulp, rel, special, ok, tol in self.rows:
            print(f"{label:<44}{n:>8}{exact:>9}{ulp:>9}{rel:>11.2e}{tol:>9.0e}  {'same' if special else 'DIFF':<7}  {'PASS' if ok else 'FAIL'}")
        bad = [r for r in self.rows if not r[6]]
        over = sum(1 for r in self.rows if r[4] > self.rel_tol and r[6])
        print(f"\n{len(self.rows) - len(bad)}/{len(self.rows)} passed (default rel tol {self.rel_tol:g}; {over} rows above it but within their own tol)")
        return not bad
