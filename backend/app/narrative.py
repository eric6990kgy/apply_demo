"""敘述題：檢索 → LLM 生成 → 數字驗證 → 第二模型複核。只負責內容，格式由 schemas.finalize 統一。"""
from __future__ import annotations

import logging
import re
from datetime import date

from . import llm, prompts, store
from .nlu import summary_event
from .validator import normalize_years, unsupported_numbers

log = logging.getLogger("uvicorn.error")
TOP_K = 6
REFUSE = {"refuse_advice": "advice", "refuse_forecast": "forecast", "refuse_undisclosed": "undisclosed"}


def _source_text(h: store.Chunk) -> str:
    return f"{h.title} {h.period} {h.published_at} {h.text}"


def _review(statements: list[tuple[str, list[int]]], hits: list) -> list[bool] | None:
    """回傳每一句是否有依據；複核模型不可用時回傳 None。漏回的句子視為沒有依據。"""
    try:
        out = llm.generate_json(llm.review_model(), prompts.REVIEW_SYSTEM, prompts.review_user(statements, hits),
                                prompts.REVIEW_SCHEMA)
    except llm.LLMUnavailable as e:
        log.warning("複核模型不可用：%s", e)
        return None
    ok = {v["id"]: v["supported"] for v in out.get("verdicts", [])}
    return [ok.get(i, False) for i in range(len(statements))]


def run(question: str, lang: str, as_of: date, period: str | None) -> dict:
    """回傳 type、answer、points、citations 等欄位；answer 為 None 時由呼叫端填固定句。"""
    kind = summary_event(question)
    hits = store.event_chunks(kind, as_of, period) if kind else []
    if not hits:
        query = f"{question}\n期間：{period}" if period else question
        hits = store.search_docs(question, llm.embed([query])[0], as_of, TOP_K, period)
    if not hits:
        return {"type": "not_found", "answer": None}
    for h in hits:                       # 先換成西元年，兩個模型都不必自己換算
        h.text = normalize_years(h.text)
    out = llm.generate_json(llm.answer_model(), prompts.ANSWER_SYSTEM,
                            prompts.answer_user(question, lang, as_of.isoformat(), hits), prompts.ANSWER_SCHEMA)
    status = out.get("status")
    if status in REFUSE:
        return {"type": "refused", "refused": True, "refusal_reason": REFUSE[status], "answer": None}
    if status == "out_of_scope":
        return {"type": "out_of_scope", "answer": None}
    if status != "answered" or not out.get("summary", "").strip():
        return {"type": "not_found", "answer": None}

    # 第 0 句是 summary，其餘是 points
    raw = [(out["summary"], out.get("summary_sources") or [])] + [(p["text"], p["sources"]) for p in out["points"][:4]]
    statements, dropped, validated = [], [], True
    for i, (text, src) in enumerate(raw):
        text = normalize_years(text)
        src = sorted({s for s in src if 1 <= s <= len(hits)})
        bad = unsupported_numbers(text, " ".join(_source_text(hits[s - 1]) for s in src))
        if bad:
            validated = False
            dropped.append(f"數字無出處 {bad}：{text}")
        elif src and text.strip():
            statements.append((i, re.sub(r"\s*\[\d+(?:,\s*\d+)*\]", "", text).strip(), src))
    verdict = _review([(t, s) for _, t, s in statements], hits) if statements else []
    if verdict is not None:
        dropped += [f"複核不支持：{t}" for (_, t, _), ok in zip(statements, verdict) if not ok]
        statements = [s for s, ok in zip(statements, verdict) if ok]
    for d in dropped:
        log.warning("刪除句子：%s", d)
    if not statements:
        return {"type": "not_found", "answer": None, "validated": validated}

    # 同一頁的多個段落合併成一個出處
    cites, number = [], {}
    for _, _, src in statements:
        for s in src:
            h = hits[s - 1]
            key = (h.doc_id, h.page)
            if key not in number:
                cites.append(dict(doc_id=h.doc_id, title=h.title, page=h.page, doc_type=h.doc_type,
                                  published_at=h.published_at.isoformat()))
                number[key] = len(cites)
    cited = [(i, t, sorted({number[(hits[s - 1].doc_id, hits[s - 1].page)] for s in src})) for i, t, src in statements]
    summary = next((t for i, t, _ in cited if i == 0), None)
    return {"type": "narrative", "answer": summary, "citations": cites, "validated": validated,
            "reviewed": verdict is not None,
            "points": [{"text": t, "citations": c} for i, t, c in cited if i > 0]}
