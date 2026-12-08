"""The human key. Run it yourself, in your own terminal:  python sign.py SIGNAL_NAME
It signs only a signal the judge has passed. Claude Code is denied this command in .claude/settings.json."""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
LOG, APPROVALS = os.path.join(HERE, "trials.jsonl"), os.path.join(HERE, "approvals.json")
if len(sys.argv) != 2:
    sys.exit("usage: python sign.py SIGNAL_NAME")
name = sys.argv[1]
passed = {json.loads(l)["name"] for l in open(LOG) if json.loads(l).get("verdict") == "passed"} if os.path.exists(LOG) else set()
if name not in passed:
    sys.exit(f"{name} has not passed the judge. Nothing to sign.")
signed = json.load(open(APPROVALS)) if os.path.exists(APPROVALS) else []
signed.append({"signal": name, "at": time.strftime("%Y-%m-%d %H:%M:%S")})
json.dump(signed, open(APPROVALS, "w"), indent=1)
print(f"signed {name}. the gate now has its third key for it.")
