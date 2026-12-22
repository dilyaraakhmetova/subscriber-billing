@echo off
setlocal
cd /d "%~dp0" || goto failed

if exist ".venv\.billing-ready" if exist ".venv\Scripts\python.exe" goto frontend

set "billing_python=python"
where py >nul 2>&1
if not errorlevel 1 set "billing_python=py -3"

%billing_python% -c "import sqlite3, sys; sys.exit(0 if sys.version_info >= (3, 11) and sqlite3.sqlite_version_info >= (3, 37) else 'Python 3.11+ and SQLite 3.37+ are required.')" || goto failed
%billing_python% -m venv .venv || goto failed
".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt || goto failed
type nul > ".venv\.billing-ready" || goto failed

:frontend
if exist "frontend\dist\index.html" goto launch

call npm.cmd --prefix frontend ci --no-audit --no-fund || goto failed
call npm.cmd --prefix frontend run build || goto failed

:launch
if "%~1"=="" goto demo
".venv\Scripts\python.exe" -m app.launch %*
exit /b %errorlevel%

:demo
".venv\Scripts\python.exe" -m app.launch --demo
exit /b %errorlevel%

:failed
echo Setup failed. Check the error above and run start.cmd again from PowerShell.
exit /b 1
