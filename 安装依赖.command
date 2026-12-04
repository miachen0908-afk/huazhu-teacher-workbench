#!/bin/bash
set -e
finish() {
  result=$?
  if [[ $result -ne 0 ]]; then echo '安装未完成，请查看上面的失败步骤，处理后重新运行。'; fi
  read -r -p '按回车关闭。' || true
  exit "$result"
}
trap finish EXIT
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo '请先从 https://www.python.org/downloads/ 安装 Python 3.11 或以上版本。'
  exit 1
fi
if ! python3 -c 'import sys; assert sys.version_info >= (3,11)' >/dev/null 2>&1; then
  echo '当前 Python 版本过低，请先安装 Python 3.11 或以上版本。'
  exit 1
fi
python3 -m venv .venv
if .venv/bin/python -m pip install -r requirements.txt; then
  .venv/bin/python -m archive_app.automation.browser_setup
  echo '依赖与浏览器检查完成。请双击「启动归档助手.command」。'
else
  echo 'Python 依赖安装失败，请检查网络后重新运行。'
  exit 1
fi
