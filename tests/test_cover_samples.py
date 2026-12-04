import base64
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as E

from archive_app import cover_samples as covers, material_documents as md, material_fill as fill, material_batch as batch
from archive_app.workspace import Workspace


def adjusted_source():
    values={'term':'2026-2027学年第一学期','department':'教师确认学院','course':'教师确认课程名称',
            'teacher':'教师确认姓名','section':'测试教学班甲'}
    payload=fill.fill_docx((md.TEMPLATES/'01-fill.docx').read_bytes(),'01',values)
    tree=covers.parse(payload);p,_,_,_=covers.locate(tree,values['section'])
    run=E.SubElement(p,fill.W+'r');pr=E.SubElement(run,fill.W+'rPr')
    E.SubElement(pr,fill.W+'sz',{fill.W+'val':'28'});E.SubElement(pr,fill.W+'u',{fill.W+'val':'single'})
    E.SubElement(run,fill.W+'t').text='\u00a0'*64
    return covers.package(payload,tree)


class CoverSamplesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.base=Path(cls.temp.name).resolve()
        cls.source=adjusted_source()
        w=Workspace(cls.base/'source-data')
        with w.connect() as db:
            db.executescript("""INSERT INTO terms VALUES(1,'验证学期');INSERT INTO courses VALUES(1,'QA','数据库课程名');
                INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'A','测试教学班甲'),(2,1,'B','短班'),
                (3,1,'C','测试教学班乙与联合班'),(4,1,'D','后续新建班级');""")
            for section in (1,2,3):w.create_project(db,section)
        r=md.read_form(w,1,'01');md.save_file(w,1,'01',r['fingerprint'],upload=('已调整.docx',cls.source))
        cls.preview=covers.preview(w,{'project':1,'source_section':1,'source_mode':'current'})
        if not all(r['ok'] for r in cls.preview['rows']):raise AssertionError(cls.preview)

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name).resolve()/'data';shutil.copytree(self.base/'source-data',self.folder)
        self.ws=Workspace(self.folder)
        # Rebase the copied fixture's paths and preview paths to this isolated workspace.
        with self.ws.connect() as db:
            for r in db.execute('SELECT id,directory FROM projects').fetchall():
                db.execute('UPDATE projects SET directory=? WHERE id=?',(r['directory'].replace(str(self.base/'source-data'),str(self.folder)),r['id']))
            for r in db.execute('SELECT offering_id,directory FROM course_material_documents').fetchall():
                db.execute('UPDATE course_material_documents SET directory=? WHERE offering_id=?',(r['directory'].replace(str(self.base/'source-data'),str(self.folder)),r['offering_id']))
        self.token=self.preview['token'];manifest=self.folder/'封面样本预览'/self.token/'preview.json'
        data=json.loads(manifest.read_text());data['model']={k:(v.replace(str(self.base/'source-data'),str(self.folder)) if isinstance(v,str) else v) for k,v in data['model'].items()}
        manifest.write_text(json.dumps(data,ensure_ascii=False))

    def apply(self,sections=(2,3)):
        return covers.apply(self.ws,{'token':self.token,'sections':list(sections)})

    def test_copy_preserves_other_fields_underline_and_source_and_is_idempotent(self):
        original=md.current_file(self.ws,1,'01').read_bytes()
        result=self.apply();self.assertEqual(result['completed'],[3,2])
        self.assertFalse(result['failed']);self.assertEqual(md.current_file(self.ws,1,'01').read_bytes(),original)
        folder,data=covers.load_preview(self.ws,self.token)
        for section,name in ((2,'短班'),(3,'测试教学班乙与联合班')):
            current=md.current_file(self.ws,section,'01')
            self.assertEqual(current.suffix,'.docx')
            tree=covers.parse(current.read_bytes());text=''.join(x.text or '' for x in tree.iter(fill.W+'t'))
            self.assertIn(name,text);self.assertIn('教师确认课程名称',text);self.assertNotIn('数据库课程名',text)
            metric=covers.geometry(folder/str(section)/'preview.pdf',name)
            self.assertLessEqual(abs(metric['end']-data['model']['geometry']['end']),.5)
            self.assertEqual(md.read_form(self.ws,section,'01')['status'],'待准备')
            self.assertEqual(len(md.read_form(self.ws,section,'01')['versions']),1)
        self.assertEqual(self.apply(),result)
        self.assertEqual(len(md.read_form(self.ws,2,'01')['versions']),1)

    def test_existing_edits_and_completed_targets_are_not_preselected_and_conflict_keeps_all_files(self):
        path=md.current_file(self.ws,2,'01');before=path.read_bytes();path.write_bytes(before+b'external')
        with self.assertRaisesRegex(ValueError,'重新生成预览'):
            self.apply()
        self.assertEqual(md.current_file(self.ws,3,'01').read_bytes(),(self.base/'source-data'/Path(md.current_file(self.ws,3,'01')).relative_to(self.folder)).read_bytes())
        path.write_bytes(before)
        with self.ws.connect() as db:db.execute("UPDATE materials SET status='已完成' WHERE project_id=2 AND number='01'")
        r=covers.preview(self.ws,{'project':1,'source_section':1,'source_mode':'current'})
        self.assertFalse(next(row for row in r['rows'] if row['section']==2)['default'])
        done=covers.apply(self.ws,{'token':r['token'],'sections':[2]})
        self.assertEqual(done['completed'],[2]);self.assertEqual(md.read_form(self.ws,2,'01')['status'],'待准备')

    def test_source_external_edit_and_invalid_source_name_are_guarded(self):
        path=md.current_file(self.ws,1,'01');path.write_bytes(path.read_bytes()+b'external')
        with self.assertRaisesRegex(ValueError,'源封面'):
            self.apply()
        with self.assertRaisesRegex(ValueError,'源班名'):
            covers.preview(self.ws,{'project':1,'source_section':1,'source_mode':'upload','name':'调整.docx',
                                   'content':base64.b64encode(self.source).decode(),'source_text':'不存在的班名'})

    def test_new_class_and_ordinary_batch_reuse_frozen_sample_and_move_with_archive(self):
        self.apply()
        with self.ws.connect() as db:
            project=self.ws.create_project(db,4)['id']
            model=covers.sample_model(db,1)
        path=md.current_file(self.ws,project,'01');self.assertEqual(path.suffix,'.docx')
        self.assertIn('教师确认课程名称',''.join(t.text or '' for t in covers.parse(path.read_bytes()).iter(fill.W+'t')))
        preview=batch.preview(self.ws,1)
        self.assertEqual(next(r for r in preview['rows'] if r['section']==4)['files'][0]['mode'],'unchanged')
        with self.ws.connect() as db:db.execute("UPDATE courses SET name='再次更改数据库课程名' WHERE id=1")
        preview=batch.preview(self.ws,1);before=path.read_bytes()
        batch.commit(self.ws,{'offering':1,'revision':preview['revision'],'sections':[4]})
        self.assertEqual(path.read_bytes(),before)
        new=self.ws.directory/'new-archive';new.mkdir();self.ws.set_archive_location(str(new),True)
        with self.ws.connect() as db:moved=covers.sample_model(db,1)
        self.assertTrue(Path(moved['original']).is_relative_to(new))
        self.assertEqual(Path(moved['original']).read_bytes(),self.source)

    def test_partial_failure_keeps_failed_target_original_and_saves_sample(self):
        before=md.current_file(self.ws,2,'01').read_bytes();real=md.save_file
        def save(ws,project,*args,**kwargs):
            if project==2:raise OSError('模拟写入失败')
            return real(ws,project,*args,**kwargs)
        with patch('archive_app.cover_samples.md.save_file',side_effect=save):result=self.apply()
        self.assertEqual(result['completed'],[3]);self.assertEqual(len(result['failed']),1)
        self.assertEqual(md.current_file(self.ws,2,'01').read_bytes(),before)
        with self.ws.connect() as db:self.assertIsNotNone(covers.sample_model(db,1))

    def test_overlong_class_is_skipped_and_other_course_is_rejected(self):
        with self.ws.connect() as db:
            db.execute('UPDATE sections SET name=? WHERE id=3',('超长联合教学班名称'*12,))
            db.execute("INSERT INTO terms VALUES(2,'另一个学期')")
            db.execute("INSERT INTO offerings(id,term_id,course_id) VALUES(2,2,1)")
            db.execute("INSERT INTO sections(id,offering_id,code,name) VALUES(5,2,'X','不同开课记录班级')")
            self.ws.create_project(db,5)
        preview=covers.preview(self.ws,{'project':1,'source_section':1})
        row=next(r for r in preview['rows'] if r['section']==3)
        self.assertFalse(row['ok']);self.assertFalse(row['default'])
        with self.assertRaises(ValueError):covers.apply(self.ws,{'token':preview['token'],'sections':[3]})
        with self.assertRaisesRegex(ValueError,'同课程'):
            covers.preview(self.ws,{'project':1,'source_section':5})

    def test_replacement_keeps_spaces_in_target_class_name(self):
        target='戏导 2301 与 2302 班'
        payload=covers.replace_name(self.source,'测试教学班甲',target)
        _,content,_,_=covers.locate(covers.parse(payload),target)
        self.assertIn(target,content)

    def test_doc_upload_keeps_native_format_and_can_be_used_as_course_sample(self):
        from archive_app.imports import convert
        folder=self.folder/'native';folder.mkdir()
        path=folder/'source.docx';path.write_bytes(self.source)
        doc=convert(path,folder,'doc')
        # One target is enough for the binary DOC round trip; DOCX multi-class coverage is above.
        with self.ws.connect() as db:db.execute('INSERT INTO archive_removed_projects VALUES(3)')
        preview=covers.preview(self.ws,{'project':1,'source_section':1,'source_mode':'upload','name':'教师调整.doc',
                                     'content':base64.b64encode(doc.read_bytes()).decode(),'source_text':'测试教学班甲'})
        self.assertEqual(preview['suffix'],'.doc');self.assertTrue(preview['rows'][0]['ok'],preview)
        result=covers.apply(self.ws,{'token':preview['token'],'sections':[2]})
        self.assertEqual(result['completed'],[2])
        self.assertEqual(md.current_file(self.ws,2,'01').suffix,'.doc')
        self.assertTrue(md.current_file(self.ws,2,'01').read_bytes().startswith(bytes.fromhex('d0cf11e0')))


if __name__=='__main__':unittest.main()
