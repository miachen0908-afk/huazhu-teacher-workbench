"""Installer step and offline startup check; never connects to teaching platforms."""
import argparse
import subprocess
import sys
import threading
import time
from . import browser_runtime
from .browser_runtime import launch_browser, BrowserStartError, MODES


def install_command():
    if getattr(sys, 'frozen', False):
        from playwright._impl._driver import compute_driver_executable, get_driver_env
        executable, cli = compute_driver_executable()
        return [executable, cli, 'install', 'chromium'], get_driver_env()
    return [sys.executable, '-m', 'playwright', 'install', 'chromium'], None


_setup_lock = threading.Lock()
_last_failure = 0


def prepare_desktop_browser(mode='auto'):
    """Share one installation between the background check and the first connection."""
    global _last_failure
    if mode not in ('auto', 'chromium'):
        return
    with _setup_lock:
        available = {b['mode'] for b in browser_runtime.inventory() if b['installed']}
        if 'chromium' in available or (mode == 'auto' and available):
            return
        if _last_failure and time.monotonic() - _last_failure < 10:
            return
        command, env = install_command()
        try:
            result = subprocess.run(command, env=env, timeout=240,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if result.returncode:
                _last_failure = time.monotonic()
        except (OSError, subprocess.TimeoutExpired):
            _last_failure = time.monotonic()
        finally:
            browser_runtime.clear_inventory()


def prepare(check_only=False,mode='auto'):
    installed=True
    if not check_only:
        print('正在安装匹配当前版本的 Chromium（已安装的版本会复用）…',flush=True)
        command, environment = install_command()
        try:
            kwargs = {'env': environment} if environment else {}
            installed = subprocess.run(command, **kwargs).returncode == 0
        except OSError: installed=False
        if not installed: print('Chromium 下载未完成，正在检查本机已有的备用浏览器。',flush=True)
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as driver:
            browser,key=launch_browser(driver,mode,headless=True)
            version=browser.version
            browser.close()
    except BrowserStartError as error:
        print(str(error),flush=True)
        return 1
    print('本地空白页启动检查通过：'+MODES[key]+' '+version,flush=True)
    if not installed or key!='chromium':
        print('将使用可用浏览器；在平台连接设置中可更改。Chromium 未就绪时可稍后重新运行「安装依赖」。',flush=True)
    print('浏览器已就绪。请启动工作台，连接平台并用自己的账号登录。',flush=True)
    return 0


def main():
    parser=argparse.ArgumentParser(description='自动化浏览器安装与本地检查')
    parser.add_argument('--check-only',action='store_true')
    parser.add_argument('--browser',choices=tuple(MODES),default='auto')
    args=parser.parse_args()
    try: return prepare(args.check_only,args.browser)
    except Exception:
        print('浏览器检查未完成，请确认 Python 依赖已安装后重新运行「安装依赖」。',flush=True)
        return 1


if __name__=='__main__': raise SystemExit(main())
