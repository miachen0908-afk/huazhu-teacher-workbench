"""Preview and confirm groups discovered from submission directory names."""
import re
import hashlib
from collections import Counter, defaultdict
from pathlib import Path
from . import review_import, imports
from .workspace import group_number,packed,matching_groups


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
        rosters=formal_rosters(db,task['offering_id'])
        roster_ids=rosters.get(default)
        candidates_by_roster=[person for person in people if roster_ids is None or person['id'] in roster_ids]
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
            matches=[p for p in candidates_by_roster if p['section_id']==g['section'] and ((number and p['number']==number) or (not number and name and p['name']==name))]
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
                    elif roster_ids is not None and not student:g['issues'].append(path.name+'：与正式学生名册不匹配')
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
                scope=db.execute('SELECT section_id FROM group_section_scope WHERE group_id=?',(group,)).fetchone()
                if (scope and scope['section_id']!=section) or (group not in {row['id'] for row in candidates}
                    and db.execute('SELECT 1 FROM group_members WHERE group_id=?',(group,)).fetchone()):
                    raise ValueError('此目录已有不同班级或组号的分组，请先核对。')
            elif len(candidates)>1:
                raise ValueError('同班组号重复，请先核对管理分组。')
            elif candidates:
                group=candidates[0]['id']
            else:
                group=ws.group(db,task_id,label,f'class:{section}:{label}')
            roster_ids=formal_rosters(db,task['offering_id']).get(section)
            formal=[person for person in ws.students(db,task['offering_id']) if person['id'] in (roster_ids or set())]
            scope_group(db,group,section)
            members={}
            for m in g.get('members',[]):
                name=str(m.get('name','')).strip();number=str(m.get('number','')).strip() or None;section=int(m['section'])
                if section!=int(g['section']):raise ValueError('成员须归入所选教学班。')
                if not name and not number:continue
                enrollment=m.get('enrollment')
                if roster_ids is not None:
                    matches=[person for person in formal if
                             (not number or person['number']==number) and (not name or person['name']==name)]
                    if enrollment:
                        matches=[person for person in matches if person['id']==enrollment]
                    if len(matches)!=1:
                        raise ValueError(f'「{name or number}」与正式名册不匹配或存在重名，请修正后再确认。')
                    enrollment=matches[0]['id']
                    name=matches[0]['name'];number=matches[0]['number']
                if enrollment:
                    ws.validate_target(db,task,group,enrollment)
                    row=db.execute('SELECT s.name,s.number,e.section_id FROM enrollments e JOIN students s ON s.id=e.student_id WHERE e.id=?',(enrollment,)).fetchone()
                    if (row['name'],row['number'] or '',row['section_id'])!=(name,number or '',section):raise ValueError('已有成员信息已修改，请重新读取后核对。')
                else:
                    found=db.execute('SELECT e.id,s.name FROM students s JOIN enrollments e ON e.student_id=s.id WHERE e.section_id=? AND '+('s.number=?' if number else 's.number IS NULL AND s.name=?'),(section,number or name)).fetchall()
                    if len(found)>1:raise ValueError('存在同名待核对成员，请先选择已有成员。')
                    if found:
                        if db.execute('SELECT 1 FROM roster_removed WHERE enrollment_id=?', (found[0]['id'],)).fetchone():
                            raise ValueError('学生已移出正式名册，请先在课程管理恢复。')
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


def formal_rosters(db, offering):
    """Return sections with roster history and their active formal members."""
    rows = db.execute("""SELECT src.section_id, src.kind, e.id
        FROM sources src
        LEFT JOIN imported_rows r ON r.source_id=src.id
        LEFT JOIN enrollments e ON e.id=r.enrollment_id AND e.section_id=src.section_id
            AND e.identity_status='confirmed' AND e.id NOT IN (SELECT enrollment_id FROM roster_removed)
            AND EXISTS (SELECT 1 FROM students p WHERE p.id=e.student_id AND p.number IS NOT NULL)
        WHERE src.offering_id=? AND src.section_id IS NOT NULL
            AND (src.kind='学生名单' OR (src.kind='学习通签到' AND src.path NOT LIKE 'upload:%'))
        ORDER BY src.kind='学生名单' DESC""", (offering,))
    rosters, kinds = {}, {}
    for section, kind, enrollment in rows:
        ids = rosters.setdefault(section, set())
        if kinds.setdefault(section, kind) == kind and enrollment is not None:
            ids.add(enrollment)
    return rosters


def roster_review_students(ws, db, task):
    rosters = formal_rosters(db, task['offering_id'])
    students = ws.students(db, task['offering_id'])
    return [dict(person, formalRoster=person['section_id'] in rosters) for person in students
            if person['section_id'] not in rosters or person['id'] in rosters[person['section_id']]]


def formal_students(ws, db, task, section):
    return [person for person in roster_review_students(ws, db, task)
            if person['section_id'] == section and person['formalRoster']]


def scope_group(db, group, section):
    db.execute('INSERT OR IGNORE INTO group_section_scope VALUES(?,?)', (group, section))


def section_memberships(db, task, section):
    return {r['enrollment_id']: r['group_id'] for r in db.execute("""SELECT m.enrollment_id,m.group_id
        FROM group_members m JOIN work_groups g ON g.id=m.group_id
        JOIN enrollments e ON e.id=m.enrollment_id WHERE g.task_id=? AND e.section_id=? AND e.id NOT IN (SELECT enrollment_id FROM roster_removed)""",
        (task,section))}


def detach_member(db, task, group, member):
    db.execute('DELETE FROM group_members WHERE group_id=? AND enrollment_id=?', (group,member))
    db.execute('UPDATE work_files SET group_id=NULL WHERE task_id=? AND group_id=? AND enrollment_id=?',
               (task,group,member))


def save_members(db, ws, task, group, members):
    previous = {r[0] for r in db.execute('SELECT enrollment_id FROM group_members WHERE group_id=? AND enrollment_id NOT IN (SELECT enrollment_id FROM roster_removed)', (group,))}
    for member in previous-set(members):
        detach_member(db,task,group,member)
    for member in members:
        ws.set_member(db,task,group,member,True)
        db.execute('UPDATE work_files SET group_id=? WHERE task_id=? AND enrollment_id=?',(group,task,member))


def save_group(ws,data):
    task_id=int(data['task'])
    section=int(data['section'])
    label=str(data['label']).strip()
    members={int(member) for member in data['members']}
    if not label or (not data.get('group') and not members):
        raise ValueError('请填写组名并勾选成员。')
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        task=ws.task(db,task_id)
        groups=review_import.section_groups(db,task,section)
        people={p['id'] for p in formal_students(ws,db,task,section)}
        group=data.get('group')
        existing={r[0] for r in db.execute('SELECT enrollment_id FROM group_members WHERE group_id=?',(group,))} if group else set()
        if not members<=people|existing:
            raise ValueError('新增成员须来自当前教学班正式学生名册。')
        if group:
            if group not in {row['id'] for row in groups}:
                raise ValueError('此组不属于当前教学班，请核对归属。')
            db.execute('UPDATE work_groups SET label=? WHERE id=?',(label,group))
        else:
            group=ws.group(db,task_id,label,f'class:{section}:{label}')
        scope_group(db,group,section)
        save_members(db,ws,task_id,group,members)
    return {'id':group}


def remove_members(ws,data):
    task_id,section=int(data['task']),int(data['section'])
    operation=data.get('operation')
    if operation not in ('member','group','section'):
        raise ValueError('请选择删除范围。')
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        task=ws.task(db,task_id)
        groups=review_import.section_groups(db,task,section)
        viable={g['id'] for g in groups}
        current=section_memberships(db,task_id,section)
        if operation=='section':
            targets=current
        else:
            group=int(data['group'])
            if group not in viable and group not in current.values():raise ValueError('请选择当前教学班的小组。')
            targets={member:g for member,g in current.items() if g==group}
            if operation=='member':
                student=int(data['student'])
                if student not in targets:raise ValueError('分组名单已变化，请重新核对。')
                targets={student:group}
        for member,group in targets.items():
            if group in viable:scope_group(db,group,section)
            detach_member(db,task_id,group,member)
    return {'removed':len(targets)}


def parse_pasted_groups(text):
    rows=[]
    for line in text.splitlines():
        if not line.strip():continue
        split=re.split(r'[：:\t]',line,maxsplit=1)
        if len(split)!=2 or not split[0].strip():
            raise ValueError('每行请填写「组号：姓名、学号」并核对组号。')
        label,names=map(str.strip,split)
        if label in ('组号','小组'):continue
        if label.isdecimal():label=f'第{label}组'
        if not names:raise ValueError(f'{label} 没有成员。')
        for part in re.split(r'[、，,；;]+',names):
            tokens=part.strip().split()
            i=0
            while i<len(tokens):
                token=tokens[i]
                number=re.fullmatch(r'(.+?)[（(](\d+)[)）]',token)
                if number:
                    rows.append({'label':label,'identifier':number[1],'number':number[2]})
                elif i+1<len(tokens) and tokens[i].isdigit()!=tokens[i+1].isdigit():
                    a,b=tokens[i:i+2]
                    rows.append({'label':label,'identifier':b if a.isdigit() else a,'number':a if a.isdigit() else b})
                    i+=1
                else:
                    rows.append({'label':label,'identifier':token,'number':token if token.isdigit() else ''})
                i+=1
    if not rows:raise ValueError('请输入完整分组名单。')
    return rows


def replace_group_rows(ws,data,rows,commit=False):
    section,task_id=int(data['section']),int(data['task'])
    if not isinstance(rows,list) or not 0<len(rows)<=600:
        raise ValueError('请导入完整名单，一次最多 600 名学生。')
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE' if commit else 'BEGIN')
        task=ws.task(db,task_id)
        groups=review_import.section_groups(db,task,section)
        people=formal_students(ws,db,task,section)
        current=section_memberships(db,task_id,section)
        if not people:raise ValueError('本班尚无正式学生名册，请先在课程管理导入学生名单。')
        all_people=ws.students(db,task['offering_id'])
        checked=[]
        destinations={}
        for index,row in enumerate(rows):
            label=str(row.get('label','')).strip()
            if label.isdecimal():label=f'第{label}组'
            identifier=str(row.get('identifier','')).strip()
            number=str(row.get('number') or (identifier if identifier.isdigit() else '')).strip()
            name='' if identifier==number else identifier
            candidates=matching_groups(groups,label)
            destination=candidates[0]['id'] if len(candidates)==1 else None
            issue=''
            matches=[p for p in people if p['number']==number] if number else [p for p in people if p['name']==name]
            if not label or len(label)>80:
                issue='组名无效'
            elif len(candidates)>1:
                issue='组号重复，请使用完整组名'
            elif not matches:
                wrong_class=any(p['section_id']!=section and ((number and p['number']==number) or (not number and p['name']==name)) for p in all_people)
                issue='学生属于其他教学班' if wrong_class else '正式名册未找到学生'
            elif name and number and matches[0]['name']!=name:
                issue='学号与姓名冲突'
            chosen=matches[0]['id'] if len(matches)==1 and not issue else None
            if len(matches)>1 and not issue:
                chosen=data.get('choices',{}).get(str(index)) if commit else None
                if chosen not in {p['id'] for p in matches}:
                    issue='同名学生，请选择正式名册中的对应学号'
                    chosen=None
            key=destination if destination is not None else ('number',group_number(label)) if group_number(label) is not None else ('label',label)
            if key in destinations and destinations[key]!=label:
                issue='多个组名对应同一个组号，请统一组名'
            destinations[key]=label
            checked.append({'label':label,'name':name or identifier,'number':number,'candidates':matches,
                            'student':chosen,'group':destination,'issue':issue,'resolvable':len(matches)>1 and not number and chosen is None and issue.startswith('同名')})
        counts=Counter(row['student'] for row in checked if row['student'] is not None)
        for row in checked:
            if counts[row['student']]>1:row['issue']='学生重复分配，请保留一条'
        signature=hashlib.sha256(packed([rows,people,groups,current]).encode()).hexdigest()
        target_ids={row['student'] for row in checked if row['student'] is not None}
        added=sum(row['student'] not in current for row in checked if row['student'] is not None and not row['issue'])
        moved=sum(row['student'] in current and current[row['student']]!=row['group']
                  for row in checked if row['student'] is not None and not row['issue'])
        removed=[{'id':person['id'],'name':person['name'],'number':person['number']}
                 for person in all_people if person['id'] in set(current)-target_ids]
        result={'rows':checked,'inputRows':rows,'signature':signature,'previous':len(current),'matched':len(target_ids),
                'removed':len(set(current)-target_ids),'removedStudents':removed,'added':added,'moved':moved,'conflicts':sum(bool(row['issue']) for row in checked),
                'canConfirm':all(not row['issue'] or row['resolvable'] for row in checked)}
        if not commit:return result
        if data.get('signature')!=signature:raise ValueError('正式名册或分组已变化，请重新预览。')
        if any(row['issue'] for row in checked):
            raise ValueError('名单存在冲突，请全部修正后再覆盖。')
        viable={g['id'] for g in groups}
        for member,group in current.items():
            if group in viable:scope_group(db,group,section)
            detach_member(db,task_id,group,member)
        allocated={}
        for row in checked:
            group=allocated.get(row['label'])
            if group is None:
                group=row['group'] or ws.group(db,task_id,row['label'],f"class:{section}:{row['label']}")
                scope_group(db,group,section)
                allocated[row['label']]=group
            member=row['student']
            ws.set_member(db,task_id,group,member,True)
            db.execute('UPDATE work_files SET group_id=? WHERE task_id=? AND enrollment_id=?',(group,task_id,member))
            for key in (row['name'],row['number']):
                if key:ws.clear_group_issue(db,task_id,key)
        return result


def pasted_groups(ws,data,commit=False):
    if data.get('content'):
        from .assignment_import import uploaded_workbook
        _,_,tables=uploaded_workbook(data,'group')
        aliases={**imports.ROSTER_ALIASES,'group':('小组','组别','组号','小组名称')}
        rows=[]
        for _,table in tables:
            for row,_ in imports.records(table,aliases,('group',)):
                if row['number'] or row['name']:
                    label=row['group']
                    if label.isdecimal():label=f'第{label}组'
                    rows.append({'label':label,'identifier':row['name'] or row['number'],'number':row['number']})
    else:
        rows=parse_pasted_groups(data['text'])
    return replace_group_rows(ws,data,rows,commit)
