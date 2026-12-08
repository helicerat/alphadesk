"""Step 3: TradingAgents-style research on 1 name. The 4 analyst briefs come from TradingAgents (Apache-2.0).
The note is research only: it goes to the gate, never to an order."""
import json, math, re, subprocess, sys
from pathlib import Path
from data import bars

MODEL = "claude-opus-5-5"
SYM = sys.argv[1].upper() if len(sys.argv) > 1 else "NVDA"
VENDOR = Path(__file__).parent / "vendor" / "tradingagents"
briefs = "\n\n".join(p.read_text(encoding="utf-8") for p in sorted(VENDOR.glob("*.md")))
df = bars(SYM)
c = df["close"]
r = c.pct_change().dropna()
ctx = {"ticker": SYM, "last_close": round(float(c.iloc[-1]), 2), "return_1y": round(float(c.iloc[-1] / c.iloc[-253] - 1), 3),
       "vol_1y": round(float(r.tail(252).std() * math.sqrt(252)), 3),
       "max_drawdown_1y": round(float((c.tail(252) / c.tail(252).cummax() - 1).min()), 3),
       "last_10_closes": [round(float(x), 2) for x in c.tail(10)]}
prompt = (f"{briefs}\n\nYou are all 4 analysts above, working on {SYM}. Their tools are not available: use only the data below.\n"
          f"Return ONLY JSON: {{\"equity\": \"1 sentence\", \"macro\": \"1 sentence\", \"quant\": \"1 sentence\", \"risk\": \"1 sentence\", "
          f"\"stance\": \"long|short|none\", \"open_question\": \"1 sentence\"}}\n\nDATA\n{json.dumps(ctx)}")
exe = "claude.cmd" if sys.platform == "win32" else "claude"
out = subprocess.run([exe, "-p", "--model", MODEL, "--tools", ""], input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=600).stdout
note = json.loads(re.search(r"\{.*\}", out, re.S).group(0))
note["context"] = ctx
json.dump(note, open("research_note.json", "w"), indent=1)
print(json.dumps(note, indent=1))
