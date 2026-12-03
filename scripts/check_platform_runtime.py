"""Offline browser acceptance check. Uses a temporary fixture, never live platform data."""
import hashlib
import json
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from archive_app.automation.browser_manager import BrowserManager
from archive_app.automation.adapters.chaoxing import course_workspace, open_assignments, assignment_entries, export_assignment, export_students, export_attendance, download_after
from archive_app.automation.adapters import PlatformExportFailed
from archive_app.automation.adapters.academic import export_schedule, export_teaching_tasks


class Fixture(BaseHTTPRequestHandler):
    posts = 0

    def log_message(self, *args):
        pass

    def do_GET(self):
        parsed_path = self.path.split('?', 1)[0]
        pages = {
            '/space-fixture': '<iframe id="frame_content" name="frame_content" src="/courses"></iframe>',
            '/courses': '<a href="javascript:void(0)" onclick="setTimeout(()=>window.open(\'/workspace\'),1700)">Test course</a>',
            '/workspace': """<script>
                function tab(id,path){
                  for(const f of document.querySelectorAll('iframe')) f.style.display=f.id===id?'block':'none';
                  const f=document.getElementById(id);if(f.getAttribute('src')==='about:blank')f.src=path;
                }</script>
                <a onclick="tab('frame_content-zy','/mooc2-ans/work/list')">作业</a>
                <a onclick="tab('frame_content-gl','/roster')">管理</a>
                <a onclick="tab('frame_content-hd','/activity')">班级活动</a>
                <iframe id="frame_content-zy" name="frame_content-zy" src="/mooc2-ans/work/list"></iframe>
                <iframe id="frame_content-gl" style="display:none" src="about:blank"></iframe>
                <iframe id="frame_content-hd" style="display:none" src="about:blank"></iframe>""",
            '/mooc2-ans/work/list': '<ul><li>Task One<br>TEST-01<br><a href="/mooc2-ans/work/mark?work=one">批阅</a></li><li>Task Two<br>TEST-01<br><a href="/mooc2-ans/work/mark?work=two">批阅</a></li></ul>',
            '/mooc2-ans/work/mark': '<a href="/mooc2-ans/work/list">返回</a><a onclick="window.open(\'/download\',\'_blank\')">导出成绩</a>',
            '/wjstgdfw/jxap.jxapb.html': '<select><option value="term">Test term</option></select><button id="btnQry">检索</button><button id="btnExcel" onclick="window.location.href=\'/download\'">导出Excel</button>',
            '/wjstgdfw/jxrw.cdkc.html': '<select id="sel_xnxq"><option>Test term</option></select><select id="sel_xnxqh"><option>Test term</option></select><button id="btnQry">检索</button><button id="btnOut" onclick="location.href=\'/download\'">导出Excel</button><iframe name="frmReport" src="/task-report"></iframe>',
            '/task-report': 'Test term',
            '/roster': '<a id="clazzManageIteam">班级管理</a><div id="clazzSort"><p class="clazzName" onclick="document.querySelector(\'#className span\').innerText=this.innerText">TEST-01</p></div><div id="className"><span class="nameLong_font">TEST-01</span></div><div id="changeclazzpop" hidden>TEST-01</div><a href="/download" download>导出学生名单</a>',
            '/activity': '<a href="/activity-class">TEST-01</a>',
            '/activity-class': '<a href="/attendance-stat">签到统计</a>',
            '/attendance-stat': '<a href="/download" download>导出签到详情</a>',
            '/broken-export': '<button onclick="throw new Error(\'platform fixture error\')">导出</button>'
        }
        if parsed_path in pages:
            payload = ('<html><meta charset="utf-8"><body>' + pages[parsed_path] + '</body></html>').encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
        elif self.path == '/download':
            payload = b'number,score\n0001,88\n'
            self.send_response(200)
            self.send_header('Content-Disposition', 'attachment; filename="sample.csv"')
            self.send_header('Content-Type', 'text/csv')
        else:
            payload = b"""<html><body><form><input name="username" value="private-user">
                <input type="password" value="private-password"><input name="captcha">
                <button type="submit">Formal submit</button></form>
                <a href="/download" download>Download fixture</a>
                <table><thead><tr><th>Number</th></tr></thead></table>
                <script>localStorage.setItem('token','private-token');</script></body></html>"""
            self.send_response(200)
            self.send_header('Set-Cookie', 'session=private-cookie; Path=/')
            self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        Fixture.posts += 1
        self.send_response(204)
        self.end_headers()


def main():
    with tempfile.TemporaryDirectory(prefix='platform-runtime-check-') as directory:
        downloads = []
        server = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        manager = BrowserManager(Path(directory), lambda *args: downloads.append(args))
        try:
            manager.start()
            manager.browser = manager.driver.chromium.launch(headless=True)
            url = f'http://127.0.0.1:{server.server_port}/'
            snapshot = manager.connect('academic', url + '?ticket=temporary-secret')
            assert snapshot['loginRequired']
            assert snapshot['verificationPresent']
            assert 'temporary-secret' not in json.dumps(snapshot)
            assert 'private-' not in json.dumps(snapshot)
            manager.inspect('academic')
            page = manager.contexts['academic'].pages[0]
            for expected_downloads in (1, 2):
                with page.expect_download():
                    page.get_by_role('link', name='Download fixture').click()
                for _ in range(40):
                    manager.pump()
                    if len(downloads) >= expected_downloads:
                        break
            assert len(downloads) == 2
            assert downloads[0][1] != downloads[1][1]
            for platform, relative, name, checksum in downloads:
                payload = (Path(directory) / relative).read_bytes()
                assert checksum == hashlib.sha256(payload).hexdigest()
            manager.disconnect('academic')
            encrypted = (Path(directory) / '平台加密会话' / 'academic.bin').read_bytes()
            assert b'private-cookie' not in encrypted and b'private-token' not in encrypted
            manager.connect('academic', url)
            assert manager.contexts['academic'].cookies()[0]['value'] == 'private-cookie'
            fixture_page = manager.contexts['academic'].new_page()
            fixture_page.goto(url + 'space-fixture')
            workspace = course_workspace(manager.contexts['academic'], fixture_page, 'Test course')
            frame = open_assignments(workspace)
            entries = assignment_entries(frame, ['TEST-01'])
            assert len(entries) == 2
            for entry in entries:
                export_assignment(workspace, entry)
            export_students(workspace,'TEST-01')
            export_assignment(workspace,entries[0])  # Reactivate the hidden assignment iframe.
            # Course-level statistics generation/resume is covered separately by test_statistics_export.
            academic = manager.contexts['academic'].new_page()
            export_schedule(academic, url, 'Test term')
            _,term=export_teaching_tasks(academic,url,'Test term')
            assert term=='Test term'
            broken=manager.contexts['academic'].new_page()
            broken.goto(url+'broken-export')
            try:
                download_after(broken,lambda:broken.get_by_role('button',name='导出').click(),1000)
            except PlatformExportFailed:
                pass
            else:
                raise AssertionError('Platform script errors must not be marked as downloaded')
            assert Fixture.posts == 0
            print('PASS browser launch, encrypted session reuse, asynchronous popup, assignment/roster exports, hidden iframe activation, schedule/task exports, platform error handling, zero form submissions')
        finally:
            manager.close()
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    main()
