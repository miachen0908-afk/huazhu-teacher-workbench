import base64
import binascii
import hashlib
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from . import imports
from .workspace import path_input

EXTENSIONS = {'.doc', '.docx', '.pdf', '.txt', '.md'}
MAX_FILE = 16 * 1024 * 1024
MAX_TEXT = 140_000
WORD = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
NUMBER = r'\d{1,4}(?:\.\d{1,4})?'
RANGE = re.compile(rf'(?P<low>{NUMBER})\s*分?\s*[-–—―~～至到]\s*(?P<high>{NUMBER})\s*分?')
ABOVE = re.compile(rf'(?:[≥≧]|不少于|至少|不低于)\s*(?P<low>{NUMBER})\s*分?|(?P<min>{NUMBER})\s*分?\s*(?:\(含\))?\s*(?:及以上|以上|起)')
BELOW = re.compile(rf'(?:[<≤]|低于|少于|不足|不超过)\s*(?P<high>{NUMBER})\s*分?|(?P<max>{NUMBER})\s*分?\s*(?:\(含\))?\s*(?:及?以下|以内)')
GRADES = r'(?:优秀|良好|中等|合格|不合格|基本合格|及格|不及格|未达标|达标|卓越|优良|一般|待改进|需改进|有待改进|较差|优|良|中|差|[A-F][+\-]?)[档级]?|第?[一二三四五六七八九十\d]+[档级]'
ITEM = re.compile(r'^\s*(?:[（(][一二三四五六七八九十\d]+[)）]|[一二三四五六七八九十\d]+[、.)．])\s*')
HEADING = re.compile(r'^(?P<label>任务名称|作业名称|考核题目|考试题目|作业题目|题目|主题|任务要求|作业要求|内容要求|考核要求|作品要求|具体要求|作业内容|考核内容|任务内容|实验内容|实验要求|格式要求|提交(?:内容|要求|材料|方式|时间|截止时间)|评分(?:标准|细则|办法|说明|等级|档次|维度|指标)|(?:考核|期末|作业|等级)评分标准|评价(?:标准|细则|说明|要求|等级|档次|指标)|分数档次|成绩等级|等级描述|成绩(?:占比|构成)|总成绩构成|评分权重|温馨提示|注意事项|附录|参考答案|参考资料)\s*(?:[:：]\s*|$)(?P<body>.*)$')
META = re.compile(r'^(?:PAGE\b|第\s*\d+\s*页|二级学院[:：]|[\-–—_]{4,}|注意保持试卷|密封线|装订线)', re.I)
FIELDS = ('卷面总分', '考核满分', '总分', '满分', '总计')


def input_document(ws, data):
    if data.get('source'):
        with ws.connect() as db:
            source = db.execute('SELECT path FROM sources WHERE id=?', (data['source'],)).fetchone()
        if source is None:
            raise ValueError('找不到登记的考核文档。')
        path = path_input(source['path'])
        name = path.name
        if path.stat().st_size > MAX_FILE:
            raise ValueError('考核文档最大支持 16 MB。')
        payload = path.read_bytes()
    else:
        name = Path(data.get('name', '').replace('\\', '/')).name.strip()
        try:
            payload = base64.b64decode(data.get('content', ''), validate=True)
        except (ValueError, binascii.Error) as error:
            raise ValueError('文档读取失败，请重新选择。') from error
    if not payload or len(payload) > MAX_FILE:
        raise ValueError('请选择非空文档，大小不超过 16 MB。')
    if Path(name).suffix.lower() not in EXTENSIONS:
        raise ValueError('支持 Word、PDF、TXT 和 Markdown 文档。')
    return name, payload


def archive_document(ws, name, payload):
    directory = ws.directory / '考核文档' / hashlib.sha256(payload).hexdigest()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as temporary:
            temporary.write(payload)
        Path(temporary.name).replace(path)
    return path


def word_paragraph(paragraph):
    pieces = []

    def visit(parent):
        for item in parent:
            if item.tag == WORD + 'p':
                pieces.extend(('\n', word_paragraph(item), '\n'))
            elif item.tag == WORD + 't':
                pieces.append(item.text or '')
            elif item.tag in (WORD + 'br', WORD + 'cr'):
                pieces.append('\n')
            elif item.tag == WORD + 'tab':
                pieces.append('\t')
            elif item.tag.endswith('}AlternateContent'):
                if len(item):
                    visit(item[0])
            else:
                visit(item)

    visit(paragraph)
    return ''.join(pieces)


def word_body(path):
    try:
        with ZipFile(path) as document:
            info = document.getinfo('word/document.xml')
            if info.file_size > 16 * 1024 * 1024:
                raise ValueError('Word 文档内容过长，请截取本次任务及评分标准。')
            root = ET.fromstring(document.read(info))
        body = root.find(WORD + 'body')
        if body is None:
            raise ValueError('Word 文档缺少正文。')
        return body
    except (BadZipFile, ET.ParseError, KeyError) as error:
        raise ValueError('无法读取此 Word 文件，请检查文件格式。') from error


def word_text(path):
    def blocks(parent):
        for item in parent:
            if item.tag == WORD + 'p':
                yield word_paragraph(item)
            elif item.tag == WORD + 'tr':
                yield '\t'.join(' '.join(blocks(cell)).replace('\n', ' ') for cell in item.findall(WORD + 'tc'))
            else:
                yield from blocks(item)

    return '\n'.join(blocks(word_body(path)))


def word_tables(path):
    for index, table in enumerate(word_body(path).iter(WORD + 'tbl'), 1):
        yield f'表格 {index}', word_table_rows(table)


def word_table_rows(table):
    rows = []
    for row in table.findall(WORD + 'tr'):
        before = row.find(f'{WORD}trPr/{WORD}gridBefore')
        values = [''] * word_grid_count(before, 0)
        for cell in row.findall(WORD + 'tc'):
            span = cell.find(f'{WORD}tcPr/{WORD}gridSpan')
            merge = cell.find(f'{WORD}tcPr/{WORD}vMerge')
            value = '' if merge is not None and merge.get(WORD + 'val') != 'restart' else imports.clean(
                ' '.join(word_paragraph(paragraph) for paragraph in cell.findall(WORD + 'p')))
            values.extend([value, *([''] * (word_grid_count(span, 1) - 1))])
        rows.append(values)
    return rows


def word_grid_count(element, default):
    if element is None:
        return default
    value = element.get(WORD + 'val', '')
    if not value.isdecimal() or len(value) > 5 or not default <= int(value) <= 16384:
        raise ValueError('Word 表格的合并单元格无效，请检查原文档。')
    return int(value)


class WordHTMLTables(imports.HTMLTable):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self.depth += 1
            if self.depth == 1:
                self.rows = []
                self.occupied = {}
        elif self.depth == 1:
            super().handle_starttag(tag, attrs)
            if tag == 'tr':
                self.carried = self.occupied
                self.occupied = {column: remaining - 1 for column, remaining in self.carried.items()
                                 if remaining > 1}
            elif tag in ('td', 'th') and self.row is not None:
                self.fill_carried()
                attributes = dict(attrs)
                spans = ((attributes.get(name) or '1') for name in ('colspan', 'rowspan'))
                self.width, height = (int(span) if span.isascii() and span.isdecimal() and len(span) <= 4
                                      and int(span) > 0 else 1 for span in spans)
                if height > 1:
                    self.occupied.update({column: height - 1 for column in range(len(self.row), len(self.row) + self.width)})

    def handle_data(self, data):
        if self.depth == 1:
            super().handle_data(data)

    def handle_endtag(self, tag):
        if tag == 'table':
            if self.depth == 1:
                self.tables.append((f'表格 {len(self.tables) + 1}', [list(map(imports.clean, row)) for row in self.rows]))
            self.depth -= 1
        elif self.depth == 1:
            if tag == 'tr' and self.row is not None:
                self.fill_carried()
            super().handle_endtag(tag)
            if tag in ('td', 'th') and self.row is not None:
                self.row.extend([''] * (self.width - 1))

    def fill_carried(self):
        while len(self.row) in self.carried:
            self.row.append('')


def native_legacy_word_tables(path):
    tool = shutil.which('textutil')
    if not tool:
        return []
    result = subprocess.run([tool, '-convert', 'html', '-stdout', str(path)], capture_output=True, check=True, timeout=30)
    parser = WordHTMLTables()
    parser.feed(imports.decode(result.stdout))
    return parser.tables


def positioned_pdf_text(page):
    # PDF runs can store fallback-font glyphs far from their neighbors in the text stream.
    import pymupdf

    flags = pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    words = [(char['origin'][1], char['bbox'][0], char['bbox'][2], char['c'])
             for block in page.get_text('rawdict', flags=flags)['blocks']
             for line in block.get('lines', []) if line['dir'][0] > 0.9
             for span in line['spans'] for char in span['chars']]
    rows = []
    for glyph in sorted(words):
        if not rows or abs(glyph[0] - rows[-1][0][0]) > 2.4:
            rows.append([])
        rows[-1].append(glyph)
    lines = []
    for row in rows:
        parts = []
        previous_right = None
        for _, left, right, character in sorted(set(row), key=lambda glyph: (glyph[1], glyph[0])):
            if previous_right is not None:
                gap = left - previous_right
                if gap > 13:
                    parts.append('\t')
                elif gap > 2.5:
                    parts.append(' ')
            parts.append(character)
            previous_right = right
        lines.append(''.join(parts))
    return '\n'.join(lines)


def pdf_text(path):
    try:
        import pymupdf
    except ImportError:
        command = shutil.which('pdftotext')
        if not command:
            raise ValueError('读取 PDF 需要本地 PyMuPDF 或 Poppler 的 pdftotext。')
        result = subprocess.run([command, '-layout', '-enc', 'UTF-8', str(path), '-'],
                                capture_output=True, check=True, timeout=45)
        return result.stdout.decode('utf-8').replace('\f', '\n')
    try:
        with pymupdf.open(path) as document:
            if document.needs_pass:
                raise ValueError('请先解除 PDF 密码保护。')
            if document.page_count > 100:
                raise ValueError('请截取考核文档的相关页面（不超过 100 页）。')
            candidates = ('\n'.join(page.get_text() for page in document),
                          '\n'.join(positioned_pdf_text(page) for page in document))
    except (RuntimeError, pymupdf.FileDataError) as error:
        raise ValueError('PDF 无法读取，请检查文件格式。') from error

    def quality(text):
        if not text.strip() or len(text) > MAX_TEXT:
            return (-1, -1)
        draft = recognize(text)
        complete = sum(level['min'] is not None and bool(level['words']) for level in draft['rubric']['levels'])
        return (complete, bool(draft['title']) + bool(draft['requirements']))

    return max(candidates, key=quality)

def read_document(name, payload):
    suffix = Path(name).suffix.lower()
    if suffix in ('.txt', '.md'):
        return imports.decode(payload)
    with tempfile.TemporaryDirectory(prefix='archive-rubric-') as temp:
        folder = Path(temp)
        path = folder / ('document' + suffix)
        path.write_bytes(payload)
        if suffix == '.doc':
            path = imports.convert(path, folder, 'docx')
        return pdf_text(path) if suffix == '.pdf' else word_text(path)


def normalize(text):
    return text.translate(str.maketrans('０１２３４５６７８９（）．＋－　ＡＢＣＤＥＦ', '0123456789().+- ABCDEF')).replace('\u200b', '').replace('\ufeff', '')


def cells(line):
    return [part.strip() for part in re.split(r'\t+|\s{2,}|[|｜]', line.strip()) if part.strip()]


def heading(line):
    label = ITEM.sub('', line, count=1).lstrip('# ').strip()
    if '\t' in label:
        label = label.replace('\t', ':', 1)
    return HEADING.fullmatch(label)


def collect_sections(lines):
    current = ('', [])
    sections = [current]
    for line in lines:
        match = heading(line)
        if match:
            current = (match['label'], [match['body']] if match['body'] else [])
            sections.append(current)
        else:
            current[1].append(line)
    return sections


def score_range(text, permit_open=False):
    if match := RANGE.search(text):
        low, high = float(match['low']), float(match['high'])
        return (low, high, match[0]) if low <= high else None
    if permit_open and (match := ABOVE.search(text)):
        return float(match['low'] or match['min']), None, match[0]
    if permit_open and (match := BELOW.search(text)):
        return 0, float(match['high'] or match['max']), match[0]
    return None


def level_row(line):
    line = ITEM.sub('', line, count=1)
    parts = cells(line)
    if parts and re.fullmatch(r'[A-F]\s+[档级]', parts[0], re.I):
        parts[0] = parts[0].replace(' ', '')
    if len(parts) >= 2 and score_range(parts[0], True) and not score_range(parts[1], True):
        parts[0], parts[1] = parts[1], parts[0]
    if len(parts) >= 2 and (band := score_range(parts[1], True)):
        if len(parts[0]) <= 18 and re.fullmatch(r'[\w+\-ⅠⅡⅢⅣⅤ]+', parts[0]):
            return parts[0], band, ' '.join(parts[2:])
    if len(parts) >= 2 and re.fullmatch(GRADES, parts[0], re.I):
        tail = parts[2:] if parts[1] in ('—', '-', '待定', '未注明') else parts[1:]
        return parts[0], None, ' '.join(tail)
    reversed_match = re.match(rf'^\(?(?P<band>{NUMBER}\s*分?\s*[-–—―~～至到]\s*{NUMBER}\s*分?)\)?\s*[：:,、]?\s*(?P<label>{GRADES})(?=\s|[:：,，、]|$)\s*[:：,，、]?\s*(?P<body>.*)$', line, re.I)
    if reversed_match:
        return reversed_match['label'], score_range(reversed_match['band']), reversed_match['body']
    named = re.match(rf'^(?P<label>{GRADES})(?=\s|[:：,，(（、]|\d|[<≤≥]|$)\s*(?P<body>.*)$', line, re.I)
    if not named:
        custom = re.fullmatch(r'([\w+\-]{2,18})\s*\(([^)]+)\)\s*[:：]\s*(.*)', line)
        if custom and (band := score_range(custom[2], True)) and band[2] == custom[2].strip():
            return custom[1], band, custom[3]
        return None
    rest = named['body'].lstrip(' :：,，(（、')
    band = score_range(rest, True)
    if band and not rest.startswith(band[2]):
        band = None
    if band:
        rest = rest[len(band[2]):].lstrip(' )）:：,，、')
    elif not named['body'].startswith((':', '：')) and named['body']:
        return None
    return named['label'], band, rest


def comments(text):
    parts = (line.strip(' \t。;；') for line in re.split(r'[。；;\n]', text))
    return list(dict.fromkeys(line for line in parts if line and not re.match(r'^学术不端另按', line)))


def read_levels(lines):
    result = []
    for line in lines:
        if row := level_row(line):
            label, band, text = row
            result.append({'name': label, 'min': band[0] if band else None, 'upper': band[1] if band else None,
                           'sourceRange': band[2] if band else '', 'body': text})
        elif result and not META.match(line) and not re.match(r'^(?:注[:：]|说明[:：]|[-| ]+$)', line):
            previous = result[-1]
            gap = '\n' if previous['body'].endswith(('。', '；', ';')) else ''
            previous['body'] += gap + line
    by_name = {}
    duplicates = set()
    for row in result:
        previous = by_name.get(row['name'])
        if previous:
            if (previous['min'], previous['upper']) == (row['min'], row['upper']):
                previous['body'] += '\n' + row['body']
            else:
                duplicates.add(row['name'])
        else:
            by_name[row['name']] = row
    for label in duplicates:
        by_name[label].update(min=None, upper=None, sourceRange='原文含多个区间')
    grades = sorted(by_name.values(), key=lambda grade: -(grade['min'] if grade['min'] is not None else -1))
    for grade in grades:
        grade['words'] = comments(grade.pop('body'))
    return grades


def dimensions_in(score_lines, levels):
    dimensions = {}
    for line in score_lines:
        if level_row(line):
            continue
        parts = cells(line)
        label = re.search(rf'^([^:：()，。]{{2,28}}?)[（(:： ]+(?:满分\s*)?({NUMBER})\s*分?\s*[)）]?$', ITEM.sub('', line))
        entries = ([(parts[0], float(parts[1].rstrip('分')))] if len(parts) >= 2 and
                   re.fullmatch(rf'{NUMBER}\s*分?', parts[1]) else [])
        if not entries and label:
            entries = [(label[1], float(label[2]))]
        if brief := re.search(r'(?:依据|根据|从|维度包括|评分维度[:：]?|评分指标[:：]?)\s*([^。；\n]{3,105}?)(?:综合评定|综合评分|等(?:方面|维度|指标)|$)', line):
            names = re.split(r'、|，|,|以及|及', brief[1])
            if len(names) > 1 and all(2 <= len(x.strip()) <= 22 for x in names):
                entries += [(name.strip(), None) for name in names]
        for name, points in entries:
            name = ITEM.sub('', name).strip()
            if name in FIELDS or not 2 <= len(name) <= 28:
                continue
            existing = dimensions.get(name)
            if existing and points is None:
                continue
            dimensions[name] = {'name': name, 'max': points, 'scope': '小组' if '小组' in name or '团队' in name else '个人',
                                'words': [[] for _ in levels]}
    return list(dimensions.values())


def recognize(text, filename='', kind=''):
    if kind not in ('', '平时作业', '期末作品'):
        raise ValueError('请选择有效的考核任务类别。')
    if len(text) > MAX_TEXT:
        raise ValueError('文档文字过长，请只保留本次任务及评分标准。')
    source_lines = normalize(text).splitlines()
    lines = [line.strip() for line in source_lines if line.strip() and not META.match(line.strip())]
    if not lines:
        raise ValueError('未提取到文字。图片式 PDF 可先做 OCR，再粘贴文字识别。')
    sections = collect_sections(lines)
    title = ''
    requirements = []
    scoring = []
    for label, body in sections:
        if label in ('任务名称', '作业名称', '考核题目', '考试题目', '作业题目', '题目', '主题') and body:
            if not title:
                title = body[0].strip('。；;') if len(body[0]) <= 100 else ''
            if remainder := body[1:] if title else body:
                requirements.append(label + '\n' + '\n'.join(remainder))
        elif label.startswith(('评分', '评价', '期末评分', '作业评分', '考核评分', '等级', '分数档次', '成绩等级')) and label != '评分权重':
            scoring.extend(body)
        elif label and label not in ('成绩占比', '成绩构成', '总成绩构成', '评分权重', '附录', '参考答案', '参考资料') and body:
            requirements.append(label + '\n' + '\n'.join(body))
    if not scoring:
        first = next((i for i, line in enumerate(lines) if level_row(line)), None)
        scoring = lines[first:] if first is not None else []
        if not requirements and first is not None:
            requirements = ['\n'.join(lines[:first])]
    context = '\n'.join(lines[:20]) + '\n' + filename
    if not kind:
        if re.search(r'期末|结课|考试试卷|课程考试|[AB]卷', context):
            kind = '期末作品'
        elif re.search(r'平时|作业|练习|实验', context):
            kind = '平时作业'
    fallback = next((line for line in lines[:5] if 5 <= len(line) <= 90 and re.search(r'作业|练习|实验',line)
                     and not heading(line) and '。' not in line), '')
    title = title or fallback or Path(filename).stem
    levels = read_levels(scoring)
    scale_match = re.search(rf'(?:卷面总分|考核满分|总分|满分|总计)\s*[:：为]?\s*({NUMBER})\s*分|按\s*({NUMBER})\s*分(?:计|制)', '\n'.join(lines[:35] + scoring[:8]))
    maximum = float(scale_match[1] or scale_match[2]) if scale_match else max((g['upper'] or 0 for g in levels), default=0) or None
    warnings = []
    if not kind:
        warnings.append('请确认任务类别。')
    if not maximum or any(g['min'] is not None and g['min'] > maximum for g in levels):
        warnings.append('请核对总分与各档分数范围。')
    if not levels:
        warnings.append('未识别到评分档次。请按原文补录分数线与评语。')
    elif any(g['min'] is None or not g['words'] for g in levels) or levels[-1]['min'] != 0:
        warnings.append('有档次缺少明确分数线或评语，保存前需补齐。')
    gaps = [higher['min'] - lower['upper'] for higher, lower in zip(levels, levels[1:])
            if higher['min'] is not None and lower['upper'] is not None]
    if any(gap < -1e-8 or gap > 1 + 1e-8 for gap in gaps):
        warnings.append('部分区间有缺口或重叠。请核对以各档下限为界的评分规则。')
    if not requirements and not scoring and fallback:
        requirements = ['\n'.join(line for line in lines[lines.index(fallback) + 1:] if not heading(line))]
        requirements = [block for block in requirements if block]
    if not requirements:
        warnings.append('未定位到提交要求，请从原文补充。')
    dimensions = dimensions_in(scoring, levels)
    complete_dimensions = (maximum and dimensions and all(d['max'] for d in dimensions)
                           and abs(sum(d['max'] for d in dimensions) - maximum) < 1e-8)
    if dimensions and not complete_dimensions:
        warnings.append('核对各项满分并使合计等于任务满分后，可启用分项滑块。')
    return {'title': title, 'kind': kind, 'mode': '分项评分' if complete_dimensions else '综合评分',
            'requirements': '\n\n'.join(requirements),
            'rubric': {'max': maximum, 'levels': levels, 'dimensions': dimensions},
            'warnings': warnings, 'text': text.strip()}
