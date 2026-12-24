import json
import re
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlsplit

from . import imports, rubrics

PROCESS_FIELDS = ('attendance', 'assignments', 'participation')
PROCESS_LABELS = ('课堂参与', '平时作业', '课堂表现')
ENTRY_COLUMNS = ('学号', '姓名', '性别', '平时成绩', '期中成绩', '期末成绩', '技能成绩', '综合成绩', '备注')
ATTENDANCE_COLUMN = re.compile(r'^(.*签到.*?)\s*[（(]\s*(\d{4})[-/](\d{1,2})[-/](\d{1,2})\s*[）)]$')
ATTENDANCE_STATUS = {
    '已签': 'present', '教师代签': 'present', '正常': 'present', '出勤': 'present',
    '未参与': 'absent', '缺勤': 'absent', '旷课': 'absent',
    '迟到': 'late', '早退': 'early', '迟到早退': 'late_early',
    '请假': 'leave', '事假': 'leave', '病假': 'leave', '公假': 'leave',
}
ATTENDANCE_DISPLAY = {'present': '出勤', 'absent': '缺勤', 'late': '迟到', 'early': '早退',
                      'late_early': '迟退', 'leave': '请假', 'unknown': '待核对'}
ROLL_CALL_WEEKS = 18
ROLL_CALL_TITLE = '华南农业大学珠江学院上课点名册'
ROLL_CALL_COLUMNS = ('序号', '行政班级', '学号', '姓名', '性别', '院(系)/部', '专业', '修读性质')
DEFAULT_ATTENDANCE_RULE = {'weeks': None, 'max_absences': 3, 'late_penalty': 2}


def rounded(value, places=2):
    return float(value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def percent_score(score, maximum):
    return Decimal(str(score)) * 100 / Decimal(str(maximum))


def assignment_average(values):
    return rounded(sum(values) / len(values)) if values and None not in values else None


def weighted(values, weights, places):
    if any(weight is None for weight in weights):
        return None
    weights = [Decimal(str(weight)) for weight in weights]
    if abs(sum(weights) - 100) > Decimal('0.000001'):
        return None
    if any(value is None and weight for value, weight in zip(values, weights)):
        return None
    return rounded(sum(Decimal(str(value or 0)) * weight for value, weight in zip(values, weights)) / 100, places)


def attendance_events(columns):
    occurrences = Counter()
    for column in columns:
        match = ATTENDANCE_COLUMN.fullmatch(column['label'])
        if not match:
            continue
        label, year, month, day = match.groups()
        try:
            day = date(int(year), int(month), int(day)).isoformat()
        except ValueError:
            continue
        identity = (day, label.strip())
        occurrences[identity] += 1
        yield (*identity, occurrences[identity]), column['value'].strip() or '空白'


def resolve_attendance(statuses):
    categories = {ATTENDANCE_STATUS.get(status, 'unknown') for status in statuses}
    return next(iter(categories)) if len(categories) == 1 else 'unknown'


def calculate_attendance(records, rule, overrides=None):
    events = defaultdict(set)
    for columns in records:
        for event, value in attendance_events(columns):
            events[event].add(value)
    for event, status in (overrides or {}).items():
        events[event] = {status}
    counts = Counter()
    details = []
    for event, statuses in sorted(events.items(), key=lambda item: item[0][0]):
        day, label, occurrence = event
        category = resolve_attendance(statuses)
        counts[category] += 1
        details.append({'date': day, 'label': label, 'occurrence': occurrence, 'status': ' / '.join(sorted(statuses)),
                        'display': ATTENDANCE_DISPLAY[category], 'needs_review': category == 'unknown'})
    absent, late, early = counts['absent'], counts['late'] + counts['late_early'], counts['early'] + counts['late_early']
    score = None
    if not details:
        status = '暂无签到记录'
    elif rule['weeks'] is None:
        status = '待设置规则'
    elif absent > rule['max_absences']:
        status = '无考试资格'
    elif counts['unknown']:
        status = '记录待核对'
    else:
        status = '有考试资格'
        deduction = Decimal(absent) * 100 / rule['weeks'] + Decimal(str(rule['late_penalty'])) * (late + early)
        score = rounded(max(Decimal(0), 100 - deduction))
    return {'present': counts['present'], 'absent': absent, 'late': late, 'early': early, 'leave': counts['leave'],
            'pending': counts['unknown'], 'score': score, 'status': status, 'details': details}


def roll_call(section, rows, events):
    ordered = sorted(events, key=lambda event: event[0])
    columns = [{'date': day, 'label': label, 'occurrence': occurrence} for day, label, occurrence in ordered]
    fields = [
        ['承担单位', section['department']], ['课程', f"[{section['course_code']}]{section['course']}"],
        ['学分', section['credits']], ['任课教师', section['teacher']],
        ['上课班级', section['code']], ['人数', len(rows)],
    ]
    body = []
    for index, row in enumerate(rows, start=1):
        details = {(d['date'], d['label'], d['occurrence']): d for d in row['attendance']['details']}
        cells = [details.get(event) for event in ordered]
        body.append({'id': row['id'], 'identity': [index, row['admin_class'], row['number'], row['name'], row['gender'],
                                                 row['faculty'], row['major'], row['study_type']],
                     'events': cells, 'remark': row['attendance']['score']})
    return {'title': ROLL_CALL_TITLE, 'term': section['term'], 'fields': fields, 'identityColumns': ROLL_CALL_COLUMNS,
            'weekCount': ROLL_CALL_WEEKS, 'columns': columns, 'rows': body}


def gradebook(ws, section_id):
    with ws.connect() as db:
        db.execute('BEGIN')
        section = db.execute('''SELECT s.id,s.offering_id,s.code,s.name,s.expected,c.code course_code,
            c.name course,t.name term,o.teacher,o.department,o.assessment,o.credits,p.details
            FROM sections s JOIN offerings o ON o.id=s.offering_id JOIN courses c ON c.id=o.course_id
            JOIN terms t ON t.id=o.term_id LEFT JOIN plans p ON p.course_id=c.id WHERE s.id=?''', (section_id,)).fetchone()
        if not section:
            raise ValueError('找不到该教学班。')
        section = dict(section)
        plan = json.loads(section.pop('details') or '{}')
        saved_rule = db.execute('SELECT weeks,max_absences,late_penalty FROM attendance_rules WHERE section_id=?',
                                (section_id,)).fetchone()
        rule = dict(saved_rule) if saved_rule else DEFAULT_ATTENDANCE_RULE
        students = db.execute('''SELECT e.id,s.number,s.name,e.admin_class,g.attendance,g.assignments,g.participation
            FROM enrollments e JOIN students s ON s.id=e.student_id LEFT JOIN grade_inputs g ON g.enrollment_id=e.id
            WHERE e.section_id=? AND e.identity_status='confirmed' AND e.id NOT IN (SELECT enrollment_id FROM roster_removed) ORDER BY s.number''', (section_id,)).fetchall()
        sign_ins = defaultdict(list)
        overrides = defaultdict(dict)
        for row in db.execute('''SELECT a.* FROM attendance_overrides a JOIN enrollments e ON e.id=a.enrollment_id
            WHERE e.section_id=?''', (section_id,)):
            overrides[row['enrollment_id']][row['date'], row['label'], row['occurrence']] = row['status']
        student_fields = defaultdict(lambda: defaultdict(set))
        event_order = {}
        for row in db.execute('''SELECT r.enrollment_id,r.details,s.kind FROM imported_rows r
            JOIN sources s ON s.id=r.source_id JOIN enrollments e ON e.id=r.enrollment_id
            WHERE e.section_id=? AND e.identity_status='confirmed' ORDER BY s.id''', (section_id,)):
            columns = json.loads(row['details']).get('columns', [])
            if row['kind'] == '学习通签到':
                sign_ins[row['enrollment_id']].append(columns)
                event_order.update(dict.fromkeys(key for key, _ in attendance_events(columns)))
            for field, value in imports.identity_values(columns):
                student_fields[row['enrollment_id']][field].add(value)
        tasks = defaultdict(list)
        for row in db.execute('''SELECT t.id,COALESCE(a.title,t.title) title,t.kind FROM tasks t
            LEFT JOIN assignment_task_sections a ON a.task_id=t.id AND a.section_id=?
            WHERE t.offering_id=? AND (a.task_id IS NOT NULL OR NOT EXISTS
                (SELECT 1 FROM assignment_task_sections b WHERE b.task_id=t.id))
            AND NOT EXISTS (SELECT 1 FROM assignment_removed_columns r WHERE r.task_id=t.id AND r.section_id=?)
            ORDER BY id''', (section_id, section['offering_id'], section_id)):
            tasks[row['kind']].append({'id': row['id'], 'title': row['title']})
        selected = db.execute('SELECT task_id FROM grade_final_tasks WHERE offering_id=?', (section['offering_id'],)).fetchone()
        finals = tasks['期末作品']
        final_task = finals[0] if len(finals) == 1 else next((task for task in finals if selected and task['id'] == selected[0]), None)
        from .film_reviews import linked_member_totals
        linked = linked_member_totals(db, section_id=section_id)
        scores = {}
        for row in db.execute('''SELECT x.id,x.enrollment_id,x.task_id,x.score,x.rubric FROM scores x
            JOIN enrollments e ON e.id=x.enrollment_id JOIN tasks t ON t.id=x.task_id
            WHERE e.section_id=? AND t.offering_id=?''', (section_id, section['offering_id'])):
            maximum = rubrics.task_maximum(json.loads(row['rubric']))
            if row['id'] in linked:
                value = linked[row['id']]
                scores[row['enrollment_id'], row['task_id']] = Decimal(str(value)) if value is not None else None
            else:
                scores[row['enrollment_id'], row['task_id']] = percent_score(row['score'], maximum)
        templates = [row['path'] for row in db.execute('''SELECT path FROM sources WHERE kind='归档模板'
            AND (offering_id IS NULL OR offering_id=?) AND (section_id IS NULL OR section_id=?)
            AND label LIKE '%过程性考核成绩登记表%.xlsx' ORDER BY section_id DESC,offering_id DESC,id DESC''',
            (section['offering_id'], section_id))]

    rows = []
    for student in students:
        student = dict(student)
        enrollment = student['id']
        manual = {field: student.pop(field) for field in PROCESS_FIELDS}
        attendance = calculate_attendance(sign_ins[enrollment], rule, overrides[enrollment])
        assignments = tasks['平时作业']
        assignment_values = [scores.get((enrollment, task['id'])) for task in assignments]
        assignment = assignment_average(assignment_values)
        defaults = {'attendance': attendance['score'], 'assignments': assignment, 'participation': None}
        values = {field: defaults[field] if manual[field] is None else manual[field] for field in PROCESS_FIELDS}
        ineligible = attendance['status'] == '无考试资格'
        final_value = scores.get((enrollment, final_task['id'])) if final_task and not ineligible else None
        final = rounded(final_value) if final_value is not None else None
        values['final'] = final
        process = weighted([values[field] for field in PROCESS_FIELDS], [plan.get(field) for field in PROCESS_FIELDS], 0)
        total = None if ineligible else weighted([process, final], [plan.get('process'), plan.get('final')], 2)
        identity_values = {field: next(iter(found)) if len(found) == 1 else None
                           for field in ('gender', 'faculty', 'major', 'study_type')
                           for found in [student_fields[enrollment][field]]}
        entry = [student['number'], student['name'], identity_values['gender'], process, None, final, None, total,
                 attendance['status'] if ineligible else None]
        rows.append({**student, **identity_values, 'manual': manual, 'defaults': defaults, 'attendance': attendance,
                     'values': values, 'process': process, 'total': total, 'entry': entry})
    return {'section': section, 'plan': plan, 'tasks': dict(tasks), 'finalTask': final_task,
            'entryColumns': ENTRY_COLUMNS, 'attendanceRule': rule, 'rollCall': roll_call(section, rows, event_order),
            'rows': rows}, templates


def save_inputs(ws, section, updates):
    if not isinstance(updates, list) or not updates:
        raise ValueError('没有需要保存的成绩修改。')
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        enrolled = {row[0] for row in db.execute('SELECT id FROM enrollments WHERE section_id=? AND id NOT IN (SELECT enrollment_id FROM roster_removed)', (section,))}
        for update in updates:
            if not isinstance(update, dict) or update.get('student') not in enrolled or update.get('field') not in PROCESS_FIELDS:
                raise ValueError('成绩项或学生不在当前教学班登记表中。')
            field = update['field']
            value = update['value']
            if value is not None:
                value = rounded(Decimal(str(rubrics.numeric(value))))
            db.execute(f'''INSERT INTO grade_inputs(enrollment_id,{field}) VALUES(?,?)
                ON CONFLICT(enrollment_id) DO UPDATE SET {field}=excluded.{field}''', (update['student'], value))
    return gradebook(ws, section)[0]


def set_final_task(ws, section, task_id):
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        task = db.execute("""SELECT t.offering_id FROM tasks t JOIN sections s ON s.offering_id=t.offering_id
            WHERE s.id=? AND t.id=? AND t.kind='期末作品'""", (section, task_id)).fetchone()
        if not task:
            raise ValueError('请选择当前课程的期末评阅任务。')
        db.execute('''INSERT INTO grade_final_tasks(offering_id,task_id) VALUES(?,?)
            ON CONFLICT(offering_id) DO UPDATE SET task_id=excluded.task_id''', (task['offering_id'], task_id))
    return gradebook(ws, section)[0]


def save_attendance_rule(ws, section, data):
    weeks = rubrics.numeric(data['weeks'], 16)
    maximum = rubrics.numeric(data['max_absences'], 16)
    late_penalty = rubrics.numeric(data['late_penalty'])
    if weeks < 8 or not weeks.is_integer() or not maximum.is_integer():
        raise ValueError('课程周数须为 8 至 16 的整数，允许缺勤次数须为整数。')
    with ws.connect() as db:
        if not db.execute('SELECT 1 FROM sections WHERE id=?', (section,)).fetchone():
            raise ValueError('找不到该教学班。')
        db.execute('''INSERT INTO attendance_rules VALUES(?,?,?,?) ON CONFLICT(section_id) DO UPDATE SET
            weeks=excluded.weeks,max_absences=excluded.max_absences,late_penalty=excluded.late_penalty''',
            (section, int(weeks), int(maximum), late_penalty))
    return gradebook(ws, section)[0]


def save_attendance_status(ws, data):
    section, student = data['section'], data['student']
    status = data['status']
    if status not in ('出勤', '请假', '缺勤', '迟到', '早退', '迟到早退'):
        raise ValueError('请选择有效的考勤状态。')
    event = {key: data['event'][key] for key in ('date', 'label', 'occurrence')}
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        book = gradebook(ws, section)[0]
        student_row = next((row for row in book['rollCall']['rows'] if row['id'] == student), None)
        if student_row is None or event not in book['rollCall']['columns']:
            raise ValueError('学生或签到活动不在当前教学班，请刷新考勤表。')
        index = book['rollCall']['columns'].index(event)
        current = student_row['events'][index]
        if (current['status'] if current else None) != data.get('original'):
            raise ValueError('该考勤记录已变化，请刷新考勤表后再修改。')
        db.execute('''INSERT INTO attendance_overrides VALUES(?,?,?,?,?)
            ON CONFLICT(enrollment_id,date,label,occurrence) DO UPDATE SET status=excluded.status''',
                   (student, event['date'], event['label'], event['occurrence'], status))
    return gradebook(ws, section)[0]


def save_portal(ws, url):
    if not isinstance(url, str):
        raise ValueError('请输入教务系统网址。')
    url = url.strip()
    if url:
        parsed = urlsplit(url)
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username is not None
                or re.search(r'[\s\\\x00-\x1f\x7f]', url) or len(url) > 2048):
            raise ValueError('请填写以 http:// 或 https:// 开头的教务系统网址。')
        _ = parsed.port
    with ws.connect() as db:
        db.execute('''INSERT INTO academic_portal VALUES(1,?) ON CONFLICT(id) DO UPDATE SET url=excluded.url''', (url,))
    return {'url': url}
