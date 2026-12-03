"""Read-only navigation established from the teacher's live Chaoxing session."""
from . import clean_url, describe_page, PlatformVerificationRequired, PlatformNetworkBlocked, PlatformNavigationRequired, PlatformExportFailed
import re
import time


def download_after(page, action, timeout, checkpoint=None):
    """Chaoxing can deliver exports in a transient popup instead of the parent."""
    received = []
    watched = []
    errors = []
    def on_error(error):
        errors.append(True)  # Do not persist platform script errors containing URLs or personal data.
    def on_download(download):
        received.append(download)
    def watch(target):
        target.on('download',on_download)
        target.on('pageerror',on_error)
        watched.append(target)
    watch(page)
    page.context.on('page',watch)
    try:
        action()
        deadline = time.monotonic()+timeout/1000
        while not received and time.monotonic()<deadline:
            if checkpoint:
                checkpoint()
            page.wait_for_timeout(100)
            if errors:
                raise PlatformExportFailed()
        if not received:
            if describe_page(page)['verificationPresent']:
                raise PlatformVerificationRequired()
            raise PlatformNavigationRequired()
        return received[0]
    finally:
        page.context.remove_listener('page',watch)
        for target in watched:
            target.remove_listener('download',on_download)
            target.remove_listener('pageerror',on_error)


def course_workspace(context, space_page, course_name, timeout=60000):
    space_page.wait_for_selector('iframe#frame_content', timeout=timeout)
    course_list = space_page.frame_locator('iframe#frame_content')
    link = course_list.get_by_role('link', name=course_name, exact=True)
    link.wait_for(timeout=timeout)
    if link.count() != 1:
        raise ValueError('课程名称有多个候选，请教师核对具体课程后继续。')
    # The observed course links open a new window asynchronously.
    with context.expect_page(timeout=timeout) as opened:
        link.click(timeout=timeout)
    page = opened.value
    page.wait_for_load_state('domcontentloaded', timeout=timeout)
    return page


def research_structure(page):
    login = describe_page(page)
    if login['loginRequired'] or login['verificationPresent']:
        raise ValueError('请先完成平台登录或验证码，再继续页面调研。')
    result = []
    for frame in page.frames:
        address = frame.url
        if not address.startswith(('http://', 'https://')):
            continue
        content = frame.evaluate("""() => ({
            text: document.body.innerText.slice(0,7000),
            links:Array.from(document.querySelectorAll('a,button,[role=button],input[type=button],input[type=submit]'))
              .map(e=>({text:(e.tagName==='INPUT'?e.value:e.innerText).trim(),tag:e.tagName,id:e.id,type:e.type||''}))
              .filter(e=>e.text).slice(0,120),
            headers:Array.from(document.querySelectorAll('th')).map(e=>e.innerText.trim()).slice(0,100),
            frames:Array.from(document.querySelectorAll('iframe')).map(e=>({id:e.id,name:e.name}))
        })""")
        result.append({'url': clean_url(address), **content})
    return result


def open_assignments(page, timeout=60000):
    # Other tabs keep hidden iframes alive. Activate the tab before reading or clicking.
    page.get_by_text('作业', exact=True).click(timeout=timeout)
    page.wait_for_selector('iframe#frame_content-zy', timeout=timeout)
    frame = page.frame_locator('iframe#frame_content-zy')
    reviews = frame.locator('li a').filter(has_text='批阅')
    back = frame.get_by_role('link', name='返回', exact=True).filter(visible=True)
    reviews.or_(back).first.wait_for(timeout=timeout)
    if back.count():
        back.click(timeout=timeout)
    frame.locator('li a').filter(has_text='批阅').first.wait_for(timeout=timeout)
    return frame


def assignment_entries(frame, allowed_sections):
    entries = []
    for card in frame.locator('li').all():
        if card.get_by_role('link', name='批阅', exact=True).count() != 1:
            continue
        lines = [line.strip() for line in card.inner_text().splitlines() if line.strip()]
        matching = [section for section in allowed_sections if section in lines]
        if len(matching) != 1:
            continue
        position = lines.index(matching[0])
        if position == 0:
            continue
        entries.append({'title': lines[position - 1], 'section': matching[0]})
    identities = {(entry['title'], entry['section']) for entry in entries}
    if len(identities) != len(entries):
        raise ValueError('同一班级发现同名作业，需人工核对具体任务后再导出。')
    return entries


def export_assignment(page, entry, timeout=60000):
    frame = open_assignments(page,timeout)
    card = frame.locator('li').filter(has_text=entry['title']).filter(has_text=entry['section'])
    # Check the complete displayed identity, never choose by list index.
    exact = []
    for item in card.all():
        lines = [line.strip() for line in item.inner_text().splitlines() if line.strip()]
        if entry['title'] in lines and entry['section'] in lines:
            exact.append(item)
    if len(exact) != 1:
        raise ValueError('作业或班级匹配不唯一，请手动导出并核对。')
    exact[0].get_by_role('link', name='批阅', exact=True).click(timeout=timeout)
    export = frame.locator('a:visible').filter(has_text='导出成绩')
    export.first.wait_for(state='visible', timeout=timeout)
    if export.count() != 1:
        raise ValueError('无法唯一识别导出成绩按钮，请手动导出。')
    return download_after(page,lambda:export.click(timeout=timeout),timeout)


def export_students(page, section, timeout=60000):
    """The teacher's actual Management > Class management > Export roster UI."""
    page.get_by_text('管理', exact=True).click(timeout=timeout)
    page.wait_for_selector('iframe#frame_content-gl', timeout=timeout)
    frame = page.frame_locator('iframe#frame_content-gl')
    frame.locator('#clazzManageIteam').wait_for(timeout=timeout)
    frame.locator('.clazzName').first.wait_for(timeout=timeout)
    names = frame.locator('.clazzName').filter(has_text=re.compile('^'+re.escape(section)+'$'))
    if names.count()!=1:
        raise ValueError('学习通班级匹配不唯一，请核对班号。')
    names.click()
    # The sidebar retains every class. Wait for the selected-class heading outside it.
    frame.locator('#className .nameLong_font').filter(has_text=re.compile('^'+re.escape(section)+'$')).wait_for(timeout=timeout)
    export = frame.get_by_text('导出学生名单', exact=True)
    export.wait_for(timeout=timeout)
    if export.count()!=1:
        raise ValueError('无法唯一识别本班名单导出入口。')
    return download_after(page,lambda:export.click(timeout=timeout),timeout)


def visible_action(frame, labels):
    """Inspect the live visible UI; follow only a single exact read/export action."""
    for label in labels:
        candidates = frame.get_by_text(label, exact=True).filter(visible=True)
        if candidates.count() == 1:
            return candidates
        if candidates.count() > 1:
            raise PlatformNavigationRequired()
    return None


def export_attendance(page, course, state, persist, checkpoint, timeout=120000):
    from .chaoxing_statistics import export_statistics
    return export_statistics(page,course,state,persist,checkpoint,timeout)
