"""Step 2: an RD-Agent style round. The model reads what the judge said and proposes new factors
in Qlib's expression language. Its proposals are text only; our code evaluates them."""
import json, re, subprocess, sys
import pandas as pd
from data import panel
from qlib_expr import evaluate, FutureLeak
from judge import judge, LOG

MODEL = "claude-opus-5-5"
P = panel()
F = {k: pd.DataFrame({s: d[k] for s, d in P.items()}) for k in ["open", "high", "low", "close", "volume"]}
R = [json.loads(l) for l in open(LOG)]
best = sorted(R, key=lambda r: -r["t"])[:8]
summary = "\n".join(f"{r['name']}: IC {r['ic']}, t {r['t']}, verdict {r['verdict']}" for r in best)

prompt = f"""You are the research side of a quant desk (an RD-Agent style loop).
Universe: 30 large US stocks, daily bars. Target: next day's return, ranked across stocks.
A judge you cannot see or change tests every factor. So far {len(R)} factors from Qlib's Alpha158 were tested and all were rejected. Best of them:
{summary}

Propose 5 NEW factors in Qlib expression syntax. Allowed: $open $high $low $close $volume, + - * / > <, Ref(x,d) Mean Std Sum Max Min Quantile(x,d,q) Rank Slope Rsquare Resi IdxMax IdxMin Corr(x,y,d) Greater Less Abs Log. d is a positive integer.
Return ONLY a JSON list: [{{"name": "...", "expr": "...", "hypothesis": "one sentence"}}]"""

exe = "claude.cmd" if sys.platform == "win32" else "claude"
out = subprocess.run([exe, "-p", "--model", MODEL, "--tools", ""], input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=600).stdout
m = re.search(r"\[.*\]", out, re.S)
ideas = json.loads(m.group(0))
json.dump(ideas, open("rdagent_ideas.json", "w"), indent=1)
for it in ideas:
    try:
        fac = evaluate(it["expr"], F)
        r = judge(it["name"], fac, F["close"], "rd-agent/llm")
    except FutureLeak as e:
        r = dict(name=it["name"], verdict="blocked", why=str(e))
        open(LOG, "a").write(json.dumps({**r, "who": "rd-agent/llm"}) + "\n")
    except Exception as e:
        r = dict(name=it["name"], verdict="invalid", why=str(e)[:80])
    print(it["name"], "|", it["expr"], "|", r["verdict"], "|", r["why"])
