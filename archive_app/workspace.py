import hashlib
import json
import os
import re
import shutil
import sqlite3
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from . import imports, rubrics
from .media import KINDS, video_metadata

MATERIALS = ['试卷封面', '课程考试命题计划表', '试卷印制审批表', '成绩登记册及正式成绩单', '过程性考核成绩登记表',
             '平时作业点评及过程支撑材料', '试卷评阅记录表', '考场情况记录表', '考试试卷或考核任务',
             '答卷及相关考核材料', '课程考核质量分析表']
STATUSES = ['待准备', '已生成', '待审核', '待签字', '已完成', '已归档', '不适用']


def packed(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def decoded(row, *fields):
    row = dict(row)
    for field in fields:
        row[field] = json.loads(row[field])
    return row


def name_segment(value):
    value = re.sub(r'[/\\\x00-\x1f:*?"<>|]', '・', value).strip(' .')
    return value[:80] or '未命名'


def path_input(value, folder=False):
    if not str(value).strip():
        raise ValueError('请填写本机文件或目录路径。')
    path = Path(str(value)).expanduser().resolve()
    if not (path.is_dir() if folder else path.is_file()):
        raise ValueError(f'无法找到{"目录" if folder else "文件"} {path.name}')
    return path


def group_number(label):
    hit = re.search(r'(?:第\s*)?([零一二三四五六七八九十两\d]+)\s*组', imports.clean(label))
    if not hit:
        return None
    value = hit[1].replace('两', '二')
    if value.isdigit():
        return int(value)
    numerals = {character: i for i, character in enumerate('零一二三四五六七八九')}
    if '十' in value:
        left, _, right = value.partition('十')
        return (numerals.get(left, 1) * 10) + numerals.get(right, 0)
    return numerals.get(value)


def matching_groups(groups, label):
    exact = [group for group in groups if imports.clean(group['label']) == imports.clean(label)]
    number = group_number(label)
    return exact or ([group for group in groups if group_number(group['label']) == number] if number is not None else [])


class Workspace:
    def __init__(self, directory):
        self.directory = directory.resolve()
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.default_archive = self.directory / '课程归档'
        self.database = self.directory / 'archive.sqlite3'
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript(Path(__file__).with_name('schema.sql').read_text())
            if not db.execute('SELECT 1 FROM assignment_scope_migrated').fetchone():
                # Recover the teaching classes of imported tasks from their saved provenance and scores.
                db.execute('BEGIN IMMEDIATE')
                db.execute('''INSERT OR IGNORE INTO assignment_task_sections(task_id,section_id,title)
                    SELECT DISTINCT t.id,e.section_id,t.title FROM imported_rows r
                    JOIN sources s ON s.id=r.source_id JOIN enrollments e ON e.id=r.enrollment_id
                    JOIN json_each(r.details,'$.scores') entry
                    JOIN tasks t ON t.id=json_extract(entry.value,'$.task')
                    WHERE s.kind='学习通作业成绩' AND t.kind='平时作业' ''')
                db.execute('''INSERT OR IGNORE INTO assignment_task_sections(task_id,section_id,title)
                    SELECT DISTINCT t.id,e.section_id,t.title FROM scores x
                    JOIN enrollments e ON e.id=x.enrollment_id JOIN tasks t ON t.id=x.task_id
                    WHERE EXISTS (SELECT 1 FROM assignment_task_sections a WHERE a.task_id=t.id)''')
                db.execute('INSERT OR IGNORE INTO assignment_scope_migrated VALUES(1)')
        from .student_identity import migrate
        migrate(self.database)
        from .film_reviews import sync_existing_member_scores
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            sync_existing_member_scores(self, db)
            from .automation.adapters import ACADEMIC_URLS, LEGACY_ACADEMIC_URL
            db.execute("UPDATE platform_connections SET entry_url=?, status='disconnected', "
                       "updated_at=CURRENT_TIMESTAMP WHERE platform='academic' AND entry_url=?",
                       (ACADEMIC_URLS[0], LEGACY_ACADEMIC_URL))
            db.execute('UPDATE academic_portal SET url=? WHERE url=?',
                       (ACADEMIC_URLS[0], LEGACY_ACADEMIC_URL))
            from .acceptance import migrate_archive_mapping
            migrate_archive_mapping(db)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.database, timeout=20)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()

    def archive_location(self, db):
        setting = db.execute('SELECT directory FROM archive_settings WHERE id=1').fetchone()
        return Path(setting['directory']) if setting else self.default_archive

    def current_archive_location(self):
        with self.connect() as db:
            return self.archive_location(db)

    def set_archive_location(self, folder, copy_projects):
        if not isinstance(folder, str) or not isinstance(copy_projects, bool):
            raise ValueError('请选择归档目录和切换方式。')
        root = path_input(folder, folder=True)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            projects = [dict(r) for r in db.execute('SELECT id,directory FROM projects ORDER BY id')]
            projects += [{'id':-r['offering_id'],'directory':r['directory']} for r in db.execute('SELECT offering_id,directory FROM course_material_documents GROUP BY offering_id,directory')]
            projects += [{'id':'raw-'+str(r['id']),'directory':r['directory']} for r in db.execute('SELECT id,directory FROM raw_material_roots')]
            projects += [{'id':'cover-'+str(r['offering_id']),'directory':r['directory']} for r in db.execute('SELECT offering_id,directory FROM course_cover_samples')]
            projects += [{'id':'exam-'+str(r['offering_id']),'directory':r['directory']} for r in db.execute('SELECT offering_id,directory FROM course_exam_samples')]
            copies = []
            targets = set()
            for project in projects:
                source = Path(project['directory'])
                if root.is_relative_to(source.resolve()):
                    raise ValueError('请选择教学班文件夹之外的目录作为归档总目录。')
                if not copy_projects:
                    continue
                target = root.joinpath(*source.parts[-2 if isinstance(project['id'],str) else -3:])
                if target.resolve() == source.resolve():
                    continue
                if not source.is_dir():
                    raise ValueError(f'找不到现有归档目录 {source}')
                if not target.resolve().is_relative_to(root) or target in targets or target.exists() or target.is_symlink():
                    raise ValueError(f'新位置已有同名项目或路径指向其他目录，请选择其他位置。{target}')
                copies.append((project['id'], source, target))
                targets.add(target)

            try:
                with TemporaryDirectory(prefix='.archive-copy-', dir=root) as temp:
                    staging = Path(temp)
                    for project_id, source, _ in copies:
                        shutil.copytree(source, staging / str(project_id), symlinks=True)
                    for project_id, _, target in copies:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.mkdir()
                        try:
                            (staging / str(project_id)).replace(target)
                        except OSError:
                            if not any(target.iterdir()):
                                target.rmdir()
                            raise
            except OSError as error:
                raise ValueError(f'无法写入所选归档位置。请检查目录权限、剩余空间和已有副本。{root}') from error

            db.executemany('UPDATE projects SET directory=? WHERE id=?', ((str(target), pid) for pid, _, target in copies if isinstance(pid,int) and pid>0))
            db.executemany('UPDATE course_material_documents SET directory=? WHERE offering_id=?', ((str(target), -pid) for pid, _, target in copies if isinstance(pid,int) and pid<0))
            db.executemany('UPDATE raw_material_roots SET directory=? WHERE id=?', ((str(target), int(pid[4:])) for pid, _, target in copies if isinstance(pid,str) and pid.startswith('raw-')))
            db.executemany('UPDATE course_cover_samples SET directory=? WHERE offering_id=?', ((str(target), int(pid[6:])) for pid, _, target in copies if isinstance(pid,str) and pid.startswith('cover-')))
            db.executemany('UPDATE course_exam_samples SET directory=? WHERE offering_id=?', ((str(target), int(pid[5:])) for pid, _, target in copies if isinstance(pid,str) and pid.startswith('exam-')))
            db.execute('INSERT INTO archive_settings VALUES(1,?) ON CONFLICT(id) DO UPDATE SET directory=excluded.directory', (str(root),))
        return {'directory': str(root), 'copied': sum(isinstance(pid,int) and pid>0 for pid,_,_ in copies), 'sharedCopied':sum(isinstance(pid,int) and pid<0 for pid,_,_ in copies)}

    def source(self, db, kind, path, offering=None, section=None):
        db.execute('INSERT OR IGNORE INTO sources(kind,path,label,offering_id,section_id) VALUES(?,?,?,?,?)',
                   (kind, str(path), Path(path).name, offering, section))
        return db.execute('SELECT id FROM sources WHERE kind=? AND path=? AND offering_id IS ? AND section_id IS ?',
                          (kind, str(path), offering, section)).fetchone()['id']

    def schedule_import(self, path, rows, projects=True):
        count = 0
        with self.connect() as db:
            self.source(db, '课表', path)
            for row in rows:
                term = db.execute('INSERT INTO terms(name) VALUES(?) ON CONFLICT(name) DO UPDATE SET name=excluded.name RETURNING id',
                                  (row['term'],)).fetchone()[0]
                course = db.execute('INSERT INTO courses(code,name) VALUES(?,?) ON CONFLICT(code) DO UPDATE SET name=excluded.name RETURNING id',
                                    (row['course_code'], row['course'])).fetchone()[0]
                offering = db.execute('''INSERT INTO offerings(term_id,course_id,department,teacher,credits,hours,assessment)
                    VALUES(?,?,?,?,?,?,?) ON CONFLICT(term_id,course_id) DO UPDATE SET department=excluded.department,
                    teacher=excluded.teacher, credits=excluded.credits,hours=excluded.hours,assessment=excluded.assessment RETURNING id''',
                                      (term, course, *(row[k] for k in ('department', 'teacher', 'credits', 'hours', 'assessment')))).fetchone()[0]
                section = db.execute('''INSERT INTO sections(offering_id,code,name,expected,admin_classes) VALUES(?,?,?,?,?)
                    ON CONFLICT(offering_id,code) DO UPDATE SET name=excluded.name,expected=excluded.expected,
                    admin_classes=excluded.admin_classes RETURNING id''',
                                     (offering, row['code'], row['name'], row['expected'], packed(row['admin']))).fetchone()[0]
                if projects:
                    self.create_project(db, section)
                    count += 1
        return {'sections': len(rows), 'projects': count}

    def create_project(self, db, section):
        row = db.execute('''SELECT s.*,c.code AS course_code,c.name AS course,t.name AS term FROM sections s
                             JOIN offerings o ON o.id=s.offering_id JOIN courses c ON c.id=o.course_id
                             JOIN terms t ON t.id=o.term_id WHERE s.id=?''', (section,)).fetchone()
        if row is None:
            raise ValueError('找不到该教学班。')
        existing = db.execute('SELECT * FROM projects WHERE section_id=?', (section,)).fetchone()
        if existing:
            db.execute('DELETE FROM archive_removed_projects WHERE project_id=?', (existing['id'],))
        root = self.archive_location(db)
        if not existing and root != self.default_archive and not root.is_dir():
            raise ValueError(f'当前归档总目录不可用，请重新选择归档位置。{root}')
        directory = (Path(existing['directory']) if existing else root / name_segment(row['term']) /
                     name_segment(f"{row['course']} [{row['course_code']}]") / name_segment(f"{row['code']} {row['name']}"))
        project = existing['id'] if existing else db.execute('INSERT INTO projects(section_id,directory) VALUES(?,?) RETURNING id',
                                                              (section, str(directory))).fetchone()[0]
        for segment in ('01 原始资料', '02 学生作品索引', '03 正式归档材料'):
            (directory / segment).mkdir(parents=True, exist_ok=True)
        for kind in ('学期课表','学生名单','考勤记录','平时成绩'):
            (directory / '01 原始资料' / kind).mkdir(exist_ok=True)
        for number, title in enumerate(MATERIALS, 1):
            label = f'{number:02}'
            (directory / '03 正式归档材料' / f'{label} {title}').mkdir(exist_ok=True)
            db.execute('INSERT OR IGNORE INTO materials(project_id,number,title) VALUES(?,?,?)', (project, label, title))
        from .material_documents import prepare_project
        prepare_project(self, db, project)
        return {'id': project, 'directory': str(directory)}

    def add_project(self, data):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            offering = int(data['offering'])
            if not db.execute('SELECT 1 FROM offerings WHERE id=?', (offering,)).fetchone():
                raise ValueError('请选择已有课程。')
            section = int(data.get('section') or 0)
            if section:
                if not db.execute('SELECT 1 FROM sections WHERE id=? AND offering_id=?', (section, offering)).fetchone():
                    raise ValueError('所选教学班不属于该课程。')
            else:
                code, name = str(data.get('code', '')).strip(), str(data.get('name', '')).strip()
                if not code or not name or len(code) > 80 or len(name) > 200:
                    raise ValueError('请填写教学班号和教学班全称。')
                if db.execute('SELECT 1 FROM sections WHERE offering_id=? AND code=?', (offering, code)).fetchone():
                    raise ValueError('该教学班号已存在，请选择已有教学班。')
                expected = data.get('expected')
                if expected not in (None, ''):
                    if isinstance(expected, bool) or not str(expected).isdigit() or int(expected) > 10000:
                        raise ValueError('教学班人数应为 0 至 10000 的整数。')
                    expected = int(expected)
                else:
                    expected = None
                section = db.execute('INSERT INTO sections(offering_id,code,name,expected) VALUES(?,?,?,?) RETURNING id',
                                     (offering, code, name, expected)).fetchone()[0]
            result = self.create_project(db, section)
            return {**result, 'section': section}

    def remove_project(self, project):
        with self.connect() as db:
            if not db.execute('SELECT 1 FROM projects WHERE id=?', (project,)).fetchone():
                raise ValueError('找不到该归档项目。')
            db.execute('INSERT OR IGNORE INTO archive_removed_projects(project_id) VALUES(?)', (project,))
        return {'removed': project}

    def project_rows(self, db, project):
        directory = Path(project['directory']) / '03 正式归档材料'
        result = []
        for row in db.execute('SELECT * FROM materials WHERE project_id=? ORDER BY number', (project['id'],)):
            item = dict(row)
            from .material_documents import describe
            item.update(describe(db,project['id'],item['number']))
            result.append(item)
        return result

    def overview(self):
        with self.connect() as db:
            db.execute('BEGIN')
            archive = self.archive_location(db)
            offerings = [dict(row) for row in db.execute('''SELECT o.*,c.code,c.name,t.name term,p.details plan,p.source plan_source FROM offerings o
                JOIN courses c ON c.id=o.course_id JOIN terms t ON t.id=o.term_id LEFT JOIN plans p ON p.course_id=c.id
                ORDER BY t.name DESC,o.id''')]
            for offering in offerings:
                offering['plan'] = json.loads(offering['plan'] or '{}')
                offering['sections'] = [decoded(row, 'admin_classes') for row in db.execute('''SELECT s.*,p.id project_id,p.directory,
                    (SELECT count(*) FROM enrollments e WHERE e.section_id=s.id AND e.identity_status='confirmed' AND e.id NOT IN (SELECT enrollment_id FROM roster_removed)) enrolled,
                    (SELECT count(DISTINCT x.enrollment_id) FROM scores x JOIN enrollments e ON e.id=x.enrollment_id
                     JOIN tasks t ON t.id=x.task_id WHERE e.section_id=s.id AND e.id NOT IN (SELECT enrollment_id FROM roster_removed) AND t.kind='期末作品') graded
                    FROM sections s LEFT JOIN projects p ON p.section_id=s.id
                    AND NOT EXISTS(SELECT 1 FROM archive_removed_projects r WHERE r.project_id=p.id)
                    WHERE s.offering_id=? ORDER BY s.code''', (offering['id'],))]
                offering['tasks'] = [decoded(row, 'rubric') for row in db.execute('''SELECT t.*,s.id document_id,s.label document_name
                    FROM tasks t LEFT JOIN task_documents d ON d.task_id=t.id LEFT JOIN sources s ON s.id=d.source_id
                    WHERE t.offering_id=? ORDER BY t.id''', (offering['id'],))]
                from .course_roster import roster_check
                for section in offering['sections']:
                    section['rosterCheckedAt'] = roster_check(db,section['id'])['checkedAt']
                    items = self.project_rows(db, {'id': section['project_id'], 'directory': section['directory']}) if section['project_id'] else []
                    section['materials'] = items
                    section['required'] = sum(item['status'] != '不适用' for item in items)
                    section['completed'] = sum(item['effective'] in ('已完成', '已归档') and not item['missing'] for item in items)
                    section['present'] = sum(bool(item['files']) for item in items)
            sources = [dict(row) for row in db.execute('SELECT * FROM sources ORDER BY id DESC')]
            portal = db.execute('SELECT url FROM academic_portal WHERE id=1').fetchone()
        from .automation.adapters import ACADEMIC_URLS
        return {'offerings': offerings, 'sources': sources, 'directory': str(archive), 'statusOptions': STATUSES,
                'academicUrls': ACADEMIC_URLS, 'academicPortal': portal['url'] if portal else ACADEMIC_URLS[0]}

    def integration_data(self, offering, section=None):
        course = next((item for item in self.overview()['offerings'] if item['id'] == offering), None)
        if not course:
            raise ValueError('找不到该课程。')
        sections = [item for item in course['sections'] if section is None or item['id'] == section]
        if not sections:
            raise ValueError('找不到该教学班。')
        ids = {item['id'] for item in sections}
        with self.connect() as db:
            people = [student for student in self.students(db, offering) if student['section_id'] in ids]
            person_ids = {person['id'] for person in people}
            sources = [dict(row) for row in db.execute('SELECT * FROM sources WHERE offering_id=? OR offering_id IS NULL', (offering,))
                       if row['section_id'] is None or row['section_id'] in ids]
            rows = [decoded(row, 'details') for row in db.execute('''SELECT r.* FROM imported_rows r
                    JOIN sources s ON s.id=r.source_id WHERE s.offering_id=?''', (offering,)) if row['enrollment_id'] in person_ids]
            scores = [decoded(row, 'parts', 'rubric') for row in db.execute('''SELECT s.* FROM scores s
                      JOIN tasks t ON t.id=s.task_id WHERE t.offering_id=? AND s.enrollment_id IS NOT NULL''', (offering,))
                      if row['enrollment_id'] in person_ids]
        return {'course': {**course, 'sections': sections}, 'students': people, 'sources': sources, 'imported_rows': rows, 'scores': scores}

    def roster_import(self, section, path):
        rows = imports.roster(path)
        with self.connect() as db:
            record = db.execute('SELECT * FROM sections WHERE id=?', (section,)).fetchone()
            if not record:
                raise ValueError('请先选择教学班。')
            source = self.source(db, '学习通签到' if any('签到' in row['sheet'] for row in rows) else '学生名单', path,
                                 record['offering_id'], section)
            for row in rows:
                student = db.execute('''INSERT INTO students(number,name) VALUES(?,?) ON CONFLICT(number)
                    DO UPDATE SET name=excluded.name RETURNING id''', (row['number'], row['name'])).fetchone()[0]
                enrollment = db.execute('''INSERT INTO enrollments(section_id,student_id,admin_class) VALUES(?,?,?)
                    ON CONFLICT(section_id,student_id) DO UPDATE SET admin_class=COALESCE(NULLIF(excluded.admin_class,''),enrollments.admin_class),identity_status='confirmed'
                    RETURNING id''', (section, student, row['admin_class'])).fetchone()[0]
                details = {'sheet': row['sheet'], 'columns': row['columns']}
                db.execute('''INSERT INTO imported_rows(source_id,enrollment_id,details) VALUES(?,?,?)
                    ON CONFLICT(source_id,enrollment_id) DO UPDATE SET details=excluded.details''', (source, enrollment, packed(details)))
        return {'count': len({row['number'] for row in rows})}

    def students(self, db, offering):
        return [dict(row) for row in db.execute('''SELECT e.*,s.number,s.name,c.code section_code,c.name section_name
                FROM enrollments e JOIN students s ON s.id=e.student_id JOIN sections c ON c.id=e.section_id
                WHERE c.offering_id=? AND e.id NOT IN (SELECT enrollment_id FROM roster_removed) ORDER BY c.code,s.number''', (offering,))]

    def task(self, db, task_id):
        task = db.execute('SELECT * FROM tasks WHERE id=?', (task_id,)).fetchone()
        if task is None:
            raise ValueError('请先选择考核任务。')
        return decoded(task, 'rubric')

    def review(self, task_id):
        with self.connect() as db:
            task = self.task(db, task_id)
            from .folder_groups import roster_review_students
            students = roster_review_students(self, db, task) if task['kind']=='期末作品' else self.students(db, task['offering_id'])
            visible_ids = {person['id'] for person in students}
            groups = [dict(row) for row in db.execute('SELECT g.*,scope.section_id saved_section FROM work_groups g LEFT JOIN group_section_scope scope ON scope.group_id=g.id WHERE task_id=?', (task_id,))]
            groups.sort(key=lambda g: (group_number(g['label']) or 999, g['label']))
            for group in groups:
                identity=group['identity'].split(':',2)
                group['section_id']=group.pop('saved_section') or (int(identity[1]) if identity[0]=='class' and len(identity)>1 and identity[1].isdigit() else None)
                group['members'] = [dict(row) for row in db.execute('SELECT enrollment_id,expected FROM group_members WHERE group_id=?', (group['id'],))
                                    if row['enrollment_id'] in visible_ids]
                group['issues'] = [dict(row) for row in db.execute('SELECT identifier,reason FROM group_issues WHERE group_id=?', (group['id'],))]
            files = [decoded(row, 'metadata') for row in db.execute('SELECT * FROM work_files WHERE task_id=? ORDER BY name,id', (task_id,))]
            if task['kind']=='期末作品':
                files = [file for file in files if file['enrollment_id'] is None or file['enrollment_id'] in visible_ids]
            for file in files:
                file['available'] = bool(file['available'] and Path(file['path']).is_file())
            scores = [decoded(row, 'parts', 'rubric') for row in db.execute('SELECT scores.*,(SELECT max(id) FROM score_history WHERE score_id=scores.id) revision FROM scores WHERE task_id=?', (task_id,))]
            from .film_reviews import records,rubric,linked_member_totals,member_comments
            linked = linked_member_totals(db, task_id=task_id)
            for score in scores:
                if score['id'] in linked:score['score'] = linked[score['id']]
            comments = member_comments(db,task_id) if task['kind']=='期末作品' else {}
            films=records(db,task_id)
            film_rubric=task['rubric'].get('film') or rubric()
            reports = [self.report_record(row) for row in db.execute(
                'SELECT * FROM individual_report_reviews WHERE task_id=?', (task_id,))]
        return {'task': task, 'students': students, 'groups': groups, 'files': files, 'scores': scores,
                'films': films, 'filmRubric': film_rubric, 'reports': reports, 'memberComments':comments}

    def group(self, db, task, label, identity):
        return db.execute('''INSERT INTO work_groups(task_id,label,identity) VALUES(?,?,?)
            ON CONFLICT(task_id,identity) DO UPDATE SET label=excluded.label RETURNING id''', (task, label, identity)).fetchone()[0]

    def group_import(self, task_id, rows, source=None):
        with self.connect() as db:
            task = self.task(db, task_id)
            students = self.students(db, task['offering_id'])
            groups = [dict(row) for row in db.execute('SELECT id,label FROM work_groups WHERE task_id=?', (task_id,))]
            if source:
                self.source(db, '预期分组名单', source, task['offering_id'])
            counts = Counter()
            for label, identifier in rows:
                candidates = matching_groups(groups, label)
                if len(candidates) > 1:
                    for candidate in candidates:
                        db.execute('INSERT OR REPLACE INTO group_issues VALUES(?,?,?)',
                                   (candidate['id'], identifier, '组号重复，请使用完整小组名称'))
                    counts['ambiguous'] += 1
                    continue
                if candidates:
                    group_id = candidates[0]['id']
                else:
                    group_id = self.group(db, task_id, label, 'list:' + imports.clean(label))
                    groups.append({'label': label, 'id': group_id})
                candidates = [s for s in students if identifier in (s['number'], s['name'])]
                if len(candidates) != 1:
                    db.execute('INSERT OR REPLACE INTO group_issues VALUES(?,?,?)',
                               (group_id, identifier, '姓名或学号有多条记录' if candidates else '正式名册未匹配'))
                    counts['unmatched'] += 1
                    continue
                self.set_member(db, task_id, group_id, candidates[0]['id'], True)
                self.clear_group_issue(db, task_id, identifier)
                counts['matched'] += 1
        return dict(counts)

    def clear_group_issue(self, db, task, identifier):
        db.execute('''DELETE FROM group_issues WHERE identifier=? AND group_id IN
            (SELECT id FROM work_groups WHERE task_id=?)''', (identifier, task))

    def set_member(self, db, task, group, enrollment, expected):
        db.execute('''DELETE FROM group_members WHERE enrollment_id=? AND group_id<>?
            AND group_id IN (SELECT id FROM work_groups WHERE task_id=?)''', (enrollment, group, task))
        if group is not None:
            db.execute('''INSERT INTO group_members VALUES(?,?,?) ON CONFLICT(group_id,enrollment_id)
                DO UPDATE SET expected=max(expected,excluded.expected)''', (group, enrollment, int(expected)))
            film = db.execute('SELECT official,draft,revision FROM group_film_reviews WHERE task_id=? AND group_id=?',
                              (task, group)).fetchone()
            if film and film['official']:
                from .film_reviews import effective_film, sync_member_scores
                sync_member_scores(self, db, task, group, effective_film(film['official'], film['draft']), film['revision'])
        else:
            db.execute('DELETE FROM group_members WHERE enrollment_id=? AND group_id IN (SELECT id FROM work_groups WHERE task_id=?)',
                       (enrollment, task))

    def scan(self, task_id, roots):
        discovered = []
        for root in roots:
            for current, directories, names in os.walk(root):
                directories[:] = sorted(name for name in directories if not name.startswith('.') and not (Path(current) / name).is_symlink())
                for name in sorted(names):
                    path = Path(current) / name
                    if name.startswith('.') or name.startswith('~$') or path.is_symlink() or not path.is_file() or path.suffix.lower() not in KINDS:
                        continue
                    suffix = path.suffix.lower()
                    relative = path.relative_to(root)
                    group_folder = next((part for part in relative.parts[:-1] if group_number(part) is not None), None)
                    if not group_folder and group_number(root.name):
                        group_folder = root.name
                    folder = (root / Path(*relative.parts[:relative.parts.index(group_folder)+1])
                              if group_folder in relative.parts[:-1] else root) if group_folder else None
                    kind = '分工表' if re.search('分工|成员表', path.stem) else KINDS[suffix]
                    meta = (video_metadata(path) if kind == '视频' else {}) | {'bytes': path.stat().st_size}
                    discovered.append((path, root, folder, kind, meta))
        counts = Counter()
        with self.connect() as db:
            task = self.task(db, task_id)
            students = self.students(db, task['offering_id'])
            db.execute('''DELETE FROM group_members WHERE expected=0 AND group_id IN
                (SELECT id FROM work_groups WHERE task_id=?) AND NOT EXISTS
                (SELECT 1 FROM work_files f WHERE f.task_id=? AND f.available=1 AND f.group_id=group_members.group_id
                 AND f.enrollment_id=group_members.enrollment_id AND f.root NOT IN (''' + ','.join('?' for _ in roots) + '))',
                (task_id, task_id, *map(str, roots)))
            for root in roots:
                self.source(db, '作品目录', root, task['offering_id'])
                db.execute('UPDATE work_files SET available=0 WHERE task_id=? AND root=?', (task_id, str(root)))
            existing_groups = {}
            for path, root, folder, kind, meta in discovered:
                if folder and folder not in existing_groups:
                    by_number = [row for row in db.execute("SELECT * FROM work_groups WHERE task_id=? AND identity LIKE 'list:%'", (task_id,))
                                 if group_number(row['label']) == group_number(folder.name)]
                    if len(by_number) == 1 and not db.execute('SELECT 1 FROM work_groups WHERE task_id=? AND identity=?', (task_id, str(folder))).fetchone():
                        db.execute('UPDATE work_groups SET label=?,identity=? WHERE id=?', (folder.name, str(folder), by_number[0]['id']))
                    existing_groups[folder] = self.group(db, task_id, folder.name, str(folder))
                group_id = existing_groups.get(folder)
                current = db.execute('SELECT * FROM work_files WHERE task_id=? AND path=?', (task_id, str(path))).fetchone()
                if current and current['manual']:
                    group_id, student, method = current['group_id'], current['enrollment_id'], current['match']
                else:
                    student, method = match_student(students, path.relative_to(folder or root), group_id, kind)
                if group_id and student and kind != '分工表' and not (current and current['manual']):
                    others = db.execute('''SELECT g.id,g.label FROM group_members m JOIN work_groups g ON g.id=m.group_id
                         WHERE g.task_id=? AND m.enrollment_id=? AND g.id<>?''', (task_id, student, group_id)).fetchall()
                    if others:
                        student, method = None, '学生已在其他小组，待确认'
                    else:
                        self.set_member(db, task_id, group_id, student, False)
                db.execute('''INSERT INTO work_files(task_id,group_id,enrollment_id,path,name,kind,match,root,metadata)
                    VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(task_id,path) DO UPDATE SET group_id=excluded.group_id,
                    enrollment_id=excluded.enrollment_id,kind=excluded.kind,match=excluded.match,root=excluded.root,
                    available=1,metadata=excluded.metadata''',
                           (task_id, group_id, student, str(path), path.name, kind, method, str(root), packed(meta)))
                counts['files'] += 1
                counts['linked'] += int(bool(student or (group_id and not method.startswith(('待', '学号', '学生', '多个', '重名')))))
            self.mark_duplicates(db, task_id)
        return {**counts, 'groups': len(existing_groups)}

    def mark_duplicates(self, db, task):
        rows = [decoded(row, 'metadata') for row in db.execute('SELECT id,path,metadata FROM work_files WHERE task_id=? AND available=1', (task,))]
        counts = Counter(row['metadata'].get('bytes') for row in rows)
        digests = {}
        for row in rows:
            if row['metadata'].get('duplicate'):
                row['metadata'].pop('duplicate')
                db.execute('UPDATE work_files SET metadata=? WHERE id=?', (packed(row['metadata']), row['id']))
            if counts[row['metadata'].get('bytes')] < 2:
                continue
            try:
                with Path(row['path']).open('rb') as file:
                    digest = hashlib.file_digest(file, 'sha256').hexdigest()
                digests.setdefault(digest, []).append(row)
            except OSError:
                continue
        for duplicate_rows in digests.values():
            if len(duplicate_rows) > 1:
                for row in duplicate_rows:
                    row['metadata']['duplicate'] = True
                    db.execute('UPDATE work_files SET metadata=? WHERE id=?', (packed(row['metadata']), row['id']))

    def validate_target(self, db, task, group, enrollment):
        if group is not None and not db.execute('SELECT 1 FROM work_groups WHERE id=? AND task_id=?', (group, task['id'])).fetchone():
            raise ValueError('小组不在当前任务中。')
        if enrollment is not None and not db.execute('SELECT 1 FROM enrollments e JOIN sections s ON s.id=e.section_id WHERE e.id=? AND s.offering_id=? AND e.id NOT IN (SELECT enrollment_id FROM roster_removed)', (enrollment, task['offering_id'])).fetchone():
            raise ValueError('学生不在当前课程名册中。')

    def save_score(self, task_id, data):
        group, enrollment = data.get('group'), data.get('student')
        if (group is None) == (enrollment is None):
            raise ValueError('请选择小组或学生。')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            task = self.task(db, task_id)
            self.validate_target(db, task, group, enrollment)
            if 'version' in data:
                latest=db.execute("""SELECT MAX(h.id) FROM scores s JOIN score_history h ON h.score_id=s.id
                    WHERE s.task_id=? AND s.group_id IS ? AND s.enrollment_id IS ?""",(task_id,group,enrollment)).fetchone()[0]
                if (latest or 0)!=data['version']:
                    raise ValueError('评分已在其他窗口修改，请核对最新评分。')
            if 'film_adjustment' in data:
                adjustment = data['film_adjustment']
                if task['kind'] != '期末作品' or enrollment is None or type(adjustment) is not int or not -10 <= adjustment <= 10:
                    raise ValueError('个人报告调节分须为 −10 到 +10 的整数。')
                film = db.execute("""SELECT f.group_id,f.official,f.draft,f.revision
                    FROM group_film_reviews f JOIN group_members m ON m.group_id=f.group_id
                    WHERE f.task_id=? AND m.enrollment_id=? AND f.official IS NOT NULL""",
                    (task_id,enrollment)).fetchone()
                if not film or film['group_id'] != data.get('film_group') or film['revision'] != data.get('film_revision'):
                    raise ValueError('小组成片成绩已变化，请刷新后核对。')
                from .film_reviews import effective_film,member_total
                base,total = member_total(effective_film(film['official'],film['draft']),adjustment)
                snapshot_task = {**task, 'rubric':{**task['rubric'], 'max':100, 'film_adjustment':{
                    'points':adjustment,'base':base,'group':film['group_id'],'revision':film['revision']}}}
                return self.record_score(db,snapshot_task,enrollment,None,total,[],
                                         '未交报告' if adjustment == -10 else '',data.get('note','').strip())
            if data.get('keep_imported_total'):
                current = db.execute('SELECT * FROM scores WHERE task_id=? AND enrollment_id=?',
                                     (task_id, enrollment)).fetchone()
                if current is None or task['mode'] != '分项评分':
                    raise ValueError('请先完成分项评分。')
                snapshot = decoded(current, 'rubric')
                if (not snapshot['rubric'].get('total_only') or
                        rubrics.task_maximum(snapshot['rubric']) != rubrics.task_maximum(task['rubric'])):
                    raise ValueError('导入成绩已变化，请刷新后重试。')
                appraisal = rubrics.appraisal_text(rubrics.overall_words(task['rubric'], snapshot['score'], data.get('overall_choices')))
                return self.record_score(db, task, enrollment, None, snapshot['score'], [], appraisal,
                                         data.get('note', '').strip(), total_only=True)
            total, parts, appraisal = rubrics.grade(task, data, group is not None)
            return self.record_score(db, task, enrollment, group, total, parts, appraisal, data.get('note', '').strip())

    @staticmethod
    def report_record(row):
        return {**json.loads(row['snapshot']), 'enrollment_id': row['enrollment_id'],
                'revision': row['revision'], 'saved_at': row['saved_at']}

    def save_report(self, data):
        task_id, enrollment = data['task'], data['student']
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            task = self.task(db, task_id)
            if task['kind'] != '期末作品' or type(enrollment) is not int:
                raise ValueError('请选择期末任务中的学生。')
            self.validate_target(db, task, None, enrollment)
            prior = db.execute(
                'SELECT * FROM individual_report_reviews WHERE task_id=? AND enrollment_id=?',
                (task_id, enrollment)).fetchone()
            revision = prior['revision'] if prior else 0
            if revision != data.get('version', 0):
                raise ValueError('报告评分已在其他窗口更新，请刷新后核对。')
            config = json.loads(prior['snapshot'])['config'] if prior else task['rubric'].get('report')
            if not config:
                raise ValueError('请先在课程管理设置个人创作报告评分标准。')
            if config.get('revision', 0) != data.get('config_revision'):
                raise ValueError('报告评分标准已更新，请刷新后核对。')
            levels = [{**level, 'words': []} for level in config['levels']]
            dimensions = [
                {'name': dimension['name'], 'max': dimension['max'], 'scope': '个人',
                 'words': [[item['words'][i] for item in dimension['items']] for i in range(len(levels))]}
                for dimension in config['dimensions']
            ]
            rubric = {'max': config['max'], 'levels': levels, 'dimensions': dimensions, 'mode': '分项评分'}
            if any(type(value) is not int for value in data.get('parts', [])):
                raise ValueError('个人报告各维度须填写整数分数。')
            total, parts, appraisal = rubrics.grade({'mode': '分项评分', 'rubric': rubric}, data)
            snapshot = {'score': total, 'parts': parts, 'appraisal': appraisal,
                        'teacher_note': data.get('note', '').strip(), 'rubric': rubric, 'config': config}
            encoded = packed(snapshot)
            if prior and prior['snapshot'] == encoded:
                return self.report_record(prior)
            row = db.execute('''INSERT INTO individual_report_reviews(task_id,enrollment_id,snapshot,revision)
                VALUES(?,?,?,?) ON CONFLICT(task_id,enrollment_id) DO UPDATE SET
                snapshot=excluded.snapshot,revision=excluded.revision,saved_at=CURRENT_TIMESTAMP RETURNING *''',
                (task_id, enrollment, encoded, revision + 1)).fetchone()
            return self.report_record(row)

    def record_score(self, db, task, enrollment, group, total, parts, appraisal, note='', *, total_only=False):
        snapshot_rubric = {**task['rubric'], 'mode': task['mode']}
        if total_only:
            snapshot_rubric['total_only'] = True
        values = (total, packed(parts), appraisal, note, packed(snapshot_rubric))
        key = (task['id'], group, enrollment)
        row = db.execute('SELECT * FROM scores WHERE task_id=? AND group_id IS ? AND enrollment_id IS ?', key).fetchone()
        if row:
            score_id = row['id']
            if tuple(row[k] for k in ('score','parts','appraisal','teacher_note','rubric'))==values:
                result=decoded(row,'parts','rubric')
                result['revision']=db.execute('SELECT MAX(id) FROM score_history WHERE score_id=?',(score_id,)).fetchone()[0]
                return result
            db.execute('UPDATE scores SET score=?,parts=?,appraisal=?,teacher_note=?,rubric=?,saved_at=CURRENT_TIMESTAMP WHERE id=?',
                       (*values, score_id))
        else:
            score_id = db.execute('''INSERT INTO scores(task_id,group_id,enrollment_id,score,parts,appraisal,teacher_note,rubric)
                VALUES(?,?,?,?,?,?,?,?) RETURNING id''', (*key, *values)).fetchone()[0]
        snapshot = decoded(db.execute('SELECT * FROM scores WHERE id=?', (score_id,)).fetchone(), 'parts', 'rubric')
        snapshot['revision']=db.execute('INSERT INTO score_history(score_id,snapshot) VALUES(?,?)', (score_id, packed(snapshot))).lastrowid
        return snapshot


def visible(path, folder):
    return not any(part.startswith('.') or part.startswith('~$') for part in path.relative_to(folder).parts) and path.is_file()


def match_student(students, relative, group, kind):
    if kind == '分工表' or (group and kind == '视频'):
        return None, '小组共享' if group else '辅助材料'
    text = imports.clean(' '.join((*relative.parts[:-1], relative.stem)))
    numeric_tokens = re.findall(r'\d+', text)
    numbers = [token for token in numeric_tokens if len(token) >= 7]
    candidates = [s for s in students if s['number'] in numeric_tokens]
    named = [s for s in students if s['name'] and s['name'] in text]
    if len(candidates) > 1:
        return None, '多个学号候选'
    if candidates:
        if named and candidates[0] not in named:
            return None, '学号与姓名冲突'
        return candidates[0]['id'], '学号匹配'
    if numbers and any(len(number) in {len(s['number']) for s in students if s['number']} for number in numbers):
        return None, '学号未匹配，待确认'
    if len(named) == 1 and not numbers:
        return named[0]['id'], '姓名匹配'
    if len(named) > 1:
        return None, '重名或多个姓名候选'
    if group and kind not in ('PDF', 'Word'):
        return None, '小组附件'
    return None, '待匹配'
