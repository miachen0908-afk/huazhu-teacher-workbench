import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from archive_app.workspace import Workspace
from archive_app import app_settings as settings

class SettingsTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.base=Path(self.temp.name);self.ws=Workspace(self.base/'data')
  d=settings.read(self.ws);d['backup_directory']=str(self.base/'backups');settings.write(self.ws,d)
 def test_backup_survives_original_directory_removal_and_database_is_valid(self):
  with self.ws.connect() as db:db.execute("INSERT INTO terms VALUES(1,'学期')")
  (self.ws.directory/'材料.docx').write_bytes(b'material')
  result=settings.backup(self.ws);backup=Path(result['last_backup']['path'])
  self.assertEqual((backup/'材料.docx').read_bytes(),b'material')
  import sqlite3
  db=sqlite3.connect(backup/'archive.sqlite3')
  self.assertEqual(db.execute('SELECT name FROM terms').fetchone()[0],'学期');db.close()
  self.assertFalse(backup.is_relative_to(self.ws.directory))
 def test_check_version_and_cached_check_and_disabled_setting(self):
  major, minor, patch_version = map(int, settings.VERSION.split('.'))
  next_tag = f'v{major}.{minor}.{patch_version + 1}'
  payload={'tag_name':next_tag,'html_url':f'https://github.com/{settings.REPOSITORY}/releases/tag/{next_tag}','body':'新功能'}
  with patch('archive_app.app_settings.urlopen',return_value=io.BytesIO(json.dumps(payload).encode())) as fetch:
   r=settings.check(self.ws,True);self.assertTrue(r['release']['newer'])
   settings.check(self.ws);self.assertEqual(fetch.call_count,1)
  settings.save(self.ws,{'auto_check':False,'auto_backup':False})
  with patch('archive_app.app_settings.urlopen') as fetch:
   settings.check(self.ws);fetch.assert_not_called()
 def test_backup_rejects_nested_destination(self):
  d=settings.read(self.ws);d['backup_directory']=str(self.ws.directory/'backups');settings.write(self.ws,d)
  with self.assertRaises(ValueError):settings.backup(self.ws)
 def test_check_failure_keeps_program_usable(self):
  with patch('archive_app.app_settings.urlopen',side_effect=OSError('offline')):
   self.assertTrue(settings.check(self.ws,True)['check_error'])
  self.assertIsNone(settings.version('v1.2.0-beta'))

 def test_certificate_error_uses_system_curl(self):
  from urllib.error import URLError
  import ssl
  from subprocess import CompletedProcess
  payload={'tag_name':'v9.0.0','html_url':f'https://github.com/{settings.REPOSITORY}/releases/tag/v9.0.0'}
  with patch('archive_app.app_settings.urlopen',side_effect=URLError(ssl.SSLCertVerificationError('certificate error'))), \
       patch('archive_app.app_settings.shutil.which',return_value='curl'), \
       patch('archive_app.app_settings.subprocess.run',return_value=CompletedProcess([],0,json.dumps(payload).encode())) as curl:
   result=settings.check(self.ws,True)
   self.assertTrue(result['release']['newer'])
   self.assertFalse(result['check_error'])
   self.assertNotIn('--insecure',curl.call_args.args[0])
