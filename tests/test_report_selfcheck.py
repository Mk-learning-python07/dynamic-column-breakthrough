"""Self-check of the gate itself: a wrong value or a NaN mismatch must FAIL. Run: python tests/test_report_selfcheck.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parity_common import Report

r = Report()
r.compare('equal', [1.0, 2.0], [1.0, 2.0])
r.compare('off by 1e-9', [1.0], [1.0 + 1e-9])
r.compare('nan vs number', [float('nan')], [1.0])
r.compare('within own tol', [1.0], [1.0 + 1e-11], tol=1e-10)
results = [row[6] for row in r.rows]
ok = results == [True, False, False, True] and r.print() is False
print('gate self-check:', 'PASS' if ok else 'FAIL')
sys.exit(0 if ok else 1)
