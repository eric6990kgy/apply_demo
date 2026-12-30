"""LLM 轉接層：所有對外的模型呼叫都集中在這裡，日後換成 Azure 只改這一檔。"""
from __future__ import annotations

import json
import os
import time
from functools import lru_cache
from pathlib import Path

import httpx

BASE = "https://generativelanguage.googleapis.com/v1beta/models/"
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
EMBED_MODEL = "gemini-embedding-2"
EMBED_DIM = 768
RETRYABLE = {429, 500, 502, 503, 504}


class LLMUnavailable(Exception):
    """沒有金鑰、額度用完或服務忙線。訊息不含金鑰。"""


@lru_cache(maxsize=1)
def _env() -> dict[str, str]:
    env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("\"'")
    return env


def setting(name: str, default: str = "") -> str:
    return os.environ.get(name) or _env().get(name) or default


def answer_model() -> str:
    return setting("GEMINI_ANSWER_MODEL", "gemini-3.5-flash-lite")


def review_model() -> str:
    return setting("GEMINI_REVIEW_MODEL", "gemini-3.1-flash-lite")


def _post(path: str, body: dict, timeout: float, retries: int, wait: float, wait_quota: bool = False) -> dict:
    key = setting("GEMINI_API_KEY")
    if not key:
        raise LLMUnavailable("尚未設定 GEMINI_API_KEY")
    reason = ""
    for i in range(retries + 1):
        try:
            r = httpx.post(BASE + path, headers={"x-goog-api-key": key}, json=body, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            reason = f"HTTP {r.status_code}" + (" 每日額度用完" if r.status_code == 429 and "PerDay" in r.text else "")
            # 免費額度是每分鐘計算，馬上重試沒有用；互動時直接交給呼叫端換模型
            if r.status_code not in RETRYABLE or (r.status_code == 429 and not wait_quota):
                break
        except httpx.HTTPError as e:
            reason = type(e).__name__
        if i < retries:
            time.sleep(wait * (i + 1))
    raise LLMUnavailable(reason)


def generate_json(model: str, system: str, user: str, schema: dict) -> dict:
    data = _post(f"{model}:generateContent", {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": schema},
    }, timeout=6, retries=2, wait=0.5)      # 平常約 1.5 秒；偶爾卡住時快點重試
    try:
        parts = data["candidates"][0]["content"]["parts"]
        return json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
    except (KeyError, IndexError, ValueError) as e:
        raise LLMUnavailable("模型回傳格式不正確") from e


def generate_any(models: list[str], system: str, user: str, schema: dict) -> tuple[dict, str]:
    """依序嘗試，前一個忙線或額度用完就換下一個。回傳結果與實際使用的模型。"""
    for i, model in enumerate(models):
        try:
            return generate_json(model, system, user, schema), model
        except LLMUnavailable:
            if i == len(models) - 1:
                raise
    raise LLMUnavailable("沒有指定模型")


def embed(texts: list[str], batch: bool = False) -> list[list[float]]:
    """batch=True 用於建索引：遇到每分鐘額度上限時等久一點再試。"""
    reqs = [{"model": f"models/{EMBED_MODEL}", "content": {"parts": [{"text": t}]},
             "outputDimensionality": EMBED_DIM} for t in texts]
    data = _post(f"{EMBED_MODEL}:batchEmbedContents", {"requests": reqs},
                 timeout=60 if batch else 5, retries=6 if batch else 1, wait=15 if batch else 0.5, wait_quota=batch)
    return [e["values"] for e in data["embeddings"]]
