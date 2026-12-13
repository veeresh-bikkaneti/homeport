@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

REM 0. Show emojis correctly: switch this console to UTF-8 and make Python write UTF-8
chcp 65001 >nul
set PYTHONUTF8=1

REM 1. A folder labelled Low stops Homeport saving its files, because the Python inside it runs Low.
REM    A Low process can't raise its own label, so only this Medium cmd.exe can fix it.
REM    Tests that run this file from a Low temp folder set HOMEPORT_SKIP_LABEL_CHECK to skip this block.
if defined HOMEPORT_SKIP_LABEL_CHECK goto :label_ok
set "ASSUME_YES="
for %%A in (%*) do if /i "%%A"=="--yes" set "ASSUME_YES=1"
call icacls "%~dp0." 2>nul | findstr /c:"Mandatory Label\Low Mandatory Level" >nul
if errorlevel 1 goto :label_ok
call whoami /groups | findstr /c:"Low Mandatory Level" >nul
if not errorlevel 1 goto :low_terminal
echo This project folder is labelled Low integrity, so Homeport cannot save its files here.
set "ANSWER="
if defined ASSUME_YES (
  echo --yes: relabelling the folder to Medium without asking.
  set "ANSWER=y"
) else (
  REM Only a typed y relabels. Enter and a closed input both leave the answer empty, so they stop here.
  set /p "ANSWER=Fix it now? [y/N] "
)
if /i not "%ANSWER%"=="y" goto :label_manual
call icacls "%~dp0." /setintegritylevel "(OI)(CI)M" /T /Q
call icacls "%~dp0." 2>nul | findstr /c:"Mandatory Label\Low Mandatory Level" >nul
if not errorlevel 1 goto :label_manual
echo Folder relabelled to Medium. Going on with setup.
goto :label_ok

:label_manual
echo Homeport did not relabel the folder. In a normal PowerShell, run this, then run .\run.bat again:
echo   icacls "%~dp0." /setintegritylevel "(OI)(CI)M" /T
exit /b 1

:low_terminal
echo This terminal is low-trust, so it cannot relabel the folder.
echo Open a normal PowerShell, go to this folder and run .\run.bat again.
exit /b 1

:label_ok

REM 2. Prefer managed virtual environment Python if available
if exist "%~dp0venv\Scripts\python.exe" (
    "%~dp0venv\Scripts\python.exe" run.py %*
    goto :end
)

REM 3. Otherwise find system Python executable to bootstrap
python --version >nul 2>&1
if %ERRORLEVEL% equ 0 (
    python run.py %*
    goto :end
)

py --version >nul 2>&1
if %ERRORLEVEL% equ 0 (
    py run.py %*
    goto :end
)

echo [ERROR] Python was not found in your system PATH.
echo Please install Python (3.11, 3.12, or 3.13) from https://python.org or run:
echo winget install Python.Python.3.12
pause
exit /b 1

:end
endlocal & exit /b %ERRORLEVEL%
