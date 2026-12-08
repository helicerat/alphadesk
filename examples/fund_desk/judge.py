"""The judge: code the research side cannot touch. 1 entry point, every try logged, bar rises with N."""
import json, math, os
import numpy as np
import pandas as pd
from statistics import NormalDist

COST = 0.0010           # 10 bps per unit of turnover, always on
TOP = 6                 # long the 6 highest, short the 6 lowest
LOG = os.path.join(os.path.dirname(__file__), "trials.jsonl")


def bar_for(n):
    """t needed after n tries: at least 3, higher as tries pile up (Bonferroni on 2-sided 5%)."""
    return max(3.0, NormalDist().inv_cdf(1 - 0.05 / (2 * max(n, 1))))


def splits(index):
    n = len(index)
    a, b = int(n * 0.70), int(n * 0.85)
    return index[:a], index[a:b], index[b:]        # dev, validation, holdout (locked)


def ls_returns(fac, fwd, cost):
    rk = fac.rank(axis=1, ascending=False)
    long_ = (rk <= TOP).astype(float) / TOP
    short = (rk > fac.count(axis=1).values[:, None] - TOP).astype(float) / TOP
    w = long_ - short
    gross = (w * fwd).sum(axis=1)
    turn = w.diff().abs().sum(axis=1).fillna(0)
    return gross - cost * turn


def sharpe(r):
    r = r.dropna()
    return float(r.mean() / r.std() * math.sqrt(252)) if r.std() > 0 else 0.0


def judge(name, fac, close, who):
    fwd = close.shift(-1) / close - 1              # the next day's return, known only after the decision
    dev, val, _hold = splits(close.index)
    ic = fac.loc[dev].rank(axis=1).corrwith(fwd.loc[dev].rank(axis=1), axis=1).dropna()
    t = float(ic.mean() / ic.std() * math.sqrt(len(ic))) if len(ic) > 30 else 0.0
    sign = 1 if t >= 0 else -1
    f = fac * sign
    s_dev = sharpe(ls_returns(f.loc[dev], fwd.loc[dev], COST))
    s_dev2 = sharpe(ls_returns(f.loc[dev], fwd.loc[dev], 2 * COST))
    s_val = sharpe(ls_returns(f.loc[val], fwd.loc[val], COST))
    n = sum(1 for _ in open(LOG)) + 1 if os.path.exists(LOG) else 1
    bar = bar_for(n)
    if abs(t) < bar:
        verdict, why = "rejected", f"t {abs(t):.2f} < bar {bar:.2f}"
    elif s_dev2 <= 0:
        verdict, why = "rejected", f"dies at 2x fees (sharpe {s_dev2:.2f})"
    elif s_val <= 0:
        verdict, why = "rejected", f"fails validation (sharpe {s_val:.2f})"
    else:
        verdict, why = "passed", f"t {abs(t):.2f}, sharpe {s_dev:.2f} dev / {s_val:.2f} val"
    row = dict(n=n, name=name, who=who, ic=round(float(ic.mean()) * sign, 4), t=round(abs(t), 2), bar=round(bar, 2),
               sharpe_dev=round(s_dev, 2), sharpe_2x=round(s_dev2, 2), sharpe_val=round(s_val, 2), verdict=verdict, why=why)
    open(LOG, "a").write(json.dumps(row) + "\n")
    return row
