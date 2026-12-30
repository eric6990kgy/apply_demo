# 研華 IR AI Assistant（Prototype）

以研華官方 IR 公開資訊回答投資人問題的 web app。核心特色是「時間點查詢」：選定一個日期，系統只使用那天以前已公開的資料回答，並附上文件與頁碼。

- 規格書：研華 IR AI Assistant Prototype 計畫書 → Spec 分頁
- 開發方式：敏捷，每個 Sprint 交付一段可 demo 的功能，紀錄見 `docs/sprint-log.md`
- 目前進度：Sprint 4（端到端評測、IR 後台），最新成績見 [`eval/report.md`](eval/report.md)

## 架構

| 層 | 技術 | 位置 |
|---|---|---|
| 前端 | React + TypeScript（Vite），port 5173 | `frontend/` |
| 後端 | FastAPI，port 8010（8000 常被 Windows 系統服務占用） | `backend/app/` |
| 資料管線 | Python | `backend/pipeline/` |
| 財務指標與揭露事件 | DuckDB | `data/index/ir.duckdb` |
| 敘述題索引 | DuckDB 向量 ＋ 關鍵詞混合檢索 | `data/index/vectors.duckdb` |
| LLM | Gemini（回答與複核用不同模型） | `backend/app/llm.py` |
| 問答紀錄 | SQLite | `data/index/app.db` |
| 原始檔與 manifest | PDF、CSV | `data/raw/` |

前端只透過 `/api/*` 和後端溝通；時間點過濾寫在後端資料存取層（`backend/app/store.py`），問答邏輯無法繞過。

## 問答流程

1. **敏感規則**：明確的投資建議（該不該買、目標價）直接拒答，不經過 LLM。
2. **LLM 判斷**：分出題型、指標、期間，並把追問補成完整問題。實際日期由程式換算；預測、未公開資訊等敏感題由這一層判斷：要求 AI 預測就拒答，問公司自己公布的指引或計畫則引用原文。LLM 忙線時退回規則，出現敏感字一律拒答。
3. **數字題與比較題**：查 `metrics` 表，變動由程式計算，套固定句型。
4. **公布時程題**：查揭露事件。
5. **敘述題與摘要題**：檢索官方文件段落 → LLM 依段落回答 → 數字驗證器刪掉沒有出處的數字 → 第二個模型逐句複核。

所有 prompt 集中在 `backend/app/prompts.py`。所有題型都回傳同一個格式，定義在 `backend/app/schemas.py`：

| 欄位 | 內容 |
|---|---|
| `type` | `metric`、`narrative`、`not_published`、`not_found`、`refused`、`out_of_scope`、`error` |
| `answer` | 一句話結論 |
| `points` | 條列重點，每點附出處編號 |
| `figures` | 數字卡片，值來自查表 |
| `citations` | 文件、頁碼、公開日 |
| `validated`、`reviewed` | 數字是否全有出處、是否經第二模型複核 |

**快取**：判斷結果與複核過的敘述回答存在 `data/index/cache.db`。資料、prompt 或模型改變就自動失效；沒找到答案或未經複核的結果不存。刪掉這個檔案即可清空。

**額度**：Gemini 免費額度是每個模型每分鐘 15 次、每天 500 次。用完時會自動換另一個模型，複核一定和回答用不同的模型。

向量索引用 DuckDB 而不是計畫書寫的 Chroma：資料只有約 650 段，少一個套件，時間點過濾也能和查表寫在同一層。

## IR 後台

網址加上 `#admin`，或按右上角的「後台」。內容是熱門議題、答不出來的問題、最近的提問，以及最新評測的 5 個指標。

- 問答紀錄只存問題、結果與時間，不存提問者的資料。
- 開發與排練時的提問不該算進熱門議題。在 `backend` 資料夾執行 `.venv\Scripts\python.exe -m app.qalog mark-dev`，會把目前的紀錄標成開發測試（不刪除，後台可切換顯示）。
- 後台沒有登入保護，只適合在本機使用。對外部署前必須加上。

## 在 Windows 上執行

需要 Python 3.12 與 Node.js 20 以上。在 PowerShell 中：

敘述題需要 Gemini API 金鑰：把 `backend\.env.example` 複製成 `backend\.env` 並填入 `GEMINI_API_KEY`。沒有金鑰時，財務數字題仍可使用。

這個 repo 不含研華的 PDF 原檔與轉出的全文。請依 `data/raw/manifest.csv` 的 `source_url` 從研華官網下載，放到 `path` 欄指定的位置後再建資料。

```powershell
cd 專案資料夾
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1        # 第一次：安裝套件
powershell -ExecutionPolicy Bypass -File scripts\build_data.ps1   # 建資料並跑測試
powershell -ExecutionPolicy Bypass -File scripts\start_backend.ps1    # 視窗 1
powershell -ExecutionPolicy Bypass -File scripts\start_frontend.ps1   # 視窗 2
```

打開 http://localhost:5173 。

## 測試

`scripts\run_tests.ps1` 會分組平行跑完全部 pytest（逐日掃描較花時間），`build_data.ps1` 最後也會執行它。

| 測試 | 檢查內容 |
|---|---|
| T1 `test_t1_manifest.py` | manifest 24 筆、檔案存在、雜湊值一致 |
| T3 `test_t3_crosscheck.py` | 財報 vs 新聞稿、季加總 vs 半年與前三季、月營收合計 vs 季營收 |
| T4 `test_t4_asof.py` | 2026 全年逐日掃描，任何查詢都拿不到未來資料 |
| T5 `test_t5_validator_and_api.py` | 數字驗證器擋下錯誤數字、API 回應 |
| T2、S2 `test_s2_narrative.py` | 頁數一致、統一格式、無出處的句子會被刪除、檢索不回傳未來文件 |
| S3 `test_s3_intent.py` | 期間換算、比較計算、追問、快取失效、模型切換 |
| S4 `test_s4_admin.py`、`test_series.py` | 問答紀錄與統計、開發測試分流、圖表 API、沒寫年份的季度 |
| T5b `test_s1_fixes.py` | 「最新一季」附未公布說明、未公開標題不外洩、預測題拒答 |

檢索評測（T6，會呼叫 API）：`backend\.venv\Scripts\python.exe eval\run_retrieval.py`，目前 19/20，門檻 18/20。

路由評測（T7）：`backend\.venv\Scripts\python.exe eval\run_routes.py`，目前 48/48，其中敏感題 13/13，門檻 95% 與全數拒答。

端到端評測（T8）：`backend\.venv\Scripts\python.exe eval\run_eval.py`，一個指令跑完 46 題（含中英版本與公告前後兩個日期，共 82 次提問）、比較兩個模型，並產生 `eval/report.md`。受免費額度限制，整份重跑約需 15 分鐘、每個模型約 200 次，當天額度用完會停下來，不更新報告；呼叫結果會存檔，之後只重跑受影響的題目。題庫在 `eval/questions.csv`，每題都附文件與頁碼。

加上 `--holdout` 會改跑 `eval/holdout.csv` 的新題。這些題目沒有用來修正系統，比較接近面對新問題時的表現；一旦依它修過系統，就要換一批新題。
