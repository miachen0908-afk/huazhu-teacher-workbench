import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from archive_app.workspace import Workspace


class ArchiveLocationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.parent = Path(temp.name).resolve()
        self.workspace = Workspace(self.parent / '数据')
        self.first = self.create_project('A-001')
        self.material = Path(self.first['directory']) / '03 正式归档材料' / '01 试卷封面' / '留档.txt'
        self.material.write_text('已有归档', encoding='utf-8')
        self.target = self.parent / '新的归档位置'
        self.target.mkdir()

    def create_project(self, code):
        self.workspace.schedule_import('fixture.csv', [{
            'term': '示例学期', 'course': '影视灯光设计', 'course_code': 'TEST', 'code': code,
            'name': '测试班', 'expected': 10, 'admin': [], 'department': '', 'teacher': '', 'credits': '',
            'hours': '', 'assessment': '',
        }])
        return next(s for s in self.workspace.overview()['offerings'][0]['sections'] if s['code'] == code)

    def test_new_location_persists_and_only_new_projects_use_it(self):
        result = self.workspace.set_archive_location(str(self.target), False)
        self.assertEqual(result['copied'], 0)
        restored = Workspace(self.workspace.directory)
        self.assertEqual(restored.current_archive_location(), self.target)
        restarted = restored.overview()['offerings'][0]['sections'][0]
        self.assertEqual(restarted['directory'], self.first['directory'])
        new = self.create_project('A-002')
        self.assertTrue(Path(new['directory']).is_relative_to(self.target))
        self.assertEqual(self.material.read_text(encoding='utf-8'), '已有归档')

    def test_copy_moves_project_reference_but_keeps_original_files(self):
        self.assertEqual(self.workspace.set_archive_location(str(self.target), True)['copied'], 1)
        copied = self.target / self.material.relative_to(self.workspace.default_archive)
        self.assertEqual(copied.read_text(encoding='utf-8'), self.material.read_text(encoding='utf-8'))
        section = self.workspace.overview()['offerings'][0]['sections'][0]
        self.assertTrue(Path(section['directory']).is_relative_to(self.target))
        self.assertEqual(section['materials'][0]['files'], ['01.试卷封面.doc', '留档.txt'])
        from archive_app.material_documents import current_file
        self.assertTrue(current_file(self.workspace, section['project_id'], '01').is_relative_to(self.target))
        self.assertEqual(self.workspace.set_archive_location(str(self.target), True)['copied'], 0)

    def test_collision_and_nested_target_keep_original_mapping(self):
        folder = Path(self.first['directory'])
        colliding = self.target / folder.relative_to(self.workspace.default_archive)
        colliding.mkdir(parents=True)
        file = colliding / '原有文件.txt'
        file.write_text('保留我', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '同名项目'):
            self.workspace.set_archive_location(str(self.target), True)
        with self.assertRaisesRegex(ValueError, '教学班文件夹之外'):
            self.workspace.set_archive_location(str(folder), False)
        self.assertEqual(file.read_text(encoding='utf-8'), '保留我')
        self.assertEqual(self.workspace.current_archive_location(), self.workspace.default_archive)
