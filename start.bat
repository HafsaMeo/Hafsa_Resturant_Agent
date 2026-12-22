@echo off
cd /d "%~dp0"
set "PY=python"
python --version >nul 2>&1 || set "PY=py"
echo Starting the website server in a second window...
start "Hafsa server" cmd /k %PY% -m uvicorn server:app --host 127.0.0.1 --port 8000
timeout /t 8 /nobreak >nul
set "CF=%ProgramFiles(x86)%\cloudflared\cloudflared.exe"
if not exist "%CF%" set "CF=cloudflared"
echo.
echo Creating the public link. Look for the address ending in trycloudflare.com
echo.
"%CF%" tunnel --url http://127.0.0.1:8000
pause