"""T5 數字驗證器與 API。"""
from datetime import date

from fastapi.testclient import TestClient

from app.answer import answer, validate_numbers
from app.main import app

client = TestClient(app)
D = date(2026, 12, 28)


def test_validator_flags_numbers_not_in_source():
    assert validate_numbers("EPS 為 7.15 元", "研華 2026 年第三季 EPS 為 7.15 元") == []
    assert validate_numbers("EPS 為 7.51 元", "研華 2026 年第三季 EPS 為 7.15 元") == ["7.51"]


def test_wrong_llm_rewrite_is_blocked():
    def bad_llm(**_):
        return "研華 2026 年第三季每股盈餘約 7.5 元，表現亮眼。"
    r = answer("最新一季 EPS？", D, rewrite=bad_llm)
    assert r["validated"] is False and "7.15" in r["answer"] and "7.5 元" not in r["answer"]


def test_good_llm_rewrite_passes():
    def good_llm(**_):
        return "研華 2026 年第三季每股盈餘為 7.15 元，資料來自合併財報。"
    r = answer("最新一季 EPS？", D, rewrite=good_llm)
    assert r["validated"] is True and r["answer"].startswith("研華 2026 年第三季每股盈餘為 7.15 元")


def test_api_ask_zh_and_en():
    r = client.post("/api/ask", json={"question": "最新一季 EPS？", "as_of": "2026-10-28"}).json()
    assert r["figures"][0]["value"] == 5.2 and r["citations"][0]["page"] == 9
    r = client.post("/api/ask", json={"question": "What was revenue in Q3 2026?", "as_of": "2026-12-28"}).json()
    assert r["lang"] == "en" and "32.44 billion" in r["answer"]


def test_api_timeline_and_corpus():
    tl = client.get("/api/timeline").json()
    assert len(tl) == 34 and tl[0]["date"] <= tl[-1]["date"]
    c = client.get("/api/corpus", params={"as_of": "2026-11-05"}).json()
    assert c["latest_quarter"] == "2026Q3" and c["latest_month"] == "2026-09"  # 10 月營收要到 11/10 才公布


def test_api_file_blocked_before_published():
    assert client.get("/api/files/fr_2026Q3", params={"as_of": "2026-11-01"}).status_code == 403
    assert client.get("/api/files/fr_2026Q3", params={"as_of": "2026-11-07"}).status_code == 200
