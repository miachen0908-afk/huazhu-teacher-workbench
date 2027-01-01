"""Independent group film drafts and confirmed review snapshots."""
import json
from pathlib import Path

PRESET = Path(__file__).with_name('film_rubric.json')


def rubric():
    return json.loads(PRESET.read_text())


def level(score, maximum, levels):
    return next(i for i, item in enumerate(levels) if score * 100 >= item['min'] * maximum)


def effective_film(official, draft):
    """Use complete saved revisions of an already confirmed group."""
    if not official:
        return None
    confirmed = json.loads(official) if isinstance(official, str) else official
    pending = json.loads(draft) if isinstance(draft, str) else draft
    return pending if pending and pending.get('total') is not None else confirmed


def member_total(film, points):
    base = float(film['total']) * 100 / film['rubric']['max']
    return base, max(0, min(100, round(base + points, 2)))


def sync_member_scores(ws, db, task_id, group_id, official, revision):
    """Recalculate previously confirmed personal adjustments from the confirmed group score."""
    updated = []
    rows = db.execute("""SELECT s.* FROM scores s JOIN group_members m
        ON m.enrollment_id=s.enrollment_id
        WHERE s.task_id=? AND m.group_id=? AND s.enrollment_id NOT IN (SELECT enrollment_id FROM roster_removed)""", (task_id, group_id)).fetchall()
    for row in rows:
        snapshot = json.loads(row['rubric'])
        adjustment = snapshot.get('film_adjustment')
        if not adjustment:
            continue
        base, total = member_total(official, adjustment['points'])
        if row['score'] == total and adjustment.get('base') == base and adjustment.get('group') == group_id:
            continue
        snapshot['film_adjustment'] = {**adjustment, 'base': base, 'group': group_id, 'revision': revision}
        score_task = {'id': task_id, 'mode': snapshot['mode'], 'rubric': snapshot}
        updated.append(ws.record_score(db, score_task, row['enrollment_id'], None,
                                       total, json.loads(row['parts']), row['appraisal'], row['teacher_note']))
    return updated


def sync_existing_member_scores(ws, db):
    films = db.execute("""SELECT task_id,group_id,official,draft,revision FROM group_film_reviews
        WHERE official IS NOT NULL""").fetchall()
    for film in films:
        sync_member_scores(ws, db, film['task_id'], film['group_id'],
                           effective_film(film['official'], film['draft']), film['revision'])


def save(ws, data):
    task_id, group_id = int(data['task']), int(data['group'])
    confirmed = data.get('confirm') is True
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        task = ws.task(db, task_id)
        ws.validate_target(db, task, group_id, None)
        if task['kind'] != '期末作品':
            raise ValueError('请选择期末作品任务。')
        old = db.execute('SELECT * FROM group_film_reviews WHERE task_id=? AND group_id=?', (task_id,group_id)).fetchone()
        prior = json.loads(old['draft'] or old['official']) if old else None
        config = prior['rubric'] if prior else task['rubric'].get('film') or rubric()
        if 'config_revision' in data and config.get('revision', 0) != data['config_revision']:
            raise ValueError('成片评分标准已更新，请刷新后核对。')
        dimensions, levels = config['dimensions'], config['levels']
        if sum(d['max'] for d in dimensions) != config['max']:
            raise ValueError('分项满分合计与方案总分不一致。')
        if (old['revision'] if old else 0) != data.get('revision',0):
            raise ValueError('评阅已在其他窗口更新，请重新加载后核对。')
        scores = data['scores']
        if len(scores) != len(dimensions) or any(v is not None and (type(v) is not int or not 0 <= v <= d['max']) for v,d in zip(scores,dimensions)):
            raise ValueError('请填写各维度范围内的整数分数。')
        file_id = data.get('video')
        file = db.execute("SELECT path FROM work_files WHERE id=? AND task_id=? AND group_id=? AND enrollment_id IS NULL AND kind='视频' AND available=1",(file_id,task_id,group_id)).fetchone()
        if confirmed and (not file or not Path(file['path']).is_file() or None in scores):
            raise ValueError('请确认成片原件可读且各项评分完整。')
        labels = data.get('labels',{})
        selected, phrases = {}, []
        for d,score in zip(dimensions,scores):
            words=[]
            for item in d['items']:
                key=item['id']
                if key not in labels or score is None:continue
                locked=labels[key].get('locked')
                if locked is not None and (type(locked) is not int or not 0<=locked<len(levels)):
                    raise ValueError('评语等级无效。')
                grade=level(score,d['max'],levels) if locked is None else locked
                word=item['words'][grade]
                selected[key]={'locked':locked,'grade':grade,'text':word}
                words.append(word)
            if words:phrases.append('，'.join(words))
        generated='；'.join(phrases)+('。' if phrases else '')
        note=str(data.get('note','')).strip()
        manual=data.get('manual')
        final=str(manual).strip() if manual is not None else generated+note
        if confirmed and not final and data.get('allow_empty') is not True:
            raise ValueError('请填写评语或确认留空。')
        total=None if None in scores else sum(scores)
        snapshot={'scores':scores,'labels':selected,'video':file_id,'note':note,'manual':manual,'generated':generated,
                  'final':final,'total':total,'grade':None if total is None else levels[level(total,config['max'],levels)]['name'],
                  'checks':data.get('checks',{}),'rubric':config}
        content=json.dumps(snapshot,ensure_ascii=False)
        revision=(old['revision'] if old else 0)+1
        official=content if confirmed else old['official'] if old else None
        db.execute("""INSERT INTO group_film_reviews(task_id,group_id,draft,official,revision)
            VALUES(?,?,?,?,?) ON CONFLICT(task_id,group_id) DO UPDATE SET draft=excluded.draft,
            official=excluded.official,revision=excluded.revision,updated_at=CURRENT_TIMESTAMP""",
            (task_id,group_id,None if confirmed else content,official,revision))
        updated_scores = []
        if confirmed:
            db.execute('INSERT INTO group_film_history(task_id,group_id,snapshot) VALUES(?,?,?)',(task_id,group_id,content))
        effective = effective_film(official, None if confirmed else snapshot)
        if effective:
            updated_scores = sync_member_scores(ws, db, task_id, group_id, effective, revision)
        return {'updated_scores': updated_scores, 'effective':effective, 'group_id':group_id,'draft':None if confirmed else snapshot,'official':json.loads(official) if official else None,'revision':revision}


def records(db,task):
    return [{**dict(row),'draft':json.loads(row['draft']) if row['draft'] else None,
             'official':json.loads(row['official']) if row['official'] else None,
             'effective':effective_film(row['official'], row['draft'])}
            for row in db.execute('SELECT * FROM group_film_reviews WHERE task_id=?',(task,))]


def linked_member_totals(db, task_id=None, section_id=None):
    query = """SELECT s.id,s.rubric,f.official,f.draft
        FROM scores s JOIN enrollments e ON e.id=s.enrollment_id
        LEFT JOIN group_members m ON m.enrollment_id=s.enrollment_id
            AND m.group_id IN (SELECT id FROM work_groups WHERE task_id=s.task_id)
        LEFT JOIN group_film_reviews f ON f.group_id=m.group_id AND f.task_id=s.task_id
        WHERE json_type(s.rubric,'$.film_adjustment')='object'"""
    arguments = []
    if task_id is not None:
        query += ' AND s.task_id=?'
        arguments.append(task_id)
    if section_id is not None:
        query += ' AND e.section_id=?'
        arguments.append(section_id)
    results = {}
    for row in db.execute(query, arguments):
        film = effective_film(row['official'], row['draft'])
        points = json.loads(row['rubric'])['film_adjustment']['points']
        results[row['id']] = member_total(film, points)[1] if film else None
    return results


def member_comments(db, task_id, section_id=None):
    """Derive the display text from saved reviews and current membership."""
    query = """SELECT e.id, r.snapshot, s.appraisal, s.teacher_note,
                      f.official, f.draft,
                      ref.appraisal group_text, ref.teacher_note group_note
        FROM enrollments e JOIN tasks t ON t.id=?
        JOIN sections sec ON sec.id=e.section_id AND sec.offering_id=t.offering_id
        LEFT JOIN scores s ON s.task_id=t.id AND s.enrollment_id=e.id
        LEFT JOIN individual_report_reviews r ON r.task_id=t.id AND r.enrollment_id=e.id
        LEFT JOIN group_members m ON m.enrollment_id=e.id AND m.group_id IN
            (SELECT g.id FROM work_groups g LEFT JOIN group_section_scope scope ON scope.group_id=g.id
             WHERE g.task_id=t.id AND (scope.section_id IS NULL OR scope.section_id=e.section_id))
        LEFT JOIN group_film_reviews f ON f.group_id=m.group_id AND f.task_id=t.id
        LEFT JOIN scores ref ON ref.group_id=m.group_id AND ref.task_id=t.id
        WHERE e.id NOT IN (SELECT enrollment_id FROM roster_removed)"""
    args = [task_id]
    if section_id is not None:
        query += ' AND e.section_id=?'
        args.append(section_id)
    result = {}
    for row in db.execute(query, args):
        film = effective_film(row['official'], row['draft'])
        group = (film.get('final') or '').strip() if film else ' '.join(
            text.strip() for text in (row['group_text'], row['group_note']) if text and text.strip())
        report = json.loads(row['snapshot'] or '{}')
        parts = (report.get('appraisal'), report.get('teacher_note'), row['appraisal'], row['teacher_note'])
        personal = '\n'.join(dict.fromkeys(text.strip() for text in parts if text and text.strip()))
        result[row['id']] = (f'小组：{group}\n个人：{personal}' if group and personal
                             else group or personal)
    return result
