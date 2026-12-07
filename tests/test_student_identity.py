import sqlite3
import tempfile
import unittest
from pathlib import Path
from archive_app.workspace import Workspace
from archive_app.student_identity import migrate


class IdentityMigrationTests(unittest.TestCase):
    def test_legacy_ids_and_foreign_keys_survive_and_missing_numbers_are_distinct(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'legacy.sqlite3'
            db=sqlite3.connect(path)
            db.executescript(Path('archive_app/schema.sql').read_text())
            db.executescript("""INSERT INTO terms VALUES(1,'学期');INSERT INTO courses VALUES(1,'A','课程');
                INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'A','班');
                INSERT INTO students VALUES(17,'230001','学生');
                INSERT INTO enrollments(id,section_id,student_id) VALUES(19,1,17);""")
            db.close();migrate(path);migrate(path)
            db=sqlite3.connect(path)
            self.assertEqual(db.execute('SELECT id,student_id,identity_status FROM enrollments').fetchall(),[(19,17,'confirmed')])
            db.execute("INSERT INTO students(number,name) VALUES(NULL,'待核对甲'),(NULL,'待核对乙')")
            self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall());db.close()

    def test_workspace_initialization_is_repeatable(self):
        with tempfile.TemporaryDirectory() as folder:
            Workspace(Path(folder));w=Workspace(Path(folder))
            with w.connect() as db:
                self.assertIn('identity_status',{r['name'] for r in db.execute('PRAGMA table_info(enrollments)')})
