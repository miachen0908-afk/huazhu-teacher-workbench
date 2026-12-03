#!/bin/bash
set -e
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
  echo "未找到本地运行环境，请先按 README 安装项目虚拟环境。"
  read -r -p "按回车关闭。" unused
  exit 1
fi
echo "华珠教师归档工作台 V1.1 平台采集"
echo "请先使用学校和平台允许的网络，再开始运行。"
echo "完成登录或手动下载后，按终端提示回车继续。"
if .venv/bin/python -m archive_app.automation.research; then
  echo "脚本已结束，请查看运行报告和待手动下载清单。"
else
  echo "运行未全部完成，请查看报告或上面的提示。"
fi
read -r -p "按回车关闭。" unused
