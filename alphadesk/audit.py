"""Audit a finished backtest: a file of returns in, one verdict out.

The desk's 13 checks need the desk's own data. This module asks the questions
that can be asked of a backtest somebody already ran: a CSV of returns, an
equity curve, or just a Sharpe ratio and a length.

It trusts the file. A backtest that used tomorrow's prices looks perfect here;
rebuilding the idea on the desk's data (``/alphadesk:hypothesis``) is what
catches that.
"""

from __future__ import annotations

import math
import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import stats

LUCK_MAX = 0.05       # how often pure luck may look this good before we call it luck
DSR_MIN = 0.95        # deflated Sharpe, same as check 9
COST_BPS = 30.0       # a round trip at the desk's default cost
PBO_MAX = 0.5         # same as check 10
MIN_ROWS = 30
MIN_AFTER_CUTOFF = 60
GUESSES = (1, 10, 100, 1000)
MAX_COUNT = 10**9

EQUITY = re.compile(r"equity|balance|nav\b|portfolio|cum|capital|wealth", re.I)
RETURNS = re.compile(r"ret|pct|percent|%|change", re.I)
PNL = re.compile(r"pnl|p&l|p/l|profit|gain", re.I)
DATE = re.compile(r"date|time|day|stamp", re.I)


class AuditError(ValueError):
    """The file can't be read as a backtest. The message says what to pass instead."""


@dataclass
class Backtest:
    name: str
    returns: np.ndarray                  # one number per row, no gaps
    per_year: float
    kind: str = "returns"                # returns, equity or pnl
    dates: pd.DatetimeIndex | None = None
    variants: np.ndarray | None = None   # rows x versions
    notes: list = field(default_factory=list)


# ---------------------------------------------------------------- reading


def _is_value(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        pass
    try:
        return bool(re.search(r"[0-9]", s)) and pd.notna(pd.Timestamp(s))
    except ValueError:
        return False


def _read(path: Path) -> pd.DataFrame:
    head = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()[:5]
    sep = max(",;\t|", key=lambda s: sum(line.count(s) for line in head))
    opts = {"sep": sep, "decimal": "," if sep == ";" else ".", "encoding": "utf-8-sig", "encoding_errors": "replace"}
    try:
        df = pd.read_csv(path, **opts)
        if all(_is_value(str(c)) for c in df.columns):       # no header, the first row is already data
            df = pd.read_csv(path, header=None, **opts)
            df.columns = [f"column {n + 1}" for n in range(df.shape[1])]
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as e:
        raise AuditError(f"not a readable CSV: {e}") from None
    return df


def _dates(df: pd.DataFrame):
    for c in df.columns:
        x = df[c]
        if pd.api.types.is_numeric_dtype(x):
            m = x.median() if x.notna().any() else 0
            if DATE.search(str(c)) and m > 1e8:
                return c, pd.to_datetime(x, unit="ms" if m > 1e11 else "s", errors="coerce", utc=True)
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            d = pd.to_datetime(x, errors="coerce", utc=True)
        if d.notna().mean() > 0.9:
            return c, d
    return None, None


def _numbers(x: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(x):
        return x.astype(float)
    s = x.astype(str).str.strip()
    v = pd.to_numeric(s.str.replace(r"[%$,\s]", "", regex=True), errors="coerce")
    return v / 100 if s.str.contains("%").mean() > 0.5 else v


def _kind(name: str, x: np.ndarray) -> str:
    if EQUITY.search(name):
        return "equity"
    if RETURNS.search(name):
        return "returns"
    if PNL.search(name):
        return "pnl"
    return "equity" if (x > 0).all() else "returns"


def _to_returns(x: pd.Series, kind: str) -> pd.Series:
    if kind != "equity":
        return x
    if x.min() <= 0:                     # a cumulative return that starts at zero
        x = 1 + x
    if x.min() <= 0:
        raise AuditError("the equity column goes to zero or below. Pass --kind pnl if it holds profit per row")
    return x.pct_change()


def _per_year(dates: pd.DatetimeIndex) -> float:
    years = (dates[-1] - dates[0]).total_seconds() / (365.25 * 86400)
    if years <= 0:
        raise AuditError("every row has the same date")
    raw = (len(dates) - 1) / years
    for usual in (252, 365, 52, 12):
        if abs(raw / usual - 1) < 0.08:
            return float(usual)
    return raw


def load(path, column: str | None = None, kind: str | None = None, per_year: float | None = None,
         variants: bool = False) -> Backtest:
    """Read a CSV: one row per period (or per trade), an optional date column,
    and a column of returns, equity or profit. ``variants=True`` treats every
    numeric column as one version of the strategy."""
    path = Path(path)
    if not path.exists():
        raise AuditError(f"no such file: {path}")
    df = _read(path)
    dcol, dates = _dates(df)
    nums = {}
    for c in df.columns:
        if c == dcol:
            continue
        v = _numbers(df[c])
        if v.notna().mean() > 0.8:
            nums[str(c)] = v
    if not nums:
        raise AuditError("no column of numbers found")
    if dates is not None:
        keep = dates.notna()
        order = np.argsort(dates[keep].to_numpy(), kind="stable")
        dates = pd.DatetimeIndex(dates[keep].to_numpy()[order])
        nums = {k: v[keep].iloc[order].reset_index(drop=True) for k, v in nums.items()}

    notes = []
    if variants:
        names = list(nums)
        if len(names) < 2:
            raise AuditError("--variants needs one column per version, this file has one")
        R = pd.DataFrame({n: _to_returns(nums[n], kind or _kind(n, nums[n].dropna().to_numpy())) for n in names})
        ok = R.notna().all(axis=1).to_numpy()
        M = R[ok].to_numpy()
        srs = [stats.sharpe(M[:, j]) for j in range(M.shape[1])]
        best = int(np.nanargmax(srs))
        r, name, k = M[:, best], names[best], kind or "returns"
        notes.append(f"{len(names)} versions in the file, auditing the best one: {name}")
    else:
        M, k = None, "returns"
        if column is None:
            named = [n for rx in (RETURNS, EQUITY, PNL) for n in nums if rx.search(n)]
            if len(nums) > 1 and not named:
                raise AuditError("which column is the result? Pass --column with one of: " + ", ".join(nums))
            strat = [n for n in named if re.search(r"strat|port|net", n, re.I)]
            column = (strat or named or list(nums))[0]
        elif column not in nums:
            raise AuditError(f"no column of numbers called {column!r}. The file has: " + ", ".join(nums))
        x = nums[column]
        k = kind or _kind(column, x.dropna().to_numpy())
        if len(nums) > 1 or kind is None:
            notes.append(f"read {column!r} as {'an equity curve' if k == 'equity' else 'profit per row' if k == 'pnl' else 'returns'}")
        s = _to_returns(x, k)
        if k == "returns" and s.abs().median() > 0.2:
            s = s / 100
            notes.append("the numbers look like percent, divided by 100")
        ok = s.notna().to_numpy()
        r, name = s[ok].to_numpy(), column
    if dates is not None:
        dates = dates[ok]
    if len(r) < MIN_ROWS:
        raise AuditError(f"{len(r)} rows of results. Below {MIN_ROWS} there is nothing to audit")
    if per_year is None:
        if dates is None:
            per_year = 252.0
            notes.append("no dates in the file, so a row counts as 1 trading day. Pass --per-year if it isn't")
        else:
            per_year = _per_year(dates)
    return Backtest(name, r, float(per_year), k, dates, M, notes)


# --------------------------------------------------------------- the maths


def p_luck(sr: float, T: int, skew: float, kurt: float, tries: int) -> float:
    """Chance that the best of ``tries`` independent strategies with no edge
    shows a Sharpe (per period) at least this high on ``T`` rows."""
    one = 1 - stats.probabilistic_sr(sr, 0.0, T, skew, kurt)
    return float(-math.expm1(max(tries, 1) * math.log1p(-min(one, 1 - 1e-12))))


def max_tries(sr: float, T: int, skew: float = 0.0, kurt: float = 3.0) -> int:
    """How many versions could have been tried before luck becomes a fair
    explanation. 0 means it already is with a single try."""
    one = 1 - stats.probabilistic_sr(sr, 0.0, T, skew, kurt) if sr > 0 else 1.0
    if not one <= LUCK_MAX:
        return 0
    if one <= 0:
        return MAX_COUNT
    return min(MAX_COUNT, max(1, math.floor(math.log1p(-LUCK_MAX) / math.log1p(-one))))


def _pct(p: float) -> str:
    return "less than 1%" if p < 0.01 else "more than 99%" if p > 0.99 else f"{p:.0%}"


def _count(n: int) -> str:
    return "over a million tries" if n >= 10**6 else f"{n:,} {'try' if n == 1 else 'tries'}"


def audit(b: Backtest | None = None, tries: int | None = None, cutoff: str | None = None, trades: int | None = None,
          sharpe: float | None = None, years: float | None = None, per_year: float = 252.0) -> dict:
    """The verdict. Either a ``Backtest`` from ``load`` or two numbers: an
    annual Sharpe and the length in years."""
    checks, notes = [], []
    if tries is not None and tries < 1:
        raise AuditError("--tries counts the final version too, so it starts at 1")
    if b is not None:
        r, per_year = b.returns, b.per_year
        notes += b.notes
        T = len(r)
        d = stats.deflated_sr(r, 1)
        sr, skew, kurt = d["sr"], d["skew"], d["kurt"]
        if not np.isfinite(sr):
            raise AuditError("every row has the same result")
        if b.variants is not None:
            n_eff = max(1, round(stats.effective_n(b.variants)))
            tries = max(tries or 0, n_eff)
            notes.append(f"{b.variants.shape[1]} versions that behave like {n_eff} independent ones")
    else:
        if sharpe is None or years is None:
            raise AuditError("pass a CSV, or --sharpe and --years")
        T, r = int(round(years * per_year)), None
        if T < MIN_ROWS:
            raise AuditError(f"{T} rows of results. Below {MIN_ROWS} there is nothing to audit")
        sr, skew, kurt = sharpe / math.sqrt(per_year), 0.0, 3.0
        notes.append("no file, so the returns are taken as normal. Real ones have fatter tails, which makes this verdict too kind")
    ann = math.sqrt(per_year)
    out = {"rows": T, "years": T / per_year, "per_year": per_year, "sharpe": sr * ann, "tries": tries,
           "survives_tries": max_tries(sr, T, skew, kurt), "checks": checks, "notes": notes}

    def add(name, result, detail, **kw):
        checks.append({"name": name, "result": result, "detail": detail, **kw})

    if sr <= 0:
        add("profit", "fail", f"it loses money: Sharpe {sr * ann:.2f}")
        return {**out, "verdict": "it loses money", "ok": False}

    # 1 luck
    if tries is None:
        rows = {n: p_luck(sr, T, skew, kurt, n) for n in GUESSES}
        add("luck", "ask", "how many versions were tried before this one? How often pure luck looks this good: "
            + ", ".join(f"{_count(n)} {_pct(p)}" for n, p in rows.items()), by_tries=rows)
    else:
        p = p_luck(sr, T, skew, kurt, tries)
        sr0 = stats.expected_max_sr(tries, (1 + 0.5 * sr**2) / max(T - 1, 1))
        dsr = stats.probabilistic_sr(sr, sr0, T, skew, kurt)
        out["deflated_sharpe"] = dsr
        what = "with no edge at all it" if tries == 1 else f"if none of the {tries:,} had an edge, the best one"
        add("luck", "fail" if p > LUCK_MAX else "pass", f"{what} would still look this good {_pct(p)} of the time"
            + ("" if tries == 1 else f". Luck alone gets to Sharpe {sr0 * ann:.2f}"), p=p, luck_sharpe=sr0 * ann)
        if p <= LUCK_MAX:
            add("deflated Sharpe", "pass" if dsr >= DSR_MIN else "warn", f"{dsr:.2f}, the desk asks for {DSR_MIN}")

    # 2 length
    need = stats.min_track_record(sr, 0.0, skew, kurt) / per_year
    add("length", "pass" if need <= T / per_year else "fail",
        f"at this Sharpe it takes {need:.1f} years of results to tell it from zero, there are {T / per_year:.1f}")

    if r is not None:
        # 3 best rows
        k = max(5, math.ceil(0.01 * T))
        share = float(np.sort(r)[-k:].sum() / r.sum())
        what = f"the {k} best rows out of {T:,} made {share:.0%} of the profit"
        add("best rows", "pass" if share <= 0.5 else "warn", what if share < 1 else
            f"without the {k} best rows out of {T:,} there is no profit left")

        # 4 halves
        s1, s2 = (stats.sharpe(x) * ann for x in (r[: T // 2], r[T // 2:]))
        fine = s2 > 0 and s2 >= 0.5 * s1
        add("halves", "pass" if fine else "warn", f"Sharpe {s1:.2f} in the first half, {s2:.2f} in the second"
            + ("" if fine else ". It was fading before you found it" if s2 > 0 else ". The second half lost money"))

        # 5 after the model's cutoff
        if cutoff and b.dates is not None:
            try:
                c = pd.Timestamp(cutoff)
            except ValueError:
                raise AuditError(f"--cutoff should look like 2026-06-01, got {cutoff!r}") from None
            c = c if b.dates.tz is None else c.tz_localize(b.dates.tz)
            after = r[np.asarray(b.dates >= c)]
            before = r[np.asarray(b.dates < c)]
            if len(after) < MIN_AFTER_CUTOFF:
                add("after cutoff", "skip", f"{len(after)} rows after {cutoff}, too few to say anything. "
                    "Everything before that date the model may simply remember")
            else:
                sa, sb = stats.sharpe(after) * ann, (stats.sharpe(before) * ann if len(before) >= MIN_ROWS else float("nan"))
                add("after cutoff", "pass" if sa > 0 else "warn",
                    f"Sharpe {sb:.2f} before the model's cutoff, {sa:.2f} after it ({len(after)} rows)"
                    + ("" if sa > 0 else ". It may have been remembering"))

        # 6 costs
        if trades and b.kind != "pnl":
            per = float(r.sum()) / trades * 1e4
            add("cost", "pass" if per > COST_BPS else "warn",
                f"{per:.0f} bps of profit per round trip. If fees and slippage aren't in the file yet, the desk would charge {COST_BPS:.0f}")

        # 7 many versions
        if b.variants is not None and b.variants.shape[1] >= 4:
            p = stats.pbo_cscv(b.variants)["pbo"]
            if np.isfinite(p):
                add("picking the best", "pass" if p <= PBO_MAX else "fail",
                    f"pick the best version on half of the data and it lands in the bottom half on the rest {p:.0%} of the time", pbo=p)

    results = {c["result"] for c in checks}
    if "fail" in results:
        luck = any(c["result"] == "fail" and c["name"] in ("luck", "length") for c in checks)
        verdict, ok = ("luck can explain this" if luck else "the best version was picked, not found"), False
    elif "ask" in results:
        n = out["survives_tries"]
        verdict = f"depends on 1 number: it holds up to {_count(n)}, after that luck can explain it"
        ok = None
    elif "warn" in results:
        verdict, ok = "luck alone doesn't explain it, look at the warnings", True
    else:
        verdict, ok = "nothing here kills it. That isn't proof that it makes money", True
    return {**out, "verdict": verdict, "ok": ok}


def lucky(path="lucky.csv", seed: int = 7) -> Path:
    """Write the best of 1,000 random strategies, one year each: a fake winner to try the audit on."""
    rng = np.random.default_rng(seed)
    R = rng.normal(0, 0.01, (252, 1000))
    best = int(np.argmax([stats.sharpe(R[:, j]) for j in range(R.shape[1])]))
    days = pd.bdate_range("2025-01-02", periods=252)
    out = Path(path)
    pd.DataFrame({"date": days.strftime("%Y-%m-%d"), "return": np.round(R[:, best], 6)}).to_csv(out, index=False)
    return out
