"""Step 1: every Alpha158 factor from Qlib goes through the judge, in order."""
import os, time
import pandas as pd
from data import panel
from qlib_expr import evaluate, alpha158_fields
from judge import judge, LOG

P = panel()
F = {k: pd.DataFrame({s: d[k] for s, d in P.items()}) for k in ["open", "high", "low", "close", "volume"]}
if os.path.exists(LOG):
    os.remove(LOG)
fields, names = alpha158_fields()
t0 = time.time()
for expr, name in zip(fields, names):
    fac = evaluate(expr, F)
    r = judge(name, fac, F["close"], "qlib/alpha158")
    if r["verdict"] == "passed" or r["n"] % 25 == 0:
        print(r)
print(len(fields), "factors in", round(time.time() - t0), "s")
