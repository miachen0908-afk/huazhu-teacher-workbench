import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

from archive_app.automation.browser_runtime import launch_browser, BrowserStartError, mode_for, installed_channel
from archive_app.automation.browser_setup import prepare, prepare_desktop_browser
from archive_app.automation.browser_manager import BrowserManager
from archive_app.automation.service import SyncService
from archive_app.workspace import Workspace


def browser(version='123'):
    b=Mock();b.version=version
    b.new_context.return_value.storage_state.return_value={'cookies':[],'origins':[]}
    b.new_context.return_value.pages=[Mock()]
    return b


class BrowserRuntimeTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.ws=Workspace(Path(temp.name))

    def test_auto_prefers_chromium_and_probe_is_local(self):
        driver=Mock();b=browser();driver.chromium.launch.return_value=b
        actual,key=launch_browser(driver)
        self.assertIs(actual,b);self.assertEqual(key,'chromium')
        driver.chromium.launch.assert_called_once_with(headless=False,timeout=15000)
        b.new_context.return_value.new_page.return_value.goto.assert_called_once_with('about:blank')

    def test_auto_fallback_order_and_manual_does_not_fallback(self):
        driver=Mock();driver.chromium.launch.side_effect=[RuntimeError('missing'),RuntimeError('blocked'),browser()]
        _,key=launch_browser(driver)
        self.assertEqual(key,'msedge')
        self.assertEqual([c.kwargs.get('channel','chromium') for c in driver.chromium.launch.call_args_list],['chromium','chrome','msedge'])
        driver=Mock();driver.chromium.launch.side_effect=RuntimeError('signed-url-private')
        with self.assertRaises(BrowserStartError) as error:launch_browser(driver,'chrome')
        driver.chromium.launch.assert_called_once()
        self.assertNotIn('signed-url-private',str(error.exception))
        with self.assertRaises(BrowserStartError):launch_browser(driver,'firefox')

    def test_crash_during_blank_probe_closes_browser_and_uses_backup(self):
        driver=Mock();first=browser();second=browser()
        first.new_context.return_value.new_page.return_value.goto.side_effect=RuntimeError('crash')
        driver.chromium.launch.side_effect=[first,second]
        self.assertEqual(launch_browser(driver)[1],'chrome')
        first.close.assert_called_once()

    def test_desktop_installs_only_missing_browser(self):
        with patch('archive_app.automation.browser_runtime.inventory') as inventory, \
             patch('archive_app.automation.browser_setup.subprocess.run',return_value=Mock(returncode=0)) as install:
            inventory.return_value=[dict(mode='chrome',installed=True)]
            prepare_desktop_browser()
            prepare_desktop_browser('chrome')
            install.assert_not_called()
            inventory.return_value=[]
            prepare_desktop_browser()
            install.assert_called_once()
            inventory.return_value=[dict(mode='chromium',installed=True)]
            prepare_desktop_browser()
            install.assert_called_once()

    def test_installer_download_failure_can_use_existing_browser(self):
        with patch('archive_app.automation.browser_setup.subprocess.run',return_value=Mock(returncode=1)), \
             patch('playwright.sync_api.sync_playwright') as playwright, \
             patch('archive_app.automation.browser_setup.launch_browser',return_value=(browser(),'chrome')):
            self.assertEqual(prepare(),0)
        with patch('archive_app.automation.browser_setup.subprocess.run',return_value=Mock(returncode=0)), \
             patch('playwright.sync_api.sync_playwright'), \
             patch('archive_app.automation.browser_setup.launch_browser',side_effect=BrowserStartError('无法启动')):
            self.assertEqual(prepare(),1)

    def test_installer_repeated_and_check_only_do_not_touch_workspace(self):
        marker=self.ws.directory/'课程数据.txt';marker.write_text('preserve')
        with patch('archive_app.automation.browser_setup.subprocess.run',return_value=Mock(returncode=0)) as command, \
             patch('playwright.sync_api.sync_playwright'), \
             patch('archive_app.automation.browser_setup.launch_browser',return_value=(browser(),'chromium')):
            self.assertEqual(prepare(),0);self.assertEqual(prepare(),0)
            self.assertEqual(command.call_count,2)
            self.assertEqual(command.call_args.args[0][-3:],['playwright','install','chromium'])
            self.assertEqual(prepare(check_only=True),0);self.assertEqual(command.call_count,2)
        self.assertEqual(marker.read_text(),'preserve')

    def test_preferences_persist_keep_legacy_requests_and_reject_busy(self):
        with patch('archive_app.automation.service.inventory',return_value=[]):
            service=SyncService(self.ws)
            payload={'platform':'academic','entry_url':'https://example.test','account_label':'教师'}
            service.settings({**payload,'browser_mode':'chrome'})
            service.settings(payload)
            self.assertEqual(mode_for(self.ws.directory,'academic'),'chrome')
            self.assertEqual(mode_for(self.ws.directory,'chaoxing'),'auto')
            restored=SyncService(self.ws)
            self.assertEqual(restored.overview()['connections'][0]['browser_mode'],'chrome')
            service.thread=Mock();service.thread.is_alive.return_value=True
            service.submit({'platform':'academic','action':'connect'})
            with self.assertRaisesRegex(ValueError,'等待'):service.settings({**payload,'browser_mode':'msedge'})
            self.assertEqual(mode_for(self.ws.directory,'academic'),'chrome')

    def test_platform_windows_are_isolated_and_navigation_error_does_not_fallback(self):
        service=SyncService(self.ws)
        with self.ws.connect() as db:
            db.execute("INSERT INTO platform_browser_preferences VALUES('chaoxing','chrome')")
        manager=BrowserManager(self.ws.directory,Mock());manager.driver=Mock()
        one,two=browser('one'),browser('two')
        with patch('archive_app.automation.browser_manager.launch_browser',side_effect=[(one,'chromium'),(two,'chrome')]) as launch, \
             patch('archive_app.automation.browser_manager.describe_page',return_value={'loginRequired':False,'verificationPresent':False}):
            manager.connect('academic','https://example.test')
            manager.connect('chaoxing','https://example.test')
            self.assertEqual(manager.browser_choices['chaoxing']['version'],'two')
            manager.disconnect('academic')
            one.close.assert_called_once();two.close.assert_not_called()
            context=manager.contexts['chaoxing']
            context.pages[0].goto.side_effect=RuntimeError('network IP blocked')
            with self.assertRaises(RuntimeError):manager.connect('chaoxing','https://example.test')
            self.assertEqual(launch.call_count,2)
            self.assertIs(manager.contexts['chaoxing'],context)
            manager.disconnect('chaoxing')
        self.assertTrue((manager.store.folder/'academic.bin').exists())

    def test_reset_queued_for_only_changed_platform(self):
        with patch('archive_app.automation.service.inventory',return_value=[]):
            service=SyncService(self.ws);service.thread=Mock();service.thread.is_alive.return_value=True
            service.settings({'platform':'academic','entry_url':'https://example.test','browser_mode':'msedge'})
            self.assertEqual(service.commands.get_nowait(),('browser-reset','academic'))
            self.assertTrue(service.commands.empty())

    def test_windows_detection_checks_standard_locations(self):
        with patch('archive_app.automation.browser_runtime.sys.platform','win32'), \
             patch.dict('os.environ',{'PROGRAMFILES':'C:/Program Files'},clear=True), \
             patch('archive_app.automation.browser_runtime.Path.is_file',return_value=True):
            self.assertTrue(installed_channel('chrome'));self.assertTrue(installed_channel('msedge'))
