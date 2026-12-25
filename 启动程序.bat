@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\Documents\deepseek-harness\default-workspace\.ks312\Scripts\python.exe"
if not exist "%PY%" (
 echo Python 3.12 environment not found. See README.md.
 pause
 exit /b 1
)
for %%I in ("%PY%") do set "TEMP=%%~dpI..\test-temp"
set "TMP=%TEMP%"
if not exist "%TEMP%" mkdir "%TEMP%"
if /i "%~1"=="test" goto test
"%PY%" -B kuaishou_order_assistant.py
if errorlevel 1 goto failed
exit /b 0
:test
"%PY%" -B -X utf8 test_offline.py
if errorlevel 1 goto failed
echo PASS
if /i not "%~2"=="quiet" pause
exit /b 0
:failed
echo Failed. See details above.
if /i not "%~2"=="quiet" pause
exit /b 1
