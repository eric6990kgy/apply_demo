"""S2 敘述題：統一格式、時間點過濾、數字驗證、第二模型複核、路由與年度解析。全部使用假模型。"""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import llm, prompts, store
from app.answer import answer
from app.main import app
from app.nlu import summary_event
from app.schemas import Answer
from app.validator import normalize_years, unsupported_numbers

TODAY = date(2026, 12, 28)
TEXT = "第三季毛利率由第二季下滑約1.00 個百分點至36.67%，主要因記憶體成本大幅上漲。營收789.50 億元。"


def chunk(**k):
    return store.Chunk(**{**dict(doc_id="transcript_2026Q3", doc_type="transcript", period="2026Q3", page=2, text=TEXT,
                                 published_at=date(2026, 11, 6), score=1.0, title="2026Q3 法說會逐字稿"), **k})


@pytest.fixture
def fake(monkeypatch):
    """fake(生成結果, 複核結果)：複核結果給 None 代表複核模型不可用。"""
    def setup(out, verdicts=()):
        def gen(model, system, *_):
            if system == prompts.CLASSIFY_SYSTEM:          # 判斷層退回規則
                raise llm.LLMUnavailable("測試")
            if model == llm.review_model():
                if verdicts is None:
                    raise llm.LLMUnavailable("忙線")
                return {"verdicts": [{"id": i, "supported": v} for i, v in enumerate(verdicts)]}
            return out
        monkeypatch.setattr(llm, "embed", lambda texts, **_: [[0.0] * llm.EMBED_DIM for _ in texts])
        monkeypatch.setattr(llm, "generate_json", gen)
        monkeypatch.setattr(store, "search_docs", lambda *_, **__: [chunk()])
    return setup


def out(summary, *points, status="answered"):
    return {"status": status, "summary": summary, "summary_sources": [1],
            "points": [{"text": t, "sources": [1]} for t in points]}


def test_narrative_has_points_with_citations(fake):
    fake(out("毛利率下滑主要因記憶體成本上漲。", "第三季毛利率為 36.67%。"), [True, True])
    r = answer("第三季毛利率為什麼下滑？", TODAY)
    assert r["type"] == "narrative" and r["reviewed"] and r["validated"]
    assert r["points"] == [{"text": "第三季毛利率為 36.67%。", "citations": [1]}]
    assert (r["citations"][0]["id"], r["citations"][0]["page"]) == (1, 2)


def test_sentence_with_invented_number_is_removed(fake):
    fake(out("毛利率下滑主要因記憶體成本上漲。", "毛利率為 35.1%。"), [True])
    r = answer("第三季毛利率為什麼下滑？", TODAY)
    assert "35.1" not in str(r) and r["points"] == [] and r["validated"] is False


def test_sentence_rejected_by_reviewer_is_removed(fake):
    fake(out("毛利率下滑主要因記憶體成本上漲。", "公司因此裁員。"), [True, False])
    assert "裁員" not in str(answer("第三季毛利率為什麼下滑？", TODAY))


def test_nothing_left_means_not_found(fake):
    fake(out("公司因此裁員。"), [False])
    r = answer("第三季毛利率為什麼下滑？", TODAY)
    assert r["type"] == "not_found" and "沒有找到" in r["answer"]


def test_reviewer_down_is_disclosed(fake):
    fake(out("毛利率下滑主要因記憶體成本上漲。"), None)
    assert answer("第三季毛利率為什麼下滑？", TODAY)["reviewed"] is False


@pytest.mark.parametrize("status,kind,reason", [
    ("refuse_undisclosed", "refused", "undisclosed"), ("refuse_advice", "refused", "advice"),
    ("out_of_scope", "out_of_scope", None), ("not_found", "not_found", None)])
def test_status_uses_fixed_sentences(fake, status, kind, reason):
    fake({"status": status, "summary": "模型自己寫的話", "summary_sources": [], "points": []})
    r = answer("公司有什麼秘密？", TODAY)
    assert (r["type"], r["refusal_reason"]) == (kind, reason) and "模型自己寫的話" not in str(r)


def test_llm_down_only_affects_narrative():
    assert answer("研華的減碳目標是什麼？", TODAY)["type"] == "error"
    assert answer("最新一季 EPS？", TODAY)["type"] == "metric"


@pytest.mark.parametrize("q,d", [("最新一季 EPS？", TODAY), ("第三季 EPS", date(2026, 10, 28)), ("可以買嗎？", TODAY),
                                 ("明年營收？", TODAY), ("研華的減碳目標？", TODAY)])
def test_every_answer_uses_the_same_format(q, d):
    assert set(answer(q, d)) == set(Answer.model_fields)


def test_search_never_returns_future_documents():
    v = store._vec().execute("SELECT vec FROM embeddings LIMIT 1").fetchone()[0]
    for m in range(1, 13):
        for day in (1, 11, 28):
            d = date(2026, m, day)
            assert all(h.published_at <= d for h in store.search_docs("第三季營收 CEO", list(v), d, 50, "2026Q3"))


def test_product_question_before_and_after_board_day(fake):
    r = answer("第三季產品線表現如何？", date(2026, 10, 28))
    assert r["type"] == "not_published" and "2026/10/29" in r["answer"]
    fake(out("毛利率下滑主要因記憶體成本上漲。"), [True])
    assert "法說會預計 2026/11/04" in answer("第三季產品線表現如何？", date(2026, 10, 30))["answer"]


@pytest.mark.parametrize("text,bad", [
    ("Revenue was NT$78.95 billion in Q3 2026.", []), ("Revenue was NT$79.95 billion.", ["79.95"]),
    ("2026 年第三季毛利率 36.67%", []), ("2026年第4季", []), ("毛利率 36.7%", ["36.7"])])
def test_number_conversion_rules(text, bad):
    assert unsupported_numbers(text, "2026Q3 " + TEXT) == bad


def test_year_normalization():
    assert normalize_years("於119年達成、二〇二七年一月接任") == "於2030年達成、2027年一月接任"
    assert normalize_years("113-114年度重大主題") == "2024-2025年度重大主題"
    assert normalize_years("營收年增 125%、滿 120 年以上") == "營收年增 125%、滿 120 年以上"


def test_comma_only_joins_thousands():
    assert unsupported_numbers("範疇 1、2 及 3", "範疇1,2 及3") == []
    assert unsupported_numbers("營收 32,440", "營收 32,440 百萬元") == []


@pytest.mark.parametrize("q,period", [
    ("去年第三季 EPS", "2025Q3"), ("2026Q2 EPS", "2026Q2"), ("去年營收", "2025FY"), ("今年配多少股利？", "2025FY"),
    ("Q3 營收比去年成長多少", "2026Q3"), ("今年營收", "2026Q3"), ("今年全年營收", "2026FY")])
def test_relative_year(q, period):
    assert answer(q, TODAY)["period"] == period


def test_source_endpoint_respects_as_of():
    c = TestClient(app)
    assert c.get("/api/source/transcript_2026Q3/2", params={"as_of": "2026-11-05"}).status_code == 403
    assert "毛利率" in c.get("/api/source/transcript_2026Q3/2", params={"as_of": "2026-11-06"}).json()["text"]
    assert c.get("/api/source/transcript_2026Q3/99").status_code == 404


def test_markdown_page_counts_match_pdf():
    """T2：每份 PDF 的頁數與 Markdown 檔數一致。"""
    import pymupdf
    from common import doc_path, load_manifest
    for r in load_manifest():
        if r["doc_type"] != "monthly_revenue":
            with pymupdf.open(doc_path(r)) as pdf:
                assert len(list((store.PAGES / r["doc_id"]).glob("p*.md"))) == len(pdf), r["doc_id"]


@pytest.mark.parametrize("q,d,doc", [
    ("幫我總結一下近期股東會議的內容", TODAY, "pr_2026-05-29 agm_minutes_115"),
    ("幫我總結一下近期股東會議的內容", date(2026, 6, 1), "pr_2026-05-29"),
    ("總結最近一次法說會的重點", TODAY, "transcript_2026Q3"),
    ("總結最近一次法說會的重點", date(2026, 11, 5), "slides_2026Q3"),
    ("Summarize the latest earnings call", date(2026, 11, 3), "transcript_2026H1"),
    ("摘要最近的新聞稿", TODAY, "pr_2026-11-05")])
def test_summary_reads_latest_whole_document(q, d, doc):
    hits = store.event_chunks(summary_event(q), d)
    assert " ".join(dict.fromkeys(h.doc_id for h in hits)) == doc and all(h.published_at <= d for h in hits)
    assert all(a.page <= b.page for a, b in zip(hits, hits[1:]) if a.doc_id == b.doc_id)


def test_ordinary_question_is_not_a_summary():
    assert summary_event("第三季毛利率為什麼下滑？") is None and summary_event("股東會什麼時候開？") is None


def test_rejected_summary_is_rewritten_once(fake, monkeypatch):
    fake(out("毛利率為 35.1%。", "主要因記憶體成本上漲。"), [True])
    base, drafts = llm.generate_json, []

    def gen(model, system, user, *a):
        if system != prompts.ANSWER_SYSTEM:
            return base(model, system, user, *a)
        drafts.append(user)
        return out("毛利率為 36.67%。") if "<rejected>" in user else base(model, system, user, *a)
    monkeypatch.setattr(llm, "generate_json", gen)
    r = answer("第三季毛利率為什麼下滑？", TODAY)
    assert "36.67" in r["answer"] and "35.1" not in str(r) and len(drafts) == 2 and "35.1" in drafts[1]


def test_rewrite_that_fails_again_keeps_the_verified_points(fake):
    fake(out("毛利率為 35.1%。", "主要因記憶體成本上漲。"), [True])
    r = answer("第三季毛利率為什麼下滑？", TODAY)
    assert r["type"] == "narrative" and "35.1" not in str(r) and [p["text"] for p in r["points"]] == ["主要因記憶體成本上漲。"]
