"""統一回覆格式：不論數字題、敘述題、拒答或錯誤，/api/ask 都回傳同一個結構。

answer    一句話結論（一定有）
points    條列重點，每點都帶出處編號（敘述題才有）
figures   數字卡片（數字題才有，值來自查表）
citations 出處，id 對應 points[].citations
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

AnswerType = Literal["metric", "narrative", "not_published", "not_found", "refused", "out_of_scope", "error"]


class Figure(BaseModel):
    metric: str
    label: str
    period: str
    period_label: str
    value: float
    unit: str
    display: str


class Citation(BaseModel):
    id: int = 0
    doc_id: str
    title: str
    page: int | None
    published_at: str
    doc_type: str


class Point(BaseModel):
    text: str
    citations: list[int]


class Answer(BaseModel):
    question: str
    interpreted: str | None = None      # 追問時，系統補齊後的完整問題
    lang: Literal["zh", "en"]
    as_of: str
    type: AnswerType
    route: str
    answer: str
    points: list[Point] = Field(default_factory=list)
    figures: list[Figure] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    period: str | None = None
    refused: bool = False
    refusal_reason: Literal["forecast", "advice", "undisclosed"] | None = None
    validated: bool = True              # 回答裡的數字都出自來源
    reviewed: bool | None = None        # 第二模型複核；None 代表不適用（數字題）
    cached: bool = False                # 敘述內容取自快取，沒有重新生成
    disclaimer: str


def finalize(raw: dict) -> dict:
    """補上出處編號並檢查格式。所有回答都從這裡出去。"""
    for i, c in enumerate(raw.get("citations", []), start=1):
        c["id"] = i
    return Answer(**raw).model_dump(mode="json")
