"""問題判斷層：LLM 輸出題型、指標與期間的「說法」，實際是哪一期由程式依 as_of 換算。

LLM 不可用或輸出自相矛盾時，退回 nlu.py 的規則。敏感題規則在這一層之前先執行（見 answer.py）。
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date

from . import cache, llm, nlu, prompts

log = logging.getLogger("uvicorn.error")
REFUSE = {"refuse_advice": "advice", "refuse_forecast": "forecast", "refuse_undisclosed": "undisclosed"}


@dataclass
class Intent:
    route: str                                     # metric / narrative / summary / timing / out_of_scope / refuse_*
    question: str                                  # 補齊前文後的完整問題
    metrics: list[str] = field(default_factory=list)
    period: str | None = None
    relative: str | None = None                    # latest_quarter / latest_month
    compare: str | None = None                     # yoy / qoq
    event: str | None = None                       # agm / call / press
    source: str = "llm"
    search: str = ""                               # 英文問題的中文檢索句：文件幾乎都是中文

    @property
    def monthly(self) -> bool:
        return any(m.startswith("monthly") for m in self.metrics)


def from_rules(question: str, as_of: date) -> Intent:
    p = nlu.parse(question, as_of)
    event = nlu.summary_event(question)
    route = "summary" if event else "narrative" if not p.metrics or nlu.is_narrative(question) else "metric"
    compare = "yoy" if p.yoy else "qoq" if re.search(r"季增|季減|qoq|quarter[- ]over[- ]quarter", question.lower()) else None
    return Intent(route, question, p.metrics, p.period, p.relative, compare, event, "rules")


def _period(p: dict, metrics: list[str], as_of: date) -> tuple[str | None, str | None]:
    """把 LLM 說的「去年第三季」換成 2025Q3。回傳 (period, relative)。"""
    kind = p.get("kind", "none")
    year, offset = p.get("year"), p.get("year_offset")
    q, m = p.get("quarter"), p.get("month")
    if year is not None and year < 1911:
        year += 1911
    if "cash_dividend" in metrics:                  # 今年發放的是去年度的股利
        return f"{year or as_of.year + (offset or 0) - 1}FY", None
    y = year or (as_of.year + offset if offset is not None else None)
    if kind == "quarter" and q in (1, 2, 3, 4):
        if y is None:                               # 沒說年份：最近一個已結束的該季
            mm, dd = nlu.QUARTER_END[q]
            y = as_of.year if date(as_of.year, mm, dd) < as_of else as_of.year - 1
        return f"{y}Q{q}", None
    if kind == "month" and m in range(1, 13):
        if y is None:
            y = as_of.year if m < as_of.month else as_of.year - 1
        return f"{y}-{m:02d}", None
    if kind == "half":
        return f"{y or as_of.year}H1", None
    if kind == "nine_months":
        return f"{y or as_of.year}_9M", None
    if kind == "full_year":
        return f"{y or as_of.year - 1}FY", None
    return None, "latest_month" if kind == "latest_month" else "latest_quarter"


def _from_llm(out: dict, question: str, as_of: date) -> Intent:
    metrics = list(dict.fromkeys(out.get("metrics") or []))
    route = out["route"]
    p = out.get("period") or {}
    compare = out.get("compare") if out.get("compare") in ("yoy", "qoq") else None
    if compare == "yoy" and p.get("year_offset") == -1 and nlu.relative_year(question) != -1:
        p = {**p, "year_offset": None}              # 「跟去年比」的去年是比較對象，不是所問的期間
    if p.get("kind") in ("month", "latest_month") and "revenue" in metrics:
        metrics = ["monthly_revenue"]
    if metrics == ["monthly_revenue"] and p.get("kind") not in ("month", "latest_month"):
        p = {"kind": "latest_month"}
    if metrics == ["monthly_revenue"] and compare == "yoy":
        metrics.append("monthly_revenue_yoy")       # 官方表格已有年增率，不另外計算
        compare = None
    if route == "metric" and not metrics:
        route = "narrative"
    event = out.get("event") if out.get("event") in ("agm", "call", "press") else None
    if route == "summary" and not event:
        route = "narrative"
    full = (out.get("standalone") or "").strip() or question
    period, relative = _period(p, metrics, as_of)
    if p.get("kind", "none") == "none" and route != "metric":
        relative = None
    # 題目明寫的西元年必須和判斷結果一致，否則不採用
    years = re.findall(r"(?<!\d)(20\d{2})(?!\d)", question)
    if period and len(years) == 1 and route == "metric" and "cash_dividend" not in metrics and period[:4] != years[0]:
        raise ValueError(f"年份不一致：{period}")
    search = (out.get("search_zh") or "").strip() if nlu.detect_lang(full) == "en" else ""
    return Intent(route, full, metrics, period, relative, compare, event, search=search)


def classify(question: str, as_of: date, previous: str | None = None) -> Intent:
    norm = re.sub(r"\s+", " ", question).strip().rstrip("?？。!！").lower()
    try:
        out = cache.get("intent", norm, previous)
        if out is None:
            out, _ = llm.generate_any([llm.answer_model(), llm.review_model()], prompts.CLASSIFY_SYSTEM,
                                      prompts.classify_user(question, previous), prompts.CLASSIFY_SCHEMA)
            intent = _from_llm(out, question, as_of)
            cache.put("intent", norm, previous, value=out)
            return intent
        return _from_llm(out, question, as_of)
    except (llm.LLMUnavailable, KeyError, TypeError, ValueError) as e:
        log.warning("判斷層改用規則：%s", e)
        return from_rules(question, as_of)
