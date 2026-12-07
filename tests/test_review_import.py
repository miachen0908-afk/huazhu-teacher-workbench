import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from archive_app.server import application_action
from archive_app.workspace import Workspace


class ReviewImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.ws = Workspace(self.directory / 'data')
        with self.ws.connect() as db:
            db.executescript("""
                INSERT INTO terms VALUES(1,'学期');
                INSERT INTO courses VALUES(1,'01','灯光');
                INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                INSERT INTO sections(id,offering_id,code,name)
                    VALUES(1,1,'01-A','甲班'),(2,1,'01-B','乙班');
                INSERT INTO students VALUES(1,'01234561','刘同学'),(2,'01234562','李同学'),(3,'01234563','张同学'),
                    (4,'01234564','重名'),(5,'01234565','重名');
                INSERT INTO enrollments(id,section_id,student_id)
                    VALUES(1,1,1),(2,2,2),(3,2,3),(4,1,4),(5,2,5);
                INSERT INTO tasks VALUES(1,1,'短片','期末作品','综合评分','{}','');
            """)

    def action(self, name, **data):
        return application_action(self.ws, name, dict(task=1, **data))

    def group(self, label):
        return self.action('group', label=label)['id']

    def file(self, name):
        path = self.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
        return str(path)

    def test_select_before_any_scan_and_keep_manual_link_on_reselect(self):
        group = self.group('第一组 短片')
        self.action('member', group=group, student=1)
        video = self.file('第1组/展示.mp4')
        pdf = self.file('01234562-个人报告.pdf')
        word = self.file('其他需要核对的作品.docx')
        draft = self.action('work-selection-preview', paths=[video, pdf, word, pdf])['rows']
        self.assertEqual([(row['group'], row['student']) for row in draft], [(group, None), (None, 2), (None, None)])
        self.assertEqual(self.ws.review(1)['files'], [])  # A cancelled preview leaves the task empty.
        draft[1].update(student=3, edited=True)
        self.action('work-selection-confirm', rows=draft)
        again = self.action('work-selection-preview', paths=[pdf])['rows']
        self.assertEqual(again[0]['student'], 3)
        self.action('work-selection-confirm', rows=again)
        self.action('file-match', file=again[0]['baseline'][0], group=group, student=3)
        data = self.ws.review(1)
        self.assertEqual(len(data['files']), 3)
        self.assertEqual([m['enrollment_id'] for m in data['groups'][0]['members']], [1])
        self.assertTrue(all(row['available'] for row in data['files']))
        self.assertEqual(Path(pdf).read_bytes(), '01234562-个人报告.pdf'.encode())

    def test_video_uses_folder_group_even_when_filename_contains_student_name(self):
        first=self.group('第一组')
        self.group('第二组')
        path=self.file('第一组/第二组 刘同学.mp4')
        row=self.action('work-selection-preview',paths=[path])['rows'][0]
        self.assertEqual((row['group'],row['student'],row['status']),(first,None,'小组共享'))

    def test_same_group_number_and_student_names_are_scoped_to_selected_class(self):
        with self.ws.connect() as db:
            db.execute("UPDATE students SET name='同名学生' WHERE id IN (1,2)")
            first=self.ws.group(db,1,'第一组','class:1:第一组')
            second=self.ws.group(db,1,'第一组','class:2:第一组')
        for section,group,other in ((1,first,second),(2,second,first)):
            video=self.file(f'班{section}/第一组/成片.mp4')
            report=self.file(f'班{section}/第一组/同名学生.pdf')
            rows=self.action('work-selection-preview',paths=[video,report],section=section)['rows']
            self.assertEqual(rows[0]['group'],group)
            self.assertEqual(rows[1]['student'],section)
            wrong=dict(rows[0],group=other,edited=True)
            with self.assertRaisesRegex(ValueError,'教学班'):
                self.action('work-selection-confirm',rows=[wrong],section=section)
            with self.assertRaisesRegex(ValueError,'班级已变化'):
                self.action('work-selection-confirm',rows=rows,section=3-section)
            self.action('work-selection-confirm',rows=rows,section=section)
        self.assertEqual(len(self.ws.review(1)['files']),4)

    def test_duplicate_group_and_concurrent_manual_match(self):
        self.group('第一组 甲')
        other = self.group('第1组 乙')
        path = self.file('第一组/作品.pdf')
        draft = self.action('work-selection-preview', paths=[path])['rows']
        self.assertEqual(draft[0]['status'], '多个小组候选，待确认')
        self.action('work-selection-confirm', rows=draft)
        draft = self.action('work-selection-preview', paths=[path])['rows']
        self.action('file-match', file=draft[0]['baseline'][0], group=other, student=None)
        with self.assertRaisesRegex(ValueError, '重新预览'):
            self.action('work-selection-confirm', rows=draft)

    def test_image_preview_wraps_and_crosses_sections_with_explicit_move(self):
        prior = self.group('第三组')
        self.action('member', student=3, group=prior)
        text = '分组名单\n第 一 组：刘 同 学\n 01234562 李同学\n第2组：张同学、重名、误识别'
        draft = self.action('group-image-preview', text=text)['rows']
        self.assertEqual([(r['label'], r['student']) for r in draft],
                         [('第一组', 1), ('第一组', 2), ('第2组', 3), ('第2组', None), ('第2组', None)])
        self.assertIn('待确认调组', draft[2]['status'])
        self.assertIn('重名', draft[3]['status'])
        self.assertIn('未匹配', draft[4]['status'])
        self.assertEqual(len(self.ws.review(1)['groups']), 1)
        draft[3]['student'] = 5
        draft[4]['skip'] = True
        with self.assertRaisesRegex(ValueError, '重新核对'):
            self.action('group-image-confirm', rows=draft)
        draft[2]['allowMove'] = True
        checked = self.action('group-image-preview', rows=draft)['rows']
        self.assertEqual(self.action('group-image-confirm', rows=checked), {'matched': 4, 'skipped': 1})
        self.assertEqual({g['label']: {m['enrollment_id'] for m in g['members']}
                          for g in self.ws.review(1)['groups']},
                         {'第一组': {1, 2}, '第2组': {3, 5}, '第三组': set()})

    def test_image_rejects_repeated_assignment_and_stale_group(self):
        draft = self.action('group-image-preview', text='第一组：刘同学\n第二组：01234561')['rows']
        self.assertTrue(all('重复分配' in row['status'] for row in draft))
        draft[1]['skip'] = True
        checked = self.action('group-image-preview', rows=draft)['rows']
        other = self.group('第三组')
        self.action('member', student=1, group=other)
        with self.assertRaisesRegex(ValueError, '重新核对'):
            self.action('group-image-confirm', rows=checked)

    def test_system_pickers_decode_paths_and_handle_cancellation(self):
        with patch('archive_app.server.sys.platform', 'darwin'), patch('archive_app.server.subprocess.run') as run:
            run.return_value.stdout = '/tmp/片.mp4\n/tmp/报告.pdf\n'
            self.assertEqual(self.action('pick-work-files')['paths'], ['/tmp/片.mp4', '/tmp/报告.pdf'])
            self.assertIn('multiple selections allowed', run.call_args.args[0][2])
        with patch('archive_app.server.sys.platform', 'win32'), patch('archive_app.server.subprocess.run') as run:
            run.return_value.stdout = '["C:/作品/片.mp4","C:/作品/报告.pdf"]'
            self.assertEqual(self.action('pick-work-files')['paths'], ['C:/作品/片.mp4', 'C:/作品/报告.pdf'])
            self.assertIn('-STA', run.call_args.args[0])
            run.return_value.stdout = ''
            self.assertEqual(self.action('pick-work-files')['paths'], [])
