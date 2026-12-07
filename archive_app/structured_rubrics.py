"""Task-specific film and report rubrics and their Word table format."""

import re
import tempfile
from pathlib import Path

from . import imports, task_documents

SCOPES = {'film': '小组成片', 'report': '个人创作报告'}


def integer(value, label, low=0, high=10000):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{label}须为 {low} 至 {high} 的整数。')
    return value


def name(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'请填写{label}。')
    return value.strip()


def validate(config, scope):
    maximum = integer(config.get('max'), '标准满分', 1)
    if scope == 'film' and maximum != 100:
        raise ValueError('小组成片标准的满分须为 100 分。')
    levels = [{'name': name(level.get('name'), '等级名称'),
               'min': integer(level.get('min'), '等级下限', 0, maximum)}
              for level in config.get('levels', [])]
    boundaries = [level['min'] for level in levels]
    if not boundaries or boundaries[-1] != 0 or boundaries != sorted(set(boundaries), reverse=True):
        raise ValueError('等级下限须从高到低排列，且最低一档从 0 分起。')
    if len({level['name'] for level in levels}) != len(levels):
        raise ValueError('等级名称不能重复。')
    dimensions = []
    for i, dimension in enumerate(config.get('dimensions', [])):
        title = name(dimension.get('name'), '维度名称')
        points = integer(dimension.get('max'), f'「{title}」满分', 1, maximum)
        items = []
        for j, item in enumerate(dimension.get('items', [])):
            criterion = name(item.get('name'), f'「{title}」细分指标')
            words = item.get('words', [])
            if len(words) != len(levels):
                raise ValueError(f'「{title}／{criterion}」的评语须与等级一一对应。')
            words = [name(word, f'「{title}／{criterion}／{level["name"]}」评语')
                     for level, word in zip(levels, words)]
            if scope == 'film' and any(len(word) > 15 for word in words):
                raise ValueError(f'「{title}／{criterion}」的短评语每条最多 15 字。')
            items.append({'id': f'{i}-{j}', 'name': criterion, 'words': words})
        if not items or (scope == 'film' and len(items) > 8):
            limit = '一至八项' if scope == 'film' else '至少一项'
            raise ValueError(f'「{title}」须有{limit}细分指标。')
        if len({item['name'] for item in items}) != len(items):
            raise ValueError(f'「{title}」的细分指标名称不能重复。')
        standards = dimension.get('standards', [''] * len(levels))
        if len(standards) != len(levels) or any(not isinstance(text, str) for text in standards):
            raise ValueError(f'「{title}」的分档标准须与等级一一对应。')
        dimensions.append({'name': title, 'max': points, 'standards': [s.strip() for s in standards],
                           'items': items})
    if len({item['name'] for item in dimensions}) != len(dimensions):
        raise ValueError('评分维度名称不能重复。')
    if sum(item['max'] for item in dimensions) != maximum:
        raise ValueError('各维度满分合计须等于标准满分。')
    return {'version': 1, 'max': maximum, 'levels': levels, 'dimensions': dimensions}


def band_ranges(levels, points, maximum):
    starts = [(points * level['min'] + maximum - 1) // maximum for level in levels]
    return list(zip(starts, [points, *(lo - 1 for lo in starts[:-1])]))


def point_range(text, label):
    text = task_documents.normalize(text).strip()
    match = task_documents.RANGE.fullmatch(text)
    if match and match['low'].isdigit() and match['high'].isdigit():
        return int(match['low']), int(match['high'])
    if match := re.fullmatch(r'(\d+)\s*分?', text):
        return (int(match[1]),) * 2
    raise ValueError(f'「{label}」缺少有效的整数分数区间。')


def read_tables(body, scope):
    tables = []
    previous = ''
    dimension_heading = re.compile(r'(.+?)\s*\((\d+)\s*分\)')
    word = task_documents.WORD
    for block in body:
        if block.tag == word + 'p':
            text = task_documents.ITEM.sub('', task_documents.normalize(task_documents.word_paragraph(block))).strip()
            if dimension_heading.fullmatch(text):
                previous = text
        elif block.tag == word + 'tbl':
            rows = task_documents.word_table_rows(block)
            if rows and rows[0]:
                tables.append((previous, rows))
            previous = ''

    def find_table(first, second):
        matches = [rows for _, rows in tables if len(rows[0]) > 1 and
                   rows[0][0] in first and rows[0][1] in second]
        if len(matches) != 1:
            raise ValueError(f'需要一张「{first[0]}」表，请核对 Word 表头。')
        return matches[0]

    weights = find_table(('评分维度', '维度'), ('满分(分)', '满分'))
    total_header = '成片总分' if scope == 'film' else '报告总分'
    grade_table = find_table(('档次', '等级'), (total_header, '总分'))
    dimensions = []
    for row in weights[1:]:
        if not any(row) or row[0] in ('合计', '总计'):
            continue
        if len(row) < 2 or not re.fullmatch(r'\d+\s*分?', row[1]):
            raise ValueError(f'请核对「{row[0]}」的维度满分。')
        dimensions.append({'name': row[0], 'max': int(row[1].rstrip('分'))})
    titles = [d['name'] for d in dimensions]
    headers = grade_table[0]
    if not titles or len(headers) != len(titles) + 2 or set(headers[2:]) != set(titles):
        raise ValueError('「档次」表的维度列须与「评分维度」表对应。')
    levels, overall, bands = [], [], {title: [] for title in titles}
    for row in grade_table[1:]:
        if len(row) != len(headers):
            raise ValueError('「档次」表有缺少分数区间的行。')
        bounds = point_range(row[1], f'{row[0]}总分')
        levels.append({'name': row[0], 'min': bounds[0]})
        overall.append(bounds)
        for col, title in enumerate(headers[2:], 2):
            bands[title].append(point_range(row[col], f'{title}／{row[0]}'))
    if not overall:
        raise ValueError('「档次」表至少需要一个等级。')
    maximum = integer(overall[0][1], '标准满分', 1)
    if overall != band_ranges(levels, maximum, maximum):
        raise ValueError('「档次」表的总分区间有重叠或缺口。')

    matrices = {}
    for heading, rows in tables:
        if rows[0][0] != '细分指标':
            continue
        match = dimension_heading.fullmatch(heading)
        if not match or match[1].strip() not in titles:
            raise ValueError(f'无法确认「{heading}」的细分指标表属于哪个维度。')
        title, weight = match[1].strip(), int(match[2])
        if title in matrices:
            raise ValueError(f'「{title}」有重复的细分指标表。')
        matrices[title] = (weight, rows)
    for dimension in dimensions:
        title, points = dimension['name'], dimension['max']
        expected = band_ranges(levels, points, maximum)
        if bands[title] != expected:
            raise ValueError(f'「{title}」的分数区间与满分及总分档不一致。')
        if title not in matrices:
            raise ValueError(f'缺少「{title}」的细分指标表。')
        weight, rows = matrices[title]
        if weight != points:
            raise ValueError(f'「{title}」标题中的满分与维度表不一致。')
        if any(len(row) != len(levels) + 1 for row in rows):
            raise ValueError(f'「{title}」表的等级或评语列数不完整。')
        for header, level, bounds in zip(rows[0][1:], levels, expected):
            match = re.fullmatch(r'(.+?)\s*\(([^)]+)\)', task_documents.normalize(header))
            if not match or match[1].strip() != level['name'] or point_range(match[2], header) != bounds:
                raise ValueError(f'「{title}」表的等级标题「{header}」与分数区间表不一致。')
        if len(rows) < 2 or rows[1][0] != '分档标准':
            raise ValueError(f'「{title}」表缺少分档标准。')
        dimension['standards'] = [name(value, f'「{title}／{level["name"]}」分档标准')
                                  for value, level in zip(rows[1][1:], levels)]
        dimension['items'] = [{'name': row[0], 'words': row[1:]} for row in rows[2:]]
    return validate({'max': maximum, 'levels': levels, 'dimensions': dimensions}, scope)


def read_document(filename, payload, scope):
    suffix = Path(filename).suffix.lower()
    if suffix not in ('.doc', '.docx'):
        raise ValueError('此处需要按评分标准模板编排的 Word 文档。')
    with tempfile.TemporaryDirectory(prefix='archive-standard-') as directory:
        folder = Path(directory)
        path = folder / ('standard' + suffix)
        path.write_bytes(payload)
        if suffix == '.doc':
            path = imports.convert(path, folder, 'docx')
        return read_tables(task_documents.word_body(path), scope)
