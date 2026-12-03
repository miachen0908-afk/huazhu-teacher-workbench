"""Course statistics exports through visible UI and download-center records."""
import hashlib
import re
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from . import describe_page, PlatformVerificationRequired, PlatformNetworkBlocked, PlatformNavigationRequired, PlatformExportFailed
from .chaoxing import download_after


class StatisticsAwaiting(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def frames(page):
    for frame in page.frames:
        if frame == page.main_frame:
            yield frame
        else:
            try:
                if frame.frame_element().is_visible():
                    yield frame
            except Exception:
                continue


def check(page, checkpoint):
    checkpoint()
    info = describe_page(page)
    if info['loginRequired'] or info['verificationPresent']:
        raise PlatformVerificationRequired()
    for frame in frames(page):
        text = frame.locator('body').inner_text(timeout=3000)
        if re.search(r'IP.{0,15}(?:封禁|禁止访问)|网络出口.{0,10}封禁', text, re.I):
            raise PlatformNetworkBlocked()


def action(page, label, checkpoint, timeout=15000):
    deadline = time.monotonic()+timeout/1000
    while True:
        check(page, checkpoint)
        found = []
        for frame in frames(page):
            locator = frame.get_by_text(label, exact=True).filter(visible=True)
            found.extend(locator.all())
        if len(found) == 1:
            return found[0]
        if len(found)>1 or time.monotonic()>=deadline:
            raise PlatformNavigationRequired()
        page.wait_for_timeout(200)


def click_page(page, locator):
    opened = []
    def on_page(target):
        opened.append(target)
    page.context.on('page', on_page)
    try:
        locator.click(timeout=15000)
        page.wait_for_timeout(300)
        if len(opened)>1:
            raise PlatformNavigationRequired()
        target = opened[0] if opened else page
        target.locator('body').wait_for(state='visible', timeout=15000)
        return target
    finally:
        page.context.remove_listener('page',on_page)


def open_statistics(page, checkpoint):
    page = click_page(page, action(page, '统计', checkpoint))
    page = click_page(page, action(page, '学情统计', checkpoint))
    action(page, '一键导出', checkpoint)
    return page


def center(page, checkpoint):
    page = click_page(page,action(page,'下载中心',checkpoint))
    return page


def records(page):
    """Inspect table/list records, without retaining links or signed URLs."""
    result = []
    for frame in frames(page):
        for row in frame.locator('tr:visible, [role=row]:visible, li:visible').all():
            # Use leaf records only, never an outer list containing multiple exports.
            if row.locator('tr, [role=row], li').count():
                continue
            text = row.inner_text().strip()
            if not text or not re.search(r'导出|下载|生成|处理|\.zip',text,re.I):
                continue
            identity = row.evaluate("""e => ({id:e.dataset.taskId||e.dataset.exportId||e.dataset.downloadId||e.dataset.jobId||(/task|export|download|job/i.test(e.id)?e.id:''),
                time:e.querySelector('time')?.getAttribute('datetime')||'', filename:e.querySelector('[download]')?.getAttribute('download')||''})""")
            normalized = re.sub(r'\s+',' ',text)
            date = re.search(r'20\d{2}[-/]\d{1,2}[-/]\d{1,2}[ T]\d{1,2}:\d{2}(?::\d{2})?',normalized)
            filename = identity['filename'] or next(iter(re.findall(r'[^\s]+\.zip',normalized,re.I)), '')
            stable = identity['id'] or (filename+'|'+(identity['time'] or (date[0] if date else '')))
            # Without a stable task/time identity, do not guess from a changing status label.
            key = stable if stable.strip('|') else hashlib.sha256(normalized.encode()).hexdigest()
            downloads = row.get_by_text('下载',exact=True).filter(visible=True)
            if downloads.count()>1:
                raise PlatformNavigationRequired()
            result.append({'id':identity['id'],'key':key,'name':filename,'time':identity['time'] or (date[0] if date else ''),
                           'text':normalized,'ready':downloads.count()==1 and downloads.is_enabled() and not re.search(r'生成中|处理中|排队中|等待生成',text),
                           'failed':bool(re.search(r'生成失败|导出失败|处理失败',text)), '_download':downloads, '_row':row})
    return result


def public(record):
    return {key:record[key] for key in ('id','key','name','time')}


def same_record(record, saved):
    if record.get('id') and saved.get('id'):
        return record['id']==saved['id']
    return bool(record.get('time') and record['time']==saved.get('time') and
                (not record.get('name') or not saved.get('name') or record['name']==saved['name']))


def has_course(record, course):
    return bool(re.search(r'(?:^|[\s/:：])'+re.escape(course)+r'(?=$|[\s_（(\-—/])',record['text']))


def match_records(items, state):
    job = state.get('record')
    if job:
        return [r for r in items if same_record(r,job)]
    baseline = state.get('baseline',[])
    fresh = [r for r in items if not any(same_record(r,old) for old in baseline)]
    # Course label is required when the center contains multiple courses.
    started = datetime.fromisoformat(state['started_at']).astimezone(ZoneInfo('Asia/Shanghai')).replace(second=0,microsecond=0,tzinfo=None)
    matching=[]
    for record in fresh:
        if not has_course(record,state['course']) or not record['time']:
            continue
        try:
            stamp=datetime.fromisoformat(record['time'].replace('/','-'))
            if stamp.tzinfo:
                stamp=stamp.astimezone(ZoneInfo('Asia/Shanghai')).replace(tzinfo=None)
        except ValueError:
            continue
        if stamp>=started:
            matching.append(record)
    return matching


def export_statistics(page, course, state, persist, checkpoint, timeout=120000):
    """Persist submission intent before clicking; resumes only poll the same export."""
    if not state.get('stage'):
        page = open_statistics(page,checkpoint)
        statistics_page=page
        # Inspect old jobs before submission so an older ready ZIP is never selected.
        page = center(page,checkpoint)
        baseline = [public(r) for r in records(page) if has_course(r,course)]
        page = open_statistics(statistics_page,checkpoint)
        state.update(stage='submitting',course=course,baseline=baseline,
                     started_at=datetime.now(timezone.utc).isoformat())
        persist('正在通过统计 → 学情统计 → 一键导出生成课程统计压缩包。',state)
        export = action(page,'一键导出',checkpoint)
        checkpoint()
        page = click_page(page,export)
        state['stage']='waiting'
        persist('已发起课程级导出，正在下载中心等待本次压缩包。',state)
    page = center(page,checkpoint)
    deadline = time.monotonic()+timeout/1000
    refreshed = time.monotonic()
    while True:
        check(page,checkpoint)
        items = match_records(records(page),state)
        if len(items)>1:
            raise StatisticsAwaiting('下载中心有多个可能的课程导出记录，请核对本次文件后继续；系统不会重复发起导出。')
        if items:
            item = items[0]
            if not state.get('record'):
                state['record']=public(item)
                persist('已匹配本次课程导出记录，等待生成完成。',state)
            if item['failed']:
                state['stage']='export_failed'
                persist('下载中心显示本次导出生成失败。',state)
                raise StatisticsAwaiting('下载中心显示本次导出失败，请在平台处理后继续核对该记录；重新导出需新建任务。')
            if item['ready']:
                checkpoint()
                download = download_after(page,lambda:item['_download'].click(timeout=15000),15000,checkpoint)
                state['stage']='downloaded'
                # Receipt is persisted by tasks.py, only after local save and ZIP validation.
                return download
        if time.monotonic()>=deadline:
            persist('课程统计压缩包尚未生成，已保留本次导出记录。',state)
            raise StatisticsAwaiting('等待已超过两分钟，请在下载中心核对生成状态，再点击继续；系统不会重复发起导出。')
        if time.monotonic()-refreshed>=2:
            refresh=[loc for frame in frames(page) for loc in frame.get_by_text('刷新',exact=True).filter(visible=True).all()]
            if len(refresh)==1:
                checkpoint()
                refresh[0].click(timeout=3000)
            refreshed=time.monotonic()
        page.wait_for_timeout(500)
