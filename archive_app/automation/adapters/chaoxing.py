"""Read-only navigation established from the teacher's live Chaoxing session."""
from . import clean_url, describe_page


def course_workspace(context, space_page, course_name):
    space_page.wait_for_selector('iframe#frame_content', timeout=20000)
    course_list = space_page.frame(name='frame_content')
    link = course_list.get_by_role('link', name=course_name, exact=True)
    link.wait_for(timeout=20000)
    if link.count() != 1:
        raise ValueError('课程名称有多个候选，请教师核对具体课程后继续。')
    # The observed course links open a new window asynchronously.
    with context.expect_page(timeout=20000) as opened:
        link.click()
    page = opened.value
    page.wait_for_load_state('domcontentloaded', timeout=20000)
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


def open_assignments(page):
    existing = page.frame(name='frame_content-zy')
    if existing and '/mooc2-ans/work/mark' in existing.url:
        existing.get_by_role('link', name='返回', exact=True).click()
    elif existing is None or '/mooc2-ans/work/list' not in existing.url:
        page.get_by_text('作业', exact=True).click()
    page.wait_for_selector('iframe#frame_content-zy', timeout=20000)
    frame = page.frame(name='frame_content-zy')
    frame.wait_for_url('**/mooc2-ans/work/list*', timeout=20000)
    frame.locator('li a').filter(has_text='批阅').first.wait_for(timeout=20000)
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


def export_assignment(page, entry, timeout=20000):
    frame = open_assignments(page)
    card = frame.locator('li').filter(has_text=entry['title']).filter(has_text=entry['section'])
    # Check the complete displayed identity, never choose by list index.
    exact = []
    for item in card.all():
        lines = [line.strip() for line in item.inner_text().splitlines() if line.strip()]
        if entry['title'] in lines and entry['section'] in lines:
            exact.append(item)
    if len(exact) != 1:
        raise ValueError('作业或班级匹配不唯一，请手动导出并核对。')
    exact[0].get_by_role('link', name='批阅', exact=True).click()
    frame.wait_for_url('**/mooc2-ans/work/mark*', timeout=timeout)
    export = frame.locator('a:visible').filter(has_text='导出成绩')
    export.first.wait_for(state='visible', timeout=timeout)
    if export.count() != 1:
        raise ValueError('无法唯一识别导出成绩按钮，请手动导出。')
    with page.expect_download(timeout=timeout) as captured:
        export.click()
    return captured.value
