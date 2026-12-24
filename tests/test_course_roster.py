import tempfile
import unittest
from pathlib import Path

from archive_app.course_roster import change, roster_check
from archive_app.grades import gradebook
from archive_app.folder_groups import formal_students
from archive_app.workspace import Workspace


class CourseRosterTests(unittest.TestCase):
    def test_replace_remove_restore_and_class_isolation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            ws = Workspace(root / 'data')
            with ws.connect() as db:
                db.executescript("""
                    INSERT INTO terms VALUES(1,'学期');
                    INSERT INTO courses VALUES(1,'A','课程');
                    INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                    INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'A','甲班'),(2,1,'B','乙班');
                """)
            first = change(ws, 1, 'add', data={'number':'001','name':'甲'}, commit=True)
            self.assertEqual(first['count'], 1)
            with ws.connect() as db:
                db.execute("INSERT INTO tasks VALUES(1,1,'作品','期末作品','综合评分','{}','')")
                group = ws.group(db, 1, '第一组', 'class:1:第一组')
                ws.set_member(db, 1, group, ws.students(db, 1)[0]['id'], True)
            change(ws, 2, 'add', data={'number':'002','name':'乙'}, commit=True)
            with ws.connect() as db:
                db.execute('UPDATE sections SET expected=2 WHERE id=1')
                check = roster_check(db,1)
                self.assertEqual((check['count'],check['expected']),(1,2))
                self.assertTrue(roster_check(db,1,check['signature'])['checkedAt'])
                self.assertIsNone(roster_check(db,2)['checkedAt'])
                original = ws.students(db, 1)[0]['id']
                db.execute('INSERT INTO grade_inputs(enrollment_id,participation) VALUES(?,85)', (original,))
            path = root / '名单.csv'
            path.write_text('学号,姓名\n002,姓名冲突\n', encoding='utf-8')
            self.assertTrue(change(ws, 1, 'replace', path=path)['issues'])
            path.write_text('学号,姓名\n003,丙\n', encoding='utf-8')
            preview = change(ws, 1, 'replace', path=path)
            self.assertEqual([p['id'] for p in preview['removed']], [original])
            self.assertEqual(len(gradebook(ws, 1)[0]['rows']), 1)
            with self.assertRaisesRegex(ValueError, '重新预览'):
                change(ws, 1, 'replace', path=path, data={'signature':'stale'}, commit=True)
            change(ws, 1, 'replace', path=path, data=preview, commit=True)
            with ws.connect() as db:
                self.assertIsNone(roster_check(db,1)['checkedAt'])
                with self.assertRaisesRegex(ValueError,'重新核对'):
                    roster_check(db,1,check['signature'])
            with ws.connect() as db:
                self.assertEqual([(p['number'],p['section_id']) for p in ws.students(db,1)], [('003',1),('002',2)])
                other = ws.students(db,1)[0]['id']
                self.assertEqual(db.execute('SELECT participation FROM grade_inputs WHERE enrollment_id=?', (original,)).fetchone()[0], 85)
            self.assertEqual(ws.review(1)['groups'][0]['members'], [])
            with ws.connect() as db:
                self.assertEqual(db.execute('SELECT enrollment_id FROM group_members').fetchone()[0], original)
                self.assertEqual([p['number'] for p in formal_students(ws, db, ws.task(db, 1), 1)], ['003'])
            change(ws,1,'remove',data={'student':other},commit=True)
            self.assertEqual(gradebook(ws,1)[0]['rows'], [])
            change(ws,1,'add',data={'number':'001','name':'甲'},commit=True)
            self.assertEqual(gradebook(ws,1)[0]['rows'][0]['id'], original)
            self.assertEqual(ws.review(1)['groups'][0]['members'][0]['enrollment_id'], original)
