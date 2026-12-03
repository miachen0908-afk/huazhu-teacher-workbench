"""Read-only academic report entry and buttons observed in the real teacher session."""
from urllib.parse import urljoin

REPORT_PATH = '/wjstgdfw/jxap.jxapb.html'
TASK_PATH = '/wjstgdfw/jxrw.cdkc.html'


def export_teaching_tasks(page, entry_url, term, timeout=30000):
    """Teacher's teaching-task report, inspected in the authenticated session."""
    page.goto(urljoin(entry_url, TASK_PATH), wait_until='domcontentloaded', timeout=timeout)
    page.locator('#btnQry').wait_for(timeout=timeout)
    if term:
        for selector in ('#sel_xnxq', '#sel_xnxqh'):
            select = page.locator(selector)
            select.select_option(label=term, timeout=timeout)
    else:
        term = page.locator('#sel_xnxq option:checked').inner_text().strip()
        page.locator('#sel_xnxqh').select_option(label=term)
    page.locator('#btnQry').click()
    report = page.frame_locator('iframe[name="frmReport"]')
    report.get_by_text(term, exact=True).wait_for(timeout=timeout)
    with page.expect_download(timeout=timeout) as captured:
        page.locator('#btnOut').click()
    return captured.value, term


def export_schedule(page, entry_url, term, timeout=20000):
    # This report page and these control IDs were inspected on 2026-12-03.
    page.goto(urljoin(entry_url, REPORT_PATH), wait_until='domcontentloaded', timeout=timeout)
    page.locator('#btnQry').wait_for(timeout=timeout)
    if term:
        candidates = []
        for select in page.locator('select').all():
            labels = select.locator('option').all_text_contents()
            if term in [label.strip() for label in labels]:
                candidates.append(select)
        if len(candidates) != 1:
            raise ValueError('无法唯一匹配指定学期，请教师在教务页面选择学期并手动导出。')
        candidates[0].select_option(label=term)
    page.locator('#btnQry').click()
    page.wait_for_timeout(1500)
    with page.expect_download(timeout=timeout) as captured:
        page.locator('#btnExcel').click()
    return captured.value
