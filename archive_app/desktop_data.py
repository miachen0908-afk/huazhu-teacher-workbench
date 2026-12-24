"""Import an older workspace into an independent desktop data directory."""
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

DATABASE = 'archive.sqlite3'
SKIP = {DATABASE, DATABASE + '-wal', DATABASE + '-shm', '预览缓存', '浏览器会话', '平台加密会话'}


def data_directory():
    home = Path.home()
    if sys.platform == 'darwin':
        root = home / 'Library' / 'Application Support'
    else:
        root = Path(os.environ.get('LOCALAPPDATA') or home / 'AppData' / 'Local')
    return root / 'HuazhuTeacherWorkbench'


def import_workspace(source, destination):
    original_path = source.absolute()
    source, destination = source.resolve(), destination.resolve()
    if not (source / DATABASE).is_file():
        raise ValueError('请选择包含 archive.sqlite3 的旧版运行数据文件夹。')
    if source.is_relative_to(destination) or destination.is_relative_to(source) or destination.exists():
        raise ValueError('目标目录已存在或与旧目录重叠。请保留原目录并使用空的新工作区。')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.huazhu-import-', dir=destination.parent) as temporary:
        stage = Path(temporary) / 'workspace'
        stage.mkdir()
        for item in source.iterdir():
            if item.name in SKIP or item.is_symlink():
                continue
            if item.is_dir():
                shutil.copytree(item, stage / item.name, ignore=skip_links)
            else:
                shutil.copy2(item, stage / item.name)
        from contextlib import closing
        with closing(sqlite3.connect((source / DATABASE).as_uri() + '?mode=ro', uri=True)) as original:
            with closing(sqlite3.connect(stage / DATABASE)) as copied:
                original.backup(copied)
                with copied:
                    for previous in dict.fromkeys((source, original_path)):
                        relocate_paths(copied, previous, destination)
                    if copied.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                        raise ValueError('旧版数据校验未通过，已保留原目录。')
        if destination.exists():
            raise FileExistsError('目标目录已存在，未覆盖已有数据。')
        stage.rename(destination)


def skip_links(directory, names):
    return [name for name in names if (Path(directory) / name).is_symlink()]


def relocate_paths(db, source, destination):
    # Only paths to data copied into the new workspace are moved.
    path_columns = {'directory', 'path', 'root', 'current_path', 'original_path', 'docx_path'}
    tables = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    for table in tables:
        quoted_table = '"' + table.replace('"', '""') + '"'
        for column in db.execute(f'PRAGMA table_info({quoted_table})').fetchall():
            name = column[1]
            if name not in path_columns:
                continue
            prefix = str(source) + os.sep
            db.execute(f"""UPDATE {quoted_table} SET "{name}"=? || substr("{name}", ?)
                WHERE "{name}"=? OR substr("{name}", 1, ?)=?""",
                (str(destination), len(str(source)) + 1, str(source), len(prefix), prefix))
