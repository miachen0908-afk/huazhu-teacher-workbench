import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from archive_app import raw_materials as raw
from archive_app.server import application_action, pick_import_file
from archive_app.workspace import Workspace


class RawMaterialsTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.ws=Workspace(self.root/'data')
        with self.ws.connect() as db:
            db.executescript("""INSERT INTO terms VALUES(1,'测试学期');
                INSERT INTO courses VALUES(1,'TEST','测试课程');
                INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'TEST-01','一班'),(2,1,'TEST-02','二班');""")
            for i in (1,2):
                folder=self.ws.default_archive/'测试学期'/'测试课程'/str(i)
                folder.mkdir(parents=True)
                db.execute('INSERT INTO projects(id,section_id,directory) VALUES(?,?,?)',(i,i,str(folder)))
        self.file=self.root/'名单.csv'
        self.file.write_text('学号,姓名\n0001,示例甲\n')

    def stage(self,name='名单.csv'):
        directory=self.ws.directory/'平台下载'/'chaoxing'
        directory.mkdir(parents=True,exist_ok=True)
        path=directory/(next(tempfile._get_candidate_names())+'.csv')
        path.write_bytes(self.file.read_bytes())
        with self.ws.connect() as db:
            db.execute("INSERT OR IGNORE INTO platform_connections(platform,entry_url) VALUES('chaoxing','https://example.test')")
            identifier=db.execute('''INSERT INTO platform_downloads(platform,relative_path,original_name,checksum)
                VALUES('chaoxing',?,?,?) RETURNING id''',(str(path.relative_to(self.ws.directory)),name,raw.digest(path))).fetchone()[0]
        return identifier,path

    def path(self,saved):
        with self.ws.connect() as db: return raw.resolve(db,saved)

    def test_versions_and_class_routing(self):
        first=raw.save(self.ws,self.file,'students',section=1)
        self.assertEqual(first['id'],raw.save(self.ws,self.file,'students',section=1)['id'])
        other=raw.save(self.ws,self.file,'students',section=2)
        self.assertNotEqual(self.path(first),self.path(other))
        original=self.path(first).read_bytes()
        self.file.write_text('学号,姓名\n0002,示例乙\n')
        changed=raw.save(self.ws,self.file,'students',section=1)
        self.assertNotEqual(self.path(changed),self.path(first))
        self.assertEqual(self.path(first).read_bytes(),original)
        self.assertEqual(self.path(first).name,'名单.csv')
        self.assertIn('01 原始资料/学生名单',str(self.path(first)))

    def test_empty_workspace_schedule_and_multi_class_copies(self):
        empty=Workspace(self.root/'empty')
        shared=raw.save(empty,self.file,'schedule',term='新学期')
        with empty.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM courses').fetchone()[0],0)
            self.assertIn('新学期/00 学期共用原始资料/学期课表',str(raw.resolve(db,shared)))
        rows=[{'term':'测试学期','course_code':'TEST','code':f'TEST-0{i}'} for i in (1,2)]
        self.assertEqual(raw.import_copy(self.ws,self.file,'schedule',rows=rows),'')
        with self.ws.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM raw_material_files').fetchone()[0],3)
        raw.import_copy(self.ws,self.file,'schedule',rows=rows)
        with self.ws.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM raw_material_files').fetchone()[0],3)

    def test_copy_archive_moves_class_and_shared_references_retains_originals(self):
        identifier,staged=self.stage()
        raw.archive_download(self.ws,identifier,'students',1,'测试学期')
        first,_=raw.download_path(self.ws,identifier)
        shared=raw.save(self.ws,self.file,'schedule',term='测试学期')
        oldshared=self.path(shared)
        target=self.root/'new';target.mkdir()
        self.ws.set_archive_location(str(target),True)
        current,_=raw.download_path(self.ws,identifier)
        self.assertTrue(current.is_relative_to(target))
        self.assertTrue(self.path(shared).is_relative_to(target))
        self.assertTrue(first.exists() and oldshared.exists() and staged.exists())
        self.assertEqual(current.read_bytes(),first.read_bytes())

    def test_old_downloads_need_provenance_and_support_manual_assignment(self):
        known,_=self.stage()
        unknown,_=self.stage('TEST-01学生名单.csv')
        with self.ws.connect() as db:
            task=db.execute("INSERT INTO sync_tasks(platform,action,status,snapshot) VALUES('chaoxing','export-students','completed',?) RETURNING id",
                (json.dumps({'items':[{'label':'TEST-01','download':known}]}),)).fetchone()[0]
            db.execute('INSERT INTO sync_task_options VALUES(?,?)',(task,json.dumps({'term':'测试学期','sections':[{'id':1,'code':'TEST-01'}]})))
            db.execute('INSERT INTO platform_task_downloads VALUES(?,?)',(task,known))
        result=raw.organize(self.ws)
        self.assertEqual(result,{'archived':1,'pending':1})
        raw.organize(self.ws)
        with self.ws.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM raw_material_files').fetchone()[0],1)
        self.assertEqual(raw.organize(self.ws,unknown,'students',2,'测试学期')['pending'],0)

    def test_write_failure_retains_download_and_can_retry(self):
        identifier,staged=self.stage()
        with patch('archive_app.raw_materials.shutil.copyfileobj',side_effect=OSError('磁盘不可写')):
            result=raw.archive_download(self.ws,identifier,'students',1)
        self.assertEqual(result['status'],'pending')
        self.assertTrue(staged.exists())
        self.assertIn('下载成功、归档未完成',result['message'])
        self.assertEqual(raw.organize(self.ws,identifier)['pending'],0)

    def test_removed_project_not_restored_and_paths_cannot_escape(self):
        with self.ws.connect() as db: db.execute('INSERT INTO archive_removed_projects VALUES(1)')
        with self.assertRaisesRegex(ValueError,'归档项目'):
            raw.save(self.ws,self.file,'students',section=1)
        with self.assertRaises(ValueError): raw.contained(self.ws.directory,'../outside')
        with self.ws.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM archive_removed_projects').fetchone()[0],1)

    def test_keep_existing_locations_and_only_new_term_uses_new_root(self):
        shared=raw.save(self.ws,self.file,'schedule',term='测试学期')
        original=self.path(shared)
        target=self.root/'new';target.mkdir()
        self.ws.set_archive_location(str(target),False)
        self.assertEqual(self.path(shared),original)
        later=raw.save(self.ws,self.file,'schedule',term='另一学期')
        self.assertTrue(self.path(later).is_relative_to(target))
        personal=raw.save(self.ws,self.file,'students',section=1)
        self.assertFalse(self.path(personal).is_relative_to(target))

    def test_external_disk_without_hardlinks_keeps_versions(self):
        with patch('archive_app.raw_materials.os.link',side_effect=OSError('not supported')):
            saved=raw.save(self.ws,self.file,'students',section=1)
        self.assertEqual(self.path(saved).read_bytes(),self.file.read_bytes())
        self.assertEqual(saved['id'],raw.save(self.ws,self.file,'students',section=1)['id'])

    def test_import_download_location_latest_available_and_scoped(self):
        first,first_path = self.stage()
        raw.archive_download(self.ws, first, 'students', 1)
        old,_ = raw.download_path(self.ws, first)
        self.file.write_text('学号,姓名\n0002,示例乙\n')
        second,staged = self.stage()
        raw.archive_download(self.ws, second, 'students', 1)
        latest,_ = raw.download_path(self.ws, second)
        other,_ = self.stage()
        raw.archive_download(self.ws, other, 'students', 2)
        self.assertEqual(raw.import_download_location(self.ws,'students',1),latest)
        self.assertEqual(raw.import_download_location(self.ws,'students',2),raw.download_path(self.ws,other)[0])
        latest.unlink()
        self.assertEqual(raw.import_download_location(self.ws,'students',1),staged)
        staged.unlink()
        self.assertEqual(raw.import_download_location(self.ws,'students',1),old)
        self.assertEqual(raw.import_download_location(self.ws,'assignments',1).name,'chaoxing')
        with self.ws.connect() as db:
            db.execute('INSERT INTO archive_removed_projects VALUES(?)',(1,))
        self.assertEqual(raw.import_download_location(self.ws,'students',1),first_path)

    def test_import_download_location_term_package_and_native_selection(self):
        identifier,_ = self.stage()
        raw.archive_download(self.ws, identifier, 'schedule', term='测试学期')
        target,_ = raw.download_path(self.ws, identifier)
        self.assertEqual(raw.import_download_location(self.ws,'schedule',term='其他学期').name,'academic')
        package,_ = self.stage()
        with self.ws.connect() as db:
            db.execute("INSERT INTO raw_download_context VALUES(?, 'attendance','测试学期',NULL,'course_package','')",(package,))
        self.assertEqual(raw.import_download_location(self.ws,'attendance',1).name,'chaoxing')
        data = {'kind':'schedule','term':'测试学期'}
        for platform in ('darwin','win32'):
            with patch('archive_app.server.sys.platform',platform),patch('archive_app.server.subprocess.run') as run:
                result=application_action(self.ws,'raw-open-import',data)
                self.assertTrue(result['selected'])
                self.assertEqual(run.call_args.args[0][-1],str(target))
        with patch('archive_app.server.sys.platform','darwin'),patch('archive_app.server.subprocess.run',side_effect=[OSError(),None]) as run:
            result=application_action(self.ws,'raw-open-import',data)
            self.assertFalse(result['selected'])
            self.assertEqual(result['file'],target.name)
            self.assertEqual(run.call_args.args[0][-1],str(target.parent))

    def test_native_picker_initial_directory_and_cancel_both_systems(self):
        for platform in ('darwin','win32'):
            with patch('archive_app.server.sys.platform',platform),patch('archive_app.server.subprocess.run',return_value=SimpleNamespace(stdout='')) as run:
                result=pick_import_file(self.ws,{'kind':'attendance','section':2})
                self.assertEqual(result['path'],'')
                self.assertTrue(result['directory'].endswith('2/01 原始资料/考勤记录'))
                if platform=='darwin': self.assertEqual(run.call_args.args[0][-1],result['directory'])
                else: self.assertEqual(run.call_args.kwargs['env']['HZ_PICK_INITIAL'],result['directory'])
        with self.ws.connect() as db: self.assertEqual(db.execute('SELECT count(*) FROM raw_material_files').fetchone()[0],0)

    def test_import_preview_cancels_without_copy_and_commit_uses_same_file(self):
        application_action(self.ws,'roster-import',{'section':1,'path':str(self.file)})
        self.file.write_text('学号,姓名,位置签到(2026/10/26)\n0001,示例甲,已签\n')
        data={'section':1,'path':str(self.file),'phase':'preview'}
        preview=application_action(self.ws,'attendance-import',data)
        with self.ws.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM raw_material_files WHERE kind='attendance'").fetchone()[0],0)
        application_action(self.ws,'attendance-import',{**data,'phase':'commit','signature':preview['signature']})
        with self.ws.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM raw_material_files WHERE kind='attendance'").fetchone()[0],1)
        self.file.write_text('学号,姓名,分数\n0001,示例甲,90\n')
        data={'section':1,'path':str(self.file),'phase':'preview','simple':True,'title':'测试作业'}
        preview=application_action(self.ws,'assignment-scores',data)
        application_action(self.ws,'assignment-scores',{**data,'phase':'commit','signature':preview['signature']})
        with self.ws.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM raw_material_files WHERE kind='assignments'").fetchone()[0],1)

    def test_schedule_preview_and_selected_class_distribution(self):
        self.file.write_text('学年学期,课程,上课班号,合班信息\n测试学期,[TEST]测试课程,TEST-01,一班\n测试学期,[TEST]测试课程,TEST-02,二班\n')
        data={'path':str(self.file),'term':'测试学期'}
        application_action(self.ws,'schedule-preview',data)
        with self.ws.connect() as db: self.assertEqual(db.execute('SELECT count(*) FROM raw_material_files').fetchone()[0],0)
        result=application_action(self.ws,'schedule-import',{**data,'projects':False,'selected':[['测试学期','TEST','TEST-01']]})
        self.assertEqual(result['archiveWarning'],'')
        with self.ws.connect() as db:
            records=db.execute('SELECT * FROM raw_material_files').fetchall()
            self.assertEqual(len(records),2)
            self.assertEqual({r['project_id'] for r in records},{None,1})
            for row in records: self.assertEqual(raw.resolve(db,row).read_bytes(),self.file.read_bytes())
