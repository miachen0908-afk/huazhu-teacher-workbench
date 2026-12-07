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
    return [dict(row) for row in db.execute("""SELECT g.* FROM work_groups g WHERE task_id=?
        AND (identity NOT LIKE 'class:%' OR identity LIKE ?)
        AND NOT EXISTS (SELECT 1 FROM group_members m JOIN enrollments e ON e.id=m.enrollment_id
                        WHERE m.group_id=g.id AND e.section_id<>?)
        AND (identity LIKE ? OR EXISTS(SELECT 1 FROM group_members m WHERE m.group_id=g.id))""",
        (task['id'],f'class:{section}:%',section,f'class:{section}:%'))]


def review_roster(ws, db, task):
    students = ws.students(db, task['offering_id'])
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


def collect_work_paths(values):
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
            if path.suffix.lower() not in KINDS:issue('不支持的文件格式',path);return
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


def work_selection_batch(ws,data,commit=False):
    values=data.get('rows') if commit else data.get('paths')
    if not isinstance(values,list) or not 0<len(values)<=200:
        raise ValueError('每批请提交 1 至 200 个作品文件。')
    partial=data.get('partial') is True
    candidates={};failed=[]
    for value in values:
        raw=value.get('path','') if commit and isinstance(value,dict) else value
        try:
            path=path_input(str(raw).strip().strip('"'))
            if path.suffix.lower() not in KINDS or path.name.startswith(('.', '~$')):
                raise ValueError(f'不支持的作品文件：{path.name}')
            candidates.setdefault(os.path.normcase(str(path)),(path,value))
        except (ValueError,OSError) as error:
            if not partial:raise
            failed.append({'path':str(raw),'error':str(error)})

    with ws.connect() as db:
        if commit:db.execute('BEGIN IMMEDIATE')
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
                kind='分工表' if re.search('分工|成员表',path.stem) else KINDS[path.suffix.lower()]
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
                        (task['id'],group,student,str(path),path.name,kind,method,int((edited and not value.get('automatic_group')) or bool(current and current['manual'])),'',packed(metadata)))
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
    with ws.connect() as db:
        if commit:
            db.execute('BEGIN IMMEDIATE')
        task = ws.task(db, data['task'])
        students, groups, memberships = review_roster(ws, db, task)
        if 'text' in data and not commit:
            source = clean(data['text'])
            if len(source) > 50_000:
                raise ValueError('识别文本过长，请分批导入。')
            rows = recognize_group_rows(source, students)
        else:
            rows = data['rows']
        if not isinstance(rows, list) or len(rows) > 600:
            raise ValueError('一次最多核对 600 条组员记录，请分批导入。')
        checked = reviewed_groups(rows, students, groups, memberships)
        if not commit:
            return {'rows': checked}
        selected = [row for row in checked if not row['skip']]
        if not selected or any(row['status'] != '可导入' for row in selected):
            raise ValueError('请重新核对名单，修正或跳过待核对条目后再导入。')
        if any(row['previous'] != requested.get('previous') or row['group'] != requested.get('group')
               for row, requested in zip(checked, rows) if not row['skip']):
            raise ValueError('已有分组已变化，请重新核对后再导入。')
        roster = {student['id']: student for student in students}
        for row in selected:
            label = row['label']
            candidates = matching_groups(groups, label)
            if len(candidates) > 1:
                raise ValueError(f'{label} 对应多个小组，请使用完整组名。')
            if candidates:
                group = candidates[0]['id']
            else:
                group = ws.group(db, task['id'], label, 'list:' + label)
                groups.append(dict(id=group, label=label))
            student = row['student']
            ws.set_member(db, task['id'], group, student, True)
            for identifier in {roster[student]['number'], roster[student]['name']}:
                ws.clear_group_issue(db, task['id'], identifier)
        return {'matched': len(selected), 'skipped': len(checked) - len(selected)}
