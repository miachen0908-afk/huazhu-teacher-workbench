import base64
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook

from archive_app.assignment_import import assignment_action, uploaded_workbook
from archive_app.assignment_summary import change_column, read_summary, save_comments, save_sheet
from archive_app.grade_exports import export_appraisals, export_assignment_summary
from archive_app.grades import gradebook, save_inputs
from archive_app.rubrics import validate_rubric
from archive_app.task_documents import WordHTMLTables
from archive_app.workspace import Workspace, packed
from archive_app.server import application_action


def word_grades(rows):
    def row_xml(values):
        grid = '<w:tcPr><w:gridSpan w:val="4"/></w:tcPr>' if len(values) == 1 else ''
        return '<w:tr>' + ''.join(f'<w:tc>{grid}<w:p><w:r><w:t>{escape(value)}</w:t></w:r></w:p></w:tc>'
                                  for value in values) + '</w:tr>'

    document = ('<?xml version="1.0" encoding="UTF-8"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:body><w:p><w:r><w:t>成绩说明</w:t></w:r></w:p>'
                '<w:tbl><w:tblGrid>' + '<w:gridCol w:w="2200"/>' * 4 + '</w:tblGrid>' +
                row_xml(['学习通导出成绩']) + ''.join(row_xml(values) for values in rows) +
                '</w:tbl></w:body></w:document>')
    content_types = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Override PartName="/word/document.xml" '
                     'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
    relationships = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                     '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
                     'Target="word/document.xml"/></Relationships>')
    with BytesIO() as stream:
        with ZipFile(stream, 'w') as archive:
            archive.writestr('[Content_Types].xml', content_types)
            archive.writestr('_rels/.rels', relationships)
            archive.writestr('word/document.xml', document)
        return stream.getvalue()


class ReviewWorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Workspace(Path(temp.name))
        with self.workspace.connect() as db:
            db.executescript("""
                INSERT INTO terms VALUES(1,'验证学期');
                INSERT INTO courses VALUES(1,'T-01','测试照明');
                INSERT INTO offerings(id,term_id,course_id,teacher,department) VALUES(1,1,1,'示例教师','示例学院');
                INSERT INTO sections(id,offering_id,code,name)
                    VALUES(1,1,'TEST-01','教学班甲'),(2,1,'TEST-02','教学班乙');
                INSERT INTO students VALUES(1,'0001','样本一'),(2,'0002','样本二'),(3,'0003','样本三'),
                    (4,'0004','样本四'),(5,'0005','样本五'),(6,'0006','样本六');
                INSERT INTO enrollments(id,section_id,student_id) VALUES(1,1,1),(2,1,2),(3,1,3),(4,1,4),(5,1,5),(6,2,6);
            """)
            for task_id, title, kind, mode, rubric in [
                (1, '练习甲', '平时作业', '综合评分', self.rubric(20)),
                (2, '练习乙', '平时作业', '分项评分', self.rubric(100, detailed=True)),
                (3, '期末作品甲', '期末作品', '分项评分', self.rubric(100, detailed=True)),
            ]:
                db.execute('INSERT INTO tasks VALUES(?,1,?,?,?,?,?)',
                           (task_id, title, kind, mode, packed(validate_rubric(rubric, mode)), ''))
            db.execute("INSERT INTO work_groups VALUES(1,3,'参考组','ref')")

    @staticmethod
    def rubric(maximum, detailed=False):
        return {'max': maximum, 'levels': [
            {'min': maximum * .8, 'name': '良好', 'words': ['总评良好']},
            {'min': 0, 'name': '待提升', 'words': ['总评待提升']},
        ], 'dimensions': [
            {'name': '用光', 'max': 60, 'scope': '小组', 'words': [['用光鲜明'], ['用光可加强']]},
            {'name': '报告', 'max': 40, 'scope': '个人', 'words': [[], []]},
        ] if detailed else []}

    def test_dimension_tags_optional_and_exported(self):
        with self.workspace.connect() as db:
            rubric = self.workspace.task(db, 3)['rubric']
            rubric['dimension_tags'] = True
            rubric['dimensions'][0]['words'][0].append('层次清晰')
            db.execute('UPDATE tasks SET rubric=? WHERE id=3', (packed(rubric),))
        data = {'student': 1, 'parts': [50, 34], 'choices': [[], []]}
        self.assertEqual(self.workspace.save_score(3, data)['appraisal'], '')
        data['choices'][0] = ['用光鲜明', '层次清晰']
        self.workspace.save_score(3, data)
        content, _ = export_appraisals(self.workspace, 3, 1)
        self.assertIn('用光鲜明；层次清晰。', list(load_workbook(BytesIO(content)).active.values)[2])
        data['parts'][0] = 40
        with self.assertRaisesRegex(ValueError, '当前档次'):
            self.workspace.save_score(3, data)

    def import_request(self, text, mappings):
        return self.import_document('学习通.csv', text.encode(), mappings)

    def import_document(self, filename, content, mappings):
        payload = {'name': filename, 'content': base64.b64encode(content).decode()}
        inspected = assignment_action(self.workspace, {**payload, 'phase': 'inspect'})
        return {**payload, 'fingerprint': inspected['fingerprint'], 'section': 1,
                'sheet': inspected['sheets'][0]['name'], 'mappings': mappings}

    def test_multi_column_import_preserves_existing_and_averages_only_complete_students(self):
        self.workspace.save_score(1, {'student': 2, 'score': 19, 'note': '教师原评'})
        file = ('导出标题,\n学号,姓名,练习甲,练习乙（满分 50）\n0001,样本一,0,40\n0002,样本二,75,\n'
                '0003,样本三,76,51\n0004,样本四,90,47\n0004,样本四,90,47\n'
                '0005,姓名误写,88,46\n0006,样本六,88,39\n')
        request = self.import_request(file, [{'column': 2, 'task': 1, 'maximum': 100}, {'column': 3, 'task': 2, 'maximum': 50}])
        preview = assignment_action(self.workspace, {**request, 'phase': 'preview'})
        self.assertEqual(preview['counts'], {
            '可导入': 3, '已有成绩': 1, '缺分': 1, '分数无效或超范围': 1, '学号重复': 4, '姓名冲突': 2, '班级名单未匹配': 2,
        })
        assignment_action(self.workspace, {**request, 'phase': 'commit', 'signature': preview['signature']})
        rows = gradebook(self.workspace, 1)[0]['rows']
        self.assertEqual([row['defaults']['assignments'] for row in rows[:3]], [40, None, None])
        self.assertEqual(self.workspace.review(2)['scores'][0]['appraisal'], '总评良好。')
        self.assertEqual(self.workspace.review(2)['scores'][0]['parts'], [])
        original = next(score for score in self.workspace.review(1)['scores'] if score['enrollment_id'] == 2)
        self.assertEqual((original['score'], original['teacher_note']), (19, '教师原评'))
        overridden = save_inputs(self.workspace, 1, [{'student': 1, 'field': 'assignments', 'value': 87}])
        self.assertEqual(overridden['rows'][0]['values']['assignments'], 87)
        cleared = save_inputs(self.workspace, 1, [{'student': 1, 'field': 'assignments', 'value': None}])
        self.assertEqual(cleared['rows'][0]['values']['assignments'], 40)

    def test_repreview_after_concurrent_score(self):
        request = self.import_request('学号,成绩\n0001,50\n', [{'column': 1, 'task': 1, 'maximum': 100}])
        result = assignment_action(self.workspace, {**request, 'phase': 'preview'})
        self.workspace.save_score(1, {'student': 1, 'score': 15})
        with self.assertRaisesRegex(ValueError, '重新预览'):
            assignment_action(self.workspace, {**request, 'phase': 'commit', 'signature': result['signature']})

    def test_column_edit_clear_delete_and_section_scoping(self):
        self.workspace.save_score(1, {'student': 1, 'score': 16})
        self.workspace.save_score(1, {'student': 6, 'score': 18})
        self.workspace.save_score(2, {'student': 1, 'parts': [50, 40]})
        save_comments(self.workspace, 1, [{'student': 1, 'comment': '教师综合点评', 'original': ''}])
        summary = read_summary(self.workspace, 1)
        revision = summary['tasks'][0]['revision']
        summary = change_column(self.workspace, 1, 1, {'operation': 'save', 'revision': revision,
            'updates': [{'student': 1, 'score': 20}, {'student': 2, 'score': 0}]})
        self.assertEqual(summary['rows'][0]['average'], 95)
        self.assertEqual(summary['rows'][1]['scores'][0]['score'], 0)
        self.assertEqual(gradebook(self.workspace, 1)[0]['rows'][0]['defaults']['assignments'], 95)
        with self.assertRaisesRegex(ValueError, '已变化'):
            change_column(self.workspace, 1, 1, {'operation': 'delete', 'revision': revision})
        summary = change_column(self.workspace, 1, 1, {'operation': 'save', 'revision': summary['tasks'][0]['revision'],
            'updates': [{'student': 1, 'score': None}]})
        self.assertIsNone(summary['rows'][0]['average'])
        summary = change_column(self.workspace, 1, 1, {'operation': 'delete', 'revision': summary['tasks'][0]['revision']})
        self.assertEqual([t['id'] for t in summary['tasks']], [2])
        self.assertEqual(summary['rows'][0]['average'], 90)
        self.assertEqual(summary['rows'][0]['comment'], '教师综合点评')
        self.assertEqual(gradebook(self.workspace, 1)[0]['rows'][0]['defaults']['assignments'], 90)
        other = read_summary(self.workspace, 2)
        self.assertEqual([t['id'] for t in other['tasks']], [1, 2])
        self.assertEqual(other['rows'][0]['scores'][0]['score'], 18)
        sheet = load_workbook(BytesIO(export_assignment_summary(self.workspace, 1)[0])).active
        self.assertEqual((sheet['D3'].value, sheet['E3'].value), (90, '教师综合点评'))
        with self.workspace.connect() as db:
            self.assertEqual(list(db.execute('PRAGMA foreign_key_check')), [])

    def test_sheet_save_commits_scores_and_comments_together(self):
        self.workspace.save_score(1, {'student': 1, 'score': 16})
        self.workspace.save_score(2, {'student': 1, 'parts': [50, 40]})
        before = read_summary(self.workspace, 1)
        columns = [{'task': task['id'], 'revision': task['revision'],
                    'updates': [{'student': 1, 'score': score}]}
                   for task, score in zip(before['tasks'], (20, 80))]
        with self.assertRaisesRegex(ValueError, '已更新'):
            save_sheet(self.workspace, 1, {'columns': columns,
                'comments': [{'student': 1, 'comment': '综合评价', 'original': '过期点评'}]})
        self.assertEqual(read_summary(self.workspace, 1)['rows'][0]['average'], 85)
        after = save_sheet(self.workspace, 1, {'columns': columns,
            'comments': [{'student': 1, 'comment': '综合评价', 'original': ''}]})
        self.assertEqual(after['rows'][0]['average'], 90)
        self.assertEqual(after['rows'][0]['comment'], '综合评价')

    def test_manual_assignment_is_class_scoped_and_counts_toward_grade(self):
        with self.workspace.connect() as db:
            db.execute("DELETE FROM tasks WHERE kind='平时作业'")
        data = {'section': 1, 'title': '练习', 'maximum': 20}
        summary = application_action(self.workspace, 'assignment-add', data)
        self.assertEqual(read_summary(self.workspace, 2)['tasks'], [])
        with self.assertRaisesRegex(ValueError, '已存在'):
            application_action(self.workspace, 'assignment-add', data)
        application_action(self.workspace, 'assignment-add', {**data, 'section': 2})
        task = summary['tasks'][0]
        column = {'task': task['id'], 'revision': task['revision'],
                  'updates': [{'student': 1, 'score': 17.5}, {'student': 2, 'score': 0}]}
        result = save_sheet(self.workspace, 1, {'columns': [column]})
        self.assertEqual([r['average'] for r in result['rows'][:3]], [87.5, 0, None])
        self.assertEqual(gradebook(self.workspace, 1)[0]['rows'][0]['defaults']['assignments'], 87.5)
        self.assertIsNone(read_summary(self.workspace, 2)['rows'][0]['average'])

    def test_simple_import_uses_total_excludes_ids_and_creates_on_confirm(self):
        with self.workspace.connect() as db:
            db.execute("DELETE FROM tasks WHERE kind='平时作业'")
        text = ('学号/工号,学生姓名,单位ID,课程ID,分数,简答题(满分100.0)\n'
                '0001,样本一,678,1234,80,95\n0002,样本二,678,1234,0,50\n0003,姓名错误,678,1234,90,95\n')
        data = {'simple': True, 'title': '第一次作业', 'section': 1, 'name': '学习通.csv',
                'content': base64.b64encode(text.encode()).decode()}
        preview = assignment_action(self.workspace, {**data, 'phase': 'preview'})
        self.assertEqual(preview['counts'], {'可导入': 2, '姓名冲突': 1})
        self.assertEqual([row['score'] for row in preview['rows']], [80, 0, None])
        with self.workspace.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM tasks WHERE kind='平时作业'").fetchone()[0], 0)
        assignment_action(self.workspace, {**data, 'phase': 'commit', 'signature': preview['signature']})
        with self.assertRaisesRegex(ValueError, '已存在'):
            assignment_action(self.workspace, {**data, 'phase': 'preview'})
        second = {**data, 'title': '第二次作业', 'content': base64.b64encode(text.replace(',80,', ',90,').encode()).decode()}
        preview = assignment_action(self.workspace, {**second, 'phase': 'preview'})
        assignment_action(self.workspace, {**second, 'phase': 'commit', 'signature': preview['signature']})
        self.assertEqual([r['average'] for r in read_summary(self.workspace, 1)['rows'][:2]], [85, 0])

    def test_simple_import_names_and_averages_are_independent_by_section(self):
        with self.workspace.connect() as db:
            db.execute("DELETE FROM tasks WHERE kind='平时作业'")

        def import_scores(section, title, number, name, score):
            text = f'学号,姓名,总分\n{number},{name},{score}\n'
            data = {'simple': True, 'title': title, 'section': section, 'name': '成绩.csv',
                    'content': base64.b64encode(text.encode()).decode()}
            preview = assignment_action(self.workspace, {**data, 'phase': 'preview'})
            return assignment_action(self.workspace, {**data, 'phase': 'commit', 'signature': preview['signature']})

        first = import_scores(1, '第一次作业', '0001', '样本一', 80)
        self.assertEqual(read_summary(self.workspace, 2)['tasks'], [])
        second = import_scores(2, '第一次作业', '0006', '样本六', 60)
        self.assertNotEqual(first['task'], second['task'])
        import_scores(1, '第二次作业', '0001', '样本一', 100)
        self.assertEqual([t['title'] for t in read_summary(self.workspace, 1)['tasks']], ['第一次作业','第二次作业'])
        self.assertEqual([t['title'] for t in read_summary(self.workspace, 2)['tasks']], ['第一次作业'])
        self.assertEqual(gradebook(self.workspace, 1)[0]['rows'][0]['defaults']['assignments'], 90)
        self.assertEqual(gradebook(self.workspace, 2)[0]['rows'][0]['defaults']['assignments'], 60)

    def test_legacy_imports_recover_scope_from_provenance(self):
        with self.workspace.connect() as db:
            db.execute('DELETE FROM assignment_scope_migrated')
            db.execute("INSERT INTO sources(id,kind,path,label,offering_id,section_id) VALUES(1,'学习通作业成绩','legacy','成绩表',1,1)")
            db.execute('INSERT INTO imported_rows VALUES(?,?,?)', (1,1,packed({'scores':[{'task':1}]})))
        migrated = Workspace(self.workspace.directory)
        self.assertEqual([t['id'] for t in read_summary(migrated,1)['tasks']], [1,2])
        self.assertEqual([t['id'] for t in read_summary(migrated,2)['tasks']], [2])

    def test_word_and_excel_import_feed_same_average_and_export(self):
        self.workspace.save_score(1, {'student': 2, 'score': 19})
        request = self.import_document('学习通.docx', word_grades([
            ['学号', '姓名', '练习甲', '练习乙（满分 50）'], ['0001', '样本一', '0', '40'], ['0002', '样本二', '15', ''],
            ['0003', '样本三', '18', ''], ['0006', '样本六', '18', '45'],
        ]), [{'column': 2, 'task': 1, 'maximum': 20}, {'column': 3, 'task': 2, 'maximum': 50}])
        preview = assignment_action(self.workspace, {**request, 'phase': 'preview'})
        self.assertEqual(request['sheet'], '表格 1')
        self.assertEqual(preview['counts'], {'可导入': 3, '已有成绩': 1, '缺分': 2, '班级名单未匹配': 2})
        assignment_action(self.workspace, {**request, 'phase': 'commit', 'signature': preview['signature']})
        with self.assertRaisesRegex(ValueError, 'XLS'):
            uploaded_workbook(request, 'attendance')

        book = Workbook()
        book.active.append(['学号', '姓名', '成绩'])
        book.active.append(['0003', '样本三', 76.67])
        with BytesIO() as stream:
            book.save(stream)
            single = self.import_document('第二次.xlsx', stream.getvalue(), [{'column': 2, 'task': 2, 'maximum': 100}])
        preview = assignment_action(self.workspace, {**single, 'phase': 'preview'})
        assignment_action(self.workspace, {**single, 'phase': 'commit', 'signature': preview['signature']})

        rows = read_summary(self.workspace, 1)['rows']
        self.assertEqual([(s['score'], s['maximum']) for s in rows[0]['scores']], [(0, 20), (80, 100)])
        self.assertEqual([row['average'] for row in rows[:3]], [40, None, 83.34])
        self.assertEqual([row['defaults']['assignments'] for row in gradebook(self.workspace, 1)[0]['rows'][:3]],
                         [40, None, 83.34])
        save_inputs(self.workspace, 1, [{'student': 1, 'field': 'assignments', 'value': 96}])
        self.assertEqual(gradebook(self.workspace, 1)[0]['rows'][0]['values']['assignments'], 96)
        save_comments(self.workspace, 1, [{'student': 1, 'comment': '两次作业综合点评\n教师补充', 'original': ''}])
        payload, filename = export_assignment_summary(self.workspace, 1)
        sheet = load_workbook(BytesIO(payload)).active
        self.assertEqual(filename, '大湾区电影学院 测试照明（教学班甲）平时作业点评表.xlsx')
        self.assertEqual(sheet['A1'].value, '大湾区电影学院 测试照明（教学班甲）平时作业点评表')
        self.assertEqual(sheet['A1'].value, read_summary(self.workspace, 1)['title'])
        self.assertEqual(sheet.print_title_rows, '$1:$2')
        self.assertEqual([cell.value for cell in sheet[2]], ['序号', '学号', '姓名', '平时作业平均成绩', '综合点评'])
        self.assertEqual([sheet[key].value for key in ['B3', 'D3', 'E3', 'D4', 'D5']],
                         ['0001', 40, '两次作业综合点评\n教师补充', None, 83.34])

    def test_summary_comments_are_scoped_conflict_checked_and_clearable(self):
        with self.assertRaisesRegex(ValueError, '当前教学班'):
            save_comments(self.workspace, 1, [{'student': 1, 'comment': '例一', 'original': ''},
                                             {'student': 6, 'comment': '例六', 'original': ''}])
        self.assertEqual(read_summary(self.workspace, 1)['rows'][0]['comment'], '')
        save_comments(self.workspace, 1, [{'student': 1, 'comment': '现有点评', 'original': ''}])
        with self.assertRaisesRegex(ValueError, '已更新'):
            save_comments(self.workspace, 1, [{'student': 1, 'comment': '旧页面提交', 'original': ''}])
        cleared = save_comments(self.workspace, 1, [{'student': 1, 'comment': '', 'original': '现有点评'}])
        self.assertEqual(cleared['rows'][0]['comment'], '')
        other = read_summary(self.workspace, 2)['rows']
        self.assertEqual([(row['number'], row['comment']) for row in other], [('0006', '')])

    def test_legacy_native_parser_preserves_table_boundaries_and_merges(self):
        parser = WordHTMLTables()
        parser.feed('''<table><tr><td colspan="3">学习通成绩</td></tr>
            <tr><td>学号</td><td>姓名</td><td>练习乙</td></tr>
            <tr><td rowspan="2">0002</td><td>样本二</td><td>45</td></tr>
            <tr><td>另行登记</td><td>0</td></tr></table>
            <table><tr><td>另一张表</td></tr></table>''')
        self.assertEqual(parser.tables, [
            ('表格 1', [['学习通成绩', '', ''], ['学号', '姓名', '练习乙'], ['0002', '样本二', '45'], ['', '另行登记', '0']]),
            ('表格 2', [['另一张表']]),
        ])

    def test_final_comments_follow_current_membership_and_saved_reviews(self):
        ws = self.workspace
        with ws.connect() as db:
            db.executescript("""
                INSERT INTO work_groups VALUES(2,3,'参考组','class:1:参考组'),(3,3,'参考组','class:2:参考组');
                INSERT INTO group_section_scope VALUES(1,1),(2,1),(3,2);
                INSERT INTO group_members VALUES(1,1,0),(1,2,0),(3,6,0);
                INSERT INTO group_film_reviews VALUES
                    (3,1,NULL,'{"final":"光线自然"}',1,CURRENT_TIMESTAMP),
                    (3,2,NULL,'{"final":"影调统一"}',1,CURRENT_TIMESTAMP),
                    (3,3,NULL,'{"final":"另一班"}',1,CURRENT_TIMESTAMP);
                INSERT INTO individual_report_reviews VALUES
                    (3,1,'{"appraisal":"报告清晰","teacher_note":"教师补充"}',1,CURRENT_TIMESTAMP);
            """)
        ws.save_score(3, {'student':1,'parts':[50,34],'note':'教师补充'})
        def exported(section):
            return load_workbook(BytesIO(export_appraisals(ws,3,section)[0])).active
        sheet = exported(1)
        self.assertEqual(sheet['E3'].value,'小组：光线自然\n个人：报告清晰\n教师补充\n总评良好；用光鲜明。')
        self.assertEqual(sheet['E4'].value,'光线自然')
        self.assertEqual(sheet['E3'].value,ws.review(3)['memberComments'][1])
        self.assertEqual(exported(2)['E3'].value,'另一班')
        with ws.connect() as db:
            db.execute("UPDATE group_film_reviews SET draft=? WHERE group_id=1",(packed({'total':90,'final':'光比准确'}),))
            db.execute('UPDATE group_members SET group_id=2 WHERE enrollment_id=1')
        sheet = exported(1)
        self.assertTrue(sheet['E3'].value.startswith('小组：影调统一'))
        self.assertEqual(sheet['E4'].value,'光比准确')
        with ws.connect() as db:
            db.execute('DELETE FROM group_members WHERE enrollment_id=1')
        self.assertEqual(exported(1)['E3'].value,'报告清晰\n教师补充\n总评良好；用光鲜明。')

    def test_exports_use_saved_personal_grade_and_latest_comments(self):
        self.workspace.save_score(3, {'group': 1, 'parts': [59]})
        self.workspace.save_score(3, {'student': 1, 'parts': [50, 34], 'note': '教师补充'})
        payload, name = export_appraisals(self.workspace, 3, 1)
        sheet = load_workbook(BytesIO(payload)).active
        self.assertIn('期末作品点评表', name)
        self.assertEqual(sheet['A1'].value, '示例学院（教学班甲+测试照明）学生期末作业点评')
        self.assertEqual([cell.value for cell in sheet[2]], ['序号','学号','姓名','期末成绩','按照评分标准进行点评'])
        self.assertEqual(sheet['B3'].value, '0001')
        self.assertEqual(sheet['D3'].value, 84)
        self.assertEqual(sheet['E3'].value, '总评良好；用光鲜明。\n教师补充')
        self.assertIsNone(sheet['D4'].value)
        self.workspace.save_score(3, {'student': 1, 'parts': [20, 25]})
        latest = load_workbook(BytesIO(export_appraisals(self.workspace, 3, 1)[0])).active
        self.assertEqual(latest['D3'].value, 45)
        self.assertIn('总评待提升', latest['E3'].value)
        payload, filename = export_appraisals(self.workspace, 1, 2)
        sheet = load_workbook(BytesIO(payload)).active
        self.assertEqual(sheet['A1'].value, read_summary(self.workspace, 2)['title'])
        self.assertEqual((sheet['D2'].value, sheet['B3'].value, sheet['D3'].value), ('平时作业成绩', '0006', None))
        self.assertEqual(filename, sheet['A1'].value + '.xlsx')
