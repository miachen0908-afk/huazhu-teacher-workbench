"""Shared routing for original teaching files. Originals are never overwritten."""
import hashlib
import json
import os
import shutil
import threading
from datetime import datetime
from pathlib import Path
from uuid import uuid4

KINDS = {'schedule':'学期课表','students':'学生名单','attendance':'考勤记录','assignments':'平时成绩'}
OPERATIONS = {'export-schedule':'schedule','export-students':'students',
              'export-attendance':'attendance','export-assignments':'assignments'}
LOCK = threading.RLock()


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def contained(base, relative):
    base = Path(base).resolve()
    result = (base / relative).resolve()
    if not result.is_relative_to(base):
        raise ValueError('原始资料路径指向归档目录之外。')
    return result


def folder(ws, db, kind, section=None, term='', create=False):
    from .workspace import name_segment
    if kind not in KINDS:
        raise ValueError('请选择有效的原始资料类型。')
    if section:
        row = db.execute('''SELECT p.id,p.directory,t.name term FROM projects p JOIN sections s ON s.id=p.section_id
            JOIN offerings o ON o.id=s.offering_id JOIN terms t ON t.id=o.term_id
            WHERE s.id=? AND NOT EXISTS(SELECT 1 FROM archive_removed_projects r WHERE r.project_id=p.id)''',(section,)).fetchone()
        if not row:
            raise ValueError('请先为该教学班建立归档项目；已移除的项目不会自动恢复。')
        if term and row['term']!=term:
            raise ValueError('学期与教学班不一致。')
        base = Path(row['directory'])
        if not base.is_dir():
            raise ValueError('班级归档位置不可用，请检查磁盘或归档设置。')
        owner = {'project_id':row['id'],'root_id':None}
        relative = Path('01 原始资料') / KINDS[kind]
    else:
        if kind!='schedule' or not str(term).strip():
            raise ValueError('尚不能确认学期或教学班，请核对归属。')
        root = db.execute('SELECT * FROM raw_material_roots WHERE term=?',(term,)).fetchone()
        if root:
            base = Path(root['directory'])
            if not base.is_dir():
                raise ValueError('学期共用归档位置不可用，请检查磁盘或归档设置。')
        else:
            archive = ws.archive_location(db)
            if create and archive!=ws.default_archive and not archive.is_dir():
                raise ValueError('归档总目录不可用，请检查磁盘或归档设置。')
            base = archive / name_segment(term) / '00 学期共用原始资料'
            if create:
                base.mkdir(parents=True,exist_ok=True)
                identifier = db.execute('INSERT INTO raw_material_roots(term,directory) VALUES(?,?) RETURNING id',
                                        (term,str(base))).fetchone()[0]
                root = {'id':identifier}
        owner = {'project_id':None,'root_id':root['id'] if root else None}
        relative = Path(KINDS[kind])
    destination = contained(base,relative)
    if create:
        destination.mkdir(parents=True,exist_ok=True)
    return destination,Path(base),relative,owner


def location(ws,kind,section=None,term='',create=False):
    with LOCK,ws.connect() as db:
        if create: db.execute('BEGIN IMMEDIATE')
        if kind=='schedule' and not section and not term:
            root=ws.archive_location(db)
            if create and root!=ws.default_archive and not root.is_dir(): raise ValueError('归档总目录不可用。')
            target=contained(root,Path('00 待核对原始资料')/'学期课表')
            if create: target.mkdir(parents=True,exist_ok=True)
        else:
            target,_,_,_=folder(ws,db,kind,section,term,create)
    initial=target
    while not initial.is_dir() and initial!=initial.parent:
        initial=initial.parent
    return {'directory':str(target),'initial':str(initial),'kind':kind}


def resolve(db, raw):
    if raw['project_id']:
        row=db.execute('SELECT directory FROM projects WHERE id=?',(raw['project_id'],)).fetchone()
    else:
        row=db.execute('SELECT directory FROM raw_material_roots WHERE id=?',(raw['root_id'],)).fetchone()
    if not row:
        raise ValueError('原始资料归档位置记录不存在。')
    return contained(row['directory'],raw['relative_path'])


def save(ws,source,kind,section=None,term='',name=None,db=None):
    if db is None:
        with LOCK,ws.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            return save(ws,source,kind,section,term,name,connection)
    from .workspace import name_segment
    source=Path(source)
    checksum=digest(source)
    original=Path(name or source.name).name
    destination,base,relative,owner=folder(ws,db,kind,section,term,True)
    rows=db.execute('''SELECT * FROM raw_material_files WHERE project_id IS ? AND root_id IS ?
        AND kind=? AND original_name=? AND checksum=?''',
        (owner['project_id'],owner['root_id'],kind,original,checksum)).fetchall()
    for row in rows:
        path=resolve(db,row)
        if path.is_file() and digest(path)==checksum:
            return dict(row)
    basename=name_segment(Path(original).stem)+(Path(original).suffix[:16])
    target=contained(destination,basename)
    if target.is_file() and digest(target)==checksum:
        pass
    else:
        if target.exists():
            target=destination/(Path(basename).stem+'_'+datetime.now().strftime('%Y%m%d-%H%M%S')+'_'+uuid4().hex[:6]+Path(basename).suffix)
        staged=destination/('.raw-'+uuid4().hex)
        try:
            with source.open('rb') as incoming,staged.open('xb') as outgoing:
                shutil.copyfileobj(incoming,outgoing)
                outgoing.flush();os.fsync(outgoing.fileno())
            if digest(staged)!=checksum:
                raise ValueError('原始文件复制校验失败。')
            # Exclusive publication also prevents concurrent downloads replacing a version.
            try:
                os.link(staged,target)
            except FileExistsError:
                raise
            except OSError:
                # External disks may not support hard links. Still publish exclusively.
                created=False
                try:
                    with target.open('xb') as outgoing:
                        created=True
                        with staged.open('rb') as incoming: shutil.copyfileobj(incoming,outgoing)
                        outgoing.flush();os.fsync(outgoing.fileno())
                    if digest(target)!=checksum: raise ValueError('原始文件复制校验失败。')
                except BaseException:
                    if created: target.unlink(missing_ok=True)
                    raise
        finally:
            staged.unlink(missing_ok=True)
    identifier=db.execute('''INSERT INTO raw_material_files(project_id,root_id,kind,relative_path,original_name,checksum)
        VALUES(?,?,?,?,?,?) RETURNING id''',
        (owner['project_id'],owner['root_id'],kind,str(target.relative_to(base.resolve())),original,checksum)).fetchone()[0]
    return dict(db.execute('SELECT * FROM raw_material_files WHERE id=?',(identifier,)).fetchone())


def staging_file(ws,row):
    return contained(ws.directory/'平台下载',str(Path(row['relative_path']).relative_to('平台下载')))


def archive_download(ws,identifier,kind,section=None,term=''):
    with LOCK,ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT * FROM platform_downloads WHERE id=?',(identifier,)).fetchone()
        if not row:
            raise ValueError('下载记录不存在。')
        try:
            source=staging_file(ws,row)
            if digest(source)!=row['checksum']:
                raise ValueError('暂存文件已变化，请重新下载或核对原文件。')
            saved=save(ws,source,kind,section,term,row['original_name'],db)
            db.execute('INSERT OR IGNORE INTO raw_download_files VALUES(?,?)',(identifier,saved['id']))
            status,note='archived','已保存到归档原始资料。'
        except (OSError,ValueError) as error:
            status,note='pending','下载成功、归档未完成：'+str(error)
        db.execute('''INSERT INTO raw_download_context VALUES(?,?,?,?,?,?) ON CONFLICT(download_id)
            DO UPDATE SET kind=excluded.kind,term=excluded.term,section_id=excluded.section_id,status=excluded.status,note=excluded.note''',
            (identifier,kind,term,section,status,note))
    return {'status':status,'message':note}


def describe(db,row):
    context=db.execute('SELECT * FROM raw_download_context WHERE download_id=?',(row['id'],)).fetchone()
    files=db.execute('''SELECT f.* FROM raw_material_files f JOIN raw_download_files l ON l.raw_id=f.id
        WHERE l.download_id=? ORDER BY f.id''',(row['id'],)).fetchall()
    locations=[]
    for file in files:
        path=resolve(db,file)
        locations.append({'id':file['id'],'path':str(path),'exists':path.is_file(),'kind':KINDS[file['kind']]})
    section=db.execute('SELECT code,name FROM sections WHERE id=?',(context['section_id'],)).fetchone() if context and context['section_id'] else None
    missing=context and context['status']=='archived' and not any(item['exists'] for item in locations)
    return {'locations':locations,'archiveStatus':'pending' if missing else context['status'] if context else 'unassigned',
            'archiveNote':'归档副本缺失，请重试归档；原下载仍保留。' if missing else context['note'] if context else '待核对文件归属',
            'kind':'课程统计压缩包' if context and context['status']=='course_package' else KINDS.get(context['kind'],'待核对') if context else '待核对',
            'section':(section['code']+' '+section['name']) if section else context['term'] if context else ''}


def import_download_location(ws, kind, section=None, term=''):
    """Resolve a download for the current import without changing its attribution."""
    if kind not in KINDS:
        raise ValueError('请选择有效的原始资料类型。')
    platform = 'academic' if kind == 'schedule' else 'chaoxing'
    if kind == 'schedule':
        section = None
        term = str(term or '').strip()
    elif section:
        section = int(section)
    with ws.connect() as db:
        if section or (kind == 'schedule' and term):
            records = db.execute('''SELECT d.* FROM platform_downloads d
                JOIN raw_download_context c ON c.download_id=d.id
                WHERE c.kind=? AND c.status IN ('archived','pending')
                AND ((?='schedule' AND c.term=? AND c.section_id IS NULL)
                    OR (?<>'schedule' AND c.section_id=?))
                ORDER BY d.created_at DESC,d.id DESC''', (kind,kind,term,kind,section))
            for record in records:
                copies = db.execute('''SELECT f.* FROM raw_download_files l
                    JOIN raw_material_files f ON f.id=l.raw_id
                    LEFT JOIN projects p ON p.id=f.project_id
                    LEFT JOIN raw_material_roots r ON r.id=f.root_id
                    WHERE l.download_id=? AND f.kind=? AND f.checksum=?
                    AND ((?='schedule' AND r.term=?) OR (?<>'schedule' AND p.section_id=?
                        AND NOT EXISTS (SELECT 1 FROM archive_removed_projects a WHERE a.project_id=p.id)))
                    ORDER BY f.id DESC''',
                    (record['id'],kind,record['checksum'],kind,term,kind,section))
                for copy in copies:
                    try:
                        path = resolve(db,copy)
                        if path.is_file():
                            return path
                    except (OSError,ValueError):
                        continue
                try:
                    path = staging_file(ws,record)
                    if path.is_file() and path.is_relative_to(ws.directory.resolve() / '平台下载' / record['platform']):
                        return path
                except (OSError,ValueError):
                    continue
    directory = contained(ws.directory / '平台下载', platform)
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    return directory


def download_path(ws,identifier):
    with ws.connect() as db:
        row=db.execute('SELECT * FROM platform_downloads WHERE id=?',(identifier,)).fetchone()
        if not row: raise ValueError('找不到下载文件。')
        for item in describe(db,row)['locations']:
            if item['exists']: return Path(item['path']),row['original_name']
        return staging_file(ws,row),row['original_name']


def infer(db,identifier):
    context=db.execute('SELECT * FROM raw_download_context WHERE download_id=?',(identifier,)).fetchone()
    if context and context['kind']:
        return context['kind'],context['section_id'],context['term']
    tasks=db.execute('''SELECT t.*,o.payload FROM sync_tasks t JOIN platform_task_downloads l ON l.task_id=t.id
        LEFT JOIN sync_task_options o ON o.task_id=t.id WHERE l.download_id=?''',(identifier,)).fetchall()
    candidates=set()
    for task in tasks:
        kind=OPERATIONS.get(task['action'])
        if not kind: continue
        options=json.loads(task['payload'] or '{}')
        if kind=='schedule' and options.get('term'):
            candidates.add((kind,None,options['term']))
        else:
            items=json.loads(task['snapshot']).get('items',[])
            labels=[i['label'] for i in items if i.get('download')==identifier]
            for section in options.get('sections',[]):
                if isinstance(section,dict) and any(label==section['code'] or label.startswith(section['code']+' · ') for label in labels):
                    candidates.add((kind,section['id'],options.get('term','')))
    return next(iter(candidates)) if len(candidates)==1 else ('',None,'')


def organize(ws,identifier=None,kind=None,section=None,term=''):
    with ws.connect() as db:
        # Course-wide statistics packages have a separate download-center workflow.
        # Do not assign the complete multi-class package to an arbitrary class.
        identifiers=[identifier] if identifier else [r[0] for r in db.execute('''SELECT d.id FROM platform_downloads d
            WHERE NOT EXISTS(SELECT 1 FROM raw_download_context c WHERE c.download_id=d.id AND c.status='course_package')''')]
    results=[]
    for item in identifiers:
        with ws.connect() as db:
            context=db.execute('SELECT status FROM raw_download_context WHERE download_id=?',(item,)).fetchone()
            if context and context['status']=='course_package':
                continue
            selected=(kind,section,term) if kind else infer(db,item)
        results.append(archive_download(ws,item,selected[0],section=selected[1],term=selected[2]))
    return {'archived':sum(r['status']=='archived' for r in results),'pending':sum(r['status']!='archived' for r in results)}


def import_copy(ws,path,kind,section=None,rows=None):
    """Called only after confirmed import; return warnings instead of hiding a committed import."""
    warnings=[]
    try:
        if kind=='schedule':
            for term in sorted({r['term'] for r in rows}):
                save(ws,path,kind,term=term)
            with ws.connect() as db:
                selected=[db.execute('''SELECT s.id FROM sections s JOIN offerings o ON o.id=s.offering_id
                    JOIN courses c ON c.id=o.course_id JOIN terms t ON t.id=o.term_id
                    WHERE t.name=? AND c.code=? AND s.code=?''',(r['term'],r['course_code'],r['code'])).fetchone()[0] for r in rows]
            for identifier in selected:
                try: save(ws,path,kind,section=identifier)
                except (OSError,ValueError) as error: warnings.append(str(error))
        else:
            save(ws,path,kind,section=section)
    except (OSError,ValueError) as error:
        warnings.append(str(error))
    return '；'.join(dict.fromkeys(warnings))
