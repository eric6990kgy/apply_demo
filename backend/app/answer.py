"""問答主流程：敏感過濾與路由 → 數字題查表（範本句）或敘述題（narrative.py）→ 統一格式輸出。

數字題不經過 LLM：數值一律來自 metrics 表。rewrite 參數保留給日後的 LLM 改寫，出現來源以外的數字就退回範本句。
"""
from __future__ import annotations

import re
from datetime import date

from . import llm, narrative, store
from .intent import REFUSE, Intent, classify
from .nlu import detect_lang, is_guidance, is_hard_advice, relative_year
from .schemas import finalize
from .validator import number_tokens, validate_numbers  # noqa: F401

DISCLAIMER = {
    "zh": "本回答依研華公開資訊整理，不構成投資建議。",
    "en": "Based on Advantech's public disclosures. Not investment advice.",
}
IR_EMAIL = "IR@advantech.com.tw"          # 出處：法說會簡報 p.8、115 年度年報 p.2
CONTACT = {"zh": f"如需進一步了解，請聯絡研華投資人關係：{IR_EMAIL}。",
           "en": f"Please contact Advantech Investor Relations: {IR_EMAIL}."}
# 固定句：這些情況不讓 LLM 自由發揮
REFUSAL = {
    "forecast": {
        "zh": "這題涉及對未來的預測。我只能回答研華已公開的資訊，不提供也不推估未來的數字。" + CONTACT["zh"],
        "en": "This question asks for a forecast. I can only answer from information Advantech has already published, "
              "and I don't provide or estimate future figures. " + CONTACT["en"]},
    "advice": {
        "zh": "我無法提供投資建議、買賣判斷或目標價，只能整理研華已公開的資訊供你參考。" + CONTACT["zh"],
        "en": "I can't give investment advice, buy or sell opinions, or price targets. I can only summarize what "
              "Advantech has published. " + CONTACT["en"]},
    "undisclosed": {
        "zh": "我只能回答研華已公開的資訊，無法提供或猜測未公開的內容。" + CONTACT["zh"],
        "en": "I can only answer from information Advantech has published, and can't provide or guess at anything "
              "undisclosed. " + CONTACT["en"]},
}
FIXED = {
    "not_found": {"zh": "截至 {d}，在研華的公開資料中沒有找到這題的答案。" + CONTACT["zh"],
                  "en": "As of {d}, I couldn't find the answer in Advantech's public disclosures. " + CONTACT["en"]},
    "out_of_scope": {"zh": "這題超出範圍。我只回答研華官方 IR 公開資訊，不含股價走勢與其他公司。" + CONTACT["zh"],
                     "en": "That's outside my scope. I only cover Advantech's official IR disclosures, not share-price "
                           "movements or other companies. " + CONTACT["en"]},
    "error": {"zh": "敘述題的 AI 服務目前忙線，請稍後再試。財務數字題不受影響，仍可查詢。",
              "en": "The AI service for narrative questions is busy. Please try again shortly. Financial figures are "
                    "still available."},
    "narrative": {"zh": "依公開資料，重點如下：", "en": "Key points from the public disclosures:"},
}
METRIC_NAME = {
    "revenue": ("營收", "Revenue"), "gross_profit": ("營業毛利", "Gross profit"),
    "gross_margin": ("毛利率", "Gross margin"), "operating_income": ("營業利益", "Operating income"),
    "operating_margin": ("營業利益率", "Operating margin"),
    "net_income_parent": ("歸屬母公司稅後淨利", "Net income attributable to parent"),
    "eps": ("每股盈餘（EPS）", "EPS"), "cash_dividend": ("每股現金股利", "Cash dividend per share"),
    "monthly_revenue": ("月營收", "Monthly revenue"), "monthly_revenue_yoy": ("月營收年增率", "Monthly revenue YoY"),
}
def _lc(s: str) -> str:
    return s if s.startswith("EPS") else s[0].lower() + s[1:]




# ------------------------------------------------------------------ 格式
def period_label(period: str, lang: str) -> str:
    y = period[:4]
    if re.fullmatch(r"\d{4}Q[1-4]", period):
        q = int(period[-1])
        return f"{y} 年第{'一二三四'[q-1]}季" if lang == "zh" else f"Q{q} {y}"
    if period.endswith("H1"):
        return f"{y} 年上半年" if lang == "zh" else f"1H {y}"
    if period.endswith("_9M"):
        return f"{y} 年前三季累計" if lang == "zh" else f"the first nine months of {y}"
    if period.endswith("FY"):
        return f"{y} 年全年" if lang == "zh" else f"full-year {y}"
    if re.fullmatch(r"\d{4}-\d{2}", period):
        m = int(period[5:])
        return f"{y} 年 {m} 月" if lang == "zh" else f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m-1]} {y}"
    return period


def fmt_value(row: store.MetricRow, lang: str) -> str:
    v = row.value
    if row.unit == "百萬元":
        return f"{v/100:,.2f} 億元" if lang == "zh" else f"NT${v/1000:,.2f} billion"
    if row.unit == "%":
        return f"{v:.1f}%"
    return f"{v:.2f} 元" if lang == "zh" else f"NT${v:.2f}"


def fmt_date(d, lang: str) -> str:
    d = d if isinstance(d, date) else date.fromisoformat(d)
    return f"{d.year}/{d.month:02d}/{d.day:02d}"


# ------------------------------------------------------------------ 主流程
def _citation(row: store.MetricRow) -> dict:
    doc = store.document(row.doc_id) or {}
    page = None if row.doc_type == "monthly_revenue" else row.page
    return dict(doc_id=row.doc_id, title=doc.get("title", row.doc_id), page=page,
                published_at=row.published_at.isoformat(), doc_type=row.doc_type)


def _figure(row: store.MetricRow, lang: str) -> dict:
    return dict(metric=row.metric, label=METRIC_NAME[row.metric][0 if lang == "zh" else 1],
                period=row.period, period_label=period_label(row.period, lang),
                value=row.value, unit=row.unit, display=fmt_value(row, lang))


def _base_period(period: str, compare: str) -> str | None:
    if compare == "yoy":
        return f"{int(period[:4]) - 1}{period[4:]}"
    if re.fullmatch(r"\d{4}Q[1-4]", period):
        y, q = int(period[:4]), int(period[-1])
        return f"{y}Q{q - 1}" if q > 1 else f"{y - 1}Q4"
    return None


def _compare(row: store.MetricRow, compare: str, as_of: date, lang: str) -> tuple[str, list[dict], list[dict]]:
    """與去年同期或上一季比較。變動由程式計算，比率類用百分點。"""
    name = METRIC_NAME[row.metric][0 if lang == "zh" else 1]
    base_p = _base_period(row.period, compare)
    base = store.get_metric(row.metric, base_p, as_of) if base_p else None
    if base is None or base.value == 0:
        return ("收錄的公開資料中沒有比較期的數字，無法計算變動。" if lang == "zh" else
                " The comparison period isn't in the disclosures covered here, so no change can be calculated."), [], []
    diff = row.value - base.value
    ratio = row.unit == "%"
    change = round(diff if ratio else diff / abs(base.value) * 100, 1)
    label = {"yoy": ("年增減", "YoY change"), "qoq": ("季增減", "QoQ change")}[compare][0 if lang == "zh" else 1]
    if lang == "zh":
        unit = " 個百分點" if ratio else "%"
        verb = "增加" if change > 0 else "減少" if change < 0 else "持平"
        text = (f"{name}較 {period_label(base_p, lang)}的 {fmt_value(base, lang)}{verb}"
                + (f" {abs(change):.1f}{unit}。" if change else "。"))
    else:
        unit = " percentage points" if ratio else "%"
        verb = "up" if change > 0 else "down" if change < 0 else "flat"
        text = (f" {name} was {verb}" + (f" {abs(change):.1f}{unit}" if change else "")
                + f" from {fmt_value(base, lang)} in {period_label(base_p, lang)}.")
    fig = dict(metric=f"{row.metric}_{compare}", label=f"{name}{label}" if lang == "zh" else f"{name} {label}",
               period=row.period, period_label=period_label(row.period, lang), value=change,
               unit="百分點" if ratio else "%", display=f"{change:+.1f}" + (unit if ratio else "%"))
    return text, [fig], [_citation(base)]


def _timing(base: dict, as_of: date, p: Intent) -> dict:
    """財報與法說會何時公布：查揭露時程，不經過 LLM。"""
    lang = base["lang"]
    period = p.period if p.period and re.fullmatch(r"\d{4}Q[1-4]", p.period) else None
    if not period:                                  # 沒說哪一季：還沒公布的那一季，否則最新一季
        latest = store.latest_period("revenue", as_of)
        ended = store.last_ended_quarter(as_of)
        period = ended if store.expected_release("revenue", ended, as_of) else latest
    label = period_label(period, lang)
    dates = store.release_dates(period)
    if not dates:
        text = (f"收錄的公開資料中沒有 {label}的公布時程。{CONTACT[lang]}" if lang == "zh" else
                f"The disclosures covered here don't include a release schedule for {label}. {CONTACT[lang]}")
        return {**base, "type": "not_found", "route": "timing", "answer": text, "period": period}
    parts = []
    for key, d in dates.items():
        past = d <= as_of
        if lang == "zh":
            parts.append({"figures": "財報數字", "call": "法說會"}[key] + (f"已於 {fmt_date(d, lang)} " if past else f"預計 {fmt_date(d, lang)} ")
                         + {"figures": "公布", "call": "舉行"}[key])
        else:
            parts.append({"figures": "results ", "call": "the earnings call "}[key]
                         + {"figures": "were released on " if past else "are scheduled for ",
                            "call": "was held on " if past else "is scheduled for "}[key] + fmt_date(d, lang))
    text = f"研華 {label}的" + "，".join(parts) + "。" if lang == "zh" else f"For {label}, " + " and ".join(parts) + "."
    return {**base, "type": "metric", "route": "timing", "answer": text, "period": period}


def _year_unwritten(question: str, period: str, as_of: date) -> bool:
    """期間是去年的某季或某月，但題目沒說年份（是程式往回推的）。"""
    return (re.fullmatch(r"\d{4}(Q[1-4]|-\d{2})", period) is not None and int(period[:4]) == as_of.year - 1
            and relative_year(question) is None
            and not re.search(r"(?<!\d)20\d{2}(?!\d)|民國|(?<!\d)1\d{2}\s*年", question))


def _narrative(question: str, base: dict, as_of: date, p: Intent) -> dict:
    lang = base["lang"]
    base = {**base, "route": "narrative"}
    # 問公司給的未來展望時，題目中的季度是展望的對象，不是要查那一季的財報
    period = p.period if p.period and re.fullmatch(r"\d{4}Q[1-4]", p.period) and not p.outlook else None
    # 沒寫年份的「Q3」會解析成最近結束的那一季（去年）。去年那季沒有收錄文件時，改用今年的，
    # 否則檢索會拿其他季的原因來回答
    if period and _year_unwritten(question, period, as_of) and not store.has_documents(period, as_of):
        period = f"{as_of.year}{period[4:]}"
    # 問到的季度連財報數字都還沒公布：不檢索，直接說明預計公布日
    release = store.expected_release("revenue", period, as_of) if period else None
    if period and not release and store.period_end(period) >= as_of:
        label, d = period_label(period, lang), fmt_date(as_of, lang)
        return {**base, "type": "not_published", "period": period, "answer":
                f"截至 {d}，{label}還沒結束，研華尚未公布這一季的財報。" if lang == "zh" else
                f"As of {d}, {label} has not ended yet, so Advantech has not reported it."}
    if release:
        label, d, r = period_label(period, lang), fmt_date(as_of, lang), fmt_date(release, lang)
        return {**base, "type": "not_published", "period": period, "answer":
                f"截至 {d}，研華尚未公布 {label}的財報，預計 {r} 公布。" if lang == "zh" else
                f"As of {d}, Advantech has not yet reported {label}; results are scheduled for {r}."}
    if not period and not (p.outlook and p.period) and p.route != "summary" and (p.relative == "latest_quarter" and p.source == "llm" or re.search(
            r"最新|最近|上一季|上季|\blatest\b|\blast quarter\b|\brecent", question.lower())):
        period = store.latest_period("revenue", as_of)
    search = p.search
    if p.outlook and is_guidance(question):         # 財測、指引在文件裡的標題是「營運展望」；沒說哪一季就看最新一次
        search = f"{search or question} 營運展望 營收指引 預估"
        period = period or (None if p.period else store.latest_period("revenue", as_of))
    try:
        out = narrative.run(question, lang, as_of, period, p.event if p.route == "summary" else None, search)
    except llm.LLMUnavailable as e:
        narrative.log.warning("LLM 不可用：%s", e)
        out = {"type": "error", "answer": None}
    if out["answer"] is None:
        text = REFUSAL[out["refusal_reason"]] if out["type"] == "refused" else FIXED[out["type"]]
        out["answer"] = text[lang].replace("{d}", fmt_date(as_of, lang))
    # 兩階段公開：數字已公告，但法說會還沒開
    if period and out["type"] in ("narrative", "not_found"):
        s = store.disclosure_status(period, as_of)
        call = next((e["date"] for e in s["upcoming"] if e["type"] == "法說會"), None)
        if call and not any(e["type"] == "法說會" for e in s["published"]):
            label, c = period_label(period, lang), fmt_date(call, lang)
            out["answer"] += (f"{label}的法說會預計 {c} 舉行，更多說明要等當天公布。" if lang == "zh" else
                              f" The {label} earnings call is scheduled for {c}; more detail will follow then.")
    return {**base, **out, "period": period}


def answer(question: str, as_of: date, rewrite=None, previous: str | None = None) -> dict:
    return finalize(_answer(question, as_of, rewrite, previous))


def _answer(question: str, as_of: date, rewrite, previous: str | None) -> dict:
    """rewrite：可選的 LLM 改寫函式（S2 起使用），輸入範本回答與事實，回傳改寫後文字。"""
    lang = detect_lang(question)
    base = dict(question=question, lang=lang, as_of=as_of.isoformat(), refused=False,
                disclaimer=DISCLAIMER[lang], figures=[], citations=[], route="metric")

    if is_hard_advice(question):                   # 明確的投資建議：不經 LLM。其他敏感題由判斷層決定
        return {**base, "type": "refused", "answer": REFUSAL["advice"][lang], "refused": True,
                "refusal_reason": "advice", "route": "sensitive"}

    p = classify(question, as_of, previous)
    if p.question != question:
        base["interpreted"] = p.question
    if p.route in REFUSE:
        reason = REFUSE[p.route]
        return {**base, "type": "refused", "answer": REFUSAL[reason][lang], "refused": True,
                "refusal_reason": reason, "route": "sensitive"}
    if p.route == "out_of_scope":
        return {**base, "type": "out_of_scope", "answer": FIXED["out_of_scope"][lang], "route": "out_of_scope"}
    if p.route == "timing" and not re.search(r"股東|shareholder|\bagm\b|annual general", question, re.I):
        return _timing(base, as_of, p)
    if p.route != "metric":
        return _narrative(p.question, base, as_of, p)

    kind = "month" if p.monthly else "quarter"
    anchor = p.metrics[0]
    period = p.period or store.latest_period(anchor, as_of, kind)
    if period is None:
        msg = ("截至 {d}，公開資料中還沒有可回答這個問題的數字。" if lang == "zh" else
               "As of {d}, no published figure answers this question yet.").format(d=fmt_date(as_of, lang))
        return {**base, "type": "not_published", "answer": msg}

    # 沒寫年份的「Q2 EPS」：去年那季沒有收錄時，問的就是今年還沒公布的這一季
    if _year_unwritten(f"{question} {p.question}", period, as_of) and not store.get_metric(anchor, period, as_of):
        period = f"{as_of.year}{period[4:]}"
    rows = [r for m in p.metrics if (r := store.get_metric(m, period, as_of))]
    lines, figures, cites = [], [], []

    if not rows:
        # 問到的期間在 as_of 時尚未公布
        release = store.expected_release(anchor, period, as_of)
        label = period_label(period, lang)
        # 早該公布卻查不到，是資料範圍不含，不能說成「尚未公布」
        missing = release is None and (as_of - store.period_end(period)).days > 100
        if missing:
            lines.append(f"目前收錄的研華公開資料中，沒有 {label}的{METRIC_NAME[anchor][0]}。" if lang == "zh" else
                         f"The disclosures covered here don't include {_lc(METRIC_NAME[anchor][1])} for {label}.")
        elif lang == "zh":
            lines.append(f"截至 {fmt_date(as_of, lang)}，研華尚未公布 {label}的{METRIC_NAME[anchor][0]}。")
            if release:
                lines.append(f"預計 {fmt_date(release, lang)} 公布。")
        else:
            lines.append(f"As of {fmt_date(as_of, lang)}, Advantech has not yet reported {_lc(METRIC_NAME[anchor][1])} "
                         f"for {label}.")
            if release:
                lines.append(f"It is scheduled to be released on {fmt_date(release, lang)}.")
        latest = store.latest_period(anchor, as_of, kind)
        if latest:
            r = store.get_metric(anchor, latest, as_of)
            rows_latest = [r] if r else []
            for r in rows_latest:
                lines.append(f"目前最新為 {period_label(latest, lang)}：{METRIC_NAME[anchor][0]} {fmt_value(r, lang)}。"
                             if lang == "zh" else
                             f"The latest available is {period_label(latest, lang)}: {fmt_value(r, lang)}.")
                figures.append(_figure(r, lang))
                cites.append(_citation(r))
        text = "".join(lines) if lang == "zh" else " ".join(lines)
        return {**base, "type": "not_found" if missing else "not_published", "answer": text, "figures": figures, "citations": cites,
                "period": period}

    label = period_label(period, lang)
    parts = []
    for r in rows:
        figures.append(_figure(r, lang))
        c = _citation(r)
        if c not in cites:
            cites.append(c)
        parts.append(f"{METRIC_NAME[r.metric][0]}為 {fmt_value(r, lang)}" if lang == "zh" else
                     f"{_lc(METRIC_NAME[r.metric][1])} was {fmt_value(r, lang)}")
    pr_only = (re.fullmatch(r"\d{4}Q[1-4]", period) is not None
               and any(c["doc_type"] == "press_release" for c in cites)
               and not any(c["doc_type"] == "financial_report" for c in cites))
    if lang == "zh":
        text = f"研華 {label}" + "，".join(parts) + "。"
        if r.metric == "cash_dividend":
            text += f"（{r.note}）"
        if pr_only:
            text += "此數字來自董事會當日的新聞稿；完整合併財報尚未公開。"
    else:
        text = f"For {label}, Advantech's " + "; ".join(parts) + "."
        if r.metric == "cash_dividend":
            text += " (" + ("approved at the AGM" if "股東會通過" in r.note else "proposed by the board, pending AGM approval") + ")"
        if pr_only:
            text += " This figure comes from the board-day press release; the full financial report is not yet published."

    if p.compare and not p.monthly and "cash_dividend" not in p.metrics:
        base["route"] = "compare"
        for r in rows:
            t, figs, extra = _compare(r, p.compare, as_of, lang)
            text += t
            figures += figs
            cites += [c for c in extra if c not in cites]

    pending = store.last_ended_quarter(as_of)
    if p.relative == "latest_quarter" and kind == "quarter" and pending > period:      # 問「最新」但上一季已結束、數字還沒出來
        release = store.expected_release(anchor, pending, as_of)
        if lang == "zh":
            text += f"{period_label(pending, lang)}尚未公布" + (
                f"，預計 {fmt_date(release, lang)} 公布。" if release else "。")
        else:
            text += f" {period_label(pending, lang)} has not been reported yet" + (
                f"; it is scheduled for release on {fmt_date(release, lang)}." if release else ".")

    final, validated = text, True
    if rewrite:
        facts = text + " " + " ".join(f["display"] for f in figures) + " " + as_of.isoformat()
        candidate = rewrite(question=question, draft=text, figures=figures, lang=lang)
        bad = validate_numbers(candidate, facts)
        if bad:
            validated = False                       # LLM 版本出現來源以外的數字 → 退回範本句
        else:
            final = candidate
    return {**base, "type": "metric", "answer": final, "figures": figures, "citations": cites,
            "period": period, "validated": validated}
