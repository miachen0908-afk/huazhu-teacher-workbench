"""Shared browser policy. Fallback applies to startup, never platform navigation."""
import os
import shutil
import sys
import threading
import time
from pathlib import Path
from contextlib import closing

MODES={'auto':'自动（Chromium → Chrome → Edge）','chromium':'Chromium','chrome':'Google Chrome','msedge':'Microsoft Edge'}
ORDER=('chromium','chrome','msedge')
CACHE_LOCK=threading.Lock()
_inventory_cache=None


class BrowserStartError(ValueError):
    pass


def mode_for(directory,platform):
    import sqlite3
    database=Path(directory)/'archive.sqlite3'
    if not database.is_file(): return 'auto'
    with closing(sqlite3.connect(database)) as db:
        try: row=db.execute('SELECT mode FROM platform_browser_preferences WHERE platform=?',(platform,)).fetchone()
        except sqlite3.OperationalError: return 'auto'
    return row[0] if row else 'auto'


def installed_channel(channel):
    if sys.platform=='darwin':
        name={'chrome':'Google Chrome.app/Contents/MacOS/Google Chrome','msedge':'Microsoft Edge.app/Contents/MacOS/Microsoft Edge'}[channel]
        return any((base/name).is_file() for base in (Path('/Applications'),Path.home()/'Applications'))
    if sys.platform=='win32':
        name={'chrome':'Google/Chrome/Application/chrome.exe','msedge':'Microsoft/Edge/Application/msedge.exe'}[channel]
        return any((Path(os.environ[key])/name).is_file() for key in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA') if os.environ.get(key))
    names={'chrome':('google-chrome','google-chrome-stable'),'msedge':('microsoft-edge','microsoft-edge-stable')}[channel]
    return any(shutil.which(name) for name in names)


def clear_inventory():
    global _inventory_cache
    with CACHE_LOCK:
        _inventory_cache = None


def inventory(driver=None):
    global _inventory_cache
    if driver:
        chromium=Path(driver.chromium.executable_path).is_file()
    else:
        with CACHE_LOCK:
            if _inventory_cache and time.monotonic()-_inventory_cache[0]<30:
                return _inventory_cache[1]
            try:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as runtime: result=inventory(runtime)
            except Exception:
                result=[{'mode':key,'name':MODES[key],'installed':installed_channel(key) if key!='chromium' else False} for key in ORDER]
            _inventory_cache=(time.monotonic(),result)
            return result
    return [{'mode':key,'name':MODES[key],'installed':chromium if key=='chromium' else installed_channel(key)} for key in ORDER]


def launch_browser(driver,mode='auto',headless=False):
    if mode not in MODES: raise BrowserStartError('请选择自动、Chromium、Chrome 或 Edge。')
    attempts=[]
    for key in ORDER if mode=='auto' else (mode,):
        browser=None
        try:
            kwargs={'headless':headless,'timeout':15000}
            if key!='chromium': kwargs['channel']=key
            browser=driver.chromium.launch(**kwargs)
            context=browser.new_context()
            page=context.new_page()
            page.goto('about:blank')
            context.close()
            return browser,key
        except Exception:
            attempts.append(MODES[key])
            if browser:
                try: browser.close()
                except Exception: pass
    if getattr(sys,'frozen',False):
        raise BrowserStartError('无法启动'+('、'.join(attempts))+'。请检查网络后重试连接，或在连接设置中选择可用浏览器。')
    raise BrowserStartError('无法启动'+('、'.join(attempts))+'。请重新运行「安装依赖」，或在连接设置中选择已安装的 Chrome / Edge。')
