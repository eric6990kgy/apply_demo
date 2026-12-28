"""T6 檢索評測：20 題敘述題，正確頁須在前 5 名內，門檻 18/20。會呼叫 embedding API。"""
import csv
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app import llm, store  # noqa: E402
from app.nlu import parse  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
rows = list(csv.DictReader(open(ROOT / "eval" / "retrieval.csv", encoding="utf-8-sig")))


def period_of(r):
    p = parse(r["question"], date.fromisoformat(r["as_of"])).period
    return p if p and re.fullmatch(r"\d{4}Q[1-4]", p) else None


periods = [period_of(r) for r in rows]
vecs = llm.embed([f"{r['question']}\n期間：{p}" if p else r["question"] for r, p in zip(rows, periods)])
ok = 0
for r, p, v in zip(rows, periods, vecs):
    # 同一頁的多個段落只算一名
    pages = list(dict.fromkeys(f"{h.doc_id}#{h.page}" for h in store.search_docs(r["question"], v, date.fromisoformat(r["as_of"]), 20, p)))[:5]
    hit = any(a in pages for a in r["accept"].split("|"))
    ok += hit
    print("PASS" if hit else "FAIL", r["id"], r["question"], "" if hit else f"\n     期望 {r['accept']}\n     得到 {pages}")
print(f"檢索正確：{ok}/{len(rows)}")
sys.exit(0 if ok >= 18 else 1)
