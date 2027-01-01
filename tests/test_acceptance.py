import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from openpyxl import Workbook, load_workbook

from archive_app.server import application_action
from archive_app.rubrics import generic_rubric
from archive_app.workspace import Workspace, packed


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ws = Workspace(self.root / 'data')
        with self.ws.connect() as db:
            db.executescript("""
                INSERT INTO terms VALUES(1,'测试学期');
                INSERT INTO courses VALUES(1,'C1','测试课程');
                INSERT INTO offerings(id,term_id,course_id,teacher,department,assessment) VALUES(1,1,1,'教师','学院','考查');
                INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'01','一班'),(2,1,'02','二班');
                INSERT INTO students VALUES(1,'001','甲'),(2,'002','乙');
                INSERT INTO enrollments(id,section_id,student_id) VALUES(1,1,1),(2,2,2);
                INSERT INTO tasks VALUES(1,1,'期末作品','期末作品','综合评分','{}','');
                INSERT INTO grade_inputs(enrollment_id,attendance,assignments,participation) VALUES(1,90,90,90);
                INSERT INTO scores(task_id,enrollment_id,score,parts,appraisal,teacher_note,rubric)
                    VALUES(1,1,90,'[]','良好','','{"max":100}');
            """)
            db.execute('UPDATE tasks SET rubric=?',(packed(generic_rubric()),))
            db.execute('INSERT INTO plans(course_id,details) VALUES(1,?)', (packed({
                'process':40,'final':60,'attendance':20,'assignments':60,'participation':20}),))
            with patch('archive_app.material_documents.prepare_project'):
                self.ws.create_project(db, 1)
                self.ws.create_project(db, 2)
        self.output = self.root / 'output'
        self.output.mkdir()

    def action(self, action, **data):
        return application_action(self.ws, 'archive-'+action, {'section':1, **data})

    def pdf(self, name):
        path = self.root / (name+'.pdf')
        with pymupdf.open() as document:
            document.new_page().insert_text((50, 80), name)
            document.save(path)
        return path

    def approve(self, number, item):
        return self.action('review', number=number, path=item['path'], current=item['current'],
                           approved=True, signed=True, printing=True)

    def process_template(self, capacity=3):
        path = self.root / '过程性考核成绩登记表.xlsx'
        book = Workbook()
        sheet = book.active
        sheet['A1'] = '过程性考核成绩登记表'
        sheet['A5'],sheet['B5'],sheet['C5'] = '序号','学号','姓名'
        sheet['D6'] = '占比 20%'
        for row in range(7,7+capacity):
            for column in range(1,9):
                sheet.cell(row,column).number_format='0.00'
        sheet.merge_cells(start_row=7+capacity,start_column=1,end_row=7+capacity,end_column=8)
        sheet.cell(7+capacity,1).value = '任课教师：'
        sheet.print_area = 'A1:H'+str(7+capacity)
        book.create_sheet('附表')['A1']='=1+2'
        book.save(path)
        return path

    def test_two_classes_and_full_delivery(self):
        dashboard = self.action('dashboard', term='测试学期')
        self.assertEqual(len(dashboard), 2)
        self.assertEqual(dashboard[1]['grade']['missing'], 0)
        self.action('grade-confirm', checksum=dashboard[1]['grade']['checksum'])
        self.assertTrue(self.action('workflow')['grade']['confirmed'])
        template = self.process_template()
        preview = self.action('process-preview',path=str(template))
        self.action('generate',kind='process',path=str(template),signature=preview['signature'])
        for kind in ('register', 'assignment', 'quality'):
            self.action('generate', kind=kind)
        report = self.action('checklist')
        self.assertIn('缺少教务正式成绩单 PDF', report['rows'][3]['missing'])
        with self.assertRaisesRegex(ValueError,'补齐'):
            self.action('publish', path=str(self.output), signature=report['signature'])
        draft = self.action('publish', path=str(self.output), signature=report['signature'], draft=True)
        self.assertTrue((Path(draft['directory'])/'预归档草稿.txt').exists())
        self.assertFalse(self.action('checklist')['ready'])
        for row in report['rows']:
            number = row['number']
            if not row['applicable']:
                continue
            if not row['files'] or number in ('04','06-1'):
                origin = {'04':'教务正式成绩单','06-1':'教务质量分析'}.get(number,'教师补充')
                self.action('link',number=number,path=str(self.pdf(number)),origin=origin)
            for item in next(r for r in self.action('checklist')['rows'] if r['number']==number)['files']:
                self.approve(number,item)
        report = self.action('checklist')
        self.assertTrue(report['ready'])
        self.assertEqual(self.action('checklist',section=2)['completed'],0)
        delivery = self.action('publish',path=str(self.output),signature=report['signature'])
        folder = Path(delivery['directory'])
        self.assertEqual(len(list(folder.glob('04*'))),2)
        self.assertEqual(next(folder.glob('04*.pdf')).read_bytes(),(self.root/'04.pdf').read_bytes())
        new = self.action('publish',path=str(self.output),signature=report['signature'])
        self.assertNotEqual(new['directory'],delivery['directory'])
        self.assertTrue(folder.exists())
        with patch('archive_app.acceptance.shutil.copyfile',side_effect=OSError('测试磁盘写入失败')):
            with self.assertRaisesRegex(OSError,'写入失败'):
                self.action('publish',path=str(self.output),signature=report['signature'],update=new['id'],confirmed=True)
        self.assertTrue(Path(new['directory']).is_dir())
        self.assertEqual(len(self.action('checklist')['history']),3)
        updated = self.action('publish',path=str(self.output),signature=report['signature'],update=new['id'],confirmed=True)
        self.assertEqual(updated['directory'],new['directory'])
        self.assertTrue(Path(self.action('checklist')['history'][1]['directory']).is_dir())
        new = updated
        manifest = self.action('checklist')['history'][0]['manifest']
        result = self.action('print',version=new['id'],selected=[f['filename'] for f in manifest],merge=True)
        self.assertTrue(result['skipped'])
        with pymupdf.open(next(Path(result['directory']).glob('*.pdf'))) as merged:
            self.assertEqual(merged.page_count,len(manifest)-len(result['skipped']))
        self.assertEqual(self.action('workflow')['stages'][-1], '已完成')
        (self.root/'04.pdf').write_bytes(b'broken')
        self.assertFalse(self.action('checklist')['ready'])
        with self.assertRaisesRegex(ValueError,'发生变化'):
            self.action('publish',path=str(self.output),signature=report['signature'])
        self.assertTrue(folder.exists())

    def test_open_save_reopen_and_replace_material(self):
        source = self.process_template().resolve()
        report = self.action('link', number='05', path=str(source))
        item = report['rows'][4]['files'][0]
        self.approve('05', item)
        with patch('archive_app.acceptance.open_file', side_effect=lambda p: {'path': str(p)}):
            self.assertEqual(self.action('preview', path=str(source))['path'], str(source))
            book = load_workbook(source)
            book.active['A2'] = '调整后'
            book.save(source)
            self.assertEqual(self.action('preview', path=str(source))['path'], str(source))
        changed = self.action('checklist')['rows'][4]['files'][0]
        self.assertFalse(changed['approved'])
        self.assertNotEqual(item['current'], changed['current'])
        replacement = self.pdf('替换版').resolve()
        with self.assertRaisesRegex(ValueError, '已变化'):
            self.action('link', number='05', path=str(replacement), replace=str(source),
                        replaceCurrent=item['current'])
        report = self.action('link', number='05', path=str(replacement), replace=str(source),
                             replaceCurrent=changed['current'])
        self.assertEqual([f['path'] for f in report['rows'][4]['files']], [str(replacement)])
        self.assertTrue(source.exists())

    def test_shared_material_opens_one_class_copy(self):
        source = self.pdf('共用材料').resolve()
        for section in (1, 2):
            self.action('link', section=section, number='01', path=str(source))
        with patch('archive_app.acceptance.open_file', side_effect=lambda p: {'path': str(p)}):
            target = self.action('preview', path=str(source))['path']
            self.assertNotEqual(target, str(source))
            self.assertEqual(self.action('preview', path=target)['path'], target)
        self.assertEqual([f['path'] for f in self.action('checklist')['rows'][0]['files']], [target])
        self.assertEqual(self.action('checklist', section=2)['rows'][0]['files'][0]['path'], str(source))

    def test_custom_template_and_duplicate(self):
        template = self.root/'test.xlsx'
        workbook = Workbook()
        workbook.active['A1'] = '{{course}} {{section}}'
        workbook.save(template)
        library = self.action('template-add',number='08',name='测试模板',version='1',path=str(template),fields=['course'])
        item = next(t for t in library if t['name']=='测试模板')
        template.unlink()
        generated = self.action('generate',kind='template',template=item['id'])
        self.assertEqual(load_workbook(generated['path']).active['A1'].value,'测试课程 一班')
        duplicate = self.root/'重复.xlsx'
        duplicate.write_bytes(Path(generated['path']).read_bytes())
        report = self.action('link',number='08',path=str(duplicate))
        self.assertTrue(all('重复' in f['issue'] for f in report['rows'][7]['files']))
        self.assertEqual(self.action('checklist',section=2)['rows'][7]['files'],[])

    def test_legacy_approval_and_signature_requirements(self):
        from archive_app import material_documents as docs
        with self.ws.connect() as db:
            for number in ('01','02'):
                info = docs.material_info(db,1,number)
                path = docs.folder_for(info) / (number+'.pdf')
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(self.pdf('old'+number).read_bytes())
                db.execute("UPDATE materials SET status='已完成' WHERE project_id=1 AND number=?",(number,))
                db.execute('INSERT INTO material_documents(project_id,number,current_path,checksum) VALUES(1,?,?,?)',
                           (number,str(path.relative_to(info['directory'])),docs.digest(path)))
        report = self.action('checklist')
        self.assertEqual(report['rows'][0]['status'],'已验收')
        self.assertEqual(report['rows'][1]['status'],'待复核')
        Path(report['rows'][0]['files'][0]['path']).unlink()
        self.assertFalse(self.action('checklist')['rows'][0]['status']=='已验收')

    def test_template_fill_and_official_source_protection(self):
        from archive_app import material_documents as docs
        for number in ('02','03'):
            result = self.action('generate',kind='template',template='school-'+number)
            document = docs.word_content(Path(result['path']).read_bytes())
            self.assertIn('测试课程',''.join(document.itertext()))
            self.assertFalse(next(r for r in self.action('checklist')['rows'] if r['number']==number)['files'][0]['approved'])
        local_pdf = self.pdf('本地分析')
        from archive_app import acceptance
        with self.ws.connect() as db:
            acceptance.link(db,1,'06-1',local_pdf,'本地生成 · 质量分析',acceptance.digest(local_pdf),True)
        local = {'path':local_pdf}
        alias = self.root/'另存.pdf'
        alias.write_bytes(Path(local['path']).read_bytes())
        with self.assertRaisesRegex(ValueError,'本地生成件'):
            self.action('link',number='06-1',path=str(alias),origin='教务质量分析')

    def test_review_originals_are_excluded_even_after_previous_approval(self):
        video = self.root / '作品.mp4'
        video.write_bytes(b'video')
        report = self.pdf('个人报告')
        with self.ws.connect() as db:
            for path, kind in ((video, '视频'), (report, 'PDF')):
                db.execute("""INSERT INTO work_files(task_id,enrollment_id,path,name,kind,match,root)
                    VALUES(1,1,?,?,?,'手动匹配','')""", (str(path),path.name,kind))
            db.execute("""INSERT INTO archive_files(section_id,number,path,origin,checksum,approved)
                VALUES(1,'10',?,'作品评阅','old',1)""", (str(report),))
        with patch('archive_app.acceptance.check_file') as check:
            self.assertEqual(self.action('checklist')['rows'][10]['files'], [])
            self.action('dashboard', term='测试学期')
            check.assert_not_called()
        self.assertEqual(len(self.ws.review(1)['files']), 2)
        manual = self.pdf('归档说明')
        result = self.action('link',number='10',path=str(manual))
        self.assertEqual([item['name'] for item in result['rows'][10]['files']], [manual.name])

    def test_process_preserves_original_and_rejects_changed_roster(self):
        from zipfile import ZipFile
        template = self.process_template()
        original = template.read_bytes()
        preview = self.action('process-preview',path=str(template))
        self.assertTrue(preview['blank'])
        self.assertEqual(preview['rows'][0]['number'],'001')
        with self.assertRaisesRegex(ValueError,'确认'):
            self.action('generate',kind='process',path=str(template))
        result = self.action('generate',kind='process',path=str(template),signature=preview['signature'])
        self.assertEqual(template.read_bytes(),original)
        book=load_workbook(result['path'])
        self.assertEqual([cell.value for cell in book.active[7]],[1,'001','甲',90,90,90,None,90])
        with ZipFile(template) as old, ZipFile(result['path']) as new:
            for key in old.namelist():
                if key!='xl/worksheets/sheet1.xml':
                    self.assertEqual(old.read(key),new.read(key))
        with self.ws.connect() as db:
            db.execute("UPDATE students SET name='新姓名' WHERE id=1")
        with self.assertRaisesRegex(ValueError,'变化'):
            self.action('generate',kind='process',path=str(template),signature=preview['signature'])
        self.assertEqual(self.action('process-preview',section=2,path=str(template))['rows'][0]['number'],'002')

    def test_process_library_headers_and_history(self):
        path = self.process_template(43)
        book = load_workbook(path)
        sheet = book.active
        sheet['A2'] = '20   -20   学年第  学期'
        sheet['A3'] = '开课单位：  课程名称：  课程编码：'
        sheet['A4'] = '考核方式：  班级：其他班  人数：43'
        sheet['H49'] = '=SUM(D49:F49)'
        sheet['A50'] = '任课教师：     日期：\n说明'
        book.save(path)
        original = path.read_bytes()
        with self.ws.connect() as db:
            for i in range(3,47):
                db.execute('INSERT INTO students VALUES(?,?,?)',(i,str(i).zfill(3),'学生'+str(i)))
                db.execute('INSERT INTO enrollments(id,section_id,student_id) VALUES(?,1,?)',(i,i))
        item = self.action('template-add',number='01',name='过程表',version='1',path=str(path))[-1]
        identifier = item['id']
        copy = self.ws.directory/'归档模板库'/item['file_name']
        edit = dict(template=identifier,number='03',name='过程表',version='2',source='学校',
                    displayed_at='2026-12-01T10:00',fields=['course'])
        updated = self.action('template-edit',**edit)[-1]
        self.assertEqual(updated['created_at'],item['created_at'])
        self.assertEqual(updated['displayed_at'],'2026-12-01 10:00:00')
        preview = self.action('process-preview',template=identifier)
        self.assertEqual(preview['added'],2)
        action = dict(template=identifier,kind='process',signature=preview['signature'])
        with self.assertRaisesRegex(ValueError,'冲突'):
            self.action('generate',**action)
        result = self.action('generate',**action,choices={'班级':'actual','人数':'actual'})
        self.assertEqual(result['number'],'05')
        sheet = load_workbook(result['path']).active
        self.assertEqual(sheet['A2'].value,'测试学期')
        self.assertIn('班级：一班',sheet['A4'].value)
        self.assertIn('人数：45',sheet['A4'].value)
        self.assertEqual(sheet['B51'].value,'046')
        self.assertEqual(sheet['H51'].value,'=SUM(D51:F51)')
        self.assertIn('A52:H52',sheet.merged_cells)
        self.assertIn('日期：\n说明',sheet['A52'].value)
        self.assertIn('$H$52',sheet.print_area)
        self.action('template-delete',template=identifier,confirmed=True)
        self.assertTrue(copy.exists())
        self.assertEqual(path.read_bytes(),original)
        unused = self.action('template-add',number='01',name='未用',version='1',path=str(self.process_template()))[-1]
        self.action('template-delete',template=unused['id'],confirmed=True)
        self.assertFalse((copy.parent/unused['file_name']).exists())
        self.assertTrue(path.exists())

    def test_process_by_number_and_formula(self):
        template=self.process_template()
        with self.ws.connect() as db:
            db.execute("INSERT INTO students VALUES(3,'003','丙')")
            db.execute("INSERT INTO enrollments(id,section_id,student_id) VALUES(3,1,3)")
            db.execute("INSERT INTO grade_inputs(enrollment_id,attendance,assignments,participation) VALUES(3,70,80,60)")
        book=load_workbook(template)
        sheet=book.active
        sheet['B7'],sheet['C7'],sheet['B8'],sheet['C8']='003','丙','001','甲'
        sheet['H7']='=SUM(D7:F7)'
        sheet['G7']='保留'
        book.save(template)
        preview=self.action('process-preview',path=str(template))
        result=self.action('generate',kind='process',path=str(template),signature=preview['signature'])
        filled=load_workbook(result['path']).active
        self.assertEqual((filled['D7'].value,filled['D8'].value,filled['H7'].value,filled['G7'].value),(70,90,'=SUM(D7:F7)','保留'))
        sheet['B8']='003'
        book.save(template)
        with self.assertRaisesRegex(ValueError,'重复'):
            self.action('process-preview',path=str(template))
        with self.assertRaisesRegex(ValueError,'学生位置'):
            self.action('process-preview',path=str(self.process_template(1)))

    def test_archive_mapping_and_exam_record(self):
        from archive_app import acceptance, material_documents as docs
        with self.ws.connect() as db:
            db.execute("UPDATE sections SET expected=45 WHERE id=1")
            db.execute("DELETE FROM archive_mapping_migrated")
            old = self.pdf('旧点名册')
            acceptance.link(db,1,'06',old,'本地生成 · 上课点名册',acceptance.digest(old),True)
            unknown = self.pdf('待核对')
            acceptance.link(db,1,'06',unknown,'教师补充',acceptance.digest(unknown),True)
        self.ws = Workspace(self.ws.directory)
        report = self.action('checklist')
        self.assertEqual(len(report['pending']),1)
        rows = {r['number']:r for r in report['rows']}
        self.assertEqual(rows['05-1']['files'][0]['path'],str(old))
        self.assertFalse(rows['06']['files'])
        self.action('resolve',number='06',file=report['pending'][0]['id'])
        self.assertFalse(self.action('checklist')['pending'])
        record = self.action('generate',kind='exam-record')
        self.assertEqual(record['number'],'11')
        xml = docs.word_content(Path(record['path']).read_bytes())
        text = ''.join(xml.itertext())
        self.assertIn('考试班级一班',text)
        self.assertIn('应考人数1',text)
        self.assertIn('实考人数实收试卷',text)
        with self.ws.connect() as db:
            db.execute("UPDATE offerings SET assessment='考试'")
        rows = {r['number']:r for r in self.action('checklist')['rows']}
        self.assertFalse(rows['11']['applicable'])
        self.assertEqual(rows['07']['name'],'试卷评阅记录表')
        with self.assertRaisesRegex(ValueError,'考查'):
            self.action('generate',kind='exam-record')
        blank = self.action('generate',kind='template',template='school-07')
        self.assertEqual(Path(blank['path']).read_bytes(),(docs.TEMPLATES/'07.docx').read_bytes())

    def test_word_and_review_exports_are_registered(self):
        from archive_app import quality_reports, material_documents
        quality_reports.save_text(self.ws,1,{'teaching':'教师手改内容'},{'teaching':None})
        result=self.action('generate',kind='quality')
        self.assertTrue(result['path'].endswith('.docx'))
        self.assertIn('教师手改内容',''.join(material_documents.word_content(Path(result['path']).read_bytes()).itertext()))
        self.assertIn('缺少教务质量分析 PDF',next(r for r in self.action('checklist')['rows'] if r['number']=='06-1')['missing'])
        self.action('generate',kind='appraisal',task=1)
        self.action('generate',kind='assignment')
        for index in (6,8):
            self.assertEqual(self.action('checklist')['rows'][index]['files'][0]['issue'],'待审核')
