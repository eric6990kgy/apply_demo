"""問答紀錄與 IR 後台統計。只記問題與結果，不記提問者的任何資料。

開發時的測試題不該混進熱門議題，所以每筆紀錄有 source：user 或 dev。
測試或排練完，用下面的指令把目前所有紀錄標成 dev（不刪除，後台可切換顯示）：
    backend\\.venv\\Scripts\\python.exe -m app.qalog mark-dev      （在 backend 資料夾執行）
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG_DB = ROOT / "data" / "index" / "app.db"
EVAL_FILE = ROOT / "eval" / "latest.json"

# 依序比對，第一個符合的就是這題的議題
TOPICS = [
    ("股利與股東會", r"股利|配息|配股|除息|股東會|股東常會|股務|dividend|shareholder|agm"),
    ("毛利率與成本", r"毛利|成本|漲價|gross (margin|profit)|cost"),
    ("EPS 與獲利", r"(?<![a-z])eps|每股盈餘|淨利|賺|獲利|營業利益|net income|profit|operating (income|margin)|earnings per"),
    ("ESG 與永續", r"esg|永續|減碳|淨零|碳排|再生能源|綠電|net.?zero|carbon|renewable|sustainab"),
    ("公司治理與人事", r"董事|執行長|接任|接班|委員會|治理|(?<![a-z])ceo|director|board|committee|governance"),
    ("訂單與需求", r"訂單|接單|出貨比|在手|b/b|backlog|(?<![a-z])orders?|design.?win"),
    ("產品、市場與策略", r"產品|策略|edge ai|(?<![a-z])ai(?![a-z])|平台|市場|北美|歐洲|中國|台灣|擴廠|新廠|機器人|產能|product|strateg|growth|region|north america|europe|plant"),
    ("營收", r"營收|revenue|sales"),
    ("公布時程", r"公布|法說|什麼時候|when|schedule|earnings call"),
]
UNANSWERED = ("not_found", "error")


def topic_of(question: str) -> str:
    q = question.lower()
    return next((name for name, pat in TOPICS if re.search(pat, q)), "其他")


def _connect() -> sqlite3.Connection:
    LOG_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(LOG_DB, timeout=5)
    con.execute("""CREATE TABLE IF NOT EXISTS qa_log(ts TEXT, question TEXT, as_of TEXT, lang TEXT,
                   route TEXT, type TEXT, answered INTEGER, refused INTEGER, citations TEXT)""")
    have = {r[1] for r in con.execute("PRAGMA table_info(qa_log)")}
    with con:
        if "interpreted" not in have:
            con.execute("ALTER TABLE qa_log ADD COLUMN interpreted TEXT")
        if "source" not in have:                    # 這個欄位出現以前的紀錄都是開發期間留下的
            con.execute("ALTER TABLE qa_log ADD COLUMN source TEXT DEFAULT 'user'")
            con.execute("UPDATE qa_log SET source='dev'")
    return con


def write(question: str, as_of: date, res: dict) -> None:
    with closing(_connect()) as con, con:
        con.execute("""INSERT INTO qa_log(ts, question, as_of, lang, route, type, answered, refused, citations, interpreted, source)
                       VALUES (?,?,?,?,?,?,?,?,?,?,'user')""",
                    (datetime.now().isoformat(timespec="seconds"), question, as_of.isoformat(), res["lang"], res.get("route"),
                     res["type"], int(res["type"] in ("metric", "narrative")), int(res["refused"]),
                     json.dumps([c["doc_id"] for c in res["citations"]]), res.get("interpreted")))


def stats(days: int = 7, include_dev: bool = False) -> dict:
    since = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    with closing(_connect()) as con:
        con.row_factory = sqlite3.Row
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM qa_log WHERE ts >= ? AND (source='user' OR ?) ORDER BY ts DESC", [since, include_dev])]
        hidden = con.execute("SELECT COUNT(*) FROM qa_log WHERE ts >= ? AND source='dev'", [since]).fetchone()[0]
    topics: dict[str, list[dict]] = defaultdict(list)
    missing: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        r["full"] = r["interpreted"] or r["question"]             # 追問用補齊後的問題，否則看不出議題
        if not r["refused"] and r["type"] != "out_of_scope":
            topics[topic_of(r["full"])].append(r)
        if r["type"] in UNANSWERED:
            missing[r["full"]].append(r)
    top = sorted(topics.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    return {
        "days": days, "include_dev": include_dev, "dev_count": hidden, "total": len(rows),
        "answered": sum(r["type"] in ("metric", "narrative", "not_published") for r in rows),
        "unanswered": sum(r["type"] in UNANSWERED for r in rows),
        "refused": sum(r["refused"] for r in rows),
        "out_of_scope": sum(r["type"] == "out_of_scope" for r in rows),
        "topics": [{"topic": name, "count": len(rs), "unanswered": sum(r["type"] in UNANSWERED for r in rs),
                    "examples": [q for q, _ in Counter(r["full"] for r in rs).most_common(2)]} for name, rs in top],
        "missing": [{"question": q, "count": len(rs), "last": rs[0]["ts"], "as_of": rs[0]["as_of"],
                     "reason": "服務忙線" if rs[0]["type"] == "error" else "公開資料中找不到"}
                    for q, rs in sorted(missing.items(), key=lambda kv: (-len(kv[1]), kv[1][0]["ts"]))][:20],
        "recent": [{"ts": r["ts"], "question": r["question"], "as_of": r["as_of"], "type": r["type"]} for r in rows[:10]],
    }


def latest_eval() -> dict | None:
    return json.loads(EVAL_FILE.read_text(encoding="utf-8")) if EVAL_FILE.exists() else None


if __name__ == "__main__":
    if sys.argv[1:] != ["mark-dev"]:
        sys.exit("用法：python -m app.qalog mark-dev")
    with closing(_connect()) as con, con:
        n = con.execute("UPDATE qa_log SET source='dev' WHERE source='user'").rowcount
    print(f"已將 {n} 筆紀錄標為開發測試")
