"""資料存取層。所有查詢都必須帶 as_of，並在這一層套用 published_at <= as_of。

問答邏輯只能透過這裡拿資料，因此不可能讀到 as_of 之後才公開的資訊。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "index" / "ir.duckdb"
VEC_PATH = ROOT / "data" / "index" / "vectors.duckdb"
PAGES = ROOT / "data" / "ai_ready" / "pages"

QUARTER = re.compile(r"^\d{4}Q[1-4]$")
MONTH = re.compile(r"^\d{4}-\d{2}$")
# 同一天公開的來源：財報優先於新聞稿
SOURCE_RANK = "CASE doc_type WHEN 'financial_report' THEN 0 WHEN 'press_release' THEN 1 ELSE 2 END"


@dataclass
class MetricRow:
    period: str
    metric: str
    value: float
    unit: str
    doc_id: str
    doc_type: str
    page: int
    published_at: date
    note: str


@lru_cache(maxsize=1)
def _con() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(DB_PATH), read_only=True)


def _q(sql: str, params: list) -> list[tuple]:
    return _con().cursor().execute(sql, params).fetchall()


def get_metric(metric: str, period: str, as_of: date) -> MetricRow | None:
    rows = _q(f"""SELECT period, metric, value, unit, doc_id, doc_type, page, published_at, note
                  FROM metrics WHERE metric=? AND period=? AND published_at <= ?
                  ORDER BY published_at DESC, {SOURCE_RANK} LIMIT 1""", [metric, period, as_of])
    return MetricRow(*rows[0]) if rows else None


def latest_period(metric: str, as_of: date, kind: str = "quarter") -> str | None:
    pat = QUARTER if kind == "quarter" else MONTH
    rows = _q("SELECT DISTINCT period FROM metrics WHERE metric=? AND published_at <= ?", [metric, as_of])
    periods = sorted(p for (p,) in rows if pat.match(p))
    return periods[-1] if periods else None


def period_end(period: str) -> date:
    y = int(period[:4])
    if QUARTER.match(period):
        month = int(period[-1]) * 3
    elif MONTH.match(period):
        month = int(period[5:])
    else:
        month = {"H1": 6, "9M": 9, "FY": 12}[period[-2:]]
    return date(y + month // 12, month % 12 + 1, 1) - timedelta(days=1)


def last_ended_quarter(as_of: date) -> str:
    q = (as_of.month - 1) // 3
    return f"{as_of.year}Q{q}" if q else f"{as_of.year - 1}Q4"


def expected_release(metric: str, period: str, as_of: date) -> date | None:
    """尚未公開的數字預計哪天公布。只回傳日期：標題或數值都會洩漏未來資訊。

    期末 100 天後才出現的，是日後財報的比較欄，不是該期的首次公布，不能當成公布日。
    """
    d = _q("SELECT min(published_at) FROM metrics WHERE metric=? AND period=?", [metric, period])[0][0]
    return d if d and d > as_of and (d - period_end(period)).days <= 100 else None


def release_dates(period: str) -> dict[str, date]:
    """某一季的財報數字與法說會日期。這是揭露時程，不含任何內容，不受 as_of 限制。"""
    out = {}
    d = _q("SELECT min(published_at) FROM metrics WHERE metric='revenue' AND period=?", [period])[0][0]
    if d and (d - period_end(period)).days <= 100:
        out["figures"] = d
    d = _q("SELECT min(published_at) FROM documents WHERE doc_type='slides' AND period=?", [period])[0][0]
    if d:
        out["call"] = d
    return out


def disclosure_status(period: str, as_of: date) -> dict:
    """某期間在 as_of 當下公開到哪一步，以及之後（已排定）的公開事件。"""
    rows = _q("""SELECT d.published_at, e.type, d.title FROM documents d JOIN events e USING(doc_id)
                 WHERE d.period=? ORDER BY d.published_at""", [period])
    published = [dict(date=r[0].isoformat(), type=r[1], title=r[2]) for r in rows if r[0] <= as_of]
    # 未公開文件不給標題：新聞稿標題本身就含 EPS
    upcoming = [dict(date=r[0].isoformat(), type=r[1]) for r in rows if r[0] > as_of]
    return dict(period=period, published=published, upcoming=upcoming)


def has_documents(period: str, as_of: date) -> bool:
    return bool(_q("SELECT 1 FROM documents WHERE period=? AND published_at <= ? LIMIT 1", [period, as_of]))


@dataclass
class Chunk:
    doc_id: str
    doc_type: str
    period: str
    page: int
    published_at: date
    text: str
    score: float
    title: str = ""


@lru_cache(maxsize=1)
def _vec() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(VEC_PATH), read_only=True)


def _terms(text: str) -> set[str]:
    """中文取相鄰兩字、英數取整個詞，用來比對「敬業度」「ISO 14064」這類精確詞。"""
    text = text.lower()
    out = {w for w in re.findall(r"[a-z0-9]+", text) if len(w) > 1}
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        out |= {run[i:i + 2] for i in range(len(run) - 1)}
    return out


KEYWORD_WEIGHT = 0.2


def search_docs(question: str, vector: list[float], as_of: date, k: int = 6, period: str | None = None) -> list[Chunk]:
    """混合檢索：語意相似度 ＋ 關鍵詞涵蓋率（少見的詞權重高）。

    先套 published_at <= as_of 再計分；指定期間時，同期文件略微加分。
    """
    rows = _vec().cursor().execute(f"""
        SELECT c.doc_id, c.doc_type, c.period, c.page, c.published_at, c.text,
               array_cosine_similarity(e.vec, ?::FLOAT[{len(vector)}])
                 + CASE WHEN c.period = ? THEN 0.05 ELSE 0 END AS score
        FROM chunks c JOIN embeddings e USING(hash)
        WHERE c.published_at <= ?""", [vector, period or "", as_of]).fetchall()
    hits = [Chunk(*r) for r in rows]
    terms = _terms(question)
    found = [terms & _terms(h.text) for h in hits]
    df = {t: sum(t in f for f in found) for t in terms}
    idf = {t: math.log(1 + len(hits) / n) for t, n in df.items() if n}      # 語料中沒有的詞不計
    total = sum(idf.values())
    for h, f in zip(hits, found):
        if total:
            h.score += KEYWORD_WEIGHT * sum(idf[t] for t in f) / total
    hits = sorted(hits, key=lambda h: -h.score)[:k]
    for h in hits:
        h.title = (document(h.doc_id) or {}).get("title", h.doc_id)
    return hits


EVENT_DOCS = {"agm": "doc_type='agm_minutes' OR (doc_type='press_release' AND title LIKE '%股東常會%')",
              "call": "doc_type IN ('transcript', 'slides')", "press": "doc_type='press_release'"}
MAX_SUMMARY_CHARS = 16000


def event_chunks(kind: str, as_of: date, period: str | None = None) -> list[Chunk]:
    """as_of 當下最新一份該類文件的全部段落，依頁序。有指定期間就只看該期間。

    股東會同時讀新聞稿與議事錄：議事錄只寫盈餘配發的 9.2 元，新聞稿才有含特別股利的合計 11.2 元。
    """
    rows = _q(f"""SELECT doc_id, title FROM documents WHERE ({EVENT_DOCS[kind]}) AND published_at <= ?
                  AND (? IS NULL OR period = ?) ORDER BY published_at DESC, doc_id LIMIT {2 if kind == "agm" else 1}""", [as_of, period, period])
    if kind == "agm":
        rows.sort(key=lambda r: not r[0].startswith("pr_"))
    out, size = [], 0
    for doc_id, title in rows:
        for r in _vec().cursor().execute("""SELECT doc_id, doc_type, period, page, published_at, text, 1.0 FROM chunks
                WHERE doc_id = ? AND published_at <= ? ORDER BY page, CAST(split_part(chunk_id, '#', 3) AS INTEGER)""",
                                         [doc_id, as_of]).fetchall():
            size += len(r[5])
            if size > MAX_SUMMARY_CHARS:
                return out
            out.append(Chunk(*r, title=title))
    return out


def page_markdown(doc_id: str, page: int) -> str | None:
    """某頁的 AI-ready 內文（不含 front matter）。呼叫端須先確認文件在 as_of 已公開。"""
    if not re.fullmatch(r"[\w-]+", doc_id):
        return None
    p = PAGES / doc_id / f"p{page:03d}.md"
    return p.read_text(encoding="utf-8").split("---\n", 2)[2].strip() if p.exists() else None


def document(doc_id: str) -> dict | None:
    rows = _q("SELECT doc_id, doc_type, period, published_at, title, path, source_url FROM documents WHERE doc_id=?",
              [doc_id])
    if not rows:
        return None
    r = rows[0]
    return dict(doc_id=r[0], doc_type=r[1], period=r[2], published_at=r[3].isoformat(), title=r[4],
                path=r[5], source_url=r[6])


def timeline() -> list[dict]:
    rows = _q("SELECT date, type, title, doc_id FROM events ORDER BY date, type", [])
    return [dict(date=r[0].isoformat(), type=r[1], title=r[2], doc_id=r[3]) for r in rows]


def latest_published(as_of: date) -> date | None:
    """as_of 當下最新一份文件的公開日，代表資料狀態。"""
    return _q("SELECT max(published_at) FROM documents WHERE published_at <= ?", [as_of])[0][0]


def series(metric: str, periods: list[str], as_of: date) -> list[dict]:
    """逐期的數值與首次公布日。as_of 當下未公開的期間 value 為 None，不回傳任何數字。"""
    out = []
    for p in periods:
        released = _q("SELECT min(published_at) FROM metrics WHERE metric=? AND period=?", [metric, p])[0][0]
        row = get_metric(metric, p, as_of)
        out.append(dict(period=p, released=released.isoformat() if released else None, value=row.value if row else None))
    return out


def corpus(as_of: date) -> dict:
    n = _q("SELECT count(*) FROM documents WHERE published_at <= ?", [as_of])[0][0]
    return dict(as_of=as_of.isoformat(), documents=n,
                latest_quarter=latest_period("revenue", as_of),
                latest_month=latest_period("monthly_revenue", as_of, "month"))
