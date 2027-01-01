import queue
import json
import os
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
import re
import threading

from .adapters import PLATFORMS, clean_url
from .browser_manager import BrowserManager
from .browser_runtime import MODES, inventory, BrowserStartError, mode_for
import sys
from .adapters.chaoxing_statistics import StatisticsAwaiting
from .tasks import EXPORTS, options_for, execute, NeedsLogin, JobCancelled
from ..workspace import packed

SERVICES = {}
SERVICES_LOCK = threading.Lock()
ACTIONS = {'connect', 'relogin', 'inspect', 'confirm-login', 'disconnect'}
BUSY = ('queued', 'running')
STATUS_LABELS = {'disconnected': '未连接', 'awaiting_login': '待教师登录或验证',
                 'teacher_confirmed': '教师已确认登录', 'unreachable': '访问受阻'}
TASK_LABELS = {'queued': '等待执行', 'running': '执行中', 'awaiting_user': '等待教师操作',
               'completed': '已完成', 'completed_with_errors': '部分完成，需核对', 'failed': '失败', 'cancelled': '已取消'}


class SyncService:
    def __init__(self, ws):
        self.ws = ws
        self.commands = queue.Queue()
        self.manager = None
        self.thread = None
        self.guard = threading.Lock()
        with ws.connect() as db:
            for key, platform in PLATFORMS.items():
                db.execute('INSERT OR IGNORE INTO platform_connections(platform,entry_url) VALUES(?,?)',
                           (key, platform['entry_url']))
            db.execute("UPDATE platform_connections SET status='disconnected'")
            interrupted = [row['id'] for row in db.execute("SELECT id FROM sync_tasks WHERE status IN ('queued','running')")]
            for task in interrupted:
                self.update(db, task, 'failed', '工作台已重启，请连接平台后重试。')

    @staticmethod
    def update(db, task, status, message, snapshot=None, progress=None):
        db.execute('''UPDATE sync_tasks SET status=?,message=?,progress=COALESCE(?,progress),snapshot=COALESCE(?,snapshot),
            updated_at=CURRENT_TIMESTAMP WHERE id=?''',
                   (status, message, 100 if status in ('completed','completed_with_errors') else progress,
                    packed(snapshot) if snapshot is not None else None, task))
        db.execute('INSERT INTO sync_task_logs(task_id,message) VALUES(?,?)', (task, message))

    def overview(self):
        with self.ws.connect() as db:
            connections = [dict(row) for row in db.execute('SELECT * FROM platform_connections ORDER BY platform')]
            tasks = [dict(row) for row in db.execute('SELECT * FROM sync_tasks ORDER BY id DESC LIMIT 30')]
            for connection in connections:
                connection['name'] = PLATFORMS[connection['platform']]['name']
                connection['statusLabel'] = STATUS_LABELS[connection['status']]
                connection['downloads'] = db.execute('SELECT count(*) FROM platform_downloads WHERE platform=?',
                                                      (connection['platform'],)).fetchone()[0]
                preference=db.execute('SELECT mode FROM platform_browser_preferences WHERE platform=?',(connection['platform'],)).fetchone()
                connection['browser_mode']=preference[0] if preference else 'auto'
                connection['browser_actual']=dict(self.manager.browser_choices.get(connection['platform'],{})) if self.manager else {}
            for task in tasks:
                task['statusLabel'] = TASK_LABELS[task['status']]
                task['logs'] = [dict(row) for row in db.execute(
                    'SELECT message,created_at FROM sync_task_logs WHERE task_id=? ORDER BY id', (task['id'],))]
            downloads = [dict(row) for row in db.execute('''SELECT d.*,l.task_id FROM platform_downloads d
                LEFT JOIN platform_task_downloads l ON l.download_id=d.id ORDER BY d.id DESC LIMIT 60''')]
            from ..raw_materials import describe
            for item in downloads:
                item.update(describe(db,item))
        return {'connections': connections, 'tasks': tasks, 'downloads': downloads, 'exports': EXPORTS, 'stage': 'collection',
                'browsers':inventory()}

    def settings(self, data):
        platform = data['platform']
        if platform not in PLATFORMS:
            raise ValueError('平台不存在。')
        url = clean_url(data['entry_url'])
        label = str(data.get('account_label', '')).strip()
        if len(url) > 1000 or len(label) > 80:
            raise ValueError('地址或账号备注过长。')
        with self.guard:
            with self.ws.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                if db.execute("SELECT 1 FROM sync_tasks WHERE platform=? AND status IN ('queued','running')", (platform,)).fetchone():
                    raise ValueError('请等待当前操作完成后修改连接设置。')
                previous_url = db.execute('SELECT entry_url FROM platform_connections WHERE platform=?',
                                          (platform,)).fetchone()[0]
                prior=db.execute('SELECT mode FROM platform_browser_preferences WHERE platform=?',(platform,)).fetchone()
                old_mode=prior[0] if prior else 'auto'
                mode=data.get('browser_mode',old_mode)
                if mode not in MODES: raise ValueError('请选择有效的自动化浏览器。')
                db.execute('INSERT INTO platform_browser_preferences VALUES(?,?) ON CONFLICT(platform) DO UPDATE SET mode=excluded.mode',(platform,mode))
                db.execute('''UPDATE platform_connections SET entry_url=?,account_label=?,status='disconnected',
                    updated_at=CURRENT_TIMESTAMP WHERE platform=?''', (url, label, platform))
            if (mode!=old_mode or url!=previous_url) and self.thread and self.thread.is_alive():
                self.commands.put(('browser-reset',platform))
        return self.overview()

    def submit(self, data):
        platform, action = data['platform'], data['action']
        if platform not in PLATFORMS or action not in ACTIONS | set(EXPORTS.get(platform, {})):
            raise ValueError('此平台不支持所选操作。')
        with self.guard:
            with self.ws.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                if db.execute("SELECT 1 FROM sync_tasks WHERE platform=? AND status IN ('queued','running')", (platform,)).fetchone():
                    raise ValueError('该平台已有操作在执行，请稍候。')
                retry = data.get('task')
                if retry:
                    row = db.execute('SELECT * FROM sync_tasks WHERE id=?', (retry,)).fetchone()
                    if not row or row['platform']!=platform or row['action']!=action or row['status'] not in ('failed','cancelled','awaiting_user','completed_with_errors'):
                        raise ValueError('此任务无法继续，请重新发起导出。')
                    saved = db.execute('SELECT payload FROM sync_task_options WHERE task_id=?', (retry,)).fetchone()
                    options = json.loads(saved[0]) if saved else {}
                    task = row['id']
                    db.execute("UPDATE sync_tasks SET status='queued',progress=0 WHERE id=?", (task,))
                else:
                    # Read and validate local metadata before creating any browser operation.
                    options = options_for(self.ws,platform,action,data) if action in EXPORTS.get(platform,{}) else {}
                    task = db.execute('INSERT INTO sync_tasks(platform,action,status) VALUES(?,?,?) RETURNING id',
                                      (platform, action, 'queued')).fetchone()[0]
                    db.execute('INSERT INTO sync_task_options VALUES(?,?)', (task,packed(options)))
                db.execute('INSERT INTO sync_task_logs(task_id,message) VALUES(?,?)', (task, '操作已排队。'))
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self.run, daemon=True, name='platform-browser')
                self.thread.start()
            self.commands.put((task, platform, action, options))
        return {'task': task}

    def cancel(self, task):
        with self.ws.connect() as db:
            row = db.execute('SELECT status FROM sync_tasks WHERE id=?', (task,)).fetchone()
            if row is None:
                raise ValueError('任务不存在。')
            if row['status'] in ('queued', 'running', 'awaiting_user'):
                self.update(db, task, 'cancelled', '教师已取消操作。浏览器可通过断开连接关闭。')
        return self.overview()

    def download(self, platform, path, name, checksum):
        if not path:
            # Generic error text avoids persisting signed URLs from browser exceptions.
            with self.ws.connect() as db:
                task = db.execute('SELECT id FROM sync_tasks WHERE platform=? ORDER BY id DESC LIMIT 1', (platform,)).fetchone()
                if task:
                    db.execute('INSERT INTO sync_task_logs(task_id,message) VALUES(?,?)',
                               (task['id'], '下载失败，请在浏览器检查下载状态后重试。'))
            return
        with self.ws.connect() as db:
            return db.execute('INSERT INTO platform_downloads(platform,relative_path,original_name,checksum) VALUES(?,?,?,?) RETURNING id',
                              (platform, path, name, checksum)).fetchone()[0]

    def run(self):
        manager = BrowserManager(self.ws.directory, self.download)
        self.manager = manager
        try:
            while True:
                try:
                    command = self.commands.get(timeout=.2)
                except queue.Empty:
                    manager.pump()
                    continue
                if command[0]=='browser-reset':
                    try: manager.disconnect(command[1])
                    except Exception: pass
                    continue
                task, platform, action, options = command
                with self.ws.connect() as db:
                    row = db.execute('SELECT status FROM sync_tasks WHERE id=?', (task,)).fetchone()
                    if row['status'] == 'cancelled':
                        continue
                    self.update(db, task, 'running', '正在执行平台浏览器操作。')
                    url = db.execute('SELECT entry_url FROM platform_connections WHERE platform=?', (platform,)).fetchone()[0]
                try:
                    if getattr(sys,'frozen',False) and action in ('connect','relogin'):
                        from .browser_setup import prepare_desktop_browser
                        mode = mode_for(self.ws.directory, platform)
                        if mode in ('auto','chromium'):
                            with self.ws.connect() as db:
                                self.update(db,task,'running','正在检查浏览器，首次使用可能需要联网下载。')
                            prepare_desktop_browser(mode)
                            with self.ws.connect() as db:
                                if db.execute('SELECT status FROM sync_tasks WHERE id=?',(task,)).fetchone()[0]=='cancelled':
                                    continue
                    if action in EXPORTS.get(platform, {}):
                        def cancelled():
                            with self.ws.connect() as db:
                                return db.execute('SELECT status FROM sync_tasks WHERE id=?',(task,)).fetchone()[0]=='cancelled'
                        def emit(message, progress=None, snapshot=None, download=None):
                            with self.ws.connect() as db:
                                if download:
                                    db.execute('INSERT OR IGNORE INTO platform_task_downloads VALUES(?,?)',(task,download))
                                if not db.execute('SELECT status FROM sync_tasks WHERE id=?',(task,)).fetchone()[0]=='cancelled':
                                    self.update(db,task,'running',message,snapshot,progress)
                        def save_options(options):
                            with self.ws.connect() as db:
                                db.execute('UPDATE sync_task_options SET payload=? WHERE task_id=?',(packed(options),task))
                        result = execute(self.ws,manager,platform,action,options,url,emit,cancelled,save_options)
                        success = sum(i['status']=='completed' for i in result['items'])
                        pending = len(result['items'])-success
                        connection = 'teacher_confirmed'
                        status = 'completed_with_errors' if pending else 'completed'
                        if not success and not any(i.get('download') for i in result['items']):
                            status = 'failed'
                        message = f'已完成 {success} 项，需核对或重试 {pending} 项。原始文件已保存，未自动修改本地名单和成绩。'
                    elif action == 'disconnect':
                        manager.disconnect(platform)
                        result, connection, status = {}, 'disconnected', 'completed'
                        message = '浏览器已关闭，本地会话可在下次连接时复用。'
                    else:
                        if action == 'connect':
                            result = manager.connect(platform, url)
                        elif action == 'relogin':
                            result = manager.relogin(platform, url)
                        else:
                            result = manager.inspect(platform)
                        confirmed = action == 'confirm-login' and not result['loginRequired'] and not result['verificationPresent']
                        with self.ws.connect() as db:
                            prior = db.execute('SELECT status FROM platform_connections WHERE platform=?', (platform,)).fetchone()[0]
                        retained = prior == 'teacher_confirmed' and not result['loginRequired'] and not result['verificationPresent']
                        connection = 'teacher_confirmed' if confirmed or retained else 'awaiting_login'
                        status = 'completed' if confirmed or action == 'inspect' else 'awaiting_user'
                        message = ('已记录教师登录确认及当前页面结构。' if confirmed else
                                   '已读取当前页面结构。请由教师完成登录、验证码或页面导航后再次调研。')
                    with self.ws.connect() as db:
                        cancelled = db.execute('SELECT status FROM sync_tasks WHERE id=?', (task,)).fetchone()[0] == 'cancelled'
                        if cancelled:
                            continue
                        self.update(db, task, status, message, result)
                        db.execute('''UPDATE platform_connections SET status=?,last_inspected=CURRENT_TIMESTAMP,
                            updated_at=CURRENT_TIMESTAMP WHERE platform=?''', (connection, platform))
                        if action == 'confirm-login' and confirmed:
                            db.execute("""UPDATE sync_tasks SET status='completed',progress=100,message='教师已完成登录确认。'
                                WHERE platform=? AND status='awaiting_user' AND action IN ('connect','relogin','confirm-login')""", (platform,))
                except StatisticsAwaiting as error:
                    with self.ws.connect() as db:
                        if db.execute('SELECT status FROM sync_tasks WHERE id=?',(task,)).fetchone()[0]!='cancelled':
                            self.update(db,task,'awaiting_user',error.message)
                except NeedsLogin:
                    with self.ws.connect() as db:
                        if db.execute('SELECT status FROM sync_tasks WHERE id=?',(task,)).fetchone()[0]!='cancelled':
                            self.update(db,task,'awaiting_user','请在平台浏览器完成登录或验证，点击「我已完成登录」后，再点击此任务的「继续」。')
                            db.execute("UPDATE platform_connections SET status='awaiting_login' WHERE platform=?",(platform,))
                except JobCancelled:
                    pass
                except Exception as error:
                    # Do not store Playwright exception strings: they can contain credentials or signed URLs.
                    if isinstance(error,BrowserStartError):
                        message=str(error)
                    elif isinstance(error, (ImportError, ModuleNotFoundError)):
                        message = '缺少 Playwright，请使用项目虚拟环境安装 requirements.txt 后重启工作台。'
                    elif 'Executable doesn' in str(error):
                        message = '缺少自动化浏览器，请重新运行「安装依赖」，或选择已安装的 Chrome / Edge。'
                    elif type(error).__name__ == 'TimeoutError':
                        message = '页面加载超时，请检查校园网、代理设置或平台入口后重试。'
                    elif 'CERT' in str(error):
                        message = '平台证书验证失败，请在浏览器检查网络或联系平台管理员。'
                    else:
                        message = '浏览器连接或页面读取失败。请检查平台地址、网络及浏览器窗口后重试。'
                    with self.ws.connect() as db:
                        if db.execute('SELECT status FROM sync_tasks WHERE id=?', (task,)).fetchone()[0] != 'cancelled':
                            code = re.search(r'net::ERR_[A-Z_]+', str(error))
                            self.update(db, task, 'failed', message, {'errorType': type(error).__name__,
                                'networkError': code[0] if code else ''})
                            db.execute("UPDATE platform_connections SET status='unreachable' WHERE platform=?", (platform,))
                finally:
                    manager.pump()
        finally:
            manager.close()


class RemoteService:
    """Share one browser owner when several local workbench ports use one workspace."""

    def __init__(self, port):
        self.base = f'http://127.0.0.1:{port}'

    def request(self, route, data=None):
        request = Request(self.base + route, data=packed(data).encode() if data is not None else None,
                          headers={'Content-Type': 'application/json', 'Origin': self.base})
        try:
            with urlopen(request, timeout=10) as response:
                return json.load(response)
        except HTTPError as error:
            raise ValueError(json.load(error).get('error', '平台操作失败。')) from None
        except (URLError, OSError):
            raise ValueError('平台浏览器服务暂不可用，请稍后重试。') from None

    def overview(self):
        return self.request('/api/platforms')

    def settings(self, data):
        return self.request('/api/actions/platform-settings', data)

    def submit(self, data):
        return self.request('/api/actions/platform-task', data)

    def cancel(self, task):
        return self.request('/api/actions/platform-cancel', {'task': task})


def process_alive(pid):
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def service(ws):
    key = str(ws.directory)
    with SERVICES_LOCK:
        port = getattr(ws, 'automation_port', 0)
        if port:
            with ws.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                owner = db.execute('SELECT pid,port FROM platform_runtime WHERE id=1').fetchone()
                if owner and owner['pid'] != os.getpid() and process_alive(owner['pid']):
                    return RemoteService(owner['port'])
                db.execute('INSERT INTO platform_runtime VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET pid=excluded.pid,port=excluded.port',
                           (os.getpid(), port))
        if key not in SERVICES:
            SERVICES[key] = SyncService(ws)
        return SERVICES[key]
