import base64
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from archive_app import review_import
from archive_app.server import application_action
from archive_app.workspace import Workspace


class WorkSelectionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name).resolve();self.ws=Workspace(self.base/'data')
        with self.ws.connect() as db:
            db.executescript("""INSERT INTO terms VALUES(1,'学期');INSERT INTO courses VALUES(1,'QA','影视照明');
                INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'A','教学班');
                INSERT INTO students VALUES(1,'230001','张三'),(2,'230002','李四');
                INSERT INTO enrollments(id,section_id,student_id) VALUES(1,1,1),(2,1,2);
                INSERT INTO tasks VALUES(1,1,'期末作品','期末作品','综合评分','{}','');
                INSERT INTO work_groups(id,task_id,label,identity) VALUES(1,1,'第一组','manual:1');""")

    def file(self,name):
        p=self.base/'作品'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'original');return p

    def action(self,action,**data):return application_action(self.ws,action,{'task':1,**data})

    def test_folder_number_and_name_with_class_and_assignment(self):
        students = [{'id': 1, 'name': '张三', 'number': '230001'},
                    {'id': 2, 'name': '李四', 'number': '230002'}]
        match = review_import.folder_candidate
        self.assertEqual(match('数字媒体2406班_张三_230001_期末作业', students), (1, ''))
        for label in ('230001 李四', '2300019 张三', '张三 230002', '230001 230002'):
            student, issue = match(label, students)
            self.assertIsNone(student)
            self.assertTrue(issue)

    def test_personal_folder_matching_and_rescan(self):
        with self.ws.connect() as db:
            db.execute("INSERT INTO group_members VALUES(1,1,0)")
        movie = self.file('第一组/张三/素材/李四.mp4')
        report = self.file('第一组/张三/报告.pdf')
        shared = self.file('第一组/成片.mp4')
        other = self.file('230002 李四/作品.pdf')
        data = dict(section=1,paths=[str(self.base/'作品'),str(movie.parent.parent)])
        preview = self.action('personal-folders-preview',**data)
        self.assertEqual(preview['shared'],1)
        selected = {f['path']:f['student'] for f in preview['folders']}
        self.assertEqual(set(selected.values()),{1,2})
        def save(result):
            return self.action('personal-folders-confirm',**data,selected=selected,signature=result['signature'])
        self.assertEqual(save(preview)['files'],4)
        files = {f['path']:f['enrollment_id'] for f in self.ws.review(1)['files']}
        self.assertEqual(files,{str(movie):1,str(report):1,str(shared):None,str(other):2})
        again = self.action('personal-folders-preview',**data)
        self.assertEqual(save(again)['files'],0)
        self.file('第一组/张三/补交.docx')
        with self.assertRaisesRegex(ValueError,'变化'):
            save(again)
        self.assertEqual(save(self.action('personal-folders-preview',**data))['files'],1)
        with self.ws.connect() as db:
            db.execute('UPDATE work_files SET manual=1,enrollment_id=2 WHERE path=?',(str(report),))
        preview = self.action('personal-folders-preview',**data)
        conflict = next(f for f in preview['folders'] if f['student']==1)
        self.assertEqual(conflict['issue'],'手动关联冲突')
        self.assertIn('李四',conflict['conflicts'][0])
        self.action('personal-folders-confirm',**data,signature=preview['signature'],selected={})
        self.assertEqual(next(f for f in self.ws.review(1)['files'] if f['path']==str(report))['enrollment_id'],2)
        self.assertEqual(save(preview)['files'],1)

    def test_personal_folder_keeps_every_regular_file_format(self):
        names = ['照片.JPG','报告.pdf','场景.c4d','说明.docx','文档.doc','素材/无扩展名','素材/工程.abc']
        files = [self.file('230001/'+name) for name in names]
        self.file('230001/.DS_Store')
        self.file('230001/~$说明.docx')
        self.file('公共/未识别.c4d')
        data = dict(section=1,paths=[str(self.base/'作品')])
        preview = self.action('personal-folders-preview',**data)
        folder = preview['folders'][0]
        self.assertEqual(folder['files'],len(files))
        self.action('personal-folders-confirm',**data,signature=preview['signature'],selected={folder['path']:1})
        records = self.ws.review(1)['files']
        self.assertEqual({r['path'] for r in records},{str(p) for p in files})
        self.assertTrue(all(r['enrollment_id']==1 for r in records))
        self.assertEqual(next(r['kind'] for r in records if r['name']=='场景.c4d'),'其他')

    def test_personal_folder_ambiguity_and_class_scope(self):
        with self.ws.connect() as db:
            db.executescript("""INSERT INTO sections(id,offering_id,code,name) VALUES(2,1,'B','二班');
                INSERT INTO students VALUES(3,'230003','张三'),(4,'230004','王五');
                INSERT INTO enrollments(id,section_id,student_id) VALUES(3,1,3),(4,2,4);""")
        paths = [str(self.file(name+'/报告.pdf').parent) for name in ('张三','230001李四','230003','王五')]
        data = dict(section=1,paths=paths)
        preview = self.action('personal-folders-preview',**data)
        self.assertEqual({Path(f['path']).name:f['student'] for f in preview['folders']},
                         {'张三':None,'230001李四':None,'230003':3,'王五':None})
        with self.assertRaisesRegex(ValueError,'当前班级'):
            self.action('personal-folders-confirm',**data,signature=preview['signature'],selected={paths[0]:4})
        self.assertFalse(self.ws.review(1)['files'])

    def test_recursive_preview_deduplicates_roots_and_same_names_without_mutation(self):
        a=self.file('第一组/视频/成片.MP4');b=self.file('第一组/230001/报告.pdf')
        c=self.file('第二组/230002/报告.pdf');self.file('附件/材料.zip')
        self.file('.隐藏/不读取.pdf');self.file('第一组/~$报告.docx');self.file('第一组/不支持.exe')
        self.file('第一组/.记录.txt')
        (a.parent/'链接.mp4').symlink_to(a);(a.parent/'循环').symlink_to(self.base/'作品',target_is_directory=True)
        result=self.action('work-selection-preview',paths=[str(self.base/'作品'),str(a.parent),str(a)])
        self.assertEqual(len(result['rows']),4)
        self.assertEqual({r['path'] for r in result['rows']},{str(p) for p in (a,b,c,self.base/'作品/附件/材料.zip')})
        self.assertEqual(len({r['relative'] for r in result['rows'] if r['name']=='报告.pdf'}),2)
        by_path={r['path']:r for r in result['rows']};self.assertEqual(by_path[str(b)]['student'],1)
        self.assertEqual(by_path[str(a)]['group'],1)
        issues={w['kind']:w['count'] for w in result['warnings']}
        self.assertEqual(issues['已跳过符号链接'],2);self.assertEqual(issues['不支持的文件格式'],1)
        self.assertNotIn('目录内未发现文件',issues)
        self.assertEqual(self.ws.review(1)['files'],[])
        self.assertEqual(b.read_bytes(),b'original')
        reverse=self.action('work-selection-preview',paths=[str(a.parent.parent),str(self.base/'作品')])
        self.assertEqual(len(reverse['rows']),4)
        self.assertFalse(any(w['kind']=='目录内未发现文件' for w in reverse['warnings']))

    def test_more_than_200_files_all_preview_and_only_chosen_files_saved_in_batches(self):
        for i in range(235):self.file(f'子目录/{i:03}.txt')
        rows=self.action('work-selection-preview',paths=[str(self.base/'作品')])['rows']
        self.assertEqual(len(rows),235)
        chosen=[row for i,row in enumerate(rows) if i not in (99,201)]
        for offset in range(0,len(chosen),200):
            result=self.action('work-selection-confirm',rows=chosen[offset:offset+200],partial=True)
            self.assertFalse(result['failed']);self.assertEqual(result['files'],len(chosen[offset:offset+200]))
        self.assertEqual(len(self.ws.review(1)['files']),233)
        self.assertNotIn(rows[99]['path'],{r['path'] for r in self.ws.review(1)['files']})

    def test_partial_save_keeps_successes_and_reports_missing_file_and_changed_association(self):
        a=self.file('230001.pdf');b=self.file('230002.pdf');c=self.file('附件.txt')
        rows=self.action('work-selection-preview',paths=list(map(str,(a,b,c))))['rows']
        self.action('work-selection-confirm',rows=[rows[1]])
        fresh=self.action('work-selection-preview',paths=[str(b)])['rows'][0]
        self.action('file-match',file=fresh['baseline'][0],group=None,student=1)
        a.unlink();result=self.action('work-selection-confirm',rows=rows,partial=True)
        self.assertEqual(result['saved'],[str(c)]);self.assertEqual(len(result['failed']),2)
        self.assertIn('关联已变化',next(r['error'] for r in result['failed'] if r['path']==str(b)))
        self.assertEqual(next(f['enrollment_id'] for f in self.ws.review(1)['files'] if f['path']==str(b)),1)
        retry=self.action('work-selection-preview',paths=[str(b)])['rows']
        self.assertEqual(retry[0]['student'],1)
        self.assertEqual(self.action('work-selection-confirm',rows=retry,partial=True)['saved'],[str(b)])

    def test_empty_missing_unsupported_and_unreadable_paths_have_visible_warnings(self):
        empty=self.base/'空目录';empty.mkdir();bad=self.file('无权限.pdf');good=self.file('可读.pdf')
        real=Path.open
        def open_file(path,*args,**kwargs):
            if path==bad:raise PermissionError('无读取权限')
            return real(path,*args,**kwargs)
        with patch.object(Path,'open',open_file):
            r=self.action('work-selection-preview',paths=[str(empty),str(bad),str(good),str(self.base/'不存在.pdf')])
        self.assertEqual([row['path'] for row in r['rows']],[str(good)])
        self.assertEqual(sum(w['count'] for w in r['warnings']),3)
        real_walk=os.walk
        def walk(path,**kwargs):
            kwargs['onerror'](PermissionError(13,'无目录权限',str(path/'被拒绝子目录')))
            yield from real_walk(path,**kwargs)
        with patch('archive_app.review_import.os.walk',side_effect=walk):
            r=self.action('work-selection-preview',paths=[str(self.base/'作品')])
        self.assertTrue(any(w['kind']=='目录不可读取' for w in r['warnings']))

    def test_append_preview_preserves_existing_manual_association(self):
        a=self.file('230001.pdf');b=self.file('新目录/230002.pdf')
        row=self.action('work-selection-preview',paths=[str(a)])['rows'][0]
        row.update(student=2,edited=True);self.action('work-selection-confirm',rows=[row])
        rows=self.action('work-selection-preview',paths=[str(self.base/'作品')])['rows']
        self.assertEqual(next(r for r in rows if r['path']==str(a))['student'],2)
        self.assertEqual(len(rows),2);self.assertEqual(len(self.ws.review(1)['files']),1)

    def test_blank_path_does_not_scan_working_directory(self):
        with self.assertRaisesRegex(ValueError,'请选择'):
            self.action('work-selection-preview',paths=[''])

    def test_native_folder_picker_and_cancellation(self):
        with patch('archive_app.server.sys.platform','darwin'),patch('archive_app.server.subprocess.run') as run:
            run.return_value.stdout='/tmp/班级甲\n/tmp/班级乙\n'
            self.assertEqual(self.action('pick-work-folders')['paths'],['/tmp/班级甲','/tmp/班级乙'])
            self.assertIn('choose folder',run.call_args.args[0][2]);self.assertIn('multiple selections allowed',run.call_args.args[0][2])
            run.side_effect=subprocess.CalledProcessError(1,[],stderr='User canceled (-128)')
            self.assertEqual(self.action('pick-work-folders')['paths'],[])
        with patch('archive_app.server.sys.platform','win32'),patch('archive_app.server.subprocess.run') as run:
            run.return_value.stdout='["C:/作品"]'
            self.assertEqual(self.action('pick-work-folders')['paths'],['C:/作品'])
            script=base64.b64decode(run.call_args.args[0][-1]).decode('utf-16-le')
            self.assertIn('FolderBrowserDialog',script)


if __name__=='__main__':unittest.main()
