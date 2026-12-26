@echo off
setlocal
title Portland Dungeon Master setup
cd /d "%~dp0"

call :find_python
if defined PY goto have_python
echo Installing Python...
winget install --id Python.Python.3.13 -e --scope user --accept-package-agreements --accept-source-agreements
call :find_python
if defined PY goto have_python
echo.
echo Python didn't install. Get it from https://www.python.org/downloads/ and run this again.
goto end

:have_python
where claude.exe >nul 2>nul && goto have_claude
if exist "%USERPROFILE%\.local\bin\claude.exe" goto have_claude
echo Installing Claude Code from claude.ai...
rem A newer PowerShell can leave a setting behind that breaks the built-in one.
set "PSModulePath="
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://claude.ai/install.ps1 | iex"

:have_claude
%PY% dm.py setup
if errorlevel 1 goto stopped

:end
echo.
pause
exit /b

:stopped
echo.
echo Setup stopped early. The reason is just above. Run Setup.bat again to carry on.
rem A key pressed too often would close a pause before anyone could read the reason.
cmd /k
exit /b

:find_python
set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul && set "PY=py -3" && exit /b
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set PY="%%D\python.exe"
if defined PY exit /b
python -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul && set "PY=python"
exit /b
