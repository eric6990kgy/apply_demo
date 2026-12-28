"""PDF 逐頁轉成 AI-ready Markdown（data/ai_ready/pages/<doc_id>/p001.md），表格另存 CSV。

檔案雜湊沒變就跳過；要全部重做，刪掉 data/ai_ready/pages 即可。
"""
from __future__ import annotations

import csv
import re
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor

import pdfplumber
import pymupdf

from common import AI_READY, doc_path, load_manifest

PAGES = AI_READY / "pages"
MIN_CHARS = 30                                   # 少於這個字數視為空白或純圖片頁


def _clean(text: str) -> str:
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    text = re.sub(r"[ \t]{2,}", "  ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def convert(row: dict) -> str:
    out = PAGES / row["doc_id"]
    stamp = out / ".sha"
    if stamp.exists() and stamp.read_text() == row["sha256_16"]:
        return f"{row['doc_id']}: 未變更，略過"
    if out.exists():
        shutil.rmtree(out)
    (out / "tables").mkdir(parents=True)
    src = doc_path(row)
    n_tables = 0
    with pymupdf.open(src) as pdf, pdfplumber.open(src) as plumber:
        for i, page in enumerate(pdf, start=1):
            # 簡報的表格欄位在原始順序下會錯位，依版面座標排序才能一列一列讀
            text = _clean(page.get_text(sort=row["doc_type"] == "slides"))
            empty = len(text) < MIN_CHARS
            links = []
            if not empty and row["doc_type"] != "press_release":
                for t in plumber.pages[i - 1].extract_tables():
                    if len(t) < 2 or max(len(r) for r in t) < 2:
                        continue
                    name = f"{row['doc_id']}_p{i}_{len(links) + 1}.csv"
                    with open(out / "tables" / name, "w", encoding="utf-8-sig", newline="") as f:
                        csv.writer(f).writerows([[(c or "").replace("\n", " ") for c in r] for r in t])
                    links.append(f"表格：[{name}](tables/{name})")
                    n_tables += 1
                plumber.pages[i - 1].close()
            head = {k: row[k] for k in ("doc_id", "doc_type", "period", "published_at")}
            head |= {"source": src.name, "page": i, "lang": row["lang"], "empty": str(empty).lower()}
            body = "---\n" + "\n".join(f"{k}: {v}" for k, v in head.items()) + "\n---\n" + text + "\n"
            (out / f"p{i:03d}.md").write_text(body + ("\n" + "\n".join(links) + "\n" if links else ""), encoding="utf-8")
        n = len(pdf)
    stamp.write_text(row["sha256_16"])
    return f"{row['doc_id']}: {n} 頁, {n_tables} 個表格"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    rows = [r for r in load_manifest() if r["doc_type"] != "monthly_revenue"]
    rows.sort(key=lambda r: -int(r["bytes"]))
    with ProcessPoolExecutor(max_workers=4) as ex:
        for msg in ex.map(convert, rows):
            print(msg, flush=True)
