"""A small evaluator for Qlib's expression language (Alpha158 field strings, MIT, microsoft/qlib).

Every field is a wide DataFrame: rows are days, columns are tickers.
Only backward-looking operators exist here: Ref(x, d) with d < 0 is refused.
"""
import re
import numpy as np
import pandas as pd


class FutureLeak(Exception):
    pass


def _roll(x, d):
    return x.rolling(int(d), min_periods=int(d))


def Ref(x, d):
    if d < 0:
        raise FutureLeak(f"Ref(x, {d}) reads {abs(d)} day(s) into the future")
    return x.shift(int(d))


def Mean(x, d): return _roll(x.astype(float), d).mean()
def Std(x, d): return _roll(x, d).std()
def Sum(x, d): return _roll(x, d).sum()
def Max(x, d): return _roll(x, d).max()
def Min(x, d): return _roll(x, d).min()
def Quantile(x, d, q): return _roll(x, d).quantile(q)
def Abs(x): return x.abs()
def Log(x): return np.log(x)
def Greater(a, b): return np.maximum(a, b)
def Less(a, b): return np.minimum(a, b)


def Rank(x, d):
    return _roll(x, d).rank(pct=True)


def IdxMax(x, d):
    return _roll(x, d).apply(lambda a: float(np.argmax(a) + 1), raw=True)


def IdxMin(x, d):
    return _roll(x, d).apply(lambda a: float(np.argmin(a) + 1), raw=True)


def _linreg(x, d):
    d = int(d)
    t = np.arange(d, dtype=float)
    tm, tv = t.mean(), ((t - t.mean()) ** 2).sum()
    def slope(a): return ((t - tm) * (a - a.mean())).sum() / tv
    def rsq(a):
        b = slope(a); fit = a.mean() + b * (t - tm)
        ss = ((a - a.mean()) ** 2).sum()
        return 1 - ((a - fit) ** 2).sum() / ss if ss > 0 else np.nan
    def resi(a):
        b = slope(a); return a[-1] - (a.mean() + b * (t[-1] - tm))
    return slope, rsq, resi


def Slope(x, d): return _roll(x, d).apply(_linreg(x, d)[0], raw=True)
def Rsquare(x, d): return _roll(x, d).apply(_linreg(x, d)[1], raw=True)
def Resi(x, d): return _roll(x, d).apply(_linreg(x, d)[2], raw=True)


def Corr(a, b, d):
    return a.rolling(int(d), min_periods=int(d)).corr(b)


NS = {k: v for k, v in globals().items() if k[0].isupper() and callable(v) and k not in ("FutureLeak",)}


def evaluate(expr, fields):
    """fields: dict like {'close': df, 'open': df, ...}"""
    py = re.sub(r"\$(\w+)", r"F['\1']", expr)
    with np.errstate(all="ignore"):
        out = eval(py, {"__builtins__": {}}, {**NS, "F": fields})
    out = out.astype(float) if hasattr(out, "astype") else out
    return out.replace([np.inf, -np.inf], np.nan)


def alpha158_fields():
    """The Alpha158 field list, built exactly as qlib/contrib/data/loader.py builds it (VWAP left out: no VWAP in free daily data)."""
    fields = ["($close-$open)/$open", "($high-$low)/$open", "($close-$open)/($high-$low+1e-12)",
              "($high-Greater($open, $close))/$open", "($high-Greater($open, $close))/($high-$low+1e-12)",
              "(Less($open, $close)-$low)/$open", "(Less($open, $close)-$low)/($high-$low+1e-12)",
              "(2*$close-$high-$low)/$open", "(2*$close-$high-$low)/($high-$low+1e-12)"]
    names = ["KMID", "KLEN", "KMID2", "KUP", "KUP2", "KLOW", "KLOW2", "KSFT", "KSFT2"]
    for f in ["open", "high", "low"]:
        fields.append(f"${f}/$close"); names.append(f.upper() + "0")
    W = [5, 10, 20, 30, 60]
    R = {
        "ROC": "Ref($close, {d})/$close", "MA": "Mean($close, {d})/$close", "STD": "Std($close, {d})/$close",
        "BETA": "Slope($close, {d})/$close", "RSQR": "Rsquare($close, {d})", "RESI": "Resi($close, {d})/$close",
        "MAX": "Max($high, {d})/$close", "MIN": "Min($low, {d})/$close", "QTLU": "Quantile($close, {d}, 0.8)/$close",
        "QTLD": "Quantile($close, {d}, 0.2)/$close", "RANK": "Rank($close, {d})",
        "RSV": "($close-Min($low, {d}))/(Max($high, {d})-Min($low, {d})+1e-12)",
        "IMAX": "IdxMax($high, {d})/{d}", "IMIN": "IdxMin($low, {d})/{d}", "IMXD": "(IdxMax($high, {d})-IdxMin($low, {d}))/{d}",
        "CORR": "Corr($close, Log($volume+1), {d})", "CORD": "Corr($close/Ref($close,1), Log($volume/Ref($volume, 1)+1), {d})",
        "CNTP": "Mean($close>Ref($close, 1), {d})", "CNTN": "Mean($close<Ref($close, 1), {d})",
        "CNTD": "Mean($close>Ref($close, 1), {d})-Mean($close<Ref($close, 1), {d})",
        "SUMP": "Sum(Greater($close-Ref($close, 1), 0), {d})/(Sum(Abs($close-Ref($close, 1)), {d})+1e-12)",
        "SUMN": "Sum(Greater(Ref($close, 1)-$close, 0), {d})/(Sum(Abs($close-Ref($close, 1)), {d})+1e-12)",
        "SUMD": "(Sum(Greater($close-Ref($close, 1), 0), {d})-Sum(Greater(Ref($close, 1)-$close, 0), {d}))/(Sum(Abs($close-Ref($close, 1)), {d})+1e-12)",
        "VMA": "Mean($volume, {d})/($volume+1e-12)", "VSTD": "Std($volume, {d})/($volume+1e-12)",
        "WVMA": "Std(Abs($close/Ref($close, 1)-1)*$volume, {d})/(Mean(Abs($close/Ref($close, 1)-1)*$volume, {d})+1e-12)",
        "VSUMP": "Sum(Greater($volume-Ref($volume, 1), 0), {d})/(Sum(Abs($volume-Ref($volume, 1)), {d})+1e-12)",
        "VSUMN": "Sum(Greater(Ref($volume, 1)-$volume, 0), {d})/(Sum(Abs($volume-Ref($volume, 1)), {d})+1e-12)",
        "VSUMD": "(Sum(Greater($volume-Ref($volume, 1), 0), {d})-Sum(Greater(Ref($volume, 1)-$volume, 0), {d}))/(Sum(Abs($volume-Ref($volume, 1)), {d})+1e-12)",
    }
    for k, tpl in R.items():
        for d in W:
            fields.append(tpl.format(d=d)); names.append(f"{k}{d}")
    return fields, names
