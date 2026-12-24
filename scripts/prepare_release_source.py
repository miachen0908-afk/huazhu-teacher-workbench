"""Prepare an allowlisted source snapshot without copying teacher runtime data."""
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROOT_FILES = ('requirements.txt', '.gitignore', '部署说明.md',
              '启动归档助手.command', '启动归档助手.bat', '运行平台采集.command',
              '安装依赖.command', '安装依赖.bat', '发布README.md', 'docs/.nojekyll', '.github/workflows/desktop-build.yml')
DIRECTORIES = {
    'archive_app': {'.py', '.sql', '.json', '.doc', '.docx'},
    'web': {'.png','.html', '.js', '.css', '.md', '.txt', '.gz', '.wasm'},
    'tests': {'.py'},
    'scripts': {'.py'},
    'desktop': {'.icns', '.ico','.py', '.html', '.txt', '.md', '.csv'},
    'docs': {'.html', '.css'},
}


def source_files():
    for name in ROOT_FILES:
        yield ROOT / name
    for directory, suffixes in DIRECTORIES.items():
        for path in sorted((ROOT / directory).rglob('*')):
            relative = path.relative_to(ROOT / directory)
            if any(part.startswith('.') or part == '__pycache__' for part in relative.parts):
                continue
            if path.is_file() and (path.suffix in suffixes or path.name.startswith('LICENSE')):
                if path.is_symlink():
                    raise ValueError('发布源文件不能是符号链接：' + str(path.relative_to(ROOT)))
                yield path


def main():
    destination = ROOT / '.发布准备' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    source = destination / 'source'
    source.mkdir(parents=True, exist_ok=False)
    manifest = []
    for path in source_files():
        if path.is_symlink():
            raise ValueError('发布源文件不能是符号链接。')
        relative = path.relative_to(ROOT)
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        manifest.append({'path': relative.as_posix(), 'bytes': target.stat().st_size,
                         'sha256': hashlib.sha256(target.read_bytes()).hexdigest()})
    # The working README describes this teacher's populated workspace. Use a fresh-user introduction.
    readme = (ROOT / '发布README.md').read_text(encoding='utf-8')
    (source / 'README.md').write_text(readme, encoding='utf-8')
    manifest.append({'path': 'README.md', 'bytes': len(readme.encode()),
                     'sha256': hashlib.sha256(readme.encode()).hexdigest()})
    (destination / '文件清单.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'已准备 {len(manifest)} 个源文件，未上传。\n{source}')


if __name__ == '__main__':
    main()
