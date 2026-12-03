#!/bin/bash
set -e
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo '请先从 https://www.python.org/downloads/ 安装 Python 3.11 或以上版本。'
  read -r -p '按回车关闭。'
  exit 1
fi
python3 -c 'import sys; assert sys.version_info >= (3,11), "需要 Python 3.11 或以上版本"'
python3 -m venv .venv
if .venv/bin/python -m pip install -r requirements.txt; then
  echo '依赖安装完成。请双击「启动归档助手.command」。'
else
  echo '安装失败，请检查网络后重新运行。'
fi
read -r -p '按回车关闭。'
