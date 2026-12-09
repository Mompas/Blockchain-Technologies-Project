@echo off
cd /d "%~dp0"
title AUA Blockchain Presentation - leave this window open
set "PYTHONUTF8=1"
if exist "%~dp0runtime\python.exe" goto portable
py -3 -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>nul
if not errorlevel 1 goto launcher
python -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>nul
if not errorlevel 1 goto installed
echo No working Python 3.10 or later was found.
echo Use the portable Windows 64-bit ZIP, which includes runtime\python.exe.
echo Extract the ENTIRE ZIP before opening this launcher.
echo Or install Python from https://www.python.org/downloads/windows/
pause
exit /b 1

:portable
echo Starting with the included portable Python. No installation is needed.
"%~dp0runtime\python.exe" "%~dp0present.py" %*
goto finished

:launcher
py -3 "%~dp0present.py" %*
goto finished

:installed
python "%~dp0present.py" %*

:finished
if errorlevel 1 (
  echo Presentation could not start. Read the error above.
  pause
)
