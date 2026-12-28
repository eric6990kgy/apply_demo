"""T4 時間點掃描：逐日檢查，任何查詢都不能拿到 as_of 之後才公開的資料。"""
from datetime import date, timedelta

import pytest

from app import store
from app.answer import answer

START, END = date(2026, 1, 1), date(2026, 12, 28)


def _days():
    d = START
    while d <= END:
        yield d
        d += timedelta(days=1)


@pytest.mark.parametrize("quarter", [1, 2, 3, 4])      # 分成四段，可以平行跑（scripts/run_tests.ps1）
def test_no_future_data_daily_sweep(quarter):
    pairs = store._q("SELECT DISTINCT metric, period FROM metrics", [])
    checked = 0
    for d in (x for x in _days() if (x.month + 2) // 3 == quarter):
        for metric, period in pairs:
            r = store.get_metric(metric, period, d)
            if r:
                assert r.published_at <= d, f"{d}: {metric} {period} 取到 {r.published_at} 公開的資料"
                checked += 1
        n_docs = store.corpus(d)["documents"]
        assert n_docs == store._q("SELECT count(*) FROM documents WHERE published_at <= ?", [d])[0][0]
    assert checked > 1000 or quarter == 1


def test_sweep_covers_every_day():
    assert sum(1 for x in _days() if (x.month + 2) // 3 in (1, 2, 3, 4)) == (END - START).days + 1


def test_latest_quarter_switches_on_board_day():
    assert store.latest_period("eps", date(2026, 10, 28)) == "2026Q2"
    assert store.latest_period("eps", date(2026, 10, 29)) == "2026Q3"


def test_source_upgrades_when_report_is_published():
    assert store.get_metric("eps", "2026Q3", date(2026, 10, 30)).doc_type == "press_release"
    assert store.get_metric("eps", "2026Q3", date(2026, 11, 6)).doc_type == "financial_report"


def test_monthly_revenue_published_on_10th():
    assert store.latest_period("monthly_revenue", date(2026, 12, 9), "month") == "2026-10"
    assert store.latest_period("monthly_revenue", date(2026, 12, 10), "month") == "2026-11"


def test_dividend_proposed_then_approved():
    assert store.get_metric("cash_dividend", "2025FY", date(2026, 2, 25)) is None
    assert "董事會" in store.get_metric("cash_dividend", "2025FY", date(2026, 3, 1)).note
    assert "股東會" in store.get_metric("cash_dividend", "2025FY", date(2026, 6, 1)).note


def test_answers_never_cite_future_documents():
    qs = ["最新一季 EPS？", "第三季營收", "上個月營收", "今年配多少股利？", "What was gross margin last quarter?"]
    for d in [date(2026, m, day) for m in range(1, 13) for day in (1, 15, 28)]:
        for q in qs:
            for c in answer(q, d)["citations"]:
                assert date.fromisoformat(c["published_at"]) <= d, (d, q, c)
