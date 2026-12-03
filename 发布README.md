# 华珠教师归档工作台

面向高校教师的本地课程考核与材料归档工具。支持课程与名册导入、考勤核对、过程成绩、作业点评、作品评阅、成绩粘贴和归档材料管理。

这是可下载后在自己电脑运行的源码版，暂未包含 Python 运行环境。下载文件不含示例学生、成绩、作品或平台登录会话。

## 安装与启动

1. 安装 **Python 3.11 或以上版本**，Windows 安装时勾选 **Add Python to PATH**。
2. 下载并解压整个项目，保留文件夹内的文件结构。
3. macOS 双击 `安装依赖.command`，Windows 双击 `安装依赖.bat`。首次安装需要联网，依赖安装到项目的 `.venv` 文件夹。
4. macOS 双击 `启动归档助手.command`，Windows 双击 `启动归档助手.bat`。
5. 浏览器打开 <http://127.0.0.1:8765/>。使用过程中保持启动窗口开启，结束时在终端按 Ctrl+C。

macOS 如果系统不允许打开脚本，可在终端进入项目文件夹运行 `bash 安装依赖.command` 和 `bash 启动归档助手.command`。请勿关闭系统安全设置。

首次使用从空白数据库开始：先导入学期课表，再导入学生名单、考核要求、签到和作业成绩。成绩权重由教师核对后设置。

## 依赖与可选功能

- 基础依赖：openpyxl、PyMuPDF、Playwright、cryptography，由安装脚本按 `requirements.txt` 安装。
- Word 预览、旧版 XLS/DOC 转换需要另外安装 LibreOffice。Office/WPS 可用于编辑原格式归档材料。
- 平台同步还需在项目终端执行 `.venv/bin/python -m playwright install chromium`；Windows 对应 `.venv\Scripts\python.exe -m playwright install chromium`。平台同步为阶段 A 功能，需人工登录；不能下载的内容保留手动入口。
- 内置中文图片识别资源，安装后图片识别可离线运行。
- 部分视频编码能否播放取决于浏览器，FFmpeg/FFprobe 可补充媒体信息检测。

## 数据存放与备份

课程、名单和成绩默认保存在 `运行数据/archive.sqlite3`，归档文件默认保存在 `运行数据/课程归档`。可在工作台更改归档位置。作品按原位置登记，原始文件不会被修改。

更换版本前先关闭服务，备份整个 `运行数据` 文件夹及另选的归档目录，保留原始作品。不要将个人运行数据提交到公开仓库。

GitHub 页面仅提供介绍和下载。程序运行在本机，不依赖 AI API。Windows 的全部业务流程仍需实机验收。

部署结构见[部署说明](部署说明.md)。随附 OCR 第三方许可见 [web/ocr](web/ocr/README.md)。
