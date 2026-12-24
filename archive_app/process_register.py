"""Fill the school's existing roster and score cells without resaving the workbook."""
from hashlib import sha256
from io import BytesIO
import posixpath
import re
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import ZipFile, BadZipFile

from openpyxl import load_workbook
from openpyxl.formula.translate import Translator
from openpyxl.utils.exceptions import InvalidFileException

from .grades import PROCESS_FIELDS, gradebook
from .material_documents import atomic_write
from .workspace import packed, path_input, name_segment

TITLE = '过程性考核成绩登记表'
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
REL = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
CELL = re.compile(rb'<c\b[^>]*?(?:/>|>.*?</c>)', re.S)


def sheet_path(archive, title):
    workbook = ET.fromstring(archive.read('xl/workbook.xml'))
    sheet = next(s for s in workbook.find(NS+'sheets') if s.get('name') == title)
    rels = ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))
    target = next(r.get('Target') for r in rels if r.get('Id') == sheet.get(REL+'id'))
    return posixpath.normpath(posixpath.join('xl', target)).lstrip('/')


def patch_cells(payload, title, values):
    """Rewrite only selected cell values. Preserve all other XML and ZIP members."""
    pending = dict(values)
    def edit(match):
        raw = match.group()
        ref = re.search(rb'\br="([A-Z]+[0-9]+)"', raw)
        if not ref or ref[1].decode() not in pending:
            return raw
        value = pending.pop(ref[1].decode())
        if b'<f' in raw:
            raise ValueError('模板中存在公式，请核对填充位置。')
        opening = raw.split(b'>', 1)[0].rstrip(b'/')
        opening = re.sub(rb'\s+t="[^"]*"', b'', opening)
        if isinstance(value, str):
            return opening+b' t="inlineStr"><is><t>'+escape(value).encode()+b'</t></is></c>'
        return opening+b' t="n"><v>'+str(value).encode()+b'</v></c>'

    with ZipFile(BytesIO(payload)) as original, BytesIO() as result:
        member = sheet_path(original, title)
        xml = CELL.sub(edit, original.read(member))
        if pending:
            raise ValueError('原表缺少预留单元格，请使用学校原始模板：'+'、'.join(list(pending)[:4]))
        with ZipFile(result, 'w') as output:
            for item in original.infolist():
                output.writestr(item, xml if item.filename == member else original.read(item))
            output.comment = original.comment
        return result.getvalue()


def expand_rows(payload, workbook, sheet, footer, count):
    """Extend the school layout without serializing unrelated workbook parts."""
    end = footer + count
    extra_columns = sheet.max_column > 8 and any(
        cell.value is not None for row in sheet.iter_rows(min_row=footer-1,min_col=9) for cell in row)
    if sheet.max_row != footer or extra_columns or any(
            r.max_row >= footer and r.min_row != footer for r in sheet.merged_cells.ranges):
        raise ValueError('学生位置不足，表尾结构复杂，无法安全补行。')
    if any(cell.value is not None and cell.data_type != 'f' for cell in sheet[footer-1]):
        raise ValueError('学生位置不足，末行已有数据，请使用空白模板。')
    formulas = [cell for row in sheet for cell in row if cell.data_type == 'f']
    if any(c.row != footer-1 or not isinstance(c.value,str) or '!' in c.value or
           re.search(r'\$?'+str(footer)+r'\b',c.value) for c in formulas):
        raise ValueError('学生位置不足，无法可靠调整模板公式，请先核对公式范围。')
    with ZipFile(BytesIO(payload)) as original, BytesIO() as result:
        member = sheet_path(original, sheet.title)
        xml = original.read(member)
        last = re.search(rb'<row r="'+str(footer-1).encode()+rb'"[^>]*>.*?</row>',xml,re.S)
        tail = re.search(rb'<row r="'+str(footer).encode()+rb'"[^>]*>.*?</row>',xml,re.S)
        if not last or not tail or last.end()>tail.start() or b'<c ' not in last[0]:
            raise ValueError('学生位置不足，无法复制末行格式。')
        def move(row, old, new):
            return re.sub(rb'(\br="[A-Z]*)'+str(old).encode()+rb'"',lambda m:m[1]+str(new).encode()+b'"',row)
        def student_row(index):
            row = move(last[0],footer-1,index)
            for cell in formulas:
                target = cell.column_letter + str(index)
                formula = Translator(cell.value,origin=cell.coordinate).translate_formula(target)
                pattern = rb'(<c\b[^>]*r="'+target.encode()+rb'"[^>]*>).*?</c>'
                row, changed = re.subn(pattern,lambda m:m[1]+b'<f>'+escape(formula[1:]).encode()+b'</f></c>',row,flags=re.S)
                if changed != 1:
                    raise ValueError('无法复制学生行公式。')
            return row
        extra = b''.join(student_row(i) for i in range(footer,end))
        xml = xml[:tail.start()]+extra+move(tail[0],footer,end)+xml[tail.end():]
        def move_range(match):
            return re.sub(rb'([A-Z]+)'+str(footer).encode()+rb'(?=[:"])',
                          lambda m:m[1]+str(end).encode(),match[0])
        xml = re.sub(rb'<(?:dimension|mergeCell) ref="[^"]+"',move_range,xml)
        if b'ref="A'+str(end).encode()+b':H'+str(end).encode()+b'"' not in xml:
            raise ValueError('无法调整表尾合并区域。')
        index = str(workbook.sheetnames.index(sheet.title)).encode()
        def adjust_area(match):
            raw = match[0]
            if b'name="_xlnm.Print_Area"' not in raw or b'localSheetId="'+index+b'"' not in raw:
                return raw
            changed = re.sub(rb'(\$[A-Z]+\$)'+str(footer).encode()+rb'(?=</definedName>)',
                             lambda m:m[1]+str(end).encode(),raw)
            if changed == raw:
                raise ValueError('无法确认打印范围，请检查原模板。')
            return changed
        with ZipFile(result,'w') as output:
            for item in original.infolist():
                data = xml if item.filename == member else original.read(item)
                if item.filename == 'xl/workbook.xml':
                    data = re.sub(rb'<definedName\b[^>]*>.*?</definedName>',adjust_area,data,flags=re.S)
                output.writestr(item,data)
            output.comment = original.comment
        return result.getvalue()


def headers(sheet, footer, info, count, choices):
    fields = {'开课单位':info['department'], '课程名称':info['course'], '课程编码':info['course_code'],
              '考核方式':info['assessment'], '班级':info['name'], '人数':str(count), '任课教师':info['teacher']}
    changes, details = {}, []
    def resolve(label, old, actual):
        actual = str(actual or '').strip()
        conflict = bool(old and actual and old != actual)
        keep = choices.get(label) == 'keep'
        value = old if keep or not actual else actual
        details.append(dict(label=label,original=old,actual=actual,value=value,conflict=conflict))
        return value
    for index in (2,3,4,footer):
        cell = sheet.cell(index,1)
        raw = str(cell.value or '')
        if not raw or cell.data_type == 'f':
            continue
        if index == 2 and '学年' in raw and '学期' in raw:
            old = '' if re.fullmatch(r'20\s*[-—]20\s*学年第\s*学期',raw.strip()) else raw.strip()
            value = resolve('学年学期',old,info['term'])
            if value != old:
                changes[cell.coordinate] = value
            continue
        pattern = r'('+'|'.join(fields)+r')[：:]([^\n]*?)(?=\s*(?:'+'|'.join(fields)+r'|日期)[：:]|\n|$)'
        def replace(match):
            label, raw_value = match.groups()
            old = raw_value.strip()
            if label=='人数':
                old = old.removesuffix('人').strip()
            value = resolve(label,old,fields[label])
            if value == old:
                return match[0]
            gap = max(1,len(raw_value)-len(value)*2)
            return match[0][:len(label)+1]+value+(' '*gap if raw_value.endswith(' ') else '')
        updated = re.sub(pattern,replace,raw)
        if updated != raw:
            changes[cell.coordinate] = updated
    return changes,details


def prepare(ws, section, path=None, item=None, choices=None):
    choices = choices or {}
    book, paths = gradebook(ws, section)
    rows = book['rows']
    if not rows:
        raise ValueError('请先导入本班正式学生名册。')
    if not path and not paths:
        raise ValueError('请先选择学校原版过程性考核成绩登记表（.xlsx）。')
    source = path_input(path or paths[0])
    if source.suffix.lower() != '.xlsx':
        raise ValueError('请选择 Excel 原模板（.xlsx）。')
    payload = source.read_bytes()
    try:
        workbook = load_workbook(BytesIO(payload))
    except (BadZipFile, InvalidFileException, KeyError, ValueError, ET.ParseError) as exc:
        raise ValueError('无法读取原模板，请检查文件。') from exc
    try:
        matches = [s for s in workbook if TITLE in str(s['A1'].value)
                   and [s.cell(5,c).value for c in range(1,4)] == ['序号','学号','姓名']]
        if len(matches) != 1:
            raise ValueError('请使用含唯一过程性考核成绩登记表的学校模板。')
        sheet = matches[0]
        footer = next((area.min_row for area in sheet.merged_cells.ranges if area.min_row>6
                       and area.min_col==1 and area.max_col==8 and area.min_row==area.max_row
                       and str(sheet.cell(area.min_row,1).value).startswith('任课教师')),None)
        if not footer:
            raise ValueError('无法识别原表签字区，请检查模板。')
        added = max(0,len(rows)-footer+7)
        if added and not item and not sheet['A4'].value:
            raise ValueError(f'原表只有 {footer-7} 个学生位置，本班有 {len(rows)} 人。请更换模板。')
        changes, details = headers(sheet,footer,book['section'],len(rows),choices) if item or sheet['A4'].value else ({},[])
        if added:
            payload = expand_rows(payload,workbook,sheet,footer,added)
            if f'A{footer}' in changes:
                changes[f'A{footer+added}'] = changes.pop(f'A{footer}')
            footer += added
        if changes:
            payload = patch_cells(payload,sheet.title,changes)
        roster = {row['number']:row for row in rows}
        if None in roster or '' in roster or len(roster)!=len(rows):
            raise ValueError('正式名册学号缺失或重复。')
        positions = {}
        original_footer = footer - added
        for index in range(7,original_footer):
            value = sheet.cell(index,2).value
            if value in (None,''):
                if sheet.cell(index,3).value not in (None,''):
                    raise ValueError('模板存在姓名但无学号，请核对第 '+str(index)+' 行。')
                continue
            number = str(value).strip()
            if number in positions:
                raise ValueError('模板学号重复：'+number)
            if number not in roster or str(sheet.cell(index,3).value or '').strip()!=roster[number]['name']:
                raise ValueError('模板学号或姓名与本班名册不符：'+number)
            positions[number] = index
        blank = not positions
        if blank:
            if any(sheet.cell(i,c).value not in (None,'') for i in range(7,original_footer) for c in (1,3)):
                raise ValueError('模板存在未配对的名单信息，请先核对。')
            values = {}
            for index,row in enumerate(rows,7):
                positions[row['number']] = index
                values.update({f'A{index}':index-6,f'B{index}':row['number'],f'C{index}':row['name']})
            payload = patch_cells(payload,sheet.title,values)
        elif positions.keys()!=roster.keys():
            raise ValueError('原表名单与本班人数不符，请核对缺少的学号。')
        scores = {}
        preview = []
        for number,index in positions.items():
            row = roster[number]
            preview.append(dict(number=number,name=row['name'],row=index))
            for column,value in zip('DEFH',[*(row['values'][key] for key in PROCESS_FIELDS),row['process']]):
                cell = sheet[f'{column}{index}']
                if cell.data_type == 'f':
                    continue
                if value is None:
                    if cell.value is not None:
                        raise ValueError(f'{cell.coordinate} 已有成绩，但系统缺少对应成绩，请核对。')
                    continue
                scores[cell.coordinate] = value
        signature = sha256(packed([section,sha256(payload).hexdigest(),preview,item,details]).encode()).hexdigest()
        return dict(path=str(source),rows=preview,blank=blank,signature=signature,headers=details,added=added),payload,sheet.title,scores,book['section']
    finally:
        workbook.close()


def preview(ws, section, path, item=None):
    result,payload,_,_,_ = prepare(ws,section,path,item)
    copy = ws.directory / '预览缓存' / ('过程表-'+result['signature']+'.xlsx')
    atomic_write(copy,payload)
    return result


def export(ws, section, path=None, signature=None, item=None, choices=None):
    result,payload,title,scores,info = prepare(ws,section,path,item)
    if signature:
        if signature!=result['signature']:
            raise ValueError('模板或名单已变化，请重新核对。')
        copy = ws.directory / '预览缓存' / ('过程表-'+signature+'.xlsx')
        if not copy.is_file() or copy.read_bytes()!=payload:
            raise ValueError('班级副本已变化，请重新预览。')
        conflicts = [h['label'] for h in result['headers'] if h['conflict']]
        if conflicts:
            if any((choices or {}).get(key) not in ('actual','keep') for key in conflicts):
                raise ValueError('请逐项确认表头冲突。')
            if '人数' in conflicts and choices['人数']=='keep':
                raise ValueError('人数必须与正式名单一致。')
            selected,payload,title,scores,info = prepare(ws,section,path,item,choices)
            expected = [{**h,'value':h['original']} if choices.get(h['label'])=='keep' else h
                        for h in result['headers']]
            if selected['rows'] != result['rows'] or selected['headers'] != expected:
                raise ValueError('名单或表头已变化，请重新核对。')
        else:
            payload = copy.read_bytes()
    elif result['blank'] or item or result['headers']:
        raise ValueError('请先在资料生成中确认班级名单。')
    name = name_segment(f"{info['term']}-{info['code']}-{info['course']}-{TITLE}")+'.xlsx'
    return patch_cells(payload,title,scores),name
