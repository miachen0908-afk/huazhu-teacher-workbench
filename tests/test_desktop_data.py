import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path

from archive_app.desktop_data import DATABASE, import_workspace


class DesktopDataTests(unittest.TestCase):
    def test_import_copies_wal_data_and_keeps_original_and_external_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, destination = root / '旧版数据', root / '桌面数据'
            source.mkdir()
            (source / '课程归档').mkdir()
            (source / '课程归档' / '材料.txt').write_text('资料', encoding='utf-8')
            (source / '平台加密会话').mkdir()
            external = root / '另存作品' / 'clip.mp4'
            original = sqlite3.connect(source / DATABASE)
            original.execute('PRAGMA journal_mode=WAL')
            original.execute('CREATE TABLE files(path TEXT)')
            original.executemany('INSERT INTO files VALUES(?)', [(str(source / '课程归档'),), (str(external),)])
            original.commit()

            try:
                import_workspace(source, destination)
                self.assertEqual(original.execute('SELECT path FROM files').fetchone()[0], str(source / '课程归档'))
            finally:
                original.close()

            with closing(sqlite3.connect(destination / DATABASE)) as copied:
                self.assertEqual(copied.execute('SELECT path FROM files').fetchall(),
                                 [(str(destination.resolve() / '课程归档'),), (str(external),)])
            self.assertEqual((destination / '课程归档' / '材料.txt').read_text(encoding='utf-8'), '资料')
            self.assertFalse((destination / '平台加密会话').exists())
            with self.assertRaises(ValueError):
                import_workspace(source, destination)
