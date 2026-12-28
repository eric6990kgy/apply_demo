"""FastAPI 後端。前端只透過這些 REST API 取得資料。"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import store
from .answer import answer
from .schemas import Answer

ROOT = Path(__file__).resolve().parents[2]
LOG_DB = ROOT / "data" / "index" / "app.db"

app = FastAPI(title="Advantech IR AI Assistant (prototype)", version="0.3.0-s3")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


def _log(q: str, as_of: date, res: dict) -> None:
    LOG_DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(LOG_DB) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS qa_log(ts TEXT, question TEXT, as_of TEXT, lang TEXT,
                       route TEXT, type TEXT, answered INTEGER, refused INTEGER, citations TEXT)""")
        con.execute("INSERT INTO qa_log VALUES (?,?,?,?,?,?,?,?,?)",
                    (datetime.now().isoformat(timespec="seconds"), q, as_of.isoformat(), res["lang"],
                     res.get("route"), res["type"], int(res["type"] in ("metric", "narrative")), int(res["refused"]),
                     json.dumps([c["doc_id"] for c in res["citations"]])))


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    as_of: date | None = None
    previous: str | None = Field(default=None, max_length=500)     # 上一題，供追問補齊


@app.get("/api/health")
def health():
    return {"ok": True, "version": app.version}


@app.get("/api/timeline")
def get_timeline():
    return store.timeline()


@app.get("/api/corpus")
def get_corpus(as_of: date | None = None):
    return store.corpus(as_of or date.today())


@app.get("/api/series")
def get_series(as_of: date | None = None):
    """首頁圖表：2026 年每月營收（百萬元）與各季 EPS（元）。"""
    as_of = as_of or date.today()
    return {"months": store.series("monthly_revenue", [f"2026-{m:02d}" for m in range(1, 13)], as_of),
            "quarters": store.series("eps", ["2025Q4", "2026Q1", "2026Q2", "2026Q3", "2026Q4"], as_of)}


@app.post("/api/ask", response_model=Answer)
def ask(body: AskIn):
    as_of = body.as_of or date.today()
    res = answer(body.question, as_of, previous=body.previous)
    _log(body.question, as_of, res)
    return res


@app.get("/api/source/{doc_id}/{page}")
def get_source(doc_id: str, page: int, as_of: date | None = None):
    doc = store.document(doc_id)
    if not doc:
        raise HTTPException(404, "document not found")
    if date.fromisoformat(doc["published_at"]) > (as_of or date.today()):
        raise HTTPException(403, "document not yet published at as_of")
    text = store.page_markdown(doc_id, page)
    if text is None:
        raise HTTPException(404, "page not found")
    return {"doc_id": doc_id, "page": page, "title": doc["title"], "text": text}


@app.get("/api/files/{doc_id}")
def get_file(doc_id: str, as_of: date | None = None):
    doc = store.document(doc_id)
    if not doc:
        raise HTTPException(404, "document not found")
    if as_of and date.fromisoformat(doc["published_at"]) > as_of:
        raise HTTPException(403, "document not yet published at as_of")
    path = ROOT / doc["path"]
    media = "application/pdf" if path.suffix == ".pdf" else "text/csv"
    return FileResponse(path, media_type=media, filename=None)
