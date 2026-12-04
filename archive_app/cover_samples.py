"""Immutable course document samples, rendered previews and explicit batch replacement."""
import base64
import difflib
import hashlib
import json
import re
import sqlite3
import time
import unicodedata
import uuid
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as E
from zipfile import ZipFile

import pymupdf

from . import imports, material_documents as md, material_fill as fill
from .workspace import packed

W = fill.W
TTL = 86400


def sample_table(number):
    if number not in ('01','08'):
        raise ValueError('此材料不支持应用到其他班级。')
    return 'course_cover_samples' if number=='01' else 'course_exam_samples'


def sample_key(number):
    return '_cover_sample' if number=='01' else '_exam_sample'


def title(number):
    return '试卷封面' if number=='01' else '考场情况记录表'


def sample_values(number,values,version):
    result={'section':values['section'],sample_key(number):version}
    if number=='08':result['expected']=values['expected']
    return result


def expected_cell(tree):
    cells=[]
    for row in tree.iter(W+'tr'):
        columns=row.findall(W+'tc')
        for index,cell in enumerate(columns[:-1]):
            if normalize(''.join(t.text or '' for t in cell.iter(W+'t'))).rstrip('：:')=='应考人数':
                cells.append(columns[index+1])
    if len(cells)!=1:
        raise ValueError('无法唯一定位应考人数填写格，请核对样本文档。')
    return cells[0]


def replace_expected(docx,expected):
    tree=parse(docx);cell=expected_cell(tree)
    old=''.join(t.text or '' for t in cell.iter(W+'t'))
    clean=normalize(old)
    if clean and not re.fullmatch(r'\d+人?',clean):
        raise ValueError('应考人数填写格含有无法识别的内容，请核对样本。')
    if expected and not re.fullmatch(r'\d+',expected):
        raise ValueError('应考人数无效，请先核对班级名册。')
    if clean:
        digit=re.search(r'\d+',old)
        if not digit:raise ValueError('应考人数格式无法识别，请核对样本。')
        fill.patch_text(cell,expected,digit.start(),digit.end())
        new=old[:digit.start()]+expected+old[digit.end():]
    else:
        fill.patch_text(cell,expected);new=expected
    return package(docx,tree),clean,normalize(new)


def count_region(pdf):
    found=[]
    with pymupdf.open(pdf) as document:
        for index,page in enumerate(document):
            for line in pdf_lines(page):
                clean,offsets=mapped(line['text']);hit=re.search('应考人数',clean)
                if not hit:continue
                chars=line['chars'][offsets[hit.start()]:offsets[hit.end()-1]+1]
                end=max(c['bbox'][2] for c in chars);y=line['y']
                strokes=[d['rect'] for d in page.get_drawings()]
                verticals=sorted(set(round(r.x0,2) for r in strokes if r.width<1 and r.y0<y<r.y1 and r.x0>end))
                if len(verticals)<2:continue
                left,right=verticals[:2]
                horizontals=sorted(set(round(r.y0,2) for r in strokes if r.height<1 and r.x0<=left+1 and r.x1>=right-1))
                above=[v for v in horizontals if v<y];below=[v for v in horizontals if v>y]
                if above and below:found.append({'page':index,'left':left,'right':right,'top':max(above),'bottom':min(below)})
    if len(found)!=1:raise ValueError('无法核对应考人数填写格的位置，请核对样本表格边框。')
    return found[0]


def class_region(pdf,metric):
    with pymupdf.open(pdf) as document:
        strokes=[d['rect'] for d in document[metric['page']].get_drawings()]
        verticals=[r.x0 for r in strokes if r.width<1 and r.y0<metric['y']<r.y1]
        left=[x for x in verticals if x<=metric['x0']];right=[x for x in verticals if x>=metric['x1']]
        if not left or not right:raise ValueError('无法定位考试班级填写格，请核对样本表格边框。')
        return {'left':max(left),'right':min(right)}


def inside(char,region,page):
    x0,y0,x1,y1=char['bbox']
    return region and region['page']==page and region['left']<(x0+x1)/2<region['right'] and region['top']<(y0+y1)/2<region['bottom']


def verify_expected(pdf,region,expected):
    with pymupdf.open(pdf) as document:
        lines=[]
        for line in pdf_lines(document[region['page']]):
            chars=[c for c in line['chars'] if inside(c,region,region['page']) and normalize(c['c'])]
            if chars:lines.append(''.join(c['c'] for c in chars))
    if len(lines)>1 or normalize(''.join(lines))!=expected:
        raise ValueError('应考人数超出填写格或发生换行，请核对样本。')


def normalize(value):
    return ''.join(c for c in unicodedata.normalize('NFKC',value) if not c.isspace())


def mapped(value):
    chars, offsets = [], []
    for i,c in enumerate(value):
        for normalized in unicodedata.normalize('NFKC',c):
            if not normalized.isspace():
                chars.append(normalized);offsets.append(i)
    return ''.join(chars),offsets


def parse(payload):
    md.word_content(payload)  # ZIP size/structure checks and namespace registration.
    with ZipFile(BytesIO(payload)) as z:
        return E.fromstring(z.read('word/document.xml'))


def package(payload,tree):
    with ZipFile(BytesIO(payload)) as z:
        original=z.read('word/document.xml')
        xml=E.tostring(tree,encoding='utf-8',xml_declaration=True)
        root=re.search(rb'<(?:\w+:)?document\b[^>]*>',original)
        for declaration in re.findall(rb'xmlns(?::[\w-]+)?="[^"]+"',root[0] if root else b''):
            if declaration.split(b'=',1)[0]+b'=' not in xml:
                xml=xml.replace(b'<w:document',b'<w:document '+declaration,1)
        with BytesIO() as out:
            with ZipFile(out,'w') as target:
                for info in z.infolist():
                    target.writestr(info,xml if info.filename=='word/document.xml' else z.read(info))
            return out.getvalue()


def locate(tree,source_name):
    wanted=normalize(source_name)
    if not wanted:
        raise ValueError('请核对文档中实际显示的源班名。')
    matches=[]
    for p in tree.find(W+'body').iter(W+'p'):
        text=''.join(t.text or '' for t in p.iter(W+'t'))
        clean,offsets=mapped(text)
        for match in re.finditer(re.escape(wanted),clean):
            matches.append((p,text,offsets[match.start()],offsets[match.end()-1]+1))
    if len(matches)!=1:
        raise ValueError('无法唯一定位源班名，请在“文档中的源班名”核对实际文字；没有修改任何班级文件。')
    return matches[0]


def pdf_lines(page):
    groups=[]
    for block in page.get_text('rawdict')['blocks']:
        for line in block.get('lines',[]):
            for span in line['spans']:
                for char in span['chars']:
                    y=char['origin'][1]
                    group=next((g for g in groups if abs(g['y']-y)<.7),None)
                    if group is None:
                        group={'y':y,'chars':[]};groups.append(group)
                    group['chars'].append(char)
    for group in groups:
        group['chars'].sort(key=lambda c:c['bbox'][0])
        group['text']=''.join(c['c'] for c in group['chars'])
    return sorted(groups,key=lambda g:g['y'])


def geometry(pdf,name,count=None):
    wanted=normalize(name);found=[]
    with pymupdf.open(pdf) as document:
        for index,page in enumerate(document):
            lines=pdf_lines(page)
            for group in lines:
                group['chars']=[c for c in group['chars'] if not inside(c,count,index)]
                group['text']=''.join(c['c'] for c in group['chars'])
            for line in lines:
                clean,offsets=mapped(line['text'])
                for hit in re.finditer(re.escape(wanted),clean):
                    letters=line['chars'][offsets[hit.start()]:offsets[hit.end()-1]+1]
                    x0=min(c['bbox'][0] for c in letters);x1=max(c['bbox'][2] for c in letters)
                    ys=[c['bbox'][3] for c in letters]
                    strokes=[]
                    for drawing in page.get_drawings():
                        r=drawing['rect']
                        if r.height<1.5 and line['y']-.5<=r.y0<=max(ys)+3:
                            strokes.append((r.x0,r.x1,r.y0))
                    connected=[s for s in strokes if s[1]>=x0-1 and s[0]<=x1+1]
                    end=max((s[1] for s in connected),default=None)
                    if connected:
                        changed=True
                        while changed:
                            changed=False
                            for s in strokes:
                                if s not in connected and any(s[0]<=a[1]+1.5 and s[1]>=a[0]-1.5 for a in connected):
                                    connected.append(s);changed=True
                        end=max(s[1] for s in connected)
                    outside=[{'text':normalize(g['text']),'y':round(g['y'],2)} for g in lines if g is not line and normalize(g['text'])]
                    found.append({'page':index,'pages':len(document),'x0':x0,'x1':x1,'y':line['y'],
                                  'count_region':count,'end':end,'outside':outside,'page_width':page.rect.width,'page_height':page.rect.height})
    if len(found)!=1:
        raise ValueError('班名在预览中出现换行、截断或重复，请先调整样本中的班名填写区。')
    return found[0]


def render(payload,suffix,folder,stem):
    source=folder/(stem+suffix);source.write_bytes(payload)
    return imports.convert(source,folder,'pdf')


def replace_name(docx,source,target,padding=None):
    tree=parse(docx);p,text,left,right=locate(tree,source)
    old=text[left:right];new=target.strip()
    # Change only unequal spans; keep matching characters, runs and their direct styles.
    for tag,a,b,c,d in reversed(difflib.SequenceMatcher(a=old,b=new,autojunk=False).get_opcodes()):
        if tag=='equal':continue
        begin=left+a
        end=left+b
        fill.patch_text(p,new[c:d],begin,end)
    if padding is not None:
        # Only trim the blank tail of a textual underline. Tab leaders/borders stay intact.
        p,text,left,right=locate(tree,target)
        tail=text[right:]
        if tail.strip() or p.find('.//'+W+'tab') is not None:
            raise ValueError('班名后有固定内容或制表位，无法安全补偿下划线；请先核对样本。')
        if tail:
            fill.patch_text(p,'',right,len(text))
        runs=[r for r in p.iter(W+'r') if any(t.text for t in r.iter(W+'t'))]
        style=runs[-1].find(W+'rPr') if runs else None
        count,spacing=padding
        if count:
            run=E.SubElement(p,W+'r');pr=deepcopy(style) if style is not None else E.Element(W+'rPr')
            for node in list(pr):
                if node.tag==W+'spacing':pr.remove(node)
            E.SubElement(pr,W+'spacing',{W+'val':str(spacing)})
            if pr.find(W+'u') is None:E.SubElement(pr,W+'u',{W+'val':'single'})
            run.append(pr)
            E.SubElement(run,W+'t',{'{http://www.w3.org/XML/1998/namespace}space':'preserve'}).text='\u00a0'*count
    return package(docx,tree)


def native(docx,suffix,folder,stem):
    if suffix=='.docx':return docx
    path=folder/(stem+'.docx');path.write_bytes(docx)
    return imports.convert(path,folder,'doc').read_bytes()


def assert_layout(original,current):
    if original['pages']!=current['pages'] or original['page']!=current['page'] or abs(original['y']-current['y'])>1:
        raise ValueError('班名发生异常换行或分页，已跳过；请扩大样本填写区后重新预览。')
    region=original.get('class_region')
    misplaced=(current['x0']<region['left'] or current['x1']>region['right']) if region else abs(original['x0']-current['x0'])>1
    if misplaced or current['x1']>current['page_width']-20:
        raise ValueError('班名超出原填写区，已跳过。')
    if len(original['outside'])!=len(current['outside']) or any(a['text']!=b['text'] or abs(a['y']-b['y'])>1 for a,b in zip(original['outside'],current['outside'])):
        raise ValueError('样本转换后其他段落位置发生变化，请核对文件格式后重试。')


def generate_sample(model,target,folder,expected=None):
    docx=Path(model['docx']).read_bytes();suffix=model['suffix'];original=model['geometry']
    if model.get('number','01')=='08':
        docx,old,new=replace_expected(docx,expected or '')
        region=original['count_region']
    if target==model['source_name']:
        payload=native(docx,suffix,folder,'result') if model.get('number')=='08' else Path(model['original']).read_bytes()
        pdf=render(payload,suffix,folder,'result')
        assert_layout(original,geometry(pdf,target,original.get('count_region')))
        if model.get('number')=='08':verify_expected(pdf,region,new)
        return payload,pdf
    source_paragraph,source_text,_,source_end=locate(parse(docx),model['source_name'])
    can_pad=(original['end'] is not None and not source_text[source_end:].strip() and
             source_paragraph.find('.//'+W+'tab') is None and source_paragraph.find('.//'+W+'u') is not None)
    candidate=replace_name(docx,model['source_name'],target,(0,0) if can_pad else None)
    payload=native(candidate,suffix,folder,'trial0')
    pdf=render(payload,suffix,folder,'trial0')
    current=geometry(pdf,target,original.get('count_region'));assert_layout(original,current)
    if original['end'] is not None:
        if current['x1']>original['end']+.5:
            raise ValueError('目标班名长于样本下划线填写区，已跳过；请先调整样本。')
        difference=original['end']-(current['end'] if current['end'] is not None else current['x1'])
        if abs(difference)>.5:
            if not can_pad:
                raise ValueError('无法在保留固定横线或制表位的同时替换此班名，请核对样本。')
            # Measure the no-padding result before compensating, without touching font sizes.
            no_pad=replace_name(docx,model['source_name'],target,(0,0))
            payload=native(no_pad,suffix,folder,'base');pdf=render(payload,suffix,folder,'base')
            measured=geometry(pdf,target,original.get('count_region'));assert_layout(original,measured)
            gap=original['end']-(measured['end'] if measured['end'] is not None else measured['x1'])
            if gap<-.5:raise ValueError('目标班名超过样本填写区，已跳过。')
            # Two nonbreaking blanks give sub-point control of the single inter-character
            # advance; spreading a correction over many blanks quantizes the endpoint.
            count=2;spacing=0
            for index in range(3):
                candidate=replace_name(docx,model['source_name'],target,(count,spacing))
                payload=native(candidate,suffix,folder,'pad'+str(index));pdf=render(payload,suffix,folder,'pad'+str(index))
                measured=geometry(pdf,target,original.get('count_region'));assert_layout(original,measured)
                if measured['end'] is None:raise ValueError('无法核对下划线长度，请先调整样本。')
                delta=original['end']-measured['end']
                if abs(delta)<=.5:break
                spacing+=round(delta*20/(count-1))
            else:raise ValueError('无法保持样本下划线长度，已跳过该班，请核对样本。')
    if model.get('number')=='08':verify_expected(pdf,region,new)
    return payload,pdf


def root(ws):
    path=ws.directory/'封面样本预览';path.mkdir(exist_ok=True);return path


def load_preview(ws,token):
    if not re.fullmatch(r'[a-f0-9]{32}',str(token)):
        raise ValueError('无效的封面预览。')
    folder=root(ws)/token
    try:data=json.loads((folder/'preview.json').read_text())
    except (OSError,ValueError):raise ValueError('预览不存在，请重新生成。') from None
    if time.time()-data['created']>TTL:raise ValueError('预览已过期，请重新生成。')
    return folder,data


def active_section(db,section,offering):
    row=db.execute('''SELECT s.*,p.id project_id FROM sections s JOIN projects p ON p.section_id=s.id
        WHERE s.id=? AND s.offering_id=? AND NOT EXISTS(SELECT 1 FROM archive_removed_projects r WHERE r.project_id=p.id)''',(section,offering)).fetchone()
    if not row:raise ValueError('请选择同学期、同课程的有效归档教学班。')
    return dict(row)


def target_state(db,row,number='01'):
    info=md.material_info(db,row['project_id'],number);path=md.path_for(info)
    digest=md.digest(path) if path else ''
    auto=db.execute("SELECT checksum FROM material_autofill WHERE project_id=? AND number=?",(row['project_id'],number)).fetchone()
    history=db.execute("SELECT count(*) FROM material_versions WHERE project_id=? AND number=?",(row['project_id'],number)).fetchone()[0]
    untouched=(bool(auto and auto['checksum']==digest) or (not history and digest==md.digest(md.TEMPLATES/md.MANIFEST[number]['file'])) or
               (not digest and info['current_path'] is None and not history))
    _,values,warnings=fill.context(db,row['id'])
    return {'expected':values['expected'] if number=='08' else '',
            'warnings':[w for w in warnings if '人数' in w or '课表' in w] if number=='08' else [],
            'section':row['id'],'project':row['project_id'],'name':row['name'],'code':row['code'],'status':info['status'],
            'fingerprint':digest,'current_name':path.name if path else '',
            'default':info['status']=='待准备' and untouched}


def sample_model(db,offering,number='01'):
    row=db.execute(f'SELECT * FROM {sample_table(number)} WHERE offering_id=?',(offering,)).fetchone()
    if not row:return None
    record=dict(row);base=Path(record['directory'])
    original=base/record['original_path'];docx=base/record['docx_path']
    details=json.loads(record['geometry_json'])
    if not original.resolve().is_relative_to(base.resolve()) or not docx.resolve().is_relative_to(base.resolve()):
        raise ValueError('课程材料样本路径异常。')
    if md.digest(original)!=record['checksum'] or not docx.is_file() or (details.get('docx_hash') and md.digest(docx)!=details['docx_hash']):
        raise ValueError('课程材料样本缺失或已变化，请重新设置样本。')
    return {'original':str(original),'docx':str(docx),'suffix':original.suffix,'source_name':record['source_name'],
            'geometry':details,'version':record['version'],'number':number}


def preview(ws,data):
    with md.LOCK:
        project=int(data['project']);source_section=int(data['source_section'])
        number=str(data.get('number','01'));table=sample_table(number)
        if data.get('source_mode','current') not in ('current','upload'):
            raise ValueError('请选择有效的材料来源。')
        with ws.connect() as db:
            origin=md.material_info(db,project,number)
            source=active_section(db,source_section,origin['offering_id'])
            old_model=db.execute(f'SELECT version FROM {table} WHERE offering_id=?',(origin['offering_id'],)).fetchone()
            targets=[target_state(db,dict(r),number) for r in db.execute('''SELECT s.*,p.id project_id FROM sections s JOIN projects p ON p.section_id=s.id
                WHERE s.offering_id=? AND s.id<>? AND NOT EXISTS(SELECT 1 FROM archive_removed_projects r WHERE r.project_id=p.id)''',(origin['offering_id'],source_section))]
        if data.get('source_mode','current')=='upload':
            suffix=Path(str(data.get('name',''))).suffix.lower()
            try:payload=base64.b64decode(data['content'],validate=True)
            except (ValueError,KeyError,TypeError):raise ValueError('请上传有效 Word 文件。') from None
            source_hash=''
        else:
            path=md.current_file(ws,source['project_id'],number);payload=path.read_bytes();suffix=path.suffix.lower();source_hash=hashlib.sha256(payload).hexdigest()
        if suffix not in ('.doc','.docx') or not payload or len(payload)>16*1024*1024:
            raise ValueError('请使用不超过 16 MB 的 DOC 或 DOCX 文件。')
        folder=root(ws)/uuid.uuid4().hex;folder.mkdir()
        original=folder/('source'+suffix);original.write_bytes(payload)
        if suffix=='.doc':
            docx=imports.convert(original,folder,'docx')
        else:
            md.word_content(payload);docx=original
        source_name=str(data.get('source_text') or source['name']).strip()
        locate(parse(docx.read_bytes()),source_name)
        source_pdf=imports.convert(original,folder,'pdf')
        model={'original':str(original),'docx':str(docx),'suffix':suffix,'source_name':source_name,'geometry':geometry(source_pdf,source_name,count_region(source_pdf) if number=='08' else None),'number':number}
        if number=='08':
            replace_expected(docx.read_bytes(),'')
            model['geometry']['class_region']=class_region(source_pdf,model['geometry'])
        rows=[]
        for target in sorted(targets,key=lambda r:len(r['name']),reverse=True):
            target_folder=folder/str(target['section']);target_folder.mkdir()
            try:
                generated,pdf=generate_sample(model,target['name'],target_folder,target['expected'])
                word=target_folder/('cover'+suffix);word.write_bytes(generated)
                final_pdf=target_folder/'preview.pdf';final_pdf.write_bytes(pdf.read_bytes())
                rows.append({**target,'ok':True,'word_hash':md.digest(word),'error':''})
            except (ValueError,OSError) as error:
                rows.append({**target,'ok':False,'default':False,'error':str(error)})
        record={'number':number,'created':time.time(),'project':project,'offering':origin['offering_id'],'source_section':source_section,
                'source_project':source['project_id'],'source_hash':source_hash,'source_name':source_name,
                'source_mode':data.get('source_mode','current'),'suffix':suffix,'model':model,
                'source_payload_hash':md.digest(original),'docx_hash':md.digest(docx),
                'old_model_version':old_model[0] if old_model else '', 'rows':rows}
        md.atomic_write(folder/'preview.json',packed(record).encode())
        return {'number':number,'token':folder.name,'source_name':source_name,'rows':rows,'suffix':suffix,
                'focus_ratio':model['geometry']['y']/model['geometry']['page_height'],
                'focus_page':model['geometry']['page']+1}


def save_model(ws,db,data,folder):
    number=data.get('number','01');table=sample_table(number)
    origin=md.legacy_info(db,data['project'],number)
    previous=db.execute(f'SELECT directory FROM {table} WHERE offering_id=?',(data['offering'],)).fetchone()
    base=Path(previous[0]) if previous else Path(origin['directory']).parent/('00 课程封面样本' if number=='01' else '00 课程考场表样本')
    version=uuid.uuid4().hex;destination=base/version
    original=destination/('sample'+data['suffix']);docx=destination/'fillable.docx'
    md.atomic_write(original,Path(data['model']['original']).read_bytes())
    md.atomic_write(docx,Path(data['model']['docx']).read_bytes())
    db.execute(f'''INSERT INTO {table}(offering_id,directory,original_path,docx_path,source_section,source_name,version,checksum,geometry_json)
        VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(offering_id) DO UPDATE SET directory=excluded.directory,original_path=excluded.original_path,
        docx_path=excluded.docx_path,source_section=excluded.source_section,source_name=excluded.source_name,version=excluded.version,
        checksum=excluded.checksum,geometry_json=excluded.geometry_json,created_at=CURRENT_TIMESTAMP''',
        (data['offering'],str(base),str(original.relative_to(base)),str(docx.relative_to(base)),data['source_section'],data['source_name'],version,md.digest(original),packed({**data['model']['geometry'],'docx_hash':md.digest(docx)})))
    return version


def apply(ws,request):
    sections=request.get('sections',[])
    if not isinstance(sections,list) or any(type(x) is not int for x in sections):raise ValueError('请选择目标教学班。')
    sections=sorted(set(sections))
    with md.LOCK:
        folder,data=load_preview(ws,request['token'])
        number=data.get('number','01');table=sample_table(number)
        if (folder/'result.json').is_file():
            old=json.loads((folder/'result.json').read_text())
            if old['sections']!=sections:raise ValueError('该预览已应用，请重新生成预览。')
            return old
        chosen=[r for r in data['rows'] if r['section'] in sections]
        if len(chosen)!=len(sections) or any(not r['ok'] for r in chosen):raise ValueError('所选班级无法安全生成，请核对预览。')
        if md.digest(Path(data['model']['original']))!=data['source_payload_hash'] or md.digest(Path(data['model']['docx']))!=data['docx_hash']:
            raise ValueError('样本已变化，请重新生成预览。')
        if data['source_mode']=='current' and md.digest(md.current_file(ws,data['source_project'],number))!=data['source_hash']:
            raise ValueError(('源封面' if number=='01' else '源考场表')+'已在外部修改，请重新生成预览；班级选择已保留。')
        with ws.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            active_section(db,data['source_section'],data['offering'])
            old=db.execute(f'SELECT version FROM {table} WHERE offering_id=?',(data['offering'],)).fetchone()
            if (old[0] if old else '')!=data['old_model_version']:raise ValueError('课程样本已更新，请重新生成预览。')
            for row in chosen:
                fresh=target_state(db,active_section(db,row['section'],data['offering']),number)
                if any(fresh[k]!=row[k] for k in ('project','name','code','status','fingerprint','current_name','expected','warnings')):
                    raise ValueError('目标文件、状态或班名已变化，请重新生成预览；班级选择已保留。')
                word=folder/str(row['section'])/('cover'+data['suffix'])
                if md.digest(word)!=row['word_hash']:raise ValueError('预览文件已变化，请重新生成。')
            version=save_model(ws,db,data,folder)
        completed=[];failed=[]
        for row in chosen:
            try:
                with ws.connect() as db:
                    fresh=target_state(db,active_section(db,row['section'],data['offering']),number)
                if any(fresh[k]!=row[k] for k in ('name','status','fingerprint','expected','warnings')):
                    raise ValueError('文件或班名刚刚变化，请重新预览。')
                word=folder/str(row['section'])/('cover'+data['suffix'])
                stem=Path(row['current_name']).stem if row['current_name'] else number+'.'+title(number)
                md.save_file(ws,row['project'],number,row['fingerprint'],upload=(stem+data['suffix'],word.read_bytes()),
                             generated=sample_values(number,{'section':row['name'],'expected':row['expected']},version))
                completed.append(row['section'])
            except (ValueError,OSError,sqlite3.Error) as error:
                failed.append({'section':row['section'],'name':row['name'],'error':str(error)})
        result={'sections':sections,'completed':completed,'failed':failed,'sample_saved':True}
        md.atomic_write(folder/'result.json',packed(result).encode())
        return result


def asset(ws,token,section):
    folder,data=load_preview(ws,token)
    if section=='source':return folder/'source.pdf',Path(data['model']['original'])
    if not any(str(r['section'])==str(section) and r['ok'] for r in data['rows']):raise ValueError('预览文件不存在。')
    base=folder/str(section)
    return base/'preview.pdf',base/('cover'+data['suffix'])


def generate_for(db,section,number='01'):
    row=db.execute('SELECT offering_id,name FROM sections WHERE id=?',(section,)).fetchone()
    model=sample_model(db,row['offering_id'],number)
    if not model:return None
    _,values,_=fill.context(db,section)
    with TemporaryDirectory(prefix='course-cover-') as temp:
        payload,_=generate_sample(model,row['name'],Path(temp),values['expected'])
    return payload,model['suffix'],sample_values(number,values,model['version'])
