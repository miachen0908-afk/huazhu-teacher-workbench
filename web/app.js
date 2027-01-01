const $ = (query, parent = document) => parent.querySelector(query);
const $$ = (query, parent = document) => [...parent.querySelectorAll(query)];
function scaleWorkbench(){
  const width=window.innerWidth, height=window.innerHeight;
  const scale=Math.max(1,Math.min(width/1440,height/900,1.6));
  const style=document.documentElement.style;
  style.setProperty('--workbench-scale',String(scale));
  style.setProperty('--workbench-width',width/scale+'px');
  style.setProperty('--workbench-height',height/scale+'px');
}
scaleWorkbench();
window.addEventListener('resize',scaleWorkbench);

const main = $('#main');
const dialog = $('#dialog');
const safe = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const paths = {
  logo:'<rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9m-10 4h6"/>',
  home:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  courses:'<path d="M4 19a2 2 0 0 1 2-2h14M6 3h14v18H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Zm3 5h6m-6 4h4"/>',
  review:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m10 8 5 4-5 4z"/>',
  folder:'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  calendar:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 11h18m-13 4h3"/>',
  download:'<path d="M12 4v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',
  edit:'<path d="m15 4 5 5M4 20l4-1L21 6l-4-4L4 15z"/>',
  upload:'<path d="M12 16V4m-5 5 5-5 5 5M4 15v5h16v-5"/>',
  people:'<path d="M16 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2m18 0v-2a4 4 0 0 0-3-3.9M15.5 3.2a4 4 0 0 1 0 7.6"/><circle cx="9.5" cy="7" r="4"/>',
  check:'<path d="m5 12 4 4L19 6"/><rect x="3" y="3" width="18" height="18" rx="3"/>',
  close:'<path d="m6 6 12 12M18 6 6 18"/>', chevron:'<path d="m9 6 6 6-6 6"/>',
  trash:'<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/>',
  plus:'<path d="M12 5v14M5 12h14"/>', file:'<path d="M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V10zm0 0v7h7M8 14h8m-8 3h6"/>',
};
const icon = name => `<svg viewBox="0 0 24 24" aria-hidden="true">${paths[name] || paths.file}</svg>`;
const nav = {home:['归档工作台','home'],platforms:['资料准备','upload'],courses:['课程管理','courses'],review:['作品评阅','review'],
  grades:['成绩计算','check'],generation:['资料生成','file'],acceptance:['归档验收','folder']};
const archivePages={acceptance:'归档验收清单',templates:'模板库'};
const generationPages={generation:'中间材料生成','academic-entry':'成绩录入粘贴','academic-quality':'课程质量考核分析表'};
const reviewPages={'review-final':'期末作品','review-assignments':'平时作业'};
const gradePages={'grade-attendance':'考勤表','grade-process':'过程性成绩','grade-entry':'成绩录入粘贴'};
const academicPages={'academic-entry':'成绩录入粘贴','academic-quality':'课程考核质量分析'};
const pageAliases={common:'generation',review:'review-final',grades:'grade-attendance',academic:'academic-entry'};
const pageFromHash=hash=>{
  const page=Object.hasOwn(pageAliases,hash)?pageAliases[hash]:hash;
  return [nav,reviewPages,gradePages,generationPages,archivePages,{settings:1,sources:1}].some(pages=>Object.hasOwn(pages,page))?page:'home';
};
const initialHash=location.hash.slice(1);
const state = {page:pageFromHash(initialHash), overview:null, term:'', offering:0, project:0,
  task:0, review:null, reviewRevision:0, group:0, student:0, file:0, section:0, draft:null,
  assignmentSummary:null, assignmentEdits:new Map(), assignmentScores:new Map(), assignmentSaving:false,
  gradeSection:0, gradebook:null, gradeRevision:0, gradeEdits:new Map(), gradeSaving:false};
const option = (value, label, chosen) => `<option value="${safe(value)}" ${String(value)===String(chosen)?'selected':''}>${safe(label)}</option>`;
const btn = (label, action, {className='', glyph='', data='', title=label}={}) => `<button type="button" class="button ${className}" data-action="${action}" ${data} title="${safe(title)}" aria-label="${safe(title)}">${glyph?icon(glyph):''}${safe(label)}</button>`;
const tag = (label, color='') => `<span class="tag ${color}">${safe(label)}</span>`;
const title = (name, desc, buttons='', eyebrow='') => `<div class="page-title"><div>${eyebrow?`<div class="eyebrow">${eyebrow}</div>`:''}<h1>${safe(name)}</h1>${desc?`<p>${safe(desc)}</p>`:''}</div>${buttons?`<div class="actions">${buttons}</div>`:''}</div>`;
const header = (name, detail='', actions='') => `<div class="panel-head"><div><h2>${safe(name)}</h2>${detail?`<p>${safe(detail)}</p>`:''}</div>${actions}</div>`;
const field = (name, label, value='', opts='') => `<label class="label"><span>${safe(label)}</span><input name="${name}" value="${safe(value)}" ${opts}></label>`;
const textArea = (name, label, value='', rows=3, placeholder='') => `<label class="label"><span>${safe(label)}</span><textarea name="${name}" rows="${rows}" placeholder="${safe(placeholder)}">${safe(value)}</textarea></label>`;
const select = (name, label, options) => `<label class="label"><span>${safe(label)}</span><select name="${name}">${options}</select></label>`;
const pathField = (name='path', label='本地文件路径', folder=false,context=null) => {
  const scope=context?` data-kind="${context.kind}" data-section="${context.section||''}" data-term="${safe(context.term||'')}"`:'';
  const picker=btn('选择','pick',{glyph:'folder',data:`data-field="${name}" data-folder="${folder?1:0}"`+scope});
  const downloads=context?btn('打开下载文件夹','raw-open-import',{className:'small',data:scope}):'';
  return `<label class="label"><span>${safe(label)}</span><div class="inline-field"><input name="${name}" placeholder="选择文件或粘贴本地路径">${picker}${downloads}</div></label>`;
};
const rawInput=(kind,section,term='')=>pathField('path','从原始资料选择（也可粘贴其他文件路径）',false,{kind,section,term});
async function importFileInput(values){
  const path=String(values.get('path')||'').trim(),file=values.get('file');
  if(path&&file?.size) throw new Error('请只选择路径或上传文件中的一种。');
  if(path) return {path};
  if(!file?.size||file.size>8*1024*1024) throw new Error('请选择不超过 8 MB 的表格。');
  return {name:file.name,content:await readUpload(file)};
}
const form = (operation, content, submit='保存') => `<form data-form="${operation}"><div class="field-stack">${content}<div class="form-error" role="alert"></div></div><div class="form-actions">${btn('取消','close')}<button class="button primary" type="submit">${safe(submit)}</button></div></form>`;
const empty = message => `<p class="empty">${safe(message)}</p>`;
const termOfferings = () => state.overview.offerings.filter(o=>o.term===state.term);
const offering = () => termOfferings().find(o=>o.id===state.offering) || termOfferings()[0];
const sectionBy = id => state.overview.offerings.flatMap(o=>o.sections.map(s=>({...s,offer:o}))).find(s=>s.id===id);
const natural = value => Number.isFinite(Number(value)) ? String(Math.round(Number(value)*100)/100) : '';
const shortDate = value => value ? new Date(value.replace(' ','T')+'Z').toLocaleString('zh-CN',{hour12:false}) : '';
const isGradeSubpage=page=>Object.hasOwn(gradePages,page);
const isAcademicPage=page=>Object.hasOwn(academicPages,page);
const isGradePage=page=>isGradeSubpage(page)||isAcademicPage(page);
const isReviewPage = page => Object.hasOwn(reviewPages,page);
const reviewPageFor = kind => kind==='平时作业'?'review-assignments':'review-final';
const reviewTasks = () => (offering()?.tasks||[]).filter(task=>task.kind===reviewPages[state.page]);
let toastTimer;

async function api(route, data){
  const response = await fetch(data===undefined ? `/api/${route}` : `/api/actions/${route}`, data===undefined ? {} : {
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || '无法完成操作');
  return result;
}
function message(text, failed=false){
  const element=$('#toast');
  element.textContent=text;
  element.classList.toggle('error',failed);
  element.hidden=false;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>{element.hidden=true;},4200);
}
function showDialog(label, content, large=false, taskForm=false){
  dialog.classList.toggle('large',large);
  dialog.classList.toggle('task-editor',taskForm);
  dialog.setAttribute('aria-label',label);
  dialog.innerHTML=`<div class="dialog-head"><h2>${safe(label)}</h2>${btn('','close',{className:'icon-button',glyph:'close',title:'关闭'})}</div><div class="dialog-body">${content}</div>`;
  if(!dialog.open) dialog.showModal();
  prepareDocuments(dialog);
}
let dashboard={}, archiveReport=null, templateLibrary=[], archiveRevision=0, printingVersion=null;
const archiveSections=()=>termOfferings().flatMap(offer=>offer.sections.map(s=>({...s,offer})));
async function loadDashboard(){
  dashboard=state.term?await api('archive-dashboard',{term:state.term}):{};
}
async function loadArchive(){
  const revision=++archiveRevision;
  const sections=archiveSections();
  if(!sections.some(s=>s.id===state.archiveSection&&s.offer.id===state.offering))state.archiveSection=sections.find(s=>s.offer.id===state.offering)?.id||sections[0]?.id;
  const section=state.archiveSection;
  const [library,view]=await Promise.all([api('archive-templates',{}),
    section?api('archive-view',{section}):null]);
  if(revision!==archiveRevision)return;
  templateLibrary=library;
  archiveReport=view?.report||null;
  if(section)dashboard[section]=view.workflow;
}
function archiveScope(){
  if(!archiveReport)return empty('请先导入学期课表。');
  return `<div class="toolbar archive-scope"><select id="archive-section" aria-label="选择教学班">${archiveSections().map(s=>option(s.id,s.offer.name+' · '+s.code+' '+s.name,state.archiveSection)).join('')}</select>
    ${archiveReport.section.project?'':btn('创建归档项目','archive-new-project',{className:'primary'})}</div>`;
}
function preparationTable(){
  const sections=archiveSections();
  const categories=['学期课表','学生名单','学习通签到','学习通作业成绩','学生作业附件','教务系统成绩录入模板'];
  const selected=sections.find(s=>s.id===state.archiveSection)||sections[0];
  if(!selected)return '';
  state.archiveSection=selected.id;
  const records=dashboard[selected.id]?.sources||[];
  const rows=categories.map(kind=>{
    const source=records.find(r=>r.kind===kind)|| (kind==='学期课表'?state.overview.sources.find(r=>r.kind==='课表'):null);
    const ready=source||kind==='学生名单'&&selected.enrolled;
    const action={'学生名单':'roster','学期课表':'schedule','学习通签到':'attendance-upload','学习通作业成绩':'assignment-import'}[kind]||'source';
    return `<tr><td>${kind}</td><td>${safe(selected.offer.name)}</td><td>${safe(selected.code)}</td><td>${tag(source?.missing?'文件缺失':ready?'已准备':'待处理',source?.missing?'warn':ready?'good':'')}</td><td>${safe(source?.label||'—')}</td><td>${safe(shortDate(source?.imported_at)||'—')}</td><td>${btn('手动导入',action,{className:'small',data:`data-id="${selected.id}" data-kind="${kind}"`})}</td></tr>`;
  }).join('');
  return `<section class="panel">${header('资料清单','',`<select id="preparation-section" aria-label="准备资料的教学班">${sections.map(s=>option(s.id,s.offer.name+' · '+s.code,selected.id)).join('')}</select>`)}
    <div class="table-wrap"><table><thead><tr><th>类别</th><th>课程</th><th>教学班</th><th>状态</th><th>文件</th><th>导入时间</th><th>操作</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
}
function generationPage(){
  const scope=archiveScope();
  if(!archiveReport)return scope;
  const info=archiveReport.section;
  const status=dashboard[info.id]?.grade;
  const tasks=sectionBy(info.id).offer.tasks.filter(t=>t.kind==='期末作品');
  const links=[['05','过程性考核成绩登记表','process'],['05-1','上课点名册','attendance'],
    ['06','平时作业点评表','assignment']];
  const item=number=>archiveReport.rows.find(r=>r.number===number);
  if(item('07').name==='期末作业点评表')links.push(['07','期末作业点评表','appraisal']);
  if(item('11').applicable)links.push(['11','考场情况记录表','exam-record']);
  const rows=links.map(([number,name,kind])=>{
    const choices=kind==='appraisal'&&tasks.length>1?select('final-task','期末任务',tasks.map(t=>option(t.id,t.title)).join('')):'';
    const disabled=kind==='appraisal'&&!tasks.length;
    return `<tr><td>${number}</td><td>${name}${choices}</td><td>${btn('生成中间材料','archive-generate',
      {className:'small',data:`data-kind="${kind}" data-id="${tasks[0]?.id||''}" ${disabled?'disabled':''}`})}</td></tr>`;
  }).join('');
  const generated=archiveReport.rows.filter(r=>['05','05-1','06','06-1','07','11'].includes(r.number)).flatMap(r=>r.files.filter(f=>f.origin.startsWith('本地生成')).map(f=>
    `<tr><td>${r.number}</td><td>${safe(f.name)}</td><td>${safe(shortDate(f.created_at))}</td><td>${btn('打开','archive-preview',{className:'small',data:`data-path="${safe(f.path)}"`})}</td></tr>`)).join('');
  return title(generationPages[state.page],'',btn('前往归档验收','navigate',{data:'data-page="acceptance"'}))+scope+
    `<div class="actions section-gap">${tag(status?.confirmed?'成绩已确认':status?.missing?`缺少 ${status.missing} 人综合成绩`:'待确认成绩',status?.confirmed?'good':'warn')}${btn('核对成绩','navigate',{data:'data-page="grade-entry"'})}${btn('确认当前成绩','archive-grade-confirm',{data:status?.count&&!status.missing?'':'disabled'})}</div>`+
    `<section class="panel section-gap"><table><thead><tr><th>归档编号</th><th>材料</th><th>操作</th></tr></thead><tbody>${rows}</tbody></table></section>
    <section class="panel">${header('中间生成材料')}<table><tbody>${generated}</tbody></table>${generated?'':empty('暂无生成材料。')}</section>`;
}
const archiveNumbers=()=>['01','02','03','04','05','05-1','06','06-1','07','09','10','11'].map(n=>option(n,n)).join('');
const archiveFields={term:'学年学期',department:'开课单位',section:'教学班',course:'课程',teacher:'任课教师',faculty:'学生所在学院',expected:'应考人数'};
function templatePage(){
  return title('模板库','',btn('导入模板','archive-template-add',{className:'primary'}))+archiveScope()+
    `<section class="panel"><div class="table-wrap"><table><thead><tr><th>编号</th><th>名称</th><th>版本</th><th>来源</th><th>考核类型</th><th>必填字段</th><th>日期时间</th><th>操作</th></tr></thead><tbody>
    ${templateLibrary.map(t=>{
      const editable=typeof t.id==='number';
      const data=`data-id="${t.id}"`;
      const edit=editable?`data-action="archive-template-edit" ${data} style="cursor:pointer"`:'';
      const process=editable&&t.file_name.endsWith('.xlsx')&&(t.number==='05'||t.name.includes('过程性考核'));
      const generate=archiveReport?.section.project&&(t.id!=='school-07'||archiveReport.rows.find(r=>r.number==='07').name==='试卷评阅记录表')&&(t.id!=='school-11'||archiveReport.rows.find(r=>r.number==='11').applicable)&&(t.assessment==='全部'||t.assessment===archiveReport.section.assessment);
      return `<tr><td ${edit}>${t.number}</td><td ${edit}>${safe(t.name)}</td><td ${edit}>${safe(t.version)}</td>
        <td ${edit} class="clip" title="${safe(t.source)}">${safe(t.source)}</td><td ${edit}>${safe(t.assessment)}</td>
        <td ${edit}>${t.required_fields.map(f=>archiveFields[f]).join('、')||'—'}</td>
        <td ${edit} title="实际导入时间 ${safe(t.created_at||'')}">${safe(t.displayed_at||'—')}</td>
        <td class="nobr">${btn('预览','archive-template-preview',{className:'small',data})}
        ${generate&&(process||t.number!=='05')?btn('生成',process?'archive-process-select':'archive-template-generate',{className:'small',data}):''}
        ${editable?btn('编辑','archive-template-edit',{className:'small',data})+btn('删除','archive-template-delete',{className:'small',data}):''}</td></tr>`;
    }).join('')}</tbody></table></div></section>`;
}
function editTemplate(id){
  const t=templateLibrary.find(item=>String(item.id)===String(id));
  const inputs=select('number','编号',archiveNumbers().replace(`value="${t.number}"`,`value="${t.number}" selected`))+
    field('name','名称',t.name,'required')+field('version','版本',t.version,'required')+
    field('source','来源',t.source,'required')+field('assessment','适用考核类型',t.assessment)+
    field('displayed_at','日期时间',t.displayed_at.replace(' ','T'),'type="datetime-local" step="1" required');
  showDialog('编辑模板',form('archive-template-edit',`<input type="hidden" name="template" value="${t.id}">
    <div class="form-grid">${inputs}</div><p class="subtle">实际导入时间 ${safe(t.created_at)}</p>
    <div class="toolbar">${Object.entries(archiveFields).map(([key,label])=>`<label><input type="checkbox" name="fields" value="${key}" ${t.required_fields.includes(key)?'checked':''}> ${label}</label>`).join('')}</div>`,'✓ 完成'));

}
function acceptancePage(){
  const scope=archiveScope();
  if(!archiveReport)return scope;
  const {rows,ready,required,completed,history,section}=archiveReport;
  const entry=rows.map(r=>{
    const files=r.files.map((f,index)=>{
      const data=`data-id="${r.number}" data-index="${index}"`;
      return `<div class="file-index"><div><strong>${safe(f.name)}</strong><span class="row-sub">${safe(f.origin)} · ${safe(f.role)} · ${f.printing?'打印':'免打印'}</span></div>
        <span title="${safe(f.issue||'')}">${f.issue?tag(f.issue.startsWith('无法读取：')?'文件不可读':f.issue,'warn'):tag('已审核','good')}</span>
        <div class="actions">${btn(f.role==='正式PDF'?'预览':'打开编辑','archive-preview',{className:'small',data:`data-path="${safe(f.path)}" ${f.current?'':'disabled'}`})}
        ${btn('核对','archive-review',{className:'small',data})}${btn('取消关联','archive-unlink',{className:'small',data})}</div></div>`;
    }).join('');
    return `<tr><td class="nobr">${r.number}</td><td><strong>${safe(r.name)}</strong><span class="row-sub">${r.signature?'须签字或审批':'须审核'} · ${r.files.length} 份</span></td><td>${files}${r.number==='10'&&r.applicable?'<p class="subtle">请单独补充归档材料。作品评阅文件不自动纳入。</p>':''}${r.applicable?r.missing.map(m=>`<p class="archive-alert">${safe(m)}</p>`).join(''):''}</td>
      <td>${tag(r.status,r.status==='已验收'?'good':r.status==='不适用'?'':'warn')}</td>
      <td><div class="actions">${btn(r.files.length?'补充或替换':'补充文件','archive-link',{className:'small',data:`data-id="${r.number}"`})}${btn('配置','archive-rule',{className:'small',data:`data-id="${r.number}"`})}</div></td></tr>`;
  }).join('');
  const actions=section.project?btn('生成预归档草稿','archive-publish',{data:'data-draft="1"'})+
    btn('生成正式归档文件夹','archive-publish',{className:'primary',data:ready?'':'disabled'}):'';
  return title('归档验收清单',`${completed} / ${required} 项通过`,actions)+scope+
    (archiveReport.pending?.length?`<section class="panel panel-body"><strong>待核对材料归属</strong>
      ${archiveReport.pending.map(f=>form('archive-resolve',`<input type="hidden" name="file" value="${f.id??''}"><input type="hidden" name="path" value="${safe(f.path)}"><p>${safe(f.path.split(/[\\/]/).pop())} · 原编号 ${f.number}</p>`+
      select('number','归档材料',option('','请选择')+rows.filter(r=>r.applicable).map(r=>option(r.number,r.number+' '+r.name)).join('')),'确认归属')).join('')}</section>`:'')+
    `<section class="panel section-gap"><div class="table-wrap"><table class="acceptance-table"><thead><tr><th>编号</th><th>材料名称</th><th>关联文件与来源</th><th>验收状态</th><th>操作</th></tr></thead><tbody>${entry}</tbody></table></div></section>
    <section class="panel">${header('归档版本')}<table><tbody>${history.map(v=>`<tr><td>V${v.version} · ${v.draft?'草稿':'正式'}</td><td>${safe(shortDate(v.created_at))}</td><td>${v.manifest.length} 份 · ${safe(v.directory)}</td><td><div class="actions">${btn('打开文件夹','archive-open',{className:'small',data:`data-id="${v.id}"`})}${v.draft?'':btn('打印准备','archive-print',{className:'small',data:`data-id="${v.id}"`})}</div></td></tr>`).join('')}</tbody></table>${history.length?'':empty('尚未生成归档目录。')}</section>`;
}
const archiveCheckbox=(name,label,checked=false)=>`<label><input type="checkbox" name="${name}" ${checked?'checked':''}> ${safe(label)}</label>`;
function archiveDialog(button){
  const {action,id,index,draft}=button.dataset;
  const row=archiveReport?.rows.find(r=>r.number===id);
  const item=row?.files[Number(index)];
  const hidden=(key,value)=>`<input type="hidden" name="${key}" value="${safe(value)}">`;
  const number=hidden('number',id);
  if(action==='archive-template-add')return showDialog('导入模板',form(action,pathField()+select('number','编号',archiveNumbers())+
    field('name','名称','','required')+field('version','版本','','required')+field('assessment','适用考核类型','全部')+
    '<p class="subtle">Word 和 Excel 使用 {{course}}、{{section}} 等占位符，PDF 使用同名文本表单字段。签字、审批和现场记录由教师填写。</p>'+
    Object.entries(archiveFields).map(([key,label])=>`<label><input type="checkbox" name="fields" value="${key}"> ${label} · {{${key}}}</label>`).join(''),'保存模板'));
  if(action==='archive-link'){
    const official={'04':'教务正式成绩单','06-1':'教务质量分析'}[id];
    const files=row.files;
    const replacement=files.length?select('replace','处理方式',
      files.map(f=>option(f.path,'替换 '+f.name)).join('')+option('','新增一份文件')):'';
    return showDialog(files.length?'补充或替换文件':'补充文件',form(action,number+replacement+pathField()+
      select('origin','文件来源',option('教师补充','教师补充')+(official?option(official,official+' PDF（已从教务系统下载）'):''))+
      (files.length?'<p class="subtle">替换后保留原文件，新文件进入待审核状态。</p>':''),'确认关联'));
  }
  if(action==='archive-review')return showDialog('核对文件',form(action,number+hidden('path',item.path)+hidden('current',item.current)+
    `<p>${safe(item.name)} · ${safe(item.origin)}</p>`+archiveCheckbox('approved','已核对内容、来源与教学班',item.approved)+
    (row.signature?archiveCheckbox('signed','已确认签字或审批完整',item.signed):'')+archiveCheckbox('printing','需要打印',item.printing),'保存核对结果'));
  if(action==='archive-rule')return showDialog('材料配置',form(action,number+field('name','归档名称',row.name,'required')+
    select('separator','子编号分隔符',['-','.','_'].map(x=>option(x,'04'+x+'01',row.separator)).join(''))+
    archiveCheckbox('applicable','本班适用',row.applicable)+archiveCheckbox('signature','需要签字或审批',row.signature)+archiveCheckbox('print','新增文件默认打印',row.print)+
    archiveCheckbox('assessmentScope','同步到相同考核类型的教学班'),'保存配置'));
  if(action==='archive-publish'){
    const versions=archiveReport.history.filter(v=>!v.draft);
    return showDialog(draft?'生成预归档草稿':'生成正式归档文件夹',form(action,hidden('draft',draft||'')+
      pathField('path','选择目标目录',true)+(!draft&&versions.length?select('update','生成方式',option('','新建版本')+versions.map(v=>option(v.id,'更新 V'+v.version+'，保留原版本')).join('')):'')+
      `<p>${archiveReport.completed} / ${archiveReport.required} 项已验收。原件和中间文件保留。</p>`,'确认生成'));
  }
  if(action==='archive-print'){
    printingVersion=archiveReport.history.find(v=>v.id===+id);
    return showDialog('打印准备',form(action,hidden('version',id)+printingVersion.manifest.map(f=>`<div class="actions"><label><input type="checkbox" name="selected" value="${safe(f.filename)}" ${f.printing?'checked':''}> ${safe(f.filename)}</label>${btn('打开','archive-open',{className:'small',data:`data-id="${id}" data-filename="${safe(f.filename)}"`})}</div>`).join('')+
      archiveCheckbox('merge','另存合并 PDF（仅合并可读取的 PDF）'),'生成打印清单'),true);
  }
}
async function reload(){
  state.overview=await api('overview');
  if(!state.overview.offerings.some(o=>o.term===state.term)) state.term=state.overview.offerings[0]?.term || '';
  if(!termOfferings().some(o=>o.id===state.offering)) state.offering=termOfferings()[0]?.id || 0;
  if((state.page==='home'&&!state.project)||state.page==='platforms'||state.page==='sources')await loadDashboard();
}
async function loadReview(task=state.task, reset=false){
  const course=offering(), tasks=reviewTasks(), sections=course?.sections||[];
  const assignments=state.page==='review-assignments';
  if(!sections.some(section=>section.id===state.section)){
    state.section=assignments?(sections.find(section=>section.enrolled)||sections[0])?.id||0:0;
  }
  state.task=tasks.some(t=>t.id===task)?task:tasks[0]?.id || 0;
  const revision=++state.reviewRevision;
  const data=assignments?(state.section?await api(`assignments/summary?section=${state.section}`):null):
    state.task?await api(`review?task=${state.task}`):null;
  if(revision!==state.reviewRevision||!isReviewPage(state.page)) return;
  if(assignments){
    state.assignmentSummary=data;
    state.review=null;
    state.group=0;
    state.student=0;
    state.file=0;
    state.draft=null;
    return;
  }
  state.review=data;
  if(reset){
    if(!filmDraft?.dirty&&!filmRequest)filmDraft=null;
    state.file=0;
    state.draft=null;
    const students=data?.students.filter(s=>!state.section||s.section_id===state.section)||[];
    const ids=new Set(students.map(s=>s.id));
    const group=data?.groups.find(g=>!state.section||g.section_id===state.section||g.members.some(m=>ids.has(m.enrollment_id)));
    state.group=group?.id || 0;
    state.student=group?0:students[0]?.id||0;
  }
}
async function navigate(page, {course=0,project=0,gradeSection=0}={}){
  page=pageFromHash(page);
  state.page=page;
  if(course) state.offering=course;
  if(gradeSection) state.gradeSection=gradeSection;
  state.project=project;
  if(isGradePage(page)&&state.archiveSection&&sectionBy(state.archiveSection)?.offer.id===state.offering)state.gradeSection=state.archiveSection;
  if(page==='home'&&project){await api('material-prepare',{project:sectionBy(project).project_id});await reload();}
  if(location.hash.slice(1)!==page) history.replaceState(null,'',`#${page}`);
  if((page==='home'&&!project)||page==='platforms'||page==='sources')await loadDashboard();
  if(page==='platforms'){draw();await loadPlatforms();return;}
  if(Object.hasOwn(archivePages,page)||page==='generation')await loadArchive();
  if(isReviewPage(page)) await loadReview(state.task,true);
  if(isGradePage(page)){
    await reload();
    if(state.page!==page) return;
    await loadGrades();
  }else draw();
  window.scrollTo(0,0);
}
function draw(){
  const navButton=(key,label,glyph,active=state.page===key,parent=false)=>`<button type="button" data-action="navigate" data-page="${key}" class="${active?'active':''}" ${state.page===key&&!parent?'aria-current="page"':''} title="${label}" aria-label="${label}">${glyph?icon(glyph):''}<span>${label}</span></button>`;
  const groups={review:reviewPages,grades:gradePages,generation:generationPages,acceptance:archivePages,
    platforms:{platforms:'资料与同步',sources:'本地资料'}};
  const active=Object.keys(groups).find(key=>Object.hasOwn(groups[key],state.page))||state.page;
  const navigation=Object.entries(nav).map(([key,[label]])=>navButton(
    groups[key]?Object.keys(groups[key])[0]:key,label,'',key===active)).join('');
  $('#sidebar').innerHTML=`<div class="brand"><img class="logo" src="/brand.png" alt=""><div class="brand-info"><strong>华珠教师归档助手</strong><small>${safe(appSettings?.version?'V'+appSettings.version:'本地版')}</small></div></div><nav class="nav" aria-label="主要导航">${navigation}</nav>${navButton('settings',appSettings?.release?.newer?'设置 · 有更新':'设置','')}`;
  const terms=[...new Set(state.overview.offerings.map(o=>o.term))];
  const sub=groups[active]?Object.entries(groups[active]).map(([key,label])=>navButton(key,label,'')).join(''):'';
  $('#topbar').innerHTML=`<div class="subnav">${sub||`<strong>${nav[active]?.[0]||'设置'}${state.project?' / 归档详情':''}</strong>`}</div>${terms.length?`<label class="top-term">${icon('calendar')}<select id="term" aria-label="切换学期">${terms.map(term=>option(term,term,state.term)).join('')}</select></label>`:''}`;
  main.className=state.page==='review-final'?'review-page':'';
  const pages={generation:generationPage,acceptance:acceptancePage,templates:templatePage,home:state.project?projectPage:homePage,courses:coursesPage,sources:sourcesPage,platforms:platformsPage,settings:settingsPage,
    'academic-entry':academicPage,'academic-quality':academicQualityPage,
    'review-final':reviewPage,'review-assignments':assignmentsPage};
  main.innerHTML=isGradeSubpage(state.page)?gradesPage():pages[state.page]();
  if(state.page==='review-final' && state.review) refreshScoreWords(true);
  prepareDocuments(main);
  const selected = $('.queue .list-button.active');
  if(selected){
    const queue = selected.closest('.queue');
    const bounds = selected.getBoundingClientRect(), panel = queue.getBoundingClientRect();
    if(bounds.top < panel.top || bounds.bottom > panel.bottom) queue.scrollTop += bounds.top - panel.top - 35;
  }
}
function progress(section){
  const value=section.required?Math.round(section.completed/section.required*100):0;
  return `<div class="progress" title="${section.present} 项已有文件，${section.completed} 项已完成或已归档"><div class="progress-bar" aria-hidden="true"><span style="width:${value}%"></span></div><span>${section.completed}/${section.required}</span></div>`;
}
function homePage(){
  const sections=archiveSections();
  const stages=['资料准备','课程管理','作品评阅','成绩计算','资料生成','归档验收'];
  const routes=['platforms','courses','review-final','grade-attendance','generation','acceptance'];
  const body=sections.map(s=>{
    const progress=dashboard[s.id];
    const nodes=routes.map((page,i)=>{
      const status=progress?.stages[i]||'待处理';
      return `<td><button type="button" class="workflow-node" data-action="workflow" data-id="${s.id}" data-page="${page}" aria-label="${stages[i]} ${status}">${tag(status,{'已完成':'good','存在异常':'warn','进行中':'info'}[status]||'')}</button></td>`;
    }).join('');
    return `<tr><td><strong>${safe(s.offer.name)}</strong><span class="row-sub">${safe(s.code+' · '+s.name)}</span></td>${nodes}
      <td>${progress?.error?tag(progress.error,'warn'):`${progress?.completed||0}/${progress?.required||11} 项`}</td>
      <td>${btn(s.project_id?'归档详情':'创建项目',s.project_id?'project-view':'project-create',{className:'small',data:`data-id="${s.id}"`})}</td></tr>`;
  }).join('');
  return title('归档工作台','',btn('导入学期课表','schedule')+btn('新增项目','project-add',{className:'primary'})+btn('删除项目','project-remove',{data:sections.some(s=>s.project_id)?'':'disabled'}))+
    `<section class="panel"><div class="table-wrap"><table class="matrix"><thead><tr><th>课程与教学班</th>${stages.map(stage=>`<th>${stage}</th>`).join('')}<th>材料进度</th><th>项目</th></tr></thead><tbody>${body}</tbody></table></div>${body?'':empty('请先导入学期课表。')}</section>
    <div class="actions">${btn('打开归档总目录','open-archive')}${btn('更改归档位置','archive-location')}<span class="subtle">${safe(state.overview.directory)}</span></div>`;
}
function projectAddDialog(courseId=offering()?.id){
  const courses=termOfferings(),course=courses.find(c=>c.id===Number(courseId))||courses[0];
  if(!course) return showDialog('新增归档项目',empty('请先在课程管理中导入课程，再新增教学班归档项目。'));
  const sections=course.sections.filter(s=>!s.project_id),chosen=sections[0]?.id||'new';
  showDialog('新增归档项目',form('project-add',
    `<label class="label"><span>课程</span><select name="offering" id="project-offering">${courses.map(c=>option(c.id,`${c.name} · ${c.code}`,course.id)).join('')}</select></label>`+
    `<label class="label"><span>教学班</span><select name="section" id="project-section">${sections.map(s=>option(s.id,`${s.code} · ${s.name}`,chosen)).join('')}${option('new','新建教学班',chosen)}</select></label>`+
    `<div id="project-new-section" ${chosen==='new'?'':'hidden'}>${field('code','教学班号','','maxlength="80"')}${field('name','教学班全称','','maxlength="200"')}${field('expected','教学班人数（可选）','','type="number" min="0" max="10000" step="1"')}</div>`,'新增项目'));
  projectSectionFields();
}
function projectSectionFields(){
  const wrapper=$('#project-new-section',dialog);
  if(!wrapper) return;
  const creating=$('#project-section',dialog).value==='new';
  wrapper.hidden=!creating;
  for(const input of $$('input',wrapper)){input.disabled=!creating;input.required=creating&&input.name!=='expected';}
}
function projectRemoveDialog(){
  const sections=termOfferings().flatMap(course=>course.sections.filter(s=>s.project_id).map(s=>({...s,course})));
  if(!sections.length) return;
  showDialog('删除归档项目',form('project-remove',
    select('project','选择要删除的项目',sections.map(s=>option(s.project_id,`${s.course.name} · ${s.code} · ${s.name}`)).join(''))+
    '<p class="subtle">从工作台移除此项目，保留课程、学生和归档文件。之后可通过“新增”选择该教学班恢复项目。</p>','删除项目'));
}
function archiveLocationDialog(){
  const current=state.overview.directory;
  showDialog('更改归档位置',form('archive-location',`<p class="subtle archive-path">当前归档总目录 ${safe(current)}</p>
    ${pathField('path','新的归档总目录',true)}
    ${select('mode','已有归档项目',option('new','已有项目留在原处')+option('copy','复制已有项目到新位置并切换'))}
    <p class="subtle">新项目将放在所选目录下，按学期、课程和教学班组织。复制方式会保留原目录及文件，遇到同名项目时请改选位置。</p>`,
    '保存归档位置'));
}
function projectPage(){
  const s=sectionBy(state.project);
  if(!s) return homePage();
  return title(s.name,`${s.offer.name} · 教学班 ${s.code}`,btn('返回工作台','home')+btn('归档验收','workflow',{data:`data-id="${s.id}" data-page="acceptance"`})+btn('评阅本班' ,'review-section',{glyph:'review',data:`data-id="${s.id}"`})+btn('计算成绩','grade-section',{glyph:'check',data:`data-id="${s.id}"`})+btn('打开文件位置','open-project',{className:'primary',glyph:'folder',data:`data-project="${s.project_id}"`}),`${icon('folder')}班级归档`)+
    `<div class="panel"><div class="panel-body details-grid"><div><span>正式归档</span>${progress(s)}</div><div><span>已有文件的材料</span><b>${s.present} 项</b></div><div><span>名单核对</span><b>${s.enrolled}${s.expected===null?'':` / ${s.expected}`} 人</b></div><div><span>期末已评分</span><b>${s.graded} 人</b></div></div></div>`+
    `<section class="panel">${header('原项目材料','点击当前文件在 Office/WPS 中编辑，保存后刷新进度并确认材料状态。',btn('刷新进度','refresh-project',{className:'small'}))}<div class="table-wrap"><table><thead><tr><th>材料名称</th><th>当前文件</th><th>状态</th><th>操作</th></tr></thead><tbody>${s.materials.map(item=>materialRow(s,item)).join('')}</tbody></table></div></section><p class="subtle" title="${safe(s.directory)}">${safe(s.directory)}</p>`;
}
function materialRow(section,item){
  const data=`data-project="${section.project_id}" data-id="${item.number}"`;
  const operation=(name,action,glyph,disabled=false)=>btn('',action,{className:'icon-button material-icon',glyph,title:name,data:data+(disabled?' disabled':'')});
  return `<tr><td><span class="row-title">${safe(item.number+' '+item.title)}</span>${item.shared?`<span class="row-sub">${tag('课程共用','info')}</span>`:''}${item.note?`<span class="row-sub">${safe(item.note)}</span>`:''}</td>
    <td>${item.current?`<button type="button" class="material-filename" data-action="material-open" ${data}>${safe(item.current)}</button>${['01','08'].includes(item.number)?`<div class="actions section-gap">${btn('应用到其他班级','cover-copy',{className:'small',data})}</div>`:''}`:item.needsChoice?btn('选择课程共用文件','material-choose',{className:'small',data}):'—'}</td>
    <td><button type="button" class="material-status" data-action="material" ${data} aria-label="调整${safe(item.title)}状态">${tag(item.effective,item.missing?'warn':['已完成','已归档'].includes(item.effective)?'good':'')}</button>${item.missing?`<span class="row-sub">${item.needsChoice?'请先选择共用版本':'当前文件缺失'}</span>`:''}</td>
    <td><div class="actions material-actions">${operation('上传','material-upload','upload')}${operation('下载当前文件','material-download','download',!item.current||item.missing)}${operation('打开文件位置','open-project','folder')}${operation('用 Word/WPS 打开','material-open','edit',!item.current||item.missing)}</div></td></tr>`;
}
const materialUrl=(project,number)=>`materials/${project}/${number}`;
async function refreshMaterialProject(){
  if(state.page==='acceptance'&&!dialog.open&&archiveReport){
    try{
      const section=state.archiveSection;
      const report=await api('archive-checklist',{section});
      if(state.page==='acceptance'&&section===state.archiveSection&&!dialog.open&&report.signature!==archiveReport.signature){
        archiveReport=report;
        draw();
      }
    }catch(error){message(error.message,true);}
    return;
  }
  if(state.page!=='home'||!state.project||dialog.open) return;
  try{await reload();draw();}catch(error){message(error.message,true);}
}
let coverDraft=null,coverPreview=null,coverBusy=false;
function coverSourceDialog(project,number='01',sourceSection=0){
  const title=number==='08'?'考场情况记录表':'封面';
  const section=state.overview.offerings.flatMap(c=>c.sections).find(s=>s.project_id===project);
  const course=state.overview.offerings.find(c=>c.sections.some(s=>s.project_id===project));
  if(!course) throw new Error('找不到该课程。');
  const sources=course.sections.filter(s=>s.project_id),chosen=sources.find(s=>s.id===sourceSection)||section;
  coverDraft={project,number,source_section:chosen.id,source_mode:'current',source_text:chosen.name};
  showDialog(`应用${title}到其他班级`,form('cover-copy-preview',
    `<p class="subtle">请先在 Word/WPS 中保存调整好的${title}。沿用它的排版和课程信息，${number==='08'?'替换班名，并按目标班名单更新应考人数':'只替换目标班名'}，保存为本课程后续使用的样本。</p>`+
    select('source_section','源班级',sources.map(s=>option(s.id,s.code+' · '+s.name,chosen.id)).join(''))+
    select('source_mode',title+'来源',option('current','使用源班级当前文件')+option('upload','上传调整好的'+title))+
    `<label class="label" id="cover-upload" hidden><span>DOC 或 DOCX ${title}（最大 16 MB）</span><input type="file" name="file" accept=".doc,.docx"></label>`+
    field('source_text','文档中的源班名（可核对）',chosen.name,'required')+
    '<p class="subtle">若文档内使用了简称，请填写实际显示的班名。样本仅用于本学期、本课程。</p>','生成预览'),true);
}
function coverPreviewView(result,selected=null){
  coverPreview=result;
  const title=result.number==='08'?'考场情况记录表':'封面';
  const rows=result.rows.map(r=>`<tr><td><input type="checkbox" name="sections" value="${r.section}" aria-label="选择${safe(r.name)}" ${r.ok?'':'disabled'} ${r.ok&&(selected?selected.has(r.section):r.default)?'checked':''}></td><td><strong>${safe(r.name)}</strong><span class="row-sub">${safe(r.code)} · ${safe(r.status)}</span>${!r.default&&r.ok?'<span class="row-sub material-warning">已有编辑或确认状态，勾选后将覆盖并恢复待准备。</span>':''}${result.number==='08'?`<span class="row-sub">应考人数：${safe(r.expected||'待核对')}${r.warnings.length?' · '+safe(r.warnings.join(' ')):''}</span>`:''}${r.error?`<span class="row-sub material-warning">需核对 · ${safe(r.error)}</span>`:''}</td></tr>`).join('');
  const available=result.rows.filter(r=>r.ok);
  const selectedPreview=available[0]?.section||'source';
  const choices=available.map(r=>option(r.section,r.name,selectedPreview)).join('')+option('source','源'+title,selectedPreview);
  showDialog(`核对${title}批量覆盖`,`<form data-form="cover-copy-apply"><p class="subtle">${result.number==='08'?'替换班名并更新应考人数':'只替换班名'}，其他内容沿用样本。旧文件保留为历史；覆盖后为待准备。未勾选时仅保存课程样本。预览优先展示最长的可用班名。</p>
    <div class="cover-preview-grid"><div class="table-wrap"><table><thead><tr><th>选择</th><th>同课程目标班级</th></tr></thead><tbody>${rows}</tbody></table>${rows?'':empty('本课程暂无其他归档教学班，可先保存样本供后续使用。')}</div>
    <div><label class="label"><span>预览文件</span><select id="cover-preview-section">${choices}</select></label><div class="document-view cover-preview-paper" data-cover-focus="${coverPreview.focus_ratio||.6}" data-initial-page="${coverPreview.focus_page||1}" data-document="/api/cover-previews/${result.token}/${selectedPreview}" data-title="材料预览"><p class="empty">正在加载预览…</p></div></div></div>
    <div class="form-error" role="alert"></div><div class="form-actions">${btn('重新生成预览','cover-copy-reload')}${btn('取消','close')}<button class="button primary" type="submit">保存样本并覆盖所选班级</button></div></form>`,true);
}
async function reloadCoverPreview(){
  const selected=new Set($$('#dialog input[name="sections"]:checked').map(c=>+c.value));
  coverBusy=true;
  try{coverPreviewView(await api('cover-copy-preview',coverDraft),selected);}finally{coverBusy=false;}
}
let materialBatchDraft=null;
let materialBatchSaving=false;
async function materialBatchDialog(course){
  const result=await api(`material-batch?offering=${course}`);
  materialBatchDraft=result;
  const modes={new:'将创建并填写',update:'待填写',unchanged:'无需更新',protected:'保留原文件，需核对'};
  const rowHtml=result.rows.map(row=>{
    const available=row.files.some(f=>['new','update'].includes(f.mode));
    const fields=row.files.map(f=>`<details class="material-batch-diff"><summary>${f.number==='01'?'试卷封面':'考场情况记录表'} · ${modes[f.mode]}</summary>${f.reason?`<p class="subtle">${safe(f.reason)}</p>`:''}${f.changes.length?`<table><thead><tr><th>字段</th><th>原填写值</th><th>将填写为</th></tr></thead><tbody>${f.changes.map(v=>`<tr><td>${safe(v.label)}</td><td>${safe(v.before||'—')}</td><td>${safe(v.after||'留空')}</td></tr>`).join('')}</tbody></table>`:''}</details>`).join('');
    return `<tr><td><input type="checkbox" name="sections" value="${row.section}" aria-label="选择${safe(row.name)}" ${available?(row.files.some(f=>f.requiresConfirmation)?'':'checked'):'disabled'}></td><td><strong>${safe(row.name)}</strong><span class="row-sub">${safe(row.code)}</span>${row.warnings.map(w=>`<span class="row-sub material-warning">${safe(w)}</span>`).join('')}</td><td>${fields}</td></tr>`;
  }).join('');
  const hasWork=result.rows.some(row=>row.files.some(f=>['new','update'].includes(f.mode)));
  showDialog('批量填写班级材料',`<form data-form="material-batch"><p class="subtle">${safe(result.course.term+' · '+result.course.name)}。已设置课程样本时，封面只替换班名，考场表替换班名和应考人数；没有样本时按已知信息填写。生成后保持待准备，已有编辑或上传内容会保留。</p><div class="table-wrap"><table><thead><tr><th>选择</th><th>教学班及识别提示</th><th>拟填写内容（展开核对）</th></tr></thead><tbody>${rowHtml}</tbody></table></div>${result.rows.length?'':empty('暂无可填写的教学班。')}<div class="form-error" role="alert"></div><div class="form-actions">${btn('重新识别','material-batch',{data:`data-id="${course}"`})}${btn('取消','close')}<button type="submit" class="button primary" ${hasWork?'':'disabled'}>确认并填写所选班级</button></div></form>`,true);
}
async function materialChoiceDialog(project,number){
  const record=await api(materialUrl(project,number));
  if(!record.needsChoice){await reload();draw();return message('课程共用文件已确定');}
  if(!record.candidates.length) return showDialog('选择课程共用文件',empty('原有候选文件已不存在，请关闭后上传课程共用文件。'));
  showDialog('选择课程共用文件',form('material-shared-choose',`<input type="hidden" name="project" value="${project}"><input type="hidden" name="number" value="${number}"><input type="hidden" name="revision" value="${record.choiceRevision}"><p>${safe(record.title)}</p><p class="subtle">本课程各班已有不同版本，请选择一份作为课程共用文件。各版本均保留为历史。以后所有教学班都使用所选文件。</p>${select('source_project','共用文件来源',record.candidates.map(c=>option(c.project,c.label+' · '+c.name)).join(''))}<div class="actions">${record.candidates.map(c=>`<a class="button small" href="/api/material-legacy/${c.project}/${number}?download=1">下载核对 ${safe(c.label)}</a>`).join('')}</div>`,'确定共用版本'),true);
}
let platformData=null, platformPoll, platformLoading=false;
async function loadPlatforms(){
  clearTimeout(platformPoll);
  if(platformLoading) return;
  platformLoading=true;
  try{
    const result=await api('platforms');
    if(state.page==='platforms'){
      const changed=JSON.stringify(platformData)!==JSON.stringify(result);
      platformData=result;
      if(changed&&!dialog.open) draw();
    }
  }catch(error){message(error.message,true);}
  finally{
    platformLoading=false;
    if(state.page==='platforms') platformPoll=setTimeout(loadPlatforms,2500);
  }
}
function platformsPage(){
  const intro=title('资料准备','',btn('导入课表','schedule')+btn('登记本地资料','source'))+preparationTable();
  if(!platformData) return intro+empty('正在读取平台连接…');
  const actions={connect:'连接平台',relogin:'重新登录',inspect:'读取当前页面', 'confirm-login':'我已完成登录',disconnect:'断开连接',...Object.assign({},...Object.values(platformData.exports||{}))};
  return intro+`<div class="callout small">首次使用先连接平台，在浏览器中完成登录及验证，再点击「我已完成登录」。选择下方导出项目后，系统自动操作并保存原始文件。下载结果可在本页领取，再通过原有导入入口预览核对。</div>
    <div class="platform-connections">${platformData.connections.map(connection=>{
      const key=connection.platform;
      const busy=platformData.tasks.some(task=>task.platform===key&&['queued','running'].includes(task.status));
      return `<section class="panel">${header(connection.name,connection.statusLabel)}
        <div class="panel-body field-stack"><p class="subtle">账号备注 ${safe(connection.account_label||'待教师填写')}<br>
        最近操作 ${safe(shortDate(connection.last_inspected)||'尚无记录')}<br>已记录下载 ${connection.downloads} 份<br>
        自动化浏览器 ${safe(connection.browser_actual?.name?connection.browser_actual.name+' '+connection.browser_actual.version:({auto:'自动选择',chromium:'Chromium',chrome:'Google Chrome',msedge:'Microsoft Edge'}[connection.browser_mode||'auto']))}</p>
        <p class="subtle platform-entry">${safe(connection.entry_url)}</p>
        <div class="actions">${Object.entries(actions).filter(([action])=>!action.startsWith('export-')).map(([action,label])=>btn(label,'platform-run',{
          className:action==='connect'?'primary':'small',data:`data-platform="${key}" data-operation="${action}" ${busy?'disabled':''}`
        })).join('')}</div><div class="actions">
        ${btn('连接设置','platform-settings',{className:'small',data:`data-platform="${key}" ${busy?'disabled':''}`})}
        ${btn('打开下载文件夹','platform-downloads',{className:'small',data:`data-platform="${key}"`})}</div>
        <hr><div class="actions">${Object.entries(platformData.exports?.[key]||{}).map(([action,label])=>btn(label,'platform-export',{
          glyph:'download',className:'primary',data:`data-platform="${key}" data-operation="${action}" ${busy?'disabled':''}`
        })).join('')}</div>${key==='chaoxing'?'<p class="subtle">考勤导出按整门课程生成统计 ZIP 包。入口为统计 → 学情统计 → 一键导出，生成后从下载中心下载。</p>':''}</div></section>`;
    }).join('')}</div>
    <section class="panel">${header('导出任务及运行日志','遇到登录或验证码时，请在浏览器完成后继续任务。取消会保留已经下载的文件。')}
    <div class="table-wrap"><table><thead><tr><th>平台与操作</th><th>状态</th><th>结果与日志</th><th>操作</th></tr></thead><tbody>
    ${platformData.tasks.map(task=>`<tr><td>${safe(platformData.connections.find(c=>c.platform===task.platform)?.name)}<span class="row-sub">${safe(actions[task.action])}</span></td>
    <td>${tag(task.statusLabel,task.status==='failed'||task.status==='completed_with_errors'?'warn':task.status==='completed'?'good':'info')}<span class="row-sub">${task.progress}%</span></td>
    <td><p>${safe(task.message)}</p><details><summary>查看日志及页面结构</summary>
    ${task.logs.map(log=>`<p class="subtle">${safe(shortDate(log.created_at))} ${safe(log.message)}</p>`).join('')}
    <pre class="platform-snapshot">${safe(JSON.stringify(JSON.parse(task.snapshot),null,2))}</pre></details></td>
    <td>${['failed','cancelled','completed_with_errors','awaiting_user'].includes(task.status)?btn(task.status==='awaiting_user'?'继续':'重试','platform-run',{className:'small',data:`data-platform="${task.platform}" data-operation="${task.action}" data-task-id="${task.id}"`}):''}
    ${['queued','running','awaiting_user'].includes(task.status)?btn('取消','platform-cancel',{className:'small',data:`data-id="${task.id}"`}):''}</td></tr>`).join('')}
    </tbody></table></div>${platformData.tasks.length?'':empty('选择平台及导出项目开始。')}</section>`+
    `<section class="panel">${header('已下载原始文件','原文件在本机保存，下载和校验均不会自动覆盖名单或成绩。')}
    <div class="panel-body">${btn('整理已有下载','raw-organize',{glyph:'folder'})}</div>
    <div class="table-wrap"><table><thead><tr><th>文件</th><th>归属与保存位置</th><th>时间</th><th>操作</th></tr></thead><tbody>
    ${(platformData.downloads||[]).map(file=>`<tr><td>${safe(file.original_name)}<span class="row-sub">${safe(file.kind||'待核对')}</span></td><td>${safe(file.section||'待确认归属')}<span class="row-sub">${safe(file.archiveNote||'待整理')}</span>${(file.locations||[]).map(l=>`<span class="row-sub">${safe(l.path)}${l.exists?'':'（文件缺失）'}</span>`).join('')}</td><td>${safe(shortDate(file.created_at))}</td><td><div class="actions">${btn('下载文件','platform-file',{className:'small',glyph:'download',data:`data-id="${file.id}"`})}${btn('打开文件位置','raw-open',{className:'small',glyph:'folder',data:`data-id="${file.id}"`})}${file.archiveStatus==='pending'&&file.kind!=='待核对'?btn('重试归档','raw-retry',{className:'small',data:`data-id="${file.id}"`}):''}${['archived','course_package'].includes(file.archiveStatus)?'':btn('核对归属并归档','raw-assign',{className:'small',data:`data-id="${file.id}"`})}</div></td></tr>`).join('')}
    </tbody></table></div>${platformData.downloads?.length?'':empty('完成导出后，原文件显示在这里。')}</section>`;
}
function platformExportDialog(platform,operation,courseId=state.offering){
  const label=platformData.exports?.[platform]?.[operation];
  if(!label) throw new Error('服务尚未更新，请重启工作台后刷新。');
  const academic=platform==='academic', attendance=platform==='chaoxing'&&operation==='export-attendance';
  const courses=state.overview.offerings;
  const course=courses.find(c=>c.id===courseId)||courses[0];
  if(!academic&&!course) return showDialog(label,empty('请先导入教学任务或课表，建立课程与教学班后再导出学习通资料。'));
  const content=`<input type="hidden" name="platform" value="${platform}"><input type="hidden" name="operation" value="${operation}">`+
    (academic?field('term','学年学期（留空使用教务当前学期）',state.term,'maxlength="100" placeholder="2026-2027学年第一学期"'):
    `<label class="label"><span>本地课程与学期</span><select id="platform-export-course">${courses.map(c=>option(c.id,c.term+' · '+c.name,course.id)).join('')}</select></label>`+
    `<input type="hidden" name="term" value="${safe(course.term)}"><input type="hidden" name="offering" value="${course.id}">`+field('course','学习通课程名称（请与平台核对）',course.name,'required maxlength="200"')+
    (attendance?'<p class="subtle">整门课程只导出一次统计压缩包，包含课程统计资料。系统将通过“统计 → 学情统计 → 一键导出”生成，并到下载中心下载本次 ZIP 文件。请解压后选择考勤表导入。</p><label><input type="checkbox" name="confirmed" required> 已核对学习通课程与学期</label>':
    `<fieldset class="field-stack"><legend>导出教学班</legend>${course.sections.map(s=>`<label><input type="checkbox" name="sections" value="${s.id}" checked> ${safe(s.name)} · ${safe(s.code)}</label>`).join('')}</fieldset>`+
    `<label><input type="checkbox" name="confirmed" required> 已核对学习通课程及班号与所选教学班对应</label>`))+
    '<p class="subtle">此操作只读取和导出资料。任务运行时请保持平台浏览器开启。文件保存后先校验，仍由你在相应导入入口确认保存。</p>';
  showDialog(label,form('platform-export',content,'开始导出'));
}
function coursesPage(){
  const courses=termOfferings();
  const course=offering();
  if(!course) return title('课程管理','导入课表后，按课程设置考核要求和评分标准。',btn('导入课表','schedule',{className:'primary',glyph:'upload'}))+`<section class="panel">${empty('暂无课程')}</section>`;
  const plan=course.plan;
  const weight=(value)=>value===null||value===undefined?'待确认':`${natural(value)}%`;
  return title('课程管理','维护教学班、学生名单、考核方案和评分标准。',btn('导入课表','schedule',{glyph:'upload'}))+
    `<div class="course-layout"><section class="panel">${header('本学期课程')}<div>${courses.map(o=>`<button class="list-button ${o.id===course.id?'active':''}" data-action="choose-course" data-id="${o.id}"><span><strong>${safe(o.name)}</strong><small>${safe(o.code)} · ${o.sections.length} 个教学班</small></span>${icon('chevron')}</button>`).join('')}</div></section><div>`+
    `<section class="panel">${header(course.name,`${course.code} · ${[course.teacher,course.department,course.assessment].filter(Boolean).join(' · ')}`,`<div class="actions">${btn('批量填写班级材料','material-batch',{className:'small',glyph:'file',data:`data-id="${course.id}"`})}${btn('去评阅','review-course',{className:'small',glyph:'review',data:`data-id="${course.id}"`})}</div>`)}<div class="table-wrap"><table><thead><tr><th>教学班</th><th>实际 / 课表</th><th>操作</th></tr></thead><tbody>${course.sections.map(s=>`<tr><td><span class="row-title">${safe(s.code)}</span><span class="row-sub">${safe(s.name)}</span></td><td>${s.enrolled} / ${s.expected??'—'}${s.rosterCheckedAt?'<span class="row-sub">核对通过</span>':s.expected!==null && s.enrolled!==s.expected?'<span class="row-sub">待核对</span>':''}</td><td><div class="actions">${btn('管理名单','roster-show',{className:'small',data:`data-id="${s.id}"`})}${btn('覆盖导入','roster',{className:'small',data:`data-id="${s.id}"`})}${btn('计算成绩','grade-section',{className:'small',data:`data-id="${s.id}"`})}</div></td></tr>`).join('')}</tbody></table></div></section>`+
    `<section class="panel">${header('课程考核方案',plan.method || '待设置考核方式',btn('编辑方案','plan',{className:'small'}))}<div class="panel-body"><div class="details-grid"><div><span>过程成绩</span><b>${weight(plan.process)}</b></div><div><span>期末成绩</span><b>${weight(plan.final)}</b></div><div><span>考勤 / 作业 / 课堂表现</span><b>${[plan.attendance,plan.assignments,plan.participation].map(weight).join(' / ')}</b></div><div><span>方案依据</span><b>${course.plan_source?'已登记':'—'}</b></div></div>${plan.notes?`<p class="subtle section-gap">${safe(plan.notes)}</p>`:''}</div></section>`+
    `<section class="panel">${header('考核任务与评分标准','平时作业和期末作品分别保存规则和成绩。',`<div class="actions">${btn('新建任务','task-edit',{className:'small',glyph:'plus'})}</div>`)}${course.tasks.length?`<div class="table-wrap"><table><thead><tr><th>任务</th><th>评分方式</th><th>操作</th></tr></thead><tbody>${course.tasks.map(t=>`<tr><td><span class="row-title">${safe(t.title)}</span><span class="row-sub">${safe(t.kind)}${t.document_name?` · ${safe(t.document_name)}`:''}</span></td><td>${safe(t.mode)}<span class="row-sub">${t.rubric.levels.length} 个等级 · ${t.rubric.dimensions.length} 个维度</span>${t.kind==='期末作品'?`<span class="row-sub">${[t.rubric.film&&'已设置成片标准',t.rubric.report&&'已设置报告标准'].filter(Boolean).join(' · ')||'可设置成片和报告标准'}</span>`:''} </td><td><div class="actions">${btn('编辑评分标准','task-edit',{className:'small',data:`data-id="${t.id}"`})}${btn(t.kind==='平时作业'?'查看点评表':'前往评阅','task-review',{className:'small',data:`data-id="${t.id}"`})}</div></td></tr>`).join('')}</tbody></table></div>`:empty('暂无考核任务。')}</section></div></div>`;
}
const processColumns=[['attendance','课堂参与'],['assignments','平时作业'],['participation','课堂表现']];
const gradeValue=value=>value==null?'—':natural(value);
const weightLabel=value=>value==null?'待确认':`${natural(value)}%`;

async function loadGrades(){
  const course=offering(), sections=course?.sections||[];
  if(!sections.some(s=>s.id===state.gradeSection)) state.gradeSection=(sections.find(s=>s.enrolled)||sections[0])?.id||0;
  const page=state.page;
  const revision=++state.gradeRevision;
  state.gradebook=null;
  draw();
  if(!state.gradeSection) return;
  try{
    const route=`grades/${state.gradeSection}`;
    const data=page==='academic-quality'?{quality:await api(`${route}/quality`)}:await api(route);
    if(page==='grade-entry'){
      state.archiveSection=state.gradeSection;
      dashboard[state.gradeSection]=await api('archive-workflow',{section:state.gradeSection});
    }
    if(revision===state.gradeRevision && state.page===page) state.gradebook=data;
  }catch(error){
    if(revision===state.gradeRevision && state.page===page) state.gradebook={error:error.message};
  }
  if(revision===state.gradeRevision && state.page===page) draw();
}
function gradesScope(){
  const course=offering(), section=course?.sections.find(item=>item.id===state.gradeSection);
  if(!course) return `<section class="panel">${empty('当前学期在课程管理中暂无课程。')}</section>`;
  const sections=course.sections;
  const people=state.gradebook?.rows?.length??section?.enrolled??0, expected=section?.expected;
  return `<section class="panel"><div class="panel-body grade-scope">
    <label class="label"><span>课程</span><select id="grade-course">${termOfferings().map(c=>option(c.id,c.name,course.id)).join('')}</select></label>
    <label class="label"><span>教学班</span><select id="grade-section">${sections.map(s=>option(s.id,`${s.code} · ${s.name}`,state.gradeSection)).join('')}</select></label>
    ${section?`<div class="grade-roster"><span>课程名单 ${people} 人${expected==null?'':` / 课表 ${expected} 人`}</span>
      ${section.rosterCheckedAt?tag('名单核对通过','good'):expected!=null&&people!==expected?tag('名单待核对','warn'):''}</div>`:''}
    </div></section>`;
}
function gradeTablePending(){
  const book=state.gradebook;
  if(!state.gradeSection) return '';
  if(book?.error) return `<section class="panel">${empty(book.error)}</section>`;
  if(!book) return `<section class="panel">${empty('正在读取本班成绩…')}</section>`;
  return null;
}
function gradeInput(row, field, label){
  const automatic=row.defaults[field];
  return `<input class="grade-input" type="number" min="0" max="100" step="0.01" inputmode="decimal"
    aria-label="${safe(`${row.name} ${label}`)}" data-grade-student="${row.id}" data-grade-field="${field}"
    value="${row.manual[field]??''}" placeholder="${automatic??'—'}">
    ${automatic!=null?`<span class="row-sub">自动取分 ${natural(automatic)}</span>`:''}
    ${field==='attendance' && automatic==null?`<span class="row-sub">${safe(row.attendance.status)}</span>`:''}`;
}
function attendancePanel(){
  const {rows,rollCall:roster}=state.gradebook;
  const {identityColumns,weekCount,columns}=roster;
  const times=Array.from({length:Math.max(weekCount,columns.length)},(_,index)=>columns[index]);
  const mainTimes=times.slice(0,weekCount), overflow=times.slice(weekCount);
  const dateCounts=new Map(), dateOrder=[];
  for(const event of columns){
    const order=(dateCounts.get(event.date)||0)+1;
    dateCounts.set(event.date,order);
    dateOrder.push(order);
  }
  const mark=(row,index)=>{
    if(!columns[index]) return '';
    const event=row.events[index];
    const current=event?.needs_review?'':event?.display==='迟退'?'迟到早退':event?.display||'';
    const label=`${row.identity[3]} ${columns[index].date} ${columns[index].label} 第 ${columns[index].occurrence} 次考勤`;
    return `<select class="attendance-status ${event?.needs_review?'needs-review':current==='缺勤'?'absent':''}"
      data-attendance-student="${row.id}" data-attendance-index="${index}" data-initial="${safe(current)}"
      aria-label="${safe(label)}" title="${safe(event?.status||'暂无记录')}">
      ${current?'':option('',event?.display||'空白','')}
      ${['出勤','请假','缺勤','迟到','早退','迟到早退'].map(status=>option(status,status,current)).join('')}</select>`;
  };
  const session=(event,index)=>{
    const sameDay=event && dateCounts.get(event.date)>1;
    const label=event?`${event.date.slice(5)}${sameDay?` · ${dateOrder[index]}`:''}`:'';
    const description=event?`${event.date} ${event.label}${sameDay?` · 同日第 ${dateOrder[index]} 列`:''}`:'';
    return `<th scope="col"><span>${index+1}</span>${event?`<span class="row-sub" title="${safe(description)}">${safe(label)}</span>`:''}</th>`;
  };
  return `<section class="panel grade-panel attendance-panel">${header('上课点名册',`${rows.length} 人 · ${columns.length} 次签到${columns.length?' · 修改考勤状态后自动保存':''}`)}
    <div class="roll-call-heading"><h2>${safe(roster.title)}</h2><p>${safe(roster.term)}</p>
      <dl>${roster.fields.map(([label,value])=>`<div><dt>${safe(label)}</dt><dd>${safe(value??'')}</dd></div>`).join('')}</dl></div>
    <div class="table-wrap roll-call-scroll" tabindex="0" aria-label="上课点名册，可横向滚动"><table class="roll-call-table"><thead>
      <tr>${identityColumns.map(label=>`<th scope="col" rowspan="2">${safe(label)}</th>`).join('')}<th colspan="${weekCount}" scope="colgroup">日期周次</th><th class="roll-call-remark" scope="col" rowspan="2">备注</th></tr>
      <tr>${mainTimes.map(session).join('')}</tr></thead><tbody>
      ${roster.rows.map(row=>`<tr>${row.identity.map(value=>`<td>${safe(value??'')}</td>`).join('')}
        ${mainTimes.map((_,index)=>`<td>${mark(row,index)}</td>`).join('')}
        <td class="roll-call-note">${safe(row.remark)}</td></tr>`).join('')}</tbody></table></div>
    ${rows.length?'':empty('课程管理中，该教学班暂无学生。')}
    ${overflow.length?`<details class="attendance-overflow"><summary>查看第 ${weekCount+1} 至 ${columns.length} 次签到 · 随点名册导出到「补充签到」</summary>
      <div class="table-wrap"><table><thead><tr><th>学号</th><th>姓名</th>${overflow.map((event,index)=>session(event,index+weekCount)).join('')}</tr></thead>
      <tbody>${roster.rows.map(row=>`<tr><td>${safe(row.identity[2])}</td><td>${safe(row.identity[3])}</td>${overflow.map((_,index)=>`<td>${mark(row,index+weekCount)}</td>`).join('')}</tr>`).join('')}</tbody></table></div></details>`:''}
    </section>`;
}
let attendanceDraft;
async function editAttendanceStatus(input){
  if(state.gradeSaving){input.value=input.dataset.initial;return;}
  const section=state.gradeSection, student=Number(input.dataset.attendanceStudent), index=Number(input.dataset.attendanceIndex);
  const roster=state.gradebook.rollCall;
  const event=roster.columns[index];
  const original=roster.rows.find(row=>row.id===student).events[index]?.status??null;
  const panel=input.closest('.attendance-panel');
  const positions=$$('.table-wrap',panel).map(element=>[element.scrollLeft,element.scrollTop]);
  const overflow=$('.attendance-overflow',panel)?.open;
  state.gradeSaving=true;
  panel.inert=true;
  try{
    state.gradebook=await api('attendance-status',{section,student,event,status:input.value,original});
    panel.outerHTML=attendancePanel();
    const updated=$('.attendance-panel');
    if(overflow) $('.attendance-overflow',updated).open=true;
    $$('.table-wrap',updated).forEach((element,i)=>{
      element.scrollLeft=positions[i][0];element.scrollTop=positions[i][1];
    });
    $(`[data-attendance-student="${student}"][data-attendance-index="${index}"]`,updated)?.focus({preventScroll:true});
    message('考勤状态已保存，考勤分已更新');
  }catch(error){
    input.value=input.dataset.initial;
    throw error;
  }finally{
    state.gradeSaving=false;
    panel.inert=false;
  }
}
function attendanceUpload(){
  attendanceDraft=null;
  showDialog('导入学习通考勤记录',form('attendance-preview',rawInput('attendance',state.gradeSection)+`<label class="label"><span>或上传其他位置的签到详情统计表</span>
    <input type="file" name="file" accept=".xls,.xlsx,.csv,.tsv"></label>
    <p class="subtle">按学号匹配当前教学班。确认导入后，新表将覆盖本班原有签到记录及手动修正的签到状态。</p>`,'预览签到'));
}
async function attendancePreview(target, sheet){
  const result=await api('attendance-import',{...attendanceDraft,phase:'preview',sheet});
  if(!target.isConnected||!dialog.open) return;
  attendanceDraft.sheet=result.sheet;
  attendanceDraft.signature=result.signature;
  const {events,counts,issues,issueCount}=result;
  const sheetPicker=result.sheets.length>1?select('attendance-sheet','工作表',result.sheets.map(s=>option(s,s,result.sheet)).join('')):'';
  const contents=`<p><strong>${safe(result.section)}</strong> · ${safe(attendanceDraft.name)}</p>${sheetPicker}
    <div class="callout small">匹配 ${counts.matched} 人 · 未匹配 ${counts.unmatched} 条 · 新增签到 ${counts.new} 条 · 覆盖原有签到 ${counts.duplicate} 条 · 待核对状态 ${counts.pending} 条</div>
    <details open><summary>已识别 ${events.length} 个签到列</summary><ol class="attendance-preview-events">${events.map(e=>`<li>${safe(e.date+' '+e.label)}${e.occurrence>1?`（同类第 ${e.occurrence} 条）`:''}</li>`).join('')}</ol></details>
    ${issues.length?`<div class="table-wrap"><table><thead><tr><th>原表行</th><th>学号</th><th>姓名</th><th>签到</th><th>待核对</th></tr></thead><tbody>${issues.map(i=>`<tr><td>${i.row}</td><td>${safe(i.number)}</td><td>${safe(i.name)}</td><td>${safe(i.event||'')}</td><td>${safe(i.reason)}${i.value?` · ${safe(i.value)}`:''}</td></tr>`).join('')}</tbody></table></div>${issueCount>issues.length?`<p class="subtle">展示 ${issues.length} / ${issueCount} 条待核对。</p>`:''}`:''}
    ${result.canSave?'':'<p class="subtle">没有需要覆盖的记录，或新表未匹配到本班学生。</p>'}`;
  showDialog('核对学习通签到',result.canSave?form('attendance-commit',contents+'<p class="callout warn small">确认后将以本次文件为准，原表独有的签到记录及手动修正状态将清除。</p>','确认覆盖导入'):
    `<div class="field-stack">${contents}</div><div class="form-actions">${btn('关闭','close')}</div>`,true);
}
function attendanceRuleDialog(){
  const rule=state.gradebook.attendanceRule;
  return showDialog('设置考勤规则',form('attendance-rule',
    field('weeks','课程周数',rule.weeks,'type="number" min="8" max="16" step="1" placeholder="8–16 周" required')+
    field('max_absences','允许缺勤次数',rule.max_absences,'type="number" min="0" max="16" step="1" required')+
    field('late_penalty','迟到或早退每次扣分',rule.late_penalty,'type="number" min="0" max="100" step="0.01" required')+
    '<p class="subtle">考勤满分 100 分。缺勤每次扣 100 ÷ 课程周数，超过允许次数记为无考试资格。</p>',
    '保存并重算'));
}
function gradesPage(){
  const book=state.gradebook;
  const rule=state.page==='grade-attendance'?book?.attendanceRule:null;
  const hint=rule?(rule.weeks==null?'设置课程周数后计算考勤分。':
    `考勤满分 100 分。缺勤每次扣 100 ÷ ${rule.weeks} 分，迟到或早退每次扣 ${natural(rule.late_penalty)} 分。缺勤超过 ${rule.max_absences} 次无考试资格。`):'';
  const actions=state.page==='grade-attendance'?
    btn('导入学习通考勤记录','attendance-upload',{className:'primary',glyph:'upload',data:state.gradeSection?'':'disabled'})+
    btn('设置考勤规则','attendance-rule',{data:book?.attendanceRule?'':'disabled'})+
    btn('导出上课点名册','export-grades',{glyph:'file',data:`data-kind="attendance" ${book?.rows?.length?'':'disabled'}`}):'';
  const status=dashboard[state.gradeSection]?.grade;
  const confirmAction=state.page==='grade-entry'&&status?btn(status.confirmed?'成绩已确认':'确认当前成绩','archive-grade-confirm',
    {data:status.confirmed||status.missing||!status.count?'disabled':''}):'';
  const page=title(gradePages[state.page],hint,actions+confirmAction)+gradesScope();
  const pending=gradeTablePending();
  if(pending!==null) return page+pending;
  if(state.page==='grade-attendance') return page+attendancePanel();
  if(state.page==='grade-entry') return page+entryPanel();
  const {section,plan,rows,tasks}=book, complete=rows.filter(row=>row.process!=null).length;
  const assignmentTasks=tasks['平时作业']||[];
  const assignmentHint=assignmentTasks.length>1?`${assignmentTasks.length} 项平时作业全部有分后，自动折为百分制并等权平均。`:
    assignmentTasks.length===1?`平时作业自动取个人评阅分（${assignmentTasks[0].title}），可手动调整。`:'平时作业可直接填写百分制分数。';
  const edit=btn('编辑课程权重','plan',{className:'small'})+
    (assignmentTasks.length?btn('前往平时作业','grade-assignment-review',{className:'small',data:`data-id="${assignmentTasks[0].id}"`}):'');
  return page+`<form data-form="grade-inputs" class="panel grade-panel">
    ${header('过程性考核成绩登记表',`${complete} / ${rows.length} 人已算出平时成绩`,`<div class="actions">${edit}
    ${btn('单独导出过程性考核表','export-grades',{className:'small',data:`data-kind="process" ${rows.length?'':'disabled'}`})}
    <button type="submit" class="button small primary" disabled>保存成绩</button></div>`)}
    <dl class="grade-metadata">${[['学期',section.term],['开课单位',section.department],['课程名称',section.course],
      ['课程编码',section.course_code],['考核方式',section.assessment],['教学班',`${section.code} · ${section.name}`],
      ['人数',rows.length],['任课教师',section.teacher]].map(([key,value])=>`<div><dt>${key}</dt><dd>${safe(value??'—')}</dd></div>`).join('')}</dl>
    <div class="panel-body grade-explainer">
      <p>课堂参与默认取考勤成绩，可手动调整。${safe(assignmentHint)}平时成绩四舍五入取整。</p>
      <p class="form-error" role="alert"></p><span class="subtle" id="grade-edit-status" role="status"></span>
    </div>
    <div class="table-wrap"><table class="grade-table"><thead><tr><th>序号</th><th>学号</th><th>姓名</th>
      ${processColumns.map(([field,label])=>`<th>${label}<span class="row-sub">${weightLabel(plan[field])}</span></th>`).join('')}
      <th>过程考核总评成绩</th></tr></thead>
      <tbody>${rows.map((row,index)=>`<tr><td>${index+1}</td><td class="nobr">${safe(row.number)}</td><td class="nobr">${safe(row.name)}</td>
      ${processColumns.map(([field,label])=>`<td>${gradeInput(row,field,label)}</td>`).join('')}
      <td class="grade-result">${gradeValue(row.process)}</td></tr>`).join('')}</tbody>
    </table></div>${rows.length?'':empty('课程管理中，该教学班暂无学生。')}</form>`;
}
function overallDistributionPanel(book){
  const result=book.overallDistribution;
  if(!result)return '';
  const ranges=['[90, 100]','[80, 90)','[70, 80)','[60, 70)','[0, 60)'];
  const limitExceeded=band=>result.count>0&&band.count*5>result.count;
  const exceeds=result.bands.filter((band,i)=>(i===0||i===4)&&limitExceeded(band));
  const status=result.count===0?'暂无有效总成绩':exceeds.length?
    exceeds.map(band=>`${band.label==='优'?'优秀率':'不及格率'} ${band.share.toFixed(2)}% 超过 20%`).join('，'):
    '优秀率及不及格率均未超过 20%';
  const percentage=(band,i)=>{
    const exceeded=(i===0||i===4)&&limitExceeded(band);
    return `<td class="${exceeded?'distribution-exceeded':''}">${band.share==null?'—':band.share.toFixed(2)+'%'}${exceeded?'<span class="row-sub">超出上限</span>':''}</td>`;
  };
  return `<section class="panel grade-panel" id="overall-distribution">
    ${header('总成绩分布统计','按当前教学班的成绩录入粘贴表自动汇总',tag(status,exceeds.length?'warn':result.count?'good':'info'))}
    <div class="panel-body">
      <div class="table-wrap"><table class="grade-table distribution-table" aria-label="总成绩分布统计"><thead><tr>
        <th scope="col">统计项目</th>${result.bands.map((band,i)=>`<th scope="col">${ranges[i]}<br>（${band.label}）</th>`).join('')}
        <th scope="col">实考人数</th><th scope="col">最高成绩</th><th scope="col">最低成绩</th><th scope="col">平均成绩</th>
      </tr></thead><tbody>
        <tr><th scope="row">人数</th>${result.bands.map(band=>`<td>${band.count}</td>`).join('')}
          <td>${result.count}</td><td>${result.highest==null?'—':natural(result.highest)}</td>
          <td>${result.lowest==null?'—':natural(result.lowest)}</td><td>${result.average==null?'—':natural(result.average)}</td></tr>
        <tr><th scope="row">比例（%）</th>${result.bands.map(percentage).join('')}<td>${result.count?'100.00%':'—'}</td><td>—</td><td>—</td><td>—</td></tr>
      </tbody></table></div>
      <p class="subtle">按已有有效总成绩计入实考人数，含 0 分。待汇总或无考试资格的学生共 ${book.rows.length-result.count} 人。优秀率与不及格率上限均为 20%。</p>
    </div></section>`;
}
function entryPanel(){
  const {plan,rows,tasks,finalTask,entryColumns}=state.gradebook;
  const finals=tasks['期末作品']||[];
  const ready=rows.filter(row=>row.process!=null && row.values.final!=null && row.total!=null).length;
  const disabled=rows.length?'':'disabled';
  const source=finalTask?`期末成绩取自「${finalTask.title}」的个人评阅分。`:finals.length?'请选择用于成绩录入的期末评阅任务。':'当前课程暂无期末评阅任务。';
  const goReview=finalTask?btn('前往期末评阅','grade-review',{className:'small',data:`data-id="${finalTask.id}"`}):'';
  const selector=finals.length>1?`<form class="entry-task" data-form="grade-final-task">
    ${select('task','期末评阅任务',option('','请选择任务',finalTask?.id)+finals.map(task=>option(task.id,task.title,finalTask?.id)).join(''))}
    <button type="submit" class="button small">应用</button></form>`:'';
  return `<section class="panel grade-panel" id="grade-entry">${header('成绩录入粘贴表',
    `${ready} / ${rows.length} 人成绩齐备 · 平时 ${weightLabel(plan.process)} · 期末 ${weightLabel(plan.final)}`,
    `<div class="actions">${goReview}${btn('复制成绩数据','copy-grades',{className:'small',data:disabled})}
    ${btn('导出粘贴模板','export-grades',{className:'small primary',data:`data-kind="register" ${disabled}`})}</div>`)}
    <div class="panel-body grade-explainer"><p>${safe(source)} 平时成绩取自过程考核总评。</p>${selector}</div>
    <div class="table-wrap"><table class="grade-table"><thead><tr>${entryColumns.map(label=>`<th>${safe(label)}</th>`).join('')}</tr></thead>
      <tbody>${rows.map(row=>`<tr>${row.entry.map((value,index)=>`<td class="${index===7?'grade-result':index<2?'nobr':''}">${safe(value??'')}</td>`).join('')}</tr>`).join('')}</tbody></table></div></section>`+overallDistributionPanel(state.gradebook);
}
function academicAddressField(name,current){
  const urls=state.overview.academicUrls;
  return select('academic-address','教务外网地址',urls.map((url,i)=>option(url,
    i===0?'地址 1 · 学校域名':'地址 2 · IP 地址（证书不匹配）',current)).join('')+
    option('','自定义',urls.includes(current)?null:''))+
    field(name,'学校教务系统网址',current,'type="url" required');
}
function academicPage(){
  const portal=state.overview.academicPortal;
  const page=title('成绩录入粘贴','核对粘贴表后，打开学校教务系统录入。',
    btn('生成成绩登记册 Excel','archive-generate',{data:'data-kind="register"'})+
    btn('返回成绩计算','navigate',{data:'data-page="grade-entry"'})+btn(portal?'修改教务网址':'设置教务网址','academic-portal')+
    (portal?`<a class="button primary" href="${safe(portal)}" target="_blank" rel="noopener noreferrer">打开教务系统</a>`:''))
    +gradesScope();
  const pending=gradeTablePending();
  return page+(pending??entryPanel());
}
function academicQualityPage(){
  const pending=gradeTablePending();
  const page=title('课程质量考核分析表','按当前教学班的汇总成绩自动生成。',
    state.gradebook?.quality?btn('编辑分析表','edit-quality')+
      btn('导出 Word','export-quality',{className:'primary',glyph:'file'}):'')+gradesScope();
  return page+(pending??`<div class="quality-preview">${state.gradebook.quality.html}</div>`);
}
let qualityEdit;
function editQuality(){
  const {report,editor}=state.gradebook.quality;
  qualityEdit={section:report.section.id,editor};
  const fields=editor.map(paragraph=>`<div class="quality-edit-field"><div class="actions quality-edit-heading">
    <label for="quality-${paragraph.key}">${safe(paragraph.label)}</label>
    ${btn('恢复自动生成','reset-quality',{className:'small',data:`data-id="${paragraph.key}"`})}</div>
    <textarea id="quality-${paragraph.key}" name="${paragraph.key}" rows="4">${safe(paragraph.text)}</textarea></div>`).join('');
  showDialog('编辑分析表',form('quality-report-text',`<p class="subtle">${safe(report.section.code+' · '+report.section.name)}。成绩统计随汇总表更新，手改的段落保存后用于预览和导出。</p>${btn('AI 撰写质量分析','ai-quality',{className:'small'})}${fields}`,'保存修改'),true);
}
let appSettings=null;
let aiSettings=null,aiSettingsLoading=false,aiFlow=null;
function aiSettingsPanel(){
  if(!aiSettings){
    if(!aiSettingsLoading){aiSettingsLoading=true;api('ai-settings',{}).then(data=>{aiSettings=data;if(state.page==='settings')draw();}).catch(e=>message(e.message,true)).finally(()=>aiSettingsLoading=false);}
    return '<section class="panel"><div class="panel-body">正在读取 AI 设置…</div></section>';
  }
  const d=aiSettings;
  return `<section class="panel" id="ai-settings">${header('AI 模型','教师自备 API Key，费用由模型服务商向教师账户收取。')}
    <div class="panel-body">${form('ai-settings-save',`
    <label><input type="checkbox" name="enabled" ${d.enabled?'checked':''}> 启用云端 AI 辅助</label>
    <div class="form-grid">${select('provider','服务商',d.presets.map(p=>option(p.id,p.name,d.provider)).join(''))}
    ${select('protocol','接口类型',Object.entries(d.protocols).map(([v,n])=>option(v,n,d.protocol)).join(''))}</div>
    ${field('base_url','API 基础地址',d.base_url,'type="url" required placeholder="https://…/v1"')}
    <p class="subtle">使用与 API Key 所属地区一致的地址。百炼、Kimi、MiniMax 等可改为服务商控制台提供的地区地址。<a id="ai-docs" href="${safe(d.presets.find(p=>p.id===d.provider)?.docs||'https://developers.openai.com/api/docs/quickstart')}" target="_blank" rel="noopener">查看服务商文档</a></p>
    <div class="form-grid">${field('model','模型名称 / 接入点 ID',d.model,'required placeholder="从服务商控制台复制，支持自行填写"')}
    ${field('output_tokens','单次输出上限（tokens）',d.output_tokens,'type="number" min="128" max="16384" step="1" required')}</div>
    <label class="label"><span>API Key${d.has_key?'（本机已保存，原服务商与地址不变时留空保留）':''}</span><input name="api_key" type="password" autocomplete="new-password" placeholder="仅在本机输入，请勿发到聊天中"></label>
    <p class="subtle">密钥加密保存在本机运行数据中。保存设置不会调用模型。AI 仅处理预览中列出的文字，不自动上传作品视频、图片或原文档。生成结果经老师采用后才进入现有保存流程。</p>
    `,'保存 AI 设置').replace(btn('取消','close'),'')}
    <div class="actions">${btn('测试连接（自费调用）','ai-test',{data:d.enabled?'':'disabled'})}${btn('清除 AI 设置与密钥','ai-clear')}</div>
    </div></section>`;
}
function aiCaptureDialog(){
  if(!dialog.open)return null;
  return {html:dialog.innerHTML,classes:dialog.className,label:dialog.getAttribute('aria-label'),
    fields:$$('input,textarea,select',dialog).map(e=>({value:e.value,checked:e.checked}))};
}
function aiRestoreDialog(snapshot){
  if(!snapshot){dialog.close();return;}
  dialog.className=snapshot.classes;dialog.setAttribute('aria-label',snapshot.label);dialog.innerHTML=snapshot.html;
  $$('input,textarea,select',dialog).forEach((e,i)=>{if(snapshot.fields[i]){e.value=snapshot.fields[i].value;e.checked=snapshot.fields[i].checked;}});
  if(!dialog.open)dialog.showModal();
}
function aiStart(purpose,{context={},section=null,text='',apply=null,scope='',label='AI 辅助'}={}){
  aiFlow={purpose,context,section,text,apply,scope,label,previous:aiCaptureDialog(),busy:false,mode:'recognize'};
  return aiInput();
}
function aiInput(){
  const f=aiFlow;
  if(f.purpose==='test')return aiPreviewRequest('');
  if(f.purpose==='assignment-comments'){
    const c=f.context;
    showDialog('一键 AI 评语',form('ai-assignment-prepare',`
      <p class="subtle">按本班已保存的平时作业平均分生成五档综合点评。可填入 ${f.targets.length} 人，跳过已有点评和缺分的学生。</p>
      ${textArea('task','作业任务',c.task,2)}
      ${textArea('requirements','作业要求',c.requirements,3,'例如：提交昼夜两张效果图，保持构图一致')}
      ${textArea('keywords','关键词',c.keywords,2,'例如：光比、空间层次、色温')}
    `,'预览发送内容'));
    for(const input of $$('textarea',dialog))input.required=true;
    return;
  }
  showDialog(f.label,form('ai-prepare',`
    <p class="subtle">下一步先预览发送文字，再由老师确认调用。每次请求独立计费；不会自动批量运行。</p>
    ${f.purpose==='rubric'?select('mode','工作方式',option('recognize','从原文识别',f.mode)+option('define','根据要求拟定建议',f.mode))+
      '<label class="label"><span>从文档提取文字（只在本机读取）</span><input type="file" name="ai_file" accept=".doc,.docx,.pdf,.txt,.md"><small>Word、文字版 PDF、TXT、Markdown，最大 16 MB。选择后仍需核对提取的文字。</small></label>':''}
    ${textArea('ai_text',f.purpose==='rubric'?'考核原文 / 教师拟定要求':f.purpose==='quality'?'教师补充的实际情况（可留空）':'教师实际观察与修改要求',f.text,10)}
    ${f.purpose==='comment'?'<p class="subtle">请填写已观察到的表现。仅有分数不足以判断作品的具体优点或缺陷。</p>':''}
    <div>${btn('返回','ai-back-original',{className:'small'})}</div>`,'预览发送内容'),true);
}
async function aiPreviewRequest(text,mode=aiFlow.mode){
  const f=aiFlow;f.text=text;f.mode=mode;
  const preview=await api('ai-preview',{purpose:f.purpose,context:f.context,section:f.section,text,mode,scope:f.scope});
  if(aiFlow!==f)return;
  f.preview=preview;
  showDialog('确认 AI 调用',form('ai-send',`
    <p><strong>${safe(preview.connection.provider)} · ${safe(preview.connection.model)}</strong><br>${safe(preview.connection.base_url)}</p>
    <p class="subtle">共 ${preview.characters} 个字符，单次输出上限 ${preview.connection.output_tokens} tokens。实际费用与用量以服务商账单为准。</p>
    <p class="subtle">已去除本机名册中的姓名和学号；请继续核对自由文本中的其他个人信息。以下是本次发送的全部系统说明与材料。</p>
    ${textArea('ai_system','系统说明',preview.system,4)}${textArea('ai_payload','发送材料',preview.prompt,13)}
    <label><input type="checkbox" name="consent" required> 我已核对发送内容，同意通过自己的 API 账户付费调用。</label>
    ${btn('返回修改','ai-back-input',{className:'small'})}`,'确认并生成草稿'),true);
  for(const e of $$('textarea',dialog))e.readOnly=true;
}
function aiResultView(response){
  const f=aiFlow;f.response=response;
  const result=response.result;
  const fields=f.purpose==='assignment-comments'?f.levels.map(([min,name],i)=>{
    const count=f.targets.filter(row=>row.band===name).length;
    const range=i?`${min} 至不足 ${f.levels[i-1][0]} 分`:`${min} 分及以上`;
    return textArea(name,`${name} · ${range} · ${count} 人`,result[name],3);
  }).join(''):f.purpose==='quality'?qualityEdit.editor.map(p=>textArea('ai_result_'+p.key,p.label,result[p.key],5)).join(''):
    f.purpose==='rubric'?`<p class="subtle">进入评分标准编辑器后，可逐项修改并保存。AI 草稿的维度分值一律留空，请明确填写。</p><pre class="ai-json">${safe(JSON.stringify(result,null,2))}</pre>`:
    textArea('ai_result','生成结果',result.comment,7);
  const usage=Object.entries(response.usage).map(([k,v])=>k+': '+v).join(' · ');
  showDialog(f.purpose==='test'?'连接测试结果':'核对 AI 草稿',form('ai-apply',`
    <p class="subtle">${safe(response.model)}${usage?' · '+safe(usage):''}</p>${fields}
    <p class="subtle">请核对事实和措辞，生成结果尚未写入业务数据。</p>${btn('返回修改并重新预览','ai-back-input',{className:'small'})}`,
    f.purpose==='assignment-comments'?'填入空白点评':f.purpose==='test'?'完成':f.purpose==='rubric'?'进入评分标准编辑':'采用草稿'),true);
}
function aiReviewComment(scope){
  let context,existing='',apply;
  const task=state.review?.task;
  if(!task)throw new Error('请先选择评阅任务。');
  if(scope==='film'){
    const draft=filmDraft,key=draft;
    context={task:task.title,requirements:task.requirements,rubric:draft.config,
      score:draft.scores,selected:filmText(draft)};existing=draft.note;
    apply=text=>{if(filmDraft!==key)throw new Error('评阅对象已更改，请重新生成。');
      const input=$('[name="film-final"]');input.value=text;input.dispatchEvent(new Event('input',{bubbles:true}));};
  }else{
    const draft=state.draft,key=draft.key;
    context={task:task.title,requirements:task.requirements,rubric:scope==='report'?task.rubric.report:task.rubric,
      score:draft.report?draft.adjustment:gradeOptions()?.sum,selected:draft.report?'':$('#appraisal-preview')?.textContent||''};
    existing=draft.note;
    apply=text=>{if(state.draft?.key!==key)throw new Error('评阅对象已更改，请重新生成。');
      const input=$(`[name="${draft.report?'report-note':'note'}"]`);input.value=text;input.dispatchEvent(new Event('input',{bubbles:true}));};
  }
  aiStart('comment',{context,text:existing,apply,label:'AI 生成评语'});
}
function aiAssignmentBatch(){
  if(state.assignmentSaving||state.assignmentScores.size)throw new Error('请先保存成绩修改。');
  const summary=state.assignmentSummary;
  const targets=summary.rows.filter(row=>row.average!=null&&
    !(state.assignmentEdits.get(row.id)?.comment??row.comment).trim()).map(row=>({
      id:row.id,band:summary.levels.find(([min])=>row.average>=min)[1]
    }));
  if(!targets.length)throw new Error('没有可填入的空白点评，请检查成绩是否齐全。');
  aiFlow={purpose:'assignment-comments',context:{task:summary.tasks.map(t=>t.title).join('、'),requirements:'',keywords:''},
    targets,levels:summary.levels,summary,previous:null,busy:false};
  aiInput();
}
function applyAssignmentBatch(flow,value){
  if(state.assignmentSummary!==flow.summary||state.assignmentScores.size||state.assignmentSaving)
    throw new Error('班级或成绩已变化，请重新生成。');
  const comments=new Map(flow.levels.map(([,name])=>[name,value(name)]));
  if([...comments.values()].some(text=>!text))throw new Error('请补齐五档评语。');
  const inputs=flow.targets.map(({id,band})=>({input:$(`[data-assignment-comment="${id}"]`),text:comments.get(band)}));
  if(inputs.some(({input})=>!input||input.value.trim()))throw new Error('点评已变化，请重新生成。');
  for(const {input,text} of inputs){
    input.value=text;
    editAssignmentComment(input);
  }
  dialog.close();
  aiFlow=null;
  message(`已填入 ${inputs.length} 人的点评，请核对后保存修改`);
}
function aiAssignmentComment(studentId){
  const data=state.assignmentSummary,section=state.section;
  const student=data.rows.find(row=>row.id===studentId);
  const existing=state.assignmentEdits.get(studentId)?.comment??student.comment;
  const context={course:data.section.course,task:data.tasks.map((t,i)=>({title:t.title,score:state.assignmentScores.get(`${t.id}:${student.id}`)?.score??student.scores[i]?.score,maximum:t.maximum})),existing};
  aiStart('comment',{context,text:existing,label:'AI 生成平时作业评语',apply:text=>{
    if(state.section!==section)throw new Error('教学班已更改，请重新生成。');
    const input=$(`[data-assignment-comment="${studentId}"]`);if(!input)throw new Error('当前学生已变更。');
    input.value=text;editAssignmentComment(input);message('草稿已填入，请核对后保存修改');
  }});
}
function aiQuality(){
  const section=qualityEdit.section;
  aiStart('quality',{section,label:'AI 撰写质量分析',apply:result=>{
    if(qualityEdit.section!==section)throw new Error('教学班已变更，请重新生成。');
    for(const p of qualityEdit.editor){const input=$(`[name="${p.key}"]`,dialog);input.value=result[p.key];delete input.dataset.restore;}
    message('已填入分析表，请核对后保存修改');
  }});
}
function aiRubric(scope=''){
  if(scope)readStandardEditor();else readTaskEditor();
  const task=scope?standardEditor.task:taskEditor;
  aiStart('rubric',{scope,text:task.requirements||'',label:'AI 识别与拟定评分标准',apply:result=>{
    if(scope){
      standardEditor.config={version:1,max:scope==='film'?100:result.rubric.max,levels:result.rubric.levels.map(({name,min})=>({name,min})),
        dimensions:result.rubric.dimensions.map((d,i)=>({name:d.name,max:null,standards:d.words.map(w=>w.join('；')),
          items:d.items?.length?d.items:[{id:`${i}-0`,name:'综合表现',words:d.words.map(w=>w[0]||'')}]}))};
      drawStandardEditor();
    }else{
      taskEditor={...taskEditor,...result,id:taskEditor.id||0};
      if(!taskEditor.rubric.levels.length)taskEditor.rubric.levels=[{name:'',min:null,words:[]}];
      importDraft={warnings:result.warnings,text:aiFlow?.text||'',name:'AI 评分标准草稿',document:null};
      drawTaskEditor();
    }
  }});
}

function settingsPage(){
 if(!appSettings){api('app-settings',{}).then(data=>{appSettings=data;if(state.page==='settings')draw();}).catch(e=>message(e.message,true));return title('设置','正在读取更新和备份设置…');}
 const d=appSettings;
 return title('设置','AI 模型、版本更新与自动备份')+aiSettingsPanel()+`<section class="panel">${header('版本更新','当前版本 '+d.version,btn('检查更新','settings-check',{className:'primary'}))}<div class="panel-body"><p>发布来源：${safe(d.repository)} · <a href="${safe(d.release_page)}" target="_blank" rel="noopener">查看 GitHub 版本发布页</a></p><p>${safe(d.check_error|| (d.release?.newer?'发现新版 '+d.release.version:'尚未发现更新版本'))}</p>${d.release?`<p>${safe(d.release.notes)}</p>`:''}<p class="subtle">更新代码不会自动通知用户；发布正式 GitHub Release 后，支持更新检查的客户端联网时会提示。</p></div></section><section class="panel"><div class="panel-body">${form('app-settings-save',`<label><input type="checkbox" name="auto_check" ${d.auto_check?'checked':''}> 自动检查更新（启动后及使用期间每六小时）</label><br><label><input type="checkbox" name="auto_backup" ${d.auto_backup?'checked':''}> 启动后每天自动备份一次</label>`,'保存设置').replace(btn('取消','close'),'')}<p>数据位置：${safe(d.data_directory)}</p><p>备份位置：${safe(d.backup_directory)}</p><p>${safe(d.backup_scope)}</p><p>最近备份：${safe(d.last_backup?.time||'暂无')}${d.backup_error?' · '+safe(d.backup_error):''}</p><div class="actions">${btn('立即备份','settings-backup')}${btn('安装新版','settings-install')}</div><p class="subtle">安装新版会先备份，再打开官方发布页下载。当前为源码版本，需要解压并启动新版；请保留旧程序及运行数据，暂不自动替换安装。</p></div></section>`;
}
async function automaticUpdateNotice(){
 try{appSettings=await api('app-settings-check',{force:false});const versionLabel=$('.brand-info small');if(versionLabel)versionLabel.textContent='V'+appSettings.version;if(appSettings.release?.newer){const label=$('[data-page="settings"] span');if(label)label.textContent='设置 · 有更新';message('发现新版 '+appSettings.release.version+'，请到设置查看更新');}}catch{}
}
function sourcesPage(){
  const sources=state.overview.sources;
  return title('本地资料','',btn('登记本地资料','source',{className:'primary',glyph:'plus'}))+
    `<section class="panel">${header('已登记资料',`${sources.length} 条来源`)}${sources.length?`<div class="table-wrap"><table><thead><tr><th>文件或目录</th><th>类型</th><th>使用范围</th><th>查看</th></tr></thead><tbody>${sources.map(s=>`<tr><td><span class="row-title">${safe(s.label)}</span><span class="row-sub clip" title="${safe(s.path)}">${safe(s.path)}</span></td><td>${tag(s.kind)}</td><td>${safe(s.section_id?sectionBy(s.section_id)?.code:state.overview.offerings.find(o=>o.id===s.offering_id)?.name||'公共资料')}</td><td>${/\.(pdf|docx?|png|jpe?g|webp)$/i.test(s.label)?btn('预览','source-preview',{className:'small',data:`data-id="${s.id}"`}):''}</td></tr>`).join('')}</tbody></table></div>`:empty('暂无资料。')}</section>`;
}
function reviewContext(){
  const data=state.review;
  const group=data.groups.find(g=>g.id===state.group);
  const student=data.students.find(s=>s.id===state.student);
  const score=data.scores.find(s=>student?s.enrollment_id===student.id:group&&s.group_id===group.id);
  const reference=student&&group?data.scores.find(s=>s.group_id===group.id):null;
  const files=data.files.filter(f=>f.available && ((student&&f.enrollment_id===student.id)||(group&&f.group_id===group.id&&!f.enrollment_id)));
  return {data,group,student,score,reference,files};
}
function fileFlags(file){
  const {duration,width,height,duplicate}=file.metadata;
  const result=[];
  if(!file.available) result.push('源文件不可读取');
  if(duplicate) result.push('与其他文件内容重复');
  if(file.kind==='视频' && state.review?.task.requirements.includes('1920')){
    if(!duration || !width || !height) result.push('部分技术参数待核对');
    if(duration && duration<180) result.push('不足 3 分钟');
    if(width && height && (width<1920 || height<1080)) result.push('低于 1920×1080');
    if(width && height && width<=height) result.push('画面非横屏');
  }
  return result;
}
function mediaView(file, source=false){
  const url=`/api/${source?'source-file':'media'}/${file.id}`;
  const suffix=file.name.split('.').at(-1).toLowerCase();
  if(['mp4','m4v','mov','webm','avi','mkv'].includes(suffix)) return `<video controls playsinline preload="metadata" src="${url}"></video><div class="callout warn small" id="video-error" hidden>浏览器无法解码此视频。可打开原件位置，用本机播放器播放。</div>`;
  if(['pdf','doc','docx'].includes(suffix)) return `<div class="document-view" data-document="${url}" data-title="${safe(file.name)}"><p class="empty">正在加载文档…</p></div>`;
  if(suffix==='txt') return `<iframe title="${safe(file.name)}" src="${url}"></iframe>`;
  if(['png','jpeg','jpg','webp'].includes(suffix)) return `<img alt="${safe(file.name)}" src="${url}">`;
  return empty('此格式请点击「打开原件位置」，使用本机软件查看。');
}
async function prepareDocuments(parent){
  for(const pane of $$('[data-document]',parent)){
    const url=pane.dataset.document, title=pane.dataset.title;
    try{
      const response=await fetch(`${url}/document`);
      const information=await response.json();
      if(!response.ok) throw new Error(information.error || '无法预览该文档。');
      if(!pane.isConnected) continue;
      if(!information.pages){
        pane.innerHTML=`<iframe title="${safe(title)}" src="${url}"></iframe>`;
        continue;
      }
      pane.dataset.pages=information.pages;
      drawDocument(pane,Math.min(Number(pane.dataset.initialPage)||1,information.pages));
    }catch(error){
      if(pane.isConnected) pane.innerHTML=empty(error.message);
    }
  }
}
function drawDocument(pane,page){
  const {document:url,pages,title}=pane.dataset;
  pane.dataset.page=page;
  pane.innerHTML=`<div class="document-bar"><button type="button" class="button small" data-action="document-page" data-id="${page-1}" ${page<=1?'disabled':''}>上一页</button><span>第 ${page} / ${pages} 页</span><button type="button" class="button small" data-action="document-page" data-id="${page+1}" ${page>=Number(pages)?'disabled':''}>下一页</button><a href="${url}" target="_blank" rel="noopener">打开 PDF</a></div><div class="document-paper"><img src="${url}/pages/${page}" alt="${safe(title)} 第 ${page} 页"></div>`;
}
function assignmentsPage(){
  const course=offering();
  const section=course?.sections.find(item=>item.id===state.section);
  const data=state.assignmentSummary?.section.id===state.section?state.assignmentSummary:null;
  const tasks=data?.tasks||[];
  const actions=btn('一键 AI 评语','ai-assignment-batch',{data:tasks.length?'':'disabled'})+
    btn('手动添加作业','assignment-add',{data:data?'':'disabled'})+
    btn('导入学习通平时成绩','assignment-import',{className:'primary',glyph:'upload',data:section?'':'disabled'})+
    btn('导出平时作业点评表','export-appraisals',{glyph:'file',data:section&&tasks.length?'':'disabled'});
  const heading=title('平时作业','',actions);
  if(!course) return heading+`<section class="panel">${empty('请先在课程管理中导入课表。')}</section>`;
  const filters=`<section class="panel"><div class="panel-body assignment-filters">
    <label class="label"><span>课程</span><select id="review-course" aria-label="课程">${termOfferings().map(o=>option(o.id,o.name,course.id)).join('')}</select></label>
    <label class="label"><span>教学班</span><select id="review-section" aria-label="教学班">${course.sections.map(s=>option(s.id,`${s.code} · ${s.name}`,state.section)).join('')}</select></label></div></section>`;
  const students=data?.rows||[];
  const rows=students.map((student,index)=>{
    const comment=state.assignmentEdits.get(student.id)?.comment??student.comment;
    return `<tr><td>${index+1}</td><td class="nobr">${safe(student.number)}</td><td class="nobr">${safe(student.name)}</td>
      ${student.scores.map((score,index)=>{
        const task=tasks[index], key=`${task.id}:${student.id}`;
        const value=state.assignmentScores.has(key)?state.assignmentScores.get(key).score:score?.score??'';
        return `<td class="assignment-score"><input class="assignment-score-input" type="number" min="0"
          max="${score?.maximum??task.maximum}" step="any" inputmode="decimal" placeholder="—"
          data-assignment-score="${task.id}" data-student="${student.id}" value="${value??''}"
          aria-label="${safe(`${task.title} ${student.name} ${student.number} 分数`)}"></td>`;
      }).join('')}
      <td class="assignment-average">${student.average==null?(tasks.length?'<span class="subtle">待齐全</span>':''):`<strong>${natural(student.average)}</strong>`}</td>
      <td><textarea class="assignment-comment" rows="2" maxlength="32767" data-assignment-comment="${student.id}"
        aria-label="${safe(`综合点评 ${student.name} ${student.number}`)}">\n${safe(comment)}</textarea>${btn('AI 评语','ai-assignment',{className:'small',data:`data-id="${student.id}"`})}</td></tr>`;
  }).join('');
  return heading+filters+`<form data-form="assignment-summary" class="panel grade-panel" id="assignment-appraisal">
    <div class="assignment-sheet-title"><h2>${safe(data?.title||'平时作业点评表')}</h2></div>
    <div class="assignment-sheet-toolbar">
      <p class="subtle">${tasks.length?'各次分数折为百分制，齐全后等权平均。':'手动添加作业或导入学习通成绩后，可在表格中逐人录分。'}</p>
      <div class="actions">${btn('编辑学生名单','assignment-roster',{className:'small',data:data?'':'disabled'})}<span class="subtle" id="assignment-status" role="status">${assignmentChangeCount()?`${assignmentChangeCount()} 项待保存`:''}</span>
        <button class="button small" type="submit" ${assignmentChangeCount()?'':'disabled'}>保存修改</button></div>
    </div>
    <div class="form-error" role="alert"></div>
    <div class="table-wrap"><table class="grade-table assignment-table"><thead><tr>
      <th scope="col">序号</th><th scope="col">学号</th><th scope="col">姓名</th>
      ${tasks.map((task,index)=>`<th scope="col">第 ${index+1} 次<span class="row-sub">${safe(task.title)} · 满分 ${natural(task.maximum)}</span>
        <div class="assignment-column-actions">
          ${btn('➖','assignment-delete-column',{className:'small',title:`删除「${task.title}」整列成绩`,
            data:`data-id="${task.id}" aria-label="删除「${safe(task.title)}」整列成绩"`})}</div></th>`).join('')}
      <th scope="col">平均成绩</th><th scope="col">综合点评</th>
    </tr></thead><tbody>${rows}</tbody></table></div>
    ${students.length?'':empty(section?'该教学班暂无学生名单。':'该课程暂无教学班。')}
  </form>`;
}
let filmDraft=null,filmTimer,filmRequest;
const filmVideos=g=>state.review.files.filter(f=>f.group_id===g.id&&!f.enrollment_id&&f.kind==='视频'&&f.available);
function filmStatus(g){
  const record=state.review.films.find(r=>r.group_id===g.id);
  return !filmVideos(g).length?'异常':record?.draft?'评阅中':record?.official?'已完成':'待评阅';
}
function filmGroups(){
  return state.review.groups.filter(g=>!state.section||g.section_id===state.section||g.members.some(m=>
    state.review.students.some(s=>s.id===m.enrollment_id&&s.section_id===state.section)));
}
function filmLevel(score,max,config){
  return config.levels.findIndex(level=>score*100>=level.min*max);
}
function filmText(d){
  return d.config.dimensions.map((dim,i)=>dim.items.filter(item=>Object.hasOwn(d.labels,item.id)&&d.scores[i]!==null)
    .map(item=>item.words[d.labels[item.id].locked??filmLevel(d.scores[i],dim.max,d.config)]).join('，')).filter(Boolean).join('；');
}
function filmPanel(){
  const d=filmDraft,c=d.config;
  const complete=d.scores.every(score=>score!==null),total=d.scores.reduce((sum,v)=>sum+(v??0),0);
  const text=filmText(d),generated=(text?text+'。':'')+d.note;
  return `<div class="film-fields"><div class="actions">${btn('查看评分标准','standard-view',{className:'small',data:'data-scope="film"'})}</div><h2 id="film-total">成片总分 ${complete?`${total}/${c.max} · ${safe(c.levels[filmLevel(total,c.max,c)].name)}`:'待完成评分'}</h2>
  ${c.dimensions.map((dim,i)=>{
    const score=d.scores[i],grade=score===null?null:filmLevel(score,dim.max,c);
    return `<fieldset class="film-card"><legend>${safe(dim.name)}</legend>
      <div class="toolbar"><input aria-label="${safe(dim.name)}滑块" type="range" min="0" max="${dim.max}" step="1" value="${score??0}" data-film-range="${i}">
      <input aria-label="${safe(dim.name)}分数" type="number" min="0" max="${dim.max}" step="1" value="${score??''}" data-film-number="${i}">
      <span data-film-grade="${i}">/ ${dim.max} · ${grade===null?'未评分':safe(c.levels[grade].name)}</span></div>
      ${grade===null?'':`<div class="film-tags">${dim.items.map(item=>{
        const picked=d.labels[item.id],level=picked?.locked??grade;
        return btn(item.words[level],'film-label',{className:picked?'small primary':'small',data:`data-id="${item.id}" aria-pressed="${!!picked}"`});
      }).join('')}</div>`}</fieldset>`;
  }).join('')}
  ${textArea('film-note','教师补充评价',d.note,3)}${btn('AI 生成评语','ai-review',{className:'small',data:'data-scope="film"'})}
  <label class="label"><span>完整评语（<span id="film-length">${[...(d.manual??generated)].length}</span> 字）</span><textarea name="film-final" rows="4">${safe(d.manual??generated)}</textarea></label>
  ${btn('重新生成','film-regenerate')}
  </div><div class="film-save"><output id="film-status" aria-live="polite">${safe(d.status)}</output>
  ${btn('确认评阅','film-confirm',{data:complete&&d.video?'':'disabled'})}
  ${btn('确认并评阅下一组','film-next',{className:'primary',data:complete&&d.video?'':'disabled'})}</div>`;
}
function groupFilmView(group){
  const data=state.review;
  if(group&&filmDraft?.key!==data.task.id+':'+group.id){
    const record=data.films.find(r=>r.group_id===group.id),prior=record?.draft||record?.official;
    const rubric=prior?.rubric||data.filmRubric;
    filmDraft={key:data.task.id+':'+group.id,task:data.task.id,group:group.id,config:rubric,revision:record?.revision||0,
      scores:prior?.scores||rubric.dimensions.map(()=>null),labels:prior?.labels||{},note:prior?.note||'',manual:prior?.manual??null,
      video:prior?.video||filmVideos(group)[0]?.id||null,checks:prior?.checks||{},status:record?.draft?'草稿已保存':record?.official?'已完成':'待评阅',dirty:false};
  }
  const d=group?filmDraft:null,files=group?filmVideos(group):[];
  const file=files.find(f=>f.id===d.video)||files[0];
  if(d)d.video=file?.id||null;
  const preview=`<section class="panel">${header(group.label)}
  ${file?`<div class="preview-toolbar"><select id="film-video" aria-label="选择成片">${files.map(f=>option(f.id,f.name,file.id)).join('')}</select>${btn('打开原件位置','work-open-location',{className:'small',data:`data-id="${file.id}"`})}</div>
  <div class="preview film-video">${mediaView(file)}</div><div class="preview-toolbar">
  ${btn('后退 5 秒','film-seek',{data:'data-id="-5"'})}${btn('前进 5 秒','film-seek',{data:'data-id="5"'})}
  <select id="film-speed" aria-label="播放倍速">${[.5,1,1.5,2].map(v=>option(v,v+' 倍',1)).join('')}</select></div>`:empty('此组暂无可读取的小组成片，请先匹配作品。')}</section>`;
  return preview+`<section id="film-panel" class="panel">${filmPanel()}</section>`;
}
function refreshFilmPanel(){
  const panel=$('#film-panel');if(!panel)return;
  const active=document.activeElement;
  const range=active?.dataset.filmRange,number=active?.dataset.filmNumber;
  const scroll=$('.film-fields',panel)?.scrollTop||0;
  panel.innerHTML=filmPanel();
  $('.film-fields',panel).scrollTop=scroll;
  if(range!==undefined)$('[data-film-range="'+range+'"]',panel)?.focus({preventScroll:true});
  if(number!==undefined)$('[data-film-number="'+number+'"]',panel)?.focus({preventScroll:true});
}
function filmChanged(render=true){
  filmDraft.dirty=true;filmDraft.status='等待保存';
  if(render)refreshFilmPanel();
  clearTimeout(filmTimer);filmTimer=setTimeout(()=>saveFilm(),800);
}
async function saveFilm(confirmed=false){
  clearTimeout(filmTimer);
  if(filmRequest){if(!await filmRequest)return false;return saveFilm(confirmed);}
  const d=filmDraft;if(!d||(!d.dirty&&!confirmed))return true;
  const text=filmText(d);
  const allowEmpty=confirmed&&!(d.manual??(text+d.note)).trim();
  if(allowEmpty&&!confirm('评语为空，确认留空并保存？'))return false;
  const payload={task:d.task,group:d.group,revision:d.revision,config_revision:d.config.revision??0,scores:[...d.scores],labels:structuredClone(d.labels),
    note:d.note,manual:d.manual,video:d.video,checks:{...d.checks},confirm:confirmed,allow_empty:allowEmpty};
  const status=$('#film-status');if(status)status.textContent='正在保存';
  d.dirty=false;
  filmRequest=(async()=>{
    try{
      const result=await api('film-review-save',payload);
      d.revision=result.revision;d.status=confirmed?'已完成':result.updated_scores?.length?'已保存，成员期末分已同步':'草稿已保存';
      if(state.review?.task.id===d.task){
        const {updated_scores=[],memberComments,...record}=result;
        state.review.memberComments=memberComments;
        state.review.films=state.review.films.filter(r=>r.group_id!==d.group).concat(record);
        const changed=new Set(updated_scores.map(score=>score.id));
        state.review.scores=state.review.scores.filter(score=>!changed.has(score.id)).concat(updated_scores);
      }
      return true;
    }catch(error){d.dirty=true;d.status='保存失败：'+error.message;return false;}
    finally{const output=$('#film-status');if(output)output.textContent=d.status;}
  })();
  const ok=await filmRequest;filmRequest=null;
  return ok&&d.dirty&&!confirmed?saveFilm():ok;
}
let finalAdjustmentKey=null;
const adjustmentKey=ctx=>`${ctx.data.task.id}:${ctx.student?.id||0}`;

function reviewPage(){
  const course=offering();
  const data=state.review;
  const config=title('期末作品','评阅期末作品，按个人保存分数和点评。',data?
    '':course?btn('设置考核任务','courses',{className:'primary',glyph:'courses'}):'');
  if(!course) return config+`<section class="panel">${empty('请先导入课表并建立考核任务。')}</section>`;
  const tools=`<div class="review-tools"><select id="review-course" aria-label="评阅课程">${termOfferings().map(o=>option(o.id,o.name,course.id)).join('')}</select>${data?`<select id="review-task" aria-label="考核任务">${reviewTasks().map(t=>option(t.id,t.title,state.task)).join('')}</select><select id="review-section" aria-label="按教学班筛选"><option value="0">所有教学班</option>${course.sections.map(s=>option(s.id,s.code,state.section)).join('')}</select>${btn('管理分组','groups')}${btn('匹配文件','files')}`:''}</div>`;
  if(!data) return config+tools+`<section class="panel">${empty('这门课程暂无期末作品任务。可在课程管理中添加。')}</section>`;

  const ctx=reviewContext();
  const {group,student}=ctx;
  const files=student?ctx.files.filter(file=>file.enrollment_id===student.id):ctx.files;
  const usesFilm=data.task.rubric.film||course.name.includes('影视灯光设计');
  const groupFilm=group&&!student&&usesFilm;
  const filmRecord=data.films?.find(record=>record.group_id===group?.id);
  const filmResult=filmRecord?.effective||filmRecord?.official;
  const report=student?reportScoringContext(ctx):null;
  const separateReport=Boolean(report?.reportConfig);
  const adjustFinal=student&&usesFilm&&(!separateReport||finalAdjustmentKey===adjustmentKey(ctx));
  const reportButtons=student?`<div class="actions">
    ${btn('查看评分标准','standard-view',{className:'small',data:'data-scope="report"'})}
    ${separateReport&&usesFilm&&filmResult?btn(adjustFinal?'返回报告评分':'期末分调节','toggle-final-adjustment',{className:'small'}):''}
    </div>`:'';
  const comment=student&&data.memberComments?.[student.id];
  const summary=student?`<div class="callout small" id="member-comment" style="white-space:pre-wrap" ${comment?'':'hidden'}>${safe(comment||'')}</div>`:'';
  const scoreTitle=separateReport?(adjustFinal?'期末分调节':'个人创作报告'):student?'个人评分':group?'小组参考评分':'评分';
  const scoreBody=adjustFinal?reportAdjustmentForm(ctx):separateReport?scoreForm(report):
    student||group?scoreForm(ctx):empty('选择评阅对象后开始评分。');
  const byId=new Map(data.students.map(s=>[s.id,s]));
  const memberIds=new Set(data.groups.flatMap(g=>g.members.map(m=>m.enrollment_id)));
  const graded=new Set(data.task.rubric.report?data.reports.map(s=>s.enrollment_id):
    data.scores.filter(s=>s.enrollment_id&&s.score!=null).map(s=>s.enrollment_id));
  const studentRow=(s,g=0)=>`<button class="list-button ${g?'indent':''} ${student?.id===s.id?'active':''}" data-action="select-student" data-id="${s.id}" data-group="${g}"><span><strong>${safe(s.name)}</strong></span>${graded.has(s.id)?tag('已评','good'):''}</button>`;
  const filtered=s=>s&&(!state.section||s.section_id===state.section);
  const groups=data.groups.filter(g=>!state.section||g.section_id===state.section||g.members.some(m=>filtered(byId.get(m.enrollment_id))));
  const independent=data.students.filter(s=>!memberIds.has(s.id)&&filtered(s));
  const reviewFile=files.find(f=>f.id===state.file) || (student&&files.find(f=>f.enrollment_id===student.id)) || files.find(f=>f.kind==='视频') || files[0];
  const selectedCount=group?group.members.filter(m=>graded.has(m.enrollment_id)).length:0;
  const contextLabel=student?`${student.name} · ${student.section_code}`:group?.label||'';
  const mediaFlags=reviewFile&&reviewFile.kind!=='视频'?fileFlags(reviewFile):[];
  let previewDetail='';
  if(reviewFile?.kind==='视频'){
    const {duration,width,height}=reviewFile.metadata;
    previewDetail=[duration?`${Math.floor(duration/60)} 分 ${Math.floor(duration%60)} 秒`:'',width&&height?`${width} × ${height}`:''].filter(Boolean).join(' · ');
  }
  return config+tools+`<div class="review-grid unified-review">`+`<section class="panel">${header('小组与学生',`${groups.length} 组 · ${data.students.filter(filtered).length} 人`)}<div class="queue">${groups.map(g=>{
    const members=g.members.map(m=>byId.get(m.enrollment_id)).filter(filtered);
    const selected=group?.id===g.id;

    return `<button class="list-button ${selected&&!student?'active':''}" data-action="select-group" data-id="${g.id}"><span><strong>${safe(g.label)}</strong></span>${icon('chevron')}</button>${selected?members.map(s=>studentRow(s,g.id)).join(''):''}`;
  }).join('')}${independent.length?`<details ${group?'':'open'}><summary class="queue-label">${groups.length?'未分组学生':'学生名单'} · ${independent.length} 人</summary>${independent.map(s=>studentRow(s)).join('')}</details>`:''}${!groups.length&&!independent.length?empty('请先导入学生名单或扫描作品。'):''}</div></section>`+
    (groupFilm?groupFilmView(group):`<section class="panel">${header('作品预览',contextLabel||'从左侧选择小组或学生')}${reviewFile?`<div class="preview-toolbar"><select id="preview-file" aria-label="选择预览文件">${files.map(f=>option(f.id,`${f.enrollment_id?'个人':f.group_id?'小组':'作品'} · ${f.name}`,reviewFile.id)).join('')}</select>${btn('打开原件位置','work-open-location',{className:'small',data:`data-id="${reviewFile.id}"`})}</div><div class="preview">${mediaView(reviewFile)}</div><div class="preview-info">${[reviewFile.kind,reviewFile.match,previewDetail].filter(Boolean).map(safe).join(' · ')}${mediaFlags.length?`<div class="section-gap">${mediaFlags.map(flag=>tag(flag,'warn')).join(' ')}</div>`:''}</div>`:`<div class="preview"><div class="big-empty">${icon('file')}<p>${student?'暂无关联作品，请检查文件匹配。':group?'此组暂无可预览文件。':'选择小组或学生后查看作品。'}</p></div></div>`}</section>`+
    `<section class="panel score-panel">${header(scoreTitle,group?`${selectedCount} / ${group.members.length} 人已评分`:'',reportButtons)}<div class="panel-body">${filmResult?`<div class="callout small">小组成片计分 ${filmResult.total} / ${filmResult.rubric.max}${filmResult.final?`<p>${safe(filmResult.final)}</p>`:''}</div>`:''}${summary}${scoreBody}</div></section>`)+`</div><div class="form-actions">${btn('导出期末作业点评表','export-appraisals',{className:'primary'})}</div>`;
}
function reportScoringContext(ctx){
  const {data,student}=ctx;
  const score=data.reports?.find(record=>record.enrollment_id===student?.id);
  const config=score?.config||data.task.rubric.report;
  if(!config)return ctx;
  const levels=config.levels.map(level=>({...level,words:[]}));
  const dimensions=config.dimensions.map(dimension=>({name:dimension.name,max:dimension.max,scope:'个人',
    words:levels.map((_,i)=>dimension.items.map(item=>item.words[i]))}));
  const task={...data.task,mode:'分项评分',rubric:{max:config.max,levels,dimensions}};
  return {...ctx,data:{...data,task},score,reference:null,reportConfig:config};
}
function activeScoringContext(){
  const ctx=reviewContext();
  return ctx.student&&!state.draft?.report?reportScoringContext(ctx):ctx;
}
function scoreDraftKey(ctx){
  return [ctx.reportConfig?'report-score':'score',ctx.data.task.id,ctx.student?.id||0,ctx.group?.id||0].join(':');
}
function scoreDimensions(ctx){
  const rubric=ctx.data.task.rubric;
  return ctx.data.task.mode==='综合评分'?[]:rubric.dimensions.filter(d=>ctx.student||d.scope==='小组');
}
function scoringMaximum(rubric){return rubric.max ?? 100;}
function supportsStoredScore(score,task){
  const structure=rubric=>rubric.dimensions.map(d=>[d.name,Number(d.max),d.scope]);
  return score?.rubric?.mode===task.mode && scoringMaximum(score.rubric)===scoringMaximum(task.rubric) &&
    (task.mode==='综合评分' || JSON.stringify(structure(score.rubric))===JSON.stringify(structure(task.rubric)));
}
function createDraft(ctx, useReference=false){
  const {score,reference,data}=ctx;
  const dimensions=scoreDimensions(ctx);
  const activeScore=useReference?reference:score;
  const compatible=supportsStoredScore(activeScore,data.task);
  let groupIndex=0;
  const parts=dimensions.map((d,i)=>compatible?(useReference?(d.scope==='小组'?activeScore.parts[groupIndex++]??null:null):activeScore.parts[i]??null):null);
  const phrases=useReference?[]:(score?.appraisal||'').split('；').map(reviewPhrase);
  const tags=data.task.rubric.dimension_tags===true;
  const selectedTags=tags?dimensions.map(dim=>dim.words[0].map((_,j)=>j).filter(j=>
    dim.words.some(band=>band[j]&&phrases.some(phrase=>phrase.split('，').includes(reviewPhrase(band[j])))))):[];
  return {tags,selectedTags,key:scoreDraftKey(ctx),reportConfig:ctx.reportConfig,score:(!dimensions.length&&compatible)?activeScore.score:null,
          importedTotal:!useReference&&compatible&&activeScore.rubric.total_only&&dimensions.length?activeScore.score:null,
          parts,note:score?.teacher_note||'',seed:phrases,choices:[],overallChoices:[],signature:null,dirty:useReference};
}
function reportAdjustmentForm(ctx){
  const {data,group,student,score}=ctx;
  const film=data.films?.find(row=>row.group_id===group?.id);
  if(!film?.official)return empty('请先确认所属小组成片评分，再评个人报告。');
  const key=`report:${data.task.id}:${student.id}:${group.id}`;
  const previous=score?.rubric?.film_adjustment;
  const effective=film.effective||film.official;
  const base=effective.total*100/effective.rubric.max;
  if(state.draft?.key!==key){
    state.draft={key,report:true,adjustment:previous?.points??null,note:score?.teacher_note||'',dirty:false};
  }
  const d=state.draft;
  return `<div class="field-stack"><label class="label"><span>报告调节分（−10 至 +10）</span>
    <input type="range" min="-10" max="10" step="1" value="${d.adjustment??0}" aria-label="报告调节分" data-report-adjustment></label>
    <label class="label"><span>输入整数调节分</span><input type="number" min="-10" max="10" step="1" value="${d.adjustment??''}" data-report-adjustment></label>
    <p id="report-result">${reportResult(base,d.adjustment)}</p>
    ${textArea('report-note','教师补充评语',d.note,2)}${btn('AI 生成评语','ai-review',{className:'small',data:'data-scope="report"'})}
    <output id="review-save-status" aria-live="polite">${previous?'已保存':'待评阅'}</output>
    ${previous&&previous.base!==base?'<p class="subtle">成片分已更新，个人期末分已按原调节分重新计算。</p>':''}
    ${score?btn('评分历史','history',{className:'small',data:`data-id="${score.id}"`}):''}
    ${btn('重试保存','review-retry',{data:'hidden'})}${btn('评阅下一位','review-next')}</div>`;
}
function reportResult(base,adjustment){
  if(adjustment===null)return '个人期末分待评定';
  const total=Math.max(0,Math.min(100,Math.round((base+adjustment)*100)/100));
  return `成片 ${natural(base)} ${adjustment<0?'−':'+'} ${Math.abs(adjustment)} ＝ ${total} 分${adjustment===-10?' · 未交报告':''}`;
}
function scoreForm(ctx){
  const {student,group,score,reference,data}=ctx, task=data.task, dimensions=scoreDimensions(ctx);
  const key=scoreDraftKey(ctx);
  if(!state.draft || state.draft.key!==key) state.draft=createDraft(ctx);
  const d=state.draft;
  const incompatible=score&&!supportsStoredScore(score,task);
  const pendingDimensions=task.mode==='综合评分'&&task.rubric.dimensions.some(item=>!item.max);
  if(task.mode==='分项评分' && !dimensions.length) return empty('当前评分标准仅包含个人维度，请选择学生评分。');
  const inputs=dimensions.length?dimensions.map((dim,i)=>[dim.name,dim.max,d.parts[i],i]):[[student?'综合得分':'参考得分',scoringMaximum(task.rubric),d.score,-1]];
  return `<form id="score-form" data-form="score" class="field-stack" style="gap:7px">${incompatible?`<div class="callout warn small">规则有更新。保存新分之前可在评分历史中查看原记录。</div>`:''}${score?.rubric?.total_only?`<div class="callout small">学习通总分 ${natural(score.score)} / ${natural(scoringMaximum(score.rubric))}${dimensions.length?' · 分项待评分':''}</div>`:''}${supportsStoredScore(reference,task)?btn(`套用小组参考 ${natural(reference.score)} 分`,'apply-reference',{className:'small'}):''}`+
    (pendingDimensions?`<div class="callout small">各项满分待确认。${btn('核对分项满分','task-edit',{className:'small',data:`data-id="${task.id}"`})}</div>`:'')+
    inputs.map(([label,max,value,index])=>`<div class="range-line"><label><span class="score-line"><strong>${safe(label)}</strong><output id="score-value-${index}">${value===null?'—':natural(value)} / ${natural(max)}</output></span><input type="range" aria-label="${safe(label)}" min="0" max="${max}" step="1" value="${value??0}" data-score-index="${index}"></label><button type="button" class="plain" data-action="set-number" data-id="${index}" title="输入准确分数">输入分数</button></div>`+(d.tags?`<div class="film-tags" data-dimension-tags="${index}"></div>`:'')).join('')+
    `<div class="score-line"><strong>${ctx.reportConfig?'个人报告得分':student?'个人成绩':'小组参考分'}</strong><output id="total-score" class="big">—</output></div><div class="grade-words" id="grade-words">拖动评分滑块后生成评语。</div>${textArea('note','教师补充评语',d.note,2,'补充亮点或需要改进之处')}${btn('AI 生成评语','ai-review',{className:'small'})}<div class="form-error" role="alert"></div><div class="score-buttons"><output id="review-save-status" aria-live="polite">${score?'已保存':'待完善'}</output><div class="actions">${student?btn('评阅下一位','review-next'):''}${btn('重试保存','review-retry',{data:'hidden'})}${score&&!ctx.reportConfig?btn('评分历史','history',{className:'small',data:`data-id="${score.id}"`}):''}</div></div>${score?`<p class="score-meta">已保存 ${natural(score.score)} 分 · ${safe(shortDate(score.saved_at))}</p>`:''}</form>`;
}
function gradeOptions(){
  if(!state.draft||!state.review) return null;
  const ctx=activeScoringContext(), levels=ctx.data.task.rubric.levels, dimensions=scoreDimensions(ctx), draft=state.draft;
  const maximum=scoringMaximum(ctx.data.task.rubric);
  const levelIndex=score=>levels.findIndex(level=>score+1e-8>=level.min);
  const imported=dimensions.length>0 && draft.importedTotal!=null && draft.parts.every(part=>part==null);
  if(dimensions.length && !imported && draft.parts.some(part=>part==null)) return null;
  const max=dimensions.length&&!imported?dimensions.reduce((sum,d)=>sum+d.max,0):maximum;
  const sum=imported?draft.importedTotal:dimensions.length?draft.parts.reduce((a,b)=>a+b,0):draft.score;
  if(sum==null) return null;
  const level=levelIndex(sum/max*maximum);
  const indices=imported?[]:dimensions.map((d,i)=>levelIndex(draft.parts[i]/d.max*maximum));
  const sets=indices.map((index,i)=>dimensions[i].words[index]||[]);
  return {sum,max,level:levels[level].name,overall:levels[level].words,sets,signature:[imported,level,...indices].join(','),imported};
}
const reviewPhrase=phrase=>phrase.replace(/[。；]+$/,'');
function refreshAppraisal(){
  const draft=state.draft, output=$('#appraisal-preview');
  if(output){
    const phrases=[...draft.overallChoices,...draft.choices.flat()].filter(Boolean).map(reviewPhrase);
    output.textContent=[phrases.length?[...new Set(phrases)].join('；')+'。':'',draft.note.trim()].filter(Boolean).join('\n');
  }
}
function refreshScoreWords(first=false){
  const area=$('#grade-words'), total=$('#total-score');
  if(!area||!total||!state.draft) return;
  const result=gradeOptions(), draft=state.draft;
  const ctx=activeScoringContext(), dimensions=scoreDimensions(ctx);
  const levels=ctx.data.task.rubric.levels, maximum=scoringMaximum(ctx.data.task.rubric);
  const choices=dimensions.map((d,i)=>{
    if(draft.parts[i]==null)return null;
    const level=levels.find(l=>draft.parts[i]/d.max*maximum+1e-8>=l.min);
    return level&&{level:level.name,words:d.words[levels.indexOf(level)]||[]};
  });
  if(draft.tags){
    draft.choices=choices.map((choice,i)=>{
      const panel=$(`[data-dimension-tags="${i}"]`);
      if(!panel||!choice)return [];
      const selected=draft.selectedTags[i];
      panel.innerHTML=`<span class="subtle">${safe(choice.level)}</span>`+choice.words.map((word,j)=>
        btn(word,'dimension-tag',{className:selected.includes(j)?'small primary':'small',
          data:`data-index="${i}" data-id="${j}" aria-pressed="${selected.includes(j)}"`})).join('');
      return choice.words.filter((_,j)=>selected.includes(j));
    });
    draft.overallChoices=[];
    total.textContent=result?`${natural(result.sum)} / ${natural(result.max)}`:'—';
    area.innerHTML='<output id="appraisal-preview" class="appraisal-preview" aria-label="点评预览"></output>';
    refreshAppraisal();
    return;
  }
  const selector=(set,i)=>set.length?`<label class="dimension-word"><span>${safe(dimensions[i].name)} · ${safe(choices[i].level)}</span><select aria-label="${safe(dimensions[i].name)}的评语" data-choice="${i}">${set.map(phrase=>option(phrase,phrase,draft.choices[i])).join('')}</select></label>`:'';
  if(!result){
    total.textContent='—';
    draft.signature=null;
    draft.choices=choices.map((choice,i)=>choice?.words.includes(draft.choices[i])?draft.choices[i]:choice?.words[0]||'');
    area.innerHTML=choices.map((choice,i)=>choice?selector(choice.words,i):'').join('')||'完成评分项后生成评语。';
    return;
  }
  total.textContent=`${natural(result.sum)} / ${natural(result.max)}`;
  if(result.signature!==draft.signature){
    const available=result.overall.filter(phrase=>draft.overallChoices.includes(phrase)||draft.seed.includes(reviewPhrase(phrase)));
    draft.overallChoices=available.length?available:[...result.overall];
    draft.choices=result.sets.map((set,i)=>set.includes(draft.choices[i])?draft.choices[i]:
      set.find(phrase=>draft.seed.includes(reviewPhrase(phrase)))||set[0]||'');
    draft.seed=[];
    draft.signature=result.signature;
    first=true;
  }
  if(first){
    area.innerHTML=`<strong>${safe(result.level)}${result.overall.length?' · 总分档评语':''}</strong>`+
      result.overall.map((phrase,i)=>`<label><input type="checkbox" data-overall-choice="${i}" ${draft.overallChoices.includes(phrase)?'checked':''}><span>${safe(phrase)}</span></label>`).join('')+
      result.sets.map(selector).join('')+
      '<output id="appraisal-preview" class="appraisal-preview" aria-label="点评预览"></output>';
  }
  refreshAppraisal();
}
function scheduleDialog(){
  showDialog('导入学期课表',form('schedule-preview',field('term','学年学期（课表缺失时填写）',state.term,'placeholder="如 2026-2027学年第一学期"')+rawInput('schedule',null,state.term)+
    '<p class="subtle">支持 .xls、.xlsx、.csv、.tsv。解析后先核对教学班，再确认导入。</p>','解析并预览'));
}
function showSchedulePreview(rows, source){
  showDialog('确认课表导入',form('schedule-import',`<input type="hidden" name="path" value="${safe(source.path)}"><input type="hidden" name="term" value="${safe(source.term)}">
    <p>识别出 ${new Set(rows.map(r=>r.course_code)).size} 门课程、${rows.length} 个教学班。取消勾选可跳过对应班级。</p>
    <div class="table-wrap"><table><thead><tr><th>导入</th><th>课程</th><th>教学班</th><th>人数</th></tr></thead><tbody>${rows.map(r=>`<tr><td><input type="checkbox" name="selected" value="${safe(JSON.stringify([r.term,r.course_code,r.code]))}" aria-label="导入 ${safe(r.code)}" checked></td><td>${safe(r.course)}<span class="row-sub">${safe(r.term)}</span></td><td>${safe(r.code)}<span class="row-sub">${safe(r.name)}</span></td><td>${r.expected??'—'}</td></tr>`).join('')}</tbody></table></div>
    <label><input type="checkbox" name="projects" checked> 同时创建本地归档项目与材料目录</label>`,'确认导入'),true);
}
function planDialog(){
  const o=offering(), p=o.plan;
  const weight=(n,label)=>field(n,label,p[n],'type="number" min="0" max="100" step="0.01" placeholder="待确认"');
  showDialog('编辑课程考核方案',form('plan',`<div class="form-grid">${weight('process','过程成绩 %')}${weight('final','期末成绩 %')}</div><div class="form-grid three">${weight('attendance','考勤权重 %')}${weight('assignments','平时作业权重 %')}${weight('participation','课堂表现权重 %')}</div>${select('method','考核方式',option('','待确认',p.method)+['个人作品考核','小组作品考核','试卷考试','个人与小组混合考核'].map(v=>option(v,v,p.method)).join(''))}${field('source','方案依据',o.plan_source)}${textArea('notes','备注',p.notes)}<p class="subtle">未确认的权重可留空。填写同一组全部权重后，合计须为 100%。</p>`));
}
const TASK_KINDS=['平时作业','期末作品'];
const DOCUMENT_EXTENSIONS=/\.(docx?|pdf|txt|md)$/i;
let taskEditor;
let importDraft;
let newTaskDraft;
const taskPrompt=`# 高校教师归档助手｜作品类课程评分标准转换提示词

我会上传一门作品类课程的原试卷、任务书及已有评分标准。请提取考核要求和已确定的评分规则，生成可导入「高校教师归档助手」的 Word（.docx）文档。

## 一、先核对原材料

1. 提取课程名称、考核题目、提交物、评阅对象、总分、维度分值、等级及分数区间。保留试卷明确规定的时长、数量、规格、材料和原创性要求。
2. 以原试卷或教师确认的标准为准。原文已有几个维度、几个等级，就沿用几个。区分某份评分标准内部的分值与各成绩计入期末总评的比例。作品和报告均需评阅时，分别生成 Word。
3. 如果缺少维度分值、等级边界，或两份材料互相冲突，先指出具体缺项和原文位置，并给出待确认方案。允许从考核要求提炼细分指标和评语。新增分值、分档或合成权重须经确认后再写入正式导入稿。

## 二、按评阅对象选择 Word 格式

### A. 小组视频成片或个人创作报告

每份 Word 使用可编辑的原生表格，表头单行、单元格独立。按以下顺序排版。

1. 评分维度表。列名为「评分维度」「满分（分）」「评价重点」。每个维度占一行，填入正整数满分。小组视频成片标准合计 100 分。个人报告沿用已确认的独立满分。原卷分制需要换算时，先说明换算关系，遇到取整取舍时请教师确认。
2. 档次表。第一列为「档次」，第二列按对象填写「成片总分」或「报告总分」，后续每列使用一个维度的完整名称，和维度表一致。各档从高到低排列，总分区间覆盖 0 分至满分。区间写成 90–100，单一分值写成 11。
3. 细分指标表。每个维度一张表，表格正上方用独立段落写「维度名称（满分分值）」，例如「视觉表达（25分）」。表头首列写「细分指标」，其余列写「等级名称（该维度的分数区间）」，例如「优秀（23–25分）」。首行数据写「分档标准」，横向填写各档的整体表现描述。后续每行写一项细分指标，每个等级填一条短评语。小组视频成片每个维度设 1–8 项指标，每条短评语最多 15 字。

分档算法。每档的维度下限＝向上取整（该档总分下限 × 维度满分 ÷ 标准总满分）。最高档的上限是维度满分，其余档的上限是上一档下限减 1。最低档从 0 分起。例如总满分为 100、优秀从 90 分起时，满分 25 的维度优秀档是 23–25 分。若某一档分不到任何整数，或原卷规定的分项区间与换算结果冲突，请指出具体维度和档次，供教师确认。

### B. 个人作品或非视频小组作品

生成适合通用任务导入的 Word，依次使用「考核题目」「考核要求」「提交要求」「评分标准」作为正文标题。评分标准开头写「评分标准：满分〔数字〕分」，每个维度另起一行写「〔维度名称〕：〔数字〕分」，随后按从高到低逐档写「优秀（90–100分）：〔该档综合评语〕」这种格式。等级名称和区间以原卷为准。

在交付说明中标明评分对象是个人还是小组，供教师在导入预览时核对。细分指标及逐档短评语如需保留，附为单独的评阅参考，并注明需要在系统里核对或手动配置。

## 三、写可直接使用的评分描述

每条评语对应能从作品或报告中观察到的证据。同一个指标的各档围绕同一表现逐级区分。例如「信息层级」可写「主次清楚，阅读顺序明确」或「标题与正文层级混乱」。报告评语聚焦原任务要求中的设计依据、过程、调整和个人贡献。细分指标用于观察和选择评语，分数按一级维度填写。

## 四、交付前核对

核对维度分值合计、总分和分项区间、跨表同名、等级顺序以及每条评语是否齐全。分项表中的区间必须与档次表逐格一致。交付可编辑的 .docx，文件名为「《课程名称》＋评阅对象＋评分标准」。另用几行说明原卷规则、已确认的换算或细化，以及建议使用的导入入口。
`;

const standardNames={film:'小组成片评分标准',report:'个人创作报告评分标准'};
let standardEditor;

function standardButtons(task){
  if(!task.id||task.kind!=='期末作品') return '';
  return `<div class="actions">${Object.entries(standardNames).map(([scope,label])=>
    btn(label,'standard-edit',{className:'small',data:`data-id="${task.id}" data-scope="${scope}"`})).join('')}</div>`;
}
function standardSource(config){
  return config?.source_id?`<a class="subtle" href="/api/source-file/${config.source_id}?download=1">${safe(config.source_name)}</a>`:'';
}
function standardRanges(config){
  const total=config.max;
  const dimensions=config.dimensions;
  const range=(i,maximum)=>{
    if(!total||!maximum||config.levels[i].min==null||(i&&config.levels[i-1].min==null)) return '—';
    const lower=Math.ceil(config.levels[i].min*maximum/total);
    const upper=i?Math.ceil(config.levels[i-1].min*maximum/total)-1:maximum;
    return lower>upper?'—':lower===upper?String(lower):`${lower}–${upper}`;
  };
  return `<p class="subtle">维度满分合计 ${dimensions.reduce((sum,d)=>sum+(d.max??0),0)} / ${total??'—'} 分</p>
    <div class="table-wrap standard-table"><table><thead><tr><th>档次</th><th>总分</th>${dimensions.map(d=>`<th>${safe(d.name||'维度')}（${d.max??'—'} 分）</th>`).join('')}</tr></thead>
    <tbody>${config.levels.map((level,i)=>`<tr><th scope="row">${safe(level.name||'待命名')}</th><td>${range(i,total)}</td>${dimensions.map(d=>`<td>${range(i,d.max)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function standardMatrix(dimension,levels,index,editable){
  const hasStandards=editable||dimension.standards?.some(Boolean);
  const content=(label,values,prefix)=>`<tr><th scope="row">${label}</th>${levels.map((level,j)=>`<td>${editable?
    `<textarea name="${prefix}-${j}" aria-label="${safe(level.name+'评语或标准')}" rows="2">${safe(values?.[j]||'')}</textarea>`:
    safe(values?.[j]||'')}</td>`).join('')}</tr>`;
  return `<div class="table-wrap standard-table"><table><thead><tr><th>细分指标</th>${levels.map((level,j)=>
    `<th data-standard-grade="${j}">${safe(level.name||'待命名')}</th>`).join('')}</tr></thead><tbody>
    ${hasStandards?content('分档标准',dimension.standards,`standard-${index}`):''}
    ${dimension.items.map((item,i)=>content(editable?`<input name="item-${index}-${i}" value="${safe(item.name)}" aria-label="细分指标" required>
      ${btn('移除指标','standard-change',{className:'small',data:`data-change="remove-item" data-index="${index}" data-item="${i}"`})}`:safe(item.name),
      item.words,`word-${index}-${i}`)).join('')}</tbody></table></div>`;
}
function drawStandardEditor(){
  const {config,scope,task,document,back}=standardEditor;
  const actions=back?btn('返回任务','standard-back',{className:'small'}):'';
  const button=(label,change,index='')=>btn(label,'standard-change',{className:'small',data:`data-change="${change}" data-index="${index}"`});
  const number='type="number" min="1" max="10000" step="1" required';
  showDialog(standardNames[scope],form('standard-save',`
    <div class="actions">${actions}${btn('AI 识别 / 拟定','ai-rubric',{className:'small',data:`data-scope="${scope}"`})}${btn('导入 Word','standard-import',{className:'small',glyph:'upload'})}${document?tag('待保存：'+document.name):standardSource(config)}</div>
    <p class="subtle">${safe(task.title)}${scope==='film'?' · 按小组评阅':' · 按学生评阅，单独记录报告分'}</p>
    <div class="form-grid">${field('max','标准满分',config.max,scope==='film'?number+' readonly':number)}</div>
    <section class="field-stack"><div class="actions"><strong>评分等级</strong>${button('添加等级','add-level')}</div>
    ${config.levels.map((level,i)=>`<div class="form-grid three">
      ${field('grade-'+i,'等级名称',level.name,'required')}${field('limit-'+i,'总分下限',level.min,'type="number" min="0" max="10000" step="1" required')}
      <div>${config.levels.length>1?button('移除等级','remove-level',i):''}</div></div>`).join('')}
    <div id="standard-ranges">${standardRanges(config)}</div></section>
    <div class="actions"><strong>评分维度与短评语</strong>${button('添加维度','add-dimension')}</div>
    ${config.dimensions.map((dim,i)=>`<details class="rubric-card" data-standard-dimension="${i}" open><summary>${safe(dim.name||'新维度')} · ${dim.items.length} 项细分指标</summary>
      <div class="form-grid three">${field('dimension-'+i,'维度名称',dim.name,'required')}${field('points-'+i,'满分',dim.max,number)}
      <div>${button('移除维度','remove-dimension',i)}</div></div>
      ${standardMatrix(dim,config.levels,i,true)}
      <div>${button('添加指标','add-item',i)}</div></details>`).join('')}`,'保存评分标准'),true,true);
}
function readStandardEditor(){
  const formElement=$('[data-form="standard-save"]',dialog);
  if(!formElement)return;
  const config=standardEditor.config, values=new FormData(formElement);
  const value=key=>String(values.get(key)??'').trim();
  const number=key=>value(key)===''?null:Number(value(key));
  config.max=number('max');
  config.levels.forEach((level,i)=>{
    level.name=value('grade-'+i);
    level.min=number('limit-'+i);
  });
  config.dimensions.forEach((dimension,i)=>{
    dimension.name=value('dimension-'+i);
    dimension.max=number('points-'+i);
    dimension.standards=config.levels.map((_,j)=>value(`standard-${i}-${j}`));
    dimension.items.forEach((item,k)=>{
      item.name=value(`item-${i}-${k}`);
      item.words=config.levels.map((_,j)=>value(`word-${i}-${k}-${j}`));
    });
  });
}
async function openStandardEditor(task,scope,back=false){
  const request={task:task.id,offering:offering().id,scope};
  const result=await api('task-standard',{...request,phase:'load'});
  standardEditor={task,scope,request,back,revision:result.revision,document:null,
    config:result.config||{max:100,levels:[['优秀',90],['良好',80],['中等',70],['及格',60],['不合格',0]]
      .map(([name,min])=>({name,min})),dimensions:[]}};
  drawStandardEditor();
}
function standardEditorChange(button){
  readStandardEditor();
  const config=standardEditor.config, i=Number(button.dataset.index);
  const {change}=button.dataset, dim=config.dimensions[i];
  if(change==='add-level'||change==='remove-level'){
    const add=change==='add-level';
    if(add)config.levels.splice(0,0,{name:'',min:null});
    else config.levels.splice(i,1);
    config.dimensions.forEach(d=>{
      for(const column of [d.standards,...d.items.map(item=>item.words)]){
        if(add)column.unshift('');else column.splice(i,1);
      }
    });
  }else if(change==='add-dimension'){
    config.dimensions.push({name:'',max:null,items:[{name:'',words:config.levels.map(()=>'')}]});
  }else if(change==='remove-dimension')config.dimensions.splice(i,1);
  else if(change==='add-item')dim.items.push({name:'',words:config.levels.map(()=> '')});
  else if(change==='remove-item')dim.items.splice(Number(button.dataset.item),1);
  drawStandardEditor();
}
function viewStandard(scope){
  const ctx=reviewContext();
  const config=scope==='film'?filmDraft?.config||ctx.data.filmRubric:reportScoringContext(ctx).reportConfig;
  const content=config?standardSource(config)+standardRanges(config)+config.dimensions.map((dimension,i)=>
    `<details class="rubric-card section-gap"><summary>${safe(dimension.name)}（${dimension.max} 分）</summary>${standardMatrix(dimension,config.levels,i,false)}</details>`).join(''):
    empty('当前期末任务尚未设置个人创作报告标准。');
  showDialog(standardNames[scope],content+`<div class="form-actions">${btn('前往课程管理','standard-course')}</div>`,true);
}

function taskDialog(id=0){
  importDraft=null;
  newTaskDraft=null;
  const task=offering().tasks.find(t=>t.id===id);
  taskEditor=task ? structuredClone(task) : {id:0,title:'',kind:'平时作业',mode:'综合评分',requirements:'',rubric:{max:100,levels:[['优秀',90],['良好',80],['中等',70],['及格',60],['不合格',0]].map(([name,min])=>({min,name,words:[`本任务评定为${name}`]})),dimensions:[]}};
  taskEditor.rubric.max ??= 100;
  drawTaskEditor();
}
function backToNewTask(){
  if(!newTaskDraft)return false;
  taskEditor=newTaskDraft;
  newTaskDraft=null;
  importDraft=null;
  drawTaskEditor();
  return true;
}
function taskPromptDialog(){
  showDialog('提示词模板',`<label class="label"><span>作品类课程评分标准转换提示词</span>
    <textarea id="task-prompt" rows="17" readonly>${safe(taskPrompt)}</textarea></label>
    <div class="form-actions">${btn('返回新建任务','task-new-back')}${btn('复制','task-prompt-copy',{className:'primary'})}</div>`,true);
}
function taskImportDialog(taskId=0, previousKind=''){
  const sources=state.overview.sources.filter(s=>DOCUMENT_EXTENSIONS.test(s.label) &&
    (!s.offering_id||s.offering_id===offering().id));
  showDialog('导入考核文档',form('task-document',`<input type="hidden" name="task" value="${taskId}">
    ${select('kind','任务类别',option('','自动识别',previousKind)+TASK_KINDS.map(v=>option(v,v,previousKind)).join(''))}
    <label class="label"><span>从电脑选择文件</span><input class="task-file" type="file" name="file" accept=".doc,.docx,.pdf,.txt,.md"><small>Word、文字版 PDF、TXT 或 Markdown，最大 16 MB。</small></label>
    ${sources.length?select('source','或使用已登记资料',option('','选择已登记文档')+sources.map(s=>option(s.id,s.label)).join('')):''}
    ${textArea('text','或粘贴任务与评分标准','',4,'可粘贴学习通作业说明或扫描件的识别文本。')}
    <p class="subtle">识别后可在保存前核对任务、各档分数和评语。</p>`,'开始识别'));
}
function drawTaskEditor(){
  const t=taskEditor;
  const words=list=>list.join('\n');
  const modes=['综合评分','分项评分'];
  const levels=t.rubric.levels;
  const matching = importDraft && offering().tasks.find(item=>item.title===t.title);
  const importDetails=importDraft ? `<div class="callout small"><strong>${safe(importDraft.name || '粘贴的文字')}</strong><br>请核对识别结果。确认保存后，评分档次和评语会用于作品评阅。</div>
    ${importDraft.warnings.map(w=>`<div class="callout warn small">${safe(w)}</div>`).join('')}
    ${!t.id && matching?`<div class="callout warn small">已有同名任务，可选择更新该任务，或更改任务名称后新建。</div>`:''}
    ${offering().tasks.length?select('destination','保存到',option(0,'新建考核任务',t.id)+offering().tasks.map(item=>option(item.id,`更新 ${item.title}`,t.id)).join('')):''}
    ${newTaskDraft?`<div>${btn('返回新建任务','task-new-back',{className:'small'})}</div>`:''}
    <details class="source-text"><summary>查看提取的原文</summary><pre>${safe(importDraft.text)}</pre></details>` :
    !t.id?`<div class="actions">${btn('提示词模板','task-prompt',{className:'small'})}${btn('导入文档并识别','task-new-document',{className:'small',glyph:'upload'})}</div>`:
    `<div class="actions">${btn('从文档识别','task-document',{className:'small',glyph:'upload',data:`data-id="${t.id}"`})}${t.document_name?`<a href="/api/source-file/${t.document_id}?download=1" class="subtle">${safe(t.document_name)}</a>`:''}</div>`;
  showDialog(importDraft?'核对识别结果':t.id?'编辑评分标准':'新建考核任务',form('task',`
    ${importDetails}
    ${btn('AI 识别 / 拟定评分标准','ai-rubric',{className:'small'})}
    ${!importDraft?standardButtons(t):''}
    <div class="form-grid">${field('title','任务名称',t.title,'required')}${select('kind','任务类别',option('','请选择',t.kind)+TASK_KINDS.map(v=>option(v,v,t.kind)).join(''))}
    ${select('mode','评分方式',modes.map(v=>option(v,v,t.mode)).join(''))}${field('maximum','任务满分',t.rubric.max,'type="number" min="0.0001" max="10000" step="any" required placeholder="请核对原文"')}</div>
    ${textArea('requirements','任务及提交要求',t.requirements,importDraft?4:2)}
    <p class="subtle">评分以各档分数下限为界。分项评分的各项满分须合计为任务满分。每行填一条评语。</p>
    <div class="panel-head"><h2>评分等级</h2>${btn('添加等级','add-level',{className:'small'})}</div>
    ${levels.map((l,i)=>`<div class="rubric-card"><div class="form-grid three">${field(`lname${i}`,'等级名称',l.name,'required')}${field(`lmin${i}`,'分数下限',l.min,'type="number" min="0" step="any" required')}
    <div>${levels.length>1?btn('移除此等级','remove-level',{className:'small',data:`data-id="${i}"`}):''}</div></div>
    ${l.sourceRange?`<small class="help">原文分数档 ${safe(l.sourceRange)}</small>`:''}${textArea(`lwords${i}`,'综合评分评语',words(l.words),2)}</div>`).join('')}
    <details ${!importDraft&&t.rubric.dimensions.length?'open':''}><summary class="muted-title">评分维度${t.rubric.dimensions.length?`（${t.rubric.dimensions.length} 项）`:''}</summary>
    <div class="panel-head"><h2>分项配置</h2>${btn('添加维度','add-dimension',{className:'small'})}</div>
    <div class="field-stack">${t.rubric.dimensions.map((d,i)=>`<div class="rubric-card"><div class="form-grid three">${field(`dname${i}`,'维度名称',d.name)}${field(`dmax${i}`,'满分',d.max,'type="number" min="0" step="any" placeholder="待确认"')}${select(`dscope${i}`,'评分对象',['个人','小组'].map(v=>option(v,v,d.scope)).join(''))}</div><div class="form-grid">${levels.map((l,j)=>textArea(`dwords${i}-${j}`,`${l.name || j+1}评语`,words(d.words[j] || []),2)).join('')}</div><div>${btn('移除此维度','remove-dimension',{className:'small',data:`data-id="${i}"`})}</div></div>`).join('')}</div></details>`,importDraft?'确认保存任务':'保存'),true,true);
}
function readTaskEditor(){
  const values=new FormData($('[data-form="task"]',dialog));
  const list=name=>String(values.get(name)||'').split('\n').map(word=>word.trim()).filter(Boolean);
  for(const key of ['title','kind','mode','requirements']) taskEditor[key]=String(values.get(key)||'');
  if(values.has('destination')) taskEditor.id=Number(values.get('destination'));
  taskEditor.rubric.max=values.get('maximum');
  taskEditor.rubric.levels=taskEditor.rubric.levels.map((l,i)=>({...l,name:String(values.get(`lname${i}`)||''),min:values.get(`lmin${i}`),words:list(`lwords${i}`)}));
  taskEditor.rubric.dimensions=taskEditor.rubric.dimensions.map((d,i)=>({name:String(values.get(`dname${i}`)||''),max:values.get(`dmax${i}`),scope:values.get(`dscope${i}`),words:taskEditor.rubric.levels.map((_,j)=>list(`dwords${i}-${j}`))}));
}
function readUpload(file){
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.addEventListener('load',()=>resolve(String(reader.result).split(',',2)[1]));
    reader.addEventListener('error',()=>reject(new Error('无法读取文件，请重新选择。')));
    reader.readAsDataURL(file);
  });
}
let assignmentDraft;
function reviewSectionOptions(selected=state.section){
  return option('','请选择教学班',selected)+offering().sections.map(s=>option(s.id,`${s.code} · ${s.name}`,selected)).join('');
}
function nextAssignmentTitle(){
  const tasks=state.assignmentSummary?.section.id===state.section?state.assignmentSummary.tasks:[];
  let number=tasks.length+1;
  while(tasks.some(task=>task.title===`第${number}次平时作业`)) number++;
  return `第${number}次平时作业`;
}
function showAssignmentUpload(){
  assignmentDraft=null;
  const section=sectionBy(state.section);
  showDialog('导入学习通平时成绩',form('assignment-inspect',`
    <p class="subtle">${safe(offering().name)} · ${safe(section?.code||'')}</p>
    ${field('title','本次作业名称',nextAssignmentTitle(),'required maxlength="100"')}
    ${rawInput('assignments',state.section)}
    <label class="label"><span>或上传其他位置的学习通成绩表</span><input type="file" name="file" accept=".xlsx,.xls,.csv,.tsv,.docx,.doc">
      <small>主要支持 Excel（.xlsx、.xls），最大 8 MB。也可读取 CSV、TSV 和 Word 表格。</small></label>
    <p class="subtle">自动读取学号、姓名和总分，核对后导入为本次作业。</p>`,'预览成绩'));
}
function showAssignmentPreview(result){
  const total=result.counts['可导入']||0;
  const skipped=result.rowCount-total;
  const details=`<p><strong>${safe(result.title)}</strong> · 可导入 ${total} 人${skipped?`，跳过 ${skipped} 条`:''}</p>
    ${result.rowCount>result.rows.length?`<p class="subtle">显示前 ${result.rows.length} 条，共 ${result.rowCount} 条。</p>`:''}
    <div class="table-wrap"><table><thead><tr><th>学号</th><th>姓名</th><th>分数</th>${skipped?'<th>核对结果</th>':''}</tr></thead>
      <tbody>${result.rows.map(row=>`<tr><td>${safe(row.number)}</td><td>${safe(row.name)}</td>
      <td>${safe(row.raw)}</td>${skipped?`<td>${safe(row.status)}</td>`:''}</tr>`).join('')}</tbody></table></div>`;
  const back=btn('重新选择','assignment-remap');
  showDialog('核对学习通成绩',total?`<form data-form="assignment-commit"><div class="field-stack">${details}<div class="form-error" role="alert"></div></div>
      <div class="form-actions">${back}<button type="submit" class="button primary">确认导入 ${total} 条</button></div></form>`:
    `<div class="field-stack">${details}<p class="subtle">当前没有可导入的成绩。</p></div><div class="form-actions">${back}</div>`,true);
}
function assignmentPayload(phase){
  return {...assignmentDraft,simple:true,phase};
}
function exportAppraisals(section){
  const name=state.page==='review-final'?'期末作业点评表':'平时作业点评表';
  if(state.page==='review-assignments'){
    if(state.assignmentSaving || assignmentChangeCount()) throw new Error('请先保存修改，再导出点评表。');
    return generateMaterial(section,'assignment',0,true);
  }
  if(state.draft?.dirty) throw new Error('请先保存当前评分，再导出点评表。');
  if(section) return generateMaterial(section,'appraisal',state.task,true);
  return showDialog(`导出${name}`,form('export-appraisals',select('section','教学班',reviewSectionOptions()),'下载 Excel'));
}
let folderGroupDraft=null;
function folderGroupStart(){
  showDialog('从文件夹生成分组',form('folder-group-read',select('section','默认教学班',offering().sections.map(s=>option(s.id,s.name,state.section)).join(''))+pathField('path','作品总文件夹或小组文件夹',true)+textArea('paths','更多小组文件夹（每行一个路径）','',3)+'<p class="subtle">无需先导入名单。读取后可全选小组，核对姓名、学号及班级。</p>','读取分组'),true);
}
function folderGroupView(){
 const d=folderGroupDraft;
 showDialog('核对文件夹分组',`<form data-form="folder-group-confirm"><div class="toolbar">${btn('全选小组','folder-all')}${btn('取消全选','folder-none')}</div><div class="field-stack section-gap">${d.groups.map((g,i)=>`<section class="rubric-card"><label><input type="checkbox" name="group-${i}" ${g.selected===false?'':'checked'}> ${safe(g.label)} · ${g.files.length} 个文件</label>${field('number-'+i,'组号',g.number||'','type="number" min="1"')}${field('label-'+i,'小组名称',g.label)}<p class="subtle">${safe(g.class_source)} · ${safe(g.issues.join('；'))}</p>${g.members.map((m,j)=>`<div class="form-grid three">${field(`name-${i}-${j}`,'姓名',m.name)}${field(`id-${i}-${j}`,'学号（可稍后补齐）',m.number)}${select(`section-${i}-${j}`,'教学班',offering().sections.map(s=>option(s.id,s.name,m.section)).join(''))}</div>`).join('')}${btn('补充成员','folder-member',{data:`data-id="${i}"`})}<details><summary>作品列表</summary>${g.files.map(f=>`<p class="subtle">${safe(f.name)}</p>`).join('')}</details></section>`).join('')}</div><div class="form-error" role="alert"></div><div class="form-actions"><button type="submit" class="button primary">生成分组并进入评阅</button></div></form>`,true);
}
function readFolderGroupEdits(){
 const form=$('[data-form="folder-group-confirm"]');if(!form)return;
 const v=new FormData(form);
 folderGroupDraft.groups.forEach((g,i)=>{g.selected=v.has('group-'+i);g.number=Number(v.get('number-'+i));g.label=String(v.get('label-'+i));g.members.forEach((m,j)=>{m.name=String(v.get(`name-${i}-${j}`));m.number=String(v.get(`id-${i}-${j}`));m.section=Number(v.get(`section-${i}-${j}`));});});
}
const studentLabel = student => `${student.name||'姓名待补'} · ${student.number||'学号待补'} · ${student.section_code}`;
const reviewStudentOptions = selected => option('','请选择学生',selected)+state.review.students.map(s=>option(s.id,studentLabel(s),selected)).join('');

function groupDialog(groupId=0){
  if(!state.section)return chooseReviewClass('groups');
  const people=state.review.students.filter(item=>item.section_id===state.section);
  const ids=new Set(people.map(item=>item.id));
  const groups=state.review.groups.filter(group=>group.section_id===state.section||group.members.some(member=>ids.has(member.enrollment_id)));
  const group=groups.find(item=>item.id===groupId);
  const selected=new Set(group?.members.map(item=>item.enrollment_id)||[]);
  const assigned=groups.reduce((count,item)=>count+item.members.filter(m=>ids.has(m.enrollment_id)).length,0);
  const rows=people.filter(person=>person.formalRoster||selected.has(person.id));
  const removeButton=(label,operation,groupId=0,studentId=0,disabled=false)=>btn(label,'group-remove-members',{
    className:'small',data:`data-operation="${operation}" data-group="${groupId}" data-id="${studentId}" ${disabled?'disabled':''}`});
  showDialog('管理分组',`<div class="toolbar">${groups.map(item=>btn(item.label,'group-edit-members',{data:`data-id="${item.id}"`})).join('')}${btn('新建小组','group-edit-members')}
    ${removeButton('清空本班分组名单','section',0,0,!assigned)}</div>
    ${form('group-members-save',`<input type="hidden" name="group" value="${group?.id||''}">`+field('label','小组名称',group?.label||'','required')+
    (group?`<div class="actions">${removeButton('清空本组成员','group',group.id,0,!selected.size)}</div>`:'')+
    `<div class="table-wrap field-stack">${rows.map(person=>`<div class="actions"><label><input type="checkbox" name="members" value="${person.id}" ${selected.has(person.id)?'checked':''}> ${safe(studentLabel(person))}${person.formalRoster?'':tag('待核对','warn')}</label>${selected.has(person.id)?removeButton('移除','member',group.id,person.id):''}</div>`).join('')||empty('请先在课程管理导入正式学生名单。')}</div>`,group?'保存小组':'建立小组')}
    <hr class="divider">${form('group-names-preview',
      `<p class="subtle">完整名单确认后将覆盖当前教学班的分组成员。核对学号、姓名和重复分组后方可保存。</p>`+
      textArea('text','粘贴完整分组名单',pastedGroupText,4,'第一组：张三、李四 或 学号 姓名')+
      `<label class="label"><span>或选择含组别、学号及姓名的 Excel / CSV 名单</span><input type="file" name="file" accept=".xls,.xlsx,.csv,.tsv"></label>`,'预览覆盖名单')}`,true);
}
async function refreshGroupReview(){
  state.draft=null;
  filmDraft=null;
  await loadReview();
  if(state.student){
    state.group=state.review.groups.find(g=>g.members.some(m=>m.enrollment_id===state.student))?.id||0;
  }
  draw();
}
let groupNamesDraft;
function groupNamesPreview(result){
  const rows=result.rows.map((row,i)=>`<tr><td>${safe(row.label)}</td><td>${safe(row.name)}</td><td>${safe(row.number||'')}</td>
    <td>${row.issue?tag(row.issue,'warn'):tag('匹配成功','good')}</td>
    <td>${row.resolvable?select('choice-'+i,'选择同名学生',option('','请选择')+
      row.candidates.map(person=>option(person.id,studentLabel(person))).join(''),''):safe(row.candidates.length===1?studentLabel(row.candidates[0]):'')}</td></tr>`).join('');
  const contents=`<p class="callout ${result.conflicts?'warn':''} small">旧名单 ${result.previous} 人，已明确匹配 ${result.matched} 人，新增 ${result.added} 人，移组 ${result.moved} 人，待移除（含待核对成员） ${result.removed} 人，冲突 ${result.conflicts} 条。</p>
    <div class="table-wrap"><table><thead><tr><th>小组</th><th>姓名</th><th>学号</th><th>核对结果</th><th>正式名册</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${result.removedStudents.length?`<details><summary>核对待移除成员（${result.removedStudents.length} 人）</summary><p>${result.removedStudents.map(p=>safe(p.name+' '+(p.number||''))).join('、')}</p></details>`:''}`;
  const back=btn('返回修改名单','group-names-back');
  showDialog('核对并覆盖分组名单',`<form data-form="group-names-confirm"><div class="field-stack">${contents}
    ${result.canConfirm?'<p class="subtle">确认后覆盖本班原分组名单，已移除成员的历史成绩和文件保留。</p>':'<p class="callout warn small">请修正全部冲突后再覆盖，当前旧名单仍保留。</p>'}
    <div class="form-error" role="alert"></div></div><div class="form-actions">${back}<button type="submit" class="button primary" ${result.canConfirm?'':'disabled'}>确认覆盖</button></div></form>`,true);
}
function chooseReviewClass(next){
  showDialog('选择教学班',form('review-class-pick',`<input type="hidden" name="next" value="${next}">`+
    select('section','教学班',offering().sections.map(section=>option(section.id,section.name)).join('')),'继续'));
}
let pastedGroupText='';
function isPending(file){
  return file.match.includes('待确认') || ['待','学号未匹配','学号与姓名冲突','学生','多个','重名'].some(term=>file.match.startsWith(term));
}
function reviewClassGroups(){
  const students=new Map(state.review.students.map(s=>[s.id,s.section_id]));
  return state.review.groups.filter(g=>(g.section_id===state.section||(!g.section_id&&g.members.length))&&
    g.members.every(m=>students.get(m.enrollment_id)===state.section));
}
function classWorkFiles(){
  const data=state.review;
  const students=new Set(data.students.filter(s=>s.section_id===state.section).map(s=>s.id));
  const groups=new Set(reviewClassGroups().map(g=>g.id));
  return data.files.filter(f=>f.enrollment_id?students.has(f.enrollment_id):!f.group_id||groups.has(f.group_id));
}
function filesDialog(filter='all'){
  const data=state.review;
  const rows=classWorkFiles().filter(f=>filter==='all'||(filter==='pending'&&isPending(f))||(filter==='issues'&&fileFlags(f).length));
  showDialog('匹配文件',`<div class="actions match-sources">${workSelectionSources()}${btn('核对已有作品','work-audit')}</div>
  <div class="toolbar"><label class="label"><span>文件范围</span><select id="file-filter">${[['pending','待匹配'],['issues','技术或重复提示'],['all','全部文件']].map(([v,l])=>option(v,l,filter)).join('')}</select></label><span class="count">${rows.length} 个文件</span></div><div class="table-wrap section-gap"><table><thead><tr><th>文件</th><th>当前关联</th><th>操作</th></tr></thead><tbody>${rows.map(f=>`<tr><td><span class="row-title">${safe(f.name)}</span><span class="row-sub">${safe(f.kind)}${f.available?'':' · 原件不可用'}</span></td><td>${safe(data.students.find(s=>s.id===f.enrollment_id)?.name || data.groups.find(g=>g.id===f.group_id)?.label || '—')}<span class="row-sub">${safe(f.match)}</span></td><td>${btn('编辑关联','file-match',{className:'small',data:`data-id="${f.id}"`})}</td></tr>`).join('')}</tbody></table></div>${rows.length?'':empty('当前范围内没有文件。')}`,true);
}
let workSelection=null,workSelectionBusy=false;
const workSelectionPageSize=100;
function workSelectionSources(append=false){
  return btn('按个人文件夹匹配','personal-folders',{className:'primary'})+
    btn('选择作品','work-choose',{data:append?'data-append="1"':''})+
    btn('匹配分组','work-match-groups');
}
let personalDraft=null;
async function previewPersonalFolders(paths){
  if(!paths.length)return;
  const scope={task:state.task,section:state.section,paths};
  workSelectionBusy=true;
  try{
    const result=await api('personal-folders-preview',scope);
    personalDraft={...scope,...result};
    const students=state.review.students.filter(s=>s.section_id===scope.section&&s.identity_status==='confirmed');
    const rows=result.folders.map((folder,i)=>{
      const selected=folder.issue?'':folder.student;
      const options=option('',folder.issue?'待确认 · 暂时跳过':'跳过',selected)+
        (folder.blocked?'':students.map(s=>option(s.id,s.name+' · '+s.number,selected)).join(''));
      return `<tr><td title="${safe(folder.path)}">${safe(folder.path.split(/[\\/]/).pop())}<span class="row-sub">${folder.files} 个文件</span></td>
        <td>${select('student-'+i,'整份归属',options)}</td>
        <td>${safe(folder.issue||'已匹配')}${folder.conflicts.map(c=>`<p class="subtle">${safe(c)}</p>`).join('')}</td></tr>`;
    }).join('');
    showDialog('核对个人文件夹',form('personal-folders-confirm',
      `<p>共 ${result.folders.length} 个文件夹，${result.shared} 个小组公共文件。待确认的文件夹默认跳过。</p>
      ${workSelectionWarnings(result.warnings)}<div class="table-wrap work-selection-table"><table>
      <thead><tr><th>文件夹</th><th>学生</th><th>匹配结果</th></tr></thead><tbody>${rows}</tbody></table></div>`,'确认保存'),true);
  }finally{workSelectionBusy=false;}
}
function workSelectionWarnings(warnings){
  if(!warnings.length) return '';
  return `<details class="work-warnings"><summary>读取提示：${warnings.map(w=>safe(w.kind)+' '+w.count+' 项').join('；')}</summary>${warnings.map(w=>`<p><strong>${safe(w.kind)} · ${w.count} 项</strong></p>${w.examples.map(e=>`<p class="subtle">${safe(e.path)}${e.error?' · '+safe(e.error):''}</p>`).join('')}`).join('')}</details>`;
}
function workSelectionView(){
  const draft=workSelection;if(!draft) return;
  const {rows}=draft,pages=Math.max(1,Math.ceil(rows.length/workSelectionPageSize));
  draft.page=Math.max(0,Math.min(draft.page,pages-1));
  const start=draft.page*workSelectionPageSize,visible=rows.slice(start,start+workSelectionPageSize);
  const selected=rows.filter(r=>r.selected&&!r.saved).length,failed=rows.filter(r=>r.error).length;
  showDialog('确认作品匹配',`<form data-form="work-selection-confirm"><div class="field-stack">
    <div class="actions match-sources">${workSelectionSources(true)}</div>
    <p class="subtle">包含所有子文件夹的视频和配套材料。可修改推荐关联；无法识别的作品可先登记为待匹配。原件保留在原位置。</p>
    ${workSelectionWarnings(draft.warnings)}
    <div class="toolbar work-selection-toolbar">${btn('全选','work-select-all')}${btn('取消全选','work-select-none')}<span id="work-selection-count" class="count">已选 ${selected} / ${rows.length} 个文件</span></div>
    ${draft.completed||failed?`<p class="callout ${failed?'warn':'small'}" role="status">已登记 ${draft.completed} 个；失败 ${failed} 个。${failed?'失败项的选择和修改已保留，请重新核对后再保存。':''}</p>`:''}
    <div id="work-selection-progress" class="subtle" role="status" aria-live="polite"></div>
    <div class="table-wrap work-selection-table"><table><thead><tr><th>选择</th><th>作品及相对目录</th><th>小组</th><th>学生</th><th>匹配结果</th></tr></thead>
    <tbody>${visible.map((row,n)=>{
      const i=start+n,disabled=row.saved?' disabled':'';
      return `<tr><td><input type="checkbox" data-work-row="${i}" data-work-field="selected" aria-label="选择${safe(row.name)}" ${row.selected&&!row.saved?'checked':''}${disabled}></td>
      <td><span class="row-title" title="${safe(row.path)}">${safe(row.name)}</span><span class="row-sub work-relative">${safe(row.relative||row.path)}</span><span class="row-sub">${safe(row.kind)}${row.baseline?' · 已登记':''}</span></td>
      <td><select data-work-row="${i}" data-work-field="group" aria-label="第 ${i+1} 个作品的小组"${disabled}>${option('','无',row.group)}${reviewClassGroups().map(g=>option(g.id,g.label,row.group)).join('')}</select></td>
      <td><select data-work-row="${i}" data-work-field="student" aria-label="第 ${i+1} 个作品的学生"${disabled}>${option('','无',row.student)}${state.review.students.filter(s=>s.section_id===state.section).map(s=>option(s.id,studentLabel(s),row.student)).join('')}</select></td>
      <td><span data-work-status>${row.saved?tag('已登记','good'):row.group!==row.originalGroup||row.student!==row.originalStudent?'已手动调整':safe(row.status)}</span>${row.baseline?.[4]?'<span class="row-sub">已有手动关联</span>':''}${row.error?`<span class="row-sub material-warning" role="alert">${safe(row.error)}</span>`:''}</td></tr>`;
    }).join('')}</tbody></table>${rows.length?'':empty('未发现可读取的作品文件，可查看读取提示或继续选择文件夹。')}</div>
    <div class="toolbar work-selection-pagination">${btn('上一页','work-select-page',{data:`data-id="${draft.page-1}"`+(draft.page===0?' disabled':'')})}<span>第 ${draft.page+1} / ${pages} 页 · 每页 100 条</span>${btn('下一页','work-select-page',{data:`data-id="${draft.page+1}"`+(draft.page>=pages-1?' disabled':'')})}</div>
    <div class="form-error" role="alert"></div></div><div class="form-actions">${failed?btn('重新核对失败项','work-select-recheck'):''}${btn(draft.completed?'完成':'取消','work-select-done')}
      <button type="submit" class="button primary" ${selected?'':'disabled'}>确认保存 ${selected} 个作品</button></div></form>`,true);
}
function workSelectionCount(){
  const count=workSelection.rows.filter(r=>r.selected&&!r.saved).length;
  $('#work-selection-count').textContent=`已选 ${count} / ${workSelection.rows.length} 个文件`;
  const submit=$('[data-form="work-selection-confirm"] button[type="submit"]');
  submit.disabled=!count||workSelectionBusy;submit.textContent=`确认保存 ${count} 个作品`;
}
async function workSelectionPreview(paths,task,panel,append=false){
  if(workSelectionBusy) return;
  const prior=append?workSelection:null,section=state.section;
  const originalLabel=panel.tagName==='BUTTON'?panel.innerHTML:null;
  if(originalLabel!==null)panel.textContent='正在读取所有子文件夹…';
  workSelectionBusy=true;
  try{
    const result=await api('work-selection-preview',{task,paths,section:state.section});
    if(!dialog.open||!panel.isConnected||task!==state.task||section!==state.section) return;
    const rows=prior?.rows||[],known=new Set(rows.map(r=>r.path));
    for(const row of result.rows){
      if(known.has(row.path))continue;
      rows.push({...row,originalGroup:row.group,originalStudent:row.student,selected:panel.dataset.action!=='work-audit',saved:false,error:''});known.add(row.path);
    }
    workSelection=prior||{task,section,rows,page:0,warnings:[],completed:0};
    workSelection.warnings.push(...(result.warnings||[]));
    workSelectionView();
  }finally{workSelectionBusy=false;if(originalLabel!==null&&panel.isConnected)panel.innerHTML=originalLabel;}
}
async function workSelectionRecheck(){
  const draft=workSelection,failed=draft.rows.filter(r=>r.error);if(!failed.length)return;
  workSelectionBusy=true;
  try{
    const result=await api('work-selection-preview',{task:draft.task,section:draft.section,paths:failed.map(r=>r.path)});
    const fresh=new Map(result.rows.map(r=>[r.path,r]));
    for(const row of failed){
      const found=fresh.get(row.path);if(!found)continue;
      const edited=row.group!==row.originalGroup||row.student!==row.originalStudent;
      const group=edited?row.group:found.group,student=edited?row.student:found.student;
      Object.assign(row,found,{group,student,originalGroup:found.group,originalStudent:found.student,error:''});
    }
    draft.warnings.push(...(result.warnings||[]));workSelectionView();
  }finally{workSelectionBusy=false;}
}
async function saveWorkSelection(){
  if(workSelectionBusy)return;
  const draft=workSelection,selected=draft.rows.filter(r=>r.selected&&!r.saved);if(!selected.length)throw new Error('请勾选要保存的作品。');
  workSelectionBusy=true;
  const controls=$$('button,input,select',dialog);controls.forEach(c=>c.disabled=true);
  let processed=0;
  try{
    for(let offset=0;offset<selected.length;offset+=200){
      const chunk=selected.slice(offset,offset+200),progress=$('#work-selection-progress');
      progress.textContent=`正在登记 ${processed} / ${selected.length} 个作品，请稍候…`;
      try{
        const result=await api('work-selection-confirm',{task:draft.task,section:draft.section,partial:true,rows:chunk.map(row=>({path:row.path,section:row.section,baseline:row.baseline,group:row.group,student:row.student,edited:row.group!==row.originalGroup||row.student!==row.originalStudent}))});
        const saved=new Set(result.saved),failures=new Map(result.failed.map(r=>[r.path,r.error]));
        for(const row of chunk){
          if(saved.has(row.path)){row.saved=true;row.selected=false;row.error='';draft.completed++;}
          else row.error=failures.get(row.path)||'未收到保存确认，请重新核对。';
        }
      }catch(error){for(const row of chunk)row.error=error.message;}
      processed+=chunk.length;progress.textContent=`已处理 ${processed} / ${selected.length} 个作品`;
    }
    try{await loadReview(draft.task);draw();}catch{message('文件已处理，页面刷新失败，请稍后刷新查看',true);}
  }finally{
    workSelectionBusy=false;
    draft.rows=draft.rows.filter(row=>row.error);
    if(draft.rows.length)workSelectionView();
    else{workSelection=null;folderGroupDraft=null;dialog.close();message('本次匹配已保存');}
  }
}
function fileDialog(id){
  const data=state.review;
  const f=data.files.find(item=>item.id===id);
  showDialog('编辑文件关联',form('file-match',`<p class="subtle">${safe(f.name)}</p><input type="hidden" name="file" value="${id}">${select('group','小组',option('','无',f.group_id)+data.groups.map(g=>option(g.id,g.label,f.group_id)).join(''))}${select('student','学生',option('','无',f.enrollment_id)+data.students.map(s=>option(s.id,`${s.name} · ${s.number} · ${s.section_code}`,f.enrollment_id)).join(''))}`,'保存关联'));
}
function applyScoreChanges(target){
  if(!state.draft) return;
  if(state.draft.report){
    if(target.matches('[data-report-adjustment]')){
      if(!target.checkValidity()||target.value==='')return;
      state.draft.adjustment=Number(target.value);
      for(const input of $$('[data-report-adjustment]'))if(input!==target)input.value=target.value;
      const record=state.review.films.find(row=>row.group_id===state.group);
      const film=record.effective||record.official;
      $('#report-result').textContent=reportResult(film.total*100/film.rubric.max,state.draft.adjustment);
    }else if(target.name==='report-note')state.draft.note=target.value;
    else return;
    state.draft.dirty=true;scheduleReviewScore();return;
  }
  if(target.name==='note'&&target.closest('#score-form')){
    state.draft.note=target.value;state.draft.dirty=true;scheduleReviewScore();refreshAppraisal();
  }
  if(target.matches('[data-score-index]')){
    setValue(+target.dataset.scoreIndex,Number(target.value),Number(target.max));
  }
  if(target.matches('[data-overall-choice]')){
    const result=gradeOptions();
    const index=+target.dataset.overallChoice;
    state.draft.overallChoices=result.overall.filter((word,i)=>i===index?target.checked:state.draft.overallChoices.includes(word));
    state.draft.dirty=true;scheduleReviewScore();
    refreshAppraisal();
  }
  if(target.matches('[data-choice]')){
    state.draft.choices[+target.dataset.choice]=target.value;
    state.draft.dirty=true;scheduleReviewScore();
    refreshAppraisal();
  }
}
function setValue(index,value,max){
  if(!Number.isFinite(value)||value<0||value>max) throw new Error(`请输入 0 至 ${max} 之间的分数。`);
  if(index<0) state.draft.score=value;
  else state.draft.parts[index]=value;
  state.draft.dirty=true;scheduleReviewScore();
  const output=$(`#score-value-${index}`);
  if(output) output.textContent=`${natural(value)} / ${natural(max)}`;
  refreshScoreWords();
}
let reviewSaveTimer, reviewSaveRequest;
function reviewSaveStatus(status, retry=false){
  const output=$('#review-save-status');
  if(output)output.textContent=status;
  const button=$('[data-action="review-retry"]');
  if(button)button.hidden=!retry;
}
function scheduleReviewScore(){
  clearTimeout(reviewSaveTimer);
  reviewSaveTimer=setTimeout(()=>flushReviewScore(),800);
}
async function flushReviewScore(){
  clearTimeout(reviewSaveTimer);
  if(reviewSaveRequest){const ok=await reviewSaveRequest;return ok?flushReviewScore():false;}
  const draft=state.draft;
  if(!draft?.dirty||state.page!=='review-final')return true;
  const appraisal=draft.report?null:gradeOptions();
  if(draft.report?draft.adjustment===null:!appraisal||(!draft.tags&&!draft.reportConfig&&!draft.overallChoices.length)){reviewSaveStatus('待完善');return true;}
  const {student,group,score}=activeScoringContext();
  const payload=draft.report?{
    task:state.task,student:student.id,film_group:group.id,
    film_revision:state.review.films.find(row=>row.group_id===group.id).revision,
    film_adjustment:draft.adjustment,note:draft.note,version:score?.revision||0
  }:{task:state.task,student:student?.id||null,group:student?null:group?.id||null,
    score:draft.score,parts:[...draft.parts],note:draft.note,overall_choices:[...draft.overallChoices],
    choices:[...(appraisal.sets.length?draft.choices:draft.overallChoices)],keep_imported_total:appraisal.imported,
    version:score?.revision||0};
  draft.dirty=false;reviewSaveStatus('保存中');
  reviewSaveRequest=(async()=>{
    try{
      let saved;
      if(draft.reportConfig){
        saved=await api('report-review-save',{...payload,config_revision:draft.reportConfig.revision??0});
        state.review.reports=state.review.reports.filter(item=>item.enrollment_id!==saved.enrollment_id).concat(saved);
      }else{
        saved=await api('score',payload);
        state.review.scores=state.review.scores.filter(item=>item.id!==saved.id).concat(saved);
      }
      if(saved.memberComments){
        state.review.memberComments=saved.memberComments;
        const output=$('#member-comment');
        if(output){
          output.textContent=saved.memberComments[student?.id]||'';
          output.hidden=!output.textContent;
        }
      }
      reviewSaveStatus(draft.dirty?'待保存':'已保存');return true;
    }catch(error){draft.dirty=true;reviewSaveStatus('保存失败：'+error.message,true);return false;}
  })();
  const ok=await reviewSaveRequest;reviewSaveRequest=null;
  if(ok&&draft.dirty)return flushReviewScore();

  return ok;
}
function leaveDraft(){
  if(workSelectionBusy) return false;
  if(state.gradeSaving||state.assignmentSaving) return false;
  if(state.gradeEdits.size && !confirm('成绩登记表有未保存的修改。放弃这些修改并继续？')) return false;
  if(assignmentChangeCount() && !confirm('成绩或综合点评有未保存的修改。放弃这些修改并继续？')) return false;
  if(isReviewPage(state.page) && state.draft?.dirty && !confirm('评分有未保存的修改。放弃这些修改并继续？')) return false;
  state.gradeEdits.clear();
  state.assignmentEdits.clear();
  state.assignmentScores.clear();
  return true;
}
function editAssignmentComment(input){
  const student=Number(input.dataset.assignmentComment);
  const original=state.assignmentSummary.rows.find(row=>row.id===student).comment;
  if(input.value===original) state.assignmentEdits.delete(student);
  else state.assignmentEdits.set(student,{student,comment:input.value,original});
  refreshAssignmentSaveState(input.form);
}
function assignmentChangeCount(){
  return state.assignmentEdits.size+state.assignmentScores.size;
}
function refreshAssignmentSaveState(form){
  const count=assignmentChangeCount();
  $('#assignment-status').textContent=count?`${count} 项待保存`:'';
  $('button[type="submit"]',form).disabled=!count;
}
function editAssignmentScore(input){
  const task=Number(input.dataset.assignmentScore), student=Number(input.dataset.student);
  const column=state.assignmentSummary.tasks.findIndex(item=>item.id===task);
  const original=state.assignmentSummary.rows.find(row=>row.id===student).scores[column]?.score??null;
  const score=input.value===''?null:Number(input.value), key=`${task}:${student}`;
  if(score===original&&!input.validity.badInput) state.assignmentScores.delete(key);
  else state.assignmentScores.set(key,{task,student,score});
  refreshAssignmentSaveState(input.form);
}
function editGrade(input){
  const student=Number(input.dataset.gradeStudent), field=input.dataset.gradeField;
  const key=`${student}:${field}`;
  if(input.value===input.defaultValue && !input.validity.badInput) state.gradeEdits.delete(key);
  else state.gradeEdits.set(key,{student,field,value:input.value===''?null:Number(input.value)});
  $('#grade-edit-status').textContent=state.gradeEdits.size?`${state.gradeEdits.size} 项已修改，保存后更新成绩。`:'';
  $('button[type="submit"]', input.form).disabled=!state.gradeEdits.size;
}
async function generateMaterial(section,kind,task=0,download=false,extra={}){
  if(!section)throw new Error('请先选择教学班。');
  if(state.gradeSaving||state.gradeEdits.size)throw new Error('请先保存成绩修改。');
  const result=await api('archive-generate',{section,kind,task,...extra});
  if(download)await downloadArtifact(`/api/archive-generated/${result.download}`,kind==='quality'?'质量分析.docx':'登记表.xlsx');
  if(state.page==='generation'){await reload();await loadArchive();draw();}
  message('已保存中间材料，请在归档验收中核对。');
}
async function processDialog(section,download=false,chosen=null){
  const library=await api('archive-templates',{});
  const files=library.filter(t=>typeof t.id==='number'&&t.file_name.endsWith('.xlsx'));
  const preferred=chosen??files.find(t=>t.name.includes('过程性考核'))?.id;
  const options=option('','本地选择或使用已登记模板')+files.map(t=>option(t.id,t.number+' · '+t.name+' · '+t.version,preferred)).join('');
  const formData=`<input type="hidden" name="section" value="${section}"><input type="hidden" name="download" value="${download?'1':'0'}">`;
  showDialog('过程性考核成绩登记表',form('archive-process-preview',formData+
    select('template','模板库',options)+pathField('path','本地原模板（选择后优先使用）')+
    '<p class="subtle">选择原始 Excel 模板。自动填写空白表头并按正式名册补足学生行。核对表头和名单后填入成绩。</p>','预览班级名单'));
}
async function downloadGrades(kind){
  if(state.gradeSaving || state.gradeEdits.size) throw new Error('请先保存成绩修改，再导出登记表。');
  if(kind==='process')return processDialog(state.gradeSection,true);
  return generateMaterial(state.gradeSection,kind,0,true);
}
async function downloadArtifact(path,fallback){
  const response=await fetch(path);
  if(!response.ok) throw new Error((await response.json()).error || '导出失败');
  const filename=response.headers.get('Content-Disposition')?.split("UTF-8''")[1];
  const url=URL.createObjectURL(await response.blob());
  const link=document.createElement('a');
  link.href=url;
  link.download=filename?decodeURIComponent(filename):fallback;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),10000);
}
async function copyGrades(){
  if(state.gradeSaving || state.gradeEdits.size) throw new Error('请先保存成绩修改，再复制数据。');
  const clipboardCell=value=>{
    if(typeof value!=='string') return value??'';
    const text=value.replace(/[\t\r\n]/g,' ');
    return /^[=+@-]/.test(text)?"'"+text:text;
  };
  const text=state.gradebook.rows.map(row=>row.entry.map(clipboardCell).join('\t')).join('\n');
  try{await navigator.clipboard.writeText(text);}
  catch{throw new Error('浏览器暂时无法复制。可导出粘贴模板后复制。');}
  message('已复制成绩数据');
}
async function handleButton(button){
  const {action,id,project,page,group}=button.dataset;
  const number=Number(id);
  if(workSelectionBusy) return message('正在读取或保存作品，请稍候');
  if(coverBusy&&(action==='close'||action.startsWith('cover-copy'))) return message('正在处理材料，请稍候');
  if(materialBatchSaving&&(action.startsWith('material-')||action==='close')) return message('正在生成文件，请稍候');
  if(['workflow','navigate','home','courses','review-course','review-section','task-review','select-group','select-student','grade-section','grade-review','grade-assignment-review'].includes(action)&&!(await flushReviewScore()&&leaveDraft())) return;
  if(['plan','roster','attendance-rule','attendance-upload'].includes(action) && (state.gradeSaving || state.gradeEdits.size)) {
    throw new Error('请先保存成绩修改。');
  }
  if(state.page==='review-final'&&$('#film-panel')&&['navigate','home','courses','review-course','review-section','task-review','grade-section','select-group','select-student','export-appraisals'].includes(action)&&!await saveFilm())return;
  if(aiFlow?.busy)return message('AI 请求已发送，正在等待结果，请勿重复调用。');
  switch(action){
    case 'ai-test':return aiStart('test',{label:'测试 AI 连接'});
    case 'ai-clear':
      if(!confirm('清除本机 AI 设置和密钥？已保存的评语与成绩保留。'))return;
      aiSettings=await api('ai-settings-clear',{});return draw();
    case 'ai-review':return aiReviewComment(button.dataset.scope);
    case 'ai-assignment-batch':return aiAssignmentBatch();
    case 'ai-assignment':return aiAssignmentComment(number);
    case 'ai-quality':return aiQuality();
    case 'ai-rubric':return aiRubric(button.dataset.scope||'');
    case 'ai-back-input':return aiInput();
    case 'ai-back-original':{const previous=aiFlow.previous;aiFlow=null;return aiRestoreDialog(previous);}
    case 'dimension-tag': {
      const selected=state.draft.selectedTags[+button.dataset.index];
      const index=selected.indexOf(number);
      if(index<0)selected.push(number);
      else selected.splice(index,1);
      state.draft.dirty=true;
      refreshScoreWords();
      scheduleReviewScore();
      return;
    }
    case 'film-label':
      if(Object.hasOwn(filmDraft.labels,id))delete filmDraft.labels[id];
      else filmDraft.labels[id]={locked:null};
      return filmChanged();
    case 'film-regenerate':
      if(confirm('使用当前标签和补充评价重新生成？')){filmDraft.manual=null;filmChanged();}return;
    case 'film-seek': {
      const video=$('.film-video video');if(video)video.currentTime=Math.max(0,Math.min(video.duration||Infinity,video.currentTime+number));return;
    }
    case 'film-confirm':
    case 'film-next':
      if(filmRequest)return;
      if(await saveFilm(true)){
        if(filmDraft.dirty){await saveFilm();return;}
        if(action==='film-next'){
          const groups=filmGroups(),start=groups.findIndex(g=>g.id===filmDraft.group);
          const next=groups.slice(start+1).concat(groups.slice(0,start)).find(g=>filmStatus(g)!=='已完成'&&filmVideos(g).length);
          if(next){state.group=next.id;state.student=0;}
          else message(groups.every(g=>filmStatus(g)==='已完成')?'小组成片评阅已完成，可进入个人创作报告。':'暂无可评阅的下一组，请检查异常文件。');
        }
        draw();
      }return;
    case 'settings-check':appSettings=await api('app-settings-check',{force:true});return draw();
    case 'settings-backup':appSettings=await api('app-settings-backup',{});draw();return message('备份已完成');
    case 'settings-install':appSettings=await api('app-settings-install',{});draw();return message('备份已完成，已打开官方发布页');
    case 'platform-run':
      await api('platform-task',{platform:button.dataset.platform,action:button.dataset.operation,task:Number(button.dataset.taskId)||null});
      await loadPlatforms();return;
    case 'platform-export': return platformExportDialog(button.dataset.platform,button.dataset.operation);
    case 'platform-file': return downloadArtifact(`/api/platform-downloads/${number}`,'平台原始文件');
    case 'raw-open': return api('raw-open',{download:number});
    case 'raw-retry': {
      const result=await api('raw-organize',{download:number});await loadPlatforms();
      return message(result.pending?'归档仍未完成，请查看保存位置提示。':'原始文件已归档');
    }
    case 'raw-organize': {
      const result=await api('raw-organize',{});await loadPlatforms();
      return message(`已归档 ${result.archived} 份，待核对或重试 ${result.pending} 份；原文件保留。`);
    }
    case 'raw-assign': {
      const file=platformData.downloads.find(f=>f.id===number);
      const sections=state.overview.offerings.flatMap(c=>c.sections.map(s=>option(s.id,c.term+' · '+c.name+' · '+s.code+' '+s.name)));
      return showDialog('核对原始文件归属',form('raw-assign',`<input type="hidden" name="download" value="${number}"><p>${safe(file.original_name)}</p>`+
        select('kind','资料类型',Object.entries({schedule:'学期课表',students:'学生名单',attendance:'考勤记录',assignments:'平时成绩'}).map(([k,v])=>option(k,v)).join(''))+
        select('section','所属教学班（学期共用课表请留空）',option('','学期共用资料')+sections.join(''))+
        field('term','学年学期',state.term,'required')+'<p class="subtle">请核对归属后确认，旧下载文件会保留。</p>','确认归档'));
    }
    case 'platform-cancel':
      await api('platform-cancel',{task:number});await loadPlatforms();return;
    case 'platform-downloads': return api('platform-downloads',{platform:button.dataset.platform});
    case 'platform-settings': {
      const connection=platformData.connections.find(c=>c.platform===button.dataset.platform);
      return showDialog('平台连接设置',form('platform-settings',
        `<input type="hidden" name="platform" value="${connection.platform}">`+
        (connection.platform==='academic'?academicAddressField('entry_url',connection.entry_url):field('entry_url','平台入口地址',connection.entry_url,'type="url" required'))+
        field('account_label','账号备注（可选）',connection.account_label,'maxlength="80"')+
        select('browser_mode','自动化浏览器',option('auto','自动（Chromium → Chrome → Edge）',connection.browser_mode||'auto')+(platformData.browsers||[]).map(b=>option(b.mode,b.name+(b.installed?' · 已检测到':' · 未检测到'),connection.browser_mode||'auto')).join(''))+
        '<p class="subtle">桌面版会自动准备浏览器，首次使用可能需要联网下载。源码版请先运行「安装依赖」。自动模式只在浏览器启动失败时尝试本机 Chrome、Edge；平台网络错误不会触发切换。切换后重新连接，密码和验证码仍在独立窗口填写。</p>'+
        '<p class="subtle">密码和验证码在平台浏览器中填写。入口地址保存时去掉临时参数。</p>'));
    }

    case 'archive-template-add': case 'archive-rule': case 'archive-review': case 'archive-link': case 'archive-print': case 'archive-publish':
      return archiveDialog(button);
    case 'archive-template-edit':return editTemplate(id);
    case 'archive-template-delete':
      if(!confirm('确认删除此模板？未使用的库内副本将彻底删除，已使用的历史副本和原始文件会保留。'))return;
      templateLibrary=await api(action,{template:id,confirmed:true});draw();return message('已删除');
    case 'archive-process-select':return processDialog(state.archiveSection,false,id);
    case 'archive-template-preview':return api(action,{template:id});
    case 'archive-template-generate':
      await api('archive-generate',{section:state.archiveSection,kind:'template',template:id});
      await loadArchive();draw();return message('已保存中间材料，请在归档验收中核对。');
    case 'archive-preview': {
      const result=await api(action,{section:state.archiveSection,path:button.dataset.path});
      if(result.path!==button.dataset.path&&button.textContent.trim()!=='预览'){
        await loadArchive();
        draw();
        message('已打开本班工作副本，保存后可直接再次打开。');
      }
      return;
    }
    case 'archive-open':return api(action,{section:state.archiveSection,version:number,filename:button.dataset.filename});
    case 'archive-unlink': {
      const file=archiveReport.rows.find(r=>r.number===id).files[+button.dataset.index];
      if(!confirm('取消关联 '+file.name+'？原文件会保留。'))return;
      await api(action,{section:state.archiveSection,number:id,path:file.path,current:file.current});
      await loadArchive();return draw();
    }
    case 'archive-generate': {
      const kind=button.dataset.kind;
      const section=isGradePage(state.page)?state.gradeSection:state.archiveSection;
      if(kind==='process')return processDialog(section);
      const task=Number(button.closest('tr')?.querySelector('select')?.value)||number;
      return generateMaterial(section,kind,task);
    }
    case 'archive-grade-confirm': {
      const check=dashboard[state.archiveSection].grade;
      if(state.gradeSaving||state.gradeEdits.size)throw new Error('请先保存成绩修改。');
      if(!confirm('确认当前教学班的成绩已核对？'+(check.warnings.length?'\n'+check.warnings.join('、'):'')))return;
      await api(action,{section:state.archiveSection,checksum:dashboard[state.archiveSection].grade.checksum});
      if(state.page==='grade-entry'){await loadGrades();return;}
      await loadArchive();return draw();
    }
    case 'archive-new-project':
      await api('project',{section:state.archiveSection});await reload();await loadArchive();return draw();
    case 'workflow': {
      const section=sectionBy(number);
      state.archiveSection=state.section=state.gradeSection=number;
      state.task=0;
      return navigate(page,{course:section.offer.id,gradeSection:number});
    }
    case 'navigate':
      if(['generation','acceptance'].includes(page)&&isGradePage(state.page))state.archiveSection=state.gradeSection;
      if(['generation','acceptance'].includes(page)&&isReviewPage(state.page)&&state.section)state.archiveSection=state.section;
      return navigate(page);
    case 'home': return navigate('home');
    case 'courses': return navigate('courses');
    case 'grade-section': {
      const section=sectionBy(number);
      state.archiveSection=number;
      state.term=section.offer.term;
      return navigate('grade-attendance',{course:section.offer.id,gradeSection:number});
    }
    case 'export-grades': return downloadGrades(button.dataset.kind);
    case 'export-quality': return generateMaterial(state.gradeSection,'quality',0,true);
    case 'edit-quality': return editQuality();
    case 'reset-quality': {
      const paragraph=qualityEdit.editor.find(field=>field.key===id);
      const input=$(`#quality-${id}`,dialog);
      input.value=paragraph.automatic;
      input.dataset.restore='1';
      input.focus();
      return;
    }
    case 'export-appraisals': if(await flushReviewScore()&&leaveDraft()) return exportAppraisals(state.section);return;
    case 'assignment-add': {
      if(state.assignmentSaving||assignmentChangeCount()) throw new Error('请先保存成绩和点评修改。');
      const section=state.assignmentSummary.section;
      return showDialog('手动添加作业',form('assignment-add',`
        <p class="subtle">${safe(section.course)} · ${safe(section.code)} · ${safe(section.name)}</p>
        ${field('title','作业名称',nextAssignmentTitle(),'required maxlength="100"')}
        ${field('maximum','作业满分',100,'type="number" min="0" max="10000" step="any" required')}
        <p class="subtle">添加后在新列录入成绩，点击「保存修改」更新平均分。</p>`,'添加作业'));
    }
    case 'assignment-import':
      if(state.page==='platforms'){state.section=number;state.offering=sectionBy(number).offer.id;await navigate('review-assignments');}
      if(state.assignmentSaving||assignmentChangeCount()) throw new Error('请先保存修改，再导入成绩。');
      return showAssignmentUpload();
    case 'assignment-roster': {
      if(state.assignmentSaving||assignmentChangeCount()) throw new Error('请先保存成绩和点评修改。');
      const summary=state.assignmentSummary;
      return showDialog('编辑平时作业学生名单',form('assignment-roster',
        `<p class="subtle">勾选本班需要显示的学生。取消勾选后，该行会从平时作业表及其导出表移除，可随时重新勾选恢复。</p>
        <div class="table-wrap"><table><thead><tr><th>显示</th><th>学号</th><th>姓名</th></tr></thead><tbody>
        ${summary.roster.map(student=>`<tr><td><input type="checkbox" name="selected" value="${student.id}" aria-label="${safe(student.name)}" ${student.included?'checked':''}></td><td>${safe(student.number)}</td><td>${safe(student.name)}</td></tr>`).join('')}
        </tbody></table></div>
        <h3>新增本班学生</h3>
        <div class="form-grid">${field('number','学号')}${field('name','姓名')}</div>
        <p class="subtle">如需补录名单中没有的学生，填写学号和姓名后会同时加入本班正式名单。</p>`,'保存名单'),true);
    }
    case 'assignment-delete-column': {
      if(state.assignmentSaving||assignmentChangeCount()) throw new Error('请先保存修改，再删除成绩列。');
      const summary=state.assignmentSummary;
      const task=summary.tasks.find(item=>item.id===number);
      if(!confirm(`删除当前教学班「${task.title}」整列成绩？删除后该列退出平均分计算。`)) return;
      state.assignmentSaving=true;
      main.inert=true;
      try{
        state.assignmentSummary=await api('assignment-column',{operation:'delete',section:state.section,
          task:number,revision:task.revision});
        await reload();
        draw();
        return message('已删除整列成绩，平均分已重新计算');
      }finally{
        state.assignmentSaving=false;
        main.inert=false;
      }
    }
    case 'assignment-remap': return showAssignmentUpload();
    case 'copy-grades': return copyGrades();
    case 'attendance-upload': if(state.page==='platforms'){state.gradeSection=number;state.offering=sectionBy(number).offer.id;await navigate('grade-attendance');}return attendanceUpload();
    case 'attendance-rule': return attendanceRuleDialog();
    case 'grade-review': case 'grade-assignment-review': {
      state.task=number;
      state.section=state.gradeSection;
      return navigate(action==='grade-review'?'review-final':'review-assignments');
    }
    case 'academic-portal': return showDialog('设置教务系统网址',form('academic-portal',
      academicAddressField('url',state.overview.academicPortal)));
    case 'schedule': return scheduleDialog();
    case 'close': if(!backToNewTask())dialog.close();return;
    case 'document-page': return drawDocument(button.closest('[data-document]'),number);
    case 'choose-course': state.offering=number; return draw();
    case 'review-course': state.task=0; return navigate('review-final',{course:number});
    case 'review-section': {
      const section=sectionBy(number);
      state.task=0;
      state.section=number;
      return navigate('review-final',{course:section.offer.id});
    }
    case 'task-review': {
      const task=offering().tasks.find(item=>item.id===number);
      state.task=number;
      return navigate(reviewPageFor(task.kind));
    }
    case 'cover-copy': return coverSourceDialog(+project,id);
    case 'cover-copy-reload': return reloadCoverPreview();
    case 'material-batch': return materialBatchDialog(number);
    case 'material-choose': return materialChoiceDialog(+project,id);
    case 'material-edit':
    case 'material-open': return api('material-open',{project:+project,number:id});
    case 'material-download': {
      const a=document.createElement('a');a.href=`/api/${materialUrl(+project,id)}/file?download=1`;a.download='';a.click();return;
    }
    case 'material-upload': {
      const record=await api(materialUrl(+project,id));
      showDialog('上传替换文件',form('material-upload',`<input type="hidden" name="project" value="${project}"><input type="hidden" name="number" value="${id}"><input type="hidden" name="fingerprint" value="${record.fingerprint}"><p class="subtle">${safe(record.title)}${record.shared?'（课程共用，影响本课程所有教学班）':''}。新文件成为当前版本，旧文件保留。上传后状态为待准备。</p><label class="label"><span>选择文件（最大 16 MB）</span><input type="file" name="file" required accept=".doc,.docx,.pdf,.xls,.xlsx,.csv,.txt,.png,.jpg,.jpeg,.zip"></label>`,'上传替换'));return;
    }
    case 'project-add': return projectAddDialog();
    case 'project-remove': return projectRemoveDialog();
    case 'project-view': return navigate('home',{project:number});
    case 'project-create': await api('project',{section:number}); await reload(); return navigate('home',{project:number});
    case 'refresh-project': await reload(); draw(); return message('归档进度已更新');
    case 'open-archive': return api('open-archive',{});
    case 'archive-location': return archiveLocationDialog();
    case 'work-open-location': return api('work-open-location',{task:state.task,file:number});
    case 'open-project': return api('open-project',{project:+project,number:id});
    case 'material': {
      const material=sectionBy(state.project).materials.find(m=>m.number===id);
      return showDialog('更改材料状态',form('material',`<input type="hidden" name="project" value="${project}"><input type="hidden" name="number" value="${id}"><p>${safe(material.number+' '+material.title)}${material.shared?'（课程共用，状态同步到本课程所有教学班）':''}</p>${select('status','当前状态',state.overview.statusOptions.map(s=>option(s,s,material.effective)).join(''))}${textArea('note','备注',material.note)}`));
    }
    case 'roster': {
      const section=sectionBy(number);
      return showDialog('覆盖导入学生名单',form('roster-preview',`<input type="hidden" name="section" value="${number}"><p>${safe(section.code+' '+section.name)}</p>${rawInput('students',number)}<p class="subtle">选择正式名单，预览新增、保留和移出人员。</p>`,'预览名单'));
    }
    case 'roster-show': return courseRosterDialog(number);
    case 'roster-confirm': {
      const detail=button.dataset.diff;
      if(!confirm(detail?'正式名单比课表'+detail+'。确认按当前实际名单通过核对？课表原人数将保留。':'确认当前教学班名单已核对？'))return;
      await api(action,{section:number,signature:button.dataset.signature});
      await reload();draw();return courseRosterDialog(number);
    }
    case 'roster-remove': {
      const section=Number(button.dataset.section);
      if(!confirm(`将「${button.dataset.name}」移出本班名册？已有记录将保留。`))return;
      await api('roster-remove',{section,student:number});
      await reload();draw();
      return courseRosterDialog(section);
    }
    case 'plan': return planDialog();
    case 'task-edit':
      if(isReviewPage(state.page)&&state.draft?.dirty) throw new Error('请先保存当前评分，再编辑评分标准。');
      return taskDialog(number||0);
    case 'task-prompt':
    case 'task-new-document':
      readTaskEditor();
      newTaskDraft=taskEditor;
      return action==='task-prompt'?taskPromptDialog():taskImportDialog();
    case 'task-new-back': return backToNewTask();
    case 'task-prompt-copy':
      try{await navigator.clipboard.writeText(taskPrompt);}
      catch{
        const input=$('#task-prompt',dialog);
        input.focus();
        input.select();
        return message('浏览器暂时无法复制，已选中全文，可手动复制。',true);
      }
      return message('已复制提示词模板');
    case 'task-document': return taskImportDialog(number||0,offering().tasks.find(t=>t.id===number)?.kind || '');
    case 'standard-edit': {
      const back=Boolean($('[data-form="task"]',dialog));
      const task=offering().tasks.find(item=>item.id===number);
      if(back)readTaskEditor();
      return openStandardEditor(task,button.dataset.scope,back);
    }
    case 'standard-import': {
      readStandardEditor();
      return showDialog('导入 '+standardNames[standardEditor.scope],form('standard-document',`
        <p class="subtle">请选择带「评分维度」「档次」及各维度细分指标表的 Word 文档。档次表应含「${standardEditor.scope==='film'?'成片总分':'报告总分'}」或「总分」列。</p>
        <label class="label"><span>选择 Word 文件（最大 16 MB）</span><input type="file" name="file" accept=".doc,.docx" required></label>
        <div>${btn('返回评分标准','standard-resume',{className:'small'})}</div>`,'开始识别'));
    }
    case 'standard-resume': return drawStandardEditor();
    case 'standard-change': return standardEditorChange(button);
    case 'standard-back': return drawTaskEditor();
    case 'standard-view': return viewStandard(button.dataset.scope);
    case 'toggle-final-adjustment': {
      if(!await flushReviewScore()||!leaveDraft())return;
      const key=adjustmentKey(reviewContext());
      finalAdjustmentKey=finalAdjustmentKey===key?null:key;
      state.draft=null;
      return draw();
    }
    case 'standard-course': {
      if($('#film-panel')&&!await saveFilm())return;
      if(!await flushReviewScore()||!leaveDraft())return;
      const task=state.task;
      dialog.close();
      await navigate('courses');
      return taskDialog(task);
    }
    case 'add-level': case 'remove-level': case 'add-dimension': case 'remove-dimension': {
      readTaskEditor();
      const rubric=taskEditor.rubric;
      if(action==='add-level'){
        rubric.levels.unshift({name:'',min:'',words:[]});
        rubric.dimensions.forEach(d=>d.words.unshift([]));
      }else if(action==='remove-level'){
        rubric.levels.splice(number,1);rubric.dimensions.forEach(d=>d.words.splice(number,1));
      }else if(action==='add-dimension'){
        rubric.dimensions.push({name:'',max:null,scope:'个人',words:rubric.levels.map(()=>[])});
      }else rubric.dimensions.splice(number,1);
      return drawTaskEditor();
    }
    case 'source': return showDialog('登记本地资料',form('source',pathField()+select('kind','用途',['学生作业附件','教务系统成绩录入模板','归档模板','正式考核试卷','分组核对图','其他资料'].map(v=>option(v,v,button.dataset.kind)).join(''))+select('offering','使用范围',option('','公共资料')+termOfferings().map(o=>option(o.id,o.name)).join(''))+select('section','教学班',option('','不限')+archiveSections().map(s=>option(s.id,s.offer.name+' · '+s.code,state.archiveSection)).join(''))));
    case 'source-preview': {
      const source=state.overview.sources.find(s=>s.id===number);
      return showDialog(source.label,`<div class="preview">${mediaView({id:number,name:source.label},true)}</div>`,true);
    }
    case 'raw-open-import':
    case 'pick': {
      const termField=button.closest('form')?.elements.namedItem('term');
      const result=await api(action,{folder:button.dataset.folder==='1',kind:button.dataset.kind,section:Number(button.dataset.section)||null,
        term:termField?termField.value.trim():button.dataset.term||''});
      if(action==='raw-open-import'){
        if(!result.file)return message('未找到匹配的下载文件，已打开平台下载目录。');
        if(!result.selected)return message('已打开文件夹，请选择 '+result.file);
        return;
      }
      if(result.path) button.closest('.inline-field').querySelector('input').value=result.path;
      return;
    }
    case 'files':
      if(!state.section)return chooseReviewClass('files');
      return filesDialog();
    case 'personal-folders':
      return showDialog('按个人文件夹匹配',form('personal-folders-preview',
        btn('选择全班总目录或个人文件夹','personal-pick',{className:'primary'})+
        textArea('paths','或粘贴文件夹路径（每行一个）','','4'),'预览匹配'));
    case 'personal-pick': {
      const {paths}=await api('pick-work-folders',{});
      if(button.isConnected)return previewPersonalFolders(paths);
      return;
    }
    case 'work-choose': {
      const append=button.dataset.append==='1';
      const data=append?'data-append="1"':'';
      return showDialog('选择作品',`<div class="actions">${btn('选择文件','pick-work-files',{data})}
        ${btn('选择文件夹','pick-work-folders',{data})}</div>`+
        form('work-paths',`<input type="hidden" name="append" value="${append?1:0}">`+
        textArea('paths','或粘贴文件、文件夹路径（每行一个）','','4'),'预览匹配'));
    }
    case 'work-audit': {
      const paths=classWorkFiles().filter(f=>f.available).map(f=>f.path);
      if(!paths.length)throw new Error('当前教学班没有可读取的作品，请先选择作品。');
      return workSelectionPreview(paths,state.task,button);
    }
    case 'work-match-groups':
    case 'scan':
    case 'folder-groups': return folderGroupStart();
    case 'work-select-all':
    case 'work-select-none':
      workSelection.rows.forEach(row=>{if(!row.saved)row.selected=action==='work-select-all';});
      return workSelectionView();
    case 'work-select-page':workSelection.page=number;return workSelectionView();
    case 'work-select-recheck':return workSelectionRecheck();
    case 'work-select-done':return dialog.close();
    case 'folder-all':
    case 'folder-none':
      $$('[data-form="folder-group-confirm"] input[type=checkbox]').forEach(c=>c.checked=action==='folder-all');return;
    case 'folder-member':
      readFolderGroupEdits();folderGroupDraft.groups[number].members.push({key:'manual-'+Date.now(),name:'',number:'',section:folderGroupDraft.section});return folderGroupView();
    case 'groups':
      if($('#film-panel')&&!await saveFilm())return;
      if(!await flushReviewScore()||!leaveDraft())return;
      pastedGroupText='';
      return groupDialog();
    case 'group-edit-members': return groupDialog(number||0);
    case 'group-names-back': return groupDialog();
    case 'group-remove-members': {
      const {operation}=button.dataset,group=Number(button.dataset.group);
      const label=operation==='section'?'清空当前教学班的全部分组关系':
        operation==='group'?'清空本组的全部成员':'移除当前学生的分组关系';
      if(!confirm(label+'？原始作品及历史评分会保留。'))return;
      const result=await api('group-members-remove',{task:state.task,section:state.section,operation,group,student:number});
      await refreshGroupReview();
      groupDialog(group);
      return message(`已移除 ${result.removed} 名学生的分组关系`);
    }
    case 'pick-work-folders':
    case 'pick-work-files': {
      const task=state.task;
      const {paths}=await api(action,{});
      if(paths.length&&dialog.open&&button.isConnected) return workSelectionPreview(paths,task,button,button.dataset.append==='1');
      return;
    }
    case 'file-match': return workSelectionPreview([state.review.files.find(f=>f.id===number).path],state.task,button);
    case 'select-group': state.group=number;state.student=0;state.file=0;state.draft=null;return draw();
    case 'select-student': state.student=number;state.group=Number(group)||0;state.file=0;state.draft=null;return draw();
    case 'apply-reference': {
      const previous=state.draft, ctx=reviewContext();
      if(ctx.score&&!confirm('将小组参考分填入当前评分表？原成绩会保留在评分历史中。')) return;
      state.draft=createDraft(ctx,true);scheduleReviewScore();
      state.draft.note=previous.note;
      if(ctx.data.task.mode==='分项评分') state.draft.parts=state.draft.parts.map((part,i)=>part??previous.parts[i]??null);
      return draw();
    }
    case 'set-number': {
      const input=$(`[data-score-index="${number}"]`);
      if(!input) return;
      return showDialog('输入分数',form('score-number',`<input type="hidden" name="index" value="${number}">${field('value',`${input.getAttribute('aria-label')}（满分 ${input.max}）`,number<0?state.draft.score:state.draft.parts[number],`type="number" min="0" max="${input.max}" step="1" inputmode="numeric" required`)}`,'应用分数'));
    }
    case 'history': {
      const versions=await api(`history?id=${number}`);
      return showDialog('评分历史',`<div class="table-wrap"><table><thead><tr><th>保存时间</th><th>分数与评语</th><th>操作</th></tr></thead><tbody>${versions.map((v,i)=>`<tr><td class="nobr">${safe(shortDate(v.saved_at))}</td><td>${natural(v.snapshot.score)} 分<span class="row-sub">${safe(v.snapshot.appraisal)} ${safe(v.snapshot.teacher_note)}</span></td><td>${i===0?tag('当前记录','info'):btn('恢复此版本','restore',{className:'small',data:`data-id="${v.id}"`})}</td></tr>`).join('')}</tbody></table></div>`,true);
    }
    case 'restore':
      if(!confirm('恢复所选历史评分？当前版本会保留在历史中。')) return;
      await api('restore',{version:number});state.draft=null;await loadReview();await reload();dialog.close();draw();return message('已恢复选中的评分版本');
  }
}
function advanceStudent(){
  const {data,group,student}=reviewContext();
  const include=s=>!state.section||s.section_id===state.section;
  const queue=data.groups.flatMap(g=>g.members.map(m=>({group:g.id,student:data.students.find(s=>s.id===m.enrollment_id)})))
    .concat(data.students.filter(s=>!data.groups.some(g=>g.members.some(m=>m.enrollment_id===s.id))).map(s=>({group:0,student:s})))
    .filter(item=>item.student&&include(item.student));
  const i=queue.findIndex(item=>item.student.id===student?.id&&item.group===(group?.id||0));
  if(queue[i+1]){
    state.student=queue[i+1].student.id;state.group=queue[i+1].group;state.file=0;
  }
}
async function courseRosterDialog(id){
  const section=sectionBy(id);
  const check=await api('roster-check',{section:id});
  const people=check.people;
  const diff=check.expected===null?0:check.count-check.expected;
  const detail=diff? (diff<0?'少':'多')+Math.abs(diff)+' 人':'';
  const pending=people.length-check.count;
  const rows=people.map(person=>`<tr><td>${safe(person.number)}</td><td>${safe(person.name)}${person.identity_status==='confirmed'?'':tag('待核对','warn')}</td><td>${safe(person.admin_class||'—')}</td><td>${btn('移出','roster-remove',{className:'small',data:`data-id="${person.id}" data-section="${id}" data-name="${safe(person.name)}"`})}</td></tr>`).join('');
  showDialog(`${section.code} · 学生名单`,`<div class="actions"><strong>正式名单 ${check.count} 人 · 课表 ${check.expected??'未登记'} 人</strong>
    ${detail?tag(detail,'warn'):''}${pending?tag('待确认 '+pending+' 人','warn'):''}
    ${check.checkedAt?tag('核对通过 · '+shortDate(check.checkedAt),'good'):btn('确认核对通过','roster-confirm',{className:'primary',data:`data-id="${id}" data-signature="${check.signature}" data-diff="${detail}" ${!check.count||pending?'disabled':''}`})}
    ${btn('覆盖导入','roster',{data:`data-id="${id}"`})}</div>
    <div class="table-wrap section-gap"><table><thead><tr><th>学号</th><th>姓名</th><th>行政班</th><th>操作</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${form('roster-add',`<input type="hidden" name="section" value="${id}">`+field('number','学号','','required')+field('name','姓名','','required')+field('admin_class','行政班（选填）',''),'新增学生')}`,true);
}

async function submitForm(target, submitter){
  const type=target.dataset.form;
  const values=new FormData(target);
  const value=name=>String(values.get(name)||'').trim();
  const optionalId=name=>Number(value(name))||null;
  let result,status;
  switch(type){
    case 'ai-settings-save':
      aiSettings=await api(type,{...Object.fromEntries(values),enabled:values.has('enabled')});draw();return message('AI 设置已加密保存');
    case 'ai-assignment-prepare':
      aiFlow.context={task:value('task'),requirements:value('requirements'),keywords:value('keywords')};
      return aiPreviewRequest('');
    case 'ai-prepare':return aiPreviewRequest(value('ai_text'),value('mode')||'recognize');
    case 'ai-send':{
      const flow=aiFlow;
      if(flow.busy)return;
      if(!values.has('consent'))throw new Error('请确认发送内容与自费调用。');
      if(!flow.preview?.token)throw new Error('该请求已发送，请返回修改并重新预览。');
      const token=flow.preview.token;flow.preview.token=null;flow.busy=true;
      try{const response=await api('ai-generate',{token,confirmed:true});if(aiFlow===flow)aiResultView(response);}
      finally{flow.busy=false;}
      return;
    }
    case 'ai-apply':{
      const flow=aiFlow,result=flow.response.result;
      if(flow.purpose==='assignment-comments')return applyAssignmentBatch(flow,value);
      let output=flow.purpose==='quality'?Object.fromEntries(qualityEdit.editor.map(p=>[p.key,value('ai_result_'+p.key)])):
        flow.purpose==='rubric'?result:value('ai_result');
      aiRestoreDialog(flow.previous);
      if(flow.apply)flow.apply(output);
      aiFlow=null;
      return;
    }
    case 'archive-process-preview': {
      const section=optionalId('section');
      const template=value('path')?'':value('template');
      const preview=await api(type,{section,template,path:value('path')});
      const headers=preview.headers.map(h=>`<tr><td>${safe(h.label)}</td><td>${safe(h.original||'空白')}</td><td>${safe(h.actual||'未设置')}</td><td>${h.conflict?
        `<select required name="choice-${safe(h.label)}"><option value="">请选择</option><option value="actual">使用课程信息</option>${h.label==='人数'?'':'<option value="keep">保留原值</option>'}</select>`:safe(h.value||'—')}</td></tr>`).join('');
      const rows=preview.rows.map(r=>`<tr><td>${r.row}</td><td>${safe(r.number)}</td><td>${safe(r.name)}</td></tr>`).join('');
      const hidden=(key,val)=>`<input type="hidden" name="${key}" value="${safe(val)}">`;
      return showDialog('核对班级副本',form('archive-process-confirm',
        hidden('section',section)+hidden('template',template)+hidden('path',preview.path)+hidden('signature',preview.signature)+hidden('download',value('download'))+
        `<p>${safe(sectionBy(section).name)} · ${preview.rows.length} 人 · ${safe(preview.path)}</p>
        ${preview.added?`<p>已在班级副本补足 ${preview.added} 行</p>`:''}
        ${headers?`<table><thead><tr><th>表头</th><th>模板</th><th>课程信息</th><th>填写值</th></tr></thead><tbody>${headers}</tbody></table>`:''}
        <div class="table-wrap"><table><thead><tr><th>原表行号</th><th>学号</th><th>姓名</th></tr></thead><tbody>${rows}</tbody></table></div>
        <p class="subtle">确认后按学号填入过程成绩，保留公式、签字区和打印设置。</p>`,'确认名单并填入成绩'),true);
    }
    case 'archive-process-confirm': {
      await generateMaterial(optionalId('section'),'process',0,value('download')==='1',{path:value('path'),template:value('template'),signature:value('signature'),choices:Object.fromEntries([...values].filter(([key])=>key.startsWith('choice-')).map(([key,v])=>[key.slice(7),v]))});
      dialog.close();return;
    }
    case 'archive-template-edit':
      templateLibrary=await api(type,{...Object.fromEntries(values),fields:values.getAll('fields')});
      dialog.close();draw();return message('已完成');
    case 'archive-resolve': case 'archive-template-add': case 'archive-rule': case 'archive-review': case 'archive-link': case 'archive-print': case 'archive-publish': {
      const payload={...Object.fromEntries(values),section:state.archiveSection};
      for(const key of ['applicable','signature','printing','approved','signed','print','assessmentScope','merge','draft']){
        if(type!=='archive-publish'||key!=='signature')payload[key]=values.has(key)&&value(key)!=='';
      }
      if(type==='archive-link'&&payload.replace){
        const old=archiveReport.rows.find(r=>r.number===payload.number).files.find(f=>f.path===payload.replace);
        payload.replaceCurrent=old.current;
        if(old.role==='正式PDF')payload.origin=old.origin;
      }
      if(type==='archive-template-add')payload.fields=values.getAll('fields');
      if(type==='archive-print')payload.selected=values.getAll('selected');
      if(type==='archive-publish'){
        payload.signature=archiveReport.signature;
        payload.update=optionalId('update');
        if(payload.update&&!confirm('确认更新指定正式目录？原版本将完整保留在历史目录。'))return;
        payload.confirmed=!!payload.update;
      }
      const result=await api(type,payload);
      if(type!=='archive-resolve')dialog.close();
      await loadArchive();draw();
      if(type==='archive-publish')return showDialog('已生成归档目录',`<p>${safe(result.directory)}</p>`+btn('打开目标文件夹','archive-open',{data:`data-id="${result.id}"`}));
      if(type==='archive-print')return showDialog('打印准备已完成',`<p>${safe(result.directory)}</p>`+(result.skipped.length?`<p>以下材料需单独打印，未合并进 PDF：${safe(result.skipped.join('、'))}</p>`:''));
      return message('已保存');
    }
    case 'app-settings-save':appSettings=await api(type,{auto_check:values.has('auto_check'),auto_backup:values.has('auto_backup')});draw();return message('设置已保存');
    case 'cover-copy-preview': {
      coverDraft={...coverDraft,source_section:+value('source_section'),source_mode:value('source_mode'),source_text:value('source_text')};
      if(coverDraft.source_mode==='upload'){
        const file=values.get('file');
        if(!file?.size||file.size>16*1024*1024) throw new Error('请选择不超过 16 MB 的 Word 文件。');
        coverDraft.name=file.name;coverDraft.content=await readUpload(file);
      }
      coverBusy=true;submitter.textContent='正在生成并核对排版…';
      try{coverPreviewView(await api(type,coverDraft));}finally{coverBusy=false;}
      return;
    }
    case 'cover-copy-apply': {
      const sections=values.getAll('sections').map(Number);
      coverBusy=true;submitter.textContent='正在保存样本和文件…';
      try{
        const result=await api(type,{token:coverPreview.token,sections});
        await reload();draw();
        const title=coverPreview.number==='08'?'考场情况记录表':'封面';
        showDialog(`${title}应用结果`,`<p>课程${title}样本已保存，已更新 ${result.completed.length} 个班级。</p>${result.failed.map(r=>`<p class="callout warn">${safe(r.name)} · ${safe(r.error)}</p>`).join('')}<p class="subtle">旧文件已保留。后续新增班级沿用此样本；无法保持排版的班级需重新核对。</p><div class="form-actions">${btn('关闭','close',{className:'primary'})}</div>`);
      }finally{coverBusy=false;}
      return;
    }

    case 'raw-assign': {
      const result=await api('raw-organize',{download:+value('download'),kind:value('kind'),section:optionalId('section'),term:value('term')});
      dialog.close();await loadPlatforms();return message(result.pending?'归档未完成，请核对归属、归档项目及保存位置。':'原始资料已归档');
    }
    case 'platform-export':
      await api('platform-task',{platform:value('platform'),action:value('operation'),term:value('term'),course:value('course'),offering:optionalId('offering'),sections:values.getAll('sections').map(Number)});
      dialog.close();await loadPlatforms();return message('导出任务已开始，请查看进度和下载结果');
    case 'platform-settings':
      await api(type,{platform:value('platform'),entry_url:value('entry_url'),account_label:value('account_label'),browser_mode:value('browser_mode')});
      dialog.close();await loadPlatforms();return message('平台连接设置已保存');

    case 'material-shared-choose':
      await api(type,{project:+value('project'),number:value('number'),revision:value('revision'),source_project:+value('source_project')});
      await reload();dialog.close();draw();return message('课程共用文件已确定，各班已同步');
    case 'material-batch': {
      const selected=values.getAll('sections').map(Number);
      if(!selected.length) throw new Error('请勾选需要填写的教学班。');
      submitter.textContent='正在生成 Word 文件…';
      materialBatchSaving=true;
      try{
      const result=await api(type,{offering:materialBatchDraft.course.id,revision:materialBatchDraft.revision,sections:selected});
      await reload();draw();
      showDialog('批量填写结果',`<p>已填写 ${result.generated} 份文件，${result.unchanged} 份无需更新，保留 ${result.skipped} 份已有文件。</p>${result.failed.length?`<div role="alert">${result.failed.map(f=>`<p class="callout warn">${safe(f.name)} · ${safe(f.error)}</p>`).join('')}</div><p class="subtle">已成功保存的文件保留，请重新识别后处理未完成项目。</p>`:''}<p class="subtle">新生成文件保持待准备，请核对后确认完成。</p><div class="form-actions">${btn('关闭','close',{className:'primary'})}</div>`);
      }finally{materialBatchSaving=false;}
      return;
    }

    case 'project-add':
      await api(type,{offering:+value('offering'),section:value('section')==='new'?null:+value('section'),code:value('code'),name:value('name'),expected:value('expected')});
      status='归档项目已新增';break;
    case 'project-remove':
      await api(type,{project:+value('project')});
      status='归档项目已删除，文件已保留';break;

    case 'material-upload': {
      const file=$('[name="file"]',target).files[0];
      if(file.size>16*1024*1024) throw new Error('文件超过 16 MB。');
      await api('material-upload',{project:+value('project'),number:value('number'),fingerprint:value('fingerprint'),name:file.name,content:await readUpload(file)});
      await reload();dialog.close();draw();return message('当前文件已替换，可在 Office/WPS 中编辑并核对材料状态');
    }

    case 'review-class-pick':
      state.section=+value('section');await loadReview(state.task,true);draw();
      return value('next')==='groups'?groupDialog():value('next')==='files'?filesDialog():folderGroupStart();
    case 'group-members-save': {
      const members=values.getAll('members').map(Number), group=optionalId('group');
      if(state.review.groups.some(item=>item.id!==group&&item.members.some(m=>members.includes(m.enrollment_id)))&&
         !confirm('部分成员已有小组。确认移组并移动个人报告？'))return;
      const saved=await api(type,{task:state.task,section:state.section,group,label:value('label'),members});
      await refreshGroupReview();return groupDialog(saved.id);
    }
    case 'group-names-preview': {
      pastedGroupText=value('text');
      const file=values.get('file');
      if(Boolean(file?.size)===Boolean(pastedGroupText))throw new Error('请在完整名单文字或表格中选择一种来源。');
      if(file?.size>8*1024*1024)throw new Error('名单文件最大支持 8 MB。');
      const draft={task:state.task,section:state.section,...(file?.size?
        {name:file.name,content:await readUpload(file)}:{text:pastedGroupText})};
      const result=await api(type,draft);
      if(!target.isConnected||!dialog.open)return;
      groupNamesDraft={...draft,signature:result.signature};
      return groupNamesPreview(result);
    }
    case 'group-names-confirm': {
      const choices=Object.fromEntries([...values].filter(([key])=>key.startsWith('choice-')).map(([key,id])=>[key.slice(7),+id]));
      await api(type,{...groupNamesDraft,choices});
      pastedGroupText='';groupNamesDraft=null;
      await refreshGroupReview();groupDialog();
      return message('本班分组名单已覆盖');
    }
    case 'folder-group-read': {
      const section=Number(value('section'));
      const candidates=workSelection?.section===section?workSelection.rows.filter(r=>r.selected).map(r=>r.path):[];
      folderGroupDraft={...await api('work-group-preview',{task:state.task,section,paths:[value('path'),...value('paths').split(/\r?\n/),...candidates].filter(Boolean)}),section};
      if(!folderGroupDraft.groups.length)throw new Error('未发现可读取的小组文件夹。');
      return folderGroupView();
    }
    case 'folder-group-confirm': {
      if(!await flushReviewScore())return;
      readFolderGroupEdits();
      const selected=folderGroupDraft.groups.filter(group=>group.selected);
      if(selected.some(group=>group.issues.some(issue=>issue.includes('同组号')))&&
         !confirm('多个目录使用同一组号。确认按所选班级和组号合并？'))return;
      workSelectionBusy=true;
      try{
        const result=await api('work-group-confirm',{task:state.task,section:folderGroupDraft.section,groups:selected});
        let saved=0;
        const failed=[];
        for(let i=0;i<result.files.length;i+=200){
          submitter.textContent=`正在关联 ${i} / ${result.files.length} 份作品…`;
          const rows=result.files.slice(i,i+200);
          try{
            const batch=await api('work-selection-confirm',{task:state.task,section:folderGroupDraft.section,rows,partial:true});
            saved+=batch.files;
            failed.push(...batch.failed);
          }catch(error){
            failed.push(...rows.map(row=>({path:row.path,error:error.message})));
          }
        }
        state.section=folderGroupDraft.section;
        const section=state.section;
        workSelection=failed.length?{task:state.task,section,rows:failed.map(f=>({...f,selected:true}))}:null;
        folderGroupDraft=null;
        await loadReview(state.task,true);await reload();draw();
        showDialog('分组已生成',`<p>已生成 ${result.groups} 个小组，登记 ${saved} 个文件，${failed.length} 个待核对。</p>${failed.length?btn('重新核对','work-match-groups'):''}${failed.map(f=>`<p class="subtle">${safe(f.path)}：${safe(f.error)}</p>`).join('')}<p class="subtle">缺少学号的成员可先评分，正式录入前请核对补齐身份。</p>`);
      }finally{workSelectionBusy=false;}
      return;
    }
    case 'work-paths': return workSelectionPreview(value('paths').split(/\r?\n/).map(path=>path.trim()).filter(Boolean),state.task,target,value('append')==='1');
    case 'work-picker-confirm': return workSelectionPreview(values.getAll('paths'),state.task,target,value('append')==='1');
    case 'personal-folders-preview':
      return previewPersonalFolders(value('paths').split(/\r?\n/).map(p=>p.trim()).filter(Boolean));
    case 'personal-folders-confirm': {
      const {task,section,paths,signature,folders,shared}=personalDraft;
      const selected=Object.fromEntries(folders.map((f,i)=>[f.path,optionalId('student-'+i)]).filter(([,id])=>id));
      if(!Object.keys(selected).length&&!shared)throw new Error('请选择要匹配的学生。');
      workSelectionBusy=true;
      try{
        const result=await api(type,{task,section,paths,signature,selected});
        dialog.close();
        await loadReview(task);draw();
        return message('已登记 '+result.files+' 个作品文件');
      }finally{workSelectionBusy=false;}
    }
    case 'work-selection-confirm': return saveWorkSelection();
    case 'export-appraisals': {
      if(!await flushReviewScore()||!leaveDraft())return;
      const section=optionalId('section');
      if(!section) throw new Error('请选择要导出的教学班。');
      await exportAppraisals(section);
      dialog.close();return;
    }
    case 'attendance-preview': {
      attendanceDraft={...await importFileInput(values),section:state.gradeSection};
      return attendancePreview(target);
    }
    case 'attendance-commit': {
      const result=await api('attendance-import',{...attendanceDraft,phase:'commit'});
      attendanceDraft=null;
      dialog.close();
      await loadGrades();
      return message(`已导入 ${result.imported} 名学生的签到记录${result.archiveWarning?'；原始文件归档未完成：'+result.archiveWarning:''}`);
    }
    case 'assignment-roster': {
      const summary=state.assignmentSummary;
      state.assignmentSummary=await api('assignment-roster',{
        section:summary.section.id,
        original:summary.roster.map(student=>student.id),
        selected:values.getAll('selected').map(Number),
        number:value('number'),name:value('name')
      });
      dialog.close();
      await reload();
      draw();
      return message('平时作业学生名单已保存');
    }
    case 'assignment-summary': {
      if(state.assignmentSaving||!assignmentChangeCount()) return;
      state.assignmentSaving=true;
      target.inert=true;
      try{
        const columns=state.assignmentSummary.tasks.filter(task=>[...state.assignmentScores.values()].some(score=>score.task===task.id))
          .map(task=>({task:task.id,revision:task.revision,
            updates:[...state.assignmentScores.values()].filter(score=>score.task===task.id).map(({student,score})=>({student,score}))}));
        state.assignmentSummary=await api('assignment-sheet',{section:state.section,columns,comments:[...state.assignmentEdits.values()]});
        state.assignmentEdits.clear();
        state.assignmentScores.clear();
        draw();
        return message('修改已保存，平均分已更新');
      }finally{
        state.assignmentSaving=false;
        target.inert=false;
      }
    }
    case 'assignment-add': {
      const section=state.section;
      const summary=await api('assignment-add',{section,title:value('title'),maximum:Number(value('maximum'))});
      dialog.close();
      await reload();
      if(state.page!=='review-assignments'||state.section!==section)return;
      state.assignmentSummary=summary;
      draw();
      const column=summary.tasks.find(task=>task.title===value('title'));
      $(`[data-assignment-score="${column.id}"]`)?.focus();
      return message('已添加作业，请录入成绩并保存修改');
    }
    case 'assignment-inspect': {
      const section=state.section;
      if(!section) throw new Error('请选择教学班。');
      const title=value('title');
      if(!title) throw new Error('请填写本次作业名称。');
      const draft={...await importFileInput(values),section,title};
      const result=await api('assignment-scores',{...draft,simple:true,phase:'preview'});
      if(!target.isConnected||!dialog.open) return;
      assignmentDraft={...draft,signature:result.signature};
      return showAssignmentPreview(result);
    }
    case 'assignment-commit': {
      result=await api('assignment-scores',assignmentPayload('commit'));
      state.section=assignmentDraft.section;
      assignmentDraft=null;
      await reload();
      await loadReview(state.task,true);
      status=`已导入 ${result.counts['可导入']||0} 条学习通成绩`;
      break;
    }
    case 'schedule-preview': result=await api(type,{path:value('path'),term:value('term')});return showSchedulePreview(result.rows,{path:value('path'),term:value('term')});
    case 'archive-location': {
      const changed=await api(type,{path:value('path'),copy_projects:value('mode')==='copy'});
      status=changed.copied?`已更新归档位置，复制了 ${changed.copied} 个项目`:'归档位置已更新';
      break;
    }
    case 'schedule-import': result=await api(type,{path:value('path'),term:value('term'),projects:values.has('projects'),selected:values.getAll('selected').map(v=>JSON.parse(v))});status=`已导入 ${result.sections} 个教学班`+(result.projects?`，归档目录已就绪`:'');break;
    case 'roster-preview': {
      const section=optionalId('section'), path=value('path');
      const preview=await api(type,{section,path});
      if(!target.isConnected||!dialog.open)return;
      const details=(label,rows)=>`<details ${label==='移出'?'open':''}><summary>${label} ${rows.length} 人</summary><p>${rows.map(p=>safe((p.number||'')+' '+p.name)).join('、')}</p></details>`;
      const summary=details('新增',preview.added)+details('保留',preview.kept)+details('移出',preview.removed);
      const back=btn('返回选择名单','roster',{data:`data-id="${section}"`});
      if(preview.issues.length)return showDialog('名单存在冲突',summary+`<ul>${preview.issues.map(issue=>`<li>${safe(issue)}</li>`).join('')}</ul>`+back,true);
      return showDialog('确认覆盖学生名单',summary+form('roster-replace',
        `<input type="hidden" name="section" value="${section}"><input type="hidden" name="path" value="${safe(path)}"><input type="hidden" name="signature" value="${preview.signature}"><p class="subtle">移出的学生已有记录将保留。</p>${back}`,'确认覆盖'),true);
    }
    case 'roster-replace':
      result=await api(type,{section:optionalId('section'),path:value('path'),signature:value('signature')});
      status=`已覆盖名单，共 ${result.count} 名学生`;break;
    case 'roster-add': {
      const section=optionalId('section');
      await api(type,{section,number:value('number'),name:value('name'),admin_class:value('admin_class')});
      await reload();draw();
      await courseRosterDialog(section);
      return message('已新增学生');
    }
    case 'roster-import': result=await api(type,{section:optionalId('section'),path:value('path')});status=`已导入 ${result.count} 名学生`;break;
    case 'material': await api(type,{project:optionalId('project'),number:value('number'),status:value('status'),note:value('note')});status='材料状态已保存';break;
    case 'plan': await api(type,{course:offering().course_id,source:value('source'),details:Object.fromEntries(['process','final','attendance','assignments','participation','method','notes'].map(k=>[k,value(k)]))});status='考核方案已保存';break;
    case 'academic-portal': await api(type,{url:value('url')});status='教务系统网址已保存';break;
    case 'quality-report-text': {
      const updates={}, baseline={};
      for(const paragraph of qualityEdit.editor){
        const input=target.elements.namedItem(paragraph.key);
        const body=input.value;
        if(body===paragraph.text && input.dataset.restore!=='1') continue;
        const replacement=body===paragraph.automatic?null:body;
        if(replacement===paragraph.custom) continue;
        updates[paragraph.key]=replacement;
        baseline[paragraph.key]=paragraph.custom;
      }
      if(!Object.keys(updates).length){dialog.close();return;}
      state.gradeSaving=true;
      try{
        const quality=await api(type,{section:qualityEdit.section,updates,baseline});
        state.gradebook={quality};
        dialog.close();
        draw();
        return message('分析表已保存');
      }finally{state.gradeSaving=false;}
    }
    case 'attendance-rule': {
      state.gradeSaving=true;
      try{
        state.gradebook=await api(type,{section:state.gradeSection,weeks:value('weeks'),
          max_absences:value('max_absences'),late_penalty:value('late_penalty')});
        dialog.close();
        draw();
        return message('考勤规则已保存，成绩已重算');
      }finally{state.gradeSaving=false;}
    }
    case 'grade-final-task': {
      if(state.gradeSaving || state.gradeEdits.size) throw new Error('请先保存成绩修改。');
      state.gradeSaving=true;
      const processForm=$('form[data-form="grade-inputs"]');
      if(processForm) processForm.inert=true;
      try{
        state.gradebook=await api(type,{section:state.gradeSection,task:optionalId('task')});
        draw();
        return message('已更新期末成绩来源');
      }finally{
        if(processForm) processForm.inert=false;
        state.gradeSaving=false;
      }
    }
    case 'grade-inputs': {
      if(!state.gradeEdits.size || state.gradeSaving) return;
      state.gradeSaving=true;
      target.inert=true;
      try{
        state.gradebook=await api(type,{section:state.gradeSection,updates:[...state.gradeEdits.values()]});
        state.gradeEdits.clear();
        draw();
        return message('成绩已保存并重新计算');
      }finally{
        state.gradeSaving=false;
        target.inert=false;
      }
    }
    case 'standard-document': {
      const editor=standardEditor, file=values.get('file');
      if(!file?.size||file.size>16*1024*1024)throw new Error('请选择不超过 16 MB 的 Word 文件。');
      const document={name:file.name,content:await readUpload(file)};
      const preview=await api('task-standard',{...editor.request,phase:'preview',document});
      if(!target.isConnected||!dialog.open)return;
      editor.config=preview.config;
      editor.document={...document,fingerprint:preview.fingerprint};
      return drawStandardEditor();
    }
    case 'standard-save': {
      readStandardEditor();
      const editor=standardEditor;
      const saved=await api('task-standard',{...editor.request,phase:'save',revision:editor.revision,
        config:editor.config,document:editor.document});
      await reload();
      if(editor.back&&target.isConnected&&dialog.open){
        taskEditor.rubric[editor.scope]=saved.config;
        drawTaskEditor();
      }else if(target.isConnected&&dialog.open)dialog.close();
      draw();
      return message('评分标准已保存');
    }
    case 'task-document': {
      const file=values.get('file');
      if([Boolean(file?.size),Boolean(value('source')),Boolean(value('text'))].filter(Boolean).length!==1) throw new Error('请选择一种来源。');
      if(file?.size>16*1024*1024) throw new Error('考核文档最大支持 16 MB。');
      const input=file?.size?{name:file.name,content:await readUpload(file)}:value('source')?{source:optionalId('source')}:{text:value('text')};
      result=await api(type,{...input,kind:value('kind')});
      if(!target.isConnected || !dialog.open) return;
      const {warnings,text,document_name,fingerprint,...recognized}=result;
      importDraft={warnings,text,name:document_name,document:fingerprint?{...input,fingerprint}:null};
      taskEditor={id:optionalId('task')||0,...recognized};
      if(!taskEditor.rubric.levels.length) taskEditor.rubric.levels.push({name:'',min:null,words:[]});
      for(const dimension of taskEditor.rubric.dimensions) if(!dimension.words.length) dimension.words=[[]];
      return drawTaskEditor();
    }
    case 'task': {
      readTaskEditor();
      if(!taskEditor.kind) throw new Error('请选择任务类别。');
      const sameTitle=offering().tasks.find(item=>item.id!==taskEditor.id&&item.title===taskEditor.title.trim());
      if(sameTitle) throw new Error('当前课程已有同名任务。请选择更新该任务，或修改任务名称。');
      result=await api(type,{...taskEditor,offering:offering().id,document:importDraft?.document});
      status=importDraft?'考核任务和评分标准已保存':'评分标准已保存';
      importDraft=null;
      newTaskDraft=null;
      break;
    }
    case 'source': await api(type,{path:value('path'),kind:value('kind'),section:optionalId('section'),offering:sectionBy(optionalId('section'))?.offer.id||optionalId('offering')});status='已登记本地资料';break;
    case 'scan': return workSelectionPreview([value('path'),...value('multiple').split('\n').map(s=>s.trim())].filter(Boolean),state.task,target);
    case 'group': await api(type,{task:state.task,label:value('label')});await loadReview();status='小组已创建';break;
    case 'group-import': throw new Error('请从管理分组的名单预览入口导入。');
    case 'member': await api(type,{task:state.task,group:optionalId('group'),student:optionalId('student')});if(state.student===optionalId('student'))state.group=optionalId('group')||0;await loadReview();status='学生分组已保存';break;
    case 'file-match': await api(type,{task:state.task,file:optionalId('file'),group:optionalId('group'),student:optionalId('student')});await loadReview();status='文件关联已保存';break;
    case 'score-number': {
      const index=Number(value('index')), input=$(`[data-score-index="${index}"]`);
      setValue(index,Number(value('value')),Number(input.max));
      input.value=Number(value('value'));
      dialog.close();return;
    }
    case 'score': {
      if(state.draft?.reportConfig)return flushReviewScore();
      const {student,group}=reviewContext();
      const appraisal=gradeOptions();
      if(!appraisal) throw new Error('请先完成评分。');
      if(!state.draft.tags&&state.draft.overallChoices.length===0) throw new Error('请至少选择一条总分档评语。');
      await api(type,{task:state.task,student:student?.id||null,group:student?null:group?.id||null,
        score:state.draft.score,parts:state.draft.parts,note:state.draft.note,overall_choices:state.draft.overallChoices,
        choices:appraisal.sets.length?state.draft.choices:state.draft.overallChoices,keep_imported_total:appraisal.imported});
      state.draft=null;
      await loadReview();
      if(submitter?.name==='advance') advanceStudent();
      status=student?'个人成绩已保存':'小组参考分已保存';break;
    }
    default: return;
  }
  await reload();
  if(dialog.open) dialog.close();
  if(isGradePage(state.page) && type==='plan') await loadGrades();
  else {
    if(isReviewPage(state.page)&&type==='task') await loadReview(state.task,true);
    draw();
  }
  message(status+(result?.archiveWarning?'；原始文件归档未完成：'+result.archiveWarning:''));
}
window.addEventListener('focus',refreshMaterialProject);
document.addEventListener('visibilitychange',()=>{if(!document.hidden) refreshMaterialProject();});
dialog.addEventListener('cancel',event=>{if(aiFlow?.busy){event.preventDefault();return;}if(materialBatchSaving||coverBusy||workSelectionBusy||backToNewTask()) event.preventDefault();});
dialog.addEventListener('close',()=>{
  if(dialog.open) return;
  workSelection=null;folderGroupDraft=null;aiFlow=null;
});
document.addEventListener('click',async event=>{
  const button=event.target.closest('[data-action]');
  if(!button) return;
  const busy=['archive-generate','archive-template-generate','material-batch','material-choose','material-open','material-edit','pick','pick-work-files','pick-work-folders','personal-pick','work-select-recheck','group-image-reparse','project-create','open-project','open-archive','restore','export-grades','export-appraisals','export-quality','raw-organize','raw-open','raw-open-import'].includes(button.dataset.action);
  if(busy) button.disabled=true;
  try{await handleButton(button);}catch(error){
    const area=dialog.open&&$('.form-error',dialog);
    if(area) area.textContent=error.message;else message(error.message,true);
  }finally{if(busy) button.disabled=false;}
});
document.addEventListener('submit',async event=>{
  const target=event.target;
  if(!target.dataset.form) return;
  event.preventDefault();
  const submitters=$$('button[type="submit"]',target);
  const errorArea=$('.form-error',target);
  if(errorArea) errorArea.textContent='';
  submitters.forEach(button=>button.disabled=true);
  const label=event.submitter?.textContent;
  if(event.submitter && ['task-document','standard-document'].includes(target.dataset.form)) event.submitter.textContent='正在识别…';
  if(event.submitter && target.dataset.form==='ai-send')event.submitter.textContent='正在生成，请勿重复调用…';
  if(event.submitter && target.dataset.form==='archive-location') event.submitter.textContent='正在更新…';
  if(event.submitter && ['scan','work-paths'].includes(target.dataset.form))event.submitter.textContent='正在读取所有子文件夹…';
  try{await submitForm(target,event.submitter);}catch(error){if(errorArea) errorArea.textContent=error.message;else message(error.message,true);}
  finally{submitters.forEach(button=>button.disabled=button.dataset.imageReady==='false'||(target.dataset.form==='work-selection-confirm'&&!workSelection?.rows.some(r=>r.selected&&!r.saved)));if(event.submitter && label!==undefined) event.submitter.textContent=label;}
});
document.addEventListener('input',event=>{
  const target=event.target;
  if(target.form?.dataset.form==='standard-save'){
    if(/^(max$|grade-|limit-|dimension-|points-)/.test(target.name)){
      readStandardEditor();
      $('#standard-ranges').innerHTML=standardRanges(standardEditor.config);
      if(target.name.startsWith('grade-')){
        const i=Number(target.name.slice(6));
        $$('[data-standard-grade="'+i+'"]').forEach(cell=>cell.textContent=target.value.trim()||'待命名');
      }
    }
    return;
  }
  if(target.dataset.filmRange!==undefined){
    const d=filmDraft,i=+target.dataset.filmRange,dim=d.config.dimensions[i];
    d.scores[i]=+target.value;
    $(`[data-film-number="${i}"]`).value=target.value;
    $(`[data-film-grade="${i}"]`).textContent='/ '+dim.max+' · '+d.config.levels[filmLevel(d.scores[i],dim.max,d.config)].name;
    if(d.scores.every(score=>score!==null)){
      const total=d.scores.reduce((sum,v)=>sum+v,0);
      $('#film-total').textContent='成片总分 '+total+'/'+d.config.max+' · '+d.config.levels[filmLevel(total,d.config.max,d.config)].name;
    }
    return filmChanged(false);
  }
  if(target.name==='film-note'||target.name==='film-final'){
    if(target.name==='film-note'){
      filmDraft.note=target.value;
      if(filmDraft.manual===null){
        const text=filmText(filmDraft);$('[name="film-final"]').value=(text?text+'。':'')+target.value;
      }
    }else filmDraft.manual=target.value;
    $('#film-length').textContent=[...($('[name="film-final"]').value)].length;
    return filmChanged(false);
  }
  if(target.matches('[data-assignment-score]')) return editAssignmentScore(target);
  if(target.matches('[data-assignment-comment]')) return editAssignmentComment(target);
  if(target.matches('[data-grade-field]')) return editGrade(target);
  applyScoreChanges(target);
});
document.addEventListener('change',async event=>{
  const target=event.target;
  if(target.form?.dataset.form==='ai-settings-save'&&target.name==='provider'){
    const preset=aiSettings.presets.find(p=>p.id===target.value),f=target.form;
    f.elements.protocol.value=preset.protocol;f.elements.base_url.value=preset.base_url;f.elements.model.value='';f.elements.api_key.value='';
    const link=$('#ai-docs');if(link){link.href=preset.docs||'https://developers.openai.com/api/docs/quickstart';link.hidden=!preset.docs;}
    return;
  }
  if(target.name==='ai_file'){
    const file=target.files[0],area=$('.form-error',target.form);if(!file)return;
    const formElement=target.form,submit=$('button[type="submit"]',formElement);submit.disabled=true;
    try{
      if(file.size>16*1024*1024)throw new Error('文档最大支持 16 MB。');
      const result=await api('ai-document-text',{name:file.name,content:await readUpload(file)});
      if(target.isConnected){formElement.elements.ai_text.value=result.text;aiFlow.text=result.text;area.textContent='已在本机提取文字，请核对后预览。';}
    }catch(e){area.textContent=e.message;}finally{submit.disabled=false;}
    return;
  }
  const action=target.id, oldValue={term:state.term,'review-course':state.offering,'review-task':state.task,'review-section':state.section,
    'grade-course':state.offering,'grade-section':state.gradeSection}[action];
  if(target.id==='film-speed'){const video=$('.film-video video');if(video)video.playbackRate=+target.value;return;}
  if(target.id==='film-video'){filmDraft.video=+target.value;filmChanged(false);draw();return;}
  if(target.dataset.filmRange!==undefined||target.dataset.filmNumber!==undefined){
    const index=Number(target.dataset.filmRange??target.dataset.filmNumber);
    if(!target.checkValidity()){target.reportValidity();return;}
    filmDraft.scores[index]=target.value===''?null:Number(target.value);
    filmChanged();return;
  }

  if(oldValue!==undefined&&$('#film-panel')&&!await saveFilm()){target.value=oldValue;return;}
  if(oldValue!==undefined && !(await flushReviewScore()&&leaveDraft())){target.value=oldValue;return;}
  try{
    if(target.dataset.workRow!==undefined){
      if(workSelectionBusy)return;
      const row=workSelection.rows[+target.dataset.workRow],field=target.dataset.workField;
      row[field]=field==='selected'?target.checked:(Number(target.value)||null);
      const status=$('[data-work-status]',target.closest('tr'));
      if(!row.saved)status.textContent=row.group!==row.originalGroup||row.student!==row.originalStudent?'已手动调整':row.status;
      return workSelectionCount();
    }else if(target.name==='source_section'&&target.closest('[data-form="cover-copy-preview"]')){
      target.form.elements.source_text.value=sectionBy(+target.value).name;
    }else if(target.name==='source_mode'&&target.closest('[data-form="cover-copy-preview"]')){
      $('#cover-upload').hidden=target.value!=='upload';
    }else if(action==='cover-preview-section'){
      const holder=$('.cover-preview-paper',dialog).parentElement;
      $('.cover-preview-paper',holder).outerHTML=`<div class="document-view cover-preview-paper" data-cover-focus="${coverPreview.focus_ratio||.6}" data-initial-page="${coverPreview.focus_page||1}" data-document="/api/cover-previews/${coverPreview.token}/${target.value}" data-title="材料预览"><p class="empty">正在加载…</p></div>`;
      prepareDocuments(holder);
    }else if(action==='platform-export-course'){
      const current=target.closest('form');
      platformExportDialog(current.elements.platform.value,current.elements.operation.value,+target.value);
    }else if(action==='project-offering'){
      projectAddDialog(+target.value);
    }else if(action==='project-section'){
      projectSectionFields();
    }else if(target.matches('[data-attendance-student]')){
      await editAttendanceStatus(target);
    }else if(target.name==='academic-address'){
      const input=target.form.elements.namedItem('entry_url')||target.form.elements.namedItem('url');
      input.value=target.value;
      if(!target.value)input.focus();
    }else if(action==='preparation-section'){
      state.archiveSection=state.section=state.gradeSection=+target.value;
      state.offering=sectionBy(state.archiveSection).offer.id;
      draw();
    }else if(action==='archive-section'){
      state.archiveSection=state.gradeSection=state.section=+target.value;
      state.offering=sectionBy(state.archiveSection).offer.id;
      await loadArchive();draw();
    }else if(action==='term'){
      state.term=target.value;state.offering=termOfferings()[0]?.id||0;await navigate(state.page);
    }else if(action==='grade-course'){
      state.offering=+target.value;await loadGrades();
    }else if(action==='grade-section'){
      state.archiveSection=state.gradeSection=+target.value;await loadGrades();
    }else if(action==='review-course'){
      state.offering=+target.value;await loadReview(0,true);draw();
    }else if(action==='review-task'){
      await loadReview(+target.value,true);draw();
    }else if(action==='review-section'){
      state.archiveSection=state.section=+target.value;state.group=0;state.student=0;state.draft=null;state.file=0;
      if(state.page==='review-assignments') await loadReview(state.task,true);
      draw();
    }else if(target.name==='attendance-sheet'){
      const container=target.closest('.dialog-body');
      target.disabled=true;
      try{await attendancePreview(container,target.value);}finally{target.disabled=false;}
    }else if(action==='preview-file'){
      state.file=+target.value;
      const selectValue=state.file, file=reviewContext().files.find(f=>f.id===selectValue);
      const panel=target.closest('.panel'), preview=$('.preview',panel), flags=fileFlags(file), meta=file.metadata;
      preview.innerHTML=mediaView(file);
      prepareDocuments(preview);
      const label=[file.kind,file.match,meta.duration?`${Math.floor(meta.duration/60)} 分 ${Math.floor(meta.duration%60)} 秒`:'',meta.width&&meta.height?`${meta.width} × ${meta.height}`:''].filter(Boolean).map(safe).join(' · ');
      $('.preview-info',panel).innerHTML=label+(flags.length?`<div class="section-gap">${flags.map(flag=>tag(flag,'warn')).join(' ')}</div>`:'');
      $('[data-action="work-open-location"]',target.parentNode).dataset.id=file.id;
    }else if(action==='file-filter') filesDialog(target.value);
  }catch(error){message(error.message,true);}
});
document.addEventListener('load',event=>{
  const img=event.target;
  if(img.tagName!=='IMG') return;
  const pane=img.closest('.cover-preview-paper');
  if(!pane) return;
  const ratio=Number(pane.dataset.coverFocus);
  if(Number.isFinite(ratio)) pane.scrollTop=Math.max(0,img.getBoundingClientRect().top-pane.getBoundingClientRect().top+pane.scrollTop+img.clientHeight*ratio-pane.clientHeight*.45);
},true);
document.addEventListener('error',event=>{
  if(event.target?.tagName==='VIDEO'&&$('#video-error')) $('#video-error').hidden=false;
},true);
window.addEventListener('hashchange',async()=>{
  const page=pageFromHash(location.hash.slice(1));
  if(!state.overview||page===state.page) return;
  if(state.page==='review-final'&&$('#film-panel')&&!await saveFilm()){history.replaceState(null,'',`#${state.page}`);return;}
  if(!(await flushReviewScore()&&leaveDraft())){
    history.replaceState(null,'',`#${state.page}`);
    return;
  }
  try{await navigate(page);}
  catch(error){message(error.message,true);}
});
window.addEventListener('beforeunload',event=>{if(filmDraft?.dirty||filmRequest||reviewSaveRequest||workSelectionBusy||coverBusy||materialBatchSaving||state.gradeSaving||(isReviewPage(state.page)&&state.draft?.dirty)||state.gradeEdits.size||assignmentChangeCount()){event.preventDefault();event.returnValue='';}});
try{
  await reload();
  if(Object.hasOwn(pageAliases,initialHash)) history.replaceState(null,'',`#${state.page}`);
  if(Object.hasOwn(archivePages,state.page)||state.page==='generation')await loadArchive();
  if(isReviewPage(state.page)) await loadReview(0,true);
  if(state.page==='platforms') await loadPlatforms();
  else if(isGradePage(state.page)) await loadGrades();
  else draw();
}catch(error){main.textContent=`无法连接本地工作台。${error.message}`;}

automaticUpdateNotice();
setInterval(automaticUpdateNotice,21600000);

document.addEventListener('keydown',event=>{
  if(state.page!=='review-final'||!$('#film-panel')||dialog.open)return;
  if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='s'){event.preventDefault();saveFilm();return;}
  if(event.target.closest('button,input,textarea,select,[contenteditable]'))return;
  const video=$('.film-video video');if(!video)return;
  if(event.code==='Space'){event.preventDefault();if(video.paused)video.play().catch(()=>{});else video.pause();}
  if(event.target===video&&['ArrowLeft','ArrowRight'].includes(event.key)){
    event.preventDefault();video.currentTime=Math.max(0,Math.min(video.duration||Infinity,video.currentTime+(event.key==='ArrowLeft'?-5:5)));
  }
});
