import tempfile
import unittest
from pathlib import Path

from archive_app.film_reviews import level,rubric,save
from archive_app.workspace import Workspace,packed
from archive_app.rubrics import generic_rubric


class FilmReviewTests(unittest.TestCase):
    def test_preset_pool_and_boundaries(self):
        config=rubric()
        self.assertEqual([d['max'] for d in config['dimensions']],[35,25,25,15])
        items=[item for d in config['dimensions'] for item in d['items']]
        self.assertEqual(len(items),30)
        self.assertEqual(sum(len(item['words']) for item in items),150)
        for maximum,borders in [(35,[21,25,28,32]),(25,[15,18,20,23]),(15,[9,11,12,14])]:
            for i,border in enumerate(borders):
                self.assertEqual(level(border,maximum,config['levels']),3-i)
                self.assertEqual(level(border-1,maximum,config['levels']),4-i)

    def test_draft_confirmation_lock_and_history(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'clip.mp4';path.write_bytes(b'fixture')
            ws=Workspace(Path(temp)/'data')
            with ws.connect() as db:
                db.executescript("INSERT INTO terms VALUES(1,'学期');INSERT INTO courses VALUES(1,'QA','影视灯光设计');INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);")
                db.execute("INSERT INTO tasks VALUES(1,1,'短片','期末作品','综合评分',?,'')",(packed(generic_rubric()),))
                group=ws.group(db,1,'第一组','first')
                db.execute("INSERT INTO work_files(id,task_id,group_id,path,name,kind,match,root) VALUES(1,1,?,?,'clip.mp4','视频','小组共享','')",(group,str(path)))
            request={'task':1,'group':group,'video':1,'scores':[0,None,23,14],'labels':{'0-0':{'locked':1}}}
            draft=save(ws,request)
            self.assertIsNone(draft['official'])
            self.assertIsNone(Workspace(ws.directory).review(1)['films'][0]['draft']['scores'][1])
            request.update(revision=1,confirm=True)
            with self.assertRaises(ValueError):save(ws,request)
            request.update(scores=[30,21,23,14],manual='教师改写')
            result=save(ws,request)
            self.assertEqual(result['official']['total'],88)
            self.assertEqual(result['official']['final'],'教师改写')
            request.update(revision=2,confirm=False,scores=[35,21,23,14])
            revised=save(ws,request)
            self.assertEqual(revised['draft']['labels']['0-0']['grade'],1)
            self.assertEqual(revised['official']['total'],88)
            self.assertEqual(ws.review(1)['scores'],[])
            with self.assertRaisesRegex(ValueError,'其他窗口'):save(ws,request)
            with ws.connect() as db:
                db.executescript("""INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'QA','甲班');
                    INSERT INTO students VALUES(1,'001','学生');
                    INSERT INTO enrollments(id,section_id,student_id) VALUES(1,1,1);""")
                ws.set_member(db,1,group,1,True)
            request={'student':1,'film_group':group,'film_revision':3,'film_adjustment':-10,'version':0}
            score=ws.save_score(1,request)
            self.assertEqual((score['score'],score['appraisal']),(83,'未交报告'))
            score=ws.save_score(1,{**request,'film_adjustment':10,'version':score['revision']})
            self.assertEqual(score['score'],100)
            self.assertEqual(ws.review(1)['films'][0]['official']['total'],88)

            # Confirming a changed group score recalculates the saved personal adjustment.
            draft=save(ws,{'task':1,'group':group,'video':1,'revision':3,'confirm':False,
                           'scores':[30,20,20,10],'manual':'修改分数','labels':{}})
            from archive_app.grades import gradebook
            self.assertEqual(draft['effective']['total'],80)
            self.assertEqual(gradebook(ws,1)[0]['rows'][0]['values']['final'],90)
            changed=save(ws,{'task':1,'group':group,'video':1,'revision':4,'confirm':True,
                             'scores':[25,20,20,10],'manual':'重新评阅','labels':{}})
            self.assertEqual(changed['official']['total'],75)
            self.assertEqual(changed['updated_scores'][0]['score'],85)
            self.assertEqual(changed['updated_scores'][0]['rubric']['film_adjustment']['points'],10)
            self.assertEqual(gradebook(ws,1)[0]['rows'][0]['values']['final'],85)
            # Simulate a score left behind by the previous program.
            with ws.connect() as db:
                db.execute('UPDATE scores SET score=98 WHERE task_id=1 AND enrollment_id=1')
            reopened=Workspace(ws.directory)
            self.assertEqual(gradebook(reopened,1)[0]['rows'][0]['values']['final'],85)
            # The adjustment follows the student when the teacher changes group membership.
            second_path=path.with_name('clip2.mp4');second_path.write_bytes(b'fixture')
            with reopened.connect() as db:
                other = reopened.group(db,1,'第二组','second')
                db.execute("INSERT INTO work_files(id,task_id,group_id,path,name,kind,match,root) VALUES(2,1,?,?,'clip2.mp4','视频','小组共享','')",(other,str(second_path)))
            save(reopened,{'task':1,'group':other,'video':2,'revision':0,'confirm':True,
                           'scores':[20,15,15,10],'manual':'第二组评阅','labels':{}})
            from archive_app import folder_groups
            with reopened.connect() as db:
                db.execute("INSERT INTO sources(id,kind,offering_id,section_id,path,label) VALUES(1,'学生名单',1,1,'正式名单','名单')")
                db.execute("INSERT INTO imported_rows VALUES(1,1,'{}')")
                folder_groups.scope_group(db,other,1)
            request={'task':1,'section':1,'text':'第二组：学生'}
            preview=folder_groups.pasted_groups(reopened,request)
            folder_groups.pasted_groups(reopened,{**request,'signature':preview['signature']},True)
            self.assertEqual(gradebook(reopened,1)[0]['rows'][0]['entry'][5],70)
            self.assertEqual(reopened.review(1)['scores'][0]['rubric']['film_adjustment']['group'],other)
            folder_groups.remove_members(reopened,{'task':1,'section':1,'operation':'section'})
            self.assertIsNone(gradebook(reopened,1)[0]['rows'][0]['entry'][5])
            with reopened.connect() as db:
                reopened.set_member(db,1,group,1,True)
            self.assertEqual(gradebook(reopened,1)[0]['rows'][0]['entry'][5],85)
