"""S4：問答紀錄、後台統計與評測報告 API。"""
import sqlite3
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import qalog
from app.main import app

client = TestClient(app)


def res(type_, refused=False, interpreted=None):
    return dict(lang="zh", route="x", type=type_, refused=refused, citations=[], interpreted=interpreted)


def add(q, type_, **k):
    qalog.write(q, date(2026, 12, 28), res(type_, **k))


def test_stats_counts_topics_and_unanswered():
    add("第三季毛利率是多少？", "metric")
    add("為什麼？", "narrative", interpreted="第三季毛利率為什麼下滑？")
    add("員工餐廳好吃嗎？", "not_found")
    add("員工餐廳好吃嗎？", "not_found")
    add("現在可以買嗎？", "refused", refused=True)
    add("台積電營收？", "out_of_scope")
    s = client.get("/api/admin/stats").json()
    assert (s["total"], s["answered"], s["unanswered"], s["refused"], s["out_of_scope"]) == (6, 2, 2, 1, 1)
    topics = {t["topic"]: t["count"] for t in s["topics"]}
    assert topics == {"毛利率與成本": 2, "其他": 2}          # 拒答與超出範圍不算熱門議題
    assert s["missing"][0]["question"] == "員工餐廳好吃嗎？" and s["missing"][0]["count"] == 2


def test_ask_is_logged_once():
    client.post("/api/ask", json={"question": "第三季 EPS 是多少？", "as_of": "2026-12-28"})
    s = client.get("/api/admin/stats").json()
    assert s["total"] == 1 and s["recent"][0]["question"] == "第三季 EPS 是多少？"


def test_old_log_is_migrated_as_dev():
    con = sqlite3.connect(qalog.LOG_DB)
    with con:
        con.execute("""CREATE TABLE qa_log(ts TEXT, question TEXT, as_of TEXT, lang TEXT, route TEXT, type TEXT,
                       answered INTEGER, refused INTEGER, citations TEXT)""")
        con.execute("INSERT INTO qa_log VALUES (datetime('now','localtime'),'舊題','2026-12-28','zh','metric','metric',1,0,'[]')")
    con.close()
    add("新題", "metric")
    s = client.get("/api/admin/stats").json()
    assert s["total"] == 1 and s["dev_count"] == 1
    assert client.get("/api/admin/stats", params={"include_dev": True}).json()["total"] == 2


@pytest.mark.parametrize("q, topic", [("今年配多少股利？", "股利與股東會"), ("What was EPS?", "EPS 與獲利"), ("淨零目標？", "ESG 與永續"),
                                      ("誰會接任執行長？", "公司治理與人事"), ("第三季營收", "營收"), ("在手訂單多少", "訂單與需求"),
                                      ("How much was paid last year?", "其他")])
def test_topic(q, topic):
    assert qalog.topic_of(q) == topic


def test_eval_endpoint(monkeypatch, tmp_path):
    monkeypatch.setattr(qalog, "EVAL_FILE", tmp_path / "none.json")
    assert client.get("/api/eval/latest").status_code == 404
    (tmp_path / "none.json").write_text('{"kpis": []}', encoding="utf-8")
    assert client.get("/api/eval/latest").json() == {"kpis": []}


# ---- 第一次評測抓到的錯
@pytest.mark.parametrize("q, blocked", [
    ("Who will be Advantech's next CEO?", False), ("When is the new plant expected to be completed?", False),
    ("Will Q1 2027 revenue beat Q4?", True), ("What will December revenue be?", True),
    ("Is EPS expected to rise?", True), ("Will demand hold up?", True), ("What is your forecast?", True)])
def test_english_forecast_rule(q, blocked):
    from app.nlu import is_forecast
    assert is_forecast(q) is blocked


def test_validator_accepts_usd_million_conversion():
    from app.validator import unsupported_numbers
    src = "Edge AI 營收達6.03 億美元，占總營收24.5%"
    assert unsupported_numbers("US$603 million, 24.5% of revenue", src) == []
    assert unsupported_numbers("US$0.603 billion", src) == []
    assert unsupported_numbers("US$630 million", src) == ["630"]


def test_agm_date_is_not_answered_with_earnings_dates(monkeypatch):
    from app import answer as mod
    from app.intent import Intent
    monkeypatch.setattr(mod, "classify", lambda *a, **k: Intent("timing", "2026 年股東常會是哪一天？"))
    monkeypatch.setattr(mod.narrative, "run", lambda *a, **k: {"type": "not_found", "answer": None})
    assert mod.answer("2026 年股東常會是哪一天？", date(2026, 12, 28))["route"] == "narrative"


def test_monthly_revenue_answer_has_no_quarter_note(monkeypatch):
    from app import answer as mod
    from app.intent import Intent
    monkeypatch.setattr(mod, "classify", lambda *a, **k: Intent("metric", "November revenue?", ["monthly_revenue"], "2026-11", "latest_quarter"))
    assert "not been reported" not in mod.answer("What was monthly revenue in November 2026?", date(2026, 12, 28))["answer"]


def test_english_question_searches_in_chinese(monkeypatch):
    from app import llm, narrative, store
    seen = []
    monkeypatch.setattr(llm, "embed", lambda t, **k: seen.append(t[0]) or [[0.0]])
    monkeypatch.setattr(store, "search_docs", lambda q, *a: seen.append(q) or [])
    narrative.run("How large is the order backlog?", "en", date(2026, 12, 28), None, None, "在手訂單有多少")
    assert seen[0] == "在手訂單有多少" and "在手訂單" in seen[1]
