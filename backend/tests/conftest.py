import csv
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "pipeline"))

from common import AI_READY  # noqa: E402


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """測試不連外部 LLM，也不寫進正式的問答日誌。"""
    from app import cache, llm, qalog

    def offline(*_, **__):
        raise llm.LLMUnavailable("測試環境不連外")
    monkeypatch.setattr(llm, "_post", offline)
    monkeypatch.setattr(qalog, "LOG_DB", tmp_path / "app.db")
    monkeypatch.setattr(cache, "CACHE_DB", tmp_path / "cache.db")


@pytest.fixture(scope="session")
def metrics():
    with open(AI_READY / "metrics.csv", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["value"] = float(r["value"])
    return rows


@pytest.fixture(scope="session")
def M(metrics):
    """M(period, metric, doc_type) → 數值。"""
    idx = {(r["period"], r["metric"], r["doc_type"]): r["value"] for r in metrics}
    return lambda period, metric, doc_type="financial_report": idx[(period, metric, doc_type)]
