@echo off
setlocal
cd /d "%~dp0"
echo ==========================================
echo          PrepPulse Local Setup
echo ==========================================
where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher not found. Install Python 3.11 or 3.12 and enable Add to PATH.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 goto failed
)
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 goto failed
if not exist ".env" copy ".env.example" ".env" >nul
python -c "from pathlib import Path; import secrets; p=Path('.env'); s=p.read_text(encoding='utf-8'); s=s.replace('replace-with-a-random-secret-at-least-32-characters', secrets.token_urlsafe(48)); p.write_text(s, encoding='utf-8') if 'replace-with-a-random-secret-at-least-32-characters' in s else None"
python -m backend.seed_demo
if errorlevel 1 goto failed
echo.
echo Setup complete. Now double-click run_local.bat
echo ==========================================
pause
exit /b 0
:failed
echo Setup failed. Check the error above.
pause
exit /b 1
