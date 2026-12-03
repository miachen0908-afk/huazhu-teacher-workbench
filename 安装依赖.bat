@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3 -c "import sys; assert sys.version_info >= (3,11)" >nul 2>&1
if errorlevel 1 (
  echo 请先从 https://www.python.org/downloads/ 安装 Python 3.11 或以上版本，并勾选 Add Python to PATH。
  pause
  exit /b 1
)
py -3 -m venv .venv
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo 依赖安装完成，请双击「启动归档助手.bat」。
pause
exit /b 0
:failed
echo 安装失败，请检查 Python 和网络后重新运行。
pause
exit /b 1
