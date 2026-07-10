# ============================================================
#  Gleanix - isolated venv setup (PowerShell)
#  Creates .\venv, installs all dependencies INTO IT ONLY, and
#  downloads Chromium. Your system/global Python is never touched.
#  Run from the project root:   .\setup_venv.ps1
#  (If blocked: powershell -ExecutionPolicy Bypass -File .\setup_venv.ps1)
# ============================================================
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

Write-Host "`n=== [1/6] Creating virtual environment in .\venv ==="
python -m venv venv

$PY = Join-Path $PSScriptRoot "venv\Scripts\python.exe"

Write-Host "`n=== [2/6] Using venv Python ==="
& $PY -c "import sys; print('   venv python:', sys.executable)"

Write-Host "`n=== [3/6] Upgrading pip ==="
& $PY -m pip install --upgrade pip

Write-Host "`n=== [4/6] Installing requirements (a few minutes) ==="
& $PY -m pip install -r requirements.txt

Write-Host "`n=== [5/6] Downloading Chromium for Playwright ==="
try { & $PY -m playwright install chromium }
catch { Write-Host "[WARN] Chromium download failed. Retry: venv\Scripts\python.exe -m playwright install chromium" }

Write-Host "`n=== [6/6] Verifying imports ==="
& $PY -c "import requests,bs4,lxml,dotenv,click,rich,playwright,mcp,markdown,fitz,docx; print('   core imports OK')"
& $PY -c "import playwright_stealth as s; print('   playwright-stealth', getattr(s,'__version__','?'), 'OK')"

Write-Host "`n============================================================"
Write-Host " DONE. Everything is installed inside .\venv only."
Write-Host " To run Gleanix later:"
Write-Host "     .\venv\Scripts\Activate.ps1"
Write-Host "     python main.py"
Write-Host " (or without activating:  .\venv\Scripts\python.exe main.py)"
Write-Host "============================================================"
