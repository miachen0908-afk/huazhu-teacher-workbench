"""Build one desktop bundle for the current operating system and architecture."""
import os
import plistlib
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import PyInstaller.__main__


ROOT = Path(__file__).resolve().parents[1]
NAME = 'HuazhuTeacherWorkbench'
DISPLAY_NAME = '华珠教师归档助手'
sys.path.insert(0, str(ROOT))
from archive_app.app_settings import VERSION


def main():
    os.chdir(ROOT)
    options = [
        '--noconfirm', '--windowed', '--onedir', '--name', NAME,
        '--osx-bundle-identifier', 'org.huazhu.teacher-workbench',
        '--paths', str(ROOT),
        '--icon', str(ROOT / 'desktop' / ('brand.icns' if sys.platform == 'darwin' else 'brand.ico')),
        '--python-option', 'X utf8',
        '--collect-data', 'playwright',
        '--add-data', 'web:web',
        '--add-data', 'archive_app/schema.sql:archive_app',
        '--add-data', 'desktop/welcome.html:desktop',
    ]
    for item in (ROOT / 'archive_app').rglob('*'):
        if item.suffix in {'.doc', '.docx', '.json'} and item.is_file():
            relative = item.relative_to(ROOT)
            options.extend(['--add-data', f'{relative}:{relative.parent}'])
    PyInstaller.__main__.run([*options, 'desktop/launcher.py'])
    if sys.platform == 'darwin':
        bundle = ROOT / 'dist' / (NAME + '.app')
        plist = bundle / 'Contents' / 'Info.plist'
        info = plistlib.loads(plist.read_bytes())
        info.update(CFBundleName=DISPLAY_NAME, CFBundleDisplayName=DISPLAY_NAME,
                    CFBundleShortVersionString=VERSION, CFBundleVersion=VERSION)
        plist.write_bytes(plistlib.dumps(info))
        subprocess.run(['codesign','--force','--sign','-',str(bundle)],check=True)
        destination = bundle.with_name(DISPLAY_NAME + '.app')
        if destination.exists():
            previous = ROOT / 'build' / ('desktop-previous-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.app')
            previous.parent.mkdir(parents=True, exist_ok=True)
            destination.rename(previous)
        bundle.rename(destination)


if __name__ == '__main__':
    main()
