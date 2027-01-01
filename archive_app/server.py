import argparse
import errno
import base64
import hashlib
import json
import mimetypes
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit
from urllib.request import urlopen

from . import cover_samples, assignment_import, assignment_summary, attendance_import, film_reviews, grade_exports, grades, imports, material_batch, material_documents, shared_materials, quality_reports, review_import, rubrics, structured_rubrics, task_documents, raw_materials
from .media import KINDS
from .workspace import STATUSES, Workspace, decoded, packed, path_input
from .automation.service import service as platform_service

ROOT = Path(__file__).resolve().parent.parent
STATIC = {'/brand.png': ('brand.png', 'image/png'), '/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'), '/style.css': ('style.css', 'text/css'),
          '/quality.css': ('quality.css', 'text/css')}
ALLOWED_PREVIEW = {'.mp4', '.mov', '.m4v', '.webm', '.mkv', '.avi', '.pdf', '.doc', '.docx', '.png', '.jpeg', '.jpg', '.webp', '.txt'}


def pick_work_files(folders=False):
    if sys.platform == 'darwin':
        script = ('''set itemsChosen to choose folder with prompt "选择作品文件夹（包含所有子文件夹）" with multiple selections allowed
''' if folders else '''set itemsChosen to choose file with prompt "选择期末作品文件（可多选，⌘A 全选当前目录）" with multiple selections allowed
''') + '''
set pathsChosen to {}
repeat with anItem in itemsChosen
    set end of pathsChosen to POSIX path of (contents of anItem)
end repeat
set AppleScript's text item delimiters to linefeed
return pathsChosen as text
'''
        command = ['osascript', '-e', script]
    elif sys.platform == 'win32':
        extensions = ';'.join('*' + extension for extension in KINDS)
        script = f'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Windows.Forms
$picker = New-Object System.Windows.Forms.OpenFileDialog
$picker.Title = 'Select coursework files'
$picker.Multiselect = $true
$picker.CheckFileExists = $true
$picker.Filter = 'Coursework files ({extensions})|{extensions}'
try {{
    if ($picker.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {{
        ConvertTo-Json -InputObject @($picker.FileNames) -Compress
    }}
}} finally {{ $picker.Dispose() }}
'''
        encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
        if folders:
            script = '''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Windows.Forms
$picker = New-Object System.Windows.Forms.FolderBrowserDialog
$picker.Description = 'Select coursework folder (including subfolders)'
$picker.ShowNewFolderButton = $false
try {
    if ($picker.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        ConvertTo-Json -InputObject @($picker.SelectedPath) -Compress
    }
} finally { $picker.Dispose() }
'''
            encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
        command = ['powershell.exe', '-NoProfile', '-STA', '-EncodedCommand', encoded]
    else:
        raise ValueError('系统选择器不可用，请粘贴作品文件路径。')
    try:
        result = subprocess.run(command, capture_output=True, encoding='utf-8', errors='replace',
                                check=True, timeout=180)
    except subprocess.CalledProcessError as error:
        if sys.platform == 'darwin' and '(-128)' in error.stderr:
            return {'paths': []}
        raise ValueError('系统选择器不可用，请粘贴作品文件路径。') from error
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError('系统选择器已超时或无法打开，请粘贴作品文件路径。') from error
    if not result.stdout.strip():
        return {'paths': []}
    return {'paths': json.loads(result.stdout) if sys.platform == 'win32' else result.stdout.splitlines()}


def open_local_folder(folder):
    if not folder.is_dir():
        raise ValueError(f'找不到归档目录 {folder}')
    if sys.platform == 'win32':
        os.startfile(folder)
    else:
        command = 'open' if sys.platform == 'darwin' else 'xdg-open'
        try:
            subprocess.run([command, str(folder)], capture_output=True, check=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError(f'无法打开归档目录 {folder}') from error
    return {'directory': str(folder)}


def open_import_download(ws, data):
    path = raw_materials.import_download_location(
        ws, data['kind'], data.get('section'), data.get('term',''))
    if path.is_dir():
        return {**open_local_folder(path), 'file': '', 'selected': False}
    command = None
    if sys.platform == 'darwin':
        command = ['open','-R',str(path)]
    elif sys.platform == 'win32':
        command = ['explorer.exe','/select,',str(path)]
    if command:
        try:
            subprocess.run(command,capture_output=True,check=True,timeout=10)
            return {'directory':str(path.parent),'file':path.name,'selected':True}
        except (OSError,subprocess.SubprocessError):
            pass
    return {**open_local_folder(path.parent),'file':path.name,'selected':False}


def preview_path(workspace, path):
    if path.suffix.lower() not in ('.doc', '.docx'):
        return path
    cache = workspace.directory / '预览缓存'
    cache.mkdir(exist_ok=True)
    fingerprint = f'local-fonts-v1\n{path}\n{path.stat().st_mtime_ns}\n{path.stat().st_size}'
    key = hashlib.sha256(fingerprint.encode()).hexdigest()
    destination = cache / f'{key}.pdf'
    if not destination.exists():
        with tempfile.TemporaryDirectory(prefix='word-', dir=cache) as temp:
            folder = Path(temp)
            source = folder / f'document{path.suffix.lower()}'
            shutil.copyfile(path, source)
            result = imports.convert(source, folder, 'pdf')
            result.replace(destination)
    return destination



def bundled_tool(name):
    fallback = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override' / name
    return shutil.which(name) or (str(fallback) if fallback.is_file() else None)


def pdf_pages(path):
    command = bundled_tool('pdfinfo')
    if not command or not bundled_tool('pdftoppm'):
        return None
    result = subprocess.run([command, str(path)], capture_output=True, check=True, text=True, timeout=15)
    match = re.search(r'^Pages:\s*(\d+)', result.stdout, re.M)
    return int(match[1]) if match else None


def pdf_image(workspace, path, page):
    cache = workspace.directory / '预览缓存'
    cache.mkdir(exist_ok=True)
    stats = path.stat()
    key = hashlib.sha256(f'local-fonts-v1:{path}:{stats.st_mtime_ns}:{stats.st_size}:{page}'.encode()).hexdigest()
    target = cache / (key + '.png')
    if not target.exists():
        with tempfile.TemporaryDirectory(prefix='pdf-', dir=cache) as temp:
            draft = Path(temp) / 'page'
            subprocess.run([bundled_tool('pdftoppm'), '-f', str(page), '-l', str(page), '-singlefile',
                            '-scale-to', '1450', '-png', str(path), str(draft)], capture_output=True, check=True,
                           timeout=25, env=imports.font_environment(cache / '文档字体'))
            draft.with_suffix('.png').replace(target)
    return target


def pick_import_file(ws,data):
    info=raw_materials.location(ws,data['kind'],data.get('section'),data.get('term',''),create=True)
    if sys.platform=='darwin':
        script='on run argv\nreturn POSIX path of (choose file with prompt "选择原始资料" default location (POSIX file (item 1 of argv)))\nend run'
        command=['osascript','-e',script,info['directory']]
        env=None
    elif sys.platform=='win32':
        script='''[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Windows.Forms
$picker=New-Object System.Windows.Forms.OpenFileDialog
$picker.InitialDirectory=$env:HZ_PICK_INITIAL
$picker.Filter='Teaching tables|*.xls;*.xlsx;*.csv;*.tsv;*.doc;*.docx|All files|*.*'
if($picker.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK){[Console]::Write($picker.FileName)}
$picker.Dispose()'''
        command=['powershell.exe','-NoProfile','-STA','-EncodedCommand',base64.b64encode(script.encode('utf-16-le')).decode()]
        env={**os.environ,'HZ_PICK_INITIAL':info['directory']}
    else:
        raise ValueError('当前系统不支持本地选择器，请粘贴路径或上传文件。')
    try:
        result=subprocess.run(command,capture_output=True,encoding='utf-8',check=True,timeout=180,env=env)
    except subprocess.CalledProcessError as error:
        if sys.platform=='darwin' and '-128' in error.stderr: return {'path':'','directory':info['directory']}
        raise ValueError('无法打开选择器，请粘贴路径或上传文件。') from error
    return {'path':result.stdout.strip(),'directory':info['directory']}


def upload_input(data):
    if not data.get('path'): return data
    if data.get('content'): raise ValueError('请只选择一种文件来源。')
    path=path_input(data['path'])
    if path.stat().st_size>assignment_import.MAX_UPLOAD: raise ValueError('请选择不超过 8 MB 的表格。')
    return {**data,'name':path.name,'content':base64.b64encode(path.read_bytes()).decode()}


def save_import_upload(ws,data,kind,result):
    if data.get('phase')=='commit':
        with tempfile.TemporaryDirectory(prefix='raw-import-') as directory:
            source=Path(directory)/Path(data['name']).name
            source.write_bytes(base64.b64decode(data['content']))
            result['archiveWarning']=raw_materials.import_copy(ws,source,kind,section=data['section'])
    return result


def task_standard_action(ws, data):
    scope, phase = data.get('scope'), data.get('phase')
    if scope not in structured_rubrics.SCOPES or phase not in ('load', 'preview', 'save'):
        raise ValueError('请选择要设置的评分标准。')
    with ws.connect() as db:
        if phase == 'save':
            db.execute('BEGIN IMMEDIATE')
        task = ws.task(db, data['task'])
        if task['kind'] != '期末作品' or task['offering_id'] != data['offering']:
            raise ValueError('请选择当前课程的期末任务。')
        previous = task['rubric'].get(scope, {})
        revision = previous.get('revision', 0)
        if phase == 'load':
            course = db.execute('''SELECT c.name FROM courses c JOIN offerings o ON o.course_id=c.id
                WHERE o.id=?''', (task['offering_id'],)).fetchone()
            config = previous or (film_reviews.rubric() if scope == 'film' and '影视灯光设计' in course['name'] else None)
            return {'config': config, 'revision': revision}
        if phase == 'preview':
            filename, payload = task_documents.input_document(ws, data['document'])
            return {'config': structured_rubrics.read_document(filename, payload, scope),
                    'name': filename, 'fingerprint': hashlib.sha256(payload).hexdigest()}
        if data.get('revision') != revision:
            raise ValueError('评分标准已在其他窗口更新，请重新打开后核对。')
        config = structured_rubrics.validate(data['config'], scope)
        config['revision'] = revision + 1
        if document := data.get('document'):
            filename, payload = task_documents.input_document(ws, document)
            if hashlib.sha256(payload).hexdigest() != document.get('fingerprint'):
                raise ValueError('源文档已变化，请重新识别后再保存。')
            path = task_documents.archive_document(ws, filename, payload)
            config['source_id'] = ws.source(db, structured_rubrics.SCOPES[scope] + '评分标准', path, task['offering_id'])
            config['source_name'] = filename
        elif 'source_id' in previous:
            config.update(source_id=previous['source_id'], source_name=previous['source_name'])
        task['rubric'][scope] = config
        db.execute('UPDATE tasks SET rubric=? WHERE id=?', (packed(task['rubric']), task['id']))
        return {'config': config, 'revision': config['revision']}


def application_action(ws, action, data):
    if action.startswith('archive-') and action != 'archive-location':
        from . import acceptance
        return acceptance.action(ws, action, data)
    if action in ('film-review-save', 'report-review-save', 'score'):
        if action == 'film-review-save':
            saved = film_reviews.save(ws, data)
        elif action == 'report-review-save':
            saved = ws.save_report(data)
        else:
            saved = ws.save_score(data['task'], data)
        with ws.connect() as db:
            if ws.task(db, data['task'])['kind'] == '期末作品':
                saved['memberComments'] = film_reviews.member_comments(db, data['task'])
        return saved
    if action == 'task-standard':
        return task_standard_action(ws, data)
    if action=='raw-organize':
        return raw_materials.organize(ws,data.get('download'),data.get('kind'),data.get('section'),data.get('term',''))
    if action=='work-open-location':
        with ws.connect() as db:
            row=db.execute('SELECT path FROM work_files WHERE id=? AND task_id=?',(int(data['file']),int(data['task']))).fetchone()
        if not row or not Path(row['path']).is_file():
            raise ValueError('找不到作品原件，请核对文件位置。')
        path=Path(row['path']).resolve()
        if sys.platform=='darwin':
            subprocess.run(['open','-R',str(path)],capture_output=True,check=True,timeout=10)
            return {'directory':str(path.parent)}
        return open_local_folder(path.parent)
    if action=='raw-open-import':
        return open_import_download(ws,data)
    if action=='raw-open':
        path,_=raw_materials.download_path(ws,int(data['download']))
        return open_local_folder(path.parent)
    if action=='pick' and data.get('kind'):
        return pick_import_file(ws,data)
    if action == 'platform-settings':
        return platform_service(ws).settings(data)
    if action == 'platform-task':
        return platform_service(ws).submit(data)
    if action == 'platform-cancel':
        return platform_service(ws).cancel(int(data['task']))
    if action == 'platform-downloads':
        from .automation.adapters import PLATFORMS
        if data['platform'] not in PLATFORMS:
            raise ValueError('平台不存在。')
        folder = ws.directory / '平台下载' / data['platform']
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        return open_local_folder(folder)
    if action == 'cover-copy-preview':
        return cover_samples.preview(ws,data)
    if action == 'cover-copy-apply':
        return cover_samples.apply(ws,data)
    if action == 'material-batch':
        return material_batch.commit(ws,data)
    if action == 'material-shared-choose':
        return shared_materials.choose(ws,data)
    if action == 'project-add':
        return ws.add_project(data)
    if action == 'project-remove':
        return ws.remove_project(int(data['project']))
    if action in ('material-prepare', 'material-save', 'material-upload'):
        return material_documents.action(ws, action, data)
    if action == 'material-open':
        path = material_documents.current_file(ws, int(data['project']), str(data['number']))
        if sys.platform == 'win32':
            os.startfile(path)
        else:
            command = ['xdg-open', str(path)]
            if sys.platform == 'darwin':
                application = next((app for app in (Path('/Applications/Microsoft Word.app'),
                    Path('/Applications/wpsoffice.app'), Path('/Applications/WPS Office.app')) if app.exists()), None)
                command = ['open', '-a', str(application), str(path)] if application else ['open', str(path)]
            subprocess.run(command,
                           capture_output=True, check=True, timeout=10)
        return {'name': path.name}
    if action.startswith('ai-'):
        from . import ai_assistant
        if action == 'ai-settings': return ai_assistant.info(ws)
        if action == 'ai-settings-save': return ai_assistant.save(ws, data)
        if action == 'ai-settings-clear': return ai_assistant.clear(ws)
        if action == 'ai-document-text': return ai_assistant.document_text(ws, data)
        if action == 'ai-preview': return ai_assistant.preview(ws, data)
        if action == 'ai-generate': return ai_assistant.generate(ws, data)
        raise ValueError('未知的 AI 操作。')
    if action.startswith('app-settings'):
        from . import app_settings
        if action=='app-settings':return app_settings.info(ws)
        if action=='app-settings-save':return app_settings.save(ws,data)
        if action=='app-settings-check':return app_settings.check(ws,data.get('force') is True)
        if action=='app-settings-backup':return app_settings.backup(ws)
        if action=='app-settings-install':
            result=app_settings.check(ws,True)
            if not result.get('release',{}):raise ValueError('请先检查正式发布版本。')
            result=app_settings.backup(ws)
            webbrowser.open(result['release']['url'])
            return result
    if action in ('group-members-save','group-members-remove','group-names-preview','group-names-confirm'):
        from . import folder_groups
        if action=='group-members-save':return folder_groups.save_group(ws,data)
        if action=='group-members-remove':return folder_groups.remove_members(ws,data)
        return folder_groups.pasted_groups(ws,data,commit=action.endswith('confirm'))
    if action in ('work-group-preview','work-group-confirm'):
        from . import folder_groups
        return folder_groups.confirm(ws,data) if action.endswith('confirm') else folder_groups.preview(ws,data)
    if action=='work-picker-list':
        from .review_import import collect_work_paths
        files,warnings=collect_work_paths(data['paths'])
        items={}
        for root in map(Path,data['paths']):
            root=root.resolve()
            if not root.is_dir():continue
            items[str(root)]={'path':str(root),'name':root.name,'directory':True,'depth':0}
            for path,_ in files:
                if not path.is_relative_to(root):continue
                parts=path.relative_to(root).parts
                for depth in range(1,len(parts)+1):
                    child=root.joinpath(*parts[:depth])
                    items[str(child)]={'path':str(child),'name':child.name,'directory':depth<len(parts),'depth':depth}
        return {'items':list(items.values()),'warnings':warnings}
    if action in ('pick-work-files','pick-work-folders'):
        return pick_work_files(folders=action=='pick-work-folders')
    if action in ('personal-folders-preview','personal-folders-confirm'):
        return review_import.personal_folders(ws,data,commit=action.endswith('-confirm'))
    if action in ('work-selection-preview', 'work-selection-confirm'):
        return review_import.work_selection(ws, data, commit=action.endswith('-confirm'))
    if action in ('group-image-preview', 'group-image-confirm'):
        return review_import.group_image(ws, data, commit=action.endswith('-confirm'))
    if action == 'open-archive':
        folder = ws.current_archive_location()
        if folder == ws.default_archive:
            folder.mkdir(exist_ok=True)
        return open_local_folder(folder)
    if action == 'archive-location':
        return ws.set_archive_location(data['path'], data['copy_projects'])
    if action == 'assignment-add':
        return assignment_import.add_assignment(ws, data)
    if action == 'assignment-scores':
        data=upload_input(data)
        return save_import_upload(ws,data,'assignments',assignment_import.assignment_action(ws, data))
    if action == 'assignment-summary':
        return assignment_summary.save_comments(ws, data['section'], data['updates'])
    if action == 'assignment-roster':
        return assignment_summary.edit_roster(ws, data['section'], data)
    if action == 'assignment-column':
        return assignment_summary.change_column(ws, data['section'], data['task'], data)
    if action == 'assignment-sheet':
        return assignment_summary.save_sheet(ws, data['section'], data)
    if action == 'task-document':
        name, payload = task_documents.input_document(ws, data) if (data.get('source') or data.get('content')) else ('', None)
        text = task_documents.read_document(name, payload) if payload is not None else data.get('text', '')
        draft = task_documents.recognize(text, name, data.get('kind', ''))
        return {**draft, 'document_name': name,
                'fingerprint': hashlib.sha256(payload).hexdigest() if payload is not None else ''}
    if action in ('schedule-preview', 'schedule-import'):
        path = path_input(data['path'])
        rows = imports.schedule(path, data.get('term', ''))
        if action == 'schedule-preview':
            return {'rows': rows}
        chosen = data.get('selected')
        if chosen is not None:
            selected = {tuple(item) for item in chosen}
            rows = [r for r in rows if (r['term'], r['course_code'], r['code']) in selected]
        if not rows:
            raise ValueError('请至少选择一个教学班。')
        result=ws.schedule_import(path, rows, data.get('projects', True))
        result['archiveWarning']=raw_materials.import_copy(ws,path,'schedule',rows=rows)
        return result
    if action in ('roster-check', 'roster-confirm'):
        from .course_roster import roster_check
        with ws.connect() as db:
            if action == 'roster-confirm':
                db.execute('BEGIN IMMEDIATE')
                return roster_check(db, int(data['section']), data['signature'])
            return roster_check(db, int(data['section']))
    if action in ('roster-preview', 'roster-replace', 'roster-add', 'roster-remove'):
        from . import course_roster
        section = int(data['section'])
        if action in ('roster-preview', 'roster-replace'):
            path = path_input(data['path'])
            commit = action == 'roster-replace'
            result = course_roster.change(ws, section, 'replace', path=path, data=data, commit=commit)
            if commit:
                result['archiveWarning'] = raw_materials.import_copy(ws, path, 'students', section=section)
            return result
        return course_roster.change(ws, section, action.removeprefix('roster-'), data=data, commit=True)
    if action == 'roster-import':
        path=path_input(data['path'])
        result=ws.roster_import(data['section'], path)
        result['archiveWarning']=raw_materials.import_copy(ws,path,'students',section=data['section'])
        return result
    if action == 'scan':
        roots = list(dict.fromkeys(path_input(item, True) for item in data['paths']))
        roots = [root for root in roots if not any(other in root.parents for other in roots)]
        if not roots:
            raise ValueError('请至少选择一个作品目录。')
        return ws.scan(data['task'], roots)
    if action == 'grade-inputs':
        return grades.save_inputs(ws, data['section'], data['updates'])
    if action == 'grade-final-task':
        return grades.set_final_task(ws, data['section'], data['task'])
    if action == 'attendance-import':
        data=upload_input(data)
        return save_import_upload(ws,data,'attendance',attendance_import.attendance_action(ws, data))
    if action == 'attendance-rule':
        return grades.save_attendance_rule(ws, data['section'], data)
    if action == 'attendance-status':
        return grades.save_attendance_status(ws, data)
    if action == 'academic-portal':
        return grades.save_portal(ws, data['url'])
    if action == 'quality-report-text':
        return quality_reports.save_text(ws, data['section'], data['updates'], data['baseline'])
    if action == 'group-import':
        from . import folder_groups
        if not data.get('section'):raise ValueError('请先选择当前教学班。')
        if data.get('path'):
            path=path_input(data['path'])
            aliases={**imports.ROSTER_ALIASES,'group':('小组','组别','组号','小组名称')}
            rows=[{'label':row['group'],'identifier':row['name'] or row['number'],'number':row['number']}
                  for _,table in imports.sheets(path) for row,_ in imports.records(table,aliases,('group',))
                  if row['number'] or row['name']]
            return folder_groups.replace_group_rows(ws,data,rows,commit=data.get('phase')=='commit')
        return folder_groups.pasted_groups(ws,data,commit=data.get('phase')=='commit')
    with ws.connect() as db:
        if action == 'project':
            db.execute('BEGIN IMMEDIATE')
            return ws.create_project(db, data['section'])
        if action == 'material':
            if data['status'] not in STATUSES:
                raise ValueError('无效的归档状态。')
            material_documents.set_status(db,data['project'],data['number'],data['status'],data.get('note',''))
        elif action == 'plan':
            details = rubrics.validate_plan(data['details'])
            db.execute('''INSERT INTO plans(course_id,details,source) VALUES(?,?,?) ON CONFLICT(course_id)
                DO UPDATE SET details=excluded.details,source=excluded.source''',
                       (data['course'], packed(details), data.get('source', '')))
        elif action == 'task':
            title = data['title'].strip()
            if not title:
                raise ValueError('请填写考核任务名称。')
            if data['kind'] not in ('期末作品', '平时作业') or data['mode'] not in ('综合评分', '分项评分'):
                raise ValueError('无效的任务类别或评分方式。')
            rubric = rubrics.validate_rubric(data['rubric'], data['mode'])
            offering_id = data['offering']
            document = data.get('document')
            supplied = task_documents.input_document(ws, document) if document else None
            if supplied and hashlib.sha256(supplied[1]).hexdigest() != document.get('fingerprint'):
                raise ValueError('文档已变化，请重新识别后再保存。')
            db.execute('BEGIN IMMEDIATE')
            task = None
            if data.get('id'):
                task = ws.task(db, data['id'])
                if task['offering_id'] != offering_id:
                    raise ValueError('只能更新当前课程的考核任务。')
            for scope in structured_rubrics.SCOPES:
                rubric.pop(scope, None)
                if task and scope in task['rubric']:
                    rubric[scope] = task['rubric'][scope]
            values = (title, data['kind'], data['mode'], packed(rubric), data.get('requirements', ''))
            if task:
                db.execute('UPDATE tasks SET title=?,kind=?,mode=?,rubric=?,requirements=? WHERE id=?', (*values, task['id']))
                task_id = task['id']
            else:
                task_id = db.execute('INSERT INTO tasks(title,kind,mode,rubric,requirements,offering_id) VALUES(?,?,?,?,?,?) RETURNING id',
                                     (*values, offering_id)).fetchone()[0]
            if supplied:
                path = task_documents.archive_document(ws, *supplied)
                source_id = ws.source(db, '考核任务文档', path, offering_id)
                db.execute('INSERT INTO task_documents VALUES(?,?) ON CONFLICT(task_id) DO UPDATE SET source_id=excluded.source_id',
                           (task_id, source_id))
            return {'id': task_id}
        elif action == 'group':
            task = ws.task(db, data['task'])
            label = data['label'].strip()
            if not label:
                raise ValueError('请填写小组名称。')
            return {'id': ws.group(db, task['id'], label, 'list:' + imports.clean(label))}
        elif action in ('member', 'file-match'):
            task = ws.task(db, data['task'])
            group, enrollment = data.get('group'), data.get('student')
            ws.validate_target(db, task, group, enrollment)
            if action == 'member':
                if enrollment is None:
                    raise ValueError('请选择学生。')
                ws.set_member(db, task['id'], group, enrollment, True)
            else:
                file = db.execute('SELECT * FROM work_files WHERE task_id=? AND id=?', (task['id'], data['file'])).fetchone()
                if not file:
                    raise ValueError('找不到作品文件。')
                method = '手动关联学生' if enrollment else ('手动关联小组' if group else '手动解除关联')
                if not (enrollment or group) and task['kind'] == '期末作品':
                    method = '待匹配（已手动清空）'
                if enrollment and group and task['kind'] != '期末作品':
                    ws.set_member(db, task['id'], group, enrollment, True)
                elif enrollment and group:
                    other = db.execute('''SELECT 1 FROM group_members m JOIN work_groups g ON g.id=m.group_id
                        WHERE m.enrollment_id=? AND g.task_id=? AND m.group_id<>?''',
                                       (enrollment, task['id'], group)).fetchone()
                    if other:
                        raise ValueError('所选学生已在其他小组，请调整文件的关联对象。')
                db.execute('UPDATE work_files SET enrollment_id=?,group_id=?,manual=1,match=? WHERE id=?',
                           (enrollment, group, method, file['id']))
        elif action == 'source':
            path = path_input(data['path'], data.get('folder', False))
            ws.source(db, data['kind'], path, data.get('offering'), data.get('section'))
        elif action == 'restore':
            prior = db.execute('SELECT score_id,snapshot FROM score_history WHERE id=?', (data['version'],)).fetchone()
            if prior is None:
                raise ValueError('评分版本不存在。')
            snapshot = json.loads(prior['snapshot'])
            score_id = prior['score_id']
            db.execute('''UPDATE scores SET score=?,parts=?,appraisal=?,teacher_note=?,rubric=?,saved_at=CURRENT_TIMESTAMP WHERE id=?''',
                       (snapshot['score'], packed(snapshot['parts']), snapshot['appraisal'], snapshot['teacher_note'], packed(snapshot['rubric']), score_id))
            current = decoded(db.execute('SELECT * FROM scores WHERE id=?', (score_id,)).fetchone(), 'parts', 'rubric')
            db.execute('INSERT INTO score_history(score_id,snapshot) VALUES(?,?)', (score_id, packed(current)))
            return current
        elif action == 'open-project':
            project = db.execute('SELECT directory FROM projects WHERE id=?', (data['project'],)).fetchone()
            if project is None:
                raise ValueError('请先建立归档项目。')
            folder = Path(project['directory'])
            if data.get('number') in ('02','03'):
                return open_local_folder(material_documents.material_folder(ws,int(data['project']),data['number']))
            if data.get('number'):
                title = db.execute('SELECT title FROM materials WHERE project_id=? AND number=?', (data['project'], data['number'])).fetchone()
                if title is None:
                    raise ValueError('材料不存在。')
                folder = folder / '03 正式归档材料' / f"{data['number']} {title['title']}"
            return open_local_folder(folder)
        elif action == 'pick':
            if sys.platform == 'win32':
                picker = 'FolderBrowserDialog' if data.get('folder') else 'OpenFileDialog'
                property_name = 'SelectedPath' if data.get('folder') else 'FileName'
                script = f'''[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Windows.Forms
$p=New-Object System.Windows.Forms.{picker}
if($p.ShowDialog() -eq 'OK'){{[Console]::Write($p.{property_name})}}
$p.Dispose()'''
                result = subprocess.run(['powershell.exe','-NoProfile','-STA','-EncodedCommand',
                    base64.b64encode(script.encode('utf-16-le')).decode()], capture_output=True, encoding='utf-8', check=True, timeout=180)
                return {'path':result.stdout.strip()}
            if sys.platform != 'darwin':
                raise ValueError('请直接粘贴本地路径。')
            phrase = 'choose folder' if data.get('folder') else 'choose file'
            try:
                result = subprocess.run(['osascript', '-e', f'POSIX path of ({phrase})'],
                                        capture_output=True, text=True, check=True, timeout=105)
            except subprocess.CalledProcessError as error:
                if '-128' in error.stderr:
                    return {'path': ''}
                raise ValueError('系统选择器不可用。可在 Finder 中拷贝路径后粘贴。') from error
            return {'path': result.stdout.strip()}
        else:
            raise ValueError('功能不存在。')
    return {'ok': True}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        if not self.requestline.startswith('GET /api/media/'):
            super().log_message(format, *args)

    def security_headers(self, wasm_worker=False):
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'same-origin')
        scripts = "script-src 'self' 'wasm-unsafe-eval'; " if wasm_worker else ''
        self.send_header('Content-Security-Policy', f"default-src 'self'; {scripts}style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'self'; base-uri 'none'")

    def valid_host(self):
        return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')

    def respond(self, data, status=200):
        payload = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.security_headers()
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(payload)

    def send_file(self, path, mime=None, download=None, *, wasm_worker=False):
        try:
            file = path.open('rb')
        except (FileNotFoundError, IsADirectoryError):
            return self.respond({'error': '原始文件已移动或不可读取。'}, 404)
        with file:
            size = os.fstat(file.fileno()).st_size
            start, end = 0, size - 1
            range_value = self.headers.get('Range')
            match = re.fullmatch(r'bytes=(\d*)-(\d*)', range_value) if range_value else None
            if match and (match[1] or match[2]):
                if match[1]:
                    start = int(match[1])
                    end = min(int(match[2]), end) if match[2] else end
                elif match[2]:
                    start = max(0, size - int(match[2]))
            if range_value and (not match or not any(match.groups()) or start > end):
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            self.send_response(206 if match else 200)
            self.security_headers(wasm_worker)
            self.send_header('Content-Type', mime or mimetypes.guess_type(path)[0] or 'application/octet-stream')
            self.send_header('Content-Length', str(end - start + 1))
            self.send_header('Accept-Ranges', 'bytes')
            if match:
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            if download:
                self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(download))
            self.end_headers()
            if self.command == 'HEAD':
                return
            file.seek(start)
            remaining = end - start + 1
            while remaining:
                block = file.read(min(1024 * 256, remaining))
                if not block:
                    break
                self.wfile.write(block)
                remaining -= len(block)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.valid_host():
            return self.respond({'error': '请通过本机地址访问。'}, 403)
        if self.headers.get('Sec-Fetch-Site') == 'cross-site' and self.path.startswith('/api/'):
            return self.respond({'error': '请从本地工作台访问。'}, 403)
        url = urlsplit(self.path)
        ws = self.server.workspace
        try:
            if url.path == '/api/instance':
                from .app_settings import VERSION
                return self.respond({'version': VERSION, 'program': str(ROOT), 'data': str(ws.directory)})
            if url.path in STATIC:
                filename, mime = STATIC[url.path]
                return self.send_file(ROOT / 'web' / filename, mime + '; charset=utf-8')
            cover = re.fullmatch(r'/api/cover-previews/([a-f0-9]{32})/(source|\d+)(?:/(document|pages/\d+))?',url.path)
            if cover:
                pdf,word=cover_samples.asset(ws,cover[1],cover[2])
                if 'download' in parse_qs(url.query):
                    return self.send_file(word,'application/octet-stream',word.name)
                if cover[3]=='document':return self.respond({'pages':pdf_pages(pdf)})
                if cover[3]:
                    page=int(cover[3].split('/')[1]);pages=pdf_pages(pdf)
                    if not pages or not 1<=page<=pages:raise ValueError('此页不可用。')
                    return self.send_file(pdf_image(ws,pdf,page),'image/png')
                return self.send_file(pdf,'application/pdf')
            if url.path == '/api/material-batch':
                return self.respond(material_batch.preview(ws,int(parse_qs(url.query)['offering'][0])))
            legacy = re.fullmatch(r'/api/material-legacy/(\d+)/(02|03)',url.path)
            if legacy:
                with ws.connect() as db:
                    path = material_documents.path_for(material_documents.legacy_info(db,int(legacy[1]),legacy[2]))
                if not path or not path.is_file():
                    raise ValueError('迁移前文件不存在。')
                return self.send_file(path,'application/octet-stream',path.name)
            if url.path == '/api/overview':
                return self.respond(ws.overview())
            if url.path == '/api/platforms':
                return self.respond(platform_service(ws).overview())
            if url.path == '/api/raw-location':
                query=parse_qs(url.query)
                return self.respond(raw_materials.location(ws,query['kind'][0],int(query['section'][0]) if query.get('section') else None,query.get('term',[''])[0]))
            platform_file = re.fullmatch(r'/api/platform-downloads/(\d+)', url.path)
            if platform_file:
                path,name=raw_materials.download_path(ws,int(platform_file[1]))
                return self.send_file(path, download=name)
            material = re.fullmatch(r'/api/materials/(\d+)/(\d{2})(?:/(file(?:/(?:document|pages/\d+))?))?', url.path)
            if material:
                project, number, kind = int(material[1]), material[2], material[3]
                if kind is None:
                    return self.respond(material_documents.read_form(ws, project, number))
                path = material_documents.current_file(ws, project, number)
                if 'download' in parse_qs(url.query):
                    return self.send_file(path, 'application/octet-stream', path.name)
                if path.suffix.lower() not in ALLOWED_PREVIEW:
                    raise ValueError('此格式请下载或在本机软件中打开。')
                prepared = preview_path(ws, path)
                if kind != 'file':
                    kind = kind.removeprefix('file/')
                    if prepared.suffix.lower() != '.pdf':
                        raise ValueError('此文件无法分页预览。')
                    pages = pdf_pages(prepared)
                    if kind == 'document':
                        return self.respond({'pages': pages})
                    page = int(kind.split('/')[1])
                    if not pages or not 1 <= page <= pages:
                        raise ValueError('此页不可用。')
                    return self.send_file(pdf_image(ws, prepared, page), 'image/png')
                return self.send_file(prepared)
            generated = re.fullmatch(r'/api/archive-generated/(\d+)',url.path)
            if generated:
                with ws.connect() as db:
                    row = db.execute("SELECT path,checksum FROM archive_files WHERE id=? AND origin LIKE '本地生成%'",
                                     (int(generated[1]),)).fetchone()
                if not row:
                    raise ValueError('找不到中间材料。')
                path = Path(row['path'])
                if raw_materials.digest(path)!=row['checksum']:
                    raise ValueError('文件已改变，请重新核对。')
                return self.send_file(path,download=path.name.split('-',1)[-1])
            grade_route = re.fullmatch(r'/api/grades/(\d+)(?:/(attendance|process|register|quality|quality\.docx|quality\.pdf))?', url.path)
            if grade_route:
                section, kind = int(grade_route[1]), grade_route[2]
                if not kind:
                    book = grades.gradebook(ws, section)[0]
                    book['overallDistribution'] = quality_reports.distribution(row['total'] for row in book['rows'])
                    return self.respond(book)
                if kind == 'quality':
                    return self.respond(quality_reports.report_for_section(ws, section))
                if kind == 'quality.docx':
                    return self.send_download(*quality_reports.export_word(ws,section))
                if kind == 'quality.pdf':
                    return self.send_download(*quality_reports.export_pdf(ws, section))
                payload, filename = grade_exports.export_grades(ws, section, kind)
                return self.send_download(payload, filename)
            if url.path == '/api/integration':
                query = parse_qs(url.query)
                section = int(query['section'][0]) if 'section' in query else None
                return self.respond(ws.integration_data(int(query['offering'][0]), section))
            if url.path == '/api/roster':
                query = parse_qs(url.query)
                with ws.connect() as db:
                    students = ws.students(db, int(query['offering'][0]))
                    return self.respond([student for student in students if student['section_id'] == int(query['section'][0])])
            if url.path == '/api/review':
                return self.respond(ws.review(int(parse_qs(url.query)['task'][0])))
            if url.path == '/api/review/appraisals':
                query = parse_qs(url.query)
                return self.send_download(*grade_exports.export_appraisals(ws, int(query['task'][0]), int(query['section'][0])))
            if url.path in ('/api/assignments/summary', '/api/assignments/summary.xlsx'):
                section = int(parse_qs(url.query)['section'][0])
                if url.path.endswith('.xlsx'):
                    return self.send_download(*grade_exports.export_assignment_summary(ws, section))
                return self.respond(assignment_summary.read_summary(ws, section))
            if url.path == '/api/history':
                with ws.connect() as db:
                    return self.respond([decoded(row, 'snapshot') for row in db.execute(
                        'SELECT * FROM score_history WHERE score_id=? ORDER BY id DESC', (int(parse_qs(url.query)['id'][0]),))])
            media = re.fullmatch(r'/api/(media|source-file)/(\d+)(?:/(document|pages/\d+))?', url.path)
            if media:
                table = 'work_files' if media[1] == 'media' else 'sources'
                with ws.connect() as db:
                    row = db.execute(f'SELECT path FROM {table} WHERE id=?', (int(media[2]),)).fetchone()
                if row is None:
                    return self.respond({'error': '文件未登记。'}, 404)
                path = Path(row['path'])
                if 'download' in parse_qs(url.query):
                    return self.send_file(path, 'application/octet-stream', path.name)
                if path.suffix.lower() not in ALLOWED_PREVIEW:
                    return self.respond({'error': '这个格式可以保存原件后用本地软件打开。'}, 415)
                prepared = preview_path(ws, path)
                if media[3]:
                    if prepared.suffix.lower() != '.pdf':
                        return self.respond({'error': '此文件无法分页预览。'}, 415)
                    pages = pdf_pages(prepared)
                    if media[3] == 'document':
                        return self.respond({'pages': pages})
                    page = int(media[3].split('/')[1])
                    if not pages or not 1 <= page <= pages:
                        return self.respond({'error': '此页不可用。'}, 404)
                    return self.send_file(pdf_image(ws, prepared, page), 'image/png')
                return self.send_file(prepared)
            return self.respond({'error': '页面不存在。'}, 404)
        except (BrokenPipeError, ConnectionResetError):
            return
        except (KeyError, ValueError, OSError, subprocess.SubprocessError) as error:
            return self.respond({'error': str(error)}, 400)

    def send_download(self, payload, filename):
        self.send_response(200)
        self.security_headers()
        mime = mimetypes.guess_type(filename)[0] or 'application/octet-stream'
        self.send_header('Content-Type', mime)
        self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(filename))
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(payload)

    def do_POST(self):
        if not self.valid_host() or self.headers.get('Origin') != 'http://' + self.headers.get('Host', ''):
            return self.respond({'error': '请从本地工作台提交操作。'}, 403)
        if not self.path.startswith('/api/actions/') or self.headers.get_content_type() != 'application/json':
            return self.respond({'error': '无效的请求。'}, 400)
        try:
            action = self.path.removeprefix('/api/actions/')
            size = int(self.headers.get('Content-Length', '0'))
            limit = 24 * 1024 * 1024 if action in ('ai-document-text', 'task', 'task-document', 'task-standard', 'assignment-scores', 'attendance-import', 'material-upload', 'cover-copy-preview', 'group-names-preview', 'group-names-confirm') else 2 * 1024 * 1024
            if not 0 < size <= limit:
                raise ValueError('提交内容为空或过大。')
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError('无效的数据结构。')
            result = application_action(self.server.workspace, action, data)
            self.respond(result)
        except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, subprocess.SubprocessError) as error:
            self.respond({'error': str(error)}, 400)


def open_server(port, data, open_browser):
    from .app_settings import VERSION
    identity = {'version': VERSION, 'program': str(ROOT), 'data': str(data.resolve())}
    for candidate in range(port, port + 32 if open_browser and port else port + 1):
        try:
            return ThreadingHTTPServer(('127.0.0.1', candidate), Handler)
        except OSError as error:
            if not open_browser or error.errno != errno.EADDRINUSE:
                raise
        # An occupied port may belong to an older installation or a different data directory.
        address = f'http://127.0.0.1:{candidate}/'
        try:
            with urlopen(address + 'api/instance', timeout=1) as response:
                current = json.load(response)
        except (OSError, ValueError):
            continue
        if current == identity:
            webbrowser.open(address)
            return None
    raise OSError('未找到可用的本机端口，请关闭不再使用的工作台窗口后重试。')


def main():
    parser = argparse.ArgumentParser(description='华珠教师归档助手')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--data', type=Path, default=ROOT / '运行数据')
    parser.add_argument('--open', action='store_true', help='启动后打开工作台')
    args = parser.parse_args()
    server = open_server(args.port, args.data, args.open)
    if server is None:
        return
    with server:
        server.workspace = Workspace(args.data)
        server.workspace.automation_port = server.server_port
        from .app_settings import startup
        import threading
        threading.Thread(target=startup,args=(server.workspace,),daemon=True).start()
        address = f'http://127.0.0.1:{server.server_port}/'
        print(f'华珠教师归档助手正在运行：{address}', flush=True)
        if args.open:
            webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
