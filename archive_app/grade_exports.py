from copy import copy
from io import BytesIO
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from unicodedata import east_asian_width
from zipfile import BadZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.page import PageMargins

from .assignment_summary import appraisal_title, read_summary
from .grades import ENTRY_COLUMNS, PROCESS_FIELDS, PROCESS_LABELS, gradebook
from .imports import convert, libreoffice
from .workspace import name_segment

PROCESS_TITLE = '过程性考核成绩登记表'
REGISTER_TITLE = '成绩录入粘贴模板'


def set_cell(sheet, row, column, value):
    cell = sheet.cell(row, column)
    cell.value = value
    if isinstance(value, str):
        cell.data_type = 's'
    return cell


def percent(value):
    return '待确认' if value is None else f'{value:g}%'


def process_template(paths):
    for path in paths:
        try:
            book = load_workbook(Path(path))
        except (OSError, InvalidFileException, BadZipFile, ValueError):
            continue
        for sheet in book.worksheets:
            footer = next((area for area in sheet.merged_cells.ranges if area.min_row > 6
                           and area.min_row == area.max_row and area.min_col == 1 and area.max_col == 8
                           and str(sheet.cell(area.min_row, 1).value).startswith('任课教师')), None)
            if (footer and tuple(sheet.cell(5, col).value for col in range(1, 4)) == ('序号', '学号', '姓名')
                    and PROCESS_TITLE in str(sheet['A1'].value)):
                for other in book.worksheets:
                    if other is not sheet:
                        book.remove(other)
                book.active = book.index(sheet)
                return book, sheet, footer
        book.close()
    return None, None, None


def fill_template(sheet, data, original_footer):
    section, plan, rows = (data[key] for key in ('section', 'plan', 'rows'))
    footer = 7 + len(rows)
    body_styles = [copy(sheet.cell(7, col)._style) for col in range(1, 9)]
    footer_style = copy(sheet.cell(original_footer.min_row, 1)._style)
    note = str(sheet.cell(original_footer.min_row, 1).value)
    sheet.unmerge_cells(str(original_footer))
    sheet.delete_rows(7, sheet.max_row - 6)
    sheet.merge_cells(start_row=footer, start_column=1, end_row=footer, end_column=8)
    # The first footer line may contain the teacher and date from an example class.
    instructions = note.partition('\n')[2]
    cell = set_cell(sheet, footer, 1, f"任课教师：{section['teacher'] or ''}                 日期：\n{instructions}")
    cell._style = footer_style
    sheet.row_dimensions[footer].height = 75
    sheet.title = PROCESS_TITLE
    set_cell(sheet, 2, 1, section['term'])
    sheet['A3'] = f"开课单位：{section['department'] or ''}    课程名称：{section['course']}    课程编码：{section['course_code']}"
    sheet['A4'] = f"考核方式：{section['assessment'] or '—'}    班级：{section['name']}（{section['code']}）    人数：{len(rows)}"
    sheet['A4'].alignment = copy(sheet['A4'].alignment) + Alignment(wrap_text=True)
    sheet.row_dimensions[4].height = max(sheet.row_dimensions[4].height or 0, 27)
    sheet.column_dimensions['B'].width = 17
    sheet.column_dimensions['C'].width = 13
    sheet.column_dimensions['G'].hidden = True
    for col, (key, label) in enumerate(zip(PROCESS_FIELDS, PROCESS_LABELS), start=4):
        set_cell(sheet, 5, col, label)
        set_cell(sheet, 6, col, f'占比 {percent(plan.get(key))}')
    for index, row in enumerate(rows, start=1):
        row_number = index + 6
        values = [index, row['number'], row['name'], *(row['values'][key] for key in PROCESS_FIELDS), None, row['process']]
        for col, value in enumerate(values, start=1):
            cell = set_cell(sheet, row_number, col, value)
            cell._style = body_styles[col - 1]
        sheet.row_dimensions[row_number].height = 15
    sheet.print_area = f'A1:H{footer}'
    sheet.print_title_rows = '1:6'
    sheet.sheet_view.showGridLines = False
    fit_print_width(sheet)
    if len(rows) <= 48:
        sheet.page_setup.fitToHeight = 1


def fit_print_width(sheet):
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True


def standard_process_book(data):
    section, plan, rows = (data[key] for key in ('section', 'plan', 'rows'))
    book = Workbook()
    sheet = book.active
    sheet.title = PROCESS_TITLE
    columns = ('序号', '学号', '姓名', *PROCESS_LABELS, '过程考核总评成绩')
    weights = '    '.join(f'{label} {percent(plan.get(key))}' for key, label in
                         zip(PROCESS_FIELDS, PROCESS_LABELS))
    notes = [
        sheet.title,
        f"{section['term']}    {section['course']}（{section['course_code']}）    教学班 {section['code']}",
        f"任课教师 {section['teacher'] or '—'}    名单 {len(rows)} 人" +
        (f" / 课表 {section['expected']} 人" if section['expected'] is not None else ''),
        weights,
    ]
    for index, note in enumerate(notes, start=1):
        sheet.merge_cells(start_row=index, start_column=1, end_row=index, end_column=len(columns))
        cell = set_cell(sheet, index, 1, note)
        cell.font = Font(name='等线', size=15 if index == 1 else 11, bold=index == 1, color='19314A')
        sheet.row_dimensions[index].height = 24 if index == 1 else 18
    header = len(notes) + 1
    for col, (label, width) in enumerate(zip(columns, (8, 20, 15, 15, 15, 15, 23)), start=1):
        cell = set_cell(sheet, header, col, label)
        cell.fill = PatternFill('solid', fgColor='244B69')
        cell.font = Font(name='等线', bold=True, color='FFFFFF')
        cell.alignment = Alignment(horizontal='center')
        sheet.column_dimensions[get_column_letter(col)].width = width
    sheet.row_dimensions[header].height = 23
    for index, row in enumerate(rows, start=1):
        results = [*(row['values'][key] for key in PROCESS_FIELDS), row['process']]
        for col, value in enumerate([index, row['number'], row['name'], *results], start=1):
            cell = set_cell(sheet, header + index, col, value)
            cell.font = Font(name='等线', size=11)
            if col == 1 or col >= 4:
                cell.alignment = Alignment(horizontal='center')
            if index % 2 == 0:
                cell.fill = PatternFill('solid', fgColor='EFF5FA')
    last_column = get_column_letter(len(columns))
    sheet.freeze_panes = f'D{header + 1}'
    sheet.auto_filter.ref = f'A{header}:{last_column}{header + len(rows)}'
    sheet.print_area = f'A1:{last_column}{header + len(rows)}'
    sheet.print_title_rows = f'1:{header}'
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.orientation = 'landscape'
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_margins = PageMargins(left=.3, right=.3, top=.35, bottom=.35, header=.15, footer=.15)
    fit_print_width(sheet)
    return book


def entry_book(data):
    book = Workbook()
    sheet = book.active
    sheet.title = 'Sheet1'
    for col, (label, width) in enumerate(zip(ENTRY_COLUMNS, (17, 19, 10, 10, 10, 10, 10, 10, 11)), start=1):
        set_cell(sheet, 1, col, label)
        sheet.column_dimensions[get_column_letter(col)].width = width
    for index, row in enumerate(data['rows'], start=2):
        for col, value in enumerate(row['entry'], start=1):
            set_cell(sheet, index, col, value)
    return book


def roll_call_book(data):
    roster = data['rollCall']
    book = Workbook()
    sheet = book.active
    sheet.title = '上课点名册'
    weeks = roster['weekCount']
    last = len(roster['identityColumns']) + weeks + 1
    boundary = get_column_letter(last)
    border = Border(**dict.fromkeys(('top', 'bottom', 'left', 'right'), Side(style='thin', color='000000')))
    for index, (text, size) in enumerate(((roster['title'], 15), (roster['term'], 10)), start=1):
        sheet.merge_cells(start_row=index, start_column=1, end_row=index, end_column=last)
        cell = set_cell(sheet, index, 1, text)
        cell.font = Font(name='宋体', size=size, bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center')
        sheet.row_dimensions[index].height = 24 if index == 1 else 16
    for index, (label, value) in enumerate(roster['fields']):
        start, end = ((1, 5), (6, 17), (18, last))[index % 3]
        row = 3 + index // 3
        sheet.merge_cells(start_row=row, start_column=start, end_row=row, end_column=end)
        cell = set_cell(sheet, row, start, f'{label}：{value if value is not None else ""}')
        cell.font = Font(name='宋体', size=9)
        cell.alignment = Alignment(vertical='center', wrap_text=True)
        sheet.row_dimensions[row].height = 19
    for col, label in enumerate(roster['identityColumns'], start=1):
        sheet.merge_cells(start_row=5, start_column=col, end_row=6, end_column=col)
        set_cell(sheet, 5, col, label)
    sheet.merge_cells(start_row=5, start_column=9, end_row=5, end_column=last - 1)
    set_cell(sheet, 5, 9, '日期周次')
    sheet.merge_cells(start_row=5, start_column=last, end_row=6, end_column=last)
    set_cell(sheet, 5, last, '备注')
    for position in range(weeks):
        set_cell(sheet, 6, position + 9, position + 1)
    for row in sheet.iter_rows(min_row=5, max_row=6, max_col=last):
        for cell in row:
            cell.border = border
            cell.font = Font(name='宋体', size=9, bold=True)
            cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    sheet.row_dimensions[5].height = 16
    sheet.row_dimensions[6].height = 16
    widths = (4.5, 18, 16, 8.5, 4.5, 17, 13, 7.5, *([3.8] * weeks), 13)
    for col, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(col)].width = width
    for index, row in enumerate(roster['rows'], start=7):
        statuses = [(event['display'] if event else None) for event in row['events'][:weeks]]
        values = [*row['identity'], *statuses, *([None] * (weeks - len(statuses))), row['remark']]
        for col, value in enumerate(values, start=1):
            cell = set_cell(sheet, index, col, value)
            cell.border = border
            cell.font = Font(name='宋体', size=9)
            cell.alignment = Alignment(horizontal='left' if col in (2, 3, 4, 6, 7) else 'center',
                                       vertical='center', wrap_text=True)
            if col == 3:
                cell.number_format = '@'
        meta_lines = [sum(max(1, ceil(sum(1.6 if east_asian_width(char) in ('W', 'F') else 1 for char in line) / (width - 1)))
                          for line in str(value or '').splitlines())
                      for col, (value, width) in enumerate(zip(values, widths), start=1) if col < 9 or col == last]
        wrapped_status = 2 if '待核对' in statuses else 1
        sheet.row_dimensions[index].height = min(400, 14 * max(wrapped_status, *meta_lines))
    sheet.freeze_panes = 'I7'
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.orientation = 'landscape'
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_margins = PageMargins(left=.3, right=.3, top=.3, bottom=.3, header=.12, footer=.12)
    sheet.print_options.horizontalCentered = True
    sheet.print_title_rows = '1:6'
    sheet.print_area = f'A1:{boundary}{6 + len(roster["rows"])}'
    fit_print_width(sheet)
    if sum(dimension.height or 0 for dimension in sheet.row_dimensions.values()) <= 600:
        sheet.page_setup.fitToHeight = 1
    if len(roster['columns']) > weeks:
        overflow = book.create_sheet('补充签到')
        columns = ('学号', '姓名', '签到序号', '日期', '签到活动', '学习通原状态')
        for col, (label, width) in enumerate(zip(columns, (18, 14, 13, 14, 16, 22)), start=1):
            cell = set_cell(overflow, 1, col, label)
            cell.font = Font(name='宋体', bold=True, size=10)
            overflow.column_dimensions[get_column_letter(col)].width = width
        for row in roster['rows']:
            for index, event in enumerate(row['events'][weeks:], start=weeks + 1):
                if event is not None:
                    number, name = row['identity'][2:4]
                    output_row = overflow.max_row + 1
                    for col, value in enumerate((number, name, index, event['date'], event['label'], event['status']), start=1):
                        set_cell(overflow, output_row, col, value)
        overflow.freeze_panes = 'C2'
        overflow.print_title_rows = '1:1'
        fit_print_width(overflow)
    return book


def export_grades(ws, section_id, kind):
    data, templates = gradebook(ws, section_id)
    if not data['rows']:
        raise ValueError('请先导入当前教学班的学生名单。')
    process = kind == 'process'
    if process:
        book, sheet, footer = process_template(templates)
        if sheet is not None:
            fill_template(sheet, data, footer)
        else:
            book = standard_process_book(data)
    elif kind == 'attendance':
        book = roll_call_book(data)
    else:
        book = entry_book(data)
    with BytesIO() as stream:
        book.save(stream)
        payload = stream.getvalue()
    book.close()
    section = data['section']
    title = {'process': PROCESS_TITLE, 'register': REGISTER_TITLE, 'attendance': '上课点名册'}[kind]
    name = name_segment(f"{section['term']}-{section['code']}-{section['course']}-{title}")
    if kind == 'register' and libreoffice():
        with TemporaryDirectory(prefix='archive-grade-entry-') as directory:
            source = Path(directory) / 'entry.xlsx'
            source.write_bytes(payload)
            payload = convert(source, Path(directory), 'xls').read_bytes()
        return payload, name + '.xls'
    return payload, name + '.xlsx'


def export_appraisals(ws, task_id, section_id):
    with ws.connect() as db:
        db.execute('BEGIN')
        task = ws.task(db, task_id)
        section = db.execute('''SELECT s.code,s.name,c.name course,c.code course_code,t.name term,o.department,o.teacher
            FROM sections s JOIN offerings o ON o.id=s.offering_id JOIN courses c ON c.id=o.course_id
            JOIN terms t ON t.id=o.term_id WHERE s.id=? AND s.offering_id=?''',
            (section_id, task['offering_id'])).fetchone()
        if not section:
            raise ValueError('请选择当前课程的教学班。')
        rows = db.execute('''SELECT s.number,s.name,x.id score_id,x.score,x.appraisal,x.teacher_note FROM enrollments e
            JOIN students s ON s.id=e.student_id LEFT JOIN scores x ON x.enrollment_id=e.id AND x.task_id=?
            WHERE e.section_id=? AND e.id NOT IN (SELECT enrollment_id FROM roster_removed) ORDER BY s.number''', (task_id, section_id)).fetchall()
        from .film_reviews import linked_member_totals
        linked = linked_member_totals(db, task_id=task_id, section_id=section_id)
    is_final = task['kind'] == '期末作品'
    title = '期末作品点评表' if is_final else '平时作业点评表'
    score_label = '期末成绩' if is_final else '平时作业成绩'
    data = [(row['number'], row['name'], linked.get(row['score_id'],row['score']),
             '\n'.join(text for text in (row['appraisal'], row['teacher_note']) if text) or None) for row in rows]
    if not is_final:
        heading = appraisal_title(section)
        return appraisal_workbook(section, title, title, '', score_label, '按照评分标准进行点评', data,
                                  heading=heading, show_metadata=False), name_segment(heading) + '.xlsx'
    scope = f"教学班 {section['name']}（{section['code']}）    任务 {task['title']}"
    filename = name_segment(f"{section['term']}-{section['code']}-{title}-{task['title']}") + '.xlsx'
    heading_suffix = '学生期末作业点评' if is_final else '学生平时作业点评'
    return appraisal_workbook(section, title, heading_suffix, scope, score_label, '按照评分标准进行点评', data), filename


def export_assignment_summary(ws, section_id):
    summary = read_summary(ws, section_id)
    section = summary['section']
    title = '平时作业点评表'
    rows = [(row['number'], row['name'], row['average'], row['comment'] or None) for row in summary['rows']]
    filename = name_segment(summary['title']) + '.xlsx'
    return appraisal_workbook(section, title, title, '', '平时作业平均成绩', '综合点评', rows,
                              heading=summary['title'], show_metadata=False), filename


def appraisal_workbook(section, title, heading_suffix, scope, score_label, comment_label, rows, *, heading=None, show_metadata=True):
    book = Workbook()
    sheet = book.active
    sheet.title = title
    width = [5.25, 17, 13, 15, 57.5]
    body_border = Border(**dict.fromkeys(('top', 'bottom', 'left', 'right'), Side(style='thin', color='333333')))
    heading = heading or f"{section['department'] or ''} {section['course']}（{section['code']}）{heading_suffix}".strip()
    metadata = [(heading, 16, True)]
    if show_metadata:
        metadata.extend([
            (f"{section['term']}    课程 {section['course']}（{section['course_code']}）    任课教师 {section['teacher'] or '—'}", 10, False),
            (scope, 10, False),
        ])
    for index, (value, size, bold) in enumerate(metadata, start=1):
        sheet.merge_cells(start_row=index, start_column=1, end_row=index, end_column=5)
        cell = set_cell(sheet, index, 1, value)
        cell.font = Font(name='宋体', size=size, bold=bold)
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        sheet.row_dimensions[index].height = max(27 if bold else 18, text_lines(value, 98) * (21 if bold else 15) + 4)
    header_row = len(metadata) + 1
    for column, (header, size) in enumerate(zip(('序号', '学号', '姓名', score_label, comment_label), width), 1):
        cell = set_cell(sheet, header_row, column, header)
        cell.font = Font(name='宋体', size=11, bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = body_border
        sheet.column_dimensions[get_column_letter(column)].width = size
    sheet.row_dimensions[header_row].height = 27
    for index, (student_number, student_name, score, comment) in enumerate(rows, start=1):
        number = index + header_row
        for column, value in enumerate((index, student_number, student_name, score, comment), 1):
            cell = set_cell(sheet, number, column, value)
            cell.font = Font(name='宋体', size=10 if column == 4 else 9)
            cell.alignment = Alignment(horizontal='left' if column == 5 else 'center', vertical='center', wrap_text=True)
            cell.border = body_border
            if column == 4:
                cell.number_format = '0.##' if value is not None and value % 1 else '0'
        sheet.row_dimensions[number].height = min(409, max(21, text_lines(comment or '', 58) * 13 + 6))
    sheet.freeze_panes = f'D{header_row + 1}'
    sheet.print_area = f'A1:E{header_row + len(rows)}'
    sheet.print_title_rows = f'1:{header_row}'
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.orientation = 'portrait'
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_margins = PageMargins(left=.3, right=.3, top=.36, bottom=.36, header=.15, footer=.15)
    fit_print_width(sheet)
    with BytesIO() as stream:
        book.save(stream)
        payload = stream.getvalue()
    book.close()
    return payload


def text_lines(value, budget):
    return sum(max(1, ceil(sum(2 if east_asian_width(char) in 'FWA' else 1 for char in line) / budget))
               for line in value.split('\n'))
