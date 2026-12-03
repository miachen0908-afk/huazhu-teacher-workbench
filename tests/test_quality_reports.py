import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from archive_app.quality_reports import distribution, export_pdf, quality_analysis, render_document, report_for_section, save_text
from archive_app.workspace import Workspace


class QualityReportTests(unittest.TestCase):
    def test_band_boundaries_and_missing_are_distinct_from_zero(self):
        result = distribution([100, 90, 89.5, 70, 60, 59.99, 0, None])
        self.assertEqual([band['count'] for band in result['bands']], [2, 1, 1, 1, 2])
        self.assertEqual(result['count'], 7)
        self.assertEqual(result['lowest'], 0)
        self.assertEqual(result['average'], 67.07)
        self.assertEqual(result['passRate'], 71.43)
        self.assertIsNone(distribution([None])['passRate'])

    def test_quality_report_uses_gradebook_scope_and_flags_missing(self):
        def row(final=None, process=None, total=None, status='有考试资格'):
            return {'values': {'final': final}, 'process': process, 'total': total, 'attendance': {'status': status}}

        report = quality_analysis({'section': {'course_code': 'TEST', 'course': '影视 <灯光>', 'name': '实验班',
                                              'assessment': '考查', 'term': '示例学期', 'expected': 4},
                                   'plan': {'process': 40, 'final': 60, 'method': '作品考核'},
                                   'rows': [row(90, 80, 86), row(0, 70, 28), row(), row(status='无考试资格')],
                                   'finalTask': {'title': '剧情短片'}})
        self.assertEqual((report['expected'], report['exam']['count'], report['missing']), (3, 2, 1))
        self.assertEqual(report['exam']['average'], 45)
        self.assertEqual(report['overall']['average'], 57)
        self.assertIn('期末平均比平时低 30 分', report['sections'][2])
        self.assertIn('1 人无考试资格', report['footnote'])
        html = render_document(report)
        self.assertIn('影视 &lt;灯光&gt;', html)
        self.assertIn('50.00%', html)
        self.assertIn('任课教师签字', html)

    def test_saved_paragraphs_are_section_specific_and_exported(self):
        import pymupdf

        with TemporaryDirectory() as path:
            ws = Workspace(Path(path))
            with ws.connect() as db:
                db.executescript('''INSERT INTO terms VALUES(1,'示例学期');
                    INSERT INTO courses VALUES(1,'TEST','灯光设计');
                    INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                    INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'01','一班'), (2,1,'02','二班');''')
            first = report_for_section(ws, 1)
            manual = '下次加入分组布光与反光控制练习。\n说明 <自定义>。'
            stored = save_text(ws, 1, {'teaching': manual, 'improvements': ''}, {'teaching': None, 'improvements': None})
            self.assertEqual(stored['report']['sections'][2:], [manual, ''])
            self.assertEqual(stored['report']['sections'][:2], first['report']['sections'][:2])
            self.assertIn('&lt;自定义&gt;', stored['html'])
            self.assertNotIn(manual, report_for_section(ws, 2)['report']['sections'])
            with self.assertRaises(ValueError):
                save_text(ws, 1, {'teaching': '冲突段落'}, {'teaching': None})
            payload, _ = export_pdf(ws, 1)
            with pymupdf.open(stream=payload, filetype='pdf') as document:
                self.assertEqual(len(document), 1)
                self.assertIn('说明 <自定义>。', document[0].get_text())
            reset = save_text(ws, 1, {'teaching': None}, {'teaching': manual})
            self.assertEqual(reset['report']['sections'][2], first['report']['sections'][2])
            long_text = '\n'.join(f'第 {i} 条课堂观察。' for i in range(1, 93))
            save_text(ws, 1, {'teaching': long_text}, {'teaching': None})
            long_payload, _ = export_pdf(ws, 1)
            with pymupdf.open(stream=long_payload, filetype='pdf') as document:
                self.assertGreater(len(document), 1)
                text = ''.join(page.get_text() for page in document)
                self.assertIn('第 1 条课堂观察。', text)
                self.assertIn('第 92 条课堂观察。', text)
                self.assertIn('任课教师签字', text)
