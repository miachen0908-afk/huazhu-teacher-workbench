#!/bin/bash
set -e
cd "$(dirname "$0")"
if [[ -x .venv/bin/python ]]; then
  archive_python=.venv/bin/python
else
  archive_python=python3
fi
if ! "$archive_python" -c 'import openpyxl' >/dev/null 2>&1; then
  printf '请先安装本项目的 Python 依赖。运行方法见 README.md。\n'
  exit 1
fi
if curl --silent --fail http://127.0.0.1:8765/api/overview >/dev/null; then
  open http://127.0.0.1:8765/
else
  exec "$archive_python" -m archive_app.server --open
fi
