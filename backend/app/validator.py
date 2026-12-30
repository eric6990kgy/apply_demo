"""數字驗證器：回答裡的每個數字都必須出自來源。"""
from __future__ import annotations

import re

# 逗號只在千分位時才算同一個數字，「範疇 1,2 及 3」是三個數字
NUM = r"\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?"
NUM_TOKEN = re.compile(NUM)
# 期間代碼裡的數字不是財務數字：Q3、3Q26、1H26、H1
PERIOD_CODE = re.compile(r"第\s*[1-4]\s*季|(?<![A-Za-z0-9])(?:YTM\s*)?(?:[1-4]Q(?:\d{2,4})?|Q[1-4]|[12]H(?:\d{2,4})?|H[12])(?![A-Za-z0-9])", re.I)


def number_tokens(text: str) -> set[str]:
    return {t.replace(",", "") for t in NUM_TOKEN.findall(text)}


def validate_numbers(answer_text: str, allowed_text: str) -> list[str]:
    """回傳回答中「不在允許來源裡」的數字；空清單代表通過。"""
    allowed = number_tokens(allowed_text)
    return sorted(t for t in number_tokens(answer_text) if t not in allowed)


CN_DIGIT = str.maketrans("〇零一二三四五六七八九", "00123456789")


def normalize_years(text: str) -> str:
    """年份統一成西元阿拉伯數字：119 年 → 2030 年、二〇二七年 → 2027 年。"""
    text = re.sub(r"二[〇零][〇零一二三四五六七八九]{2}(?=\s*年)", lambda m: m.group().translate(CN_DIGIT), text)
    text = re.sub(r"(?<![\d.,])(1[0-4]\d)(?=\s*[-~～至]\s*1[0-4]\d\s*年)", lambda m: str(int(m.group(1)) + 1911), text)
    return re.sub(r"(?<![\d.,])(?:民國\s*)?(1[0-4]\d)(?=\s*年(?!增|減|以上|內|期))", lambda m: str(int(m.group(1)) + 1911), text)


def _f(x: str) -> float:
    return round(float(x.replace(",", "")), 4)


def unsupported_numbers(text: str, source: str) -> list[str]:
    """敘述題版本：以數值比對，並接受 prompt 允許的換算（億或元→billion、million，元→億，民國→西元）。"""
    # PDF 斷行會把「789.50 億元」拆開，先去掉數字與單位之間的空白
    src = re.sub(r"(?<=\d)\s+(?=[億年])", "", source)
    allowed = {_f(t) for t in NUM_TOKEN.findall(src)}
    billion = {round(_f(m) / 10, 4) for m in re.findall(rf"({NUM})億", src)}
    million = {round(_f(m) * 100, 4) for m in re.findall(rf"({NUM})億", src)}
    yuan = [_f(m) for m in re.findall(r"(\d{1,3}(?:,\d{3}){2,})(?!\d)", src)]      # 710,000,000 元這類完整金額
    billion |= {round(y / 1e9, 4) for y in yuan}
    million |= {round(y / 1e6, 4) for y in yuan}
    hundred_million = {round(y / 1e8, 4) for y in yuan}
    hundred_million |= {round(_f(m) / 100, 4) for m in re.findall(rf"({NUM})\s?M(?![A-Za-z])", src)}      # 簡報寫 US$970M
    allowed |= {_f(m) + 1911 for m in re.findall(r"(?<!\d)(\d{2,3})年", src)}
    # 「Q3 2026」只在來源有寫年份，或以 3Q26 形式出現時才接受
    allowed |= {2000.0 + int(y[-2:]) for y in re.findall(r"[1-4]Q(\d{2,4})|[12]H(\d{2,4})", src) for y in y if y}
    bad = []
    body = PERIOD_CODE.sub(" ", text)
    for m in NUM_TOKEN.finditer(body):
        v = _f(m.group())
        is_billion = re.match(r"\s*(?:billion|bn)\b", body[m.end():], re.I)
        is_million = re.match(r"\s*(?:million|mn)\b", body[m.end():], re.I)
        is_yi = re.match(r"\s*億", body[m.end():])
        if v not in allowed and not (is_billion and v in billion) and not (is_million and v in million) \
                and not (is_yi and v in hundred_million):
            bad.append(m.group())
    return bad
