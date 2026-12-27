@echo off
setlocal
cd /d "%~dp0"
set "ENTRY=windowseat\main.py"
if /i "%~1"=="--legacy" set "ENTRY=src\biduan_pet.py"

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "%ENTRY%"
    exit /b %ERRORLEVEL%
)

where py >nul 2>nul
if %ERRORLEVEL%==0 (
    py -V:Astral/CPython3.12 "%ENTRY%"
    if %ERRORLEVEL%==0 exit /b 0
    py "%ENTRY%"
    exit /b %ERRORLEVEL%
)

where python >nul 2>nul
if %ERRORLEVEL%==0 (
    python "%ENTRY%"
    exit /b %ERRORLEVEL%
)

echo 未找到可用的 Python。请先安装 Python 3.12 并配置依赖。
pause
