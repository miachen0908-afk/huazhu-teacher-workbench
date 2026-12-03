"""Versioned local downloads and a durable, credential-free collection report."""
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .adapters import PLATFORMS
from .session_store import private_write
from ..workspace import name_segment, packed


class CollectionRun:
    def __init__(self, ws, course, term):
        self.ws = ws
        self.folder = ws.directory / '平台采集报告' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.data = {'course': course, 'term': term, 'started_at': datetime.now(timezone.utc).isoformat(),
                     'status': 'running', 'items': [], 'downloads': []}
        self.save()

    def save(self):
        private_write(self.folder / '运行报告.json', packed(self.data).encode())
        lines = ['# 平台采集运行报告', '', f"课程 {self.data['course']}", f"学期 {self.data['term'] or '按平台当前学期'}", '',
                 '## 操作结果', '']
        for item in self.data['items']:
            lines.append(f"- {item['platform']}，{item['item']}，{item['status']}。{item['message']}")
        lines.extend(['', '## 已下载原文件', ''])
        for file in self.data['downloads']:
            lines.append(f"- {file['name']}，本地相对路径 `{file['path']}`，SHA-256 `{file['checksum']}`")
        private_write(self.folder / '运行报告.md', ('\n'.join(lines) + '\n').encode())
        manual = ['# 待手动下载或核对', '']
        for item in self.data['items']:
            if item['status'] in ('manual_required', 'failed', 'cancelled'):
                manual.append(f"- [ ] {item['platform']}，{item['item']}。{item['message']}")
        private_write(self.folder / '待手动下载清单.md', ('\n'.join(manual) + '\n').encode())

    def item(self, platform, item, status, message):
        self.data['items'].append(dict(platform=platform, item=item, status=status, message=message))
        print(f"[{platform}] {item} — {message}", flush=True)
        self.save()

    def download(self, platform, download):
        name = Path(download.suggested_filename).name
        suffix = Path(name).suffix[:12]
        folder = self.ws.directory / '平台下载' / platform
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = folder / (uuid4().hex + '-' + name_segment(Path(name).stem) + suffix)
        try:
            download.save_as(target)
            target.chmod(0o600)
            checksum = hashlib.sha256(target.read_bytes()).hexdigest()
            relative = str(target.relative_to(self.ws.directory))
            with self.ws.connect() as db:
                # Stage-A collection registers raw files only.
                db.execute('INSERT OR IGNORE INTO platform_connections(platform,entry_url) VALUES(?,?)',
                           (platform, PLATFORMS[platform]['entry_url']))
                identifier=db.execute('INSERT INTO platform_downloads(platform,relative_path,original_name,checksum) VALUES(?,?,?,?) RETURNING id',
                                      (platform, relative, name, checksum)).fetchone()[0]
            entry = dict(id=identifier,platform=platform, name=name, path=relative, checksum=checksum)
            self.data['downloads'].append(entry)
            self.save()
        except Exception:
            target.unlink(missing_ok=True)
            self.item(platform, '下载文件', 'failed', '原文件下载未完成，请在平台检查下载状态，完成后手动导入。')

    def archive(self,kind,section=None,term=''):
        from ..raw_materials import archive_download
        entry=self.data['downloads'][-1]
        result=archive_download(self.ws,entry['id'],kind,section,term)
        entry['archive']=result
        if result['status']!='archived':
            self.item(entry['platform'],entry['name'],'manual_required',result['message'])
        self.save()

    def finish(self, status='completed'):
        if status == 'completed' and any(item['status'] in ('manual_required', 'failed') for item in self.data['items']):
            status = 'completed_with_manual'
        self.data['status'] = status
        self.data['finished_at'] = datetime.now(timezone.utc).isoformat()
        self.save()
