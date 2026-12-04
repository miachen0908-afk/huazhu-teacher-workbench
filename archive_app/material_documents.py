"""Per-class Word forms, current files and durable version snapshots."""
import base64
import hashlib
import json
import os
import tempfile
import threading
import uuid
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile
from xml.etree import ElementTree as ET

from .workspace import packed, name_segment

TEMPLATES = Path(__file__).with_name('templates')
MANIFEST = json.loads((TEMPLATES / 'manifest.json').read_text())
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
LOCK = threading.RLock()
ALLOWED_UPLOADS = {'.doc', '.docx', '.pdf', '.xls', '.xlsx', '.csv', '.txt', '.png', '.jpg', '.jpeg', '.zip'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ''


def word_content(payload):
    try:
        with ZipFile(BytesIO(payload)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 64 * 1024 * 1024:
                raise ValueError('Word 文件解压后过大。')
            xml = archive.read('word/document.xml')
        # Retain namespace prefixes required by mc:Ignorable in Office documents.
        for _, (prefix, uri) in ET.iterparse(BytesIO(xml), events=['start-ns']):
            if not prefix.startswith('ns'):
                ET.register_namespace(prefix, uri)
        return ET.fromstring(xml)
    except (BadZipFile, KeyError, ET.ParseError) as error:
        raise ValueError('无法读取 Word 文档，请检查文件是否完整。') from error


def legacy_info(db, project, number):
    row = db.execute('''SELECT m.*,p.directory,s.offering_id,s.id section_id,d.current_path,d.checksum,d.template_version,d.fields
        FROM materials m JOIN projects p ON p.id=m.project_id JOIN sections s ON s.id=p.section_id
        LEFT JOIN material_documents d ON d.project_id=m.project_id AND d.number=m.number
        WHERE m.project_id=? AND m.number=?''', (project, number)).fetchone()
    if not row:
        raise ValueError('找不到该项归档材料。')
    return {**dict(row),'scope':'class'}


def material_info(db, project, number):
    info = legacy_info(db,project,number)
    if number in ('02','03'):
        shared = db.execute('SELECT * FROM course_material_documents WHERE offering_id=? AND number=?',
                            (info['offering_id'],number)).fetchone()
        if shared:
            info.update(dict(shared))
            info.update(scope='course',fields='{}')
    return info


def add_version(db, info, path, label):
    if info['scope']=='course':
        db.execute('INSERT INTO course_material_versions(offering_id,number,path,label) VALUES(?,?,?,?)',
                   (info['offering_id'],info['number'],path,label))
    else:
        db.execute('INSERT INTO material_versions(project_id,number,path,label) VALUES(?,?,?,?)',
                   (info['project_id'],info['number'],path,label))


def folder_for(info):
    base = Path(info['directory']).resolve()
    folder = (base if info.get('scope')=='course' else base/'03 正式归档材料') / (info['number']+' '+info['title'])
    if not folder.resolve().is_relative_to(base):
        raise ValueError('材料目录指向归档项目之外。')
    return folder


def visible_file(path, folder):
    return path.is_file() and not any(part.startswith(('.', '~$')) for part in path.relative_to(folder).parts)


def path_for(info):
    if info.get('scope')=='course' and not info['current_path']:
        return None
    if info['current_path']:
        path = Path(info['directory']) / info['current_path']
        if not path.resolve().is_relative_to(folder_for(info).resolve()):
            raise ValueError('当前文件指向材料目录之外。')
        return path
    folder = folder_for(info)
    files = sorted(p for p in folder.rglob('*') if visible_file(p, folder))
    path = files[0] if files else None
    if path and not path.resolve().is_relative_to(folder.resolve()):
        raise ValueError('文件指向材料目录之外，请将文件副本放入归档目录。')
    return path


def current_file(ws, project, number):
    with ws.connect() as db:
        info = material_info(db, project, number)
        path = path_for(info)
    if not path or not path.is_file():
        raise ValueError('当前文件不存在，请上传替换文件或检查归档位置。')
    return path


def atomic_write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.material-', delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            staged.unlink(missing_ok=True)
            raise
    try:
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def prepare_project(ws, db, project):
    count = 0
    for number, template in MANIFEST.items():
        if number in ('02','03'):
            from . import shared_materials
            shared_materials.prepare(db,project,number)
            continue
        info = material_info(db, project, number)
        if info['current_path']:
            continue
        path = path_for(info)
        fields = {}
        if path is None:
            original = TEMPLATES / template['file']
            path = folder_for(info) / (number+'.'+info['title']+original.suffix)
            payload = original.read_bytes()
            if number in ('01','08'):
                from . import material_fill
                _, values, _ = material_fill.context(db,info['section_id'])
                from . import cover_samples
                sample = None
                try:
                    sample=cover_samples.generate_for(db,info['section_id'],number)
                except ValueError as error:
                    db.execute('UPDATE materials SET note=? WHERE project_id=? AND number=?',
                               (('课程封面样本需核对：' if number=='01' else '课程考场表样本需核对：')+str(error)+' 暂保留原始空白材料。',project,number))
                    sample='needs_review'
                if isinstance(sample,tuple):
                    payload,suffix,fields=sample
                    path=path.with_suffix(suffix)
                elif sample!='needs_review':
                    payload=material_fill.generate(number,values)
                    fields={key:values[key] for key in material_fill.KEYS[number]}

            atomic_write(path, payload)
            count += 1
        db.execute('''INSERT INTO material_documents(project_id,number,current_path,template_version,fields,checksum)
            VALUES(?,?,?,?,?,?)''', (project, number, str(path.relative_to(Path(info['directory']))), (material_fill.VERSION if fields else template['version']), packed(fields), digest(path)))
        if fields:
            db.execute('INSERT INTO material_autofill(project_id,number,checksum,values_json) VALUES(?,?,?,?)',
                       (project,number,digest(path),packed(fields)))
    return {'prepared': count}


def prepare(ws, project):
    restore_original_templates(ws, project)
    with LOCK, ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        return prepare_project(ws, db, project)


def read_form(ws, project, number):
    with LOCK, ws.connect() as db:
        info = material_info(db, project, number)
        path = path_for(info)
        fingerprint = digest(path) if path else ''
        if info['scope']=='course':
            from . import shared_materials
            versions = [dict(r) for r in db.execute('SELECT id,label,created_at FROM course_material_versions WHERE offering_id=? AND number=? ORDER BY id DESC',(info['offering_id'],number))]
            choices = shared_materials.candidates(db,info['offering_id'],number) if not info['current_path'] else []
        else:
            versions = [dict(r) for r in db.execute('SELECT id,label,created_at FROM material_versions WHERE project_id=? AND number=? ORDER BY id DESC',(project,number))]
            choices = []
        warnings = []
        if number in ('01','08'):
            from .material_fill import context
            _, _, warnings = context(db,info['section_id'])
        return {'project': project, 'number': number, 'title': info['title'], 'status': info['status'],
                'name': path.name if path else '', 'fingerprint': fingerprint, 'fields': [], 'values': {},
                'suggestions': {}, 'warnings': warnings, 'externalChanged': bool(fingerprint and info['checksum'] and fingerprint != info['checksum']),
                'versions': versions, 'missing': not fingerprint, 'shared':number in ('02','03'),
                'needsChoice':info['scope']=='course' and not info['current_path'], 'candidates':shared_materials.public_candidates(choices) if choices else [],
                'choiceRevision':shared_materials.revision(choices) if choices else ''}



def save_file(ws, project, number, fingerprint, fields=None, complete=False, upload=None, generated=None):
    """Write file first, then commit pointer/status. Roll back bytes if DB commit fails."""
    if fields:
        raise ValueError('请在 Office/WPS 中编辑并保存文档。')
    backups = []
    destination = None
    original_bytes = None
    written = False
    with LOCK:
        try:
            with ws.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                info = material_info(db, project, number)
                current = path_for(info)
                current_hash = digest(current) if current else ''
                if not isinstance(fingerprint, str) or current_hash != fingerprint:
                    raise ValueError('文件已在外部修改。已保留填写内容，请先重新加载最新文件，再核对后保存。')
                if upload:
                    name, payload = upload
                    destination = folder_for(info) / name
                else:
                    if not current_hash:
                        raise ValueError('当前文件不存在，请先上传替换文件。')
                    destination = current
                    payload = current.read_bytes()
                if destination.is_symlink():
                    raise ValueError('当前目标为文件链接，请先替换为独立文件副本。')
                if info['scope']=='course' and not current_hash:
                    from . import shared_materials
                    seen = set()
                    for candidate in shared_materials.candidates(db,info['offering_id'],number):
                        if candidate['fingerprint'] in seen:
                            continue
                        seen.add(candidate['fingerprint'])
                        content=candidate['_path'].read_bytes()
                        if hashlib.sha256(content).hexdigest()!=candidate['fingerprint']:
                            raise ValueError('旧版本文件已修改，请重新加载后上传。')
                        backup=folder_for(info)/'.历史版本'/(uuid.uuid4().hex+'-'+candidate['name'])
                        backups.append(backup)
                        atomic_write(backup,content)
                        add_version(db,info,str(backup.relative_to(Path(info['directory']))),candidate['label']+' · '+candidate['name'])
                if current_hash:
                    backup = folder_for(info) / '.历史版本' / (uuid.uuid4().hex+'-'+current.name)
                    backups.append(backup)
                    atomic_write(backup, current.read_bytes())
                    add_version(db,info,str(backup.relative_to(Path(info['directory']))),current.name)
                if destination != current and destination.is_file():
                    backup = folder_for(info) / '.历史版本' / (uuid.uuid4().hex+'-'+destination.name)
                    backups.append(backup)
                    atomic_write(backup, destination.read_bytes())
                    add_version(db,info,str(backup.relative_to(Path(info['directory']))),destination.name)
                original_bytes = destination.read_bytes() if destination.is_file() else None
                # Detect an external writer during generation, before replacing any content.
                if current and digest(current) != current_hash:
                    raise ValueError('文件刚刚在外部修改，请先重新加载。填写内容已保留。')
                atomic_write(destination, payload)
                written = True
                new_hash = hashlib.sha256(payload).hexdigest()
                relative = str(destination.relative_to(Path(info['directory'])))
                if info['scope']=='course':
                    db.execute('UPDATE course_material_documents SET current_path=?,checksum=?,updated_at=CURRENT_TIMESTAMP WHERE offering_id=? AND number=?',
                               (relative,new_hash,info['offering_id'],number))
                else:
                    from .material_fill import VERSION
                    db.execute('''INSERT INTO material_documents(project_id,number,current_path,template_version,fields,checksum)
                        VALUES(?,?,?,?,?,?) ON CONFLICT(project_id,number) DO UPDATE SET current_path=excluded.current_path,
                        fields=excluded.fields,checksum=excluded.checksum,template_version=excluded.template_version,updated_at=CURRENT_TIMESTAMP''',
                        (project,number,relative,VERSION if generated is not None else info['template_version'] or '',
                         packed(generated if generated is not None else json.loads(info['fields'] or '{}') if not upload else {}),new_hash))
                    if generated is not None:
                        db.execute('''INSERT INTO material_autofill(project_id,number,checksum,values_json) VALUES(?,?,?,?)
                            ON CONFLICT(project_id,number) DO UPDATE SET checksum=excluded.checksum,values_json=excluded.values_json''',
                            (project,number,new_hash,packed(generated)))
                    elif upload:
                        db.execute('DELETE FROM material_autofill WHERE project_id=? AND number=?',(project,number))
                if upload or complete:
                    if generated and (generated.get('_cover_sample') or generated.get('_exam_sample')) and info['note'].startswith(('课程封面样本需核对：','课程考场表样本需核对：')):
                        info['note']=''
                    set_status(db,project,number,'待准备' if upload else '已完成',info['note'])

        except BaseException:
            if written:
                if original_bytes is None:
                    destination.unlink(missing_ok=True)
                else:
                    atomic_write(destination, original_bytes)
            for backup in backups:
                backup.unlink(missing_ok=True)
            raise
    return read_form(ws, project, number)


def set_status(db, project, number, status, note):
    info=material_info(db,project,number)
    if info['scope']=='course':
        db.execute('UPDATE course_material_documents SET status=?,note=? WHERE offering_id=? AND number=?',
                   (status,note,info['offering_id'],number))
    else:
        db.execute('UPDATE materials SET status=?,note=? WHERE project_id=? AND number=?',(status,note,project,number))


def material_folder(ws,project,number):
    with ws.connect() as db:
        return folder_for(material_info(db,project,number))


def describe(db,project,number):
    info=material_info(db,project,number)
    path=path_for(info)
    exists=bool(path and path.is_file())
    folder=folder_for(info)
    files=sorted(str(p.relative_to(folder)) for p in folder.rglob('*') if visible_file(p,folder))
    managed=info['current_path'] is not None
    return {'status':info['status'],'note':info['note'],'files':files,'current':path.name if path else '',
            'effective':'已生成' if exists and not managed and info['status']=='待准备' else info['status'],
            'missing':not exists and bool(managed or info['status'] in ('已完成','已归档','已生成','待审核','待签字')),
            'shared':number in ('02','03'),'needsChoice':info['scope']=='course' and not info['current_path']}


def restore_original_templates(ws, project):
    restored = 0
    with LOCK:
        with ws.connect() as db:
            candidates = [dict(row) for row in db.execute('''SELECT d.number,d.checksum,m.status FROM material_documents d
                JOIN materials m ON m.project_id=d.project_id AND m.number=d.number
                WHERE d.project_id=? AND d.template_version='2026-12-02.1'
                AND d.fields<>'{}'
                AND NOT EXISTS (SELECT 1 FROM material_versions v WHERE v.project_id=d.project_id AND v.number=d.number)''',
                (project,))]
        for record in candidates:
            template = MANIFEST.get(record['number'])
            if not template or record['status'] != '待准备':
                continue
            try:
                path = current_file(ws, project, record['number'])
            except ValueError:
                continue
            if digest(path) != record['checksum']:
                continue
            original = TEMPLATES / template['file']
            name = path.stem + original.suffix
            save_file(ws, project, record['number'], record['checksum'], upload=(name, original.read_bytes()))
            with ws.connect() as db:
                db.execute('UPDATE material_documents SET template_version=? WHERE project_id=? AND number=?',
                           (template['version'], project, record['number']))
            restored += 1
    return restored


def action(ws, kind, data):
    project, number = int(data['project']), str(data.get('number', ''))
    if kind == 'material-prepare':
        return prepare(ws, project)
    if kind == 'material-save':
        if not isinstance(data.get('complete', False), bool):
            raise ValueError('完成状态无效。')
        return save_file(ws, project, number, data.get('fingerprint'), data.get('fields'), data.get('complete', False))
    if kind == 'material-upload':
        name = str(data.get('name', ''))
        if Path(name).name != name or not name or name.startswith('~$') or Path(name).suffix.lower() not in ALLOWED_UPLOADS:
            raise ValueError('请上传 Word、PDF、Excel、图片、文本或 ZIP 归档文件。')
        name = name_segment(Path(name).stem) + Path(name).suffix.lower()
        try:
            payload = base64.b64decode(data['content'], validate=True)
        except (ValueError, TypeError) as error:
            raise ValueError('上传文件无效。') from error
        if not payload or len(payload) > 16 * 1024 * 1024:
            raise ValueError('文件为空或超过 16 MB。')
        if name.endswith('.docx'):
            word_content(payload)
        return save_file(ws, project, number, data.get('fingerprint'), upload=(name, payload))
    raise ValueError('功能不存在。')
