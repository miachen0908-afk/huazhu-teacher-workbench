"""Populate known school template fields without filling approval or signature areas."""
import json
import re
from collections import defaultdict
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from xml.etree import ElementTree as E

from . import imports

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
VERSION = 'class-autofill-2026-12-02.3'
LABELS = {'term': '学年学期', 'department': '开课单位', 'section': '教学班', 'course': '课程',
          'teacher': '任课教师', 'faculty': '学生所在学院', 'expected': '应考人数'}
KEYS = {'01': ('term', 'department', 'section', 'course', 'teacher'),
        '08': ('faculty', 'section', 'course', 'expected')}


def context(db, section):
    record = db.execute('''SELECT s.*,o.teacher,o.department,c.name course,t.name term,
        (SELECT count(*) FROM enrollments e WHERE e.section_id=s.id AND e.identity_status='confirmed' AND e.id NOT IN (SELECT enrollment_id FROM roster_removed)) enrolled
        FROM sections s JOIN offerings o ON o.id=s.offering_id JOIN courses c ON c.id=o.course_id
        JOIN terms t ON t.id=o.term_id WHERE s.id=?''', (section,)).fetchone()
    if not record:
        raise ValueError('找不到该教学班。')
    values = {k: str(record[k] or '') for k in ('course', 'teacher', 'department', 'term')}
    values['section'] = record['name']
    values['expected'] = str(record['enrolled'] if record['enrolled'] else record['expected'] if record['expected'] is not None else '')
    warnings = []
    if not record['enrolled']:
        warnings.append('尚无名册，应考人数暂参考课表，请核对。')
    elif record['expected'] is not None and record['expected'] != record['enrolled']:
        warnings.append(f"名册 {record['enrolled']} 人，课表 {record['expected']} 人，应考人数使用名册人数，请核对。")
    identities = defaultdict(set)
    for row in db.execute('''SELECT r.enrollment_id,r.details FROM imported_rows r JOIN enrollments e ON e.id=r.enrollment_id
        WHERE e.section_id=? AND e.id NOT IN (SELECT enrollment_id FROM roster_removed)''', (section,)):
        for field, value in imports.identity_values(json.loads(row['details']).get('columns', [])):
            if field == 'faculty':
                identities[row['enrollment_id']].add(value)
    faculties = {next(iter(v)) for v in identities.values() if len(v) == 1}
    values['faculty'] = next(iter(faculties)) if record['enrolled'] and len(identities) == record['enrolled'] and all(len(v) == 1 for v in identities.values()) and len(faculties) == 1 else ''
    if '☑' not in cover_term(values['term']):
        warnings.append('学期选项不明确，上／下学期暂不勾选，请核对。')
    if not values['faculty']:
        warnings.append('名册中的学生所在学院缺失或不一致，该栏留空。')
    for key in ('term', 'department', 'course', 'teacher', 'section'):
        if not values[key]:
            warnings.append(LABELS[key]+'缺失，该栏留空。')
    return dict(record), values, warnings


def cover_term(term):
    year = re.search(r'(20\d{2})\D+(20\d{2})', term)
    semester = re.search(r'(?:第\s*([一二12])\s*学期|(?:学年)?\s*([上下])\s*学期|[-/]([12])$)', term)
    which = next((g for g in semester.groups() if g), '') if semester else ''
    upper, lower = ('☑', '□') if which in ('一', '1', '上') else ('□', '☑') if which in ('二', '2', '下') else ('□', '□')
    return f"({year[1]+'-'+year[2] if year else '    -    '}) 学年度（ {upper}上\\{lower}下 ）学期"


def patch_text(element, value, start=0, end=None):
    """Replace a text span while retaining paragraph/run properties and empty runs."""
    texts = list(element.iter(W+'t'))
    if not texts:
        paragraph = element if element.tag == W+'p' else next(element.iter(W+'p'), None)
        if paragraph is None:
            raise ValueError('模板填写区域缺少段落。')
        run = E.SubElement(paragraph, W+'r')
        style = next(element.iter(W+'rPr'), None)
        if style is not None:
            run.append(deepcopy(style))
        texts = [E.SubElement(run, W+'t')]
    old = ''.join(t.text or '' for t in texts)
    end = len(old) if end is None else end
    offset, inserted = 0, False
    for node in texts:
        text = node.text or ''
        left, right = offset, offset+len(text)
        if not inserted and (left <= start < right or left == right == start == len(old)):
            node.text = text[:start-left]+value+(text[max(0,end-left):] if end <= right else '')
            inserted = True
        elif inserted and left < end:
            node.text = text[max(0,end-left):] if end < right else ''
        node.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
        offset = right
    if not inserted:
        texts[0].text = value


def fill_docx(payload, number, values):
    with ZipFile(BytesIO(payload)) as archive:
        xml = archive.read('word/document.xml')
        for _, (prefix, uri) in E.iterparse(BytesIO(xml), events=['start-ns']):
            if not re.fullmatch(r'ns\d+', prefix):
                E.register_namespace(prefix, uri)
        tree = E.fromstring(xml)
        body = tree.find(W+'body')
        if number == '01':
            matches = {}
            for p in body.findall(W+'p'):
                text = ''.join(t.text or '' for t in p.iter(W+'t'))
                found = re.match(r'^\s*(学\s*期|开课单位|班\s*级|课\s*程|任课教师)\s*[：:]', text)
                if found:
                    label = re.sub(r'\s+', '', found[1])
                    key = {'学期':'term','开课单位':'department','班级':'section','课程':'course','任课教师':'teacher'}[label]
                    if key in matches:
                        raise ValueError('封面出现重复字段，请核对模板。')
                    matches[key] = (p, found.end())
            if set(matches) != set(KEYS['01']):
                raise ValueError('封面字段与原模板不一致，已保留原文件。')
            for key, (p, start) in matches.items():
                if key == 'term':
                    text = ''.join(t.text or '' for t in p.iter(W+'t'))
                    year = re.search(r'20\d{2}\s*[-－—]\s*20\d{2}',text)
                    checks = list(re.finditer(r'[口□☐☑](?=[上下])',text))
                    replacement = cover_term(values['term'])
                    if not year or len(checks)!=2:
                        raise ValueError('封面学期格式与原模板不一致，已保留原文件。')
                    changes = [(year.start(),year.end(),re.search(r'\(([^)]+)\)',replacement)[1])]
                    changes += [(hit.start(),hit.end(),'☑' if '☑'+('上' if i==0 else '下') in replacement else '口') for i,hit in enumerate(checks)]
                    for left,right,value in sorted(changes,reverse=True):
                        patch_text(p,value,left,right)
                    for run in p.iter(W+'r'):
                        if any('☑' in (t.text or '') for t in run.iter(W+'t')):
                            properties=run.find(W+'rPr')
                            if properties is None:
                                properties=E.Element(W+'rPr');run.insert(0,properties)
                            fonts=properties.find(W+'rFonts')
                            if fonts is None:
                                fonts=E.SubElement(properties,W+'rFonts')
                            for font in ('ascii','hAnsi','eastAsia','cs'):
                                fonts.set(W+font,'Arial Unicode MS')
                else:
                    patch_text(p, values[key], start)
        elif number in ('02', '03', '07'):
            if number == '07':
                paragraphs = body.findall(W+'p')
                if len(paragraphs) < 3 or '试卷评阅记录表' not in ''.join(t.text or '' for t in paragraphs[1].iter(W+'t')):
                    raise ValueError('评阅记录表结构不符，请手动填写。')
                if not ''.join(t.text or '' for t in paragraphs[2].iter(W+'t')).strip():
                    patch_text(paragraphs[2], values['course'] + ' · ' + values['section'])
            else:
                labels = {'课程名称':'course', '开课单位':'department', '任课教师':'teacher', '考核学期':'term'}
                for row in body.iter(W+'tr'):
                    cells = row.findall(W+'tc')
                    for index, cell in enumerate(cells[:-1]):
                        label = ''.join(t.text or '' for t in cell.iter(W+'t')).strip()
                        if label in labels:
                            dest = cells[index+1]
                            if not ''.join(t.text or '' for t in dest.iter(W+'t')).strip():
                                patch_text(dest, values[labels[label]])
                if number == '02':
                    for paragraph in body.findall(W+'p'):
                        if '学年第' in ''.join(t.text or '' for t in paragraph.iter(W+'t')):
                            patch_text(paragraph, values['term'])
        elif number == '08':
            table = body.find(W+'tbl')
            rows = table.findall(W+'tr')
            for row, column, label, key in ((0,1,'学生所在学院','faculty'),(0,3,'考试班级','section'),
                                           (1,1,'考试科目','course'),(2,1,'应考人数','expected')):
                cells = rows[row].findall(W+'tc')
                if ''.join(t.text or '' for t in cells[column-1].iter(W+'t')).replace(' ','').strip() != label:
                    raise ValueError('考场记录表结构与原模板不一致，已保留原文件。')
                patch_text(cells[column], values[key])
        else:
            raise ValueError('此材料不支持班级自动填写。')
        changed = E.tostring(tree, encoding='utf-8', xml_declaration=True)
        root = re.search(rb'<(?:\w+:)?document\b[^>]*>', xml)
        for declaration in re.findall(rb'xmlns(?::[\w-]+)?="[^"]+"', root[0] if root else b''):
            if declaration.split(b'=',1)[0]+b'=' not in changed:
                changed = changed.replace(b'<w:document', b'<w:document '+declaration, 1)
        with BytesIO() as output:
            with ZipFile(output,'w') as target:
                for info in archive.infolist():
                    target.writestr(info, changed if info.filename=='word/document.xml' else archive.read(info))
            return output.getvalue()


def generate(number, values):
    templates = Path(__file__).with_name('templates')
    if number == '08':
        return fill_docx((templates/'08.docx').read_bytes(), number, values)
    payload = fill_docx((templates/'01-fill.docx').read_bytes(), '01', values)
    with TemporaryDirectory(prefix='archive-cover-') as temp:
        directory = Path(temp)
        source = directory/'cover.docx'
        source.write_bytes(payload)
        return imports.convert(source, directory, 'doc').read_bytes()
