import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from archive_app.automation.adapters import clean_url
from archive_app.automation.session_store import SessionStore
from archive_app.automation.service import SyncService
from archive_app.workspace import Workspace


class PlatformAutomationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ws = Workspace(self.root)
        self.service = SyncService(self.ws)

    def test_session_state_is_encrypted_and_reusable(self):
        store = SessionStore(self.root)
        state = {'cookies': [{'name': 'session', 'value': 'secret-cookie', 'domain': 'example.test', 'path': '/'}],
                 'origins': [{'origin': 'https://example.test', 'localStorage': [{'name': 'token', 'value': 'secret-token'}]}]}
        store.save('academic', state)
        self.assertEqual(SessionStore(self.root).load('academic'), state)
        self.assertNotIn(b'secret-cookie', (store.folder / 'academic.bin').read_bytes())
        self.assertNotIn(b'secret-token', (store.folder / 'academic.bin').read_bytes())
        if os.name != 'nt':
            self.assertEqual(store.key_file.stat().st_mode & 0o777, 0o600)
            self.assertEqual(store.folder.stat().st_mode & 0o777, 0o700)
        (store.folder / 'academic.bin').write_bytes(b'invalid encrypted session')
        with self.assertRaisesRegex(ValueError, '重新登录'):
            store.load('academic')

    def test_entries_do_not_persist_transient_parameters_or_credentials(self):
        self.assertEqual(clean_url('http://202.103.141.242:801/frame/homes.action?v=secret#token'),
                         'http://202.103.141.242:801/frame/homes.action')
        with self.assertRaises(ValueError):
            clean_url('http://name:password@example.test')
        with self.assertRaises(ValueError):
            clean_url('file:///etc/passwd')
        data = self.service.settings({'platform': 'academic', 'entry_url': 'https://example.test/login?ticket=secret',
                                     'account_label': '教师测试账号'})
        self.assertEqual(next(c for c in data['connections'] if c['platform'] == 'academic')['entry_url'],
                         'https://example.test/login')
        self.assertNotIn('secret', json.dumps(data))

    def test_tasks_are_serialized_cancelled_and_logged_without_touching_grades(self):
        class Idle:
            def is_alive(self):
                return True
        self.service.thread = Idle()
        result = self.service.submit({'platform': 'academic', 'action': 'connect'})
        with self.assertRaisesRegex(ValueError, '执行'):
            self.service.submit({'platform': 'academic', 'action': 'inspect'})
        cancelled = self.service.cancel(result['task'])
        self.assertEqual(cancelled['tasks'][0]['status'], 'cancelled')
        self.assertEqual(len(cancelled['tasks'][0]['logs']), 2)
        with self.assertRaises(ValueError):
            self.service.submit({'platform': 'academic', 'action': 'submit-final-grades'})
        with self.ws.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM scores').fetchone()[0], 0)

    def test_download_versions_keep_distinct_files(self):
        for index in range(2):
            self.service.download('academic', f'平台下载/academic/{index}-成绩.xlsx', '成绩.xlsx', 'checksum')
        with self.ws.connect() as db:
            rows = db.execute('SELECT relative_path FROM platform_downloads ORDER BY id').fetchall()
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0][0], rows[1][0])

    def test_collection_report_survives_manual_fallback_and_cancel(self):
        from archive_app.automation.downloads import CollectionRun
        run = CollectionRun(self.ws, '测试课程', '测试学期')
        run.item('chaoxing', '考勤', 'manual_required', '等待教师手动下载。')
        report = json.loads((run.folder / '运行报告.json').read_text())
        self.assertEqual(report['items'][0]['status'], 'manual_required')
        run.finish()
        report = json.loads((run.folder / '运行报告.json').read_text())
        self.assertEqual(report['status'], 'completed_with_manual')
        self.assertIn('- [ ] chaoxing，考勤', (run.folder / '待手动下载清单.md').read_text())
        run.finish('cancelled')
        self.assertEqual(json.loads((run.folder / '运行报告.json').read_text())['status'], 'cancelled')

    def test_assignment_download_validates_full_roster_and_duplicates(self):
        from archive_app.automation.research import validate_assignment
        path = self.root / '成绩.csv'
        path.write_text('学号,姓名,分数\n0001,测试甲,80\n0002,测试乙,90\n')
        self.assertEqual(validate_assignment(path, {'0001', '0002'}), 2)
        with self.assertRaises(ValueError):
            validate_assignment(path, {'0001', '0002', '0003'})
        path.write_text('学号,姓名,分数\n0001,测试甲,80\n0001,测试甲,90\n')
        with self.assertRaises(ValueError):
            validate_assignment(path, {'0001'})

    def test_inspection_keeps_original_frame_address_during_redirect(self):
        from archive_app.automation.adapters import describe_page
        class Frame:
            url = 'https://example.test/course?session=private'
            def evaluate(self, script):
                self.url = 'about:blank'
                return {'loginRequired': False, 'verificationPresent': False}
        class Page:
            url = 'https://example.test/course'
            frames = [Frame()]
        result = describe_page(Page())
        self.assertEqual(result['frames'][0]['url'], 'https://example.test/course')
