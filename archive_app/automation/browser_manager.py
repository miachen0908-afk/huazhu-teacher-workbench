import hashlib
import os
from pathlib import Path
from uuid import uuid4

from .adapters import describe_page
from .session_store import SessionStore
from .browser_runtime import launch_browser, mode_for, MODES
from ..workspace import name_segment


class BrowserManager:
    """All methods run on the same automation worker thread."""

    def __init__(self, directory, record_download):
        self.directory = directory
        self.record_download = record_download
        self.driver = None
        self.contexts = {}
        self.browser = None
        self.platform_browsers = {}
        self.browser_choices = {}
        self.store = SessionStore(directory)
        self.receipts = {}
        self.headless = False

    def start(self):
        if self.driver is None:
            from playwright.sync_api import sync_playwright
            self.driver = sync_playwright().start()

    def connect(self, platform, url):
        self.start()
        selected=mode_for(self.directory,platform)
        if platform in self.contexts and self.browser_choices.get(platform,{}).get('mode')!=selected:
            self.disconnect(platform)
        if platform not in self.contexts:
            state = self.store.load(platform)
            browser,actual=launch_browser(self.driver,selected,headless=self.headless)
            try: context = browser.new_context(accept_downloads=True, storage_state=state)
            except Exception:
                browser.close()
                raise
            self.platform_browsers[platform]=browser
            self.browser_choices[platform]={'mode':selected,'actual':actual,'name':MODES[actual],'version':browser.version}
            self.browser=browser
            self.contexts[platform] = context
            context.on('page', lambda page: self.watch_downloads(platform, page))
            for page in context.pages:
                self.watch_downloads(platform, page)
        context = self.contexts[platform]
        page = context.pages[0] if context.pages else context.new_page()
        # Some portals wait minutes for optional scripts before DOMContentLoaded.
        # Wait for the actual document and visible body, then inspect its controls.
        page.goto(url, wait_until='commit', timeout=30000)
        page.locator('body').wait_for(state='visible', timeout=20000)
        page.bring_to_front()
        result = describe_page(page)
        result['browserVersion']=self.platform_browsers[platform].version
        result['browser']=self.browser_choices[platform]
        return result

    def watch_downloads(self, platform, page):
        page.on('download', lambda download: self.download(platform, download))

    def download(self, platform, download):
        if download in self.receipts:
            return self.receipts[download]
        folder = self.directory / '平台下载' / platform
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        original = Path(download.suggested_filename).name
        filename = uuid4().hex + '-' + name_segment(Path(original).stem) + Path(original).suffix[:12]
        path = folder / filename
        try:
            download.save_as(path)
            if os.name != 'nt':
                path.chmod(0o600)
            checksum = hashlib.sha256(path.read_bytes()).hexdigest()
            relative = str(path.relative_to(self.directory))
            identifier = self.record_download(platform, relative, original, checksum)
            result = {'id': identifier, 'path': relative, 'name': original, 'checksum': checksum}
            self.receipts[download] = result
            return result
        except Exception:
            path.unlink(missing_ok=True)
            self.record_download(platform, '', '', '')
            return None

    def inspect(self, platform):
        context = self.contexts.get(platform)
        if context is None or not context.pages:
            raise ValueError('浏览器窗口已关闭，请重新连接平台。')
        # The teacher can navigate or open a new tab before requesting inspection.
        pages = [page for page in context.pages if page.url.startswith(('http://', 'https://'))]
        if not pages:
            raise ValueError('请先在平台浏览器中打开待调研页面。')
        result = describe_page(pages[-1])
        result['browserVersion'] = self.platform_browsers[platform].version
        result['browser']=self.browser_choices[platform]
        self.store.save(platform, context.storage_state(indexed_db=True))
        return result

    def relogin(self, platform, url):
        self.disconnect(platform, save=False)
        self.store.forget(platform)
        return self.connect(platform, url)

    def disconnect(self, platform, save=True):
        context = self.contexts.pop(platform, None)
        try:
            if context and save:
                self.store.save(platform, context.storage_state(indexed_db=True))
        finally:
            try:
                if context: context.close()
            finally:
                browser=self.platform_browsers.pop(platform,None)
                if browser: browser.close()
                self.browser_choices.pop(platform,None)

    def pump(self):
        for platform, context in list(self.contexts.items()):
            try:
                if context.pages:
                    context.pages[0].wait_for_timeout(50)
                else:
                    self.disconnect(platform)
            except Exception:
                try: self.disconnect(platform,save=False)
                except Exception: pass

    def close(self):
        for platform in list(self.contexts):
            try: self.disconnect(platform)
            except Exception: pass
        if self.driver:
            self.driver.stop()
