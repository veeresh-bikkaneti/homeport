@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

REM 0. Show emojis correctly: switch this console to UTF-8 and make Python write UTF-8
chcp 65001 >nul
set PYTHONUTF8=1
REM Setup writes what it installs or changes to a setup record, so uninstall removes exactly that.
set "HOMEPORT_SETUP_RECORD=1"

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
pause
exit /b 1

:low_terminal
echo This terminal is low-trust, so it cannot relabel the folder.
echo Open a normal PowerShell, go to this folder and run .\run.bat again.
pause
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

REM 4. No Python: install it with winget after one typed y, then go on with that Python.
echo Python (3.11, 3.12 or 3.13) is not installed. Homeport needs it.
where winget >nul 2>&1
if errorlevel 1 goto :python_manual
echo Homeport can install it now with: winget install -e --id Python.Python.3.12 --scope user --source winget
echo Answering y also accepts winget's terms and Python's license. Uninstall prints the line to remove Python again.
set "ANSWER="
set /p "ANSWER=Install Python now? [y/N] "
if /i not "%ANSWER%"=="y" goto :python_manual
REM --source winget: a failing Microsoft Store source makes winget stop and ask which source to use.
winget install -e --id Python.Python.3.12 --scope user --silent --source winget --accept-source-agreements --accept-package-agreements --disable-interactivity
REM winget fails with codes like 0x8A15003B, which are negative numbers, so "if errorlevel 1" misses them.
set "WINGET_RC=%ERRORLEVEL%"
if not "%WINGET_RC%"=="0" goto :python_winget_failed
REM winget adds Python to PATH for new terminals only, so use its install folder for this run.
set "NEW_PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%NEW_PY%" goto :python_not_found
set "HOMEPORT_INSTALLED_PYTHON=1"
"%NEW_PY%" run.py %*
goto :end

:python_winget_failed
echo winget could not install Python (exit code %WINGET_RC%), so nothing was installed.
goto :python_manual

:python_not_found
echo winget finished, but Python is not in %LOCALAPPDATA%\Programs\Python\Python312.
echo Open a new terminal and run .\run.bat again. If Python is still missing, install it by hand:
goto :python_manual

:python_manual
echo [ERROR] Python was not found in your system PATH.
echo Please install Python (3.11, 3.12, or 3.13) from https://python.org or run:
echo winget install -e --id Python.Python.3.12 --scope user --source winget
pause
exit /b 1

:end
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" goto :done
if "%RC%"=="130" goto :done
set "CMDLINE=!cmdcmdline:"=#!"
if /i "!CMDLINE:/c=!"=="!CMDLINE!" goto :done
if /i "!CMDLINE:%~nx0# #=!"=="!CMDLINE!" goto :done
set "IS_DOCTOR="
for %%A in (%*) do if /i "%%~A"=="--setup-doctor" set "IS_DOCTOR=1"
if defined IS_DOCTOR (
    echo [ERROR] Homeport exited with code %RC%.
) else (
    echo [ERROR] Homeport exited with code %RC%. Next: read the message above, then run .\run.bat --setup-doctor
)
pause
:done
endlocal & exit /b %RC%
