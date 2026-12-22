@echo off
cd /d %~dp0
rem Force SQLite file mode: read the club_demo.db sitting in this folder,
rem so a database file copied from another computer can be inspected here.
set "CLUB_DB=sqlite"
set "PORT=5001"
set "PY="
if exist "D:\develop\Anaconda3\python.exe" set "PY=D:\develop\Anaconda3\python.exe"
if not defined PY for /f "delims=" %%P in ('where python 2^>nul') do if not defined PY set "PY=%%P"
if not defined PY (
  echo [ERROR] Python not found. Install Python 3.10+ first.
  pause
  exit /b 1
)
"%PY%" -c "import flask" >nul 2>&1
if errorlevel 1 (
  echo [SETUP] Installing Flask, please wait ...
  "%PY%" -m pip install flask -i https://pypi.tuna.tsinghua.edu.cn/simple --quiet
)
if not exist "club_demo.db" (
  echo [ERROR] club_demo.db not found in this folder.
  echo         Put the database file beside app.py first.
  pause
  exit /b 1
)
echo.
echo Starting in SQLITE FILE MODE (club_demo.db only, MySQL is ignored) ...
echo   Open : http://127.0.0.1:5001
echo   This window reads and writes club_demo.db in the current folder.
echo.
start "" http://127.0.0.1:5001
"%PY%" app.py
pause
