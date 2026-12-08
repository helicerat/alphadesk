# fund desk

A small hedge fund desk for Claude Code, built from pieces of 5 open-source trading repos and wired under one harness. Research can be done by a model. Whether anything trades is decided by plain code and by you.

![the desk after a real run](desk.png)

## What each piece does

| Seat | Built from | How it is used here | License |
|---|---|---|---|
| factor library | microsoft/qlib | the 158 Alpha158 field strings, evaluated by a small backward-only expression engine (`qlib_expr.py`, VWAP left out) | MIT |
| idea loop | microsoft/RD-Agent | the loop, rebuilt: Claude reads the judge's verdicts and writes new factors in Qlib syntax (`run_rdagent.py`) | idea only, no code copied |
| research | TauricResearch/TradingAgents | its 4 analyst briefs, vendored as text, for a research note on 1 stock (`run_research.py`) | Apache-2.0 |
| gate | HKUDS/Vibe-Trading | its research to paper split, rebuilt as 3 keys that all must turn (`risk_gate.py`) | idea only, no code copied |
| risk core | freqtrade/freqtrade | StoplossGuard, MaxDrawdown and CooldownPeriod, re-implemented from its docs (`risk_gate.py`) | idea only, no code copied |

## The harness

- **The judge** (`judge.py`) scores every idea on the first 70% of days: rank IC against the next day's return, long the 6 strongest names and short the 6 weakest, 10 bps on turnover, then the same at 2x fees and on the next 15% of days.
- **The bar rises with every try.** It starts at t 3 and goes up with the number of ideas tested (Bonferroni, 5% two-sided). The log is append-only, so the count stays honest.
- **The last 15% of days are locked.** No script here reads them.
- **The future does not compile.** `Ref(x, -1)` raises before any number is computed.
- **3 keys or nothing.** An order needs a signal the judge passed, a clear risk core, and your signature. `python sign.py NAME` signs, and `.claude/settings.json` denies Claude that command and any edit to the judge, the gate, the log and the approvals.

## Run it

```bash
pip install -r requirements.txt
python run_desk.py              # all 157 Qlib factors + the 5 saved AI ideas, the guard, the gate
python run_rdagent.py           # ask Claude for 5 new factors (uses the claude CLI)
python run_research.py NVDA     # 4-analyst research note on any ticker (uses the claude CLI)
```

Data is Yahoo's free daily chart API for 30 large US stocks, 5 years, cached for a day.

## The run in the picture

162 ideas: all 157 Qlib factors and 5 that Claude wrote after reading why those failed. 0 passed. The closest was VMA60 at t 2.25 when the bar stood at 3.61. The gate allowed 0 orders.

That is a harsh setup on purpose: 30 of the most traded stocks, next-day returns, fees on. Alpha158 is meant as input features for a model, not as 158 standalone strategies, so read the result as a test of the harness, not of Qlib.

Not investment advice. Not affiliated with any project named here.
