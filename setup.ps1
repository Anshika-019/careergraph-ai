# CareerGraph AI — one-shot Windows setup.  Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1
$ErrorActionPreference = "Stop"
Write-Host "Creating virtual environment (.venv)..." -ForegroundColor Cyan
try { py -3.12 -m venv .venv } catch { Write-Host "py launcher not found, trying python..." }
if (-not (Test-Path .\.venv\Scripts\python.exe)) { python -m venv .venv }
if (-not (Test-Path .\.venv\Scripts\python.exe)) { throw "Could not create .venv. Install Python 3.11-3.13 from python.org and retry." }
Write-Host "Installing dependencies..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Write-Host "Verifying Relate persistence..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe scripts\verify_relate.py
Write-Host "Running tests..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m pytest -q
Write-Host "`nAll set. Start the app with:" -ForegroundColor Green
Write-Host "  .\.venv\Scripts\python.exe -m streamlit run app.py"
