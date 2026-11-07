@echo off
rem Serves the finished site. After changing frontend code, run "npm run build" here first.
cd /d "%~dp0"
if not exist .next\BUILD_ID call npm run build
npm run start -- -p 3001 -H 127.0.0.1
