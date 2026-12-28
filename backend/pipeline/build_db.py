"""把 manifest、metrics、揭露事件寫進 DuckDB（data/index/ir.duckdb）。"""
from __future__ import annotations

import csv

import re

import duckdb
import pymupdf

from common import AI_READY, DB_PATH, INDEX, load_manifest

DOC_TITLES = {
    "financial_report": "合併財務報告",
    "slides": "法說會簡報",
    "transcript": "法說會逐字稿",
    "press_release": "新聞稿",
    "annual_report": "股東會年報",
    "agm_notice": "股東會開會通知",
    "agm_handbook": "股東會議事手冊",
    "agm_minutes": "股東常會議事錄",
    "monthly_revenue": "月營收",
}
EVENT_TYPE = {
    "financial_report": "財報", "press_release": "新聞稿", "slides": "法說會",
    "transcript": "法說會", "annual_report": "股東會", "agm_notice": "股東會",
    "agm_handbook": "股東會", "agm_minutes": "股東會", "monthly_revenue": "月營收",
}


def _title(row: dict) -> str:
    name = row["path"].rsplit("/", 1)[-1].rsplit(".", 1)[0]
    if row["doc_type"] == "press_release":
        # 取新聞稿網頁上的標題
        from common import doc_path
        text = "".join(p.get_text() for p in pymupdf.open(doc_path(row))).replace("\n", "")
        m = re.search(r"線上資源 /\s*(.+?)\s*新聞\d{2}/\d{2}/\d{4}", text)
        return m.group(1).strip() if m else "新聞稿：" + name.split("_", 2)[-1].replace("_", " ")
    period = row["period"] if row["period"] not in ("-", "") else ""
    return f"{period} {DOC_TITLES.get(row['doc_type'], row['doc_type'])}".strip()


def build() -> None:
    INDEX.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = duckdb.connect(str(DB_PATH))

    docs, events = [], []
    for r in load_manifest():
        if r["doc_type"] == "monthly_revenue":
            continue
        docs.append((r["doc_id"], r["doc_type"], r["period"], r["published_at"], _title(r),
                     r["path"], r["source_url"], r["published_basis"]))
        events.append((r["published_at"], EVENT_TYPE[r["doc_type"]], _title(r), r["doc_id"]))

    with open(AI_READY / "metrics.csv", encoding="utf-8-sig", newline="") as f:
        metrics = list(csv.DictReader(f))
    for m in metrics:                                    # 月營收：每個月一筆文件與事件
        if m["metric"] == "monthly_revenue":
            did = f"mr_{m['period']}"
            title = f"{m['period'][:4]} 年 {int(m['period'][5:])} 月營收"
            docs.append((did, "monthly_revenue", m["period"], m["published_at"], title,
                         "data/raw/monthly_revenue/2026_monthly_revenue.csv",
                         "https://www.advantech.com/zh-tw/investor/monthly-report", "次月 10 日（法定期限）"))
            events.append((m["published_at"], "月營收", title, did))
    for m in metrics:
        if m["doc_type"] == "monthly_revenue":
            m["doc_id"] = f"mr_{m['period']}"

    con.execute("""CREATE TABLE documents(doc_id VARCHAR PRIMARY KEY, doc_type VARCHAR, period VARCHAR,
                   published_at DATE, title VARCHAR, path VARCHAR, source_url VARCHAR, published_basis VARCHAR)""")
    con.executemany("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?)", docs)
    con.execute("""CREATE TABLE metrics(period VARCHAR, metric VARCHAR, value DOUBLE, unit VARCHAR,
                   doc_id VARCHAR, doc_type VARCHAR, page INTEGER, published_at DATE, note VARCHAR)""")
    con.executemany("INSERT INTO metrics VALUES (?,?,?,?,?,?,?,?,?)",
                    [(m["period"], m["metric"], float(m["value"]), m["unit"], m["doc_id"], m["doc_type"],
                      int(m["page"]), m["published_at"], m["note"]) for m in metrics])
    con.execute("CREATE TABLE events(date DATE, type VARCHAR, title VARCHAR, doc_id VARCHAR)")
    con.executemany("INSERT INTO events VALUES (?,?,?,?)", events)
    con.close()
    print(f"documents={len(docs)} metrics={len(metrics)} events={len(events)} -> {DB_PATH}")


if __name__ == "__main__":
    build()
