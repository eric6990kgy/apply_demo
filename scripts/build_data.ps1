# 從 data/raw 重建 metrics.csv 與 DuckDB，然後跑全部測試
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = "$root\backend\.venv\Scripts\python.exe"
$env:PYTHONUTF8 = "1"
Set-Location "$root\backend\pipeline"
& $py extract_metrics.py
& $py build_db.py
& $py convert_markdown.py      # PDF 逐頁轉 Markdown（沒變的檔案會略過）
& $py build_index.py           # 向量索引，需要 backend\.env 的 GEMINI_API_KEY
Set-Location "$root\backend"
& "$PSScriptRoot\run_tests.ps1"
