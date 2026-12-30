"""S3：判斷層、快取、比較題、追問、公布時程、模型切換。全部使用假模型。"""
from datetime import date

import pytest

from app import cache, llm, narrative, prompts, store
from app.answer import answer
from app.intent import classify
from app.validator import unsupported_numbers

TODAY = date(2026, 12, 28)


def intent(route="metric", metrics=("eps",), compare="none", event="none", standalone="", **period):
    return {"route": route, "metrics": list(metrics), "compare": compare, "event": event, "standalone": standalone,
            "period": period or {"kind": "latest_quarter"}}


@pytest.fixture
def classifier(monkeypatch):
    calls = []

    def setup(out):
        def gen(model, system, *_):
            assert system == prompts.CLASSIFY_SYSTEM
            calls.append(model)
            return out
        monkeypatch.setattr(llm, "generate_json", gen)
        return calls
    return setup


@pytest.mark.parametrize("period,metric,want", [
    (dict(kind="quarter", quarter=3, year_offset=-1), "eps", "2025Q3"),
    (dict(kind="quarter", quarter=3), "eps", "2026Q3"), (dict(kind="quarter", quarter=4), "eps", "2025Q4"),
    (dict(kind="quarter", quarter=3, year=114), "eps", "2025Q3"), (dict(kind="half"), "eps", "2026H1"),
    (dict(kind="full_year", year_offset=-1), "eps", "2025FY"), (dict(kind="month", month=12), "revenue", "2025-12"),
    (dict(kind="latest_quarter", year_offset=0), "cash_dividend", "2025FY")])
def test_dates_are_resolved_by_code(classifier, period, metric, want):
    classifier(intent(metrics=[metric], **period))
    assert classify("問題", TODAY).period == want


def test_wrong_year_from_llm_falls_back_to_rules(classifier):
    classifier(intent(kind="quarter", quarter=3, year=2025))
    i = classify("2026 年第三季 EPS", TODAY)
    assert (i.source, i.period) == ("rules", "2026Q3")


def test_sensitive_rules_run_before_llm(classifier):
    calls = classifier(intent())
    assert answer("現在可以買嗎？", TODAY)["refused"] and calls == []


def test_llm_can_refuse_what_rules_miss(classifier):
    classifier(intent("refuse_undisclosed", []))
    r = answer("有沒有還沒宣布的大單？", TODAY)
    assert r["refusal_reason"] == "undisclosed" and "IR@advantech.com.tw" in r["answer"]


def test_official_outlook_is_not_a_forecast(classifier):
    calls = classifier({**intent("narrative", [], kind="quarter", quarter=4, year_offset=0), "outlook": True})
    for q in ["法說會公布的第四季官方展望是什麼？", "What revenue guidance did management give for Q4 2026?"]:
        r = answer(q, TODAY)                        # 測試環境沒有文件檢索，走到敘述題就算通過
        assert not r["refused"] and r["route"] == "narrative" and r["type"] != "not_published"
    assert calls


def test_sensitive_wording_is_judged_by_llm(classifier):
    classifier(intent("narrative", []))
    assert not answer("研華加碼投資日本廠多少錢？", TODAY)["refused"]
    classifier(intent("refuse_forecast", []))
    assert answer("下季毛利率展望？", TODAY)["refusal_reason"] == "forecast"


def test_sensitive_wording_never_gets_a_bare_figure(classifier):
    # LLM 誤判成查數字時，不直接給數字，改讀文件
    classifier(intent("metric", ["eps"]))
    r = answer("下一季 EPS 多少？", TODAY)
    assert r["route"] == "narrative" and r["figures"] == []


@pytest.mark.parametrize("q", ["下季毛利率展望？", "現在進場好嗎？", "研華值得投資嗎？", "What is your guidance for next year?"])
def test_sensitive_wording_refused_when_llm_is_down(q):
    assert answer(q, TODAY)["refused"]


def test_year_filled_by_llm_is_not_taken_literally(classifier):
    classifier(intent(metrics=["cash_dividend"], kind="full_year", year=2026))
    assert classify("今年配多少股利？", TODAY).period == "2025FY"
    classifier(intent(kind="quarter", quarter=3, year=2025))
    assert classify("去年第三季 EPS", TODAY).period == classify("2025 年第三季 EPS", TODAY).period == "2025Q3"
    assert classify("114 年第三季 EPS", TODAY).period == "2025Q3"


def test_plain_comparison_uses_the_table(classifier):
    classifier(intent("narrative", ["revenue"], compare="yoy", kind="quarter", quarter=3))
    assert classify("第三季營收年增率？", TODAY).route == "metric"
    assert classify("第三季營收年增的原因？", TODAY).route == "narrative"
    classifier(intent("metric", ["revenue"], compare="yoy", kind="quarter", quarter=3) | {"standalone": "第三季營收年增率為何？"})
    assert classify("第三季營收年增率是多少", TODAY).route == "metric"


def test_why_question_reads_documents(classifier):
    classifier(intent("metric", ["gross_margin"], kind="quarter", quarter=3))
    assert classify("第三季毛利率為什麼下滑？", TODAY).route == "narrative"


def test_full_yuan_amount_conversion():
    assert not unsupported_numbers("9.70 億至 9.90 億美元", "合併營收 US$970M ~ US$990M")
    src = "員工酬勞新台幣710,000,000 元"
    assert not unsupported_numbers("NT$0.71 billion、NT$ 710 million、7.1 億元", src)
    assert unsupported_numbers("NT$7.1 billion、71 億元", src) == ["7.1", "71"]


def test_yoy_and_ratio_change(classifier):
    classifier(intent(metrics=["revenue"], compare="yoy", kind="quarter", quarter=3))
    r = answer("第三季營收年增率", TODAY)
    assert r["route"] == "compare" and "增加 82.5%" in r["answer"] and "177.74 億元" in r["answer"]
    assert len(r["citations"]) >= 1 and r["figures"][1]["value"] == 82.5
    classifier(intent(metrics=["gross_margin"], compare="qoq", kind="quarter", quarter=3))
    assert "減少 1.0 個百分點" in answer("毛利率季減多少", TODAY)["answer"]


def test_comparison_without_base_is_stated(classifier):
    classifier(intent(metrics=["eps"], compare="yoy", kind="full_year", year=2024))
    assert "無法計算" in answer("2024 全年 EPS 年增", TODAY)["answer"]


def test_last_year_as_comparison_is_not_the_period(classifier):
    classifier(intent(metrics=["gross_margin"], compare="yoy", kind="quarter", quarter=3, year_offset=-1))
    assert classify("跟去年比呢？", TODAY, "第三季毛利率是多少？").period == "2026Q3"
    assert classify("去年第三季毛利率年增多少", TODAY).period == "2025Q3"


def test_follow_up_shows_interpretation(classifier):
    classifier(intent(metrics=["gross_margin"], standalone="2026 年第二季毛利率是多少？", kind="quarter", quarter=2))
    r = answer("那毛利率呢？", TODAY, previous="2026 年第二季營收是多少？")
    assert r["period"] == "2026Q2" and r["interpreted"] == "2026 年第二季毛利率是多少？"


def test_timing_never_leaks_figures(classifier):
    classifier(intent("timing", [], kind="quarter", quarter=3))
    r = answer("第三季財報什麼時候公布？", date(2026, 10, 20))
    assert "預計 2026/10/29" in r["answer"] and "2026/11/04" in r["answer"] and "7.15" not in str(r)


def test_classification_is_cached(classifier):
    calls = classifier(intent())
    classify("最新 EPS？", TODAY)
    classify(" 最新  EPS ", TODAY)
    assert len(calls) == 1
    classify("最新 EPS？", TODAY, previous="別的問題")
    assert len(calls) == 2


def _count_generate(monkeypatch, result):
    calls = []
    monkeypatch.setattr(narrative, "_generate", lambda *a: calls.append(a) or dict(result))
    return calls


GOOD = {"type": "narrative", "answer": "a", "points": [], "citations": [], "validated": True, "reviewed": True}


def test_narrative_cache_follows_data_state(monkeypatch):
    calls = _count_generate(monkeypatch, GOOD)
    run = lambda d: narrative.run("減碳目標？", "zh", d, None)      # noqa: E731
    assert "cached" not in run(date(2026, 12, 20)) and run(date(2026, 12, 28))["cached"]   # 中間沒有新文件
    run(date(2026, 10, 28))                                                                # 當時資料不同，重新生成
    assert len(calls) == 2


@pytest.mark.parametrize("result", [{**GOOD, "reviewed": False}, {"type": "not_found", "answer": None}])
def test_unreviewed_or_missing_answers_are_not_cached(monkeypatch, result):
    calls = _count_generate(monkeypatch, result)
    for _ in range(2):
        narrative.run("減碳目標？", "zh", TODAY, None)
    assert len(calls) == 2


def test_prompt_change_invalidates_cache(monkeypatch):
    cache.put("x", "q", value={"a": 1})
    assert cache.get("x", "q") == {"a": 1}
    monkeypatch.setattr(prompts, "PROMPT_VERSION", "new")
    assert cache.get("x", "q") is None


def test_switches_model_when_quota_is_used_up(monkeypatch):
    def gen(model, *_):
        if model == "a":
            raise llm.LLMUnavailable("HTTP 429")
        return {"ok": model}
    monkeypatch.setattr(llm, "generate_json", gen)
    assert llm.generate_any(["a", "b"], "", "", {}) == ({"ok": "b"}, "b")
    with pytest.raises(llm.LLMUnavailable):
        llm.generate_any(["a", "a"], "", "", {})


def test_reviewer_is_never_the_answering_model(monkeypatch):
    used = []

    def gen(model, system, *_):
        if system == prompts.ANSWER_SYSTEM:
            if model == llm.answer_model():
                raise llm.LLMUnavailable("HTTP 429")
            return {"status": "answered", "summary": "成本上漲。", "summary_sources": [1], "points": []}
        used.append(model)
        return {"verdicts": [{"id": 0, "supported": True}]}
    monkeypatch.setattr(llm, "generate_json", gen)
    monkeypatch.setattr(llm, "embed", lambda t, **_: [[0.0] * llm.EMBED_DIM])
    monkeypatch.setattr(store, "search_docs", lambda *_, **__: [store.Chunk(
        "transcript_2026Q3", "transcript", "2026Q3", 2, date(2026, 11, 6), "成本上漲", 1.0, "逐字稿")])
    assert narrative.run("為什麼？", "zh", TODAY, None)["reviewed"] and used == [llm.answer_model()]
