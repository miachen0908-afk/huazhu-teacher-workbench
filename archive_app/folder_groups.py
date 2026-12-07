"""Preview and confirm groups discovered from submission directory names."""
import re
from pathlib import Path
from . import review_import
from .workspace import group_number,packed


def identity(text):
    text=re.sub(r'《[^》]*》|【[^】]*】|\([^)]*\)|（[^）]*）',' ',text)
    text=re.sub(r'20\d{2}[-年/]\d{1,2}[-月/]\d{1,2}|20\d{12}|20\d{6}(?!\d)',' ',text)
    numbers=re.findall(r'(?<!\d)\d{7,13}(?!\d)',text)
    number=numbers[0] if len(numbers)==1 else None
    for n in numbers:text=text.replace(n,' ')
    text=re.sub(r'个人(?:灯光)?(?:创作)?报告|个人总结|创作报告|灯光创作|影视灯光设计|报告|最终版|终稿|提交版',' ',text)
    names=re.findall(r'[\u4e00-\u9fff·]{2,5}',text)
    excluded={'小组分工表','分工表','成员表','成片','视频','附件','材料','作品','第一组','第二组','第三组'}
    names=[n for n in names if n not in excluded and not re.search('第.*组|教学班|导演|电影|仿拍',n)]
    return number,names[0] if len(names)==1 else ''


def preview(ws,data):
    files,warnings=review_import.collect_work_paths(data.get('paths'))
    groups={}
    with ws.connect() as db:
        task=ws.task(db,int(data['task']))
        sections=[dict(r) for r in db.execute('SELECT * FROM sections WHERE offering_id=?',(task['offering_id'],))]
        default=int(data['section'])
        if default not in {s['id'] for s in sections}:raise ValueError('请选择本课程默认教学班。')
        people=ws.students(db,task['offering_id'])
        existing={r['identity']:dict(r) for r in db.execute('SELECT * FROM work_groups WHERE task_id=?',(task['id'],))}
        for path,relative in files:
            candidates=[p for p in reversed(path.parents) if group_number(p.name) is not None]
            folder=candidates[0] if candidates else path.parent
            key=str(folder)
            if key not in groups:
                aliases=[s for s in sections if any(code in folder.name for code in re.findall(r'\d{4}',s['name']))]
                section=default
                issues=['目录班级与所选班级不同，请核对'] if aliases and not any(x['id']==default for x in aliases) else []
                groups[key]={'path':key,'label':folder.name,'number':group_number(folder.name),'section':section,
                             'class_source':'所选教学班','members':[],'files':[],
                             'existing':existing.get(key,{}).get('id'),'issues':issues}
            g=groups[key];number,name=identity(path.stem) if path.suffix.lower() in ('.pdf','.doc','.docx') and not re.search('分工|成员表',path.stem) else (None,'')
            if not number and not name and path.suffix.lower() in ('.pdf','.doc','.docx') and not re.search('分工|成员表',path.stem):
                for parent in path.relative_to(folder).parts[:-1][::-1]:
                    number,name=identity(parent)
                    if number or name:break
            matches=[p for p in people if p['section_id']==g['section'] and ((number and p['number']==number) or (not number and name and p['name']==name))]
            student=matches[0] if len(matches)==1 else None
            if student and name and student['name']!=name:g['issues'].append(path.name+'：姓名与学号冲突');student=None
            member=None
            if number or name:
                signature=number or name
                member=next((m for m in g['members'] if (m['number'] or m['name'])==signature),None)
                if member is None:
                    member={'key':str(len(g['members'])),'number':number or '', 'name':name,'section':g['section'],'enrollment':None}
                    if student:member.update(number=student['number'] or '',name=student['name'],section=student['section_id'],enrollment=student['id'])
                    if len(matches)>1:g['issues'].append(path.name+'：同名成员需核对')
                    g['members'].append(member)
            kind='分工表' if re.search('分工|成员表',path.stem) else review_import.KINDS[path.suffix.lower()]
            g['files'].append({'path':str(path),'name':path.name,'kind':kind,'member':member['key'] if member and kind not in ('视频','分工表') else None})
        numbers={}
        for g in groups.values():
            code=(g['section'],g['number'])
            if g['number'] is None:g['issues'].append('未识别组号，请补填')
            elif code in numbers:
                g['issues'].append('不同文件夹出现同组号，请核对');numbers[code]['issues'].append('不同文件夹出现同组号，请核对')
            else:numbers[code]=g
    return {'task':task['id'],'groups':list(groups.values()),'warnings':warnings}


def confirm(ws,data):
    task_id=int(data['task']);groups=data.get('groups',[])
    if not groups:raise ValueError('请勾选小组。')
    files=[]
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE');task=ws.task(db,task_id)
        sections={r[0] for r in db.execute('SELECT id FROM sections WHERE offering_id=?',(task['offering_id'],))}
        for g in groups:
            folder=Path(g['path']).resolve()
            if not folder.is_dir():raise ValueError('小组文件夹不存在，请重新读取。')
            if not g.get('number') or not g.get('label'):raise ValueError('请补齐组号及小组名称。')
            label=g['label'] if group_number(g['label'])==int(g['number']) else f"第{int(g['number'])}组 {g['label']}"
            section=int(g['section'])
            if section!=int(data.get('section',section)):
                raise ValueError('预览班级已变化，请重新读取。')
            if section not in sections:
                raise ValueError('请选择本课程教学班。')
            candidates=class_groups(db,task_id,section,label)
            original=db.execute('SELECT id FROM work_groups WHERE task_id=? AND identity=?',(task_id,str(folder))).fetchone()
            if original:
                group=original['id']
                if group not in {row['id'] for row in candidates} and db.execute('SELECT 1 FROM group_members WHERE group_id=?',(group,)).fetchone():
                    raise ValueError('此目录已有不同班级或组号的分组，请先核对。')
            elif len(candidates)>1:
                raise ValueError('同班组号重复，请先核对管理分组。')
            elif candidates:
                group=candidates[0]['id']
            else:
                group=ws.group(db,task_id,label,f'class:{section}:{label}')
            members={}
            for m in g.get('members',[]):
                name=str(m.get('name','')).strip();number=str(m.get('number','')).strip() or None;section=int(m['section'])
                if section!=int(g['section']):raise ValueError('成员须归入所选教学班。')
                if not name and not number:continue
                enrollment=m.get('enrollment')
                if enrollment:
                    ws.validate_target(db,task,group,enrollment)
                    row=db.execute('SELECT s.name,s.number,e.section_id FROM enrollments e JOIN students s ON s.id=e.student_id WHERE e.id=?',(enrollment,)).fetchone()
                    if (row['name'],row['number'] or '',row['section_id'])!=(name,number or '',section):raise ValueError('已有成员信息已修改，请重新读取后核对。')
                else:
                    found=db.execute('SELECT e.id,s.name FROM students s JOIN enrollments e ON e.student_id=s.id WHERE e.section_id=? AND '+('s.number=?' if number else 's.number IS NULL AND s.name=?'),(section,number or name)).fetchall()
                    if len(found)>1:raise ValueError('存在同名待核对成员，请先选择已有成员。')
                    if found:
                        if number and found[0]['name']!=name:raise ValueError('姓名与已有学号冲突。')
                        enrollment=found[0]['id']
                    else:
                        person=db.execute('SELECT id,name FROM students WHERE number=?',(number,)).fetchone() if number else None
                        if person and person['name']!=name:raise ValueError('姓名与已有学号冲突。')
                        sid=person['id'] if person else db.execute('INSERT INTO students(number,name) VALUES(?,?) RETURNING id',(number,name)).fetchone()[0]
                        enrollment=db.execute('INSERT INTO enrollments(section_id,student_id,identity_status) VALUES(?,?,?) RETURNING id',(section,sid,'confirmed' if name and number else 'pending')).fetchone()[0]
                others=db.execute('SELECT 1 FROM group_members m JOIN work_groups g ON g.id=m.group_id WHERE g.task_id=? AND m.enrollment_id=? AND g.id<>?',(task_id,enrollment,group)).fetchone()
                if others:raise ValueError(name+' 已在其他小组，请先核对。')
                ws.set_member(db,task_id,group,enrollment,True);members[m['key']]=enrollment
                db.execute('INSERT OR IGNORE INTO student_identity_sources VALUES(?,?,?,?,?)',(enrollment,task_id,str(folder),name,number))
            for f in g['files']:
                path=Path(f['path']).resolve()
                if not path.is_relative_to(folder):raise ValueError('文件不在小组目录内。')
                current=db.execute('SELECT * FROM work_files WHERE task_id=? AND path=?',(task_id,str(path))).fetchone()
                if current and current['manual']:
                    continue
                target_group,target_student=group,members.get(f.get('member'))
                files.append({'path':str(path),'group':target_group,'student':target_student,'edited':True,'automatic_group':True,'section':int(g['section']),'baseline':review_import.file_baseline(current)})
    return {'files':files,'groups':len(groups)}


def class_groups(db,task,section,label):
    from .workspace import matching_groups
    groups=review_import.section_groups(db,{'id':task,'offering_id':db.execute('SELECT offering_id FROM tasks WHERE id=?',(task,)).fetchone()[0]},section)
    return matching_groups(groups,label)


def save_members(db, ws, task, group, members):
    previous = {r[0] for r in db.execute('SELECT enrollment_id FROM group_members WHERE group_id=?', (group,))}
    for member in previous-set(members):
        db.execute('DELETE FROM group_members WHERE group_id=? AND enrollment_id=?', (group,member))
        db.execute('UPDATE work_files SET group_id=NULL WHERE task_id=? AND group_id=? AND enrollment_id=?',
                   (task,group,member))
    for member in members:
        ws.set_member(db,task,group,member,True)
        db.execute('UPDATE work_files SET group_id=? WHERE task_id=? AND enrollment_id=?',(group,task,member))


def save_group(ws,data):
    task_id=int(data['task'])
    section=int(data['section'])
    label=str(data['label']).strip()
    members={int(member) for member in data['members']}
    if not label or not members:
        raise ValueError('请填写组名并勾选成员。')
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        task=ws.task(db,task_id)
        people={p['id'] for p in ws.students(db,task['offering_id']) if p['section_id']==section}
        if not members<=people:
            raise ValueError('只能选择当前教学班的成员。')
        group=data.get('group')
        if group:
            ws.validate_target(db,task,group,None)
            previous={row[0] for row in db.execute('SELECT enrollment_id FROM group_members WHERE group_id=?',(group,))}
            if not previous<=people:
                raise ValueError('此组含其他教学班成员，请核对归属。')
            db.execute('UPDATE work_groups SET label=? WHERE id=?',(label,group))
        else:
            group=ws.group(db,task_id,label,f'class:{section}:{label}')
        save_members(db,ws,task_id,group,members)
    return {'id':group}


def pasted_groups(ws,data,commit=False):
    section=int(data['section'])
    task_id=int(data['task'])
    groups={}
    for line in data['text'].splitlines():
        label,sep,names=re.split(r'([：:\t])',line,maxsplit=1) if re.search(r'[：:\t]',line) else ('','','')
        if not sep or label.strip() in ('组号','小组'):continue
        label=label.strip()
        if label.isdecimal():label=f'第{label}组'
        groups.setdefault(label,[]).extend(n for n in re.split(r'[、，,；;\s]+',names.strip()) if n)
    if not groups:raise ValueError('请输入组号和姓名。')
    rows=[]
    with ws.connect() as db:
        if commit:db.execute('BEGIN IMMEDIATE')
        task=ws.task(db,task_id)
        if not db.execute('SELECT 1 FROM sections WHERE id=? AND offering_id=?',(section,task['offering_id'])).fetchone():
            raise ValueError('请选择本课程教学班。')
        people=ws.students(db,task['offering_id'])
        for label,names in groups.items():
            group=None
            if commit:
                candidates=class_groups(db,task_id,section,label)
                if len(candidates)>1:raise ValueError('同班组号重复，请使用完整小组名称。')
                group=candidates[0]['id'] if candidates else ws.group(db,task_id,label,f'class:{section}:{label}')
            for name in dict.fromkeys(names):
                matches=[p for p in people if p['section_id']==section and p['name']==name]
                row={'label':label,'name':name,'candidates':matches}
                rows.append(row)
                if not commit:continue
                if matches:
                    member=data.get('choices',{}).get(str(len(rows)-1)) if len(matches)>1 else matches[0]['id']
                    if member not in {p['id'] for p in matches}:raise ValueError(f'请选择「{name}」对应的成员。')
                else:
                    sid=db.execute('INSERT INTO students(number,name) VALUES(NULL,?) RETURNING id',(name,)).fetchone()[0]
                    member=db.execute("INSERT INTO enrollments(section_id,student_id,identity_status) VALUES(?,?,'pending') RETURNING id",(section,sid)).fetchone()[0]
                    people.append({'id':member,'section_id':section,'name':name,'number':None})
                ws.set_member(db,task_id,group,member,True)
                db.execute('UPDATE work_files SET group_id=? WHERE task_id=? AND enrollment_id=?',(group,task_id,member))
    return {'rows':rows}
