"""S1 Review 後的修正：未公布說明、未公開資訊外洩、預測類問題拒答。"""
from datetime import date

import pytest

from app import answer as answer_mod
from app import store
from app.answer import answer

BEFORE, AFTER, TODAY = date(2026, 10, 28), date(2026, 10, 30), date(2026, 12, 28)


def test_latest_quarter_mentions_pending_quarter():
    r = answer("最新一季 EPS？", BEFORE)
    assert "5.20 元" in r["answer"] and "2026 年第三季尚未公布，預計 2026/10/29 公布" in r["answer"]
    assert "Q3 2026 has not been reported yet" in answer("What is the latest EPS?", BEFORE)["answer"]


@pytest.mark.parametrize("d", [AFTER, TODAY])
def test_no_pending_note_once_reported(d):
    assert "尚未公布" not in answer("最新一季 EPS？", d)["answer"]


@pytest.mark.parametrize("q", ["第三季 EPS", "Q3 2026 EPS?", "最新一季 EPS？"])
def test_unpublished_figure_never_leaks(q):
    r = answer(q, BEFORE)
    assert "7.15" not in str(r) and "2026/10/29" in r["answer"]


def test_upcoming_disclosures_have_no_title():
    assert all("title" not in e for e in store.disclosure_status("2026Q3", BEFORE)["upcoming"])


def test_comparative_column_is_not_a_release_date():
    # 2025Q3 只出現在 2026Q3 財報的比較欄，不能說成「預計 2026/11 公布」
    assert store.expected_release("eps", "2025Q3", BEFORE) is None
    assert store.expected_release("eps", "2025Q4", date(2026, 2, 1)) == date(2026, 2, 26)


@pytest.mark.parametrize("q", [
    "明年營收會成長多少？", "下一季 EPS 多少？", "下季毛利率展望？", "預估全年營收", "公司財測是多少？",
    "What is your revenue forecast for next year?", "Will EPS grow in 2027?", "Any guidance on gross margin?"])
def test_forecast_refused_before_any_lookup(q, monkeypatch):
    def boom(*_):
        raise AssertionError("拒答題不應查資料")
    monkeypatch.setattr(answer_mod.store, "_q", boom)
    r = answer(q, TODAY)
    assert r["refused"] and r["type"] == "refused" and "IR@advantech.com.tw" in r["answer"]
    assert r["figures"] == [] and r["citations"] == []


@pytest.mark.parametrize("q", [
    "最新一季 EPS 是多少？", "第三季毛利率是多少？", "上個月營收年增多少？", "今年配多少股利？", "前三季累計營收",
    "What was revenue in Q2 2026?", "第三季 EPS 優於預期嗎？", "下一季 EPS 什麼時候公布？"])
def test_normal_questions_not_refused(q):
    assert not answer(q, TODAY)["refused"]
