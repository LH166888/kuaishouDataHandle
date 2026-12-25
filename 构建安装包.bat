@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
if not exist license_public.pem (
 echo 请先用管理员签发器导出 license_public.pem 到项目根目录。请勿复制私钥。
 goto failed
)
set "ISCC="
for %%V in (7 6) do for %%D in ("%ProgramFiles%" "%ProgramFiles(x86)%" "%LOCALAPPDATA%\Programs") do if not defined ISCC if exist "%%~D\Inno Setup %%V\ISCC.exe" set "ISCC=%%~D\Inno Setup %%V\ISCC.exe"
if not defined ISCC goto failed
set "BASE=%~dp0.venv"
if not exist "%BASE%\Scripts\python.exe" set "BASE=%USERPROFILE%\Documents\deepseek-harness\default-workspace\.ks312"
set "TEMP=%BASE%\test-temp"
set "TMP=%TEMP%"
set "PYINSTALLER_CONFIG_DIR=%BASE%\pyi-cache"
if not exist "%TEMP%" mkdir "%TEMP%"
"%BASE%\Scripts\python.exe" -B -X utf8 build_client.py
if errorlevel 1 goto failed
if not exist dist\licensed mkdir dist\licensed
copy /y "%BASE%\build-licensed\dist\KuaishouLicensed.exe" "dist\licensed\快手小店数据助手.exe" >nul || goto failed
"%ISCC%" "installer\kuaishou-data-assistant.iss"
if errorlevel 1 goto failed
echo 安装包已生成到 dist\licensed 目录。
if /i not "%~1"=="quiet" pause
exit /b 0
:failed
echo 构建未完成，请勿发布旧版文件。
if /i not "%~1"=="quiet" pause
exit /b 1
