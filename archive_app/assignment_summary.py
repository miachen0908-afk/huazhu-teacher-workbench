import json
import re
import hashlib
from collections import defaultdict

from .grades import assignment_average, percent_score
from . import rubrics
from .rubrics import task_maximum
from .workspace import packed


def appraisal_title(section):
    return f"大湾区电影学院 {section['course']}（{section['name']}）平时作业点评表"


def column_revision(db, section_id, task):
    scores = [dict(row) for row in db.execute('''SELECT x.*,
        (SELECT max(id) FROM score_history WHERE score_id=x.id) history FROM scores x
        JOIN enrollments e ON e.id=x.enrollment_id WHERE e.section_id=? AND x.task_id=? ORDER BY x.id''',
        (section_id, task['id']))]
    return hashlib.sha256(packed([dict(task), scores]).encode()).hexdigest()


def save_sheet(ws, section_id, data):
    columns, comments = data.get('columns', []), data.get('comments', [])
    if not isinstance(columns, list) or not isinstance(comments, list) or not (columns or comments):
        raise ValueError('没有需要保存的修改。')
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        for column in columns:
            if not isinstance(column, dict):
                raise ValueError('成绩列格式无效。')
            change_column_in_db(ws, db, section_id, column['task'], {**column, 'operation': 'save'})
        if comments:
            save_comments_in_db(db, section_id, comments)
    return read_summary(ws, section_id)


def read_summary(ws, section_id):
    with ws.connect() as db:
        db.execute('BEGIN')
        section = db.execute('''SELECT s.id,s.offering_id,s.code,s.name,c.name course,c.code course_code,
            t.name term,o.department,o.teacher FROM sections s JOIN offerings o ON o.id=s.offering_id
            JOIN courses c ON c.id=o.course_id JOIN terms t ON t.id=o.term_id WHERE s.id=?''',
            (section_id,)).fetchone()
        if section is None:
            raise ValueError('找不到该教学班。')
        tasks = [dict(row) for row in db.execute("""SELECT t.id,COALESCE(a.title,t.title) title,t.rubric FROM tasks t
            LEFT JOIN assignment_task_sections a ON a.task_id=t.id AND a.section_id=?
            WHERE t.offering_id=? AND t.kind='平时作业'
            AND (a.task_id IS NOT NULL OR NOT EXISTS (SELECT 1 FROM assignment_task_sections b WHERE b.task_id=t.id))
            AND NOT EXISTS (SELECT 1 FROM assignment_removed_columns r WHERE r.task_id=t.id AND r.section_id=?) ORDER BY id""",
                                                (section_id, section['offering_id'], section_id))]
        for task in tasks:
            task['revision'] = column_revision(db, section_id, task)
            task['maximum'] = task_maximum(json.loads(task.pop('rubric')))
        students = db.execute('''SELECT e.id,s.number,s.name,COALESCE(a.comment,'') comment, h.enrollment_id IS NULL AS included FROM enrollments e
            JOIN students s ON s.id=e.student_id LEFT JOIN assignment_summaries a ON a.enrollment_id=e.id
            LEFT JOIN assignment_hidden_students h ON h.enrollment_id=e.id
            WHERE e.section_id=? AND e.id NOT IN (SELECT enrollment_id FROM roster_removed) ORDER BY s.number''', (section_id,)).fetchall()
        scores = defaultdict(dict)
        for row in db.execute('''SELECT x.enrollment_id,x.task_id,x.score,x.rubric,x.appraisal,x.teacher_note
            FROM scores x JOIN enrollments e ON e.id=x.enrollment_id JOIN tasks t ON t.id=x.task_id
            WHERE e.section_id=? AND t.offering_id=? AND t.kind='平时作业' ''', (section_id, section['offering_id'])):
            maximum = task_maximum(json.loads(row['rubric']))
            scores[row['enrollment_id']][row['task_id']] = {
                'score': row['score'], 'maximum': maximum, 'appraisal': row['appraisal'], 'teacher_note': row['teacher_note'],
            }
    rows = []
    for student in students:
        if not student['included']:
            continue
        details = [scores[student['id']].get(task['id']) for task in tasks]
        average = assignment_average([percent_score(score['score'], score['maximum']) if score is not None else None
                                      for score in details])
        rows.append({**dict(student), 'scores': details, 'average': average})
    return {'title': appraisal_title(section), 'section': dict(section), 'tasks': tasks, 'rows': rows,
            'levels': rubrics.LEVELS, 'roster': [dict(student) for student in students]}


def edit_roster(ws, section_id, data):
    selected = data.get('selected')
    if not isinstance(selected, list) or any(type(value) is not int for value in selected):
        raise ValueError('请选择本班学生。')
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute('SELECT 1 FROM sections WHERE id=?', (section_id,)).fetchone():
            raise ValueError('找不到该教学班。')
        students = {row[0] for row in db.execute('SELECT id FROM enrollments WHERE section_id=? AND id NOT IN (SELECT enrollment_id FROM roster_removed)', (section_id,))}
        if set(data.get('original', [])) != students or not set(selected) <= students:
            raise ValueError('本班名单已变化，请重新打开编辑。')
        number = str(data.get('number', '')).strip()
        name = str(data.get('name', '')).strip()
        if number or name:
            if not number or not name:
                raise ValueError('新增学生须填写学号和姓名。')
            existing = db.execute('SELECT id,name FROM students WHERE number=?', (number,)).fetchone()
            if existing and existing['name'] != name:
                raise ValueError('该学号已有其他姓名，请核对。')
            student = existing['id'] if existing else db.execute(
                'INSERT INTO students(number,name) VALUES(?,?) RETURNING id', (number,name)).fetchone()[0]
            enrollment = db.execute(
                """INSERT INTO enrollments(section_id,student_id) VALUES(?,?)
                   ON CONFLICT(section_id,student_id) DO UPDATE SET student_id=excluded.student_id RETURNING id""",
                (section_id,student)).fetchone()[0]
            students.add(enrollment)
            selected.append(enrollment)
        db.execute('DELETE FROM assignment_hidden_students WHERE enrollment_id IN (SELECT id FROM enrollments WHERE section_id=?)',
                   (section_id,))
        db.executemany('INSERT INTO assignment_hidden_students VALUES(?)',
                       ((student,) for student in students - set(selected)))
    return read_summary(ws, section_id)


def change_column(ws, section_id, task_id, data):
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        change_column_in_db(ws, db, section_id, task_id, data)
    return read_summary(ws, section_id)


def change_column_in_db(ws, db, section_id, task_id, data):
    task = ws.task(db, task_id)
    if task['kind'] != '平时作业' or not db.execute(
            'SELECT 1 FROM sections WHERE id=? AND offering_id=?', (section_id, task['offering_id'])).fetchone():
        raise ValueError('请选择当前教学班的平时作业。')
    if db.execute('SELECT 1 FROM assignment_removed_columns WHERE section_id=? AND task_id=?',
                  (section_id, task_id)).fetchone():
        raise ValueError('该列已删除，请刷新页面。')
    scope = db.execute('SELECT title FROM assignment_task_sections WHERE task_id=? AND section_id=?',
                       (task_id,section_id)).fetchone()
    if scope is None and db.execute('SELECT 1 FROM assignment_task_sections WHERE task_id=?', (task_id,)).fetchone():
        raise ValueError('该作业不属于当前教学班。')
    reference = {'id': task_id, 'title': scope['title'] if scope else task['title'], 'rubric': packed(task['rubric'])}
    # Read the stored JSON verbatim for the same revision used by the summary.
    reference['rubric'] = db.execute('SELECT rubric FROM tasks WHERE id=?', (task_id,)).fetchone()[0]
    if data.get('revision') != column_revision(db, section_id, reference):
        raise ValueError('该列成绩已变化，请刷新后重试。')
    students = {row[0] for row in db.execute('SELECT id FROM enrollments WHERE section_id=? AND id NOT IN (SELECT enrollment_id FROM roster_removed)', (section_id,))}
    if data.get('operation') == 'delete':
        for enrollment in students:
            remove_person_score(db, task_id, enrollment)
        db.execute('INSERT INTO assignment_removed_columns VALUES(?,?)', (section_id, task_id))
    elif data.get('operation') == 'save':
        updates = data.get('updates')
        if not isinstance(updates, list) or not updates:
            raise ValueError('没有需要保存的成绩修改。')
        for update in updates:
            if not isinstance(update, dict) or type(update.get('student')) is not int or update['student'] not in students:
                raise ValueError('成绩对应的学生不在当前教学班。')
            enrollment = update['student']
            value = update.get('score')
            if value is None:
                remove_person_score(db, task_id, enrollment)
                continue
            previous = db.execute('SELECT rubric,teacher_note FROM scores WHERE task_id=? AND enrollment_id=?',
                                  (task_id, enrollment)).fetchone()
            snapshot = json.loads(previous['rubric']) if previous else task['rubric']
            maximum = task_maximum(snapshot)
            score = rubrics.numeric(value, maximum)
            score_task = {**task, 'rubric': snapshot}
            appraisal = rubrics.appraisal_text(rubrics.overall_words(snapshot, score))
            ws.record_score(db, score_task, enrollment, None, score, [], appraisal,
                            previous['teacher_note'] if previous else '', total_only=True)
    else:
        raise ValueError('无效的成绩列操作。')


def remove_person_score(db, task_id, enrollment):
    db.execute('DELETE FROM score_history WHERE score_id IN (SELECT id FROM scores WHERE task_id=? AND enrollment_id=?)',
               (task_id, enrollment))
    db.execute('DELETE FROM scores WHERE task_id=? AND enrollment_id=?', (task_id, enrollment))


def save_comments(ws, section_id, updates):
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        save_comments_in_db(db, section_id, updates)
    return read_summary(ws, section_id)


def save_comments_in_db(db, section_id, updates):
    if not isinstance(updates, list) or not updates:
        raise ValueError('没有需要保存的综合点评。')
    current = {row['id']: row['comment'] for row in db.execute('''SELECT e.id,COALESCE(a.comment,'') comment
        FROM enrollments e LEFT JOIN assignment_summaries a ON a.enrollment_id=e.id WHERE e.section_id=?''',
        (section_id,))}
    for update in updates:
        if not isinstance(update, dict):
            raise ValueError('综合点评格式无效。')
        student = update.get('student')
        comment = update.get('comment')
        if type(student) is not int or student not in current or not isinstance(comment, str):
            raise ValueError('点评对应的学生不在当前教学班。')
        if current[student] != update.get('original'):
            raise ValueError('综合点评已更新，请刷新后核对再保存。')
        comment = comment.replace('\r\n', '\n').replace('\r', '\n').strip()
        if len(comment) > 32767 or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', comment):
            raise ValueError('综合点评包含 Excel 无法保存的字符或超出单元格长度。')
        if comment:
            db.execute('''INSERT INTO assignment_summaries VALUES(?,?) ON CONFLICT(enrollment_id)
                DO UPDATE SET comment=excluded.comment''', (student, comment))
        else:
            db.execute('DELETE FROM assignment_summaries WHERE enrollment_id=?', (student,))
        current[student] = comment
