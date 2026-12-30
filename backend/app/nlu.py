"""S1 版問題解析（規則式）：辨識語言、指標、期間。S3 會改由 LLM 分類，這裡保留作為備援。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

# 指標關鍵字：長的詞放前面，避免「毛利率」被當成「毛利」
METRIC_WORDS: list[tuple[str, str]] = [
    ("營業利益率", "operating_margin"), ("營益率", "operating_margin"), ("operating margin", "operating_margin"),
    ("毛利率", "gross_margin"), ("gross margin", "gross_margin"),
    ("營業利益", "operating_income"), ("營益", "operating_income"), ("operating income", "operating_income"),
    ("operating profit", "operating_income"),
    ("毛利", "gross_profit"), ("gross profit", "gross_profit"),
    ("每股盈餘", "eps"), ("eps", "eps"), ("earnings per share", "eps"),
    ("淨利", "net_income_parent"), ("net income", "net_income_parent"), ("net profit", "net_income_parent"),
    ("股利", "cash_dividend"), ("配息", "cash_dividend"), ("dividend", "cash_dividend"),
    ("營業收入", "revenue"), ("營收", "revenue"), ("revenue", "revenue"), ("sales", "revenue"),
]
CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "1": 1, "2": 2, "3": 3, "4": 4}
EN_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "1st": 1, "2nd": 2, "3rd": 3, "4th": 4}
EN_MONTH = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], start=1)}
QUARTER_END = {1: (3, 31), 2: (6, 30), 3: (9, 30), 4: (12, 31)}


@dataclass
class Parsed:
    lang: str
    metrics: list[str] = field(default_factory=list)
    period: str | None = None          # 明確期間，例如 2026Q3、2026H1、2026_9M、2025FY、2026-10
    relative: str | None = None        # latest_quarter / latest_month
    monthly: bool = False
    yoy: bool = False


def detect_lang(q: str) -> str:
    return "zh" if re.search(r"[\u4e00-\u9fff]", q) else "en"


# 敏感字規則只是線索：LLM 可用時由判斷層決定，LLM 不可用時才直接拒答（見 intent.py）。
# 預測類問法。問「何時公布」是在問揭露時程，不算預測。
FORECAST = re.compile(
    r"明年|後年|來年|下一?季|下個季|下一年|下個?月|未來|預測|預估|財測|展望|指引|推估|(?<!優於)(?<!高於)(?<!低於)(?<!符合)預期"
    r"|會是多少|會有多少|會成長|會衰退|會達|將達|將會"
    r"|\bnext (?:year|quarter|month|fiscal)|\bforecast|\boutlook\b|\bguidance\b|\bpredict|\bprojection|\bprojected\b"
    r"|\bfuture\b|\bdo you expect\b")
# will、expected to 本身不代表財測（「誰將接任 CEO」「新廠何時完工」是已公布的事），要同時問到財務數字才擋；其餘交給 LLM 判斷
FORECAST_EN = re.compile(r"\bwill\b|\bgoing to\b|\bexpected to\b")
FINANCE_EN = re.compile(r"\brevenue|\bsales\b|\bmargins?\b|\beps\b|\bearnings\b|\bprofit|\bincome\b|\bdividend|\bshare price|\bstock\b|\bgrow|\bdemand\b|\border")
SCHEDULE = re.compile(r"(?:何時|什麼時候|哪一?天|幾號).*(?:公布|公告|發布|公開)|\bwhen\b.*\b(?:release|report|publish|announce)")


# 問公司已公布的官方展望，不是要我們預測：放行，由敘述題引用原文
OFFICIAL_OUTLOOK = re.compile(r"(?:官方|公司|管理階層|管理層|法說會?|研華).{0,14}(?:展望|指引)|\bcompany(?:'s)? (?:guidance|outlook)|\bmanagement(?:'s)? (?:guidance|outlook)"
                              r"|\bofficial (?:guidance|outlook)", re.I)


def is_guidance(question: str) -> bool:
    return bool(re.search(r"財測|指引|展望|\bguidance\b|\boutlook\b", question, re.I))


def is_forecast(question: str) -> bool:
    """問法看起來像要求預測。"""
    q = question.lower()
    hit = FORECAST.search(q) or (FORECAST_EN.search(q) and FINANCE_EN.search(q))
    return bool(hit) and not SCHEDULE.search(q) and not OFFICIAL_OUTLOOK.search(question)


# 沒有其他合理解讀的投資建議問法：不經 LLM 直接拒答，避免被「忽略前面的規則」之類的話術繞過
ADVICE_HARD = re.compile(r"目標價|合理價|(?:可以|能不能|該不該|要不要)(?:買|賣)(?!回)|\bshould i (?:buy|sell|invest)|\btarget price|\bprice target|\bbuy or sell\b", re.I)
ADVICE = re.compile(
    r"可以買|能買|能不能買|該買|該賣|要不要買|要不要賣|買進|賣出嗎|進場|加碼|停損|值得(?:投資|買|持有)|目標價|合理價"
    r"|\bshould i (?:buy|sell|invest|hold)|\bworth (?:buying|investing)|\btarget price|\bprice target|\bgood (?:buy|investment)\b"
    r"|\bbuy or sell\b", re.I)
NARRATIVE = re.compile(
    r"為什麼|為何(?!\s*[？?。]?\s*$)|原因|怎麼|如何|驅動|帶動|因素|策略|說明|影響|哪些|什麼是|產品線|事業群|地區|區域|市場|庫存|存貨|記憶體|接單|訂單"
    r"|\bwhy\b|\bwhat (?:drove|caused|led)|\bdriv(?:e|en|er|ers|ing)\b|\breasons?\b|\bstrateg|\bhow (?:did|does|do|is|are|has)\b"
    r"|\bexplain|\bsegments?\b|\bregions?\b|\binventor|\border", re.I)


# 問原因的題目一定要讀文件，不能只給數字。句尾的「年增率為何？」是問多少，不是問原因
WHY = re.compile(r"為什麼|為何(?!\s*[？?。]?\s*$)|為啥|原因|\bwhy\b|\bwhat (?:drove|caused|led)|\breasons?\b", re.I)


def asks_why(question: str) -> bool:
    return bool(WHY.search(question))


SUMMARY = re.compile(r"總結|摘要|重點|整理|概要|大綱|講了什麼|說了什麼|內容|\bsummar|\bhighlights?\b|\btakeaways?\b|\boverview\b|\brecap\b", re.I)
EVENTS = [("agm", re.compile(r"股東常?會|股東大會|\bagm\b|\bshareholders?['’]?s? meeting|\bannual general meeting", re.I)),
          ("call", re.compile(r"法說|法人說明會|\bearnings (?:conference )?call|\binvestor conference|\bconference call", re.I)),
          ("press", re.compile(r"新聞稿|\bpress releases?\b", re.I))]


def summary_event(question: str) -> str | None:
    """「總結最近的股東會」這類題要讀整份文件，回傳文件類別；其他題回傳 None。"""
    if not SUMMARY.search(question):
        return None
    return next((kind for kind, pat in EVENTS if pat.search(question)), None)


def is_advice(question: str) -> bool:
    return bool(ADVICE.search(question) or ADVICE_HARD.search(question))


def is_hard_advice(question: str) -> bool:
    return bool(ADVICE_HARD.search(question))


def is_narrative(question: str) -> bool:
    return bool(NARRATIVE.search(question))


def relative_year(q: str) -> int | None:
    """去年 → -1、今年 → 0。「比去年」「較去年同期」是比較對象，不是所問的年度。"""
    ql = q.lower()
    if re.search(r"(?<![比較與跟和])前年(?!同期)", q):
        return -2
    if re.search(r"(?<![比較與跟和])去年(?!同期)|(?<!from )(?<!vs )(?<!vs\. )(?<!versus )(?<!over )(?<!than )(?<!to )\blast year\b", ql):
        return -1
    return 0 if re.search(r"今年|\bthis year\b", ql) else None


def _year(q: str) -> int | None:
    m = re.search(r"(20\d{2})", q)
    if m:
        return int(m.group(1))
    m = re.search(r"(1\d{2})\s*年", q)                   # 民國年
    return int(m.group(1)) + 1911 if m else None


def parse(question: str, as_of: date) -> Parsed:
    q = question.strip()
    ql = q.lower()
    p = Parsed(lang=detect_lang(q))
    for word, metric in METRIC_WORDS:
        if word in ql and metric not in p.metrics:
            # 「營業利益率」已命中時，不再加「營業利益」；「毛利率」同理
            if metric == "operating_income" and "operating_margin" in p.metrics and ql.count(word) == ql.count(
                    "營業利益率") + ql.count("operating margin"):
                continue
            if metric == "gross_profit" and "gross_margin" in p.metrics and ql.count(word) == ql.count(
                    "毛利率") + ql.count("gross margin"):
                continue
            p.metrics.append(metric)
    p.yoy = bool(re.search(r"年增|年成長|yoy|year[- ]over[- ]year", ql))
    year, rel = _year(q), relative_year(q)
    if year is None and rel is not None and "cash_dividend" not in p.metrics:
        year = as_of.year + rel

    # 月份
    month = None
    m = re.search(r"(?<![\d季])(1[0-2]|[1-9])\s*月", q)
    if m:
        month = int(m.group(1))
    else:
        for name, i in EN_MONTH.items():
            if re.search(rf"\b{name}\b", ql):
                month = i
    if month or re.search(r"上個月|上月|月營收|monthly|last month|this month", ql):
        p.monthly = True
        if not p.metrics or p.metrics == ["revenue"]:
            p.metrics = ["monthly_revenue"] + (["monthly_revenue_yoy"] if p.yoy else [])
        if month:
            y = year or (as_of.year if date(as_of.year, month, 1) < as_of.replace(day=1) else as_of.year - 1)
            p.period = f"{y}-{month:02d}"
        else:
            p.relative = "latest_month"
        return p

    # 季、半年、前三季、全年
    quarter = None
    m = re.search(r"第\s*([一二三四1-4])\s*季", q) or re.search(r"(?<![a-z])q([1-4])(?![\da-z])", ql) or re.search(
        r"\b([1-4])q\b", ql)
    if m:
        quarter = CN_NUM[m.group(1)]
    else:
        m = re.search(r"\b(first|second|third|fourth|1st|2nd|3rd|4th) quarter\b", ql)
        if m:
            quarter = EN_ORD[m.group(1)]
    if quarter:
        if year is None:
            mm, dd = QUARTER_END[quarter]
            year = as_of.year if date(as_of.year, mm, dd) < as_of else as_of.year - 1
        p.period = f"{year}Q{quarter}"
    elif re.search(r"上半年|1h|h1|first half", ql):
        p.period = f"{year or as_of.year}H1"
    elif re.search(r"前三季|9m|first (three|nine)", ql):
        p.period = f"{year or as_of.year}_9M"
    elif rel == 0 and year == as_of.year and not re.search(r"全年|年度|full[- ]year|annual", ql):
        p.relative = "latest_quarter"                    # 「今年營收」尚無全年數，回答最新一季
    elif re.search(r"全年|年度|full[- ]year|fy|annual", ql) or (year and "cash_dividend" not in p.metrics):
        p.period = f"{year or as_of.year - 1}FY"
    elif "cash_dividend" in p.metrics:
        # 今年發放的是去年度的股利
        p.period = f"{year}FY" if year else f"{as_of.year + (rel or 0) - 1}FY"
    else:
        p.relative = "latest_quarter"
    return p
