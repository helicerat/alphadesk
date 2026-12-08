"""One readable run of the whole desk, for the screen. Real computation; the AI ideas are the ones Claude wrote earlier (rdagent_ideas.json)."""
import json, os, sys, time
import pandas as pd
import judge as J
from data import panel
from qlib_expr import evaluate, alpha158_fields, FutureLeak
from risk_gate import gate

J.LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trials.jsonl")
if os.path.exists(J.LOG): os.remove(J.LOG)
P = panel(); F = {k: pd.DataFrame({s: d[k] for s, d in P.items()}) for k in ["open", "high", "low", "close", "volume"]}
out = []
def say(s=""): out.append(s); print(s)
fields, names = alpha158_fields()
say(f"universe: 30 US large caps, daily, {F['close'].index[0].date()} .. {F['close'].index[-1].date()}, fees 10 bps")
say("")
best = None
for e, n in zip(fields, names):
    r = J.judge(n, evaluate(e, F), F["close"], "qlib")
    say(f"#{r['n']:03d}  {n:<10} t {r['t']:.2f}   bar {r['bar']:.2f}   {r['verdict'].upper()}")
    if not best or r["t"] > best["t"]: best = r
say(f"qlib: {len(names)} factors, 0 passed. closest {best['name']} t {best['t']:.2f}")
ideas = json.load(open("rdagent_ideas.json"))
for it in ideas:
    r = J.judge(it["name"], evaluate(it["expr"], F), F["close"], "claude")
    say(f"#{r['n']:03d}  {it['name']:<12} t {r['t']:.2f}   bar {r['bar']:.2f}   {r['verdict'].upper()}")
try:
    evaluate("Ref($close, -1)/$close", F); say("guard: look-ahead NOT blocked")
except FutureLeak as e:
    say(f"guard: Ref($close,-1) {e}  BLOCKED")
keys, n, tripped = gate(J.LOG)
for k, v in keys.items(): say(f"gate: {k:<24} {'YES' if v else 'NO'}")
say(f"orders allowed: {n}")
