@echo off
rem Starts the platform on this PC, independently of any other app.
rem Sync, matching and backups run for as long as the "Rehlet backend" window is open.
rem To stop the platform, close both windows (and the watching window, if one is open).
rem
rem   start-platform.bat               starts what is not running, then opens the site.
rem   start-platform.bat --no-browser  the same without opening a page: for starting with Windows.
rem   start-platform.bat --watch       stays open and looks every two minutes; a backend or a
rem                                    website that is gone is started again. It opens no page.
rem                                    Use it in place of --no-browser in the Windows start-up
rem                                    shortcut, and run only one of it.
rem
rem A plain start looks at the ports only, as it always did. The watch counts a part as gone
rem when its port does not answer and its program is not running either (a website that is
rem still building has no port yet), and only after finding it gone twice in a row, so a part
rem that is just starting is never started a second time. A part that is running but frozen
rem is not noticed: close its window and the watch starts it again.
cd /d "%~dp0"

if /i "%~1"=="--watch" goto watch

netstat -ano | findstr /r /c:"127.0.0.1:8000 .*LISTENING" >nul
if errorlevel 1 start "Rehlet backend" /min "%~dp0venv\Scripts\python.exe" manage.py runserver --noreload 127.0.0.1:8000

netstat -ano | findstr /r /c:"127.0.0.1:3001 .*LISTENING" >nul
if errorlevel 1 start "Rehlet website" /min "%~dp0frontend\start-website.bat"

if /i "%~1"=="--no-browser" goto :eof
timeout /t 10 /nobreak >nul
start "" http://localhost:3001
goto :eof

:watch
title Rehlet watch
echo Watching the platform. Close this window to stop watching.
set "BACKEND_GONE=0"
set "WEBSITE_GONE=0"

:watch_again
call :is_up 8000 "*manage.py runserver --noreload 127.0.0.1:8000*"
if errorlevel 1 (set /a BACKEND_GONE+=1) else (set "BACKEND_GONE=0")
if %BACKEND_GONE% GEQ 2 call :start_backend

call :is_up 3001 "*frontend\node_modules*next\dist\bin\next*"
if errorlevel 1 (set /a WEBSITE_GONE+=1) else (set "WEBSITE_GONE=0")
if %WEBSITE_GONE% GEQ 2 call :start_website

timeout /t 120 /nobreak >nul
goto watch_again

:start_backend
echo %date% %time% The backend was gone: starting it again.
start "Rehlet backend" /min "%~dp0venv\Scripts\python.exe" manage.py runserver --noreload 127.0.0.1:8000
set "BACKEND_GONE=0"
goto :eof

rem With cmd /c the window closes when the website stops, instead of staying open and idle.
:start_website
echo %date% %time% The website was gone: starting it again.
start "Rehlet website" /min cmd /c ""%~dp0frontend\start-website.bat""
set "WEBSITE_GONE=0"
goto :eof

rem :is_up <port> <command line pattern> sets errorlevel 0 when the port answers or a program
rem whose command line fits the pattern is running, and 1 when neither is.
:is_up
netstat -ano | findstr /r /c:"127.0.0.1:%~1 .*LISTENING" >nul
if not errorlevel 1 exit /b 0
powershell -NoProfile -NonInteractive -Command "if (Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -like '%~2' }) { exit 0 } else { exit 1 }"
exit /b %errorlevel%
