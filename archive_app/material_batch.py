"""Preview-first batch generation with per-file optimistic concurrency."""
import hashlib
import json
import sqlite3

from . import material_documents as md, material_fill as fill, cover_samples
from .workspace import packed


def file_preview(db,project,number,values):
    sample = cover_samples.sample_model(db,values['_offering'],number)
    wanted = cover_samples.sample_values(number,values,sample['version']) if sample else {k:values[k] for k in fill.KEYS[number]}
    if not project:
        return {'number':number,'fingerprint':'','mode':'new','name':'待创建','changes':[
            {'label':fill.LABELS.get(key,'课程材料样本'),'before':'','after':('当前课程样本' if key in ('_cover_sample','_exam_sample') else wanted[key])} for key in wanted],'values':wanted}
    info=md.material_info(db,project,number)
    path=md.path_for(info)
    fingerprint=md.digest(path) if path else ''
    auto=db.execute('SELECT * FROM material_autofill WHERE project_id=? AND number=?',(project,number)).fetchone()
    old=json.loads(auto['values_json']) if auto else {}
    histories=db.execute('SELECT count(*) FROM material_versions WHERE project_id=? AND number=?',(project,number)).fetchone()[0]
    raw_hash=md.digest(md.TEMPLATES/md.MANIFEST[number]['file'])
    mode='update'
    reason=''
    if not fingerprint:
        if info['current_path'] is None and not auto and not histories and info['status']=='待准备':
            mode,reason='new','尚未准备此材料，将根据原模板生成。'
        else:
            mode,reason='protected','当前文件缺失，请先检查文件位置或上传替换文件。'
    elif info['status']!='待准备':
        mode,reason='protected','已有确认状态，保留当前文件。'
    elif auto and fingerprint!=auto['checksum']:
        mode,reason='protected','文件已有外部修改，保留当前文件。'
    elif not auto and fingerprint!=raw_hash:
        mode,reason='protected','已有编辑或上传记录，保留当前文件。'
    elif not auto and histories:
        reason='当前内容与原始模板一致，但有历史版本；请勾选确认后再填写。'
    changes=[{'label':fill.LABELS.get(key,'课程材料样本'),'before':('已设置' if old.get(key) else '') if key in ('_cover_sample','_exam_sample') else old.get(key,''),'after':'当前课程样本' if key in ('_cover_sample','_exam_sample') else wanted[key]} for key in wanted
             if old.get(key,'')!=wanted[key] or not auto]
    if mode=='update' and auto and not changes:
        mode='unchanged'
    name=path.name if path else number+'.'+info['title']+('.doc' if number=='01' else '.docx')
    return {'number':number,'fingerprint':fingerprint,'mode':mode,'reason':reason,'name':name,
            'values':wanted,'requiresConfirmation':bool(not auto and histories and fingerprint==raw_hash),'changes':changes}


def token(rows):
    return hashlib.sha256(packed(rows).encode()).hexdigest()


def preview_db(db,offering):
    course=db.execute('''SELECT o.id,c.name,t.name term FROM offerings o JOIN courses c ON c.id=o.course_id
        JOIN terms t ON t.id=o.term_id WHERE o.id=?''',(offering,)).fetchone()
    if course is None:
        raise ValueError('找不到该课程。')
    rows=[]
    for section in db.execute('''SELECT s.id,p.id project_id FROM sections s LEFT JOIN projects p ON p.section_id=s.id
        WHERE s.offering_id=? AND NOT EXISTS(SELECT 1 FROM archive_removed_projects r WHERE r.project_id=p.id) ORDER BY s.code''',(offering,)):
        info,values,warnings=fill.context(db,section['id'])
        files=[file_preview(db,section['project_id'],n,{**values,'_offering':offering}) for n in ('01','08')]
        rows.append({'section':section['id'],'project':section['project_id'],'code':info['code'],'name':info['name'],
                     'values':values,'warnings':warnings,'files':files})
    return {'course':dict(course),'rows':rows,'revision':token(rows)}


def preview(ws,offering):
    with md.LOCK,ws.connect() as db:
        return preview_db(db,offering)


def commit(ws,data):
    offering=int(data['offering'])
    sections=data.get('sections')
    if not isinstance(sections,list) or not sections or any(type(s) is not int for s in sections):
        raise ValueError('请勾选教学班。')
    with md.LOCK:
        with ws.connect() as db:
            current=preview_db(db,offering)
            if current['revision']!=data.get('revision'):
                raise ValueError('课程、名册或文件已变化，请重新加载识别结果后确认。')
        rows=[r for r in current['rows'] if r['section'] in set(sections)]
        if len(rows)!=len(set(sections)):
            raise ValueError('所选教学班不属于该课程。')
        generated,skipped,unchanged,failed=0,0,0,[]
        for row in rows:
            try:
                if not row['project']:
                    with ws.connect() as db:
                        db.execute('BEGIN IMMEDIATE')
                        _,latest,warnings=fill.context(db,row['section'])
                        sample_changes=any(file_preview(db,None,f['number'],{**latest,'_offering':offering})['values']!=f['values'] for f in row['files'])
                        if latest!=row['values'] or sample_changes or warnings!=row['warnings'] or db.execute('SELECT 1 FROM projects WHERE section_id=?',(row['section'],)).fetchone():
                            raise ValueError('课程、名册或项目已变化，请重新加载。')
                        row['project']=ws.create_project(db,row['section'])['id']
                        needs_review=[r['note'] for r in db.execute("SELECT note FROM materials WHERE project_id=? AND number IN ('01','08')",(row['project'],)) if r['note'].startswith(('课程封面样本需核对：','课程考场表样本需核对：'))]
                    generated+=2-len(needs_review)
                    for note in needs_review:failed.append({'section':row['section'],'name':row['name'],'error':note})
                    continue
                for f in row['files']:
                    if f['mode']=='protected':
                        skipped+=1
                        continue
                    if f['mode']=='unchanged':
                        unchanged+=1
                        continue
                    with ws.connect() as db:
                        sample=cover_samples.generate_for(db,row['section'],f['number'])
                    if sample:
                        payload,suffix,generated_values=sample
                        name=f['name'].rsplit('.',1)[0]+suffix
                    else:
                        payload=fill.generate(f['number'],row['values'])
                        generated_values={k:row['values'][k] for k in fill.KEYS[f['number']]}
                        name=f['name']
                    # Recheck both data and file after potentially slow Word conversion.
                    with ws.connect() as db:
                        _,latest,warnings=fill.context(db,row['section'])
                        fresh=file_preview(db,row['project'],f['number'],{**latest,'_offering':offering})
                    if latest!=row['values'] or fresh['values']!=f['values'] or warnings!=row['warnings'] or fresh['fingerprint']!=f['fingerprint'] or fresh['mode'] not in ('new','update'):
                        raise ValueError('生成期间课程、名册或文件已变化，请重新加载。')
                    md.save_file(ws,row['project'],f['number'],f['fingerprint'],upload=(name,payload),
                                 generated=generated_values)
                    generated+=1
            except (ValueError,OSError,sqlite3.Error) as error:
                failed.append({'section':row['section'],'name':row['name'],'error':str(error)})
        return {'generated':generated,'skipped':skipped,'unchanged':unchanged,'failed':failed}
