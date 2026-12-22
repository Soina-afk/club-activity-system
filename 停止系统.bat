@echo off
setlocal enabledelayedexpansion
set PIDS=
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":5000" ^| findstr "LISTENING"') do (
    set PIDS=!PIDS! %%a
)
if "!PIDS!"=="" (
    echo [OK] Nothing is listening on port 5000. Service already stopped.
    goto end
)
for %%p in (!PIDS!) do (
    echo [KILL] PID=%%p
    taskkill /PID %%p /F >nul 2>&1
)
echo [DONE] Service on port 5000 has been stopped.
:end
pause
