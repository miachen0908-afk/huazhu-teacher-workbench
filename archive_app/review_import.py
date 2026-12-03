import os
import re
from collections import Counter
from pathlib import Path

from .imports import clean
from .media import KINDS, video_metadata
from .workspace import group_number, match_student, matching_groups, packed, path_input


GROUP_HEADING = re.compile(r'(?:第\s*)?(?:[零一二三四五六七八九十两0-9]\s*)+组')
MEMBER_SEPARATORS = re.compile(r'[,，、/|｜;；:：.。]+|\s{2,}')
NAME_TOKEN = re.compile(r'[\u3400-\u9fff·]+')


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
    labels = [path.stem, *(parent.name for parent in path.parents)]
    label = next((label for label in labels if group_number(label) is not None or
                  any(clean(item['label']) == clean(label) for item in groups)), '')
    candidates = matching_groups(groups, label) if label else []
    group = candidates[0]['id'] if len(candidates) == 1 else None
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


def work_selection(ws, data, commit=False):
    values = data['rows'] if commit else data['paths']
    if not isinstance(values, list) or not 0 < len(values) <= 200:
        raise ValueError('请一次选择 1 至 200 个作品文件。')
    candidates = {}
    for value in values:
        raw = value['path'] if commit else value
        path = path_input(str(raw).strip().strip('"'))
        if path.suffix.lower() not in KINDS or path.name.startswith(('.', '~$')):
            raise ValueError(f'不支持的作品文件：{path.name}')
        candidates.setdefault(os.path.normcase(str(path)), (path, value))

    with ws.connect() as db:
        if commit:
            db.execute('BEGIN IMMEDIATE')
        task = ws.task(db, data['task'])
        students, groups, memberships = review_roster(ws, db, task)
        preview = []
        changed = False
        for path, value in candidates.values():
            current = db.execute('SELECT * FROM work_files WHERE task_id=? AND path=?',
                                 (task['id'], str(path))).fetchone()
            baseline = file_baseline(current)
            kind = '分工表' if re.search('分工|成员表', path.stem) else KINDS[path.suffix.lower()]
            if current and (current['manual'] or current['group_id'] or current['enrollment_id']):
                group, student, method = current['group_id'], current['enrollment_id'], current['match']
            else:
                group, student, method = file_candidate(path, kind, students, groups, memberships)
            if not commit:
                preview.append(dict(path=str(path), name=path.name, kind=kind, group=group, student=student,
                                    status=method, baseline=baseline))
                continue

            if baseline != value.get('baseline'):
                raise ValueError(f'{path.name} 的关联已变化，请重新预览。')
            edited = value.get('edited') is True
            if edited:
                group, student = value.get('group'), value.get('student')
                method = '手动关联学生' if student else ('手动关联小组' if group else '待匹配（已手动清空）')
            elif (group, student) != (value.get('group'), value.get('student')):
                raise ValueError(f'{path.name} 的推荐关联已变化，请重新预览。')
            if edited or not current:
                ws.validate_target(db, task, group, student)
                if group and student and memberships.get(student) not in (None, group):
                    raise ValueError(f'{path.name} 所选学生已在其他小组，请调整文件的关联对象。')
            if current and current['available'] and not edited:
                if (group, student, method) == (current['group_id'], current['enrollment_id'], current['match']):
                    continue
            metadata = (video_metadata(path) if kind == '视频' else {}) | {'bytes': path.stat().st_size}
            db.execute('''INSERT INTO work_files(task_id,group_id,enrollment_id,path,name,kind,match,manual,root,metadata)
                VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(task_id,path) DO UPDATE SET group_id=excluded.group_id,
                enrollment_id=excluded.enrollment_id,kind=excluded.kind,match=excluded.match,manual=excluded.manual,
                available=1,metadata=excluded.metadata''',
                       (task['id'], group, student, str(path), path.name, kind, method,
                        int(edited or bool(current and current['manual'])), '', packed(metadata)))
            changed = True
        if changed:
            ws.mark_duplicates(db, task['id'])
        return {'files': len(candidates)} if commit else {'rows': preview}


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
