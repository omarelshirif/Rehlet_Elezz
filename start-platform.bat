@echo off
rem Starts the platform on this PC, independently of any other app.
rem Sync, matching and backups run for as long as the "Rehlet backend" window is open.
rem To stop the platform, close both windows.
rem --no-browser is for starting with Windows, without opening a page each time.
cd /d "%~dp0"

netstat -ano | findstr /r /c:"127.0.0.1:8000 .*LISTENING" >nul
if errorlevel 1 start "Rehlet backend" /min "%~dp0venv\Scripts\python.exe" manage.py runserver --noreload 127.0.0.1:8000

netstat -ano | findstr /r /c:"127.0.0.1:3001 .*LISTENING" >nul
if errorlevel 1 start "Rehlet website" /min "%~dp0frontend\start-website.bat"

if /i "%~1"=="--no-browser" goto :eof
timeout /t 10 /nobreak >nul
start "" http://localhost:3001
