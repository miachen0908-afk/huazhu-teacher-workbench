"""Maintain the current course roster while retaining historical enrollments."""
import hashlib
from collections import Counter

from . import imports
from .workspace import packed


def change(ws, section, operation, *, path=None, data=None, commit=False):
    data = data or {}
    if operation == 'replace':
        rows = imports.roster(path, strict=True)
        if any('签到' in row['sheet'] for row in rows):
            raise ValueError('请使用正式学生名单。签到明细请从成绩计算的考勤入口导入。')
    elif operation == 'add':
        rows = [{key: imports.clean(data.get(key) or '') for key in ('number', 'name', 'admin_class')}]
    else:
        rows = []
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE' if commit else 'BEGIN')
        record = db.execute('SELECT offering_id FROM sections WHERE id=?', (section,)).fetchone()
        if not record:
            raise ValueError('请先选择教学班。')
        current = {person['id']: person for person in ws.students(db, record['offering_id'])
                   if person['section_id'] == section}
        if commit:
            db.execute('DELETE FROM roster_checks WHERE section_id=?', (section,))
        if operation == 'remove':
            if data['student'] not in current:
                raise ValueError('名册已变化，请重新打开。')
            db.execute('INSERT INTO roster_removed VALUES(?)', (data['student'],))
            return {'count': 1}

        counts = Counter(row['number'] for row in rows)
        by_number = {person['number']: person for person in current.values()}
        issues, kept, added = [], [], []
        for row in rows:
            number, name = row['number'], row['name']
            known = db.execute('SELECT name FROM students WHERE number=?', (number,)).fetchone()
            if not number or not name:
                issues.append(f'{number or name or "空白记录"} 缺少学号或姓名')
            elif counts[number] > 1:
                issues.append(f'{number} 学号重复')
            elif known and known['name'] != name:
                other = db.execute("""SELECT 1 FROM enrollments e JOIN students s ON s.id=e.student_id
                    WHERE s.number=? AND e.section_id<>?""", (number, section)).fetchone()
                if other:
                    issues.append(f'{number} 姓名与其他班级的记录冲突（{known["name"]}）')
            if number in by_number and by_number[number]['identity_status'] == 'confirmed':
                kept.append(row)
            else:
                added.append(row)
        if operation == 'add' and kept:
            issues.append('该学号已在当前班级名册中。')
        removed = [person for person in current.values() if person['number'] not in counts] if operation == 'replace' else []
        signature = hashlib.sha256(packed([section, rows, current, issues]).encode()).hexdigest()
        result = dict(added=added, kept=kept, removed=removed, issues=list(dict.fromkeys(issues)), signature=signature)
        if not commit:
            return result
        if operation == 'replace' and data.get('signature') != signature:
            raise ValueError('名单文件或当前名册已变化，请重新预览。')
        if issues:
            raise ValueError('请修正名单冲突。' + '；'.join(result['issues'][:5]))

        source = ws.source(db, '学生名单', path or '手动新增名册', record['offering_id'], section)
        for row in rows:
            student = db.execute("""INSERT INTO students(number,name) VALUES(?,?) ON CONFLICT(number)
                DO UPDATE SET name=excluded.name RETURNING id""", (row['number'], row['name'])).fetchone()[0]
            enrollment = db.execute("""INSERT INTO enrollments(section_id,student_id,admin_class) VALUES(?,?,?)
                ON CONFLICT(section_id,student_id) DO UPDATE SET
                admin_class=COALESCE(NULLIF(excluded.admin_class,''),enrollments.admin_class),
                identity_status='confirmed' RETURNING id""", (section, student, row['admin_class'])).fetchone()[0]
            db.execute('DELETE FROM roster_removed WHERE enrollment_id=?', (enrollment,))
            db.execute("""INSERT INTO imported_rows VALUES(?,?,?) ON CONFLICT(source_id,enrollment_id)
                DO UPDATE SET details=excluded.details""", (source, enrollment, packed({
                    'sheet': row.get('sheet', '手动新增'), 'columns': row.get('columns', {})})))
        db.executemany('INSERT INTO roster_removed VALUES(?)', [(person['id'],) for person in removed])
    return {'count': len(rows)}


def roster_check(db, section, signature=None):
    record = db.execute('SELECT expected FROM sections WHERE id=?', (section,)).fetchone()
    if not record:
        raise ValueError('请选择有效教学班。')
    people = [dict(row) for row in db.execute("""SELECT e.id, s.number, s.name, e.admin_class, e.identity_status
        FROM enrollments e JOIN students s ON s.id=e.student_id WHERE e.section_id=?
        AND e.id NOT IN (SELECT enrollment_id FROM roster_removed)
        ORDER BY s.number, e.id""", (section,))]
    count = sum(person['identity_status']=='confirmed' for person in people)
    current = hashlib.sha256(packed([section,record['expected'],people]).encode()).hexdigest()
    if signature is not None:
        if signature != current:
            raise ValueError('名单或课表人数已变化，请重新核对。')
        if not count or any(p['identity_status']!='confirmed' or not p['number'] for p in people):
            raise ValueError('请先核对待确认人员及学号。')
        db.execute("""INSERT INTO roster_checks(section_id,signature) VALUES(?,?)
            ON CONFLICT(section_id) DO UPDATE SET signature=excluded.signature, checked_at=CURRENT_TIMESTAMP""",
            (section,current))
    saved = db.execute('SELECT signature,checked_at FROM roster_checks WHERE section_id=?', (section,)).fetchone()
    return dict(people=people,expected=record['expected'],count=count,signature=current,
                checkedAt=saved['checked_at'] if saved and saved['signature']==current else None)
