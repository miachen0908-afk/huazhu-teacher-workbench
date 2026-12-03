import tempfile
import unittest
from pathlib import Path

from archive_app.server import application_action
from archive_app.workspace import Workspace


class ProjectManagementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ws = Workspace(Path(self.temp.name))
        with self.ws.connect() as db:
            db.executescript("""
                INSERT INTO terms VALUES(1,'验证学期');
                INSERT INTO courses VALUES(1,'C1','影视照明'),(2,'C2','电影史');
                INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1),(2,1,2);
                INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'A-01','教学班甲');
                INSERT INTO students VALUES(1,'0001','学生甲');
                INSERT INTO enrollments(id,section_id,student_id) VALUES(1,1,1);
                INSERT INTO grade_inputs(enrollment_id,assignments) VALUES(1,88);
            """)

    def test_add_new_section_and_reject_duplicate_or_mismatched_section(self):
        created = application_action(self.ws, 'project-add', {'offering': 1, 'code': 'B-02', 'name': '教学班乙', 'expected': '32'})
        section = next(s for s in self.ws.overview()['offerings'][0]['sections'] if s['id'] == created['section'])
        self.assertEqual(section['expected'], 32)
        self.assertEqual(len([m for m in section['materials'] if m['current']]), 5)
        with self.assertRaisesRegex(ValueError, '已存在'):
            self.ws.add_project({'offering': 1, 'code': 'B-02', 'name': '重复班'})
        with self.assertRaisesRegex(ValueError, '不属于'):
            self.ws.add_project({'offering': 2, 'section': 1})

    def test_remove_and_restore_preserves_files_material_state_and_grades(self):
        created = self.ws.add_project({'offering': 1, 'section': 1})
        file = Path(created['directory'])/'自留文件.txt'
        file.write_text('教师原件')
        with self.ws.connect() as db:
            db.execute("UPDATE materials SET status='已完成',note='已核对' WHERE project_id=? AND number='01'", (created['id'],))
        application_action(self.ws, 'project-remove', {'project': created['id']})
        restored_ws = Workspace(self.ws.directory)
        section = restored_ws.overview()['offerings'][0]['sections'][0]
        self.assertIsNone(section['project_id'])
        self.assertEqual(section['enrolled'], 1)
        self.assertEqual(file.read_text(), '教师原件')
        with self.ws.connect() as db:
            self.assertEqual(db.execute('SELECT assignments FROM grade_inputs WHERE enrollment_id=1').fetchone()[0], 88)
        restored = self.ws.add_project({'offering': 1, 'section': 1})
        self.assertEqual(restored['id'], created['id'])
        self.assertEqual(restored['directory'], created['directory'])
        section = self.ws.overview()['offerings'][0]['sections'][0]
        self.assertEqual(section['materials'][0]['status'], '已完成')
        self.assertEqual(section['materials'][0]['note'], '已核对')
        self.assertEqual(file.read_text(), '教师原件')

    def test_invalid_new_section_does_not_create_partial_records(self):
        for data in ({'offering': 1, 'name': '缺班号'}, {'offering': 1, 'code': 'C', 'name': '班级', 'expected': '-1'}):
            with self.assertRaises(ValueError):
                self.ws.add_project(data)
        with self.ws.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM sections').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT count(*) FROM projects').fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
