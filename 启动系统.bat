@echo off
cd /d %~dp0
set "PY="
if exist "D:\develop\Anaconda3\python.exe" set "PY=D:\develop\Anaconda3\python.exe"
if not defined PY for /f "delims=" %%P in ('where python 2^>nul') do if not defined PY set "PY=%%P"
if not defined PY (
  echo [ERROR] Python not found. Install Python 3.10+ from https://www.python.org first.
  pause
  exit /b 1
)
set "LANIP="
for /f "tokens=2 delims=:" %%i in ('ipconfig ^| findstr /c:"IPv4"') do set "LANIP=%%i"
if defined LANIP set "LANIP=%LANIP: =%"

"%PY%" -c "import flask" >nul 2>&1
if errorlevel 1 (
  echo [SETUP] Installing Flask, please wait a moment ...
  "%PY%" -m pip install flask -i https://pypi.tuna.tsinghua.edu.cn/simple --quiet
)
"%PY%" -c "import flask" >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Flask is still missing. Run this command manually:
  echo         "%PY%" -m pip install flask
  pause
  exit /b 1
)
"%PY%" -c "import pymysql" >nul 2>&1
if errorlevel 1 (
  echo [SETUP] Installing PyMySQL for MySQL mode ...
  "%PY%" -m pip install pymysql -i https://pypi.tuna.tsinghua.edu.cn/simple --quiet
)

echo.
echo Starting Club Management System ...
echo Python: %PY%
echo   Local : http://127.0.0.1:5000
if defined LANIP echo   LAN   : http://%LANIP%:5000
echo.
echo If MySQL is unavailable, the app switches to the built-in SQLite demo
echo database automatically. Demo accounts: admin / stu001, password 123456.
echo Keep this window open; closing it stops the service.
echo.
start "" http://127.0.0.1:5000
"%PY%" app.py
pause