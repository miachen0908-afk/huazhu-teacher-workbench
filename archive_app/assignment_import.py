import base64
import binascii
import hashlib
import json
import math
import re
import subprocess
from collections import Counter
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.utils import get_column_letter

from . import imports, rubrics, task_documents
from .grades import rounded
from .workspace import packed

MAX_UPLOAD = 8 * 1024 * 1024
IDENTITY = imports.ROSTER_ALIASES
OTHER_COLUMNS = {'序号', '院系', '专业', '性别', '班级名称', '提交时间', '提交状态', '作答状态', '批阅状态',
                 '评语', '备注', '手机号', '邮箱', *IDENTITY['admin_class']}
SCORE_HEADER = re.compile(r'成绩|得分|分数|总分|满分|作业|练习|实验|测验')
SCALE = re.compile(r'满分\s*[:：为]?\s*(\d+(?:\.\d+)?)|[（(]\s*(\d+(?:\.\d+)?)\s*分\s*[）)]')


def uploaded_workbook(data, purpose):
    name = Path(data.get('name', '')).name
    suffix = Path(name).suffix.lower()
    word_formats = ('.docx', '.doc') if purpose == 'assignment' else ()
    if suffix not in ('.xls', '.xlsx', '.csv', '.tsv', *word_formats):
        formats = 'XLS、XLSX、CSV、TSV、DOCX 或 DOC' if word_formats else 'XLS、XLSX、CSV 或 TSV'
        raise ValueError(f'请选择含成绩或记录的 {formats} 表格。')
    try:
        payload = base64.b64decode(data.get('content', ''), validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError('无法读取上传的表格。') from error
    if not 0 < len(payload) <= MAX_UPLOAD:
        raise ValueError('请选择不超过 8 MB 的表格。')
    with TemporaryDirectory(prefix=f'archive-{purpose}-') as directory:
        source = Path(directory) / ('source' + suffix)
        source.write_bytes(payload)
        try:
            if suffix == '.doc':
                workbooks = legacy_grade_tables(source, Path(directory))
            elif suffix == '.docx':
                workbooks = list(task_documents.word_tables(source))
            else:
                workbooks = list(imports.sheets(source))
        except (BadZipFile, InvalidFileException, KeyError) as error:
            raise ValueError('表格损坏或格式无法识别。') from error

    if suffix in ('.csv', '.tsv'):
        workbooks = [(Path(name).stem, rows) for _, rows in workbooks]
    return name, hashlib.sha256(payload).hexdigest(), workbooks


def legacy_grade_tables(source, directory):
    conversion_error = None
    workbooks = []
    try:
        converted = imports.convert(source, directory, 'docx')
        workbooks = list(task_documents.word_tables(converted))
    except ValueError as error:
        conversion_error = error
    if any(read_table(rows) for _, rows in workbooks):
        return workbooks
    # Some Word 97 tables are flattened by the converter. macOS can still recover their cell grid.
    try:
        alternate = task_documents.native_legacy_word_tables(source)
        if any(read_table(rows) for _, rows in alternate):
            return alternate
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    if conversion_error:
        raise conversion_error
    return workbooks


def read_tables(data):
    name, fingerprint, workbooks = uploaded_workbook(data, 'assignment')
    tables = {}
    for sheet, rows in workbooks:
        found = read_table(rows)
        if found:
            tables[sheet] = found
    if not tables:
        raise ValueError('找不到含学号和候选成绩列的表格。请检查成绩导出文件。')
    return name, fingerprint, tables


def cell(row, index):
    return row[index] if index is not None and index < len(row) else ''


def is_number(value):
    try:
        return math.isfinite(float(value))
    except ValueError:
        return False


def read_table(rows):
    for position, header in enumerate(rows):
        number = next((i for i, label in enumerate(header) if label in IDENTITY['number']), None)
        if number is not None:
            break
    else:
        return None
    name = next((i for i, label in enumerate(header) if label in IDENTITY['name']), None)
    body = [(i, row) for i, row in enumerate(rows[position + 1:], position + 2)
            if cell(row, number) or cell(row, name)]
    columns = []
    for index, header_text in enumerate(header):
        if (not header_text or index in (number, name) or header_text in OTHER_COLUMNS
                or re.search(r'(?:ID|编号|编码)$', header_text, re.I)):
            continue
        if SCORE_HEADER.search(header_text) or any(is_number(cell(row, index)) for _, row in body):
            match = SCALE.search(header_text)
            maximum = float(match[1] or match[2]) if match else 100
            columns.append({'index': index, 'letter': get_column_letter(index + 1), 'label': header_text, 'maximum': maximum})
    return {'columns': columns, 'body': body, 'number': number, 'name': name} if columns else None


def assignment_action(ws, data):
    if data.get('simple'):
        return simple_assignment_action(ws, data)
    name, fingerprint, tables = read_tables(data)
    phase = data.get('phase')
    if phase == 'inspect':
        return {'fingerprint': fingerprint, 'sheets': [
            {'name': sheet, 'columns': table['columns']} for sheet, table in tables.items()]}
    if phase not in ('preview', 'commit') or fingerprint != data.get('fingerprint'):
        raise ValueError('文件已变化，请重新识别。')
    table = tables.get(data.get('sheet'))
    if not table:
        raise ValueError('请选择要导入的工作表。')
    section_id = data['section']
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE' if phase == 'commit' else 'BEGIN')
        section = db.execute('SELECT offering_id FROM sections WHERE id=?', (section_id,)).fetchone()
        if not section:
            raise ValueError('请选择教学班。')
        offering = section['offering_id']
        mappings = validated_mappings(ws, db, data.get('mappings'), table, offering, section_id)
        roster = {student['number']: student for student in ws.students(db, offering)
                  if student['section_id'] == section_id}
        existing = {(row['task_id'], row['enrollment_id']) for row in db.execute('''SELECT x.task_id,x.enrollment_id
            FROM scores x JOIN enrollments e ON e.id=x.enrollment_id WHERE e.section_id=?''', (section_id,))}
        results, counts, pending = evaluate(table, mappings, roster, existing)
        signature = hashlib.sha256(packed([
            fingerprint, section_id, data['sheet'], data['mappings'], results, list(pending.items())
        ]).encode()).hexdigest()
        if phase == 'preview':
            return {'counts': counts, 'rows': results[:400], 'rowCount': len(results), 'signature': signature}
        if data.get('signature') != signature:
            raise ValueError('成绩、名单或评分规则已变化，请重新预览。')
        if pending:
            source = ws.source(db, '学习通作业成绩', f'upload:{fingerprint}/{name}', offering, section_id)
            for enrollment, entries in pending.items():
                previous = db.execute('SELECT details FROM imported_rows WHERE source_id=? AND enrollment_id=?',
                                      (source, enrollment)).fetchone()
                provenance = json.loads(previous['details']).get('scores', []) if previous else []
                for task, score, raw, maximum in entries:
                    appraisal = rubrics.appraisal_text(rubrics.overall_words(task['rubric'], score))
                    ws.record_score(db, task, enrollment, None, score, [], appraisal, total_only=True)
                    provenance.append({'sheet': data['sheet'], 'task': task['id'], 'score': raw, 'maximum': maximum})
                db.execute('''INSERT INTO imported_rows VALUES(?,?,?) ON CONFLICT(source_id,enrollment_id)
                    DO UPDATE SET details=excluded.details''',
                    (source, enrollment, packed({'scores': provenance})))
        return {'counts': counts}


def validated_mappings(ws, db, raw, table, offering, section_id):
    if not isinstance(raw, list) or not raw:
        raise ValueError('至少选择一列成绩及对应作业。')
    columns = {column['index'] for column in table['columns']}
    seen_columns, seen_tasks = set(), set()
    result = []
    for item in raw:
        column = item['column']
        task = ws.task(db, item['task'])
        if column not in columns or column in seen_columns or task['id'] in seen_tasks:
            raise ValueError('每列成绩和每项作业只能对应一次。')
        if task['offering_id'] != offering or task['kind'] != '平时作业':
            raise ValueError('成绩只能导入当前课程的平时作业。')
        scope=db.execute('SELECT title FROM assignment_task_sections WHERE task_id=? AND section_id=?',
                         (task['id'],section_id)).fetchone()
        if scope is None and db.execute('SELECT 1 FROM assignment_task_sections WHERE task_id=?',(task['id'],)).fetchone():
            raise ValueError('该作业不属于当前教学班。')
        if scope:task['title']=scope['title']
        maximum = rubrics.numeric(item['maximum'], 10000)
        if maximum <= 0:
            raise ValueError('学习通原满分须大于 0。')
        result.append((column, task, maximum))
        seen_tasks.add(task['id'])
        seen_columns.add(column)
    return result


def evaluate(table, mappings, roster, existing):
    duplicates = Counter(cell(row, table['number']) for _, row in table['body'])
    results, counts, pending = [], Counter(), {}
    for position, row in table['body']:
        number, name = cell(row, table['number']), cell(row, table['name'])
        student = roster.get(number)
        row_issue = ''
        if number and duplicates[number] > 1:
            row_issue = '学号重复'
        elif student is None:
            row_issue = '班级名单未匹配'
        elif name and imports.clean(student['name']) != name:
            row_issue = '姓名冲突'
        for column, task, maximum in mappings:
            raw = cell(row, column)
            issue, score = row_issue, None
            if not issue:
                if not raw:
                    issue = '缺分'
                elif not is_number(raw) or not 0 <= float(raw) <= maximum:
                    issue = '分数无效或超范围'
                elif (task['id'], student['id']) in existing:
                    issue = '已有成绩'
                else:
                    scaled = Decimal(raw) / Decimal(str(maximum)) * Decimal(str(rubrics.task_maximum(task['rubric'])))
                    score = rounded(scaled)
                    pending.setdefault(student['id'], []).append((task, score, raw, maximum))
            status = issue or '可导入'
            counts[status] += 1
            results.append({'row': position, 'number': number, 'name': name or (student['name'] if student else ''),
                            'task': task['title'], 'raw': raw, 'score': score, 'status': status})
    return results, dict(counts), pending


def total_column(tables):
    candidates = []
    priorities = ('总分', '总成绩', '作业总分', '作业总成绩', '分数', '成绩', '作业成绩', '得分', '总得分')
    for sheet, table in tables.items():
        if table['name'] is None:
            continue
        for column in table['columns']:
            label = re.sub(r'[（(].*?[）)]|\s+', '', column['label'])
            if label in priorities:
                candidates.append((priorities.index(label), sheet, table, column))
    if not candidates:
        raise ValueError('未找到学号、姓名和总分列。请确认学习通导出表中包含“分数”或“成绩”列。')
    best = min(item[0] for item in candidates)
    selected = [item for item in candidates if item[0] == best]
    if len(selected) != 1:
        raise ValueError('文件包含多张成绩表，请分别导出每次作业的成绩表后导入。')
    _, sheet, table, column = selected[0]
    return sheet, table, column


def prepare_assignment(db, section_id, title, maximum):
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 100:
        raise ValueError('请填写本次作业名称，最多 100 字。')
    title = title.strip()
    maximum = rubrics.numeric(maximum, 10000)
    if maximum <= 0:
        raise ValueError('作业满分必须大于 0。')
    rubric = {**rubrics.generic_rubric(), 'max': maximum}
    for level in rubric['levels']:
        level['min'] = level['min'] * maximum / 100
    task = {'id': 0, 'title': title, 'kind': '平时作业', 'mode': '综合评分', 'rubric': rubric}
    section = db.execute('SELECT offering_id FROM sections WHERE id=?', (section_id,)).fetchone()
    if section is None:
        raise ValueError('请选择教学班。')
    offering = section['offering_id']
    if db.execute('''SELECT 1 FROM tasks t LEFT JOIN assignment_task_sections a
        ON a.task_id=t.id AND a.section_id=?
        WHERE t.offering_id=? AND COALESCE(a.title,t.title)=?
        AND (a.task_id IS NOT NULL OR NOT EXISTS (SELECT 1 FROM assignment_task_sections b WHERE b.task_id=t.id))''',
                  (section_id,offering,title)).fetchone():
        raise ValueError('该作业名称已存在，请填写本次新作业的名称。')
    return offering, task


def insert_assignment(db, section_id, offering, task):
    title, rubric = task['title'], task['rubric']
    # The course-level task title stays unique, while each class keeps its own display name.
    stored_title = title
    if db.execute('SELECT 1 FROM tasks WHERE offering_id=? AND title=?',(offering,stored_title)).fetchone():
        code = db.execute('SELECT code FROM sections WHERE id=?',(section_id,)).fetchone()[0]
        stored_title = f'{title}（{code}）'
        suffix = 2
        while db.execute('SELECT 1 FROM tasks WHERE offering_id=? AND title=?',(offering,stored_title)).fetchone():
            stored_title = f'{title}（{code}-{suffix}）'
            suffix += 1
    task['id'] = db.execute('''INSERT INTO tasks(offering_id,title,kind,mode,rubric) VALUES(?,?,?,?,?) RETURNING id''',
                           (offering, stored_title, task['kind'], task['mode'], packed(rubric))).fetchone()[0]
    db.execute('INSERT INTO assignment_task_sections VALUES(?,?,?)',(task['id'],section_id,title))


def add_assignment(ws, data):
    from .assignment_summary import read_summary
    section_id = data['section']
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        offering, task = prepare_assignment(db, section_id, data.get('title'), data.get('maximum'))
        insert_assignment(db, section_id, offering, task)
    return read_summary(ws, section_id)


def simple_assignment_action(ws, data):
    phase = data.get('phase')
    if phase not in ('preview', 'commit'):
        raise ValueError('请先预览本次作业成绩。')
    name, fingerprint, tables = read_tables(data)
    sheet, table, column = total_column(tables)
    section_id = data['section']
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE' if phase == 'commit' else 'BEGIN')
        offering, task = prepare_assignment(db, section_id, data.get('title'), column['maximum'])
        title, maximum = task['title'], task['rubric']['max']
        roster = {student['number']: student for student in ws.students(db, offering) if student['section_id'] == section_id}
        results, counts, pending = evaluate(table, [(column['index'], task, maximum)], roster, set())
        signature = hashlib.sha256(packed([fingerprint, section_id, title, sheet, column, results]).encode()).hexdigest()
        if phase == 'preview':
            return {'signature': signature, 'title': title, 'counts': counts, 'rows': results[:400], 'rowCount': len(results)}
        if signature != data.get('signature'):
            raise ValueError('文件或班级名单已变化，请重新预览。')
        if not pending:
            raise ValueError('没有可导入的成绩，请核对表格中的学生信息。')
        insert_assignment(db, section_id, offering, task)
        source = ws.source(db, '学习通作业成绩', f'upload:{fingerprint}/{name}', offering, section_id)
        for enrollment, entries in pending.items():
            _, score, raw, _ = entries[0]
            appraisal = rubrics.appraisal_text(rubrics.overall_words(task['rubric'], score))
            ws.record_score(db, task, enrollment, None, score, [], appraisal, total_only=True)
            previous = db.execute('SELECT details FROM imported_rows WHERE source_id=? AND enrollment_id=?',
                                  (source, enrollment)).fetchone()
            provenance = json.loads(previous['details']).get('scores', []) if previous else []
            provenance.append({'task': task['id'], 'sheet': sheet, 'score': raw, 'maximum': maximum})
            db.execute('''INSERT INTO imported_rows VALUES(?,?,?) ON CONFLICT(source_id,enrollment_id)
                DO UPDATE SET details=excluded.details''', (source, enrollment, packed({'scores': provenance})))
    return {'counts': counts, 'task': task['id']}
