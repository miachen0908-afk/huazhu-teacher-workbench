"""Native desktop window for the archive workbench."""
import argparse
import os
import sys
import threading
from contextlib import ExitStack, contextmanager
from pathlib import Path

import webview

from archive_app import app_settings
from archive_app.desktop_data import data_directory, import_workspace
from archive_app.server import open_server
from archive_app.workspace import Workspace

TITLE = '华珠教师归档助手'


def configure_browser_cache():
    # Frozen Playwright defaults to a private browser folder inside the signed bundle.
    if sys.platform == 'darwin':
        cache = Path.home() / 'Library' / 'Caches'
    elif sys.platform == 'win32':
        cache = Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData' / 'Local'))
    else:
        cache = Path(os.environ.get('XDG_CACHE_HOME', Path.home() / '.cache'))
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(cache / 'ms-playwright'))


def main():
    configure_browser_cache()
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', type=Path, default=data_directory())
    parser.add_argument('--smoke-test', action='store_true')
    parser.add_argument('--import-from', type=Path)
    parser.add_argument('--install-browser', action='store_true')
    parser.add_argument('--check-browser', action='store_true')
    args = parser.parse_args()
    if args.install_browser or args.check_browser:
        from archive_app.automation.browser_setup import prepare
        return prepare(check_only=args.check_browser)
    if args.import_from:
        import_workspace(args.import_from, args.data)
    if args.smoke_test:
        welcome_page()
        import json
        from urllib.request import Request, urlopen
        with serve(args.data) as (server, url):
            with urlopen(url, timeout=10) as response:
                assert response.status == 200 and '归档'.encode() in response.read()
            with urlopen(url + 'api/overview', timeout=10) as response:
                assert response.status == 200
            request = Request(url + 'api/actions/ai-settings', data=b'{}',
                              headers={'Content-Type': 'application/json', 'Origin': url.rstrip('/')})
            with urlopen(request, timeout=10) as response:
                settings = json.load(response)
                assert set(settings['protocols']) == {'openai', 'anthropic', 'gemini'}
                assert 'api_key' not in settings
        return

    from archive_app.automation.browser_setup import prepare_desktop_browser
    threading.Thread(target=prepare_desktop_browser, daemon=True, name='browser-setup').start()
    webview.settings['ALLOW_DOWNLOADS'] = True
    webview.settings['ALLOW_FILE_URLS'] = False
    webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True
    if args.data.exists():
        with serve(args.data) as (server, url):
            webview.create_window(TITLE, url, width=1280, height=860, min_size=(900, 600))
            webview.start()
    else:
        first_launch(args.data)


@contextmanager
def serve(data):
    with open_server(0, data, False) as server:
        server.workspace = Workspace(data)
        server.workspace.automation_port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        threading.Thread(target=app_settings.startup, args=(server.workspace,), daemon=True).start()
        try:
            yield server, f'http://127.0.0.1:{server.server_port}/'
        finally:
            server.shutdown()
            thread.join()


def welcome_page():
    folder = Path(sys._MEIPASS) / 'desktop' if getattr(sys, 'frozen', False) else Path(__file__).parent
    return (folder / 'welcome.html').read_text(encoding='utf-8')


def first_launch(data):
    with ExitStack() as session:
        opening = threading.Lock()

        class Setup:
            def open_workspace(self, migrate):
                if not opening.acquire(blocking=False):
                    return None
                try:
                    if migrate:
                        chosen = window.create_file_dialog(webview.FileDialog.FOLDER)
                        if not chosen:
                            return None
                        import_workspace(Path(chosen[0]), data)
                    _, url = session.enter_context(serve(data))
                    webview.create_window(TITLE, url, width=1280, height=860, min_size=(900, 600))
                    window.destroy()
                    return None
                except (OSError, ValueError) as exc:
                    return str(exc)
                finally:
                    opening.release()

        # Keep migration capability solely in the setup window.
        page = welcome_page()
        window = webview.create_window(TITLE, html=page, js_api=Setup(), width=1280, height=860,
                                       min_size=(900, 600))
        webview.start()


if __name__ == '__main__':
    # GUI builds on Windows may not have console streams.
    with open(os.devnull, 'w', encoding='utf-8') as fallback:
        if sys.stdout is None:
            sys.stdout = fallback
        if sys.stderr is None:
            sys.stderr = fallback
        raise SystemExit(main())
