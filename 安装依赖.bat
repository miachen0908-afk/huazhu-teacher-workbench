@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3 -c "import sys; assert sys.version_info >= (3,11)" >nul 2>&1
if not errorlevel 1 (
  set "HZ_PYTHON=py -3"
) else (
  python -c "import sys; assert sys.version_info >= (3,11)" >nul 2>&1
  if errorlevel 1 goto nopython
  set "HZ_PYTHON=python"
)
goto install
:nopython
  echo 请先从 https://www.python.org/downloads/ 安装 Python 3.11 或以上版本，并勾选 Add Python to PATH。
  pause
  exit /b 1
:install
%HZ_PYTHON% -m venv .venv
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m archive_app.automation.browser_setup
if errorlevel 1 goto browserfailed
echo 依赖与浏览器检查完成，请双击「启动归档助手.bat」。
pause
exit /b 0
:failed
echo Python 依赖安装失败，请检查 Python 和网络后重新运行。
pause
exit /b 1
:browserfailed
echo 浏览器尚未就绪，请按上面的提示处理后重新运行。已有课程数据和文件保留。
pause
exit /b 1
