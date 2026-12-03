import hashlib
import json
from collections import Counter, defaultdict

from . import imports
from .assignment_import import cell, uploaded_workbook
from .grades import ATTENDANCE_STATUS, attendance_events, resolve_attendance
from .workspace import packed


def sign_in_table(rows):
    aliases = imports.ROSTER_ALIASES
    for offset, header in enumerate(rows):
        number = next((index for index, label in enumerate(header) if label in aliases['number']), None)
        if number is None:
            continue
        columns = [{'label': label, 'value': ''} for label in header]
        events = [key for key, _ in attendance_events(columns)]
        if not events:
            continue
        name = next((index for index, label in enumerate(header) if label in aliases['name']), None)
        body = [(index, row) for index, row in enumerate(rows[offset + 1:], start=offset + 2)
                if cell(row, number) or cell(row, name)]
        return header, number, name, events, body
    return None


def evaluate(ws, db, section, table):
    header, number, name, _, body = table
    roster = {student['number']: student for student in ws.students(db, section['offering_id'])
              if student['section_id'] == section['id']}
    previous = defaultdict(lambda: defaultdict(set))
    identities = defaultdict(set)
    for row in db.execute('''SELECT r.enrollment_id,r.details FROM imported_rows r JOIN sources s ON s.id=r.source_id
        JOIN enrollments e ON e.id=r.enrollment_id WHERE e.section_id=? AND s.kind='学习通签到' ''', (section['id'],)):
        columns = json.loads(row['details']).get('columns', [])
        identities[row['enrollment_id']].update(imports.identity_values(columns))
        for event, status in attendance_events(columns):
            previous[row['enrollment_id']][event].add(status)
    occurrences = Counter(cell(row, number) for _, row in body)
    counts = dict.fromkeys(('matched', 'unmatched', 'pending', 'new', 'duplicate'), 0)
    issues = []
    changes = {}
    for position, row in body:
        student_number, student_name = cell(row, number), cell(row, name)
        student = roster.get(student_number)
        if student_number and occurrences[student_number] > 1:
            issue = '文件中学号重复'
        elif not student:
            issue = '本班名单未匹配'
        elif student_name and imports.clean(student['name']) != student_name:
            issue = '姓名与本班名单不符'
        else:
            issue = ''
        if issue:
            counts['unmatched'] += 1
            issues.append({'row': position, 'number': student_number, 'name': student_name, 'reason': issue})
            continue
        counts['matched'] += 1
        enrollment = student['id']
        columns = [{'label': label, 'value': cell(row, index)} for index, label in enumerate(header) if label]
        has_changes = bool(set(imports.identity_values(columns)) - identities[enrollment])
        for event, value in attendance_events(columns):
            observed = previous[enrollment].get(event, set())
            counts['new' if not observed else 'duplicate'] += 1
            has_changes |= value not in observed
            if resolve_attendance(observed | {value}) == 'unknown':
                counts['pending'] += 1
                reason = '签到状态冲突' if len({ATTENDANCE_STATUS.get(status) for status in observed | {value}}) > 1 else '签到状态为空或无法识别'
                issues.append({'row': position, 'number': student_number, 'name': student_name or student['name'],
                               'event': f'{event[0]} {event[1]}（第 {event[2]} 条）', 'value': ' / '.join(sorted(observed | {value})),
                               'reason': reason})
        if has_changes:
            changes[enrollment] = columns
    return counts, issues, changes


def attendance_action(ws, data):
    name, fingerprint, workbooks = uploaded_workbook(data, 'attendance')
    phase = data.get('phase')
    tables = {sheet: table for sheet, rows in workbooks if (table := sign_in_table(rows)) is not None}
    if not tables:
        raise ValueError('找不到含学号及签到日期列的表格。请选择学习通签到详情统计。')
    if phase not in ('preview', 'commit'):
        raise ValueError('无效的导入阶段。')
    selected = data.get('sheet') or next(iter(tables))
    if selected not in tables:
        raise ValueError('请选择包含签到记录的工作表。')
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE' if phase == 'commit' else 'BEGIN')
        section = db.execute('SELECT id,offering_id,code FROM sections WHERE id=?', (data['section'],)).fetchone()
        if not section:
            raise ValueError('请选择教学班。')
        table = tables[selected]
        counts, issues, changes = evaluate(ws, db, section, table)
        signature = hashlib.sha256(packed([fingerprint, section['id'], selected, counts, issues, changes]).encode()).hexdigest()
        if phase == 'preview':
            events = [{'date': day, 'label': label, 'occurrence': occurrence}
                      for day, label, occurrence in sorted(table[3], key=lambda event: event[0])]
            return {'sheet': selected, 'sheets': list(tables), 'events': events, 'counts': counts, 'issues': issues[:400],
                    'issueCount': len(issues), 'signature': signature, 'canSave': bool(changes), 'section': section['code']}
        if signature != data.get('signature'):
            raise ValueError('文件或现有考勤已变化，请重新预览。')
        if changes:
            source = ws.source(db, '学习通签到', f'upload:{fingerprint}/{selected}/{name}', section['offering_id'], section['id'])
            db.executemany('''INSERT INTO imported_rows(source_id,enrollment_id,details) VALUES(?,?,?)
                ON CONFLICT(source_id,enrollment_id) DO UPDATE SET details=excluded.details''',
                           ((source, enrollment, packed({'sheet': selected, 'columns': columns})) for enrollment, columns in changes.items()))
        return {'counts': counts, 'imported': len(changes)}
