"""Independent phase-A collector. Run locally after selecting an allowed network."""
import argparse
from pathlib import Path
from urllib.parse import urlsplit

from .adapters import PLATFORMS, describe_page
from .adapters.academic import export_schedule
from .adapters.chaoxing import course_workspace, open_assignments, assignment_entries, export_assignment
from .downloads import CollectionRun
from .session_store import SessionStore
from .browser_runtime import MODES, launch_browser, mode_for, BrowserStartError
from ..assignment_import import read_table
from ..imports import schedule, sheets
from ..workspace import Workspace


def official_rosters(ws, course, term, sections):
    with ws.connect() as db:
        offerings = db.execute('''SELECT o.id,t.name term FROM offerings o JOIN courses c ON c.id=o.course_id
            JOIN terms t ON t.id=o.term_id WHERE c.name=? AND (?='' OR t.name=?)''', (course, term, term)).fetchall()
        if len(offerings) != 1:
            raise ValueError('请用 --term 指定本地唯一学期，并确认课程已导入。')
        offering = offerings[0]
        people = ws.students(db, offering['id'])
        result = {}
        for student in people:
            code = student['section_code']
            if not sections or code in sections:
                result.setdefault(code, set()).add(student['number'])
        if not result or (sections and set(sections) - result.keys()):
            raise ValueError('所选教学班缺少正式名单，请先在工作台导入名单。')
        return offering['term'], result


def logged_in(page, platform):
    if '/cas/login.action' in page.url or urlsplit(page.url).hostname == 'passport2.chaoxing.com':
        return False
    info = describe_page(page)
    return not info['loginRequired'] and not info['verificationPresent']


def confirm_session(page, platform, store, context):
    if not logged_in(page, platform):
        print(f"请在浏览器中完成{PLATFORMS[platform]['name']}登录和验证码。", flush=True)
        input('完成后回到这里按回车。输入过程中请不要把密码填入本窗口。')
        pages = [current for current in context.pages if not current.is_closed()]
        if not pages:
            raise ValueError('浏览器已关闭，请重新运行采集脚本。')
        page = pages[-1]
        page.wait_for_timeout(1000)
        if not logged_in(page, platform):
            raise ValueError('平台仍在登录或验证页面，相关项目已转入手动清单。')
    store.save(platform, context.storage_state(indexed_db=True))
    return page


def validate_assignment(path, roster):
    candidates = [table for _, rows in sheets(path) if (table := read_table(rows)) is not None]
    if len(candidates) != 1:
        raise ValueError('成绩表结构需要人工核对。')
    table = candidates[0]
    numbers = [row[table['number']] for _, row in table['body'] if len(row) > table['number']]
    if len(numbers) != len(set(numbers)) or set(numbers) != roster:
        raise ValueError('成绩表的学号或人数与本地正式名单不一致。')
    return len(numbers)


def collect_academic(context, page, entry_url, term, run, timeout):
    try:
        before = len(run.data['downloads'])
        export_schedule(page, entry_url, term, timeout)
        if len(run.data['downloads']) <= before:
            raise ValueError('未收到完整下载文件。')
        path = run.ws.directory / run.data['downloads'][-1]['path']
        rows = schedule(path, term)
        if not rows:
            raise ValueError('课表没有可识别的教学班。')
        run.archive('schedule',term=term)
        run.item('academic', '学期课表', 'downloaded', f'原课表已下载并解析出 {len(rows)} 个教学班，等待教师确认后手动导入。')
    except Exception:
        run.item('academic', '学期课表', 'manual_required',
                 '自动导出或解析未完成。请在教学安排表选择学期，检索后点击导出 Excel，并通过工作台课表导入入口核对。')
    for item in ('正式学生名单', '成绩录入粘贴模板', '正式成绩登记册 PDF', '正式质量分析 PDF'):
        run.item('academic', item, 'manual_required', '入口及可导出状态尚待实机核实，请在教务系统有权限的对应页面下载。')


def collect_chaoxing(context, page, course, rosters, run, timeout):
    workspace = course_workspace(context, page, course)
    frame = open_assignments(workspace)
    entries = assignment_entries(frame, rosters.keys())
    if not entries:
        raise ValueError('未找到与本地班号匹配的作业，请教师核对课程映射后手动导出。')
    for entry in entries:
        item = entry['section'] + ' ' + entry['title']
        before = len(run.data['downloads'])
        try:
            export_assignment(workspace, entry, timeout)
            if len(run.data['downloads']) <= before:
                raise ValueError('未收到完整下载文件。')
            path = run.ws.directory / run.data['downloads'][-1]['path']
            count = validate_assignment(path, rosters[entry['section']])
            with run.ws.connect() as db:
                candidates=db.execute('''SELECT s.id FROM sections s JOIN offerings o ON o.id=s.offering_id
                    JOIN courses c ON c.id=o.course_id JOIN terms t ON t.id=o.term_id
                    WHERE c.name=? AND t.name=? AND s.code=?''',(course,run.data['term'],entry['section'])).fetchall()
            if len(candidates)!=1: raise ValueError('教学班无法唯一确认。')
            run.archive('assignments',section=candidates[0]['id'],term=run.data['term'])
            run.item('chaoxing', item, 'downloaded', f'已下载并核对 {count} 个学号。原成绩保留，后续由教师确认导入。')
        except Exception:
            run.item('chaoxing', item, 'manual_required', '下载或名单校验未完成。请在该作业、该班的批阅页点击导出成绩，并在工作台预览核对。')
    run.item('chaoxing', '考勤记录', 'manual_required',
             '请进入本课程“统计 → 学情统计 → 一键导出”，等待生成后到“下载中心”下载本次 ZIP 压缩包。整门课程只导出一次，解压后选择考勤表在工作台导入。')
    run.item('chaoxing', '学生作业附件', 'manual_required',
             '批阅页的更多菜单已观察到导出作业附件入口，批量打包和文件规模尚未验证，请手动选择所需附件下载。')
    return workspace


def main(argv=None):
    parser = argparse.ArgumentParser(description='华珠教师归档工作台 V1.1 本地平台采集')
    parser.add_argument('--data', type=Path, default=Path(__file__).resolve().parents[2] / '运行数据')
    parser.add_argument('--platform', choices=('all', 'academic', 'chaoxing'), default='all')
    parser.add_argument('--course', default='影视灯光设计')
    parser.add_argument('--term', default='')
    parser.add_argument('--section', action='append', default=[])
    parser.add_argument('--timeout', type=int, default=30000)
    parser.add_argument('--no-manual-wait', action='store_true', help='自动步骤结束后关闭采集窗口')
    parser.add_argument('--check', action='store_true', help='只检查本地环境，不访问平台')
    parser.add_argument('--browser',choices=tuple(MODES),default=None,help='自动化浏览器；未指定时使用各平台连接设置')
    args = parser.parse_args(argv)
    from playwright.sync_api import sync_playwright
    ws = Workspace(args.data)
    term, rosters = official_rosters(ws, args.course, args.term, args.section)
    store = SessionStore(ws.directory)
    run = None
    try:
        with sync_playwright() as driver:
            if args.check:
                platforms=list(PLATFORMS) if args.platform=='all' else [args.platform]
                for platform in platforms:
                    browser,actual=launch_browser(driver,args.browser or mode_for(ws.directory,platform),headless=True)
                    print(PLATFORMS[platform]['name']+' 本地检查通过：'+MODES[actual]+' '+browser.version)
                    browser.close()
                print('课程与学期已唯一匹配，正式名单班级数 ' + str(len(rosters)))
                return 0
            run = CollectionRun(ws, args.course, term)
            platforms = list(PLATFORMS) if args.platform == 'all' else [args.platform]
            for platform in platforms:
                context = None
                browser = None
                try:
                    with ws.connect() as db:
                        row = db.execute('SELECT entry_url FROM platform_connections WHERE platform=?', (platform,)).fetchone()
                    entry = row['entry_url'] if row and row['entry_url'] else PLATFORMS[platform]['entry_url']
                    browser,actual=launch_browser(driver,args.browser or mode_for(ws.directory,platform))
                    print('本次使用：'+MODES[actual]+' '+browser.version,flush=True)
                    context = browser.new_context(storage_state=store.load(platform), accept_downloads=True)
                    def watch(page, key=platform):
                        page.on('download', lambda download: run.download(key, download))
                    context.on('page', watch)
                    page = context.new_page()
                    # The space entry was observed in the actual authenticated teacher session.
                    target = 'https://i.mooc.chaoxing.com/space/index' if platform == 'chaoxing' else entry
                    page.goto(target, wait_until='domcontentloaded', timeout=args.timeout)
                    page = confirm_session(page, platform, store, context)
                    if platform == 'academic':
                        collect_academic(context, page, entry, term, run, args.timeout)
                    else:
                        page = collect_chaoxing(context, page, args.course, rosters, run, args.timeout)
                    if not args.no_manual_wait:
                        print('本平台自动步骤结束。可在该浏览器手动下载清单中的文件，下载会保存在本机。', flush=True)
                        input('完成或暂时跳过手动下载后，按回车继续。')
                        # Pump Playwright events for downloads initiated during the manual step.
                        for current in context.pages:
                            current.wait_for_timeout(500)
                    store.save(platform, context.storage_state(indexed_db=True))
                except KeyboardInterrupt:
                    run.item(platform, '本平台采集', 'cancelled', '教师已取消，已完成的文件和报告保留。')
                    raise
                except BrowserStartError as error:
                    run.item(platform,'浏览器启动','manual_required',str(error))
                except Exception:
                    run.item(platform, '本平台采集', 'manual_required', '平台访问、登录或页面结构未通过检查。请在允许的网络中检查页面，再重跑对应平台或使用原手动导入。')
                finally:
                    if context:
                        context.close()
                    if browser: browser.close()
        run.finish()
        manual_count = sum(item['status'] in ('manual_required', 'failed') for item in run.data['items'])
        print(f'自动步骤已结束，待手动处理 {manual_count} 项。报告及清单位于 ' + str(run.folder), flush=True)
        return 0
    except KeyboardInterrupt:
        if run:
            run.finish('cancelled')
        print('已停止，已有文件和运行记录已保留。')
        return 130


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except ValueError as error:
        print(str(error), flush=True)
        raise SystemExit(1)
    except Exception:
        print('本地采集未能启动或结束。请先运行 --check 检查依赖和浏览器，已有报告及文件会保留。', flush=True)
        raise SystemExit(1)
