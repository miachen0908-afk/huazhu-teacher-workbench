import json
import shutil
import tempfile
import unittest
from pathlib import Path

from archive_app import cover_samples as samples, material_documents as md, material_fill as fill, material_batch as batch
from archive_app.workspace import Workspace


def text(payload):
    return ''.join(t.text or '' for t in samples.parse(payload).iter(fill.W+'t'))


class ExamSamplesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.base=Path(cls.temp.name).resolve()
        w=Workspace(cls.base/'data')
        with w.connect() as db:
            db.executescript("""INSERT INTO terms VALUES(1,'2026-2027学年第一学期');
                INSERT INTO courses VALUES(1,'QA','数据库课程名称');INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                INSERT INTO sections(id,offering_id,code,name,expected) VALUES(1,1,'A','影视2301班',40),
                (2,1,'B','戏导2302班',50),(3,1,'C','戏导2303与2304班',39),(4,1,'D','新增教学班',34);
                INSERT INTO students(id,number,name) VALUES(1,'230001','学生甲'),(2,'230002','学生乙'),(3,'230003','学生丙');
                INSERT INTO enrollments(section_id,student_id) VALUES(2,1),(2,2),(3,1),(3,2),(3,3);""")
            for section in (1,2,3):w.create_project(db,section)
        cls.source=fill.fill_docx((md.TEMPLATES/'08.docx').read_bytes(),'08',
                {'faculty':'教师确认学院','section':'影视2301班','course':'教师确认课程','expected':'999'})
        form=md.read_form(w,1,'08');md.save_file(w,1,'08',form['fingerprint'],upload=('教师已调整.docx',cls.source))
        cls.preview=samples.preview(w,{'project':1,'source_section':1,'number':'08'})
        if not all(r['ok'] for r in cls.preview['rows']):raise AssertionError(cls.preview)

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name).resolve()/'data';shutil.copytree(self.base/'data',self.folder)
        self.ws=Workspace(self.folder)
        with self.ws.connect() as db:
            for table,pk in (('projects','id'),('course_material_documents','offering_id')):
                for row in db.execute(f'SELECT {pk},directory FROM {table}').fetchall():
                    db.execute(f'UPDATE {table} SET directory=? WHERE {pk}=?',(row['directory'].replace(str(self.base/'data'),str(self.folder)),row[pk]))
        self.token=self.preview['token'];manifest=self.folder/'封面样本预览'/self.token/'preview.json'
        data=json.loads(manifest.read_text())
        for key,value in data['model'].items():
            if isinstance(value,str):data['model'][key]=value.replace(str(self.base/'data'),str(self.folder))
        manifest.write_text(json.dumps(data,ensure_ascii=False))

    def apply(self):return samples.apply(self.ws,{'token':self.token,'sections':[2,3]})

    def test_roster_count_replaces_source_count_and_preserves_course_source_and_cover(self):
        covers={s:md.current_file(self.ws,s,'01').read_bytes() for s in (1,2,3)}
        result=self.apply();self.assertEqual(set(result['completed']),{2,3});self.assertFalse(result['failed'])
        self.assertEqual(md.current_file(self.ws,1,'08').read_bytes(),self.source)
        for section,name,expected in ((2,'戏导2302班','2'),(3,'戏导2303与2304班','3')):
            payload=md.current_file(self.ws,section,'08').read_bytes();tree=samples.parse(payload)
            self.assertIn(name,text(payload));self.assertIn('教师确认课程',text(payload));self.assertNotIn('数据库课程名称',text(payload))
            cell=samples.expected_cell(tree);self.assertEqual(''.join(t.text or '' for t in cell.iter(fill.W+'t')),expected)
            self.assertEqual(md.read_form(self.ws,section,'08')['status'],'待准备')
            self.assertEqual(len(md.read_form(self.ws,section,'08')['versions']),1)
        for section in (1,2,3):self.assertEqual(md.current_file(self.ws,section,'01').read_bytes(),covers[section])

    def test_roster_change_after_preview_blocks_all_writes(self):
        before=md.current_file(self.ws,3,'08').read_bytes()
        with self.ws.connect() as db:db.execute('DELETE FROM enrollments WHERE section_id=2 AND student_id=2')
        with self.assertRaisesRegex(ValueError,'重新生成预览'):self.apply()
        self.assertEqual(md.current_file(self.ws,3,'08').read_bytes(),before)
        with self.ws.connect() as db:self.assertIsNone(samples.sample_model(db,1,'08'))

    def test_independent_sample_new_class_batch_reuse_count_refresh_and_relocation(self):
        self.apply()
        with self.ws.connect() as db:
            project=self.ws.create_project(db,4)['id']
            self.assertIsNone(samples.sample_model(db,1,'01'))
        payload=md.current_file(self.ws,project,'08').read_bytes()
        self.assertIn('教师确认课程',text(payload));self.assertIn('新增教学班',text(payload))
        self.assertEqual(''.join(t.text or '' for t in samples.expected_cell(samples.parse(payload)).iter(fill.W+'t')),'34')
        preview=batch.preview(self.ws,1);row=next(r for r in preview['rows'] if r['section']==4)
        self.assertEqual(row['files'][1]['mode'],'unchanged')
        with self.ws.connect() as db:db.execute('INSERT INTO enrollments(section_id,student_id) VALUES(4,1)')
        preview=batch.preview(self.ws,1);row=next(r for r in preview['rows'] if r['section']==4)
        self.assertEqual(row['files'][1]['mode'],'update')
        result=batch.commit(self.ws,{'offering':1,'revision':preview['revision'],'sections':[4]});self.assertFalse(result['failed'])
        payload=md.current_file(self.ws,project,'08').read_bytes();self.assertIn('教师确认课程',text(payload))
        self.assertEqual(''.join(t.text or '' for t in samples.expected_cell(samples.parse(payload)).iter(fill.W+'t')),'1')
        location=self.folder/'moved';location.mkdir();self.ws.set_archive_location(str(location),True)
        with self.ws.connect() as db:model=samples.sample_model(db,1,'08')
        self.assertTrue(Path(model['original']).is_relative_to(location));self.assertEqual(Path(model['original']).read_bytes(),self.source)

    def test_expected_cell_blank_and_suffix_and_ambiguous_content(self):
        blank,_,_=samples.replace_expected(self.source,'')
        filled,old,new=samples.replace_expected(blank,'12')
        self.assertEqual((old,new),('','12'))
        tree=samples.parse(filled);fill.patch_text(samples.expected_cell(tree),'12人')
        with_suffix=samples.package(filled,tree)
        _,old,new=samples.replace_expected(with_suffix,'3');self.assertEqual((old,new),('12人','3人'))
        tree=samples.parse(filled);fill.patch_text(samples.expected_cell(tree),'教师需要核对')
        with self.assertRaisesRegex(ValueError,'无法识别'):samples.replace_expected(samples.package(filled,tree),'2')


if __name__=='__main__':unittest.main()
