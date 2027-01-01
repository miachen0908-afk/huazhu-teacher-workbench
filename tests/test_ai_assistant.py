import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from archive_app import ai_assistant as ai
from archive_app.server import application_action
from archive_app.workspace import Workspace


class AIIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ws = Workspace(Path(self.temp.name))
        with self.ws.connect() as db:
            db.executescript("""INSERT INTO terms VALUES(1,'测试学期');
                INSERT INTO courses VALUES(1,'TEST','影视灯光设计');
                INSERT INTO offerings(id,term_id,course_id) VALUES(1,1,1);
                INSERT INTO sections(id,offering_id,code,name) VALUES(1,1,'001','测试班');
                INSERT INTO students(id,number,name) VALUES(1,'202434020101','测试同学');
                INSERT INTO enrollments(id,student_id,section_id) VALUES(1,1,1);""")
        self.settings = dict(enabled=True, provider='deepseek', protocol='openai',
                             base_url='https://api.deepseek.com', model='teacher-model',
                             output_tokens=4096, api_key='test-only-secret-not-real')

    def enabled(self):
        return ai.save(self.ws, self.settings)

    def test_default_off_save_and_restart_never_reveal_key(self):
        self.assertFalse(ai.info(self.ws)['enabled'])
        with patch.object(ai, 'call') as call:
            info = self.enabled()
            call.assert_not_called()
        self.assertTrue(info['has_key'])
        self.assertNotIn('api_key', info)
        encrypted = (ai.location(self.ws) / 'settings.bin').read_bytes()
        self.assertNotIn(self.settings['api_key'].encode(), encrypted)
        self.assertEqual(ai.info(Workspace(self.ws.directory))['model'], 'teacher-model')
        self.assertEqual(ai.read(self.ws)['api_key'], self.settings['api_key'])
        if os.name != 'nt':
            self.assertEqual((ai.location(self.ws) / 'settings.bin').stat().st_mode & 0o777, 0o600)

    def test_blank_key_retained_only_for_same_destination(self):
        self.enabled()
        ai.save(self.ws, {**self.settings, 'model': 'new-model', 'api_key': ''})
        self.assertEqual(ai.read(self.ws)['api_key'], self.settings['api_key'])
        with self.assertRaises(ValueError):
            ai.save(self.ws, {**self.settings, 'base_url': 'https://elsewhere.example/v1', 'api_key': ''})
        self.assertEqual(ai.read(self.ws)['base_url'], self.settings['base_url'])
        ai.clear(self.ws)
        self.assertFalse(ai.info(self.ws)['has_key'])

    def test_disabled_and_unsafe_endpoints_never_call(self):
        with self.assertRaises(ValueError):
            ai.preview(self.ws, {'purpose': 'test'})
        for url in ('http://api.example/v1', 'https://key@api.example/v1', 'https://api.example/?key=secret',
                    'https://api.example/v1#key', 'https://api.example/v1/chat/completions', 'https://api.example/\n'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                ai.valid_url(url)

    def test_preview_is_redacted_and_cancel_does_not_call_or_write_business(self):
        self.enabled()
        before = self.ws.database.read_bytes()
        with patch.object(ai, 'call') as call:
            preview = ai.preview(self.ws, {'purpose': 'comment', 'text': '测试同学 202434020101 画面层次清楚',
                                           'context': {'score': 92, 'name': '不应发送', 'path': '/private/secret'}})
            call.assert_not_called()
        self.assertNotIn('测试同学', preview['prompt'])
        self.assertNotIn('202434020101', preview['prompt'])
        self.assertNotIn('/private/secret', preview['prompt'])
        self.assertEqual(before, self.ws.database.read_bytes())
        self.assertEqual(ai.PENDING[preview['token']]['prompt'], preview['prompt'])

    def test_confirmed_request_is_once_only_and_draft_does_not_save(self):
        self.enabled()
        preview = application_action(self.ws, 'ai-preview', {'purpose': 'comment', 'text': '灯光层次清楚'})
        with patch.object(ai, 'call', return_value=({'comment': '灯光层次清楚。'}, {'total_tokens': 12})) as call:
            with self.assertRaises(ValueError):
                ai.generate(self.ws, {'token': preview['token']})
            result = ai.generate(self.ws, {'token': preview['token'], 'confirmed': True})
            with self.assertRaises(ValueError):
                ai.generate(self.ws, {'token': preview['token'], 'confirmed': True})
            self.assertEqual(call.call_count, 1)
        self.assertEqual(result['result']['comment'], '灯光层次清楚。')
        with self.ws.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM scores').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM quality_report_text').fetchone()[0], 0)

    def test_busy_expired_and_changed_settings_reject_before_network(self):
        self.enabled()
        preview = ai.preview(self.ws, {'purpose': 'test'})
        ai.BUSY.add(str(self.ws.directory))
        try:
            with self.assertRaises(ValueError):
                ai.save(self.ws, self.settings)
            with self.assertRaises(ValueError):
                ai.generate(self.ws, {'token': preview['token'], 'confirmed': True})
        finally:
            ai.BUSY.discard(str(self.ws.directory))
        ai.PENDING[preview['token']]['created'] = time.monotonic() - 901
        with self.assertRaises(ValueError):
            ai.generate(self.ws, {'token': preview['token'], 'confirmed': True})
        preview = ai.preview(self.ws, {'purpose': 'test'})
        ai.save(self.ws, {**self.settings, 'model': 'changed'})
        with self.assertRaises(ValueError):
            ai.generate(self.ws, {'token': preview['token'], 'confirmed': True})

    def test_assignment_comments_use_only_task_material_and_require_five_bands(self):
        self.enabled()
        preview = ai.preview(self.ws, {'purpose': 'assignment-comments', 'context': {
            'task': '布光练习', 'requirements': '测试同学提交昼夜图', 'keywords': '光比',
            'student': '不发送的字段'}})
        for item in ('布光练习', '提交昼夜图', '光比', '90分及以上', '0分至不足60分'):
            self.assertIn(item, preview['prompt'])
        for item in ('测试同学', '不发送的字段'):
            self.assertNotIn(item, preview['prompt'])
        comments = {name: name + '点评' for _, name in ai.LEVELS}
        with patch.object(ai, 'call', return_value=(comments, {})) as call:
            result = ai.generate(self.ws, {'token': preview['token'], 'confirmed': True})
            call.assert_called_once()
        self.assertEqual(result['result'], comments)
        with self.assertRaises(ValueError):
            ai.clean_result('assignment-comments', {**comments, '良好': ' '})

    def test_quality_preview_uses_aggregates_without_roster(self):
        self.enabled()
        result = ai.preview(self.ws, {'purpose': 'quality', 'section': 1})
        self.assertIn('影视灯光设计', result['prompt'])
        self.assertIn('"count": 0', result['prompt'])
        for private in ('测试同学', '202434020101', '测试班'):
            self.assertNotIn(private, result['prompt'])

    def test_rubric_never_adopts_model_dimension_weights(self):
        result = ai.clean_result('rubric', {'title': '短片', 'kind': '期末作品', 'requirements': '布光',
            'rubric': {'max': 100, 'levels': [{'name': '合格', 'min': 0, 'words': ['基本完成']}],
                       'dimensions': [{'name': '技术', 'max': 75, 'scope': '小组', 'words': [['曝光稳定']],
                                       'items': [{'name': '曝光', 'words': ['曝光稳定']}]}]}})
        self.assertIsNone(result['rubric']['dimensions'][0]['max'])
        self.assertEqual(result['rubric']['dimensions'][0]['items'][0]['words'], ['曝光稳定'])
        self.assertEqual(result['mode'], '综合评分')
        with self.assertRaises(ValueError):
            ai.clean_result('rubric', {'rubric': {'levels': [{'name': 'X', 'min': float('nan'), 'words': []}]}})

    def test_transport_shapes_and_no_key_in_url_or_payload(self):
        for protocol, suffix, header in [('openai', '/chat/completions', 'Authorization'),
                                         ('anthropic', '/messages', 'x-api-key'),
                                         ('gemini', '/models/teacher-model:generateContent', 'x-goog-api-key')]:
            with self.subTest(protocol=protocol):
                url, headers, body = ai.request_parts({**self.settings, 'protocol': protocol}, '材料', 'comment')
                self.assertTrue(url.endswith(suffix))
                self.assertIn(header, headers)
                self.assertNotIn(self.settings['api_key'], url + json.dumps(body))
        _, _, body = ai.request_parts({**self.settings, 'provider': 'openai'}, '测试', 'test')
        self.assertEqual(body['max_completion_tokens'], 1024)
        self.assertIsNone(ai.NoRedirect().redirect_request(None, None, 302, '', {}, 'https://evil.example'))

    def test_parse_provider_outputs_ignores_reasoning_and_limits_metadata(self):
        outputs = [('openai', {'choices': [{'message': {'content': '{"comment":"正文"}', 'reasoning_content': 'hidden'}}],
                              'usage': {'total_tokens': 5, 'secret': 'not for UI'}}),
                   ('anthropic', {'content': [{'type': 'thinking', 'thinking': 'hidden'}, {'type': 'text', 'text': '{"comment":"正文"}'}]}),
                   ('gemini', {'candidates': [{'content': {'parts': [{'thought': True, 'text': 'hidden'}, {'text': '{"comment":"正文"}'}]}}]})]
        for protocol, output in outputs:
            with self.subTest(protocol=protocol), patch.object(ai, 'build_opener') as opener:
                opener.return_value.open.return_value = io.BytesIO(json.dumps(output).encode())
                result, usage = ai.call({**self.settings, 'protocol': protocol}, '材料', 'comment')
                self.assertEqual(result, {'comment': '正文'})
                self.assertNotIn('secret', usage)

    def test_errors_sanitized_no_retry_and_token_consumed_on_failure(self):
        self.enabled()
        preview = ai.preview(self.ws, {'purpose': 'test'})
        with patch.object(ai, 'build_opener') as opener:
            opener.return_value.open.side_effect = HTTPError('https://api.example/secret', 401, self.settings['api_key'], {}, None)
            with self.assertRaises(ValueError) as error:
                ai.generate(self.ws, {'token': preview['token'], 'confirmed': True})
            self.assertNotIn(self.settings['api_key'], str(error.exception))
            self.assertEqual(opener.return_value.open.call_count, 1)
        self.assertNotIn(str(self.ws.directory), ai.BUSY)
        with self.assertRaises(ValueError):
            ai.generate(self.ws, {'token': preview['token'], 'confirmed': True})
        with patch.object(ai, 'build_opener') as opener:
            opener.return_value.open.side_effect = URLError('url includes secret')
            with self.assertRaisesRegex(ValueError, '未自动重试'):
                ai.call(self.settings, '材料', 'comment')

    def test_invalid_and_truncated_output_cannot_be_applied(self):
        for output in ({'choices': [{'finish_reason': 'length', 'message': {'content': '{}'}}]},
                       {'choices': [{'message': {'content': '<think>hidden</think>{"comment":"x"}'}}]},
                       {'choices': [{'message': {'content': '{bad'}}]}, {}):
            with patch.object(ai, 'build_opener') as opener:
                opener.return_value.open.return_value = io.BytesIO(json.dumps(output).encode())
                with self.assertRaises(ValueError):
                    ai.call(self.settings, '材料', 'comment')


if __name__ == '__main__':
    unittest.main()
