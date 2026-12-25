@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
set "ISCC="
for %%V in (7 6) do for %%D in ("%ProgramFiles%" "%ProgramFiles(x86)%" "%LOCALAPPDATA%\Programs") do if not defined ISCC if exist "%%~D\Inno Setup %%V\ISCC.exe" set "ISCC=%%~D\Inno Setup %%V\ISCC.exe"
if not defined ISCC (
 echo 未检测到 Inno Setup 7 或 6。
 goto failed
)
if not exist "dist\快手小店数据助手.exe" (
 echo 未找到 dist\快手小店数据助手.exe，请先生成 EXE。
 goto failed
)
echo 编译器：%ISCC%
"%ISCC%" "installer\kuaishou-data-assistant.iss"
if errorlevel 1 goto failed
echo 安装包已生成到 dist 目录。
if /i not "%~1"=="quiet" pause
exit /b 0
:failed
echo 安装包构建失败。
if /i not "%~1"=="quiet" pause
exit /b 1
