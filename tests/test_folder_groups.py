import tempfile
import unittest
from pathlib import Path
from archive_app.workspace import Workspace,packed
from archive_app import folder_groups,review_import,rubrics

class FolderGroupsTests(unittest.TestCase):
 def test_empty_roster_generates_members_and_personal_score_without_fake_number(self):
  with tempfile.TemporaryDirectory() as temp:
   base=Path(temp);w=Workspace(base/'data')
   with w.connect() as db:
    db.executescript("INSERT INTO terms VALUES(1,'学期');INSERT INTO courses VALUES(1,'QA','课程');INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'A','教学班');")
    db.execute('INSERT INTO tasks VALUES(1,1,?,?,?, ?,?)',('作品','期末作品','综合评分',packed(rubrics.generic_rubric()),''))
   folder=base/'作品/第一组';folder.mkdir(parents=True)
   (folder/'张三个人创作报告.pdf').write_bytes(b'pdf')
   (folder/'202434020210李四.pdf').write_bytes(b'pdf2')
   (folder/'成片.mp4').write_bytes(b'video')
   p=folder_groups.preview(w,{'task':1,'section':1,'paths':[str(base/'作品')]})
   self.assertEqual(len(p['groups']),1);self.assertEqual(len(p['groups'][0]['members']),2)
   self.assertEqual(w.review(1)['students'],[])
   result=folder_groups.confirm(w,{'task':1,'groups':p['groups']})
   review_import.work_selection(w,{'task':1,'rows':result['files'],'partial':True},True)
   students=w.review(1)['students'];self.assertEqual(len(students),2)
   unnamed=next(s for s in students if s['name']=='张三');self.assertIsNone(unnamed['number'])
   self.assertEqual(unnamed['identity_status'],'pending')
   w.save_score(1,{'student':unnamed['id'],'score':80,'parts':[],'overall_choices':['本任务评定为良好'],'choices':[],'note':''})
   self.assertEqual(len(w.review(1)['scores']),1)
   folder_groups.confirm(w,{'task':1,'groups':p['groups']})
   self.assertEqual(len(w.review(1)['students']),2)
