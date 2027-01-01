"""Class-specific intermediate files, verification and immutable delivery versions."""
from collections import Counter
from datetime import datetime
from io import BytesIO
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import uuid
from zipfile import ZipFile, BadZipFile
from xml.etree import ElementTree as ET

from . import process_register, grade_exports, grades, material_documents as docs, material_fill, quality_reports
from .raw_materials import digest
from .workspace import MATERIALS, name_segment, packed, path_input

NUMBERS = ('01','02','03','04','05','05-1','06','06-1','07','08','09','10','11')
OFFICIAL = {'04': '教务正式成绩单', '06-1': '教务质量分析'}
SIGNATURES = {'02', '03', '06-1', '11'}
EXCEL = {'.xls', '.xlsx'}
TEMPLATES = EXCEL | {'.doc', '.docx', '.pdf'}


def identify_material(path, origin):
    """Use recorded provenance first, then recognizable document headings."""
    if origin == '教务质量分析' or origin.startswith('本地生成 · 质量分析'):
        return '06-1'
    if origin == '本地生成 · 上课点名册':
        return '05-1'
    if origin == '本地生成 · 平时作业点评':
        return '06'
    if origin.startswith('本地生成 · 点评表 '):
        return '07'
    heading = path.name
    if not path.is_file():
        return None
    try:
        if path.suffix.lower() == '.docx':
            heading = ''.join(docs.word_content(path.read_bytes()).itertext())[:250]
        elif path.suffix.lower() == '.xlsx':
            from openpyxl import load_workbook
            book = load_workbook(path,read_only=True)
            try:
                heading = str(book.active['A1'].value or '')
            finally:
                book.close()
    except (OSError, ValueError, KeyError, BadZipFile, ET.ParseError, RuntimeError, IndexError):
        return None
    for label, number in (('上课点名册','05-1'),('平时作业点评','06'),('期末作业点评','07'),
                          ('试卷评阅记录表','07'),('考场情况记录表','11'),('课程考核质量分析','06-1')):
        if label in heading:
            return number
    return None


def migrate_archive_mapping(db):
    if db.execute('SELECT 1 FROM archive_mapping_migrated').fetchone():
        return
    for item in db.execute("SELECT * FROM archive_files WHERE number IN ('06','07','08','11')").fetchall():
        target = identify_material(Path(item['path']),item['origin'])
        if target == '07':
            exam = '考试' in section_info(db,item['section_id'])['assessment']
            if (Path(item['path']).suffix.lower() in EXCEL) == exam:
                target = None
        if target and target != item['number']:
            existing = db.execute('SELECT 1 FROM archive_files WHERE section_id=? AND number=? AND path=?',
                                  (item['section_id'],target,item['path'])).fetchone()
            if existing:
                target = None
            else:
                db.execute('UPDATE archive_files SET number=? WHERE id=?',(target,item['id']))
        if not target:
            db.execute('INSERT INTO archive_pending_mapping VALUES(?)',(item['id'],))
    for table in ('archive_rules','archive_assessment_rules'):
        db.execute(f"UPDATE OR IGNORE {table} SET number='06-1' WHERE number='11'")
        db.execute(f"UPDATE OR IGNORE {table} SET number='11' WHERE number='08'")
    db.execute('INSERT INTO archive_mapping_migrated VALUES(1)')


def section_info(db, section):
    row = db.execute("""SELECT s.id,s.name,s.code,s.offering_id, c.name course,c.code course_code,
        t.name term,o.assessment,p.id project,p.directory FROM sections s JOIN offerings o ON o.id=s.offering_id
        JOIN courses c ON c.id=o.course_id JOIN terms t ON t.id=o.term_id
        LEFT JOIN projects p ON p.section_id=s.id AND p.id NOT IN (SELECT project_id FROM archive_removed_projects)
        WHERE s.id=?""", (section,)).fetchone()
    if not row:
        raise ValueError('请选择有效的教学班。')
    return dict(row)


def number_of(data):
    number = data.get('number')
    if number not in NUMBERS:
        raise ValueError('请选择 01—11 中的材料编号。')
    return number


def check_file(path):
    stat = path.stat()
    if not path.is_file() or not stat.st_size:
        raise ValueError('文件缺失或为空')
    return checked_digest(path, stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


@lru_cache(maxsize=4096)
def checked_digest(path, device, inode, size, modified, changed):
    # The file identity and timestamps invalidate the cache on edits or replacement.
    # Publishing and printing still hash the actual bytes independently.
    suffix = path.suffix.lower()
    if suffix == '.pdf':
        import pymupdf
        with pymupdf.open(path) as doc:
            if doc.needs_pass or not doc.page_count or doc.is_repaired:
                raise ValueError('PDF 加密、损坏或没有页面')
            doc[0].get_text()
    elif suffix in ('.docx', '.xlsx', '.zip'):
        with ZipFile(path) as z:
            if suffix != '.zip':
                key = 'word/document.xml' if suffix == '.docx' else 'xl/workbook.xml'
                ET.fromstring(z.read(key))
            if z.testzip():
                raise ValueError('文件校验失败')
    elif suffix in ('.doc', '.xls'):
        with path.open('rb') as stream:
            if stream.read(8) != bytes.fromhex('d0cf11e0a1b11ae1'):
                raise ValueError('旧版 Office 文件格式异常')
    return digest(path)


def rules(db, section):
    assessment = section_info(db,section)['assessment']
    saved = {r['number']:json.loads(r['settings']) for r in db.execute(
        'SELECT * FROM archive_assessment_rules WHERE assessment=?', (assessment,))}
    saved.update({row['number']: json.loads(row['settings']) for row in db.execute(
        'SELECT * FROM archive_rules WHERE section_id=?', (section,))})
    exam = '考试' in assessment and '考查' not in assessment
    names = {'05-1':'上课点名册', '06':'平时作业点评表', '06-1':'课程考核质量分析表',
             '07':'试卷评阅记录表' if exam else '期末作业点评表', '11':'考场情况记录表'}
    result = {}
    for n in NUMBERS:
        name = names[n] if n in names else MATERIALS[int(n)-1]
        result[n] = {'applicable':True, 'signature':n in SIGNATURES or (n=='07' and exam),
                     'print':True, 'name':name, 'separator':'-', **saved.get(n,{})}
    result['07'].update(name=names['07'], signature=exam)
    result['11'].update(name=names['11'], applicable='考查' in assessment)
    result['08'].update(name='原考场情况记录表', applicable=False)
    return result


def role(number, path, origin):
    if number == '04' and path.suffix.lower() in EXCEL:
        return 'Excel'
    if number in OFFICIAL and path.suffix.lower() == '.pdf' and origin == OFFICIAL[number]:
        return '正式PDF'
    return '附件'


def inspect_file(item, rule):
    path = Path(item['path'])
    item.update(name=path.name, role=role(item['number'], path, item['origin']), issue='')
    try:
        current = check_file(path)
        if item['checksum'] and current != item['checksum']:
            item['issue'] = '文件已变更，请重新核对'
        item['current'] = current
    except (OSError, ValueError, RuntimeError, KeyError, BadZipFile, ET.ParseError) as exc:
        item.update(issue=f'无法读取：{exc}', current='')
    if item['issue'] and item['current']:
        item['approved'] = item['signed'] = False
    if not item['issue'] and not item['approved']:
        item['issue'] = '待审核'
    if not item['issue'] and rule['signature'] and not item['signed']:
        item['issue'] = '待签字或审批'
    return item


def legacy_files(db, info, number, rule, paths):
    if not info['project']:
        return []
    if number in ('05-1','08'):
        return []
    if number == '07' and rule['name'] != '试卷评阅记录表':
        return []
    legacy_number = {'11':'08','06-1':'11'}.get(number,number)
    material = docs.material_info(db, info['project'], legacy_number)
    folder = docs.folder_for(material)
    current = docs.path_for(material)
    candidates = sorted(p for p in folder.rglob('*') if docs.visible_file(p, folder)
                        and not p.is_symlink() and p.resolve().is_relative_to(folder.resolve()))
    if current and current not in candidates:
        candidates.append(current)
    result = []
    for path in candidates:
        if str(path) in paths:
            continue
        trusted = (current == path and material['status'] in ('已完成', '已归档')
                   and not rule['signature'] and number not in OFFICIAL and bool(material.get('checksum')))
        result.append(dict(id=None, number=number, path=str(path), origin='原归档项目',
                           checksum=material.get('checksum') if current == path else '',
                           approved=trusted, signed=False, printing=rule['print']))
    return result


def checklist(db, section):
    info = section_info(db, section)
    settings = rules(db, section)
    files = [dict(row) for row in db.execute(
        'SELECT * FROM archive_files WHERE section_id=? AND origin<>? ORDER BY id', (section,'作品评阅'))]
    pending = {r[0] for r in db.execute('SELECT file_id FROM archive_pending_mapping')}
    unresolved = [item for item in files if item['id'] in pending]
    files = [item for item in files if item['id'] not in pending]
    rows = []
    legacy_shared = {}
    for key in ('06','06-1'):
        for item in legacy_files(db,info,key,settings[key],set()):
            path = item['path']
            if any(f['path']==path for f in files+unresolved):
                continue
            if db.execute('SELECT 1 FROM archive_exclusions WHERE section_id=? AND path=?',(section,path)).fetchone():
                continue
            target = identify_material(Path(path),item['origin'])
            if target in ('05-1','06','06-1'):
                item['number'] = target
                legacy_shared.setdefault(target,[]).append(item)
            else:
                unresolved.append(item)
    for number, rule in settings.items():
        items = [item for item in files if item['number'] == number]
        paths = {item['path'] for item in items}
        hidden = {r[0] for r in db.execute('SELECT path FROM archive_exclusions WHERE section_id=? AND number=?', (section,number))}
        if number in ('05-1','06','06-1'):
            legacy = legacy_shared.get(number,[])
        else:
            legacy = legacy_files(db, info, number, rule, paths)
        if number == '11':
            hidden.update(r[0] for r in db.execute("SELECT path FROM archive_exclusions WHERE section_id=? AND number='08'",(section,)))
        if number == '08' and not items:
            continue
        if number in ('07','11') and any(item['origin'].startswith('本地生成') for item in items):
            legacy = [item for item in legacy if item['approved'] or not item['checksum']
                      or not Path(item['path']).is_file() or digest(item['path'])!=item['checksum']]
        items.extend(item for item in legacy if item['path'] not in hidden)
        # Only the course assessment brief belongs in the archive automatically.
        # Student submissions remain in the review workspace, including earlier review links.
        if number == '09':
            candidates = db.execute('''SELECT src.path FROM task_documents d JOIN tasks t ON t.id=d.task_id
                JOIN sources src ON src.id=d.source_id WHERE t.offering_id=? AND t.kind='期末作品' ''', (info['offering_id'],))
            known = {item['path'] for item in items} | hidden
            for candidate in candidates:
                if candidate['path'] not in known:
                    items.append(dict(id=None, number=number, path=candidate['path'], origin='课程考核任务',
                                      checksum='', approved=False, signed=False, printing=rule['print']))
                    known.add(candidate['path'])
        for item in items:
            inspect_file(item, rule)
        hashes = Counter(item['current'] for item in items if item['current'])
        for item in items:
            if hashes[item['current']] > 1:
                item['issue'] = '文件重复，请取消多余关联'
        missing = []
        if not items:
            missing.append('缺少材料')
        if number == '04' and not any(item['role'] == 'Excel' and item['current'] for item in items):
            missing.append('缺少成绩登记册 Excel')
        if number in OFFICIAL and not any(item['role'] == '正式PDF' and item['current'] for item in items):
            missing.append('缺少' + OFFICIAL[number] + ' PDF')
        if number == '04' and sum(item['role'] == 'Excel' for item in items) > 1:
            missing.append('请保留一份成绩登记册 Excel')
        if sum(item['role'] == '正式PDF' for item in items) > 1:
            missing.append('请保留一份教务正式 PDF')
        status = ('不适用' if not rule['applicable'] else '缺失' if missing else
                  '待复核' if any(item['issue'] for item in items) else '已验收')
        rows.append(dict(number=number, **rule, files=items, missing=missing, status=status))
    history = [dict(r) for r in db.execute(
        'SELECT * FROM archive_versions WHERE section_id=? ORDER BY version DESC', (section,))]
    for entry in history:
        entry['manifest'] = json.loads(entry['manifest'])
    required = [row for row in rows if row['applicable']]
    completed = sum(row['status'] == '已验收' for row in required)
    signature = hashlib.sha256(packed([rows,unresolved]).encode()).hexdigest()
    return dict(section=info, rows=rows, pending=unresolved, history=history, required=len(required), completed=completed,
                ready=bool(required) and not unresolved and completed == len(required), signature=signature)


def link(db, section, number, path, origin, checksum, printing, approved=False, signed=False):
    db.execute('DELETE FROM archive_exclusions WHERE section_id=? AND number=? AND path=?', (section,number,str(path)))
    db.execute("""INSERT INTO archive_files(section_id,number,path,origin,checksum,approved,signed,printing)
        VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(section_id,number,path) DO UPDATE SET
        origin=excluded.origin,checksum=excluded.checksum,approved=excluded.approved,signed=excluded.signed,
        printing=excluded.printing""", (section, number, str(path), origin, checksum, approved, signed, printing))


def configure(db, section, data):
    number = number_of(data)
    name = data['name'].strip()
    separator = data.get('separator', '-')
    if not name or name_segment(name) != name or separator not in ('-', '.', '_'):
        raise ValueError('请填写有效材料名称和子编号分隔符。')
    if number in OFFICIAL and not data['applicable']:
        raise ValueError('04 和 06-1 号正式材料必须归档。')
    settings = dict(name=name, separator=separator, signature=bool(data['signature']),
                    applicable=bool(data['applicable']), print=bool(data['print']))
    targets = [section]
    if data.get('assessmentScope'):
        assessment = section_info(db, section)['assessment']
        if not assessment:
            raise ValueError('请先设置考核类型。')
        db.execute('INSERT OR REPLACE INTO archive_assessment_rules VALUES(?,?,?)', (assessment,number,packed(settings)))
        targets = [r[0] for r in db.execute('SELECT s.id FROM sections s JOIN offerings o ON o.id=s.offering_id WHERE o.assessment=?', (assessment,))]
    db.executemany('INSERT OR REPLACE INTO archive_rules VALUES(?,?,?)', [(target, number, packed(settings)) for target in targets])


def unlink_file(db, section, number, item):
    db.execute('DELETE FROM archive_files WHERE id=?', (item['id'],))
    db.execute('INSERT OR IGNORE INTO archive_exclusions VALUES(?,?,?)', (section,number,item['path']))


def working_copy(db, section, number, source):
    folder = Path(section_info(db, section)['directory']) / '04 中间生成材料' / number
    target = folder / (uuid.uuid4().hex[:10] + '-' + source.name)
    docs.atomic_write(target, source.read_bytes())
    return target


def edit_file(ws, db, section, data, action):
    number = number_of(data)
    row = next((r for r in checklist(db, section)['rows'] if r['number']==number),None)
    if not row and number=='08' and action=='archive-link':
        row = rules(db,section)[number]
    if not row:
        raise ValueError('请核对归档编号。')
    if action == 'archive-resolve':
        if not data.get('file'):
            item = next((f for f in checklist(db,section)['pending'] if f['path']==data.get('path') and f['id'] is None),None)
            if not item or not row['applicable']:
                raise ValueError('请重新核对归档材料。')
            path = Path(item['path'])
            link(db,section,number,path,'原归档项目',check_file(path),row['print'])
            return
        item = db.execute('''SELECT f.* FROM archive_files f JOIN archive_pending_mapping p ON p.file_id=f.id
            WHERE f.section_id=? AND f.id=?''',(section,int(data['file']))).fetchone()
        if not item or not row['applicable']:
            raise ValueError('请选择当前班级适用的材料编号。')
        db.execute('UPDATE archive_files SET number=?,approved=0,signed=0 WHERE id=?',(number,item['id']))
        db.execute('DELETE FROM archive_pending_mapping WHERE file_id=?',(item['id'],))
    elif action == 'archive-link':
        path = path_input(data['path'])
        origin = data.get('origin', '教师补充')
        if origin not in ('教师补充', OFFICIAL.get(number)):
            raise ValueError('请确认文件来源。')
        if origin != '教师补充' and path.suffix.lower() != '.pdf':
            raise ValueError('教务正式文件必须为 PDF。')
        checksum = check_file(path)
        if origin != '教师补充' and (db.execute("SELECT 1 FROM archive_files WHERE origin LIKE '本地生成%' AND checksum=?", (checksum,)).fetchone()
                or (section_info(db,section)['directory'] and path.is_relative_to(Path(section_info(db,section)['directory'])/'04 中间生成材料'))):
            raise ValueError('本地生成件不能作为教务正式 PDF。')
        if data.get('replace'):
            old = next((f for f in row['files'] if f['path'] == data['replace']), None)
            if not old or old['current'] != data.get('replaceCurrent'):
                raise ValueError('原文件已变化，请刷新清单后重新选择。')
            if any(f['path'] == str(path) for f in row['files'] if f is not old):
                raise ValueError('该文件已关联，请选择其他文件。')
            if old['role'] in ('Excel', '正式PDF') and role(number, path, origin) != old['role']:
                raise ValueError('请使用相同类别的材料替换。')
            unlink_file(db, section, number, old)
        if path.is_relative_to((ws.directory / '预览缓存').resolve()):
            path = working_copy(db, section, number, path)
        link(db, section, number, path, origin, checksum, row['print'])
    else:
        item = next((f for f in row['files'] if f['path'] == data['path']), None)
        if not item or item['current'] != data['current']:
            raise ValueError('文件已改变，请刷新清单。')
        if action == 'archive-unlink':
            unlink_file(db, section, number, item)
        else:
            if not item['current']:
                raise ValueError('请先补齐可读取的文件。')
            link(db, section, number, Path(item['path']), item['origin'], item['current'],
                 bool(data['printing']), bool(data['approved']), bool(data['signed']))


def open_material(ws, db, section, item):
    source = Path(item['path']).resolve()
    if item['role'] == '正式PDF':
        copy = ws.directory / '预览缓存' / (uuid.uuid4().hex + source.suffix)
        docs.atomic_write(copy, source.read_bytes())
        return open_file(copy)
    protected = [docs.TEMPLATES, ws.directory / '归档模板库', ws.directory / '预览缓存']
    protected.extend(Path(row[0]) for row in db.execute('SELECT directory FROM archive_versions'))
    shared = item['origin'] in ('课程考核任务', '原归档项目') and item['number'] in ('02', '03', '09')
    shared = shared or db.execute('SELECT 1 FROM archive_files WHERE path=? AND section_id<>?',
                                  (item['path'], section)).fetchone()
    if shared or any(source.is_relative_to(folder.resolve()) for folder in protected):
        number = item['number']
        target = working_copy(db, section, number, source)
        unlink_file(db, section, number, item)
        link(db, section, number, target, item['origin'], item['current'], item['printing'],
             item['approved'], item['signed'])
        return open_file(target)
    return open_file(source)


def templates(ws, db):
    result = []
    for key, spec in docs.MANIFEST.items():
        number = '11' if key=='08' else key
        result.append(dict(id='school-'+number, number=number, name=MATERIALS[int(key)-1],
                           version=spec['version'], assessment='全部', source=spec['source_name'],
                           file_name=spec['file'], required_fields=list(material_fill.KEYS.get(key, ()))))
    for row in db.execute('SELECT t.*,coalesce(d.displayed_at,t.created_at) displayed_at FROM archive_templates t LEFT JOIN archive_template_dates d ON d.template_id=t.id ORDER BY t.id DESC'):
        item = dict(row)
        item['required_fields'] = json.loads(item['required_fields'])
        result.append(item)
    return result


def template_path(ws, item):
    if isinstance(item['id'], str):
        return docs.TEMPLATES / item['file_name']
    path = ws.directory / '归档模板库' / item['file_name']
    if digest(path) != item['checksum']:
        raise ValueError('模板内容已改变，请重新导入新版本。')
    return path


def add_template(ws, db, data):
    path = path_input(data['path'])
    if path.suffix.lower() not in TEMPLATES:
        raise ValueError('请导入 Word、Excel 或 PDF 模板。')
    number = number_of(data)
    name, version = data['name'].strip(), data['version'].strip()
    if not name or not version:
        raise ValueError('请填写模板名称和版本。')
    fields = list(dict.fromkeys(data.get('fields', [])))
    if any(key not in material_fill.LABELS for key in fields):
        raise ValueError('请检查模板必填字段。')
    checksum = check_file(path)
    filename = checksum + path.suffix.lower()
    destination = ws.directory / '归档模板库' / filename
    db.execute('INSERT INTO archive_templates(number,name,version,assessment,required_fields,source,file_name,checksum) VALUES(?,?,?,?,?,?,?,?)',
               (number, name, version, data.get('assessment') or '全部', packed(fields), str(path), filename, checksum))
    if not destination.exists():
        docs.atomic_write(destination, path.read_bytes())
    if digest(destination) != checksum:
        raise ValueError('模板复制校验失败。')


def library_item(ws, db, identifier):
    item = next((t for t in templates(ws, db) if str(t['id']) == str(identifier)), None)
    if not item or isinstance(item['id'], str):
        raise ValueError('找不到已导入的模板，请刷新模板库。')
    return item


def change_template(ws, db, action, data):
    db.execute('BEGIN IMMEDIATE')
    item = library_item(ws, db, data['template'])
    identifier = item['id']
    if action == 'archive-template-delete':
        if not data.get('confirmed'):
            raise ValueError('请确认删除模板。')
        filename = item['file_name']
        db.execute('DELETE FROM archive_templates WHERE id=?', (identifier,))
        used = db.execute("""SELECT 1 FROM archive_template_history WHERE file_name=?
            UNION SELECT 1 FROM archive_templates WHERE file_name=?
            UNION SELECT 1 FROM archive_files WHERE origin=? OR checksum=?""",
            (filename,filename,'本地生成 · '+item['name']+' '+item['version'],item['checksum'])).fetchone()
        if not used:
            path = template_path(ws, item)
            if path.parent != ws.directory / '归档模板库' or path.name != filename:
                raise ValueError('模板路径异常。')
            path.unlink()
        return templates(ws, db)
    number = number_of(data)
    name, version, source = (data[k].strip() for k in ('name','version','source'))
    fields = list(dict.fromkeys(data.get('fields', [])))
    if not all((name,version,source)) or any(k not in material_fill.LABELS for k in fields):
        raise ValueError('请核对名称、版本、来源及必填字段。')
    try:
        date = datetime.fromisoformat(data['displayed_at']).isoformat(' ', timespec='seconds')
    except ValueError:
        raise ValueError('请填写有效的日期和时间。')
    if db.execute('SELECT 1 FROM archive_templates WHERE number=? AND name=? AND version=? AND id<>?',
                  (number,name,version,identifier)).fetchone():
        raise ValueError('已有相同编号、名称和版本的模板。')
    db.execute('''UPDATE archive_templates SET number=?,name=?,version=?,source=?,assessment=?,required_fields=?
        WHERE id=?''', (number,name,version,source,data.get('assessment') or '全部',packed(fields),identifier))
    db.execute('INSERT OR REPLACE INTO archive_template_dates VALUES(?,?)',(identifier,date))
    return templates(ws, db)


def process_input(ws, db, data):
    if not data.get('template'):
        return data.get('path'), None
    item = library_item(ws,db,data['template'])
    return str(template_path(ws,item)), item


def fill_template(ws, db, info, item):
    source = template_path(ws, item)
    if item['assessment'] not in ('全部', info['assessment']):
        raise ValueError('模板不适用于当前课程考核类型。')
    _, values, _ = material_fill.context(db, info['id'])
    if item['id']=='school-07':
        return source.read_bytes(), source.suffix
    if item['id']=='school-11':
        return exam_record(db,info), source.suffix
    missing = [material_fill.LABELS[key] for key in item['required_fields'] if not values.get(key)]
    if missing:
        raise ValueError('请先补充必填信息：' + '、'.join(missing))
    number = item['number']
    if isinstance(item['id'], str):
        from . import cover_samples
        if number in material_fill.KEYS:
            sample = cover_samples.generate_for(db, info['id'], number)
            if sample:
                return sample[:2]
            return material_fill.generate(number, values), source.suffix
        return material_fill.fill_docx(source.read_bytes(), number, values), source.suffix
    payload = source.read_bytes()
    if source.suffix.lower() == '.pdf':
        import pymupdf
        changed = False
        with pymupdf.open(source) as document:
            for page in document:
                for widget in page.widgets():
                    if widget.field_type == pymupdf.PDF_WIDGET_TYPE_TEXT and widget.field_name in values:
                        widget.field_value = values[widget.field_name]
                        widget.update()
                        changed = True
            if changed:
                payload = document.tobytes()
    elif source.suffix.lower() == '.xlsx':
        from openpyxl import load_workbook
        book = load_workbook(BytesIO(payload))
        for sheet in book:
            for row in sheet:
                for cell in row:
                    if isinstance(cell.value, str) and cell.data_type == 's':
                        cell.value = substitute(cell.value, values)
        output = BytesIO()
        book.save(output)
        book.close()
        payload = output.getvalue()
    elif source.suffix.lower() == '.docx':
        output = BytesIO()
        with ZipFile(BytesIO(payload)) as old, ZipFile(output, 'w') as new:
            for entry in old.infolist():
                raw = old.read(entry)
                if entry.filename.startswith('word/') and entry.filename.endswith('.xml'):
                    xml = raw.decode('utf-8')
                    for key, value in values.items():
                        from xml.sax.saxutils import escape
                        xml = xml.replace('{{'+key+'}}', escape(value))
                    raw = xml.encode('utf-8')
                new.writestr(entry, raw)
        payload = output.getvalue()
    return payload, source.suffix


def substitute(text, values):
    for key, value in values.items():
        text = text.replace('{{'+key+'}}', value)
    return text


def exam_record(db, info):
    if not rules(db,info['id'])['11']['applicable']:
        raise ValueError('考场情况记录表仅适用于考查课程。')
    record, values, _ = material_fill.context(db,info['id'])
    if not record['enrolled']:
        raise ValueError('请先核对本班正式名册。')
    return material_fill.generate('08',values)


def generate(ws, db, info, data):
    section = info['id']
    kind = data['kind']
    item = None
    if kind in ('register', 'process', 'attendance'):
        number = {'register':'04', 'process':'05', 'attendance':'05-1'}[kind]
        if kind == 'process':
            source, item = process_input(ws,db,data)
            payload, name = process_register.export(ws,section,source,data.get('signature'),item,data.get('choices'))
        else:
            payload, name = grade_exports.export_grades(ws, section, kind)
    elif kind == 'assignment':
        number = '06'
        payload, name = grade_exports.export_assignment_summary(ws, section)
    elif kind == 'appraisal':
        number = '07'
        payload, name = grade_exports.export_appraisals(ws, int(data['task']), section)
    elif kind == 'exam-record':
        number = '11'
        payload = exam_record(db,info)
        name = name_segment(info['code']+'-'+info['course']+'-考场情况记录表')+'.docx'
    elif kind == 'quality':
        number = '06-1'
        payload, name = quality_reports.export_word(ws, section)
    elif kind == 'template':
        item = next((t for t in templates(ws, db) if str(t['id']) == str(data['template'])), None)
        if not item:
            raise ValueError('找不到模板。')
        number = item['number']
        if number == '05':
            raise ValueError('请从中间材料生成入口核对班级名单后填写过程表。')
        if number == '08' and '考场情况' in item['name']:
            number = '11'
        payload, suffix = fill_template(ws, db, info, item)
        name = name_segment(item['name']) + suffix
    else:
        raise ValueError('未知的材料类型。')
    labels = {'register':'成绩登记册','process':'过程性考核成绩','attendance':'上课点名册',
              'assignment':'平时作业点评','appraisal':'点评表 '+str(data.get('task','')),'quality':'质量分析','exam-record':'考场情况记录表'}
    origin = '本地生成 · ' + (item['name']+' '+item['version'] if kind == 'template' else labels[kind])
    if kind == 'appraisal':
        number = '06' if ws.task(db, int(data['task']))['kind']=='平时作业' else '07'
    rule = rules(db,section)[number]
    if number=='07' and (kind=='appraisal') != (rule['name']=='期末作业点评表'):
        raise ValueError('请按当前考核类型选择 07 号材料。')
    if number=='11' and not rule['applicable']:
        raise ValueError('考场情况记录表仅适用于考查课程。')
    folder = Path(info['directory']) / '04 中间生成材料' / number
    path = folder / (uuid.uuid4().hex[:10] + '-' + name)
    docs.atomic_write(path, payload)
    checksum = check_file(path)
    # Keep previous bytes as intermediate history, but avoid duplicate current versions.
    db.execute('DELETE FROM archive_files WHERE section_id=? AND number=? AND origin=? AND approved=0',
               (section,number,origin))
    if item and isinstance(item['id'],int):
        db.execute('INSERT INTO archive_template_history VALUES(?,?,?)',(str(path),item['file_name'],packed(item)))
    if kind == 'process' and data.get('path') and not item:
        source = ws.source(db,'归档模板',data['path'],info['offering_id'],section)
        db.execute('UPDATE sources SET label=? WHERE id=?', (process_register.TITLE+'.xlsx',source))
    if kind == 'template':
        for initial in legacy_files(db, info, number, rules(db, section)[number], set()):
            old = Path(initial['path'])
            if not initial['approved'] and old.is_file() and digest(old) == digest(template_path(ws, item)):
                db.execute('INSERT OR IGNORE INTO archive_exclusions VALUES(?,?,?)', (section,number,str(old)))
    link(db, section, number, path, origin, checksum, rules(db, section)[number]['print'])
    identifier = db.execute('SELECT id FROM archive_files WHERE section_id=? AND number=? AND path=?',
                            (section,number,str(path))).fetchone()[0]
    return {'path': str(path), 'number': number, 'download':identifier}


def publish(db, section, data):
    report = checklist(db, section)
    if data['signature'] != report['signature']:
        raise ValueError('材料已发生变化，请重新核对验收清单。')
    draft = bool(data.get('draft'))
    if not draft and report['pending']:
        raise ValueError('请先核对待确认的材料归属。')
    if not draft and not report['ready']:
        blocked = [row['number'] for row in report['rows'] if row['status'] not in ('已验收', '不适用')]
        raise ValueError('请先补齐并完成验收：' + '、'.join(blocked))
    info = report['section']
    root = path_input(data['path'], True)
    parent = root / name_segment(info['term']) / name_segment(f"{info['course']}－{info['code']} {info['name']}")
    parent.mkdir(parents=True, exist_ok=True)
    if not parent.resolve().is_relative_to(root):
        raise ValueError('目标目录指向所选位置之外。')
    version = max((item['version'] for item in report['history']), default=0) + 1
    base = '预归档草稿' if draft else '正式归档材料'
    destination = parent / base
    while destination.exists() or destination.is_symlink():
        destination = parent / f'{base} V{version:02}'
        if destination.exists() or destination.is_symlink():
            version += 1
    previous = data.get('update')
    if previous:
        if draft or not report['history'] or not data.get('confirmed'):
            raise ValueError('请确认要更新的正式版本。')
        record = next((item for item in report['history'] if item['id'] == previous and not item['draft']), None)
        if not record or Path(record['directory']).parent != parent:
            raise ValueError('只能更新当前教学班在此位置生成的正式版本。')
        destination = Path(record['directory'])
        if not destination.is_dir() or destination.is_symlink():
            raise ValueError('原正式目录不可用。')
        archived = parent / f'正式归档材料 V{record["version"]:02} 历史'
        if archived.exists():
            raise ValueError('历史目录已存在，请选择新建版本。')
    manifest = []
    with tempfile.TemporaryDirectory(dir=parent, prefix='.归档核对-') as temp:
        staged = Path(temp) / base
        staged.mkdir()
        for row in report['rows']:
            if not row['applicable']:
                continue
            for index, item in enumerate(row['files'], 1):
                if not item['current'] or (draft and item['issue'].startswith('文件重复')):
                    continue
                source = Path(item['path'])
                prefix = row['number']
                if len(row['files']) > 1:
                    prefix += row['separator'] + f'{index:02}'
                filename = f"{prefix} {row['name']}{source.suffix}"
                target = staged / filename
                shutil.copyfile(source, target)
                if digest(target) != item['current']:
                    raise ValueError(f'复制校验失败：{source.name}')
                manifest.append(dict(number=row['number'], filename=filename, origin=item['origin'],
                                     source=str(source), checksum=item['current'], printing=item['printing']))
        if not manifest:
            raise ValueError('没有可复制的材料。')
        if draft:
            (staged/'预归档草稿.txt').write_text('未完成正式验收\n' + '\n'.join(
                f"{row['number']} {row['status']} {'、'.join(row['missing'])}" for row in report['rows']), encoding='utf-8')
        if previous:
            if any(Path(item['source']).is_relative_to(destination) for item in manifest):
                raise ValueError('正式目录含有当前材料的来源，请新建版本。')
            for previous_file in record['manifest']:
                old = destination / previous_file['filename']
                if not old.is_file() or digest(old) != previous_file['checksum']:
                    raise ValueError('历史正式文件已改变，请新建版本。')
            destination.rename(archived)
        try:
            if previous:
                db.execute('UPDATE archive_versions SET directory=? WHERE id=?', (str(archived), previous))
            if destination.exists() or destination.is_symlink():
                raise ValueError('目标目录已存在，请重新生成。')
            staged.rename(destination)
            identifier = db.execute("""INSERT INTO archive_versions(section_id,version,directory,draft,manifest)
                VALUES(?,?,?,?,?) RETURNING id""", (section, version, str(destination), draft, packed(manifest))).fetchone()[0]
            db.commit()
        except BaseException:
            if not staged.exists() and destination.exists():
                destination.rename(staged)
            if previous:
                archived.rename(destination)
            raise
    return dict(id=identifier, directory=str(destination), version=version, draft=draft)


def print_output(ws, db, section, data):
    row = db.execute('SELECT * FROM archive_versions WHERE id=? AND section_id=? AND draft=0',
                     (data['version'], section)).fetchone()
    if not row:
        raise ValueError('请选择正式归档版本。')
    folder = Path(row['directory'])
    manifest = json.loads(row['manifest'])
    selected = set(data['selected'])
    files = [item for item in manifest if item['filename'] in selected]
    if not files or len(files) != len(selected):
        raise ValueError('请选择需要打印的文件。')
    for item in files:
        path = folder / item['filename']
        if not path.is_file() or digest(path) != item['checksum']:
            raise ValueError('正式归档文件缺失或已更改：' + item['filename'])
    output = folder.parent / f'打印准备 V{row["version"]:02}'
    output.mkdir(exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    target = output / f'打印清单-{stamp}.txt'
    target.write_text('\n'.join(item['filename'] for item in files), encoding='utf-8')
    skipped = []
    if data.get('merge'):
        import pymupdf
        with pymupdf.open() as merged:
            for item in files:
                path = folder / item['filename']
                if path.suffix.lower() != '.pdf':
                    skipped.append(path.name)
                    continue
                with pymupdf.open(path) as doc:
                    if doc.needs_pass or doc.is_repaired:
                        skipped.append(path.name)
                        continue
                    merged.insert_pdf(doc)
            if merged.page_count:
                merged.save(output / f'打印合并件-{stamp}.pdf')
    for item in manifest:
        item['printing'] = item['filename'] in selected
    db.execute('UPDATE archive_versions SET manifest=? WHERE id=?', (packed(manifest), row['id']))
    return {'directory': str(output), 'skipped': skipped}


def grade_status(ws, db, section):
    book, _ = grades.gradebook(ws, section)
    rows = book['rows']
    checksum = hashlib.sha256(packed([book['plan'], [row['entry'] for row in rows]]).encode()).hexdigest()
    saved = db.execute('SELECT checksum FROM archive_grade_checks WHERE section_id=?', (section,)).fetchone()
    missing = sum(row['total'] is None and not row['entry'][-1] for row in rows)
    values = [row['total'] for row in rows if row['total'] is not None]
    warnings = []
    if values:
        if sum(value>=90 for value in values)*5>len(values):
            warnings.append('优秀率超过 20%')
        if sum(value<60 for value in values)*5>len(values):
            warnings.append('不及格率超过 20%')
    return dict(confirmed=bool(saved and saved[0] == checksum), missing=missing, count=len(rows),
                checksum=checksum, warnings=warnings, final_task=book['finalTask']['id'] if book['finalTask'] else None)


def workflow(ws, db, section, report=None):
    info = section_info(db, section)
    status = grade_status(ws, db, section)
    count = status['count']
    tasks = db.execute('SELECT id,kind FROM tasks WHERE offering_id=?', (info['offering_id'],)).fetchall()
    scored = db.execute("""SELECT count(DISTINCT x.enrollment_id) FROM scores x JOIN tasks t ON t.id=x.task_id
        JOIN enrollments e ON e.id=x.enrollment_id WHERE e.section_id=? AND t.kind='期末作品'
        AND e.identity_status='confirmed' AND x.task_id=? AND e.id NOT IN (SELECT enrollment_id FROM roster_removed)""", (section,status["final_task"])).fetchone()[0]
    records = [dict(r) for r in db.execute("""SELECT kind,label,path,imported_at FROM sources
        WHERE section_id=? OR (section_id IS NULL AND offering_id=?) ORDER BY imported_at DESC""",
        (section, info['offering_id']))]
    kinds = {r['kind'] for r in records}
    prepared = {'学习通签到','学习通作业成绩','学生作业附件','教务系统成绩录入模板'} <= kinds and count
    problem = any(not Path(r['path']).exists() for r in records if Path(r['path']).is_absolute())
    report = report or checklist(db, section)
    generated = sum(any(f['origin'].startswith('本地生成') for f in row['files']) for row in report['rows'])
    approved = report['completed']
    required = report['required']
    latest = next((v for v in report['history'] if not v['draft']), None)
    snapshot = {(f['number'], f['source'], f['checksum']) for f in latest['manifest']} if latest else set()
    expected = {(row['number'], f['path'], f['current']) for row in report['rows'] if row['applicable'] for f in row['files']}
    published = report['ready'] and latest and snapshot == expected and Path(latest['directory']).is_dir()
    if published:
        try:
            published = all(check_file(Path(latest['directory'])/f['filename']) == f['checksum'] for f in latest['manifest'])
        except (OSError, ValueError, RuntimeError, BadZipFile, KeyError, ET.ParseError):
            published = False
    def stage(done, started, error=False):
        return '存在异常' if error else '已完成' if done else '进行中' if started else '待处理'
    stages = [
        stage(prepared, count or records, problem),
        stage(count and tasks and book_configured(db, info), count or tasks),
        stage(count and scored == count, scored) if any(t['kind']=='期末作品' for t in tasks) else '不适用',
        stage(status['confirmed'] and not status['missing'], scored or count and status['missing'] < count,
              bool(status['warnings']) and not status['confirmed']),
        stage(all(any(f['origin'].startswith('本地生成') for f in row['files']) for row in report['rows']
                  if row['number'] in ('04','05','05-1','06','06-1','07','11') and row['applicable']), generated),
        stage(published, approved or generated, any(f['issue'] and not f['issue'].startswith('待')
            for row in report['rows'] if row['applicable'] for f in row['files']))]
    for record in records:
        record['missing'] = Path(record['path']).is_absolute() and not Path(record['path']).exists()
    return dict(stages=stages, completed=approved, required=required, grade=status, sources=records)


def book_configured(db, info):
    return db.execute('SELECT 1 FROM plans p JOIN offerings o ON o.course_id=p.course_id WHERE o.id=?',
                      (info['offering_id'],)).fetchone() is not None


def action(ws, action, data):
    with ws.connect() as db:
        if action == 'archive-dashboard':
            result = {}
            for row in db.execute('SELECT s.id FROM sections s JOIN offerings o ON o.id=s.offering_id JOIN terms t ON t.id=o.term_id WHERE t.name=?', (data['term'],)):
                try:
                    result[row['id']] = workflow(ws, db, row['id'])
                except (OSError, ValueError, RuntimeError, BadZipFile) as error:
                    result[row['id']] = {'stages':['待处理']*5+['存在异常'], 'error':str(error)}
            return result
        if action == 'archive-templates':
            return templates(ws, db)
        if action == 'archive-template-preview':
            item = next((t for t in templates(ws,db) if str(t['id'])==str(data['template'])),None)
            if not item:
                raise ValueError('找不到模板。')
            path = template_path(ws,item)
            # Open a disposable copy so a native editor cannot change the template.
            copy = ws.directory / '预览缓存' / (uuid.uuid4().hex + path.suffix)
            docs.atomic_write(copy, path.read_bytes())
            return open_file(copy)
        if action in ('archive-template-edit','archive-template-delete'):
            return change_template(ws,db,action,data)
        if action == 'archive-template-add':
            db.execute('BEGIN IMMEDIATE')
            add_template(ws, db, data)
            return templates(ws, db)
        section = int(data['section'])
        info = section_info(db, section)
        if action == 'archive-process-preview':
            source, item = process_input(ws,db,data)
            return process_register.preview(ws,section,source,item)
        if action == 'archive-open':
            version = db.execute('SELECT * FROM archive_versions WHERE id=? AND section_id=?', (int(data['version']),section)).fetchone()
            if not version:
                raise ValueError('找不到归档版本。')
            from .server import open_local_folder
            folder = Path(version['directory'])
            if not data.get('filename'):
                return open_local_folder(folder)
            file = next((f for f in json.loads(version['manifest']) if f['filename']==data['filename']), None)
            if not file or digest(folder / file['filename']) != file['checksum']:
                raise ValueError('文件已发生变化。')
            return open_file(folder / file['filename'])
        if action == 'archive-preview':
            db.execute('BEGIN IMMEDIATE')
            item = next((f for row in checklist(db,section)['rows'] for f in row['files'] if f['path']==data['path']),None)
            if not item or not item['current']:
                raise ValueError('文件不可读取。')
            return open_material(ws, db, section, item)
        if action == 'archive-view':
            report = checklist(db, section)
            return {'report':report, 'workflow':workflow(ws, db, section, report)}
        if action == 'archive-checklist':
            return checklist(db, section)
        if action == 'archive-workflow':
            return workflow(ws, db, section)
        db.execute('BEGIN IMMEDIATE')
        if action == 'archive-grade-confirm':
            status = grade_status(ws, db, section)
            if status['missing'] or not status['count'] or status['checksum'] != data['checksum']:
                raise ValueError('成绩不完整或已改变，请先核对。')
            db.execute('INSERT OR REPLACE INTO archive_grade_checks VALUES(?,?)', (section, status['checksum']))
            return {'confirmed': True}
        if not info['project'] and action == 'archive-generate':
            ws.create_project(db,section)
            info = section_info(db,section)
        if not info['project']:
            raise ValueError('请先创建归档项目。')
        if action == 'archive-generate':
            return generate(ws, db, info, data)
        if action == 'archive-publish':
            return publish(db, section, data)
        if action == 'archive-print':
            return print_output(ws, db, section, data)
        if action == 'archive-rule':
            configure(db, section, data)
        elif action in ('archive-link', 'archive-review', 'archive-unlink', 'archive-resolve'):
            edit_file(ws, db, section, data, action)
        else:
            raise ValueError('未知归档操作。')
        return checklist(db, section)


def open_file(path):
    import os
    import subprocess
    import sys
    if path.suffix.lower() not in docs.ALLOWED_UPLOADS | {'.mp4','.mov','.m4v','.webm'}:
        raise ValueError('该文件类型请在文件管理器中检查。')
    if sys.platform == 'win32':
        os.startfile(path)
    else:
        subprocess.run(['open' if sys.platform == 'darwin' else 'xdg-open', str(path)], check=True, timeout=15)
    return {'path':str(path)}
