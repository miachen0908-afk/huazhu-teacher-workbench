from contextlib import nullcontext
import os
import re
import sqlite3
from collections import Counter
from pathlib import Path

from .imports import clean
from .media import KINDS, video_metadata
from .workspace import group_number, match_student, matching_groups, packed, path_input


GROUP_HEADING = re.compile(r'(?:第\s*)?(?:[零一二三四五六七八九十两0-9]\s*)+组')
MEMBER_SEPARATORS = re.compile(r'[,，、/|｜;；:：.。]+|\s{2,}')
NAME_TOKEN = re.compile(r'[\u3400-\u9fff·]+')


def section_groups(db,task,section):
    if not db.execute('SELECT 1 FROM sections WHERE id=? AND offering_id=?',(section,task['offering_id'])).fetchone():
        raise ValueError('请选择当前课程的教学班。')
    return [dict(row) for row in db.execute("""SELECT g.* FROM work_groups g LEFT JOIN group_section_scope scope ON scope.group_id=g.id
        WHERE task_id=? AND (scope.section_id IS NULL OR scope.section_id=?)
        AND (identity NOT LIKE 'class:%' OR identity LIKE ?)
        AND NOT EXISTS (SELECT 1 FROM group_members m JOIN enrollments e ON e.id=m.enrollment_id
                        WHERE m.group_id=g.id AND e.section_id<>?)
        AND (scope.section_id=? OR identity LIKE ? OR EXISTS(SELECT 1 FROM group_members m WHERE m.group_id=g.id))""",
        (task['id'],section,f'class:{section}:%',section,section,f'class:{section}:%'))]


def review_roster(ws, db, task):
    from .folder_groups import roster_review_students
    students = roster_review_students(ws, db, task) if task['kind']=='期末作品' else ws.students(db, task['offering_id'])
    groups = [dict(row) for row in db.execute('SELECT id,label FROM work_groups WHERE task_id=?', (task['id'],))]
    memberships = {row['enrollment_id']: row['group_id'] for row in db.execute('''
        SELECT m.enrollment_id,m.group_id FROM group_members m JOIN work_groups g ON g.id=m.group_id
        WHERE g.task_id=?
    ''', (task['id'],))}
    return students, groups, memberships


def file_baseline(row):
    return [row['id'], row['group_id'], row['enrollment_id'], row['match'], row['manual']] if row else None


def file_candidate(path, kind, students, groups, memberships):
    labels = [*(parent.name for parent in path.parents), path.stem] if kind=='视频' else [path.stem, *(parent.name for parent in path.parents)]
    label = next((label for label in labels if group_number(label) is not None or
                  any(clean(item['label']) == clean(label) for item in groups)), '')
    candidates = matching_groups(groups, label) if label else []
    group = candidates[0]['id'] if len(candidates) == 1 else None
    if group and kind=='视频':
        return group,None,'小组共享'
    student, method = match_student(students, Path(path.name), None, kind)
    if method == '待匹配' and path.parent.name != label:
        student, method = match_student(students, Path(path.parent.name, path.name), None, kind)
    if len(candidates) > 1:
        return None, student, '多个小组候选，待确认'
    if label and group is None:
        return None, student, '组号未匹配，待确认'
    if student is not None:
        current = memberships.get(student)
        if current and group and current != group:
            return group, None, '学生已在其他小组，待确认'
        return group or current, student, method
    if group and method in ('辅助材料', '待匹配') and kind not in ('PDF', 'Word'):
        return group, None, '小组共享' if kind in ('视频', '分工表') else '小组附件'
    return group, None, '待匹配' if method == '辅助材料' else method


def collect_work_paths(values, *, all_formats=False):
    """Read user-selected roots without following links or modifying the workspace."""
    if not isinstance(values,list) or not values or any(not isinstance(v,str) or not v.strip().strip('"') for v in values):
        raise ValueError('请选择作品文件或文件夹。')
    found={};issues={};seen_directories=set()

    def issue(kind,path,error=''):
        entry=issues.setdefault(kind,{'kind':kind,'count':0,'examples':[]})
        entry['count']+=1
        if len(entry['examples'])<8:entry['examples'].append({'path':str(path),'error':str(error)})

    def add(path,root):
        if path.name.startswith(('.', '~$')):
            issue('已跳过隐藏或临时文件',path);return
        try:
            if path.is_symlink():issue('已跳过符号链接',path);return
            if not path.is_file():issue('文件不可读取',path);return
            if not all_formats and path.suffix.lower() not in KINDS:issue('不支持的文件格式',path);return
            # Verify access without loading large video files.
            with path.open('rb') as stream:stream.read(1)
            resolved=path.resolve(strict=True);key=os.path.normcase(str(resolved))
            found.setdefault(key,(resolved,root.name+'/'+str(path.relative_to(root))))
        except OSError as error:issue('文件不可读取',path,error)

    for value in values:
        raw=Path(value.strip().strip('"')).expanduser().absolute()
        if raw.name.startswith(('.', '~$')):issue('已跳过隐藏或临时文件',raw);continue
        if raw.is_symlink():
            issue('已跳过符号链接',raw);continue
        try:
            if raw.is_dir():
                root=raw.resolve(strict=True)
                discovered=False;visited=False
                def walk_error(error):issue('目录不可读取',error.filename or root,error)
                for current,dirs,names in os.walk(root,onerror=walk_error,followlinks=False):
                    directory=Path(current);key=os.path.normcase(str(directory))
                    if key in seen_directories:dirs[:]=[];continue
                    visited=True
                    seen_directories.add(key)
                    allowed=[]
                    for name in sorted(dirs):
                        child=directory/name
                        if name.startswith('.'):issue('已跳过隐藏或临时文件',child)
                        elif child.is_symlink():issue('已跳过符号链接',child)
                        else:allowed.append(name)
                    dirs[:]=allowed
                    for name in sorted(names):
                        discovered=True;add(directory/name,root)
                if not discovered and visited and not any(path.is_relative_to(root) for path,_ in found.values()):
                    issue('目录内未发现文件',root)
            else:add(raw,raw.parent)
        except OSError as error:issue('目录不可读取',raw,error)
    return list(found.values()),list(issues.values())


def folder_candidate(name, students):
    label = clean(name)
    if group_number(label) and not re.search(r'\d{6,}',label):
        return None, ''
    compact = re.sub(r'[\s_+·-]+', '', label)
    numbers = set(re.findall(r'\d+',label))
    by_number = [s for s in students if s['number'] and s['number'] in numbers]
    by_name = [s for s in students if s['name'] and s['name'] in compact]
    if by_number:
        if len(by_number)!=1 or any(s['name']!=by_number[0]['name'] for s in by_name):
            return None, '学号与姓名冲突'
        student = by_number[0]
        if any(len(n)>=6 and n!=student['number'] for n in numbers):
            return None, '多个学号，待确认'
        if not by_name:
            remainder = compact.replace(student['number'],'')
            if remainder and not re.fullmatch(r'(?:.*班|期末作业|期末作品|作业|作品|提交|补交|报告|灯光设计)+',remainder):
                return None, '请核对学号与姓名'
        return student['id'], ''
    if any(len(n)>=6 for n in numbers):
        return None, '学号与名册不符'
    if len(by_name)==1:
        return by_name[0]['id'], ''
    if by_name:
        return None, '姓名重复或多个候选'
    if compact.isdigit() or re.fullmatch(r'\d+[\u3400-\u9fff]+|[\u3400-\u9fff]+\d+',compact):
        return None, '学号或姓名与名册不符'
    return None, ''


def personal_folders(ws, data, commit=False):
    from hashlib import sha256
    paths = data['paths']
    if not isinstance(paths,list) or not paths or any(not isinstance(p,str) or not Path(p).is_dir() for p in paths):
        raise ValueError('请选择个人文件夹或全班总目录。')
    if any(Path(p).is_symlink() for p in paths):
        raise ValueError('请选择原始文件夹。')
    roots = sorted({Path(p).resolve() for p in paths}, key=lambda p:(len(p.parts),str(p)))
    found, warnings = collect_work_paths([str(p) for p in roots], all_formats=True)
    section = int(data['section'])
    with ws.connect() as db:
        if commit:
            db.execute('BEGIN IMMEDIATE')
        task = ws.task(db,data['task'])
        groups = section_groups(db,task,section)
        roster, _, memberships = review_roster(ws,db,task)
        students = [s for s in roster if s['section_id']==section and s['identity_status']=='confirmed']
        names = {s['id']:s['name'] for s in roster}
        allowed = {s['id'] for s in students}
        group_names = {g['id']:g['label'] for g in groups}
        existing = {r['path']:r for r in db.execute('SELECT * FROM work_files WHERE task_id=?',(task['id'],))}
        folders = {}
        blocked = set()
        shared = []
        for path, _ in found:
            root = next(p for p in roots if path.is_relative_to(p))
            chain = list(reversed([p for p in path.parents if p.is_relative_to(root)]))
            for directory in chain:
                student, issue = folder_candidate(directory.name, students)
                if student or issue:
                    if directory==root and not student and len(chain)>1 and '班' in root.name and not re.search(r'\d{6,}', root.name):
                        continue
                    break
            else:
                if path.suffix.lower() not in KINDS:
                    continue
                kind = KINDS[path.suffix.lower()]
                group, student, method = file_candidate(path,kind,students,groups,memberships)
                if group and not student and method in ('小组共享','小组附件'):
                    shared.append((path,group))
                    continue
                directory = next((p for p in reversed(chain) if p!=root and not group_number(p.name)),root)
                student, issue = None, '请选择学生'
            key = str(directory)
            folder = folders.setdefault(key,dict(path=key,student=student,issue=issue,conflicts=[],files=[]))
            current = existing.get(str(path))
            wrong_class = current and (
                current['enrollment_id'] is not None and current['enrollment_id'] not in allowed or
                current['group_id'] is not None and current['group_id'] not in group_names)
            if wrong_class:
                blocked.add(key)
            if wrong_class or current and current['manual'] and (not student or current['enrollment_id']!=student):
                previous = names.get(current['enrollment_id']) or group_names.get(current['group_id']) or '未关联'
                folder['conflicts'].append(f'{path.name} · 原归属 {previous}')
                folder['issue'] = '原关联班级冲突' if key in blocked else '手动关联冲突'
            folder['files'].append((str(path),file_baseline(current),current['available'] if current else None))
        for key in blocked:
            folders[key]['blocked'] = True
        signature = sha256(packed([task['id'],section,students,memberships,folders,
                                   [(str(p),g,file_baseline(existing.get(str(p)))) for p,g in shared]]).encode()).hexdigest()
        if not commit:
            return dict(signature=signature,warnings=warnings,shared=len(shared),
                        folders=[{**f,'files':len(f['files'])} for f in folders.values()])
        if signature != data.get('signature'):
            raise ValueError('文件、名册或关联已变化，请重新预览。')
        selected = data.get('selected',{})
        if not isinstance(selected,dict) or not selected.keys() <= folders.keys():
            raise ValueError('请重新核对文件夹。')
        rows = []
        for key, student in selected.items():
            if key in blocked or type(student)!=int or student not in allowed:
                raise ValueError('请选择当前班级的学生。')
            group = memberships.get(student)
            for path, baseline, available in folders[key]['files']:
                if available and baseline[2]==student and baseline[1]==group:
                    continue
                rows.append(dict(path=path,section=section,baseline=baseline,student=student,group=group,
                                 edited=True,folder_auto=not folders[key]['issue'] and student==folders[key]['student']))
        for path, group in shared:
            current = existing.get(str(path))
            if not current:
                rows.append(dict(path=str(path),section=section,baseline=None,student=None,group=group))
        for offset in range(0,len(rows),200):
            work_selection_batch(ws,dict(task=task['id'],section=section,rows=rows[offset:offset+200]),
                                 commit=True,connection=db)
        return {'files':len(rows),'folders':len(selected)}


def work_selection(ws,data,commit=False):
    if commit:return work_selection_batch(ws,data,commit=True)
    with ws.connect() as db:ws.task(db,data['task'])
    found,warnings=collect_work_paths(data.get('paths'))
    rows=[]
    for offset in range(0,len(found),200):
        chunk=found[offset:offset+200]
        result=work_selection_batch(ws,{'task':data['task'],'paths':[str(p) for p,_ in chunk],'partial':True,'section':data.get('section')})
        relative={str(p):label for p,label in chunk}
        rows.extend({**r,'relative':relative[r['path']]} for r in result['rows'])
        if result['failed']:
            warnings.append({'kind':'文件读取失败','count':len(result['failed']),'examples':result['failed'][:8]})
    return {'rows':rows,'warnings':warnings,'discovered':len(found)}


def work_selection_batch(ws,data,commit=False,connection=None):
    values=data.get('rows') if commit else data.get('paths')
    if not isinstance(values,list) or not 0<len(values)<=200:
        raise ValueError('每批请提交 1 至 200 个作品文件。')
    partial=data.get('partial') is True
    candidates={};failed=[]
    for value in values:
        raw=value.get('path','') if commit and isinstance(value,dict) else value
        try:
            path=path_input(str(raw).strip().strip('"'))
            if (connection is None and path.suffix.lower() not in KINDS) or path.name.startswith(('.', '~$')):
                raise ValueError(f'不支持的作品文件：{path.name}')
            candidates.setdefault(os.path.normcase(str(path)),(path,value))
        except (ValueError,OSError) as error:
            if not partial:raise
            failed.append({'path':str(raw),'error':str(error)})

    with (nullcontext(connection) if connection else ws.connect()) as db:
        if commit and not connection:db.execute('BEGIN IMMEDIATE')
        task=ws.task(db,data['task'])
        students,groups,memberships=review_roster(ws,db,task)
        section=data.get('section')
        if section is not None:
            groups=section_groups(db,task,section)
            students=[person for person in students if person['section_id']==section]
        allowed_groups={group['id'] for group in groups}
        allowed_students={person['id'] for person in students}
        preview=[];saved=[];changed=False
        for path,value in candidates.values():
            try:
                if commit:db.execute('SAVEPOINT work_item')
                current=db.execute('SELECT * FROM work_files WHERE task_id=? AND path=?',(task['id'],str(path))).fetchone()
                baseline=file_baseline(current)
                kind='分工表' if re.search('分工|成员表',path.stem) else KINDS.get(path.suffix.lower(),'其他')
                if current and (current['manual'] or (kind!='视频' and (current['group_id'] or current['enrollment_id']))):
                    group,student,method=current['group_id'],current['enrollment_id'],current['match']
                else:group,student,method=file_candidate(path,kind,students,groups,memberships)
                wrong_class=current and (
                    (current['group_id'] is not None and current['group_id'] not in allowed_groups) or
                    (current['enrollment_id'] is not None and current['enrollment_id'] not in allowed_students))
                if section is not None and (wrong_class or (group is not None and group not in allowed_groups) or (student is not None and student not in allowed_students)):
                    group,student,method=None,None,'原关联班级冲突，待核对'
                if not commit:
                    preview.append(dict(path=str(path),name=path.name,kind=kind,group=group,student=student,status=method,baseline=baseline,section=section))
                    continue
                if baseline!=value.get('baseline'):raise ValueError(f'{path.name} 的关联已变化，请重新预览。')
                if section is not None and value.get('section')!=section:
                    raise ValueError('预览班级已变化，请重新读取。')
                edited=value.get('edited') is True
                if section is not None:
                    if value.get('group') is not None and value['group'] not in allowed_groups or value.get('student') is not None and value['student'] not in allowed_students:
                        raise ValueError('作品只能关联所选教学班的小组或学生。')
                    if method=='原关联班级冲突，待核对' and not edited:
                        raise ValueError('原关联班级冲突，请明确选择新关联。')
                if edited:
                    group,student=value.get('group'),value.get('student')
                    method='手动关联学生' if student else ('手动关联小组' if group else '待匹配（已手动清空）')
                    if connection and value.get('folder_auto'):
                        method='个人文件夹匹配'
                    if value.get('automatic_group') and group and kind=='视频' and not student:
                        method='小组共享'
                elif (group,student)!=(value.get('group'),value.get('student')):
                    raise ValueError(f'{path.name} 的推荐关联已变化，请重新预览。')
                if edited or not current:
                    ws.validate_target(db,task,group,student)
                    if group and student and memberships.get(student) not in (None,group):
                        raise ValueError(f'{path.name} 所选学生已在其他小组，请调整文件的关联对象。')
                if not (current and current['available'] and not edited and (group,student,method)==(current['group_id'],current['enrollment_id'],current['match'])):
                    metadata=(video_metadata(path) if kind=='视频' else {})|{'bytes':path.stat().st_size}
                    db.execute('''INSERT INTO work_files(task_id,group_id,enrollment_id,path,name,kind,match,manual,root,metadata)
                        VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(task_id,path) DO UPDATE SET group_id=excluded.group_id,
                        enrollment_id=excluded.enrollment_id,kind=excluded.kind,match=excluded.match,manual=excluded.manual,
                        available=1,metadata=excluded.metadata''',
                        (task['id'],group,student,str(path),path.name,kind,method,int((edited and method!='个人文件夹匹配' and not value.get('automatic_group')) or bool(current and current['manual'])),'',packed(metadata)))
                    changed=True
                db.execute('RELEASE work_item');saved.append(str(path))
            except (ValueError,OSError,sqlite3.IntegrityError) as error:
                if commit:db.execute('ROLLBACK TO work_item');db.execute('RELEASE work_item')
                if not partial:raise
                failed.append({'path':str(path),'error':str(error)})
        if changed:ws.mark_duplicates(db,task['id'])
        if commit:
            return {'files':len(saved),'saved':saved,'failed':failed} if partial else {'files':len(saved)}
        return {'rows':preview,'failed':failed}


def recognize_group_rows(text, students):
    numbers = {student['number']: student['name'] for student in students}
    names = {student['name'] for student in students}
    possible = sorted(names, key=lambda name: (-len(name), name))

    def identifiers(tokens):
        # Tesseract can insert spaces inside names or omit spaces between names.
        # Join names only where the entire token can be segmented against the roster.
        index = 0
        while index < len(tokens):
            token = tokens[index]
            index += 1
            if token in numbers and index < len(tokens) and tokens[index] == numbers[token]:
                index += 1
            if not token:
                continue
            if token in numbers or token in names:
                yield token
                continue
            if NAME_TOKEN.fullmatch(token):
                split = {0: ()}
                for start in range(len(token)):
                    if start in split:
                        for name in possible:
                            if token.startswith(name, start):
                                end = start + len(name)
                                prefix = split[start]
                                split[end] = (*prefix, name) if prefix is not None and end not in split else None
                if split.get(len(token)):
                    yield from split[len(token)]
                    continue
                for size in (3, 2, 1):
                    parts = tokens[index:index + size]
                    full_name = token + ''.join(parts)
                    if len(parts) == size and full_name in names:
                        yield full_name
                        index += size
                        break
                else:
                    yield token
            else:
                yield token

    groups = []
    for line in clean(text).splitlines():
        headings = list(GROUP_HEADING.finditer(line))
        if not headings:
            if groups:
                groups[-1][1].append(line)
            continue
        if groups and line[:headings[0].start()].strip():
            groups[-1][1].append(line[:headings[0].start()])
        for index, heading in enumerate(headings):
            end = headings[index + 1].start() if index + 1 < len(headings) else len(line)
            label = re.sub(r'\s+', '', heading[0])
            groups.append((label, [line[heading.end():end]]))
    if not groups and text.strip():
        groups.append(('', text.splitlines()))

    rows = []
    for label, parts in groups:
        members = [member for part in parts for piece in MEMBER_SEPARATORS.split(
            re.sub(r'\(\s*\d{1,4}\s*班\s*\)', ' ', part)) for member in identifiers(piece.split())]
        rows.extend(dict(label=label, identifier=member) for member in (members or ['']))
    return rows


def reviewed_groups(rows, students, groups, memberships):
    roster = {student['id']: student for student in students}
    by_number = {}
    by_name = {}
    for student in students:
        by_number.setdefault(student['number'], []).append(student['id'])
        by_name.setdefault(student['name'], []).append(student['id'])
    assigned = {group['id']: group['label'] for group in groups}
    result = []
    for row in rows:
        label, identifier = clean(row['label']), clean(row['identifier'])
        candidates = matching_groups(groups, label)
        group = candidates[0]['id'] if len(candidates) == 1 else None
        people = by_number.get(identifier) or by_name.get(identifier, [])
        student = row.get('student') if 'student' in row else (people[0] if len(people) == 1 else None)
        previous = memberships.get(student)
        skipped = row.get('skip') is True
        movable = previous is not None and previous != group
        allow_move = movable and row.get('allowMove') is True and row.get('previous') == previous
        if skipped:
            status = '已跳过'
        elif not label or len(label) > 80:
            status = '请填写有效组名'
        elif len(candidates) > 1:
            status = '组号重复，请填写完整组名'
        elif student not in roster:
            status = '重名或学号重复，请选择学生' if len(people) > 1 else '未匹配，请选择学生'
        elif movable and not allow_move:
            status = f'已在{assigned[previous]}，待确认调组'
        else:
            status = '可导入'
        result.append(dict(label=label, identifier=identifier, student=student, group=group, previous=previous,
                           previousLabel=assigned.get(previous, ''), movable=movable, allowMove=allow_move,
                           skip=skipped, status=status))

    counts = Counter(row['student'] for row in result if row['student'] is not None and not row['skip'])
    for row in result:
        if not row['skip'] and counts[row['student']] > 1:
            row['status'] = '学生重复分配，请保留一条'
    return result


def group_image(ws, data, commit=False):
    from . import folder_groups
    if not data.get('section'):
        raise ValueError('请先选择当前教学班。')
    if 'text' in data and not commit:
        source = clean(data['text'])
        if len(source) > 50_000:
            raise ValueError('识别文本过长。')
        with ws.connect() as db:
            task = ws.task(db, data['task'])
            people = folder_groups.formal_students(ws, db, task, int(data['section']))
        rows = recognize_group_rows(source, people)
    else:
        rows = data.get('inputRows', data.get('rows'))
    return folder_groups.replace_group_rows(ws, data, rows, commit)
