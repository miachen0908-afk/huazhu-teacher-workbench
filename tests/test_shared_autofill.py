import base64
import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
from xml.etree import ElementTree as E

from archive_app import material_documents as md, material_fill as fill, material_batch as batch, shared_materials as shared
from archive_app.server import application_action
from archive_app.workspace import Workspace, packed


class SharedAutofillTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ws=Workspace(Path(self.temp.name))
        with self.ws.connect() as db:
            db.executescript("""
                INSERT INTO terms VALUES(1,'2025-2026学年第二学期'),(2,'2026-2027学年第一学期');
                INSERT INTO courses VALUES(1,'QA-01','世界电影史及长课程名验证');
                INSERT INTO offerings(id,term_id,course_id,department,teacher) VALUES(1,1,1,'大湾区影视学院','教师甲'),(2,2,1,'大湾区影视学院','教师乙');
                INSERT INTO sections(id,offering_id,code,name,expected) VALUES(1,1,'A','教学班甲、联合教学班',3),(2,1,'B','教学班乙',35),(3,2,'C','下一学期教学班',36);
                INSERT INTO students VALUES(1,'001','学生甲'),(2,'002','学生乙');
                INSERT INTO enrollments(id,section_id,student_id) VALUES(1,1,1),(2,1,2);
                INSERT INTO sources(id,kind,path,label) VALUES(1,'名单','fixture.csv','验证名册');
            """)
            for e in (1,2):
                db.execute('INSERT INTO imported_rows VALUES(?,?,?)',(1,e,packed({'columns':[{'label':'学院','value':'学生所属学院'}]})))
            self.a=self.ws.create_project(db,1)['id']
            self.b=self.ws.create_project(db,2)['id']

    @staticmethod
    def cell_text(payload,r,c):
        with ZipFile(BytesIO(payload)) as z:
            tree=E.fromstring(z.read('word/document.xml'))
        cell=tree.find('.//'+fill.W+'tbl').findall(fill.W+'tr')[r].findall(fill.W+'tc')[c]
        return ''.join(t.text or '' for t in cell.iter(fill.W+'t'))

    def test_exam_fill_roster_faculty_and_untouched_signature_fields(self):
        a=md.current_file(self.ws,self.a,'08').read_bytes()
        b=md.current_file(self.ws,self.b,'08').read_bytes()
        self.assertEqual(self.cell_text(a,0,1),'学生所属学院')
        self.assertEqual(self.cell_text(a,0,3),'教学班甲、联合教学班')
        self.assertEqual(self.cell_text(a,2,1),'2')
        self.assertEqual(self.cell_text(b,2,1),'35')
        self.assertEqual(self.cell_text(b,0,1),'')
        for r,c in ((1,3),(2,3),(2,5)):
            self.assertEqual(self.cell_text(a,r,c),'')
        self.assertEqual(self.cell_text(a,23,0),'监考老师签名：')
        self.assertEqual(md.current_file(self.ws,self.a,'07').read_bytes(),(md.TEMPLATES/'07.docx').read_bytes())
        self.assertTrue(any('名册 2 人' in w for w in md.read_form(self.ws,self.a,'08')['warnings']))

    def test_shared_upload_status_missing_and_course_semester_isolation(self):
        for n in ('02','03'):
            self.assertEqual(md.current_file(self.ws,self.a,n),md.current_file(self.ws,self.b,n))
        record=md.read_form(self.ws,self.a,'02')
        payload=md.current_file(self.ws,self.a,'02').read_bytes()
        md.save_file(self.ws,self.a,'02',record['fingerprint'],complete=True)
        self.assertEqual(md.read_form(self.ws,self.b,'02')['status'],'已完成')
        result=application_action(self.ws,'material-upload',{'project':self.b,'number':'02','fingerprint':record['fingerprint'],
            'name':'课程共用新稿.docx','content':base64.b64encode(payload).decode()})
        self.assertEqual(result['status'],'待准备')
        self.assertEqual(md.current_file(self.ws,self.a,'02').name,'课程共用新稿.docx')
        self.assertTrue(result['versions'])
        application_action(self.ws,'material',{'project':self.a,'number':'02','status':'已归档','note':'共用确认'})
        self.assertEqual(md.read_form(self.ws,self.b,'02')['status'],'已归档')
        with self.ws.connect() as db:
            c=self.ws.create_project(db,3)['id']
        self.assertNotEqual(md.current_file(self.ws,self.a,'02'),md.current_file(self.ws,c,'02'))
        md.current_file(self.ws,self.a,'02').unlink()
        sections=self.ws.overview()['offerings'][1]['sections']
        self.assertTrue(all(s['materials'][1]['missing'] for s in sections))
        self.assertTrue(all(s['completed']==0 for s in sections))

    def test_shared_copy_move_and_delete_keep_current_and_history(self):
        r=md.read_form(self.ws,self.a,'02')
        md.save_file(self.ws,self.a,'02',r['fingerprint'],complete=True)
        original=md.current_file(self.ws,self.a,'02')
        target=self.ws.directory/'new-root';target.mkdir()
        result=self.ws.set_archive_location(str(target),True)
        self.assertEqual(result['copied'],2)
        self.assertEqual(result['sharedCopied'],1)
        current=md.current_file(self.ws,self.b,'02')
        self.assertTrue(current.is_relative_to(target))
        self.assertEqual(current.read_bytes(),original.read_bytes())
        self.ws.remove_project(self.a)
        self.assertTrue(current.is_file())
        self.assertEqual(md.read_form(self.ws,self.b,'02')['status'],'已完成')
        with self.ws.connect() as db:
            h=db.execute('SELECT path FROM course_material_versions WHERE offering_id=1 AND number=\'02\'').fetchone()
            directory=db.execute('SELECT directory FROM course_material_documents WHERE offering_id=1 AND number=\'02\'').fetchone()[0]
        self.assertTrue((Path(directory)/h[0]).is_file())

    def test_batch_preview_data_conflicts_and_external_edits(self):
        preview=batch.preview(self.ws,1)
        with self.ws.connect() as db:
            db.execute("UPDATE sections SET name='更新后的班级甲' WHERE id=1")
        with self.assertRaisesRegex(ValueError,'重新加载'):
            batch.commit(self.ws,{'offering':1,'revision':preview['revision'],'sections':[1]})
        preview=batch.preview(self.ws,1)
        path=md.current_file(self.ws,self.a,'08')
        path.write_bytes(path.read_bytes()+b'external')
        with self.assertRaisesRegex(ValueError,'重新加载'):
            batch.commit(self.ws,{'offering':1,'revision':preview['revision'],'sections':[1]})
        result=batch.preview(self.ws,1)
        f=result['rows'][0]['files'][1]
        self.assertEqual(f['mode'],'protected')
        self.assertIn('外部修改',f['reason'])

    def test_batch_updates_only_managed_pending_files_and_is_idempotent(self):
        with self.ws.connect() as db:
            db.execute("UPDATE sections SET name='更新后的教学班乙' WHERE id=2")
        preview=batch.preview(self.ws,1)
        result=batch.commit(self.ws,{'offering':1,'revision':preview['revision'],'sections':[2]})
        self.assertEqual(result['generated'],2)
        self.assertFalse(result['failed'])
        self.assertEqual(self.cell_text(md.current_file(self.ws,self.b,'08').read_bytes(),0,3),'更新后的教学班乙')
        again=batch.preview(self.ws,1)
        self.assertTrue(all(f['mode']=='unchanged' for row in again['rows'] for f in row['files']))
        before=md.current_file(self.ws,self.a,'01').read_bytes()
        result=batch.commit(self.ws,{'offering':1,'revision':again['revision'],'sections':[1,2]})
        self.assertEqual(result['generated'],0)
        self.assertEqual(md.current_file(self.ws,self.a,'01').read_bytes(),before)

    def test_faculty_mixed_or_incomplete_stays_blank_and_cover_semesters(self):
        with self.ws.connect() as db:
            db.execute('UPDATE imported_rows SET details=? WHERE enrollment_id=2',(packed({'columns':[{'label':'学院','value':'另一个学院'}]}),))
            _,values,warnings=fill.context(db,1)
        self.assertEqual(values['faculty'],'')
        self.assertTrue(any('学院缺失或不一致' in w for w in warnings))
        self.assertIn('☑下',fill.cover_term('2025-2026学年第二学期'))
        self.assertIn('☑上',fill.cover_term('2026-2027学年第一学期'))
        self.assertNotIn('☑',fill.cover_term('学期待确认'))

    def test_cover_preserves_value_run_font_sizes_and_underlines(self):
        with self.ws.connect() as db:
            _,values,_=fill.context(db,1)
        payload=fill.fill_docx((md.TEMPLATES/'01-fill.docx').read_bytes(),'01',values)
        with ZipFile(BytesIO(payload)) as z:
            tree=E.fromstring(z.read('word/document.xml'))
        run=next(r for r in tree.iter(fill.W+'r') if ''.join(t.text or '' for t in r.iter(fill.W+'t'))==values['section'])
        self.assertEqual(run.find(fill.W+'rPr/'+fill.W+'sz').get(fill.W+'val'),'28')
        self.assertEqual(run.find(fill.W+'rPr/'+fill.W+'u').get(fill.W+'val'),'single')
        text=''.join(t.text or '' for t in tree.iter(fill.W+'t'))
        self.assertIn('2025-2026',text)
        self.assertIn('☑下',text)

    def test_existing_different_shared_files_require_explicit_choice(self):
        # Recreate a pre-migration situation with distinct teacher-owned class files.
        with self.ws.connect() as db:
            db.execute("DELETE FROM course_material_versions WHERE number='03'")
            db.execute("DELETE FROM course_material_documents WHERE number='03'")
            for p,label in ((self.a,'甲'),(self.b,'乙')):
                info=md.legacy_info(db,p,'03')
                path=md.folder_for(info)/('审批稿'+label+'.docx')
                payload=(md.TEMPLATES/'03.docx').read_bytes()+label.encode()
                md.atomic_write(path,payload)
                db.execute('INSERT INTO material_documents(project_id,number,current_path,checksum,template_version) VALUES(?,?,?,?,?)',
                    (p,'03',str(path.relative_to(Path(info['directory']))),md.digest(path),'teacher'))
        md.prepare(self.ws,self.a)
        record=md.read_form(self.ws,self.b,'03')
        self.assertTrue(record['needsChoice'])
        self.assertEqual(len(record['candidates']),2)
        with self.assertRaisesRegex(ValueError,'重新加载'):
            shared.choose(self.ws,{'project':self.a,'number':'03','source_project':self.b,'revision':'stale'})
        result=shared.choose(self.ws,{'project':self.a,'number':'03','source_project':self.b,'revision':record['choiceRevision']})
        self.assertFalse(result['needsChoice'])
        self.assertEqual(md.current_file(self.ws,self.a,'03'),md.current_file(self.ws,self.b,'03'))
        self.assertEqual(len(result['versions']),2)
        self.assertTrue(md.current_file(self.ws,self.a,'03').read_bytes().endswith('乙'.encode()))

    def test_new_class_batch_and_teacher_upload_protection(self):
        with self.ws.connect() as db:
            db.execute("INSERT INTO sections(id,offering_id,code,name) VALUES(4,1,'D','尚无项目班级')")
        r=md.read_form(self.ws,self.a,'08')
        payload=md.current_file(self.ws,self.a,'08').read_bytes()+b'teacher'
        md.save_file(self.ws,self.a,'08',r['fingerprint'],upload=('teacher.docx',payload))
        preview=batch.preview(self.ws,1)
        self.assertEqual(preview['rows'][0]['files'][1]['mode'],'protected')
        result=batch.commit(self.ws,{'offering':1,'revision':preview['revision'],'sections':[1,4]})
        self.assertEqual(result['generated'],2)
        self.assertEqual(result['skipped'],1)
        self.assertEqual(md.current_file(self.ws,self.a,'08').read_bytes(),payload)
        with self.ws.connect() as db:
            self.assertIsNotNone(db.execute('SELECT id FROM projects WHERE section_id=4').fetchone())

    def test_shared_database_failure_rolls_back_file_and_history(self):
        record=md.read_form(self.ws,self.a,'02')
        path=md.current_file(self.ws,self.a,'02')
        old=path.read_bytes()
        with self.ws.connect() as db:
            db.execute("CREATE TRIGGER course_fail BEFORE UPDATE ON course_material_documents BEGIN SELECT RAISE(ABORT,'test failure'); END")
        with self.assertRaises(Exception):
            md.save_file(self.ws,self.a,'02',record['fingerprint'],upload=(path.name,b'new file'))
        self.assertEqual(path.read_bytes(),old)
        self.assertEqual(md.read_form(self.ws,self.a,'02')['versions'],record['versions'])

    def test_unprepared_existing_project_can_be_filled_but_deleted_registered_file_is_protected(self):
        for number in ('01','08'):
            md.current_file(self.ws,self.b,number).unlink()
        with self.ws.connect() as db:
            db.execute('DELETE FROM material_autofill WHERE project_id=?',(self.b,))
            db.execute("DELETE FROM material_documents WHERE project_id=? AND number IN ('01','08')",(self.b,))
        md.current_file(self.ws,self.a,'08').unlink()
        preview=batch.preview(self.ws,1)
        self.assertEqual(preview['rows'][0]['files'][1]['mode'],'protected')
        self.assertTrue(all(f['mode']=='new' for f in preview['rows'][1]['files']))
        result=batch.commit(self.ws,{'offering':1,'revision':preview['revision'],'sections':[2]})
        self.assertEqual(result['generated'],2)
        self.assertFalse(result['failed'])
        self.assertEqual(self.cell_text(md.current_file(self.ws,self.b,'08').read_bytes(),0,3),'教学班乙')


if __name__=='__main__':
    unittest.main()
