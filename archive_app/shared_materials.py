"""Course-scoped materials and lossless adoption of legacy class copies."""
import hashlib
import json
import uuid
from pathlib import Path

from . import material_documents as md
from .workspace import packed

NUMBERS = {'02','03'}


def candidates(db, offering, number):
    result = []
    for row in db.execute('''SELECT p.id,s.code,s.name FROM projects p JOIN sections s ON s.id=p.section_id
        WHERE s.offering_id=? ORDER BY p.id''',(offering,)):
        info = md.legacy_info(db, row['id'], number)
        path = md.path_for(info)
        if path and path.is_file():
            result.append({'project':row['id'],'label':row['code']+' '+row['name'], 'name':path.name,
                           'fingerprint':md.digest(path),'status':info['status'],'note':info['note'], '_path':path})
    return result


def revision(items):
    return hashlib.sha256(packed([{k:v for k,v in x.items() if k!='_path'} for x in items]).encode()).hexdigest()


def public_candidates(items):
    return [{k:v for k,v in x.items() if k!='_path'} for x in items]


def adopt(db, row, items, selected=None):
    number = row['number']
    original = md.TEMPLATES/md.MANIFEST[number]['file']
    payload = selected['_path'].read_bytes() if selected else original.read_bytes()
    if selected and hashlib.sha256(payload).hexdigest() != selected['fingerprint']:
        raise ValueError('候选文件已修改，请重新加载后选择。')
    name = selected['name'] if selected else number+'.'+row['title']+original.suffix
    folder = Path(row['directory'])/(number+' '+row['title'])
    path = folder/name
    created = []
    previous = path.read_bytes() if path.is_file() else None
    try:
        seen = set()
        for candidate in items:
            if candidate['fingerprint'] in seen:
                continue
            seen.add(candidate['fingerprint'])
            content = candidate['_path'].read_bytes()
            if hashlib.sha256(content).hexdigest() != candidate['fingerprint']:
                raise ValueError('候选文件已修改，请重新加载后选择。')
            snapshot = folder/'.历史版本'/(uuid.uuid4().hex+'-'+candidate['name'])
            md.atomic_write(snapshot, content)
            created.append(snapshot)
            db.execute('INSERT INTO course_material_versions(offering_id,number,path,label) VALUES(?,?,?,?)',
                       (row['offering_id'],number,str(snapshot.relative_to(Path(row['directory']))),candidate['label']+' · '+candidate['name']))
        md.atomic_write(path,payload)
        statuses = {item['status'] for item in items}
        status = selected['status'] if selected and (row.get('explicit') or len(statuses)==1) else '待准备'
        db.execute('''UPDATE course_material_documents SET current_path=?,checksum=?,status=?,note=?,updated_at=CURRENT_TIMESTAMP
            WHERE offering_id=? AND number=?''', (str(path.relative_to(Path(row['directory']))),md.digest(path),status,
            selected['note'] if selected else '',row['offering_id'],number))
    except BaseException:
        for snapshot in created:
            snapshot.unlink(missing_ok=True)
        if previous is None:
            path.unlink(missing_ok=True)
        else:
            md.atomic_write(path,previous)
        raise


def prepare(db, project, number):
    info = md.legacy_info(db,project,number)
    if db.execute('SELECT 1 FROM course_material_documents WHERE offering_id=? AND number=?',(info['offering_id'],number)).fetchone():
        return
    directory = Path(info['directory']).parent/'00 课程共用材料'
    (directory/(number+' '+info['title'])).mkdir(parents=True,exist_ok=True)
    db.execute('''INSERT INTO course_material_documents(offering_id,number,directory,template_version) VALUES(?,?,?,?)''',
               (info['offering_id'],number,str(directory),md.MANIFEST[number]['version']))
    items = candidates(db,info['offering_id'],number)
    template_hash = md.digest(md.TEMPLATES/md.MANIFEST[number]['file'])
    edited = [c for c in items if c['fingerprint']!=template_hash]
    distinct = {c['fingerprint'] for c in edited}
    if len(distinct)>1:
        return
    selected = (edited or items or [None])[0]
    adopt(db,{**info,'directory':str(directory)},items,selected)


def choose(ws, data):
    project,number=int(data['project']),str(data['number'])
    if number not in NUMBERS:
        raise ValueError('此材料不是课程共用文件。')
    with md.LOCK,ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        info = md.material_info(db,project,number)
        if info['scope']!='course' or info['current_path']:
            raise ValueError('课程共用文件已确定，请刷新后查看当前版本。')
        items = candidates(db,info['offering_id'],number)
        if revision(items)!=data.get('revision'):
            raise ValueError('候选文件发生变化，请重新加载后选择。')
        chosen = next((c for c in items if c['project']==int(data['source_project'])),None)
        if chosen is None:
            raise ValueError('请选择已有文件。')
        adopt(db,{**info,'explicit':True},items,chosen)
    return md.read_form(ws,project,number)
