"""切塊並建立向量索引（data/index/vectors.duckdb）。向量依文字雜湊快取，內容沒變就不重算。

合併財報不進向量索引：財務數字一律走 metrics 查表，附註的大量表格只會干擾敘述題檢索。
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

import duckdb

from common import AI_READY, INDEX

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import llm  # noqa: E402

VEC_DB = INDEX / "vectors.duckdb"
SKIP_TYPES = {"financial_report"}
SIZE, OVERLAP = 650, 100
TYPE_ZH = {"slides": "法說會簡報", "transcript": "法說會逐字稿", "press_release": "新聞稿", "annual_report": "股東會年報",
           "agm_notice": "股東會開會通知", "agm_handbook": "股東會議事手冊", "agm_minutes": "股東常會議事錄"}


def split(text: str) -> list[str]:
    """依行累積到約 SIZE 字，前後塊重疊 OVERLAP 字。"""
    chunks, cur = [], ""
    for line in text.split("\n"):
        if cur and len(cur) + len(line) > SIZE:
            chunks.append(cur.strip())
            cur = cur[-OVERLAP:]
        cur += line + "\n"
    if cur.strip():
        chunks.append(cur.strip())
    return chunks


def load_chunks() -> list[tuple]:
    out = []
    for p in sorted((AI_READY / "pages").glob("*/p*.md")):
        _, head, body = p.read_text(encoding="utf-8").split("---\n", 2)
        h = dict(line.split(": ", 1) for line in head.strip().splitlines())
        if h["empty"] == "true" or h["doc_type"] in SKIP_TYPES:
            continue
        body = re.sub(r"^表格：\[.*$", "", body, flags=re.M)
        for i, t in enumerate(split(body)):
            ctx = f"{h['published_at']} {h['period']} {TYPE_ZH[h['doc_type']]}\n{t}"
            out.append((f"{h['doc_id']}#{h['page']}#{i}", h["doc_id"], h["doc_type"], h["period"], int(h["page"]),
                        h["published_at"], t, hashlib.sha256((llm.EMBED_MODEL + ctx).encode()).hexdigest(), ctx))
    return out


def build() -> None:
    INDEX.mkdir(parents=True, exist_ok=True)
    chunks = load_chunks()
    con = duckdb.connect(str(VEC_DB))
    con.execute(f"CREATE TABLE IF NOT EXISTS embeddings(hash VARCHAR PRIMARY KEY, vec FLOAT[{llm.EMBED_DIM}])")
    have = {h for (h,) in con.execute("SELECT hash FROM embeddings").fetchall()}
    todo = list({c[7]: c[8] for c in chunks if c[7] not in have}.items())
    print(f"chunks={len(chunks)} 需要計算={len(todo)}", flush=True)
    for i in range(0, len(todo), 20):
        part = todo[i:i + 20]
        vecs = llm.embed([t for _, t in part], batch=True)
        con.executemany("INSERT INTO embeddings VALUES (?, ?)", [(h, v) for (h, _), v in zip(part, vecs, strict=True)])
        print(f"  {i + len(part)}/{len(todo)}", flush=True)
    con.execute("BEGIN")
    con.execute("""CREATE OR REPLACE TABLE chunks(chunk_id VARCHAR PRIMARY KEY, doc_id VARCHAR, doc_type VARCHAR,
                   period VARCHAR, page INTEGER, published_at DATE, text VARCHAR, hash VARCHAR)""")
    con.executemany("INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?)", [c[:8] for c in chunks])
    con.execute("COMMIT")
    con.close()
    print("完成 ->", VEC_DB)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    build()
