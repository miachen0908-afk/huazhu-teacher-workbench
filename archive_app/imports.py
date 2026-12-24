import csv
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from xml.sax.saxutils import escape

from openpyxl import load_workbook


def clean(value):
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return unicodedata.normalize('NFKC', str(value)).strip()


IDENTITY_FIELDS = {'性别': 'gender', '学生性别': 'gender', '性別': 'gender', '院系': 'faculty',
                   '院(系)/部': 'faculty', '院系/部门': 'faculty', '学院': 'faculty',
                   '专业': 'major', '修读性质': 'study_type'}


def identity_values(columns):
    for column in columns:
        label = re.sub(r'\s+', '', clean(column['label'])).rstrip(':：')
        field = IDENTITY_FIELDS.get(label)
        value = clean(column['value'])
        if field == 'gender':
            value = {'男性': '男', '女性': '女'}.get(value, value)
            if value not in ('男', '女'):
                continue
        if field and value:
            yield field, value


def libreoffice():
    commands = (shutil.which('soffice'), '/Applications/LibreOffice.app/Contents/MacOS/soffice',
                str(Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/soffice'))
    return next((command for command in commands if command and Path(command).is_file()), None)


def font_environment(profile):
    environment = os.environ.copy()
    if not Path('/System/Library/Fonts/PingFang.ttc').is_file():
        return environment
    profile.mkdir(parents=True, exist_ok=True)
    folders = ['/System/Library/Fonts', '/System/Library/Fonts/Supplemental',
               '/Library/Fonts', str(Path.home() / 'Library/Fonts'),
               '/Applications/wpsoffice.app/Contents/Resources/office6/fonts']
    aliases = {'宋体': ['Songti SC'], 'SimSun': ['Songti SC'], '黑体': ['PingFang SC', 'STHeiti'],
               'SimHei': ['PingFang SC'], '楷体': ['HYKaiTiJ', 'Songti SC'],
               'sans-serif': ['PingFang SC', 'Arial'], 'serif': ['Songti SC', 'Times New Roman']}
    directories = ''.join(f'<dir>{escape(folder)}</dir>' for folder in folders if Path(folder).is_dir())
    substitutions = ''.join(f'<alias><family>{name}</family><prefer>' +
                            ''.join(f'<family>{family}</family>' for family in preferred) + '</prefer></alias>'
                            for name, preferred in aliases.items())
    config = profile / 'fonts.conf'
    content = (f'<?xml version="1.0"?><fontconfig>{directories}'
               f'<cachedir>{escape(str(profile / "cache"))}</cachedir>{substitutions}</fontconfig>')
    if not config.exists() or config.read_text() != content:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=profile, delete=False) as temp:
            temp.write(content)
        Path(temp.name).replace(config)
    environment['FONTCONFIG_FILE'] = str(config)
    return environment


def convert(source, directory, extension):
    command = libreoffice()
    if not command:
        raise ValueError('此文件需要本地 LibreOffice 转换。')
    profile = (directory / 'profile').as_uri()
    try:
        subprocess.run([command, f'-env:UserInstallation={profile}', '--headless', '--convert-to',
                        extension, '--outdir', str(directory), str(source)],
                       capture_output=True, check=True, timeout=75,
                       env=font_environment(directory.parent / '文档字体') if extension == 'pdf' else None)
    except (subprocess.SubprocessError, OSError) as error:
        raise ValueError(f'无法转换 {source.name}') from error
    result = directory / f'{source.stem}.{extension}'
    if not result.is_file():
        raise ValueError(f'无法转换 {source.name}')
    return result


def decode(payload):
    for encoding in ('utf-8-sig', 'gb18030', 'utf-16'):
        try:
            if encoding == 'gb18030' and payload.startswith((b'\xff\xfe', b'\xfe\xff')):
                continue
            return payload.decode(encoding)
        except UnicodeError:
            continue
    raise ValueError('无法识别表格编码。')


class HTMLTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        if tag in ('td', 'th') and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append(''.join(self.cell))
            self.cell = None
        if tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def sheets(path):
    with path.open('rb') as stream:
        head = stream.read(4096)
    if head.startswith(b'PK\x03\x04'):
        with path.open('rb') as stream:
            workbook = load_workbook(stream, read_only=True, data_only=True)
            try:
                for sheet in workbook:
                    yield sheet.title, [list(map(clean, row)) for row in sheet.values]
            finally:
                workbook.close()
    elif head.startswith(bytes.fromhex('d0cf11e0a1b11ae1')):
        with tempfile.TemporaryDirectory(prefix='archive-table-') as temp:
            directory = Path(temp)
            draft = directory / 'source.xls'
            shutil.copyfile(path, draft)
            yield from sheets(convert(draft, directory, 'xlsx'))
    elif re.search(br'<(?:html|table|tr)\b', head, re.I):
        parser = HTMLTable()
        parser.feed(decode(path.read_bytes()))
        yield path.stem, [list(map(clean, row)) for row in parser.rows]
    elif path.suffix.lower() in ('.csv', '.tsv', '.txt'):
        data = decode(path.read_bytes())
        yield path.stem, [list(map(clean, row)) for row in csv.reader(data.splitlines(),
                                                                   delimiter='\t' if '\t' in data.partition('\n')[0] else ',')]
    else:
        raise ValueError('无法识别表格。请选择 XLS、XLSX、CSV 或 TSV。')


def records(rows, aliases, required):
    for row in rows:
        columns = {key: next((i for i, value in enumerate(row) if value in names), None)
                   for key, names in aliases.items()}
        if all(columns[key] is not None for key in required):
            break
    else:
        return
    index = rows.index(row)
    for row_values in rows[index + 1:]:
        def get(position):
            return row_values[position] if position is not None and position < len(row_values) else ''
        result = {key: get(position) for key, position in columns.items()}
        extra = [{'label': label, 'value': get(position)} for position, label in enumerate(row) if label]
        yield result, extra


def schedule(path, term=''):
    aliases = {'term': ('学年学期', '学期'), 'course': ('课程', '课程名称', '课程名'),
               'course_code': ('课程编码', '课程代码', '课程号'), 'code': ('上课班号', '教学班号', '教学班编码', '班级号'),
               'name': ('上课班级名称', '教学班名称', '上课班级', '班级'), 'admin': ('合班信息', '行政班级', '行政班'),
               'expected': ('人数/班数', '人数', '学生人数', '选课人数'), 'department': ('承担单位', '开课单位', '开课学院'),
               'teacher': ('任课教师', '教师'), 'credits': ('学分',), 'hours': ('总学时', '学时'), 'assessment': ('考核方式',)}
    result = {}
    for _, rows in sheets(path):
        for row, _ in records(rows, aliases, ('course', 'code')):
            if not row['course'] or not row['code']:
                continue
            course = re.match(r'^\[([^]]+)\]\s*(.+)$', row['course'])
            if course:
                row['course_code'], row['course'] = course.groups()
            row['course_code'] = row['course_code'] or row['course']
            row['term'] = row['term'] or clean(term)
            if not row['term']:
                raise ValueError('表格缺少学年学期，请补填后再解析。')
            row['teacher'] = re.sub(r'^\[[^]]+\]\s*', '', row['teacher'])
            row['admin'] = [part.strip() for part in re.split(r'[;、,\n]', row['admin'] or row['name']) if part.strip()]
            row['name'] = row['name'] or '、'.join(row['admin']) or row['code']
            count = re.match(r'^\d+', row['expected'])
            row['expected'] = int(count[0]) if count else None
            key = (row['term'], row['course_code'], row['code'])
            if key in result:
                existing = result[key]
                existing['admin'] = list(dict.fromkeys(existing['admin'] + row['admin']))
                existing['expected'] = max((v for v in (existing['expected'], row['expected']) if v is not None), default=None)
                continue
            result[key] = row
    if not result:
        raise ValueError('找不到有课程和教学班号的课表行。')
    return list(result.values())


ROSTER_ALIASES = {'number': ('学号', '学号/工号', '学号(工号)', '学生学号'), 'name': ('姓名', '学生姓名'),
                  'admin_class': ('班级', '行政班级', '行政班', '专业班级')}


def roster(path, strict=False):
    result = []
    for sheet, rows in sheets(path):
        for row, extra in records(rows, ROSTER_ALIASES, ('number', 'name')):
            if (row['number'] and row['name']) or (strict and (row['number'] or row['name'])):
                result.append({**row, 'sheet': sheet, 'columns': extra})
    if not result:
        raise ValueError('找不到带学号和姓名的记录。')
    return result


def group_rows(path):
    output = []
    aliases = {**ROSTER_ALIASES, 'group': ('小组', '组别', '组号', '小组名称')}
    for _, rows in sheets(path):
        for row, _ in records(rows, aliases, ('group',)):
            if row['group'] and (row['number'] or row['name']):
                output.append((row['group'], row['number'] or row['name']))
    if not output:
        raise ValueError('找不到带组别及学号或姓名的记录。')
    return output
