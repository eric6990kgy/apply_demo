from datetime import date

import pytest

from app import store

QUARTERS = ["2025Q4", "2026Q1", "2026Q2", "2026Q3", "2026Q4"]


def test_series_hides_values_before_release():
    before = {x["period"]: x for x in store.series("eps", QUARTERS, date(2026, 10, 28))}
    after = {x["period"]: x for x in store.series("eps", QUARTERS, date(2026, 10, 29))}
    assert before["2026Q3"] == dict(period="2026Q3", released="2026-10-29", value=None)
    assert after["2026Q3"]["value"] == 7.15
    assert after["2026Q4"] == dict(period="2026Q4", released=None, value=None)


def test_series_never_returns_a_value_ahead_of_its_release():
    months = [f"2026-{m:02d}" for m in range(1, 13)]
    for m in range(1, 13):
        as_of = date(2026, m, 9)
        for x in store.series("monthly_revenue", months, as_of):
            assert (x["value"] is not None) == (x["released"] is not None and x["released"] <= as_of.isoformat())


def test_quarter_without_year_is_not_answered_from_other_quarters(monkeypatch):
    """7/15 問「Q3 為什麼」：今年第三季未公布、去年第三季沒有文件，不能拿別季的原因回答。"""
    from app import answer as mod
    from app.intent import Intent

    monkeypatch.setattr(mod.narrative, "run", lambda *a, **k: pytest.fail("不該進入檢索"))
    q = "Q3 毛利率為什麼下滑？"
    monkeypatch.setattr(mod, "classify", lambda *a, **k: Intent("narrative", q, ["gross_margin"], "2025Q3", None, None, None, "llm"))
    out = mod.answer(q, date(2026, 7, 15))
    assert out["type"] == "not_published"
    assert "2026 年第三季" in out["answer"] and "2026/10/29" in out["answer"]


def test_unfinished_quarter_without_release_date(monkeypatch):
    from app import answer as mod
    from app.intent import Intent

    monkeypatch.setattr(mod.narrative, "run", lambda *a, **k: pytest.fail("不該進入檢索"))
    q = "2026 年第四季毛利率為什麼下滑？"
    monkeypatch.setattr(mod, "classify", lambda *a, **k: Intent("narrative", q, ["gross_margin"], "2026Q4", None, None, None, "llm"))
    out = mod.answer(q, date(2026, 12, 28))
    assert out["type"] == "not_published" and "還沒結束" in out["answer"]


def test_explicit_last_year_is_kept(monkeypatch):
    from app import answer as mod
    from app.intent import Intent

    seen = {}
    def run(question, lang, as_of, period, event, search=""):
        seen["period"] = period
        return {"type": "not_found", "answer": None}
    monkeypatch.setattr(mod.narrative, "run", run)
    q = "去年第三季毛利率為什麼下滑？"
    monkeypatch.setattr(mod, "classify", lambda *a, **k: Intent("narrative", q, ["gross_margin"], "2025Q3", None, None, None, "llm"))
    mod.answer(q, date(2026, 7, 15))
    assert seen["period"] == "2025Q3"


@pytest.mark.parametrize("q, as_of, period", [("how much is the q2 eps", date(2026, 5, 12), "2026Q2"),
                                             ("第三季毛利率是多少？", date(2026, 6, 15), "2026Q3"),
                                             ("12 月營收多少？", date(2026, 12, 28), "2026-12")])
def test_metric_without_year_says_not_published(q, as_of, period):
    from app.answer import answer
    out = answer(q, as_of)
    assert out["type"] == "not_published" and out["period"] == period


def test_metric_with_last_year_written_is_kept():
    from app.answer import answer
    assert answer("去年第三季毛利率是多少？", date(2026, 6, 15))["period"] == "2025Q3"
    assert answer("2025Q3 毛利率是多少？", date(2026, 6, 15))["period"] == "2025Q3"
