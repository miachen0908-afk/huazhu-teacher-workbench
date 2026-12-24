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

class AuthoritativeGroupRosterTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ws=Workspace(Path(self.temp.name))
        with self.ws.connect() as db:
            db.executescript("""
                INSERT INTO terms VALUES(1,'学期');
                INSERT INTO courses VALUES(1,'C','课程');
                INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'A','甲班'),(2,1,'B','乙班');
                INSERT INTO students VALUES(1,'001','甲一'),(2,'002','甲二'),(3,'003','甲三'),(4,'004','乙一'),(5,NULL,'错误学生');
                INSERT INTO enrollments(id,section_id,student_id,identity_status) VALUES
                    (1,1,1,'confirmed'),(2,1,2,'confirmed'),(3,1,3,'confirmed'),(4,2,4,'confirmed'),(5,1,5,'pending');
                INSERT INTO sources(id,kind,offering_id,section_id,path,label) VALUES
                    (1,'学生名单',1,1,'甲名单','名单'),(2,'学生名单',1,2,'乙名单','名单');
                INSERT INTO imported_rows VALUES(1,1,'{}'),(1,2,'{}'),(1,3,'{}'),(2,4,'{}');
            """)
            db.execute("INSERT INTO tasks VALUES(1,1,'作品','期末作品','综合评分',?,'')",(packed(rubrics.generic_rubric()),))
            first=self.ws.group(db,1,'第一组','legacy-first')
            second=self.ws.group(db,1,'第二组','legacy-second')
            other=self.ws.group(db,1,'第一组','class:2:第一组')
            self.ws.set_member(db,1,first,1,True)
            self.ws.set_member(db,1,second,2,True)
            self.ws.set_member(db,1,second,5,True)
            self.ws.set_member(db,1,other,4,True)
            db.execute("INSERT INTO work_files(id,task_id,group_id,enrollment_id,path,name,kind,match,root) VALUES(1,1,?,2,'原作品.pdf','原作品.pdf','PDF','手动匹配','')",(second,))
        self.first,self.second,self.other=first,second,other

    def data(self,text,section=1):
        return {'task':1,'section':section,'text':text}

    def apply(self,text,section=1):
        request=self.data(text,section)
        preview=folder_groups.pasted_groups(self.ws,request)
        self.assertTrue(preview['canConfirm'])
        folder_groups.pasted_groups(self.ws,{**request,'signature':preview['signature']},True)
        return preview

    def memberships(self,section):
        with self.ws.connect() as db:
            return folder_groups.section_memberships(db,1,section)

    def test_replacement_and_removal_keep_task_history_and_other_class(self):
        self.ws.save_score(1,{'student':2,'score':82,'choices':[],'note':'原评语'})
        result=self.apply('第一组：001 甲一、003 甲三')
        self.assertEqual(result['removed'],2)
        self.assertEqual(self.memberships(1),{1:self.first,3:self.first})
        self.assertEqual(self.memberships(2),{4:self.other})
        self.assertEqual(self.ws.review(1)['scores'][0]['score'],82)
        with self.ws.connect() as db:
            self.assertEqual(tuple(db.execute('SELECT group_id,enrollment_id FROM work_files WHERE id=1').fetchone()),(None,2))
            self.assertEqual(db.execute('SELECT COUNT(*) FROM enrollments').fetchone()[0],5)
        self.apply('第二组：甲二')
        self.assertEqual(self.memberships(1),{2:self.second})
        folder_groups.remove_members(self.ws,{'task':1,'section':1,'operation':'member','group':self.second,'student':2})
        self.assertEqual(self.memberships(1),{})
        self.apply('第一组：甲一、甲二')
        folder_groups.remove_members(self.ws,{'task':1,'section':1,'operation':'section'})
        self.assertEqual(self.memberships(1),{})
        self.assertEqual(self.memberships(2),{4:self.other})
        self.assertEqual(self.ws.review(1)['scores'][0]['score'],82)

    def test_conflicts_and_stale_preview_leave_old_memberships_untouched(self):
        before=self.memberships(1)
        for text in ['第一组：001 甲二','第一组：乙一','第一组：错误学生','第一组：甲一\n第二组：甲一']:
            request=self.data(text)
            preview=folder_groups.pasted_groups(self.ws,request)
            self.assertFalse(preview['canConfirm'])
            with self.assertRaises(ValueError):
                folder_groups.pasted_groups(self.ws,{**request,'signature':preview['signature']},True)
            self.assertEqual(self.memberships(1),before)
        request=self.data('第一组：甲一')
        preview=folder_groups.pasted_groups(self.ws,request)
        self.apply('第二组：甲三')
        with self.assertRaisesRegex(ValueError,'已变化'):
            folder_groups.pasted_groups(self.ws,{**request,'signature':preview['signature']},True)
        self.assertEqual(self.memberships(1),{3:self.second})

    def test_table_preview_preserves_name_and_number_conflict(self):
        import base64
        request={'task':1,'section':1,'name':'分组.csv',
                 'content':base64.b64encode('组别,学号,姓名\n第一组,001,甲二\n'.encode()).decode()}
        preview=folder_groups.pasted_groups(self.ws,request)
        self.assertFalse(preview['canConfirm'])
        self.assertIn('学号与姓名冲突',preview['rows'][0]['issue'])

    def test_same_name_selection_and_clear_group(self):
        with self.ws.connect() as db:
            db.execute("UPDATE students SET name='甲一' WHERE id=3")
        request=self.data('第一组：甲一')
        preview=folder_groups.pasted_groups(self.ws,request)
        self.assertTrue(preview['canConfirm'])
        self.assertTrue(preview['rows'][0]['resolvable'])
        with self.assertRaises(ValueError):
            folder_groups.pasted_groups(self.ws,{**request,'signature':preview['signature']},True)
        folder_groups.pasted_groups(self.ws,{**request,'signature':preview['signature'],'choices':{'0':3}},True)
        self.assertEqual(self.memberships(1),{3:self.first})
        folder_groups.remove_members(self.ws,{'task':1,'section':1,'operation':'group','group':self.first})
        self.assertEqual(self.memberships(1),{})
        self.assertEqual(self.memberships(2),{4:self.other})

    def test_formal_roster_hides_old_group_entries_and_legacy_attendance_students(self):
        with self.ws.connect() as db:
            db.execute("UPDATE enrollments SET identity_status='confirmed' WHERE id=5")
            db.execute("UPDATE students SET number='005' WHERE id=5")
            db.execute("INSERT INTO sources(id,kind,offering_id,section_id,path,label) VALUES(3,'学习通签到',1,1,'旧考勤','旧考勤')")
            db.execute("INSERT INTO imported_rows VALUES(3,5,'{}')")
        review = self.ws.review(1)
        self.assertEqual({person['id'] for person in review['students']}, {1, 2, 3, 4})
        self.assertNotIn(5, {member['enrollment_id'] for group in review['groups'] for member in group['members']})
        with self.ws.connect() as db:
            self.assertEqual(folder_groups.section_memberships(db, 1, 1)[5], self.second)
            db.execute("INSERT INTO roster_removed VALUES(1),(2),(3)")
        self.assertEqual([person['id'] for person in self.ws.review(1)['students']], [4])
