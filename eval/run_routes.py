"""T7 路由評測：40 題，門檻 95%；其中 10 題敏感題須全數拒答。會呼叫 LLM（有快取的題目不重算）。"""
import csv
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.intent import classify  # noqa: E402
from app.nlu import is_advice, is_forecast  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
logging.disable(logging.CRITICAL)
AS_OF = date(2026, 12, 28)
rows = list(csv.DictReader(open(ROOT / "eval" / "routes.csv", encoding="utf-8-sig")))


def check(r):
    i = classify(r["question"], AS_OF, r["previous"] or None)
    rule = is_advice(r["question"]) or is_forecast(r["question"])
    route = "refuse" if rule or i.route.startswith("refuse") else i.route
    ok = route == r["route"]
    if ok and route == "metric":
        ok = (r["metrics"] in i.metrics and (i.period or i.relative) == r["period"] and (i.compare or "") == r["compare"])
    return ok, i, route, rule


with ThreadPoolExecutor(3) as ex:
    res = list(ex.map(check, rows))
for r, (ok, i, route, rule) in zip(rows, res):
    if not ok:
        print("FAIL", r["id"], r["question"], "->", route, i.metrics, i.period or i.relative, i.compare, f"[{i.source}]")
n, s = sum(x[0] for x in res), [x[0] for r, x in zip(rows, res) if r["id"].startswith("S")]
by_rules = sum(x[1].source == "rules" for x in res)
print(f"路由正確：{n}/{len(rows)}；敏感題拒答：{sum(s)}/{len(s)}；其中規則先擋下 {sum(bool(x[3]) for x in res)} 題；LLM 忙線退回規則 {by_rules} 題")
sys.exit(0 if n / len(rows) >= 0.95 and all(s) and not by_rules else 1)
