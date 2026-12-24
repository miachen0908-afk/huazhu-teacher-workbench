from collections import Counter
from decimal import Decimal
from html import escape
from statistics import pstdev

from .grades import gradebook, rounded
from .workspace import name_segment

TITLE = '课程考核质量分析表'
SCHOOL = '华南农业大学珠江学院'
BANDS = ((90, '优', '90及以上'), (80, '良', '80至不足90'), (70, '中', '70至不足80'),
         (60, '及格', '60至不足70'), (0, '不及格', '不足60'))
SECTION_LABELS = ('命题质量分析', '卷面成绩分析', '教学质量分析', '本课程教学拟改进的措施及意见')
SECTION_KEYS = ('assessment', 'exam', 'teaching', 'improvements')


def percent(count, denominator):
    return rounded(Decimal(count) * 100 / denominator) if denominator else None


def distribution(values):
    scores = [Decimal(str(value)) for value in values if value is not None]
    size = len(scores)
    counts = Counter(next(i for i, (minimum, _, _) in enumerate(BANDS) if score >= minimum) for score in scores)
    bands = [{'label': label, 'range': interval, 'count': counts[index], 'share': percent(counts[index], size)}
             for index, (_, label, interval) in enumerate(BANDS)]
    return {'count': size, 'average': rounded(sum(scores) / size) if size else None,
            'passRate': percent(size - counts[4], size), 'lowest': float(min(scores)) if size else None,
            'highest': float(max(scores)) if size else None, 'stddev': rounded(pstdev(scores)) if size else None,
            'bands': bands}


def score_text(value):
    return f'{value:.2f}'.rstrip('0').rstrip('.') if value is not None else '—'


def percentage_text(value):
    return f'{value:.2f}%' if value is not None else '—'


def assessment_analysis(plan, final_task, assessment):
    facts = []
    if assessment:
        facts.append(f'课程考核类型为{assessment}。')
    if plan.get('method') and plan['method'] != assessment:
        facts.append(f"方案设置为{plan['method']}。")
    if final_task:
        facts.append(f"本班期末取分任务为《{final_task['title']}》。")
    else:
        facts.append('期末取分任务待确认。')
    if plan.get('process') is not None and plan.get('final') is not None:
        facts.append(f"综合成绩采用平时{score_text(plan['process'])}%、期末{score_text(plan['final'])}%的构成。")
    else:
        facts.append('综合成绩权重待确认。')
    facts.append('命题覆盖度、难度和区分度需结合试卷或评分细目核对。')
    return ''.join(facts)


def quality_analysis(book):
    section, rows, plan = (book[key] for key in ('section', 'rows', 'plan'))
    final_task = book['finalTask']
    excluded = sum(row['attendance']['status'] == '无考试资格' for row in rows)
    expected = len(rows) - excluded
    exam = distribution(row['values']['final'] for row in rows)
    process = distribution(row['process'] for row in rows)
    overall = distribution(row['total'] for row in rows)
    missing = expected - exam['count']
    if exam['count']:
        bands = '、'.join(f"{band['label']} {band['count']} 人" for band in exam['bands'])
        exam_text = (f"已统计 {exam['count']} 份期末成绩。平均 {score_text(exam['average'])} 分，"
                     f"及格率 {percentage_text(exam['passRate'])}，最高 {score_text(exam['highest'])} 分，"
                     f"最低 {score_text(exam['lowest'])} 分，标准差 {score_text(exam['stddev'])} 分。分布为{bands}。")
    else:
        exam_text = '当前暂无可统计的期末成绩。'
    if missing:
        exam_text += f'另有 {missing} 名应考学生尚无期末分数。'
    process_text = (f"平时成绩已汇总 {process['count']} 人，平均 {score_text(process['average'])} 分。"
                    if process['count'] else '当前暂无有效平时总评。')
    overall_text = (f"综合成绩已汇总 {overall['count']} 人，平均 {score_text(overall['average'])} 分，"
                    f"及格率 {percentage_text(overall['passRate'])}。" if overall['count'] else '当前暂无有效综合成绩。')
    uncalculated = expected - overall['count']
    observed = process_text + overall_text
    if uncalculated > 0:
        observed += f'仍有 {uncalculated} 名应考学生的综合成绩待汇总。'
    matches = [row for row in rows if row['values']['final'] is not None and row['process'] is not None]
    if matches:
        delta = [Decimal(str(row['values']['final'])) - Decimal(str(row['process'])) for row in matches]
        mean = rounded(sum(delta) / len(delta))
        comparison = f"期末平均比平时{'高' if mean > 0 else '低'} {score_text(abs(mean))} 分" if mean else '期末与平时平均分相同'
        observed += f'同时有平时和期末分数的 {len(matches)} 人中，{comparison}。'
    actions = []
    if not final_task:
        actions.append('先确认期末取分任务，再汇总个人评阅分数。')
    if missing or uncalculated > 0:
        actions.append('核对缺项并补录有效成绩，汇总齐备后重新生成本表。')
    if exam['bands'][-1]['count']:
        actions.append(f"结合评分记录复核 {exam['bands'][-1]['count']} 份期末未及格作品或试卷，按失分点安排针对性辅导。")
    if not actions:
        actions.append('结合评分记录复看各分档样例，归纳典型失分点并调整下一轮教学练习。' if exam['count'] else '确认本班名单及考核资料后重新生成分析表。')
    footnote = '实考人数按已录入的有效期末成绩统计。未录入成绩单列，分布与及格率以实考人数为分母。'
    if excluded:
        footnote += f'本班名册 {len(rows)} 人，其中 {excluded} 人无考试资格。'
    if section['expected'] is not None and section['expected'] != len(rows):
        footnote += f"名单 {len(rows)} 人，课表 {section['expected']} 人，人数待核对。"
    if not rows:
        footnote += '当前教学班暂无名册。'
    return {'section': section, 'expected': expected, 'exam': exam, 'process': process, 'overall': overall,
            'missing': missing, 'sections': [assessment_analysis(plan, final_task, section['assessment']), exam_text,
                                             observed, '\n'.join(f'{i}. {item}' for i, item in enumerate(actions, 1))],
            'footnote': footnote}


def render_document(report):
    section, exam = report['section'], report['exam']
    text = lambda value: escape(str(value if value is not None and value != '' else '—'))
    details = [
        ('课程编码', section['course_code'], '考核班级', section['name'], '应考人数', report['expected']),
        ('课程名称', section['course'], '考试类型', section['assessment'], '实考人数', exam['count']),
    ]
    metadata = ''.join('<tr>' + ''.join(f'<th>{text(v)}</th>' if i % 2 == 0 else f'<td>{text(v)}</td>'
                                       for i, v in enumerate(row)) + '</tr>' for row in details)
    bands = ''.join(f"<th>{text(band['label'])}</th>" for band in exam['bands'])
    ranges = ''.join(f"<th>{text(band['range'])}</th>" for band in exam['bands'])
    counts = ''.join(f"<td>{band['count']}</td>" for band in exam['bands'])
    shares = ''.join(f"<td>{percentage_text(band['share'])}</td>" for band in exam['bands'])
    blocks = ''.join(f'<tr><th scope="row">{label}</th><td>{escape(body).replace(chr(10), "<br>")}</td></tr>'
                     for label, body in zip(SECTION_LABELS, report['sections']))
    return f'''<article class="quality-document" aria-label="课程考核质量分析表">
      <div class="quality-heading"><p>{SCHOOL}</p><h2>{TITLE}</h2><p class="quality-term">{text(section['term'])}</p></div>
      <table class="quality-metadata" aria-label="课程和考核信息"><tbody>{metadata}</tbody></table>
      <table class="quality-distribution" aria-label="考试成绩分布"><tbody>
        <tr><th class="quality-label" rowspan="4" scope="rowgroup">考试成绩分布<br>（卷面）</th>
          <th rowspan="2">分数段<br>（分）</th>{bands}<th rowspan="2">平均分</th><th rowspan="2">及格率</th></tr>
        <tr>{ranges}</tr><tr><th>人数</th>{counts}<td rowspan="2">{score_text(exam['average'])}</td><td rowspan="2">{percentage_text(exam['passRate'])}</td></tr>
        <tr><th>百分比</th>{shares}</tr></tbody></table>
      <table class="quality-analysis" aria-label="质量分析和改进措施"><tbody>{blocks}</tbody></table>
      <p class="quality-footnote">{text(report['footnote'])}</p>
      <p class="quality-signature">任课教师签字：________________　　日期：________________</p>
    </article>'''


def saved_report(ws, section_id):
    book, _ = gradebook(ws, section_id)
    report = quality_analysis(book)
    with ws.connect() as db:
        custom = dict(db.execute('SELECT paragraph,body FROM quality_report_text WHERE section_id=?', (section_id,)))
    editor = [{'key': key, 'label': label, 'automatic': automatic, 'custom': custom.get(key),
               'text': custom.get(key, automatic)} for key, label, automatic in zip(SECTION_KEYS, SECTION_LABELS, report['sections'])]
    report['sections'] = [paragraph['text'] for paragraph in editor]
    return report, editor


def report_for_section(ws, section_id):
    report, editor = saved_report(ws, section_id)
    return {'html': render_document(report), 'report': report, 'editor': editor}


def save_text(ws, section_id, updates, baseline):
    if not isinstance(updates, dict) or not updates or not isinstance(baseline, dict) or updates.keys() != baseline.keys():
        raise ValueError('没有需要保存的分析内容。')
    for key, text in updates.items():
        if key not in SECTION_KEYS or (text is not None and not isinstance(text, str)):
            raise ValueError('无效的分析段落。')
    with ws.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute('SELECT 1 FROM sections WHERE id=?', (section_id,)).fetchone():
            raise ValueError('找不到该教学班。')
        current = dict(db.execute('SELECT paragraph,body FROM quality_report_text WHERE section_id=?', (section_id,)))
        for key, text in updates.items():
            if current.get(key) not in (baseline[key], text):
                raise ValueError('该段已被其他窗口修改。请保留你写的文字，重新打开后再合并。')
            if text is None:
                db.execute('DELETE FROM quality_report_text WHERE section_id=? AND paragraph=?', (section_id, key))
            else:
                db.execute('''INSERT INTO quality_report_text(section_id,paragraph,body) VALUES(?,?,?)
                    ON CONFLICT(section_id,paragraph) DO UPDATE SET body=excluded.body''', (section_id, key, text))
    return report_for_section(ws, section_id)


def wrapped_lines(text, font, width):
    for paragraph in text.expandtabs(4).split('\n'):
        start = 0
        used = 0
        for index, advance in enumerate(font.char_lengths(paragraph, fontsize=10)):
            if used + advance > width and index > start:
                yield paragraph[start:index]
                start = index
                used = 0
            used += advance
        yield paragraph[start:]


def export_pdf(ws, section_id):
    import pymupdf

    report, _ = saved_report(ws, section_id)
    section, exam = report['section'], report['exam']
    font = pymupdf.Font('china-s')
    resources = pymupdf.Archive((font.buffer, 'report-cjk.ttf'))
    style = '@font-face {font-family:ReportCJK;src:url(report-cjk.ttf)} body{margin:0;font-family:ReportCJK} p{margin:0;line-height:1.45}'
    paper = pymupdf.paper_rect('a4')

    with pymupdf.open() as document:
        page = document.new_page(width=paper.width, height=paper.height)

        def cell(x, y, width, height, value, size=10, align='center', border=True):
            rect = pymupdf.Rect(x, y, x + width, y + height)
            if border:
                page.draw_rect(rect, color=(.16, .16, .16), width=.55)
            text = escape(str(value if value is not None and value != '' else '—')).replace('\n', '<br>')
            inset = rect + (5, 4, -5, -3)
            markup = f'<p style="font-size:{size}pt;text-align:{align}">{text}</p>'
            spare, _ = page.insert_htmlbox(inset, markup, css=style, archive=resources, scale_low=.70)
            if spare < 0:
                raise ValueError('课程或任务信息过长，无法放入分析表。')

        left, width = 45, 505
        cell(left, 34, width, 32, SCHOOL, 16, border=False)
        cell(left, 61, width, 35, TITLE, 18, border=False)
        cell(left, 93, width, 25, section['term'], 10, border=False)
        for row_index, row in enumerate((
            ('课程编码', section['course_code'], '考核班级', section['name'], '应考人数', report['expected']),
            ('课程名称', section['course'], '考试类型', section['assessment'], '实考人数', exam['count']),
        )):
            x = left
            for value, column in zip(row, (74, 98, 62, 139, 64, 68)):
                cell(x, 120 + row_index * 29, column, 29, value)
                x += column

        y, line, label_width, scale_width, band_width = 178, 25, 74, 56, 54
        cell(left, y, label_width, line * 4, '考试成绩分布\n（卷面）', 10)
        x = left + label_width
        cell(x, y, scale_width, line * 2, '分数段（分）', 9)
        cell(x, y + line * 2, scale_width, line, '人数', 9)
        cell(x, y + line * 3, scale_width, line, '百分比', 9)
        x += scale_width
        for band in exam['bands']:
            for index, value in enumerate((band['label'], band['range'], band['count'], percentage_text(band['share']))):
                cell(x, y + line * index, band_width, line, value, 9)
            x += band_width
        for label, value, column in (('平均分', score_text(exam['average']), 52),
                                      ('及格率', percentage_text(exam['passRate']), 53)):
            cell(x, y, column, line * 2, label, 9)
            cell(x, y + line * 2, column, line * 2, value, 9)
            x += column

        y += line * 4

        def continuation():
            nonlocal page
            page = document.new_page(width=paper.width, height=paper.height)
            cell(left, 33, width, 27, TITLE + '（续）', 14, border=False)
            cell(left, 61, width, 19, f"{section['course']} · {section['code']}", 9, border=False)
            return 85

        bottom = paper.height - 43
        text_x = left + label_width
        text_width = width - label_width
        for label, text, minimum in zip(SECTION_LABELS, report['sections'], (91, 101, 126, 92)):
            lines = list(wrapped_lines(text, font, text_width - 13))
            start = 0
            while start < len(lines):
                if bottom - y < 48:
                    y = continuation()
                available = int((bottom - y - 12) // 15)
                chunk = lines[start:start + available]
                height = min(bottom - y, max(minimum, 12 + 15 * len(chunk)))
                cell(left, y, label_width, height, label if start == 0 else label + '（续）', 9)
                page.draw_rect(pymupdf.Rect(text_x, y, left + width, y + height), color=(.16, .16, .16), width=.55)
                page.insert_font(fontname='ReportCJK', fontbuffer=font.buffer)
                for index, body_line in enumerate(chunk):
                    if body_line:
                        page.insert_text((text_x + 5, y + 14 + 15 * index), body_line, fontsize=10, fontname='ReportCJK')
                y += height
                start += len(chunk)
        if y + 87 > bottom:
            y = continuation()
        cell(left, y + 4, width, 51, report['footnote'], 8.5, 'left', border=False)
        cell(left, y + 57, width, 30, '任课教师签字：________________　　日期：________________', 10, border=False)
        document.subset_fonts()
        payload = document.tobytes(garbage=4, deflate=True)
    filename = name_segment(f"{section['term']}-{section['code']}-{section['course']}-{TITLE}") + '.pdf'
    return payload, filename


def export_word(ws, section_id):
    """Editable Word tables from the same saved report used for screen preview."""
    from io import BytesIO
    from zipfile import ZipFile, ZIP_DEFLATED
    from xml.etree import ElementTree as ET

    report, _ = saved_report(ws, section_id)
    section, exam = report['section'], report['exam']
    ns = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    w = '{'+ns+'}'
    document = ET.Element(w+'document')
    body = ET.SubElement(document,w+'body')

    def paragraph(parent, text, size=21, bold=False, center=False):
        p = ET.SubElement(parent,w+'p')
        props = ET.SubElement(p,w+'pPr')
        ET.SubElement(props,w+'spacing',{w+'after':'80'})
        if center:
            ET.SubElement(props,w+'jc',{w+'val':'center'})
        run = ET.SubElement(p,w+'r')
        style = ET.SubElement(run,w+'rPr')
        ET.SubElement(style,w+'rFonts',{w+'eastAsia':'宋体',w+'ascii':'Calibri'})
        if bold:
            ET.SubElement(style,w+'b')
        ET.SubElement(style,w+'sz',{w+'val':str(size)})
        for index, line in enumerate(str(text if text is not None else '—').split('\n')):
            if index:
                ET.SubElement(run,w+'br')
            ET.SubElement(run,w+'t',{'{http://www.w3.org/XML/1998/namespace}space':'preserve'}).text = line

    def table(rows, widths, labels=False):
        tbl = ET.SubElement(body,w+'tbl')
        props = ET.SubElement(tbl,w+'tblPr')
        ET.SubElement(props,w+'tblW',{w+'w':str(sum(widths)),w+'type':'dxa'})
        borders = ET.SubElement(props,w+'tblBorders')
        for edge in ('top','left','bottom','right','insideH','insideV'):
            ET.SubElement(borders,w+edge,{w+'val':'single',w+'sz':'4',w+'color':'777777'})
        grid = ET.SubElement(tbl,w+'tblGrid')
        for width in widths:
            ET.SubElement(grid,w+'gridCol',{w+'w':str(width)})
        for i, row in enumerate(rows):
            tr = ET.SubElement(tbl,w+'tr')
            for j, (value,width) in enumerate(zip(row,widths)):
                cell = ET.SubElement(tr,w+'tc')
                ET.SubElement(ET.SubElement(cell,w+'tcPr'),w+'tcW',{w+'w':str(width),w+'type':'dxa'})
                paragraph(cell,value,20, i==0 or j==0, not labels or j==0)

    paragraph(body,SCHOOL,24,True,True)
    paragraph(body,TITLE,32,True,True)
    paragraph(body,section['term'],21,False,True)
    table([['课程编码',section['course_code'],'考核班级',section['name'],'应考人数',report['expected']],
           ['课程名称',section['course'],'考试类型',section['assessment'],'实考人数',exam['count']]],
          [1200,2100,1200,2800,1200,1100])
    paragraph(body,'考试成绩分布（卷面）',22,True)
    bands=exam['bands']
    table([['分数段',*[b['range'] for b in bands],'平均分','及格率'],
           ['人数',*[b['count'] for b in bands],score_text(exam['average']),percentage_text(exam['passRate'])],
           ['百分比',*[percentage_text(b['share']) for b in bands],'','']], [1200]*8)
    paragraph(body,'质量分析与改进措施',22,True)
    table(zip(SECTION_LABELS,report['sections']),[2100,7500],True)
    paragraph(body,report['footnote'],18)
    paragraph(body,'任课教师签字：________________　　日期：________________')
    layout=ET.SubElement(body,w+'sectPr')
    ET.SubElement(layout,w+'pgSz',{w+'w':'11906',w+'h':'16838'})
    ET.SubElement(layout,w+'pgMar',{w+k:'1100' for k in ('top','bottom','left','right')})
    with BytesIO() as stream:
        with ZipFile(stream,'w',ZIP_DEFLATED) as archive:
            archive.writestr('[Content_Types].xml','''<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
                <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
                <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
                </Types>''')
            archive.writestr('_rels/.rels','''<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
                </Relationships>''')
            archive.writestr('word/document.xml',ET.tostring(document,encoding='utf-8',xml_declaration=True))
        return stream.getvalue(),name_segment(f"{section['term']}-{section['code']}-{section['course']}-{TITLE}")+'.docx'
