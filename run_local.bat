@echo off
setlocal
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo Run setup_local.bat first.
  pause
  exit /b 1
)
if not exist "%~dp0.env" (
  echo .env missing. Run setup_local.bat first.
  pause
  exit /b 1
)
start "PrepPulse API - localhost:8000" /D "%~dp0" cmd /k "call .venv\Scripts\activate.bat && uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload"
timeout /t 3 /nobreak >nul
start "PrepPulse Dashboard - localhost:8501" /D "%~dp0" cmd /k "call .venv\Scripts\activate.bat && streamlit run frontend\app.py --server.address 127.0.0.1"
timeout /t 3 /nobreak >nul
start "" http://localhost:8501
start "" http://127.0.0.1:8000/docs
echo PrepPulse is starting locally.
echo Dashboard: http://localhost:8501
echo API Docs:  http://127.0.0.1:8000/docs
echo Keep both terminal windows open while using the app.
