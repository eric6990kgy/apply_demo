"""LLM 結果快取（data/index/cache.db）。

鍵包含 prompt 版本、模型與資料檔時間，任何一項改變就自動失效。只存問題的雜湊，不存問題文字。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime

from . import llm, prompts, store

CACHE_DB = store.ROOT / "data" / "index" / "cache.db"


def _key(kind: str, parts: tuple) -> str:
    data = [p.stat().st_mtime_ns if p.exists() else 0 for p in (store.DB_PATH, store.VEC_PATH)]
    raw = [kind, prompts.PROMPT_VERSION, llm.answer_model(), llm.review_model(), data, *parts]
    return hashlib.sha256(json.dumps(raw, ensure_ascii=False, default=str).encode()).hexdigest()


def _connect() -> sqlite3.Connection:
    CACHE_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(CACHE_DB, timeout=5)
    con.execute("CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, value TEXT, created TEXT)")
    return con


def get(kind: str, *parts) -> dict | None:
    con = _connect()
    try:
        row = con.execute("SELECT value FROM cache WHERE key=?", [_key(kind, parts)]).fetchone()
    finally:
        con.close()
    return json.loads(row[0]) if row else None


def put(kind: str, *parts, value: dict) -> None:
    con = _connect()
    try:
        with con:
            con.execute("INSERT OR REPLACE INTO cache VALUES (?,?,?)",
                        [_key(kind, parts), json.dumps(value, ensure_ascii=False), datetime.now().isoformat()])
    finally:
        con.close()
