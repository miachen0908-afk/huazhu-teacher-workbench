"""Download jobs. Platform data remains in raw files until the teacher imports it."""
from .adapters import describe_page, PlatformVerificationRequired, PlatformNetworkBlocked, PlatformNavigationRequired, PlatformExportFailed
from zipfile import ZipFile, BadZipFile
from .adapters.chaoxing_statistics import export_statistics, StatisticsAwaiting
from .adapters.academic import export_teaching_tasks
from .adapters.chaoxing import course_workspace, open_assignments, assignment_entries, export_assignment
from .. import imports
from ..assignment_import import read_table
from ..attendance_import import sign_in_table

EXPORTS = {'academic': {'export-schedule': '导出教学任务（本学期课表）'},
           'chaoxing': {'export-students': '导出学生名单', 'export-attendance': '导出考勤记录',
                        'export-assignments': '导出平时成绩'}}


NeedsLogin = PlatformVerificationRequired


class JobCancelled(Exception):
    pass


def options_for(ws, platform, action, data):
    if action not in EXPORTS.get(platform, {}):
        raise ValueError('此平台不支持所选导出任务。')
    term = str(data.get('term', '')).strip()
    if len(term) > 100:
        raise ValueError('学期名称过长。')
    if platform == 'academic':
        return {'term': term}
    course = str(data.get('course', '')).strip()
    sections = data.get('sections', [])
    if action == 'export-attendance' and data.get('offering'):
        if type(data['offering']) is not int or data['offering']<=0:
            raise ValueError('请选择有效课程。')
        with ws.connect() as db:
            row = db.execute('SELECT o.id,t.name term FROM offerings o JOIN terms t ON t.id=o.term_id WHERE o.id=?',
                             (data['offering'],)).fetchone()
        if not row or not course or len(course)>200 or (term and term!=row['term']):
            raise ValueError('请核对所选课程、学期和学习通课程名称。')
        return {'term':row['term'],'course':course,'offering':row['id'],'scope':'course'}
    if not course or len(course) > 200 or not isinstance(sections, list) or not 1 <= len(sections) <= 100:
        raise ValueError('请确认学习通课程名称，并选择教学班。')
    if len(set(sections)) != len(sections) or any(not isinstance(v, int) or isinstance(v, bool) for v in sections):
        raise ValueError('教学班选择无效。')
    with ws.connect() as db:
        rows = [dict(db.execute('''SELECT s.id,s.code,s.name,o.id offering_id,t.name term,c.name course
            FROM sections s JOIN offerings o ON o.id=s.offering_id JOIN courses c ON c.id=o.course_id
            JOIN terms t ON t.id=o.term_id WHERE s.id=?''', (v,)).fetchone() or {}) for v in sections]
    if any(not row for row in rows) or len({r['offering_id'] for r in rows}) != 1:
        raise ValueError('请选择同一课程的有效教学班。')
    if term and any(r['term'] != term for r in rows):
        raise ValueError('学期与教学班不一致。')
    if action=='export-attendance':
        return {'term':rows[0]['term'],'course':course,'offering':rows[0]['offering_id'],'scope':'course'}
    return {'term': rows[0]['term'], 'course': course, 'sections': rows}


def validate_file(path, kind, term='', roster=None):
    if kind=='export-attendance' and path.suffix.lower()=='.zip':
        try:
            with ZipFile(path) as archive:
                if not archive.infolist() or archive.testzip() is not None:
                    raise ValueError('压缩包为空或已损坏，请在下载中心重新下载。')
        except (BadZipFile,RuntimeError,NotImplementedError) as error:
            raise ValueError('课程统计压缩包无法校验，请在下载中心核对后重新下载。') from error
        return {'message':'课程统计压缩包已下载，解压后选择考勤表导入。','needs_review':False}
    if kind == 'export-schedule':
        rows = imports.schedule(path, term)
        return {'message':f'已识别 {len(rows)} 个教学班、{len({r["course_code"] for r in rows})} 门课程。','needs_review':False}
    if kind == 'export-students':
        numbers = [row['number'] for row in imports.roster(path)]
    else:
        tables = []
        for _, rows in imports.sheets(path):
            table = sign_in_table(rows) if kind == 'export-attendance' else read_table(rows)
            if table:
                tables.append(table)
        if len(tables) != 1:
            raise ValueError('原文件已保存，但表格结构需要人工核对。')
        table = tables[0]
        if kind == 'export-attendance':
            _, number, _, events, body = table
        else:
            number, body = table['number'], table['body']
        numbers = [str(row[number]).strip() for _, row in body if len(row) > number and str(row[number]).strip()]
    if not numbers or len(numbers) != len(set(numbers)):
        raise ValueError('原文件已保存，但学号缺失或重复，请核对。')
    note = f'已识别 {len(numbers)} 个唯一学号。'
    if kind == 'export-attendance':
        note += f'签到活动 {len(events)} 次。'
    needs_review = not bool(roster)
    if roster:
        extra, missing = set(numbers)-roster, roster-set(numbers)
        if extra or missing:
            needs_review = True
            note += f'与本地名单有差异：新增 {len(extra)} 人，未出现 {len(missing)} 人，请核对后导入。'
        else:
            note += '与本地本班名单一致。'
    else:
        note += '本地尚无名单，导入前请核对教学班。'
    return {'message':note, 'needs_review':needs_review}


def execute(ws, manager, platform, action, options, entry_url, emit, cancelled, save_options=None):
    def checkpoint():
        if cancelled():
            raise JobCancelled()
    checkpoint()
    if action=='export-attendance' and options.get('statistics',{}).get('receipt'):
        receipt=options['statistics']['receipt']
        try:
            validation=validate_file(ws.directory/receipt['path'],action)
        except (ValueError,OSError):
            options['statistics'].pop('receipt')
            options['statistics']['stage']='waiting'
            if save_options:save_options(options)
            emit('本地压缩包缺失或已损坏，将从下载中心重新下载同一记录。',20)
        else:
            item={'label':options['course']+' · 课程统计压缩包','status':'completed','message':validation['message'],'download':receipt['id']}
            emit(item['message'],100,{'items':[item]},receipt['id'])
            return {'items':[item],'options':options}
    context = manager.contexts.get(platform)
    if not context or not any(not p.is_closed() for p in context.pages):
        emit('正在连接平台，请在浏览器中完成需要的登录或验证。', 0)
        manager.connect(platform, entry_url)
        context = manager.contexts[platform]
    page = next(p for p in reversed(context.pages) if not p.is_closed())
    info = describe_page(page)
    if info['loginRequired'] or info['verificationPresent']:
        raise NeedsLogin()
    result = {'items': [], 'options': options}

    def downloaded(download, label, section=None, term=''):
        receipt = manager.download(platform, download)
        if not receipt:
            raise ValueError('下载未完成，请在平台检查后重试。')
        from ..raw_materials import archive_download, OPERATIONS
        archived=({'status':'course_package','message':''} if action=='export-attendance' else
                  archive_download(ws,receipt['id'],OPERATIONS[action],section['id'] if section else None,term or options.get('term','')))
        with ws.connect() as db:
            roster = {r['number'] for r in ws.students(db, section['offering_id']) if r['section_id']==section['id']} if section else None
        try:
            saved_path=ws.directory / receipt['path']
            if action=='export-attendance' and saved_path.suffix.lower()!='.zip':
                raise ValueError('下载结果不是课程统计 ZIP 压缩包，请核对本次下载记录。')
            validation = validate_file(saved_path, action, term, roster)
            note = validation['message']
            status = 'needs_review' if validation['needs_review'] else 'completed'
        except Exception:
            note = ('课程统计原文件已保存，但 ZIP 完整性校验未通过，请在下载中心核对后重新下载。' if action=='export-attendance' else '原始文件已保存，表格校验未通过，请下载核对后再导入。')
            status = 'needs_review'
        note += archived['message']
        if action!='export-attendance' and archived['status']!='archived': status='needs_review'
        if action=='export-attendance':
            with ws.connect() as db:
                db.execute('''INSERT INTO raw_download_context(download_id,kind,term,status,note) VALUES(?,?,?,?,?)
                    ON CONFLICT(download_id) DO UPDATE SET status=excluded.status,note=excluded.note''',
                    (receipt['id'],'attendance',options.get('term',''),'course_package',options['course']+' · '+note))
        item = {'label': label, 'status': status, 'message': note, 'download': receipt['id']}
        result['items'].append(item)
        if action=='export-attendance' and status=='completed':
            options['statistics']['receipt']=receipt
            if save_options:save_options(options)
        emit(label + '：' + note, None, result, receipt['id'])

    if action == 'export-schedule':
        emit('正在导出所选学期的教学任务。', 10)
        download, term = export_teaching_tasks(page, entry_url, options['term'])
        downloaded(download, term + ' 教学任务', term=term)
    else:
        space = context.new_page()
        space.goto('https://i.mooc.chaoxing.com/space/index', wait_until='domcontentloaded', timeout=40000)
        info = describe_page(space)
        if info['loginRequired'] or info['verificationPresent']:
            raise NeedsLogin()
        emit('正在查找已确认的学习通课程：' + options['course'], 5)
        workspace = course_workspace(context, space, options['course'])
        if action=='export-attendance':
            state=options.setdefault('statistics',{})
            def persist(message,state):
                options['statistics']=state
                if save_options:save_options(options)
                emit(message,35,{'items':result['items'],'statistics':state})
            try:
                download=export_statistics(workspace,options['course'],state,persist,checkpoint)
                try:
                    downloaded(download,options['course']+' · 课程统计压缩包')
                except (ValueError,OSError):
                    raise StatisticsAwaiting('文件尚未完整保存，请检查下载中心后继续下载同一条记录。') from None
            except (StatisticsAwaiting,NeedsLogin,JobCancelled):
                raise
            except PlatformNetworkBlocked:
                raise StatisticsAwaiting('平台当前网络访问受阻。请恢复网络后继续，本次导出阶段已保留。')
            except (PlatformNavigationRequired,PlatformExportFailed):
                raise StatisticsAwaiting('无法唯一确认统计、学情统计、一键导出或下载中心记录。请在平台核对后继续；已发起的导出不会重复提交。')
            manager.store.save(platform,context.storage_state(indexed_db=True))
            return result
        if action == 'export-assignments':
            entries = assignment_entries(open_assignments(workspace), [s['code'] for s in options['sections']])
            sections = {s['code']: s for s in options['sections']}
            missing = sections.keys() - {e['section'] for e in entries}
            for code in missing:
                result['items'].append({'label': code, 'status':'failed', 'message':'未找到本班作业，请核对学习通班号及作业发布状态。'})
            if not entries:
                raise ValueError('未找到所选班级作业，请核对学习通课程和班号。')
            work = [(e, sections[e['section']]) for e in entries]
        else:
            work = [(None, s) for s in options['sections']]
        for index, (entry, section) in enumerate(work):
            checkpoint()
            label = section['code'] + (' · ' + entry['title'] if entry else '')
            emit('正在导出 ' + label, round(10 + index / len(work) * 80))
            try:
                if action == 'export-assignments':
                    download = export_assignment(workspace, entry, 60000)
                else:
                    from .adapters.chaoxing import export_students
                    download = export_students(workspace,section['code'])
                downloaded(download, label, section)
            except (NeedsLogin, JobCancelled):
                raise
            except PlatformNetworkBlocked:
                result['items'].append({'label':label,'status':'failed','message':'平台提示网络出口封禁。请切换到平台允许的网络后重试；本次不继续访问考勤入口。'})
                emit('考勤访问受网络限制，已停止后续班级导出。',None,result)
                break
            except PlatformNavigationRequired:
                result['items'].append({'label':label,'status':'failed','message':'无法在当前页面唯一确认班级、统计或导出入口。请在平台核对后重试，原手动导入入口仍可使用。'})
                emit(label+'：需要核对平台页面。',None,result)
            except PlatformExportFailed:
                result['items'].append({'label':label,'status':'failed','message':'平台的导出页面脚本报错，未生成文件。请在学习通刷新核对后重试或手动导出。'})
                emit(label+'：平台导出页面报错，已保留其他下载结果。',None,result)
            except Exception:
                result['items'].append({'label': label, 'status':'failed', 'message':'未完成导出，请检查登录、班号、网络和平台页面后重试。'})
                emit(label + '：未完成，已保留其他下载结果。', None, result)
        checkpoint()
    manager.store.save(platform, context.storage_state(indexed_db=True))
    return result
