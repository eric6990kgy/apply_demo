"""共用設定：專案路徑、manifest 讀取。"""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # advantech-ir-prototype/
DATA = ROOT / "data"
RAW = DATA / "raw"
AI_READY = DATA / "ai_ready"
INDEX = DATA / "index"
DB_PATH = INDEX / "ir.duckdb"


def load_manifest() -> list[dict]:
    with open(RAW / "manifest.csv", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def doc_path(row: dict) -> Path:
    return ROOT / row["path"]
