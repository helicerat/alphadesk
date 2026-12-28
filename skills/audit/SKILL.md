---
name: audit
description: Check a backtest that already exists - a CSV of returns or trades, an equity curve, or just a Sharpe ratio - and say whether luck can explain it. Use when the user shows a backtest, a strategy result or an equity curve and asks if it is good, real or worth trading, and before you call any backtest promising, strong or profitable yourself.
---

# Audit a backtest

You don't judge the backtest. `alphadesk audit` does, and you repeat its verdict.

## 1. Ask one question first

**How many versions were tried before this one?** Everything counts: parameters, indicators, assets, timeframes, a filter added after a bad run. Versions you tried yourself in this session count too, so add them up from the session and say the number.

If the user doesn't know, run it without `--tries`. The command then prints how many tries the result can survive.

## 2. Run it

    alphadesk audit backtest.csv --tries 40

- **the file**: a CSV with one row per day (or per trade) and a column of returns, equity or profit. If there is code and no file, run the code and save its results as they are
- `--cutoff YYYY-MM-DD`: your own training cutoff. Pass it when an AI came up with the idea, leave it out when the user did
- `--trades 120`: the number of round trips, if known
- `--variants`: when the file has one column per version they tried
- **no file at all**: `alphadesk audit --sharpe 1.8 --years 3 --tries 40`

If the command says it can't read the file, it also says what to pass. If it doesn't know `audit`, the package is older than 0.2: update it.

## 3. Report

Three lines at most: the verdict in the command's own words, the check that hurt the most, and how many tries the result survives.

## Rules

- Never soften the verdict. Never add "promising", "strong" or "solid" to it.
- Never change the file, the period or the number of tries to get a better one. If the user asks for that, say what it does to the result.
- The audit trusts the file. If the backtest could have used the future (fills on the same bar, revised numbers, today's index members), say so and offer `/alphadesk:hypothesis`, which rebuilds the idea on the desk's data.
