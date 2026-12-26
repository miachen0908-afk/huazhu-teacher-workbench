"""Offline UI acceptance: fake cloud responses, isolated database, no paid requests."""
import json
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archive_app import ai_assistant as ai, app_settings
from archive_app.rubrics import generic_rubric
from archive_app.server import Handler
from archive_app.workspace import Workspace
from playwright.sync_api import sync_playwright, expect


class QuietHandler(Handler):
    def log_message(self, *args):
        pass


def main():
    calls = []
    def fake_call(settings, prompt, purpose):
        calls.append(purpose)
        if purpose == 'quality':
            return dict(assessment='命题分析草稿', exam='暂无期末成绩，待录入后分析。',
                        teaching='教学分析草稿', improvements='建议进一步核对评分依据。'), {'total_tokens': 55}
        if purpose == 'rubric':
            return dict(title='AI 测试任务', kind='平时作业', requirements='完成布光实验',
                rubric=dict(max=100, levels=[dict(name='优秀', min=90, words=['层次清楚']), dict(name='待改进', min=0, words=['需完善'])],
                    dimensions=[dict(name='布光技术', max=100, scope='个人', words=[['层次清楚'], ['需完善']],
                                     items=[dict(name='光线层次', words=['层次清楚', '层次不足'])])])), {}
        return {'comment': '连接成功' if purpose == 'test' else '光线层次清楚，建议继续完善创作说明。'}, {'total_tokens': 35}
    with tempfile.TemporaryDirectory(prefix='ai-runtime-') as folder:
        ws = Workspace(Path(folder))
        settings = app_settings.read(ws);settings['auto_check'] = False;app_settings.write(ws, settings)
        with ws.connect() as db:
            db.executescript("""INSERT INTO terms VALUES(1,'测试学期');
                INSERT INTO courses VALUES(1,'TEST','影视灯光设计');
                INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'001','测试班');
                INSERT INTO students(id,number,name) VALUES(1,'202434020101','测试同学');
                INSERT INTO enrollments(id,student_id,section_id) VALUES(1,1,1);""")
            for task, title, kind in [(1, '平时作业测试', '平时作业'), (2, '期末短片', '期末作品')]:
                db.execute('INSERT INTO tasks VALUES(?,1,?,?,?, ?, ?)',
                           (task, title, kind, '综合评分', json.dumps(generic_rubric()), '完成布光实验'))
        server = ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler);server.workspace = ws
        thread = threading.Thread(target=server.serve_forever, daemon=True);thread.start()
        try:
            with patch.object(ai, 'call', side_effect=fake_call), sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                errors = [];page.on('pageerror', lambda e: errors.append(str(e)))
                base = f'http://127.0.0.1:{server.server_port}/'
                page.goto(base + '#settings')
                panel = page.locator('#ai-settings');expect(panel).to_be_visible()
                panel.locator('[name="enabled"]').check();panel.locator('[name="model"]').fill('fixture-model')
                panel.locator('[name="api_key"]').fill('fake-key-for-offline-test')
                panel.get_by_role('button', name='保存 AI 设置', exact=True).click()
                expect(panel.get_by_role('button', name='测试连接（自费调用）')).to_be_enabled()
                assert ai.read(ws)['api_key'] == 'fake-key-for-offline-test'
                page.reload();expect(page.locator('#ai-settings [name="model"]')).to_have_value('fixture-model')
                assert not page.locator('#ai-settings [name="api_key"]').input_value()
                page.get_by_role('button', name='测试连接（自费调用）').click()
                expect(page.get_by_role('dialog')).to_have_attribute('aria-label', '确认 AI 调用')
                assert not calls
                page.get_by_role('dialog').get_by_role('button', name='取消', exact=True).click()
                assert not calls
                page.get_by_role('button', name='测试连接（自费调用）').click()
                page.locator('[name="consent"]').check();page.get_by_role('button', name='确认并生成草稿', exact=True).click()
                expect(page.locator('[name="ai_result"]')).to_have_value('连接成功')
                page.get_by_role('button', name='完成', exact=True).click()
                # Task draft can be reviewed and edited, never silently saves model weights.
                page.goto(base + '#courses');page.get_by_role('button', name='新建任务', exact=True).click()
                page.locator('[name="title"]').fill('尚未保存的标题')
                page.get_by_role('button', name='AI 识别 / 拟定评分标准', exact=True).click()
                page.get_by_role('button', name='返回', exact=True).click()
                expect(page.locator('[name="title"]')).to_have_value('尚未保存的标题')
                page.get_by_role('button', name='AI 识别 / 拟定评分标准', exact=True).click()
                page.locator('[name="mode"]').select_option('define')
                page.locator('[name="ai_text"]').fill('测试同学 202434020101：请拟定布光实验评分标准。')
                page.get_by_role('button', name='预览发送内容', exact=True).click()
                expect(page.locator('[name="ai_payload"]')).not_to_have_value('测试同学')
                assert '测试同学' not in page.locator('[name="ai_payload"]').input_value()
                assert '202434020101' not in page.locator('[name="ai_payload"]').input_value()
                page.locator('[name="consent"]').check();page.get_by_role('button', name='确认并生成草稿', exact=True).click()
                page.get_by_role('button', name='进入评分标准编辑', exact=True).click()
                expect(page.locator('[name="title"]')).to_have_value('AI 测试任务')
                expect(page.locator('[name="dmax0"]')).to_have_value('')
                with ws.connect() as db:assert db.execute('SELECT count(*) FROM tasks').fetchone()[0] == 2
                page.get_by_role('button', name='确认保存任务', exact=True).click()
                expect(page.get_by_role('dialog')).not_to_be_visible()
                with ws.connect() as db:assert db.execute('SELECT count(*) FROM tasks').fetchone()[0] == 3
                # Structured film standards use the same AI flow and require teacher-entered points.
                page.locator('[data-action="task-edit"][data-id="2"]').click()
                page.get_by_role('button', name='小组成片评分标准', exact=True).click()
                page.get_by_role('button', name='AI 识别 / 拟定', exact=True).click()
                page.locator('[name="ai_text"]').fill('按曝光与光线层次拟定小组成片标准。')
                page.get_by_role('button', name='预览发送内容', exact=True).click()
                page.locator('[name="consent"]').check();page.get_by_role('button', name='确认并生成草稿', exact=True).click()
                page.get_by_role('button', name='进入评分标准编辑', exact=True).click()
                expect(page.locator('[name="points-0"]')).to_have_value('')
                page.locator('[name="points-0"]').fill('100')
                page.get_by_role('button', name='保存评分标准', exact=True).click()
                expect(page.locator('[data-form="task"]')).to_be_visible()
                with ws.connect() as db:
                    saved = json.loads(db.execute('SELECT rubric FROM tasks WHERE id=2').fetchone()[0])
                    assert saved['film']['dimensions'][0]['max'] == 100
                page.get_by_role('dialog').get_by_role('button', name='取消', exact=True).click()
                # Quality drafts enter the existing editor; only its Save writes the report.
                page.goto(base + '#academic-quality');page.get_by_role('button', name='编辑分析表', exact=True).click()
                page.get_by_role('button', name='AI 撰写质量分析', exact=True).click()
                page.get_by_role('button', name='预览发送内容', exact=True).click()
                payload = page.locator('[name="ai_payload"]').input_value()
                assert '测试同学' not in payload and '202434020101' not in payload
                page.locator('[name="consent"]').check();page.get_by_role('button', name='确认并生成草稿', exact=True).click()
                page.locator('[name="ai_result_teaching"]').fill('教师修改后的分析')
                page.get_by_role('button', name='采用草稿', exact=True).click()
                expect(page.locator('[name="teaching"]')).to_have_value('教师修改后的分析')
                with ws.connect() as db:assert db.execute('SELECT count(*) FROM quality_report_text').fetchone()[0] == 0
                page.get_by_role('button', name='保存修改', exact=True).click()
                expect(page.get_by_role('dialog')).not_to_be_visible()
                with ws.connect() as db:assert db.execute("SELECT body FROM quality_report_text WHERE paragraph='teaching'").fetchone()[0] == '教师修改后的分析'
                # Assignment comment adoption keeps ordinary Save semantics.
                page.goto(base + '#review-assignments');page.locator('[data-action="ai-assignment"]').click()
                page.locator('[name="ai_text"]').fill('光线层次清楚，创作说明较简略。')
                page.get_by_role('button', name='预览发送内容', exact=True).click()
                page.locator('[name="consent"]').check();page.get_by_role('button', name='确认并生成草稿', exact=True).click()
                page.get_by_role('button', name='采用草稿', exact=True).click()
                expect(page.locator('[data-assignment-comment="1"]')).to_have_value('光线层次清楚，建议继续完善创作说明。')
                with page.expect_response(lambda r: '/api/actions/assignment-sheet' in r.url) as saved:
                    page.get_by_role('button', name='保存修改', exact=True).click()
                assert saved.value.ok
                with ws.connect() as db:assert db.execute('SELECT comment FROM assignment_summaries WHERE enrollment_id=1').fetchone()[0].startswith('光线层次清楚')
                assert not errors, errors
                browser.close()
                print('离线 UI 验收通过：设置与重载、取消、脱敏预览、自费确认、评分标准草稿、权重留空、质量分析编辑保存、平时作业评语保存。无真实云调用。')
        finally:
            server.shutdown();server.server_close();thread.join(timeout=3)


if __name__ == '__main__':
    main()
