import base64
import io
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from archive_app import film_reviews, rubrics, structured_rubrics, task_documents
from archive_app.server import application_action
from archive_app.workspace import Workspace, packed


def word_fixture(first='场面调度', upper='25–30'):
    w = task_documents.WORD
    root = ET.Element(w + 'document')
    body = ET.SubElement(root, w + 'body')

    def paragraph(parent, value):
        run = ET.SubElement(ET.SubElement(parent, w + 'p'), w + 'r')
        ET.SubElement(run, w + 't').text = value

    def table(rows):
        block = ET.SubElement(body, w + 'tbl')
        for contents in rows:
            row = ET.SubElement(block, w + 'tr')
            for value in contents:
                paragraph(ET.SubElement(row, w + 'tc'), value)

    table([['评分维度', '满分（分）'], [first, '30'], ['灯光表现', '70']])
    table([['档次', '成片总分', first, '灯光表现'],
           ['通过', '80–100', upper, '56–70'], ['待完善', '0–79', '0–23', '0–55']])
    table([['评分登记'], ['']])
    for i, (title, points, ranges) in enumerate(
        ((first, 30, ('24–30', '0–23')), ('灯光表现', 70, ('56–70', '0–55'))), 1
    ):
        paragraph(body, f'（{i}）{title}（{points}分）')
        paragraph(body, '本维度的观察说明。')
        table([['细分指标', f'通过（{ranges[0]}分）', f'待完善（{ranges[1]}分）'],
               ['分档标准', '表达清楚', '表达欠清楚'],
               ['表达', '光线交代明确', '光线交代不足']])
    stream = io.BytesIO()
    with ZipFile(stream, 'w') as document:
        document.writestr('word/document.xml', ET.tostring(root, encoding='utf-8'))
    return stream.getvalue()


class StructuredRubricTests(unittest.TestCase):
    def test_word_tables_are_bound_to_dimensions_and_ranges(self):
        config = structured_rubrics.read_document('新评分标准.docx', word_fixture(upper='24–30'), 'film')
        self.assertEqual([d['name'] for d in config['dimensions']], ['场面调度', '灯光表现'])
        self.assertEqual([d['max'] for d in config['dimensions']], [30, 70])
        self.assertEqual(config['dimensions'][0]['items'][0]['words'], ['光线交代明确', '光线交代不足'])
        self.assertEqual(config['dimensions'][1]['standards'], ['表达清楚', '表达欠清楚'])
        with self.assertRaisesRegex(ValueError, '场面调度.*分数区间'):
            structured_rubrics.read_document('错分档.docx', word_fixture(), 'film')

    def test_task_standards_and_report_scores_are_independent(self):
        with tempfile.TemporaryDirectory() as temp:
            ws = Workspace(Path(temp))
            with ws.connect() as db:
                db.executescript("""INSERT INTO terms VALUES(1,'学期');
                    INSERT INTO courses VALUES(1,'TEST','影视灯光设计');
                    INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                    INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'测试','甲班');
                    INSERT INTO students(id,number,name) VALUES(1,'01','学生');
                    INSERT INTO enrollments(id,section_id,student_id) VALUES(1,1,1);""")
                db.execute("INSERT INTO tasks VALUES(1,1,'短片','期末作品','综合评分',?,'原试卷要求')",
                           (packed(rubrics.generic_rubric()),))
            film_request = {'task': 1, 'offering': 1, 'scope': 'film'}
            doc = {'name': '成片标准.docx',
                   'content': base64.b64encode(word_fixture(upper='24–30')).decode()}
            preview = application_action(ws, 'task-standard', {**film_request, 'phase': 'preview', 'document': doc})
            self.assertNotIn('film', ws.review(1)['task']['rubric'])
            saved = application_action(ws, 'task-standard', {**film_request, 'phase': 'save', 'revision': 0,
                'config': preview['config'], 'document': {**doc, 'fingerprint': preview['fingerprint']}})
            self.assertTrue(saved['config']['source_id'])
            self.assertEqual(ws.review(1)['filmRubric']['dimensions'][0]['max'], 30)
            self.assertEqual(film_reviews.level(23, 30, saved['config']['levels']), 1)
            self.assertEqual(film_reviews.level(24, 30, saved['config']['levels']), 0)
            report_request = {**film_request, 'scope': 'report', 'phase': 'save'}
            report = {'max': 20, 'levels': [{'name': '达标', 'min': 16}, {'name': '待完善', 'min': 0}],
                      'dimensions': [{'name': '创作说明', 'max': 20, 'items': [
                          {'name': '设计依据', 'words': ['说明依据清楚', '设计依据不足']}]}]}
            application_action(ws, 'task-standard', {**report_request, 'config': report, 'revision': 0})
            record = ws.save_report({'task': 1, 'student': 1, 'parts': [16], 'config_revision': 1})
            self.assertEqual((record['score'], record['appraisal']), (16, '说明依据清楚。'))
            self.assertFalse(ws.review(1)['scores'])
            self.assertEqual(ws.review(1)['reports'], [record])
            with self.assertRaisesRegex(ValueError, '其他窗口'):
                application_action(ws, 'task-standard', {**report_request, 'config': report, 'revision': 0})
            report['dimensions'][0]['items'][0]['words'][0] = '新版依据清楚'
            application_action(ws, 'task-standard', {**report_request, 'config': report, 'revision': 1})
            self.assertEqual(ws.review(1)['reports'][0]['appraisal'], '说明依据清楚。')
            application_action(ws, 'task', {'id': 1, 'offering': 1, 'title': '短片', 'kind': '期末作品',
                'mode': '综合评分', 'rubric': rubrics.generic_rubric(), 'requirements': '修改试卷说明'})
            task = ws.review(1)['task']
            self.assertEqual(task['rubric']['film']['source_name'], '成片标准.docx')
            self.assertEqual(task['rubric']['report']['revision'], 2)
            self.assertEqual(task['requirements'], '修改试卷说明')
