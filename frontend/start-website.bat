@echo off
rem Serves the finished site on this PC.
rem It is built first when it never was, or when a source file is newer than the last build,
rem so a change to the code shows after the next start with no "npm run build" by hand.
rem "start-website.bat --rebuild" builds whatever the dates say.
rem The build in use is kept aside while a new one is made, and put back if the new one fails:
rem a change that does not build never leaves the site with nothing to serve.
cd /d "%~dp0"
set "PREVIOUS=%~dp0..\.website-previous-build"

if not exist .next\BUILD_ID goto build
if /i "%~1"=="--rebuild" goto build
powershell -NoProfile -NonInteractive -Command "$built = (Get-Item -LiteralPath '.next\BUILD_ID').LastWriteTimeUtc; $changed = @(Get-ChildItem -Path app,components,lib,public -Recurse -File -ErrorAction SilentlyContinue) + @(Get-ChildItem -Path package.json,package-lock.json,next.config.ts,tsconfig.json,postcss.config.mjs,.env.local -File -ErrorAction SilentlyContinue) | Where-Object { $_.LastWriteTimeUtc -gt $built } | Select-Object -First 1; if ($changed) { exit 1 }"
if errorlevel 1 goto build
goto serve

:build
if exist .next\BUILD_ID robocopy .next "%PREVIOUS%" /MIR /NFL /NDL /NJH /NJS /NP >nul
call npm run build
if not errorlevel 1 goto serve
echo The build failed. Serving the build from before.
if exist "%PREVIOUS%\BUILD_ID" robocopy "%PREVIOUS%" .next /MIR /NFL /NDL /NJH /NJS /NP >nul

:serve
npm run start -- -p 3001 -H 127.0.0.1
