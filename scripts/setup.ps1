# 第一次使用：建立 Python 虛擬環境、安裝前後端套件
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location "$root\backend"
if (-not (Test-Path .venv)) { py -3.12 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -q --upgrade pip
.\.venv\Scripts\python.exe -m pip install -q -r requirements.txt
Set-Location "$root\frontend"
npm install --no-audit --no-fund
Write-Host "安裝完成" -ForegroundColor Green
