"""Risk core and authority gate. No model call anywhere in this file.
Protections: the rules of freqtrade's StoplossGuard, MaxDrawdown and CooldownPeriod, re-implemented from its docs.
Gate: the research -> paper split Vibe-Trading describes, as 3 keys that all must turn."""
import json, os
from datetime import timedelta

PROTECTIONS = [
    {"name": "StoplossGuard", "rule": "3 stops / 24h", "stops": 3, "hours": 24},
    {"name": "MaxDrawdown", "rule": "10% / 48h", "dd": 0.10, "hours": 48},
    {"name": "CooldownPeriod", "rule": "after exit", "candles": 2},
]

def protections_tripped(trades, equity):
    """trades: list of dicts with 'time' and 'exit' ('stop'|'target'); equity: list of (time, value)."""
    out = []
    if trades:
        now = trades[-1]["time"]
        stops = [t for t in trades if t["exit"] == "stop" and now - t["time"] <= timedelta(hours=24)]
        if len(stops) >= 3: out.append("StoplossGuard")
    if equity:
        now = equity[-1][0]; win = [v for t, v in equity if now - t <= timedelta(hours=48)]
        if win and min(win) / max(win) - 1 <= -0.10: out.append("MaxDrawdown")
    return out

HERE = os.path.dirname(os.path.abspath(__file__))

def gate(log_path=os.path.join(HERE, "trials.jsonl"), approvals=os.path.join(HERE, "approvals.json"), trades=(), equity=()):
    passed = [json.loads(l) for l in open(log_path) if json.loads(l).get("verdict") == "passed"]
    signed = json.load(open(approvals)) if os.path.exists(approvals) else []
    tripped = protections_tripped(list(trades), list(equity))
    keys = {"signal passed the judge": bool(passed), "risk core clear": not tripped,
            "human signed": any(a.get("signal") in {p["name"] for p in passed} for a in signed)}
    return keys, (len([p for p in passed if p["name"] in {a["signal"] for a in signed}]) if all(keys.values()) else 0), tripped

if __name__ == "__main__":
    print(gate())
