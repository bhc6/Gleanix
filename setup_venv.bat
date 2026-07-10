@echo off
REM ============================================================
REM  Gleanix — isolated venv setup (Windows cmd)
REM  Creates .\venv, installs all dependencies INTO IT ONLY, and
REM  downloads the Chromium browser. Your system/global Python is
REM  never touched. Run from the project root:  setup_venv.bat
REM ============================================================
setlocal
cd /d "%~dp0"

echo.
echo === [1/6] Creating virtual environment in .\venv ===
python -m venv venv
if errorlevel 1 (
  echo [FAIL] Could not create venv. Is Python 3.9+ on PATH?  ^(python --version^)
  exit /b 1
)

echo.
echo === [2/6] Using venv Python (no activation needed) ===
set "PY=%~dp0venv\Scripts\python.exe"
"%PY%" -c "import sys; print('   venv python:', sys.executable)"

echo.
echo === [3/6] Upgrading pip ===
"%PY%" -m pip install --upgrade pip

echo.
echo === [4/6] Installing requirements (this can take a few minutes) ===
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 (
  echo [FAIL] pip install failed. See errors above.
  exit /b 1
)

echo.
echo === [5/6] Downloading Chromium for Playwright ===
"%PY%" -m playwright install chromium
if errorlevel 1 (
  echo [WARN] Chromium download failed. Retry later with:
  echo        venv\Scripts\python.exe -m playwright install chromium
)

echo.
echo === [6/6] Verifying imports ===
"%PY%" -c "import requests,bs4,lxml,dotenv,click,rich,playwright,mcp,markdown,fitz,docx; print('   core imports OK')"
"%PY%" -c "import playwright_stealth as s; print('   playwright-stealth', getattr(s,'__version__','?'), 'OK')"

echo.
echo ============================================================
echo  DONE. Everything is installed inside .\venv only.
echo  To run Gleanix later:
echo      venv\Scripts\activate
echo      python main.py
echo  (or without activating:  venv\Scripts\python.exe main.py)
echo ============================================================
endlocal
