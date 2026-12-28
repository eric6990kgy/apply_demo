"""T1 匯入：manifest 完整、檔案存在、雜湊值一致。"""
import hashlib
import re

from common import doc_path, load_manifest

REQUIRED = ["doc_id", "path", "doc_type", "period", "published_at", "published_basis", "source_url"]


def test_manifest_rows():
    rows = load_manifest()
    assert len(rows) == 24
    assert len({r["doc_id"] for r in rows}) == 24, "doc_id 重複"


def test_required_fields_and_dates():
    for r in load_manifest():
        for k in REQUIRED:
            assert r[k].strip(), f"{r['doc_id']} 缺 {k}"
        if r["doc_type"] != "monthly_revenue":
            assert re.fullmatch(r"2026-\d{2}-\d{2}", r["published_at"]), r["doc_id"]


def test_files_exist_and_hash():
    for r in load_manifest():
        p = doc_path(r)
        assert p.exists(), p
        if r["sha256_16"]:
            assert hashlib.sha256(p.read_bytes()).hexdigest()[:16] == r["sha256_16"], p.name
