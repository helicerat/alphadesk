import json
import math

import numpy as np
import pandas as pd
import pytest

from alphadesk import audit as au
from alphadesk.cli import main


def write(tmp_path, name="bt.csv", **cols):
    p = tmp_path / name
    pd.DataFrame(cols).to_csv(p, index=False)
    return p


def noise(seed=0, n=756, sharpe=0.0):
    r = np.random.default_rng(seed).normal(0, 0.01, n)
    return (r - r.mean()) + sharpe / math.sqrt(252) * r.std(ddof=1)


DAYS = pd.bdate_range("2023-01-02", periods=756).strftime("%Y-%m-%d")


def test_the_best_of_1000_noise_strategies_is_called_luck(tmp_path):
    p = au.lucky(tmp_path / "lucky.csv")
    v = au.audit(au.load(p), tries=1000)
    assert v["sharpe"] > 3.4 and v["ok"] is False and v["verdict"] == "luck can explain this"
    assert au.audit(au.load(p))["ok"] is None                    # tries unknown: it asks instead of judging


def test_a_long_strong_record_survives_many_tries(tmp_path):
    days = pd.bdate_range("2010-01-04", periods=2520).strftime("%Y-%m-%d")
    p = write(tmp_path, date=days, ret=noise(3, 2520, 2.0))
    v = au.audit(au.load(p), tries=200)
    assert v["ok"] is True and v["survives_tries"] > 10_000


def test_luck_matches_a_simulation():
    rng = np.random.default_rng(5)
    T, n, sr = 252, 20, 2.2
    hits = 0
    for _ in range(1500):
        X = rng.normal(0, 1, (T, n))
        hits += (X.mean(0) / X.std(0, ddof=1)).max() * math.sqrt(252) >= sr
    assert abs(hits / 1500 - au.p_luck(sr / math.sqrt(252), T, 0, 3, n)) < 0.04


def test_max_tries_sits_on_the_bar():
    sr, T = 1.8 / math.sqrt(252), 756
    n = au.max_tries(sr, T)
    assert au.p_luck(sr, T, 0, 3, n) <= au.LUCK_MAX < au.p_luck(sr, T, 0, 3, n + 1)
    assert au.max_tries(0.2 / math.sqrt(252), T) == 0 and au.max_tries(-0.1, T) == 0


def test_returns_equity_profit_and_percent_give_the_same_sharpe(tmp_path):
    r = noise(1, 756, 1.5)
    want = au.audit(au.load(write(tmp_path, "a.csv", date=DAYS, strategy_return=r)), tries=1)["sharpe"]
    eq = np.r_[100.0, 100 * np.cumprod(1 + r)]
    days = pd.bdate_range("2022-12-30", periods=757).strftime("%Y-%m-%d")
    files = [write(tmp_path, "b.csv", Date=days, Equity=eq),
             write(tmp_path, "c.csv", date=DAYS, pnl=r * 5000),
             write(tmp_path, "d.csv", date=DAYS, ret=[f"{x * 100:.6f}%" for x in r]),
             write(tmp_path, "e.csv", date=DAYS[::-1], ret=r[::-1])]
    for f in files:
        assert au.audit(au.load(f), tries=1)["sharpe"] == pytest.approx(want, abs=0.02), f.name


def test_files_without_dates_or_header(tmp_path):
    p = tmp_path / "raw.csv"
    p.write_text("\n".join(f"{x:.6f}" for x in noise(2, 300, 1.0)), encoding="utf-8")
    b = au.load(p)
    assert len(b.returns) == 300 and b.per_year == 252 and any("no dates" in n for n in b.notes)


def test_separators_are_not_guessed_from_the_digits(tmp_path):
    r = noise(6, 300, 1.0)
    one = au.load(write(tmp_path, "one.csv", ret=r))
    assert np.allclose(one.returns, r)
    p = tmp_path / "eu.csv"
    p.write_text("date;return\n" + "\n".join(f"{d};{x:.8f}".replace(".", ",") for d, x in zip(DAYS, r)), encoding="utf-8")
    assert np.allclose(au.load(p).returns, r, atol=1e-7)
    p = tmp_path / "bare.csv"
    p.write_text("\n".join(f"{d},{x:.8f}" for d, x in zip(DAYS, r)), encoding="utf-8")
    b = au.load(p)
    assert len(b.returns) == 300 and b.per_year == 252
    p = tmp_path / "unix.csv"
    p.write_text("timestamp,equity\n" + "\n".join(f"{1700000000 + 3600 * n},{e:.4f}" for n, e in enumerate(1000 * np.cumprod(1 + r))), encoding="utf-8")
    assert au.load(p).per_year == pytest.approx(8766, rel=0.01)


def test_it_asks_when_it_cannot_tell_the_column(tmp_path):
    p = write(tmp_path, date=DAYS, open=100 + noise(1), close=100 + noise(2))
    with pytest.raises(au.AuditError, match="--column"):
        au.load(p)
    with pytest.raises(au.AuditError, match="2026-06-01"):
        au.audit(au.load(p, column="close", kind="returns"), tries=1, cutoff="last summer")
    with pytest.raises(au.AuditError, match="Below 30"):
        au.load(write(tmp_path, "short.csv", ret=noise(1, 10)))


def test_warnings_for_a_few_lucky_days_a_dead_half_and_the_cutoff(tmp_path):
    r = noise(4, 756, 0.0)
    r[:378] += 0.0025
    r[378:] -= 0.0004
    v = au.audit(au.load(write(tmp_path, date=DAYS, ret=r)), tries=1, cutoff="2024-09-01", trades=2000)
    by = {c["name"]: c["result"] for c in v["checks"]}
    assert by["halves"] == "warn" and by["after cutoff"] == "warn" and by["cost"] == "warn"
    spike = np.full(300, -0.0001)
    spike[::60] = 0.05
    assert {c["name"]: c["result"] for c in au.audit(au.load(write(tmp_path, "s.csv", ret=spike)), tries=1)["checks"]}["best rows"] == "warn"


def test_a_file_with_every_version(tmp_path):
    cols = {f"v{i}": noise(100 + i) + np.random.default_rng(i).normal(0, 0.0004) for i in range(30)}
    v = au.audit(au.load(write(tmp_path, date=DAYS, **cols), variants=True))
    assert v["tries"] >= 20 and any(c["name"] == "picking the best" for c in v["checks"])


def test_command_line(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["audit", "--example"]) == 0
    assert "luck can explain this" in capsys.readouterr().out
    assert main(["audit", "--sharpe", "1.8", "--years", "3", "--tries", "200", "--json"]) == 0
    v = json.loads(capsys.readouterr().out)
    assert v["ok"] is False and 40 < v["survives_tries"] < 70
    assert main(["audit", "nothing.csv"]) == 1
    assert "no such file" in capsys.readouterr().err
