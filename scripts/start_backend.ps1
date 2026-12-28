$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONUTF8 = "1"
Set-Location "$root\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8010
