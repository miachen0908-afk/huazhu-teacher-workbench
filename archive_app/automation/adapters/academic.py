"""Read-only academic report entry and buttons observed in the real teacher session."""
from urllib.parse import urljoin

REPORT_PATH = '/wjstgdfw/jxap.jxapb.html'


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
