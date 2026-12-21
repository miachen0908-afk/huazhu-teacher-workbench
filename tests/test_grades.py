import base64
from io import BytesIO
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from archive_app.attendance_import import attendance_action
from archive_app.grade_exports import export_grades
from archive_app.grades import ENTRY_COLUMNS, calculate_attendance, gradebook, save_attendance_rule, save_attendance_status, save_inputs, set_final_task
from archive_app.workspace import Workspace, packed


class GradebookTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Workspace(Path(directory.name))
        with self.workspace.connect() as db:
            db.executescript("""
                INSERT INTO terms VALUES(1,'测试学期');
                INSERT INTO courses VALUES(1,'TEST','测试课程');
                INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'01','一班'),(2,1,'02','二班');
                INSERT INTO students VALUES(1,'0001','示例甲'),(2,'0002','示例乙');
                INSERT INTO enrollments(id,section_id,student_id) VALUES(1,1,1),(2,2,2);
                INSERT INTO tasks VALUES(1,1,'小作业','平时作业','综合评分','{}',''),
                                        (2,1,'期末考核','期末作品','综合评分','{}','');
                INSERT INTO work_groups VALUES(1,2,'参考组','ref');
            """)
            db.execute('INSERT INTO plans(course_id,details) VALUES(1,?)', (packed({
                'process': 40, 'final': 60, 'attendance': 20, 'assignments': 60, 'participation': 20,
            }),))
            db.executemany('''INSERT INTO scores(task_id,enrollment_id,group_id,score,parts,appraisal,teacher_note,rubric)
                VALUES(?,?,?,?,'[]','','',?)''', [
                (1, 1, None, 17.5, '{"max":20}'),
                (2, None, 1, 100, '{"max":100}'),
            ])

    def test_entry_uses_process_total_and_live_personal_review(self):
        row = gradebook(self.workspace, 1)[0]['rows'][0]
        self.assertEqual(row['defaults']['assignments'], 87.5)
        self.assertIsNone(row['values']['final'])
        self.assertIsNone(row['total'])
        updates = [
            {'student': 1, 'field': 'attendance', 'value': 90},
            {'student': 1, 'field': 'participation', 'value': 65},
        ]
        with self.workspace.connect() as db:
            db.execute("INSERT INTO grade_inputs(enrollment_id,final) VALUES(1,99)")
            db.execute("INSERT INTO sources(kind,offering_id,section_id,path,label) VALUES('学生名单',1,1,'示例','示例')")
            db.execute('INSERT INTO imported_rows VALUES(1,1,?)',
                       (packed({'columns': [{'label': '性别', 'value': '女'}]}),))
        self.assertIsNone(gradebook(self.workspace, 1)[0]['rows'][0]['values']['final'])
        self._save_final(2, 0)
        row = save_inputs(self.workspace, 1, updates)['rows'][0]
        self.assertEqual(row['process'], 84)
        self.assertEqual(row['total'], 33.6)
        self.assertEqual(row['entry'], ['0001', '示例甲', '女', 84, None, 0, None, 33.6, None])
        self._save_final(2, 46)
        book = gradebook(self.workspace, 1)[0]
        self.assertEqual(book['entryColumns'], ENTRY_COLUMNS)
        self.assertEqual(book['rows'][0]['entry'][5:8], [92, None, 88.8])
        self.assertEqual(gradebook(self.workspace, 2)[0]['rows'][0]['entry'],
                         ['0002', '示例乙', None, None, None, None, None, None, None])

    def _save_final(self, task_id, score):
        rubric = {'max': 50, 'levels': [{'min': 0, 'name': '通过', 'words': ['已评']}], 'dimensions': []}
        with self.workspace.connect() as db:
            db.execute('UPDATE tasks SET rubric=? WHERE id=?', (packed(rubric), task_id))
        self.workspace.save_score(task_id, {'student': 1, 'score': score})

    def test_multiple_final_tasks_use_explicit_selection(self):
        with self.workspace.connect() as db:
            db.execute("INSERT INTO tasks VALUES(3,1,'另一件作品','期末作品','综合评分','{}','')")
        self._save_final(2, 46)
        self._save_final(3, 40)
        self.assertIsNone(gradebook(self.workspace, 1)[0]['finalTask'])
        book = set_final_task(self.workspace, 1, 3)
        self.assertEqual(book['finalTask']['id'], 3)
        self.assertEqual(book['rows'][0]['entry'][5], 80)
        with self.assertRaises(ValueError):
            set_final_task(self.workspace, 1, 1)

    def test_foreign_section_update_rolls_back_entire_batch(self):
        with self.assertRaises(ValueError):
            save_inputs(self.workspace, 1, [
                {'student': 1, 'field': 'attendance', 'value': 90},
                {'student': 2, 'field': 'participation', 'value': 100},
            ])
        self.assertIsNone(gradebook(self.workspace, 1)[0]['rows'][0]['manual']['attendance'])

    @staticmethod
    def sign_ins(*statuses):
        return [{'label': f'位置签到(2026/11/{index:02d})', 'value': status}
                for index, status in enumerate(statuses, start=1)]

    def test_attendance_deductions_and_absence_boundary(self):
        rule = {'weeks': 16, 'max_absences': 3, 'late_penalty': 2}
        record = self.sign_ins('未参与', '缺勤', '旷课', '迟到', '早退', '病假', '教师代签')
        result = calculate_attendance([record, record], rule)
        self.assertEqual((result['absent'], result['late'], result['early'], result['leave']), (3, 1, 1, 1))
        self.assertEqual((result['score'], result['status']), (77.25, '有考试资格'))
        result = calculate_attendance([record], {**rule, 'weeks': 8})
        self.assertEqual(result['score'], 58.5)
        result = calculate_attendance([record + [self.sign_ins(*(['已签'] * 7), '未参与')[-1]]], rule)
        self.assertEqual((result['score'], result['status']), (None, '无考试资格'))
        conflict = calculate_attendance([self.sign_ins('迟到'), self.sign_ins('未参与')], rule)
        self.assertEqual((conflict['score'], conflict['status']), (None, '记录待核对'))

    def test_attendance_rule_fills_process_and_flags_entry(self):
        with self.workspace.connect() as db:
            db.execute("INSERT INTO sources(kind,offering_id,section_id,path,label) VALUES('学习通签到',1,1,'示例','示例')")
            db.execute('INSERT INTO imported_rows VALUES(1,1,?)',
                       (packed({'columns': self.sign_ins('未参与', '迟到', '已签', '公假')}),))
        save_inputs(self.workspace, 1, [{'student': 1, 'field': 'participation', 'value': 90}])
        self._save_final(2, 46)
        rule = {'weeks': 10, 'max_absences': 3, 'late_penalty': 2}
        book = save_attendance_rule(self.workspace, 1, rule)
        row = book['rows'][0]
        self.assertEqual((row['values']['attendance'], row['process'], row['entry'][5:]), (88, 88, [92, None, 90.4, None]))
        self.assertEqual(book['rollCall']['rows'][0]['remark'], 88)
        payload, _ = export_grades(self.workspace, 1, 'attendance')
        workbook = load_workbook(BytesIO(payload))
        self.addCleanup(workbook.close)
        self.assertEqual((workbook.active['AA7'].value, workbook.active['AA7'].data_type), (88, 'n'))
        book = save_attendance_rule(self.workspace, 1, {**rule, 'max_absences': 0})
        row = book['rows'][0]
        self.assertEqual(row['entry'][5:], [None, None, None, '无考试资格'])
        self.assertIsNone(book['rollCall']['rows'][0]['remark'])
        row = save_attendance_rule(self.workspace, 1, rule)['rows'][0]
        self.assertEqual(row['entry'][5], 92)
        save_attendance_rule(self.workspace, 1, {**rule, 'late_penalty': 100})
        payload, _ = export_grades(self.workspace, 1, 'attendance')
        zero_book = load_workbook(BytesIO(payload))
        self.addCleanup(zero_book.close)
        self.assertEqual(zero_book.active['AA7'].value, 0)
        with self.assertRaises(ValueError):
            save_attendance_rule(self.workspace, 1, {**rule, 'weeks': 7})

    def test_attendance_import_preview_and_roll_call_overflow(self):
        labels = ['位置签到(2026/11/01)', '位置签到(2026/11/01)',
                  *(f'普通签到(2026/11/{day:02d})' for day in range(2, 19))]
        values = ['迟到', '未参与', *(['已签'] * 16), '']
        text = '\n'.join('\t'.join(row) for row in [
            ['姓名', '学号/工号', *labels], ['', '', *(['状态'] * len(labels))],
            ['示例甲', '0001', *values], ['示例乙', '0002', *values],
        ])
        upload = {'section': 1, 'name': '签到.tsv', 'content': base64.b64encode(text.encode()).decode()}
        preview = attendance_action(self.workspace, {**upload, 'phase': 'preview'})
        self.assertEqual(preview['counts'], {'matched': 1, 'unmatched': 1, 'pending': 1, 'new': 19, 'duplicate': 0})
        self.assertEqual(gradebook(self.workspace, 1)[0]['rollCall']['columns'], [])
        self.assertEqual(attendance_action(self.workspace, {**upload, 'phase': 'commit',
                         'signature': preview['signature']})['imported'], 1)
        repeated = attendance_action(self.workspace, {**upload, 'phase': 'preview'})
        self.assertFalse(repeated['canSave'])
        self.assertEqual(repeated['counts']['duplicate'], 19)
        view = gradebook(self.workspace, 1)[0]['rollCall']
        self.assertEqual([column['occurrence'] for column in view['columns'][:2]], [1, 2])
        self.assertEqual([entry['display'] for entry in view['rows'][0]['events'][:2]], ['迟到', '缺勤'])
        self.assertIsNone(view['rows'][0]['remark'])
        payload, filename = export_grades(self.workspace, 1, 'attendance')
        self.assertTrue(filename.endswith('.xlsx'))
        book = load_workbook(BytesIO(payload))
        self.addCleanup(book.close)
        sheet = book.active
        self.assertEqual((sheet.max_row, sheet.max_column), (7, 27))
        self.assertEqual(sheet['C7'].value, '0001')
        self.assertIn('I5:Z5', sheet.merged_cells)
        self.assertEqual(sheet['Z6'].value, 18)
        self.assertIsNone(sheet['AA7'].value)
        self.assertEqual(list(book['补充签到'].values)[1], ('0001', '示例甲', 19, '2026-11-18', '普通签到', '空白'))

    def test_attendance_status_edits_persist_recalculate_and_export_without_changing_import(self):
        columns = [
            {'label': '位置签到(2026/10/26)', 'value': '未参与'},
            {'label': '位置签到(2026/10/26)', 'value': '已签'},
        ]
        source_details = packed({'columns': columns})
        with self.workspace.connect() as db:
            db.execute("INSERT INTO sources(kind,offering_id,section_id,path,label) VALUES('学习通签到',1,1,'原始签到','原始签到')")
            db.execute('INSERT INTO imported_rows VALUES(1,1,?)', (source_details,))
        rule = {'weeks': 10, 'max_absences': 3, 'late_penalty': 2}
        before = save_attendance_rule(self.workspace, 1, rule)
        self.assertEqual(before['rows'][0]['values']['attendance'], 90)
        request = {'section': 1, 'student': 1, 'event': before['rollCall']['columns'][0],
                   'original': '未参与', 'status': '请假'}
        saved = save_attendance_status(self.workspace, request)
        self.assertEqual([d['display'] for d in saved['rollCall']['rows'][0]['events']], ['请假', '出勤'])
        self.assertEqual((saved['rows'][0]['attendance']['leave'], saved['rows'][0]['values']['attendance']), (1, 100))
        with self.assertRaisesRegex(ValueError, '已变化'):
            save_attendance_status(self.workspace, {**request, 'status': '出勤'})
        with self.assertRaisesRegex(ValueError, '当前教学班'):
            save_attendance_status(self.workspace, {**request, 'student': 2})
        with self.assertRaises(ValueError):
            save_attendance_status(self.workspace, {**request, 'status': '随意文本'})
        save_attendance_status(self.workspace, {**request, 'original': '请假', 'status': '缺勤'})
        reopened = Workspace(self.workspace.directory)
        self.assertEqual(gradebook(reopened, 1)[0]['rollCall']['rows'][0]['remark'], 90)
        sheet = load_workbook(BytesIO(export_grades(reopened, 1, 'attendance')[0])).active
        self.assertEqual((sheet['I7'].value, sheet['J7'].value, sheet['AA7'].value), ('缺勤', '出勤', 90))
        with self.workspace.connect() as db:
            self.assertEqual(db.execute('SELECT details FROM imported_rows').fetchone()[0], source_details)
            self.assertEqual(db.execute('SELECT count(*) FROM scores').fetchone()[0], 2)

    def test_attendance_edit_resolves_conflict_and_preserves_manual_grade(self):
        with self.workspace.connect() as db:
            for source, status in [(1, '已签'), (2, '未参与')]:
                db.execute("INSERT INTO sources(id,kind,offering_id,section_id,path,label) VALUES(?,'学习通签到',1,1,?,'签到')",
                           (source, f'签到{source}'))
                db.execute('INSERT INTO imported_rows VALUES(?,1,?)',
                           (source, packed({'columns': self.sign_ins(status)})))
        book = save_attendance_rule(self.workspace, 1, {'weeks': 10, 'max_absences': 0, 'late_penalty': 2})
        event = book['rollCall']['columns'][0]
        original = book['rollCall']['rows'][0]['events'][0]['status']
        request = {'section': 1, 'student': 1, 'event': event, 'status': '出勤', 'original': original}
        saved = save_attendance_status(self.workspace, request)
        self.assertEqual((saved['rows'][0]['attendance']['pending'], saved['rows'][0]['values']['attendance']), (0, 100))
        save_inputs(self.workspace, 1, [{'student': 1, 'field': 'attendance', 'value': 75}])
        saved = save_attendance_status(self.workspace, {**request, 'original': '出勤', 'status': '请假'})
        self.assertEqual((saved['rollCall']['rows'][0]['remark'], saved['rows'][0]['values']['attendance']), (100, 75))
        saved = save_attendance_status(self.workspace, {**request, 'original': '请假', 'status': '缺勤'})
        self.assertEqual(saved['rows'][0]['attendance']['status'], '无考试资格')

    def test_attendance_reimport_can_fill_gender_without_adding_an_activity(self):
        def upload(header, gender):
            text = '\n'.join([
                '学号,姓名,' + header + ',位置签到(2026/10/26)',
                '0001,示例甲,' + gender + ',已签',
            ])
            return {'section': 1, 'name': '签到.csv', 'content': base64.b64encode(text.encode()).decode()}
        def commit(data):
            preview = attendance_action(self.workspace, {**data, 'phase': 'preview'})
            attendance_action(self.workspace, {**data, 'phase': 'commit', 'signature': preview['signature']})
            return preview
        commit(upload('性别', ''))
        filled = commit(upload(' 性 别 ', ' 女性 '))
        self.assertTrue(filled['canSave'])
        self.assertEqual(filled['counts']['new'], 0)
        self.assertEqual(filled['counts']['duplicate'], 1)
        book = gradebook(self.workspace, 1)[0]
        self.assertEqual(book['rows'][0]['gender'], '女')
        self.assertEqual(book['rollCall']['rows'][0]['identity'][4], '女')
        self.assertEqual(len(book['rollCall']['columns']), 1)
        repeated = attendance_action(self.workspace, {**upload(' 性 别 ', ' 女性 '), 'phase': 'preview'})
        self.assertFalse(repeated['canSave'])
        workbook = load_workbook(BytesIO(export_grades(self.workspace, 1, 'attendance')[0]))
        self.addCleanup(workbook.close)
        self.assertEqual(workbook.active['E7'].value, '女')

    def test_attendance_reimport_replaces_old_dates_and_statuses(self):
        def commit(text):
            data = {'section': 1, 'name': '签到.csv',
                    'content': base64.b64encode(text.encode()).decode()}
            preview = attendance_action(self.workspace, {**data, 'phase': 'preview'})
            attendance_action(self.workspace, {**data, 'phase': 'commit', 'signature': preview['signature']})
            return preview

        commit('学号,姓名,位置签到(2026/10/26),普通签到(2026/10/27)\n0001,示例甲,未参与,已签')
        view = gradebook(self.workspace, 1)[0]['rollCall']
        save_attendance_status(self.workspace, {'section': 1, 'student': 1,
            'event': view['columns'][0], 'original': view['rows'][0]['events'][0]['status'], 'status': '请假'})
        preview = commit('学号,姓名,位置签到(2026/10/26)\n0001,示例甲,已签')
        self.assertEqual(preview['counts']['pending'], 0)
        view = gradebook(self.workspace, 1)[0]['rollCall']
        self.assertEqual(len(view['columns']), 1)
        self.assertEqual(view['rows'][0]['events'][0]['display'], '出勤')

    def test_roster_gender_matches_enrollment_and_keeps_conflicts_unresolved(self):
        with self.workspace.connect() as db:
            for source, student, gender in [(1, 1, '男'), (2, 2, '女')]:
                db.execute("INSERT INTO sources(id,kind,path,label) VALUES(?,'学生名单',?,'原点名册')",
                           (source, str(source)))
                db.execute('INSERT INTO imported_rows VALUES(?,?,?)',
                           (source, student, packed({'columns': [{'label': '性别', 'value': gender}]})))
        self.assertEqual(gradebook(self.workspace, 1)[0]['rows'][0]['gender'], '男')
        self.assertEqual(gradebook(self.workspace, 2)[0]['rows'][0]['gender'], '女')
        with self.workspace.connect() as db:
            db.execute("INSERT INTO sources(id,kind,path,label) VALUES(3,'学生名单','3','另一记录')")
            db.execute('INSERT INTO imported_rows VALUES(3,1,?)',
                       (packed({'columns': [{'label': '性别', 'value': '女'}]}),))
        self.assertIsNone(gradebook(self.workspace, 1)[0]['rows'][0]['gender'])
