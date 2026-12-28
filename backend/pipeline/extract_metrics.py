"""從合併財報（綜合損益表）、新聞稿、月營收表抽出財務指標。

輸出 data/ai_ready/metrics.csv，每一列都帶出處文件、頁碼與公開日。
金額單位統一為「新台幣百萬元」，EPS 為「元」，比率為「%」。
"""
from __future__ import annotations

import csv
import re
from datetime import date

import pymupdf

from common import AI_READY, RAW, doc_path, load_manifest

FIELDS = ["period", "metric", "value", "unit", "doc_id", "doc_type", "page", "published_at", "note"]

# ---------------------------------------------------------------- 合併財報
# 綜合損益表的會計科目代碼 → 指標
FR_CODES = {
    "4000": "revenue",
    "5950": "gross_profit",
    "6900": "operating_income",
    "8610": "net_income_parent",
    "9750": "eps",
}
NUM = re.compile(r"\(\s*[\d,]+(?:\.\d+)?\s*\)|[\d,]+\.\d+|\d{1,3}(?:,\d{3})+")
CODE_LINE = re.compile(r"^\s*(\d{4})\b")


def _to_float(tok: str) -> float:
    neg = tok.strip().startswith("(")
    v = float(tok.strip("() ").replace(",", ""))
    return -v if neg else v


def _income_statement_pages(doc) -> list[int]:
    pages = []
    for i, p in enumerate(doc):
        t = p.get_text().replace(" ", "")
        if "合併綜合損益表" in t and "單位：新台幣仟元" in t:
            pages.append(i)
    return pages


def _columns(period: str) -> list[str]:
    """損益表各欄位對應的期間（依財報類型）。"""
    year = int(period[:4])
    if period.endswith("FY"):
        return [f"{year}FY", f"{year-1}FY"]
    q = int(period[-1])
    if q == 1:
        return [f"{year}Q1", f"{year-1}Q1"]
    ytd = {2: "H1", 3: "9M"}[q]
    # 期間代碼：2026Q3、2026H1（上半年）、2026_9M（前三季累計）
    sep = "_" if ytd == "9M" else ""
    return [f"{year}Q{q}", f"{year-1}Q{q}", f"{year}{sep}{ytd}", f"{year-1}{sep}{ytd}"]


def extract_financial_report(row: dict) -> list[dict]:
    doc = pymupdf.open(doc_path(row))
    cols = _columns(row["period"])
    out = []
    for pi in _income_statement_pages(doc):
        lines = doc[pi].get_text().splitlines()
        # 依科目代碼切段：代碼出現的那一行到下一個代碼之前
        blocks, cur = {}, None
        for ln in lines:
            m = CODE_LINE.match(ln)
            if m:
                cur = m.group(1)
                blocks.setdefault(cur, [])
                ln = ln[m.end():]
            if cur:
                blocks[cur].append(ln)
        for code, metric in FR_CODES.items():
            if code not in blocks:
                continue
            nums = [_to_float(t) for t in NUM.findall(" ".join(blocks[code]))]
            if metric == "eps":
                nums = [n for n in nums if abs(n) < 1000]
            if len(nums) < len(cols):
                continue
            for per, v in zip(cols, nums[: len(cols)]):
                val = v if metric == "eps" else round(v / 1000, 3)   # 仟元 → 百萬元
                out.append(dict(period=per, metric=metric, value=val,
                                unit="元" if metric == "eps" else "百萬元",
                                doc_id=row["doc_id"], doc_type=row["doc_type"], page=pi + 1,
                                published_at=row["published_at"], note="綜合損益表"))
    # 由金額計算比率（程式計算，不抄文字）
    by = {(r["period"], r["metric"]): r for r in out}
    for per in cols:
        rev = by.get((per, "revenue"))
        for num, ratio in (("gross_profit", "gross_margin"), ("operating_income", "operating_margin")):
            n = by.get((per, num))
            if rev and n:
                out.append(dict(period=per, metric=ratio, value=round(n["value"] / rev["value"] * 100, 2),
                                unit="%", doc_id=row["doc_id"], doc_type=row["doc_type"], page=n["page"],
                                published_at=row["published_at"], note="由損益表金額計算"))
    return out


# ---------------------------------------------------------------- 新聞稿
PR_PATTERNS = {
    "revenue": r"營收(?:達|為)?(?:新台幣)?\s*([\d,.]+)\s*億元",
    "gross_profit": r"(?:營業|合併)毛利(?:淨額)?(?:為|達)?\s*([\d.]+)\s*(?:新台幣)?億元",
    "gross_margin": r"毛利率\s*([\d.]+)\s*%",
    "operating_income": r"營業利益(?:為|達)?\s*([\d.]+)\s*億元",
    "operating_margin": r"營業利益率\s*([\d.]+)\s*%",
    "net_income_parent": r"稅後淨利(?:為|達)?\s*([\d.]+)\s*億元",
    "eps": r"每股稅後盈餘(?:為|達)?\s*([\d.]+)\s*元",
}
SCOPE_WORDS = [("累計前三季", "9M"), ("上半年", "H1"), ("全年", "FY"),
               ("單季", "Q"), ("第一季", "Q"), ("第二季", "Q"), ("第三季", "Q"), ("第四季", "Q")]


def _pr_periods(doc_period: str) -> dict[str, str]:
    """新聞稿中的範圍字 → 期間代碼。"""
    year = int(doc_period[:4])
    if doc_period.endswith("FY"):
        return {"FY": f"{year}FY", "Q": f"{year}Q4"}
    q = int(doc_period[-1])
    return {"Q": f"{year}Q{q}", "H1": f"{year}H1", "9M": f"{year}_9M"}


def extract_press_release(row: dict) -> list[dict]:
    doc = pymupdf.open(doc_path(row))
    pages = [p.get_text() for p in doc]
    text = "".join(pages).replace("\n", "")
    # 只取「Key Takeaway」之後的正文，避開網頁選單
    start = text.find("Key Takeaway")
    text = text[start if start >= 0 else 0:]
    is_results = "EPS" in row["path"]          # 只有財報公告新聞稿含財務數字
    periods = _pr_periods(row["period"]) if is_results else {}
    out, seen, scope = [], set(), None
    for sent in re.split(r"[。]", text):
        for word, s in SCOPE_WORDS:
            if word in sent:
                scope = s
                break
        if scope not in periods:
            continue
        per = periods[scope]
        for metric, pat in PR_PATTERNS.items():
            m = re.search(pat, sent)
            if not m or (per, metric) in seen:
                continue
            seen.add((per, metric))
            v = float(m.group(1).replace(",", ""))
            unit = {"eps": "元", "gross_margin": "%", "operating_margin": "%"}.get(metric, "百萬元")
            if unit == "百萬元":
                v = round(v * 100, 3)                            # 億元 → 百萬元
            page = next((i + 1 for i, p in enumerate(pages) if m.group(1) in p.replace("\n", "")), 1)
            out.append(dict(period=per, metric=metric, value=v, unit=unit, doc_id=row["doc_id"],
                            doc_type=row["doc_type"], page=page, published_at=row["published_at"],
                            note="新聞稿文字"))
    # 現金股利（董事會提案、股東會通過）
    m = re.search(r"合計每股配發現金\s*([\d.]+)\s*元", text) or re.search(r"現金股利\s*([\d.]+)\s*元", text)
    if m and ("股利" in row["path"] or (is_results and row["period"].endswith("FY"))):
        out.append(dict(period="2025FY", metric="cash_dividend", value=float(m.group(1)), unit="元",
                        doc_id=row["doc_id"], doc_type=row["doc_type"], page=1,
                        published_at=row["published_at"],
                        note="股東會通過" if "股東常會" in row["path"] else "董事會提案，待股東會承認"))
    return out


# ---------------------------------------------------------------- 月營收
def _monthly_published(ym: str) -> str:
    y, m = map(int, ym.split("-"))
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return date(y, m, 10).isoformat()                          # 次月 10 日（法定期限）


def extract_monthly(row: dict) -> list[dict]:
    out = []
    with open(doc_path(row), encoding="utf-8-sig", newline="") as f:
        for i, r in enumerate(csv.DictReader(f), start=2):
            pub = _monthly_published(r["month"])
            for metric, col, unit in (("monthly_revenue", "revenue_mn_twd", "百萬元"),
                                      ("monthly_revenue_yoy", "yoy_pct", "%"),
                                      ("ytd_revenue", "ytd_mn_twd", "百萬元"),
                                      ("ytd_revenue_yoy", "ytd_yoy_pct", "%")):
                out.append(dict(period=r["month"], metric=metric, value=float(r[col]), unit=unit,
                                doc_id=row["doc_id"], doc_type=row["doc_type"], page=i,
                                published_at=pub, note="月營收表第 %d 列" % i))
    return out


def build() -> list[dict]:
    rows = []
    for m in load_manifest():
        t = m["doc_type"]
        if t == "financial_report":
            rows += extract_financial_report(m)
        elif t == "press_release":
            rows += extract_press_release(m)
        elif t == "monthly_revenue":
            rows += extract_monthly(m)
    AI_READY.mkdir(parents=True, exist_ok=True)
    with open(AI_READY / "metrics.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return rows


if __name__ == "__main__":
    rows = build()
    print(f"metrics: {len(rows)} rows -> {AI_READY / 'metrics.csv'}")
