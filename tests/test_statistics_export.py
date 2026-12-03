import copy
import json
import tempfile
import unittest
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from unittest.mock import Mock, patch

from archive_app.automation.adapters.chaoxing_statistics import match_records, same_record
from archive_app.automation.tasks import options_for, validate_file, execute, JobCancelled
from archive_app.workspace import Workspace


def archive_bytes():
    with BytesIO() as stream:
        with ZipFile(stream,'w') as z:z.writestr('考勤记录.csv','学号,姓名,签到\n001,学生,已签到')
        return stream.getvalue()


class StatisticsUnitTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.ws=Workspace(Path(self.temp.name))
        with self.ws.connect() as db:
            db.executescript("""INSERT INTO terms VALUES(1,'学期甲');INSERT INTO courses VALUES(1,'C','课程甲');
                INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'A','一班'),(2,1,'B','二班');""")

    def test_course_options_work_without_classes_and_legacy_scope_is_normalized(self):
        one=options_for(self.ws,'chaoxing','export-attendance',{'offering':1,'course':'平台课程甲','term':'学期甲'})
        legacy=options_for(self.ws,'chaoxing','export-attendance',{'sections':[1,2],'course':'平台课程甲','term':'学期甲'})
        self.assertEqual(one,legacy)
        self.assertEqual(one['scope'],'course')
        self.assertNotIn('sections',one)
        with self.assertRaises(ValueError):options_for(self.ws,'chaoxing','export-attendance',{'offering':1,'course':'平台课程甲','term':'其他学期'})

    def test_zip_integrity_and_corrupt_archives(self):
        file=self.ws.directory/'统计.zip';file.write_bytes(archive_bytes())
        result=validate_file(file,'export-attendance')
        self.assertFalse(result['needs_review'])
        self.assertIn('解压后选择考勤表',result['message'])
        self.assertEqual(list(self.ws.directory.glob('*.csv')),[])
        file.write_bytes(b'broken zip')
        with self.assertRaises(ValueError):validate_file(file,'export-attendance')

    def test_match_excludes_history_and_prefers_saved_id(self):
        now=datetime.now(timezone.utc);time=now.astimezone(__import__('zoneinfo').ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M:%S')
        old={'id':'old','key':'old','name':'旧统计.zip','time':time,'text':'课程甲 '+time}
        fresh={**old,'id':'new','key':'new','name':'新统计.zip'}
        state={'course':'课程甲','baseline':[old],'started_at':now.isoformat()}
        self.assertEqual(match_records([old,fresh],state),[fresh])
        state['record']={**fresh}
        self.assertEqual(match_records([old,fresh],state),[fresh])
        self.assertTrue(same_record({'id':'','time':time,'name':'统计.zip'},{'id':'','time':time,'name':''}))
        self.assertFalse(same_record({'id':'old'},{'id':'new'}))
        from archive_app.automation.adapters.chaoxing_statistics import has_course
        self.assertFalse(has_course({'text':'课程甲乙 统计.zip'},'课程甲'))
        self.assertTrue(has_course({'text':'课程甲_统计.zip'},'课程甲'))

    def test_saved_valid_receipt_returns_without_reexport_and_cancel_is_checked(self):
        file=self.ws.directory/'统计.zip';file.write_bytes(archive_bytes())
        receipt={'path':'统计.zip','id':5}
        options={'course':'课程甲','statistics':{'receipt':receipt}}
        manager=Mock();emit=Mock()
        result=execute(self.ws,manager,'chaoxing','export-attendance',options,'',emit,lambda:False)
        self.assertEqual(result['items'][0]['download'],5)
        manager.connect.assert_not_called()
        with self.assertRaises(JobCancelled):execute(self.ws,manager,'chaoxing','export-attendance',options,'',emit,lambda:True)

    def test_course_execute_runs_once_for_legacy_multiple_sections_and_keeps_receipt(self):
        file=self.ws.directory/'平台下载/chaoxing/课程统计.zip';file.parent.mkdir(parents=True);file.write_bytes(archive_bytes())
        with self.ws.connect() as db:
            db.execute("INSERT INTO platform_connections(platform,entry_url) VALUES('chaoxing','https://example.test')")
            db.execute("INSERT INTO platform_downloads(id,platform,relative_path,original_name,checksum) VALUES(7,'chaoxing',?,?,?)",
                       (str(file.relative_to(self.ws.directory)),file.name,'test-checksum'))
        manager=Mock();context=Mock();page=Mock()
        context.pages=[page];page.is_closed.return_value=False
        manager.contexts={'chaoxing':context}
        manager.download.return_value={'id':7,'path':str(file.relative_to(self.ws.directory)),'name':file.name}
        options={'course':'课程甲','term':'学期甲','sections':[{'id':1},{'id':2}]}
        stored=[]
        def export(page,course,state,persist,checkpoint):
            checkpoint();state.update(stage='waiting',record={'id':'job42'})
            persist('正在等待',state)
            return Mock()
        with patch('archive_app.automation.tasks.describe_page',return_value={'loginRequired':False,'verificationPresent':False}), \
             patch('archive_app.automation.tasks.course_workspace'), \
             patch('archive_app.automation.tasks.export_statistics',side_effect=export) as exported:
            result=execute(self.ws,manager,'chaoxing','export-attendance',options,'',Mock(),lambda:False,lambda o:stored.append(copy.deepcopy(o)))
        self.assertEqual(exported.call_count,1)
        self.assertEqual(len(result['items']),1)
        self.assertEqual(result['items'][0]['status'],'completed')
        self.assertEqual(stored[-1]['statistics']['receipt']['id'],7)
        self.assertEqual(file.read_bytes(),archive_bytes())
        from archive_app.raw_materials import organize
        self.assertEqual(organize(self.ws),{'archived':0,'pending':0})
        with self.ws.connect() as db:
            self.assertEqual(db.execute('SELECT status FROM raw_download_context WHERE download_id=7').fetchone()[0],'course_package')

    def test_waiting_task_persists_phase_and_resume_options(self):
        from archive_app.automation.service import SyncService
        from archive_app.automation.adapters.chaoxing_statistics import StatisticsAwaiting
        service=SyncService(self.ws)
        service.thread=Mock();service.thread.is_alive.return_value=True
        task=service.submit({'platform':'chaoxing','action':'export-attendance','offering':1,'course':'课程甲','term':'学期甲'})['task']
        class Stop(BaseException):pass
        manager=Mock();manager.pump.side_effect=Stop()
        def run(ws,manager,platform,action,options,url,emit,cancelled,save):
            options['statistics']={'stage':'waiting','record':{'id':'job42'}}
            save(options);emit('正在等待',35,{'statistics':options['statistics']})
            raise StatisticsAwaiting('等待生成，点击继续')
        with patch('archive_app.automation.service.BrowserManager',return_value=manager), \
             patch('archive_app.automation.service.execute',side_effect=run):
            with self.assertRaises(Stop):service.run()
        with self.ws.connect() as db:
            self.assertEqual(db.execute('SELECT status FROM sync_tasks WHERE id=?',(task,)).fetchone()[0],'awaiting_user')
        service.submit({'platform':'chaoxing','action':'export-attendance','task':task})
        command=service.commands.get_nowait()
        self.assertEqual(command[3]['statistics']['record']['id'],'job42')


if __name__=='__main__':unittest.main()
