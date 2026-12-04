const $ = (query, parent = document) => parent.querySelector(query);
const $$ = (query, parent = document) => [...parent.querySelectorAll(query)];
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
const nav = {home:['归档工作台','home'],platforms:['平台同步','upload'],courses:['课程管理','courses'],review:['作品评阅','review'],
  grades:['成绩计算','check'],academic:['教务系统','file'],sources:['资料与模板','folder']};
const reviewPages={'review-final':'期末作品','review-assignments':'平时作业'};
const gradePages={'grade-attendance':'考勤表','grade-process':'过程性成绩','grade-entry':'成绩录入粘贴'};
const academicPages={'academic-entry':'成绩录入粘贴','academic-quality':'课程考核质量分析'};
const pageAliases={review:'review-final',grades:'grade-attendance',academic:'academic-entry'};
const pageFromHash=hash=>{
  const page=Object.hasOwn(pageAliases,hash)?pageAliases[hash]:hash;
  return [nav,reviewPages,gradePages,academicPages].some(pages=>Object.hasOwn(pages,page))?page:'home';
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
const pathField = (name='path', label='本地文件路径', folder=false,context=null) => `<label class="label"><span>${safe(label)}</span><div class="inline-field"><input name="${name}" placeholder="选择文件或粘贴本地路径">${btn('选择','pick',{glyph:'folder',data:`data-field="${name}" data-folder="${folder?1:0}"`+(context?` data-kind="${context.kind}" data-section="${context.section||''}" data-term="${safe(context.term||'')}"`:'')})}</div></label>`;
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
async function reload(){
  state.overview=await api('overview');
  if(!state.overview.offerings.some(o=>o.term===state.term)) state.term=state.overview.offerings[0]?.term || '';
  if(!termOfferings().some(o=>o.id===state.offering)) state.offering=termOfferings()[0]?.id || 0;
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
    state.file=0;
    state.draft=null;
    const students=data?.students.filter(s=>!state.section||s.section_id===state.section)||[];
    const ids=new Set(students.map(s=>s.id));
    const group=data?.groups.find(g=>!state.section||g.members.some(m=>ids.has(m.enrollment_id)));
    state.group=group?.id || 0;
    state.student=group?.members.find(m=>ids.has(m.enrollment_id))?.enrollment_id || (group ? 0 : students[0]?.id || 0);
  }
}
async function navigate(page, {course=0,project=0,gradeSection=0}={}){
  page=pageFromHash(page);
  state.page=page;
  if(course) state.offering=course;
  if(gradeSection) state.gradeSection=gradeSection;
  state.project=project;
  if(page==='home'&&project){await api('material-prepare',{project:sectionBy(project).project_id});await reload();}
  if((nav[page]||isReviewPage(page)||isGradePage(page)) && location.hash.slice(1)!==page) history.replaceState(null,'',`#${page}`);
  if(page==='platforms'){await loadPlatforms();return;}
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
  const groups={review:[reviewPages,['review','file']],grades:[gradePages,['calendar','check','file']],
    academic:[academicPages,['file','check']]};
  const navigation=Object.entries(nav).map(([key,[label,glyph]])=>{
    if(!groups[key]) return navButton(key,label,glyph);
    const [children,glyphs]=groups[key];
    const items=Object.entries(children);
    return navButton(items[0][0],label,glyph,Object.hasOwn(children,state.page),true)+
      `<div class="nav-sub" aria-label="${label}分类">${items.map(([id,name],i)=>navButton(id,name,glyphs[i])).join('')}</div>`;
  }).join('');
  $('#sidebar').innerHTML=`<div class="brand"><span class="logo">${icon('logo')}</span><div class="brand-info"><strong>华珠教师归档工作台</strong><small>V1.0</small></div></div><nav class="nav" aria-label="主要导航">${navigation}</nav><div class="sidebar-foot"><span class="online"></span><span>本地运行 · 数据已连接</span></div>`;
  const terms=[...new Set(state.overview.offerings.map(o=>o.term))];
  const pageLabel=isReviewPage(state.page)?`作品评阅 / ${reviewPages[state.page]}`:isGradeSubpage(state.page)?`成绩计算 / ${gradePages[state.page]}`:isAcademicPage(state.page)?`教务系统 / ${academicPages[state.page]}`:nav[state.page][0];
  $('#topbar').innerHTML=`<div class="crumb"><span>工作台</span>${icon('chevron')}<strong>${pageLabel}${state.project?' / 归档详情':''}</strong></div>${terms.length?`<label class="top-term">${icon('calendar')}<select id="term" aria-label="切换学期">${terms.map(term=>option(term,term,state.term)).join('')}</select></label>`:''}`;
  main.className=state.page==='review-final'?'review-page':'';
  const pages={home:state.project?projectPage:homePage,courses:coursesPage,sources:sourcesPage,platforms:platformsPage,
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
  const courses=termOfferings();
  const allSections=courses.flatMap(course=>course.sections.map(s=>({...s,course})));
  const sections=allSections.filter(s=>s.project_id);
  const metrics=[['课程',courses.length,'courses',''],['教学班',allSections.length,'people','slate'],['归档项目',sections.length,'folder','orange'],['已评阅学生',allSections.reduce((sum,s)=>sum+s.graded,0),'check','green']];
  return title('学期归档工作台','按教学班查看材料、管理归档进度和进入作品评阅。',btn('打开归档总目录','open-archive',{glyph:'folder'})+btn('更改归档位置','archive-location')+btn('导入学期课表','schedule',{className:'primary',glyph:'upload'}),state.term?`${icon('calendar')}${safe(state.term)}`:'')+
    `<div class="cards">${metrics.map(([name,value,glyph,color])=>`<div class="metric"><span class="metric-icon ${color}">${icon(glyph)}</span><div><span>${name}</span><strong>${value}</strong></div></div>`).join('')}</div>`+
    `<p class="archive-path subtle">归档总目录 <span>${safe(state.overview.directory)}</span></p><section class="panel">${header('教学班归档项目',`${sections.length} 个归档项目`,`<div class="actions">${btn('新增','project-add',{className:'small primary',glyph:'plus'})}${btn('删除','project-remove',{className:'small',glyph:'trash',data:sections.length?'':'disabled'})}</div>`)}`+
    (sections.length?`<div class="table-wrap"><table><thead><tr><th>课程</th><th>教学班</th><th>学生名单</th><th>正式归档</th><th>项目状态</th><th>操作</th></tr></thead><tbody>${sections.map(s=>`<tr data-filter="${safe(`${s.course.name} ${s.code} ${s.name}`)}"><td><span class="row-title">${safe(s.course.name)}</span><span class="row-sub">${safe(s.course.code)} · ${safe(s.course.assessment || '待补充')}</span></td><td><span class="row-title">${safe(s.code)}</span><span class="row-sub">${safe(s.name)}</span></td><td class="nobr">${s.enrolled}${s.expected===null?'':` / ${s.expected}`}${s.enrolled&&s.expected!==null&&s.enrolled!==s.expected?'<span class="row-sub">待核对</span>':''}</td><td>${s.project_id?progress(s):'—'}</td><td>${s.project_id ? tag(s.required>0 && s.completed===s.required?'已完成':'进行中',s.required>0 && s.completed===s.required?'good':'info'):tag('待创建','warn')}</td><td><div class="actions">${btn(s.project_id?'查看详情':'创建项目',s.project_id?'project-view':'project-create',{className:'small',data:`data-id="${s.id}"`})}${s.project_id?btn('打开文件位置','open-project',{className:'small',glyph:'folder',data:`data-project="${s.project_id}"`}):''}</div></td></tr>`).join('')}</tbody></table></div>`:empty('暂无归档项目，点击右上角“新增”创建。'))+'</section>';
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
  return title(s.name,`${s.offer.name} · 教学班 ${s.code}`,btn('返回工作台','home')+btn('评阅本班','review-section',{glyph:'review',data:`data-id="${s.id}"`})+btn('计算成绩','grade-section',{glyph:'check',data:`data-id="${s.id}"`})+btn('打开文件位置','open-project',{className:'primary',glyph:'folder',data:`data-project="${s.project_id}"`}),`${icon('folder')}班级归档`)+
    `<div class="panel"><div class="panel-body details-grid"><div><span>正式归档</span>${progress(s)}</div><div><span>已有文件的材料</span><b>${s.present} 项</b></div><div><span>名单核对</span><b>${s.enrolled}${s.expected===null?'':` / ${s.expected}`} 人</b></div><div><span>期末已评分</span><b>${s.graded} 人</b></div></div></div>`+
    `<section class="panel">${header('正式归档材料','点击当前文件在 Office/WPS 中编辑，保存后刷新进度并确认材料状态。',btn('刷新进度','refresh-project',{className:'small'}))}<div class="table-wrap"><table><thead><tr><th>材料名称</th><th>当前文件</th><th>状态</th><th>操作</th></tr></thead><tbody>${s.materials.map(item=>materialRow(s,item)).join('')}</tbody></table></div></section><p class="subtle" title="${safe(s.directory)}">${safe(s.directory)}</p>`;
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
      platformData=result;
      if(!dialog.open) draw();
    }
  }catch(error){message(error.message,true);}
  finally{
    platformLoading=false;
    if(state.page==='platforms') platformPoll=setTimeout(loadPlatforms,2500);
  }
}
function platformsPage(){
  const intro=title('平台同步','登录教学平台，按学期、课程和教学班导出原始资料。');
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
    `<section class="panel">${header(course.name,`${course.code} · ${[course.teacher,course.department,course.assessment].filter(Boolean).join(' · ')}`,`<div class="actions">${btn('批量填写班级材料','material-batch',{className:'small',glyph:'file',data:`data-id="${course.id}"`})}${btn('去评阅','review-course',{className:'small',glyph:'review',data:`data-id="${course.id}"`})}</div>`)}<div class="table-wrap"><table><thead><tr><th>教学班</th><th>实际 / 课表</th><th>操作</th></tr></thead><tbody>${course.sections.map(s=>`<tr><td><span class="row-title">${safe(s.code)}</span><span class="row-sub">${safe(s.name)}</span></td><td>${s.enrolled} / ${s.expected??'—'}${s.expected!==null && s.enrolled!==s.expected?'<span class="row-sub">待核对</span>':''}</td><td><div class="actions">${btn('查看名单','roster-show',{className:'small',data:`data-id="${s.id}"`})}${btn('导入','roster',{className:'small',data:`data-id="${s.id}"`})}${btn('计算成绩','grade-section',{className:'small',data:`data-id="${s.id}"`})}</div></td></tr>`).join('')}</tbody></table></div></section>`+
    `<section class="panel">${header('课程考核方案',plan.method || '待设置考核方式',btn('编辑方案','plan',{className:'small'}))}<div class="panel-body"><div class="details-grid"><div><span>过程成绩</span><b>${weight(plan.process)}</b></div><div><span>期末成绩</span><b>${weight(plan.final)}</b></div><div><span>考勤 / 作业 / 课堂表现</span><b>${[plan.attendance,plan.assignments,plan.participation].map(weight).join(' / ')}</b></div><div><span>方案依据</span><b>${course.plan_source?'已登记':'—'}</b></div></div>${plan.notes?`<p class="subtle section-gap">${safe(plan.notes)}</p>`:''}</div></section>`+
    `<section class="panel">${header('考核任务与评分标准','平时作业和期末作品分别保存规则和成绩。',`<div class="actions">${btn('新建任务','task-edit',{className:'small',glyph:'plus'})}${btn('导入文档并识别','task-document',{className:'small primary',glyph:'upload'})}</div>`)}${course.tasks.length?`<div class="table-wrap"><table><thead><tr><th>任务</th><th>评分方式</th><th>操作</th></tr></thead><tbody>${course.tasks.map(t=>`<tr><td><span class="row-title">${safe(t.title)}</span><span class="row-sub">${safe(t.kind)}${t.document_name?` · ${safe(t.document_name)}`:''}</span></td><td>${safe(t.mode)}<span class="row-sub">${t.rubric.levels.length} 个等级 · ${t.rubric.dimensions.length} 个维度</span></td><td><div class="actions">${btn('编辑评分标准','task-edit',{className:'small',data:`data-id="${t.id}"`})}${btn(t.kind==='平时作业'?'查看点评表':'前往评阅','task-review',{className:'small',data:`data-id="${t.id}"`})}</div></td></tr>`).join('')}</tbody></table></div>`:empty('暂无考核任务。')}</section></div></div>`;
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
      ${expected!=null&&people!==expected?tag('名单待核对','warn'):''}</div>`:''}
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
    <p class="subtle">按学号匹配当前教学班。确认前可核对签到活动、匹配人数和待核对记录。</p>`,'预览签到'));
}
async function attendancePreview(target, sheet){
  const result=await api('attendance-import',{...attendanceDraft,phase:'preview',sheet});
  if(!target.isConnected||!dialog.open) return;
  attendanceDraft.sheet=result.sheet;
  attendanceDraft.signature=result.signature;
  const {events,counts,issues,issueCount}=result;
  const sheetPicker=result.sheets.length>1?select('attendance-sheet','工作表',result.sheets.map(s=>option(s,s,result.sheet)).join('')):'';
  const contents=`<p><strong>${safe(result.section)}</strong> · ${safe(attendanceDraft.name)}</p>${sheetPicker}
    <div class="callout small">匹配 ${counts.matched} 人 · 未匹配 ${counts.unmatched} 条 · 新签到 ${counts.new} 条 · 重复签到 ${counts.duplicate} 条 · 待核对状态 ${counts.pending} 条</div>
    <details open><summary>已识别 ${events.length} 个签到列</summary><ol class="attendance-preview-events">${events.map(e=>`<li>${safe(e.date+' '+e.label)}${e.occurrence>1?`（同类第 ${e.occurrence} 条）`:''}</li>`).join('')}</ol></details>
    ${issues.length?`<div class="table-wrap"><table><thead><tr><th>原表行</th><th>学号</th><th>姓名</th><th>签到</th><th>待核对</th></tr></thead><tbody>${issues.map(i=>`<tr><td>${i.row}</td><td>${safe(i.number)}</td><td>${safe(i.name)}</td><td>${safe(i.event||'')}</td><td>${safe(i.reason)}${i.value?` · ${safe(i.value)}`:''}</td></tr>`).join('')}</tbody></table></div>${issueCount>issues.length?`<p class="subtle">展示 ${issues.length} / ${issueCount} 条待核对。</p>`:''}`:''}
    ${result.canSave?'':'<p class="subtle">没有需要保存的新记录。</p>'}`;
  showDialog('核对学习通签到',result.canSave?form('attendance-commit',contents,'确认导入'):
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
  const page=title(gradePages[state.page],hint,actions)+gradesScope();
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
      <tbody>${rows.map(row=>`<tr>${row.entry.map((value,index)=>`<td class="${index===7?'grade-result':index<2?'nobr':''}">${safe(value??'')}</td>`).join('')}</tr>`).join('')}</tbody></table></div></section>`;
}
function academicPage(){
  const portal=state.overview.academicPortal;
  const page=title('成绩录入粘贴','核对粘贴表后，打开学校教务系统录入。',
    btn('返回成绩计算','navigate',{data:'data-page="grade-entry"'})+btn(portal?'修改教务网址':'设置教务网址','academic-portal')+
    (portal?`<a class="button primary" href="${safe(portal)}" target="_blank" rel="noopener noreferrer">打开教务系统</a>`:''))
    +gradesScope();
  const pending=gradeTablePending();
  return page+(pending??entryPanel());
}
function academicQualityPage(){
  const pending=gradeTablePending();
  const page=title('课程考核质量分析','按当前教学班的汇总成绩自动生成。',
    state.gradebook?.quality?btn('编辑分析表','edit-quality')+
      btn('导出 PDF','export-quality',{className:'primary',glyph:'file'}):'')+gradesScope();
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
  showDialog('编辑分析表',form('quality-report-text',`<p class="subtle">${safe(report.section.code+' · '+report.section.name)}。成绩统计随汇总表更新，手改的段落保存后用于预览和导出。</p>${fields}`,'保存修改'),true);
}
function sourcesPage(){
  const sources=state.overview.sources;
  return title('资料与模板','查看课表、学习通数据、作品目录、考核试卷和学校模板的本地来源。',btn('登记本地资料','source',{className:'primary',glyph:'plus'}))+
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
  if(['mp4','m4v','mov','webm','avi','mkv'].includes(suffix)) return `<video controls playsinline preload="metadata" src="${url}"></video><div class="callout warn small" id="video-error" hidden>浏览器无法解码此视频。可通过上方的原件链接查看。</div>`;
  if(['pdf','doc','docx'].includes(suffix)) return `<div class="document-view" data-document="${url}" data-title="${safe(file.name)}"><p class="empty">正在加载文档…</p></div>`;
  if(suffix==='txt') return `<iframe title="${safe(file.name)}" src="${url}"></iframe>`;
  if(['png','jpeg','jpg','webp'].includes(suffix)) return `<img alt="${safe(file.name)}" src="${url}">`;
  return empty('可使用原件链接查看此文件。');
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
  const actions=btn('导入学习通平时成绩','assignment-import',{className:'primary',glyph:'upload',data:section?'':'disabled'})+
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
        aria-label="${safe(`综合点评 ${student.name} ${student.number}`)}">\n${safe(comment)}</textarea></td></tr>`;
  }).join('');
  return heading+filters+`<form data-form="assignment-summary" class="panel grade-panel" id="assignment-appraisal">
    <div class="assignment-sheet-title"><h2>${safe(data?.title||'平时作业点评表')}</h2></div>
    <div class="assignment-sheet-toolbar">
      <p class="subtle">${tasks.length?'各次分数折为百分制，齐全后等权平均。':'点击「导入学习通平时成绩」新建首次作业。'}</p>
      <div class="actions"><span class="subtle" id="assignment-status" role="status">${assignmentChangeCount()?`${assignmentChangeCount()} 项待保存`:''}</span>
        <button class="button small" type="submit" ${assignmentChangeCount()?'':'disabled'}>保存修改</button></div>
    </div>
    <div class="form-error" role="alert"></div>
    <div class="table-wrap"><table class="grade-table assignment-table"><thead><tr>
      <th scope="col">序号</th><th scope="col">学号</th><th scope="col">姓名</th>
      ${tasks.map((task,index)=>`<th scope="col">第 ${index+1} 次<span class="row-sub">${safe(task.title)}</span>
        <div class="assignment-column-actions">
          ${btn('➖','assignment-delete-column',{className:'small',title:`删除「${task.title}」整列成绩`,
            data:`data-id="${task.id}" aria-label="删除「${safe(task.title)}」整列成绩"`})}</div></th>`).join('')}
      <th scope="col">平均成绩</th><th scope="col">综合点评</th>
    </tr></thead><tbody>${rows}</tbody></table></div>
    ${students.length?'':empty(section?'该教学班暂无学生名单。':'该课程暂无教学班。')}
  </form>`;
}
function reviewPage(){
  const course=offering();
  const data=state.review;
  const config=title('期末作品','评阅期末作品，按个人保存分数和点评。',data?
    btn('导出期末作品点评表','export-appraisals',{className:'primary',glyph:'file'})+
    btn('核对提交','checks',{glyph:'check'})+btn('扫描作品目录','scan',{glyph:'folder'}):course?btn('设置考核任务','courses',{className:'primary',glyph:'courses'}):'');
  if(!course) return config+`<section class="panel">${empty('请先导入课表并建立考核任务。')}</section>`;
  const tools=`<div class="review-tools"><select id="review-course" aria-label="评阅课程">${termOfferings().map(o=>option(o.id,o.name,course.id)).join('')}</select>${data?`<select id="review-task" aria-label="考核任务">${reviewTasks().map(t=>option(t.id,t.title,state.task)).join('')}</select><select id="review-section" aria-label="按教学班筛选"><option value="0">所有教学班</option>${course.sections.map(s=>option(s.id,s.code,state.section)).join('')}</select>${btn('管理分组','groups')}${btn('匹配文件','files')}`:''}</div>`;
  if(!data) return config+tools+`<section class="panel">${empty('这门课程暂无期末作品任务。可在课程管理中添加。')}</section>`;
  const ctx=reviewContext();
  const {group,student,files}=ctx;
  const byId=new Map(data.students.map(s=>[s.id,s]));
  const memberIds=new Set(data.groups.flatMap(g=>g.members.map(m=>m.enrollment_id)));
  const graded=new Set(data.scores.filter(s=>s.enrollment_id).map(s=>s.enrollment_id));
  const studentRow=(s,g=0)=>`<button class="list-button ${g?'indent':''} ${student?.id===s.id?'active':''}" data-action="select-student" data-id="${s.id}" data-group="${g}"><span><strong>${safe(s.name)}</strong><small>${safe(s.section_code)}${s.admin_class?` · ${safe(s.admin_class.replace(/^戏剧影视导演/, '戏导'))}`:''}</small></span>${graded.has(s.id)?tag('已评','good'):''}</button>`;
  const filtered=s=>s&&(!state.section||s.section_id===state.section);
  const groups=data.groups.filter(g=>!state.section||g.members.some(m=>filtered(byId.get(m.enrollment_id))));
  const independent=data.students.filter(s=>!memberIds.has(s.id)&&filtered(s));
  const reviewFile=files.find(f=>f.id===state.file) || (student&&files.find(f=>f.enrollment_id===student.id)) || files.find(f=>f.kind==='视频') || files[0];
  const selectedCount=group?group.members.filter(m=>graded.has(m.enrollment_id)).length:0;
  const contextLabel=student?`${student.name} · ${student.section_code}`:group?.label||'';
  const mediaFlags=reviewFile?fileFlags(reviewFile):[];
  let previewDetail='';
  if(reviewFile?.kind==='视频'){
    const {duration,width,height}=reviewFile.metadata;
    previewDetail=[duration?`${Math.floor(duration/60)} 分 ${Math.floor(duration%60)} 秒`:'',width&&height?`${width} × ${height}`:''].filter(Boolean).join(' · ');
  }
  return config+tools+`<div class="review-grid"><section class="panel">${header('小组与学生',`${groups.length} 组 · ${data.students.filter(filtered).length} 人`)}<div class="queue">${groups.map(g=>{
    const members=g.members.map(m=>byId.get(m.enrollment_id)).filter(filtered);
    const selected=group?.id===g.id;
    const classes=new Set(g.members.map(m=>byId.get(m.enrollment_id)).filter(Boolean).map(s=>s.admin_class||s.section_code));
    return `<button class="list-button ${selected&&!student?'active':''}" data-action="select-group" data-id="${g.id}"><span><strong>${safe(g.label)}</strong><small>${members.length} 人${classes.size>1?' · 跨班':''}</small></span>${icon('chevron')}</button>${selected?members.map(s=>studentRow(s,g.id)).join(''):''}`;
  }).join('')}${independent.length?`<details ${group?'':'open'}><summary class="queue-label">${groups.length?'未分组学生':'学生名单'} · ${independent.length} 人</summary>${independent.map(s=>studentRow(s)).join('')}</details>`:''}${!groups.length&&!independent.length?empty('请先导入学生名单或扫描作品。'):''}</div></section>`+
    `<section class="panel">${header('作品预览',contextLabel||'从左侧选择小组或学生')}${reviewFile?`<div class="preview-toolbar"><select id="preview-file" aria-label="选择预览文件">${files.map(f=>option(f.id,`${f.enrollment_id?'个人':f.group_id?'小组':'作品'} · ${f.name}`,reviewFile.id)).join('')}</select><a class="button small" href="/api/media/${reviewFile.id}?download=1">原件</a></div><div class="preview">${mediaView(reviewFile)}</div><div class="preview-info">${[reviewFile.kind,reviewFile.match,previewDetail].filter(Boolean).map(safe).join(' · ')}${mediaFlags.length?`<div class="section-gap">${mediaFlags.map(flag=>tag(flag,'warn')).join(' ')}</div>`:''}</div>`:`<div class="preview"><div class="big-empty">${icon('file')}<p>${student?'暂无关联作品，请检查文件匹配。':group?'此组暂无可预览文件。':'选择小组或学生后查看作品。'}</p></div></div>`}</section>`+
    `<section class="panel score-panel">${header(student?'个人评分':group?'小组参考评分':'评分',group?`${selectedCount} / ${group.members.length} 人已评分`:'')}<div class="panel-body">${student||group?scoreForm(ctx):empty('选择评阅对象后开始评分。')}</div></section></div>`;
}
function scoreDimensions(ctx){
  const rubric=ctx.data.task.rubric;
  return ctx.data.task.mode==='综合评分'?[]:rubric.dimensions.filter(d=>ctx.student||d.scope==='小组');
}
function scoringMaximum(rubric){return rubric.max ?? 100;}
function supportsStoredScore(score,task){
  return score?.rubric?.mode===task.mode && scoringMaximum(score.rubric)===scoringMaximum(task.rubric) &&
    (task.mode==='综合评分' || JSON.stringify(score.rubric.dimensions)===JSON.stringify(task.rubric.dimensions));
}
function createDraft(ctx, useReference=false){
  const {student,group,score,reference,data}=ctx;
  const dimensions=scoreDimensions(ctx);
  const activeScore=useReference?reference:score;
  const compatible=supportsStoredScore(activeScore,data.task);
  let groupIndex=0;
  const parts=dimensions.map((d,i)=>compatible?(useReference?(d.scope==='小组'?activeScore.parts[groupIndex++]??null:null):activeScore.parts[i]??null):null);
  const phrases=useReference?[]:(score?.appraisal||'').split('；').map(reviewPhrase);
  return {key:`${data.task.id}:${student?.id||0}:${group?.id||0}`,score:(!dimensions.length&&compatible)?activeScore.score:null,
          importedTotal:!useReference&&compatible&&activeScore.rubric.total_only&&dimensions.length?activeScore.score:null,
          parts,note:score?.teacher_note||'',seed:phrases,choices:[],overallChoices:[],signature:null,dirty:useReference};
}
function scoreForm(ctx){
  const {student,group,score,reference,data}=ctx, task=data.task, dimensions=scoreDimensions(ctx);
  const key=`${task.id}:${student?.id||0}:${group?.id||0}`;
  if(!state.draft || state.draft.key!==key) state.draft=createDraft(ctx);
  const d=state.draft;
  const incompatible=score&&!supportsStoredScore(score,task);
  const pendingDimensions=task.mode==='综合评分'&&task.rubric.dimensions.some(item=>!item.max);
  if(task.mode==='分项评分' && !dimensions.length) return empty('当前评分标准仅包含个人维度，请选择学生评分。');
  const inputs=dimensions.length?dimensions.map((dim,i)=>[dim.name,dim.max,d.parts[i],i]):[[student?'综合得分':'参考得分',scoringMaximum(task.rubric),d.score,-1]];
  return `<form id="score-form" data-form="score" class="field-stack" style="gap:7px">${incompatible?`<div class="callout warn small">规则有更新。保存新分之前可在评分历史中查看原记录。</div>`:''}${score?.rubric?.total_only?`<div class="callout small">学习通总分 ${natural(score.score)} / ${natural(scoringMaximum(score.rubric))}${dimensions.length?' · 分项待评分':''}</div>`:''}${supportsStoredScore(reference,task)?btn(`套用小组参考 ${natural(reference.score)} 分`,'apply-reference',{className:'small'}):''}`+
    (pendingDimensions?`<div class="callout small">各项满分待确认。${btn('核对分项满分','task-edit',{className:'small',data:`data-id="${task.id}"`})}</div>`:'')+
    inputs.map(([label,max,value,index])=>`<div class="range-line"><label><span class="score-line"><strong>${safe(label)}</strong><output id="score-value-${index}">${value===null?'—':natural(value)} / ${natural(max)}</output></span><input type="range" aria-label="${safe(label)}" min="0" max="${max}" step="0.01" value="${value??0}" data-score-index="${index}"></label><button type="button" class="plain" data-action="set-number" data-id="${index}" title="输入准确分数">输入分数</button></div>`).join('')+
    `<div class="score-line"><strong>${student?'个人成绩':'小组参考分'}</strong><output id="total-score" class="big">—</output></div><div class="grade-words" id="grade-words">拖动评分滑块后生成评语。</div>${textArea('note','教师补充评语',d.note,2,'补充亮点或需要改进之处')}<div class="form-error" role="alert"></div><div class="score-buttons"><button type="submit" class="button primary">${student?'保存个人成绩':'保存小组参考分'}</button><div class="actions">${student?'<button type="submit" name="advance" value="1" class="button small">保存并评阅下一位</button>':''}${score?btn('评分历史','history',{className:'small',data:`data-id="${score.id}"`}):''}</div></div>${score?`<p class="score-meta">已保存 ${natural(score.score)} 分 · ${safe(shortDate(score.saved_at))}</p>`:''}</form>`;
}
function gradeOptions(){
  if(!state.draft||!state.review) return null;
  const ctx=reviewContext(), levels=ctx.data.task.rubric.levels, dimensions=scoreDimensions(ctx), draft=state.draft;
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
    const phrases=[...draft.overallChoices,...draft.choices].filter(Boolean).map(reviewPhrase);
    output.textContent=[phrases.length?[...new Set(phrases)].join('；')+'。':'',draft.note.trim()].filter(Boolean).join('\n');
  }
}
function refreshScoreWords(first=false){
  const area=$('#grade-words'), total=$('#total-score');
  if(!area||!total||!state.draft) return;
  const result=gradeOptions(), draft=state.draft;
  if(!result){total.textContent='—';area.textContent='完成评分项后生成评语。';return;}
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
    const dimensions=scoreDimensions(reviewContext());
    area.innerHTML=`<strong>${safe(result.level)} · 总分档评语</strong>`+
      result.overall.map((phrase,i)=>`<label><input type="checkbox" data-overall-choice="${i}" ${draft.overallChoices.includes(phrase)?'checked':''}><span>${safe(phrase)}</span></label>`).join('')+
      result.sets.map((set,i)=>set.length?`<label class="dimension-word"><span>${safe(dimensions[i].name)}</span><select aria-label="${safe(dimensions[i].name)}的评语" data-choice="${i}">${set.map(phrase=>option(phrase,phrase,draft.choices[i])).join('')}</select></label>`:'').join('')+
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

function taskDialog(id=0){
  importDraft=null;
  const task=offering().tasks.find(t=>t.id===id);
  taskEditor=task ? structuredClone(task) : {id:0,title:'',kind:'平时作业',mode:'综合评分',requirements:'',rubric:{max:100,levels:[['优秀',90],['良好',80],['中等',70],['及格',60],['不合格',0]].map(([name,min])=>({min,name,words:[`本任务评定为${name}`]})),dimensions:[]}};
  taskEditor.rubric.max ??= 100;
  drawTaskEditor();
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
    <details class="source-text"><summary>查看提取的原文</summary><pre>${safe(importDraft.text)}</pre></details>` :
    `<div class="actions">${btn('从文档识别','task-document',{className:'small',glyph:'upload',data:`data-id="${t.id}"`})}${t.document_name?`<a href="/api/source-file/${t.document_id}?download=1" class="subtle">${safe(t.document_name)}</a>`:''}</div>`;
  showDialog(importDraft?'核对识别结果':t.id?'编辑评分标准':'新建考核任务',form('task',`
    ${importDetails}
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
function showAssignmentUpload(){
  assignmentDraft=null;
  let number=reviewTasks().length+1;
  while(reviewTasks().some(task=>task.title===`第${number}次平时作业`)) number++;
  const section=sectionBy(state.section);
  showDialog('导入学习通平时成绩',form('assignment-inspect',`
    <p class="subtle">${safe(offering().name)} · ${safe(section?.code||'')}</p>
    ${field('title','本次作业名称',`第${number}次平时作业`,'required maxlength="100"')}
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
  const name=`${reviewPages[state.page]}点评表`;
  if(state.page==='review-assignments'){
    if(state.assignmentSaving || assignmentChangeCount()) throw new Error('请先保存修改，再导出点评表。');
    return downloadArtifact(`/api/assignments/summary.xlsx?section=${section}`,name+'.xlsx');
  }
  if(state.draft?.dirty) throw new Error('请先保存当前评分，再导出点评表。');
  if(section) return downloadArtifact(`/api/review/appraisals?task=${state.task}&section=${section}`,name+'.xlsx');
  return showDialog(`导出${name}`,form('export-appraisals',select('section','教学班',reviewSectionOptions()),'下载 Excel'));
}
function scanDialog(){
  const paths=state.overview.sources.filter(s=>s.kind==='作品目录'&&s.offering_id===offering().id).map(s=>s.path).reverse();
  showDialog('扫描作品目录',form('scan',pathField('path','作品目录',true)+textArea('multiple','更多目录（每行一个路径）',paths.join('\n'),3)+
    '<p class="subtle">扫描会按学号、姓名及小组目录建立关联。手动关联会保留。</p>','扫描并匹配'));
}
const studentLabel = student => `${student.name} · ${student.number} · ${student.section_code}`;
const reviewStudentOptions = selected => option('','请选择学生',selected)+state.review.students.map(s=>option(s.id,studentLabel(s),selected)).join('');

function groupDialog(){
  const data=state.review;
  const studentOptions=reviewStudentOptions(null);
  const groupOptions=option('','未分组')+data.groups.map(g=>option(g.id,g.label,state.group)).join('');
  const details=data.groups.map(g=>`<tr><td>${safe(g.label)}</td><td>${g.members.length} 人 · ${g.members.filter(m=>m.expected).length} 人已确认</td><td>${g.issues.length?safe(g.issues.map(i=>`${i.identifier}（${i.reason}）`).join('、')):'—'}</td></tr>`).join('');
  showDialog('管理分组',`<div class="panel"><div class="table-wrap"><table><thead><tr><th>小组</th><th>成员</th><th>名单问题</th></tr></thead><tbody>${details}</tbody></table></div></div><div class="form-grid"><div class="field-stack"><h3 class="muted-title">新建小组</h3>${form('group',field('label','小组名称','','required'),'建立小组')}</div><div class="field-stack"><h3 class="muted-title">调整学生分组</h3>${form('member',select('student','学生',studentOptions)+select('group','调整至',groupOptions),'保存分组')}</div></div><hr class="divider"><div class="toolbar group-import-heading"><h3 class="muted-title">导入学生分组名单</h3>${btn('从图片识别','group-image-open',{glyph:'upload'})}</div>${form('group-import',pathField('path','分组表（可选）')+textArea('text','或粘贴分组文本','',4,'第一组：学号、学号\n第二组：姓名、姓名')+'<p class="subtle">表格应包含小组列和学号或姓名列。已分组的学生按新名单调整。</p>','导入名单')}`,true);
}
let groupImageDraft, imageRecognition;

function groupImageOpen(){
  showDialog('从图片识别分组名单',form('group-image-read',`
    <label class="label"><span>分组名单图片</span><input type="file" name="image" accept=".jpg,.jpeg,.png,image/jpeg,image/png" required></label>
    <p class="subtle">支持 JPG、JPEG、PNG。请选用清晰照片或截图，图片在本机识别。</p><output id="group-image-progress" aria-live="polite"></output>`, '识别图片'));
}
function viewGroupImageDraft(rows){
  const pending=rows.filter(row=>!row.skip&&row.status!=='可导入').length;
  const count=rows.filter(row=>row.status==='可导入').length;
  groupImageDraft.rows=rows;
  showDialog('核对图片分组名单',`<form data-form="group-image-review"><div class="image-roster-grid">
    <figure class="group-source"><figcaption><span>${safe(groupImageDraft.name)}</span>${btn('放大原图','group-image-zoom',{className:'small'})}</figcaption><div><img src="${safe(groupImageDraft.image)}" alt="分组名单原图"></div></figure>
    <div class="field-stack group-image-fields">
      <div class="toolbar">${tag(`${count} 条可导入`,'good')}${tag(`${pending} 条待核对`,pending?'warn':'')}${btn('添加组员','group-image-add',{className:'small',glyph:'plus'})}</div>
      <div class="table-wrap image-roster-table"><table><thead><tr><th>识别内容和组名</th><th>学生</th><th>核对结果</th></tr></thead>
      <tbody>${rows.map((row,i)=>`<tr data-image-row="${i}"><td><span class="row-title">${safe(row.identifier||'手动添加')}</span>
        <input name="group-${i}" aria-label="第 ${i+1} 条组名" value="${safe(row.label)}" maxlength="80" list="image-known-groups"></td>
        <td><select name="student-${i}" aria-label="第 ${i+1} 条学生">${reviewStudentOptions(row.student)}</select></td>
        <td><span class="row-sub">${safe(row.status)}</span>
        ${row.movable?`<label class="check-control"><input type="checkbox" name="move-${i}" ${row.allowMove?'checked':''}>确认从${safe(row.previousLabel)}调组</label>`:''}
        <label class="check-control"><input type="checkbox" name="skip-${i}" ${row.skip?'checked':''}>跳过</label></td></tr>`).join('')}</tbody></table></div>
      <datalist id="image-known-groups">${state.review.groups.map(group=>`<option value="${safe(group.label)}"></option>`).join('')}</datalist>
      ${rows.length?'':'<p class="subtle">未识别到组员。可手动添加，或核对识别文字后重新解析。</p>'}
      <details><summary>识别原文</summary>${textArea('ocr','修正原文后可重新解析',groupImageDraft.text,5)}
      ${btn('按原文重新解析','group-image-reparse',{className:'small'})}</details>
      <p id="image-draft-hint" class="subtle" aria-live="polite"></p></div></div>
    <div class="form-error" role="alert"></div><div class="form-actions">${btn('取消','close')}
    <button class="button" type="submit" name="check">重新核对</button>
    <button class="button primary" type="submit" name="confirm" data-image-ready="${count>0&&!pending}" ${count>0&&!pending?'':'disabled'}>确认导入</button></div></form>`,true);
}
function editedImageRows(values){
  return groupImageDraft.rows.map((row,i)=>{
    const label=String(values.get(`group-${i}`)||'').trim(), student=Number(values.get(`student-${i}`))||null;
    return {...row,label,student,skip:values.has(`skip-${i}`),
      allowMove:label===row.label&&student===row.student&&values.has(`move-${i}`)};
  });
}
function organizationChecks(){
  const data=state.review;
  const active=data.files.filter(f=>f.available);
  const rows=[];
  if(data.task.kind==='期末作品'&&data.task.requirements.includes('1920')){
    for(const group of data.groups){
      const files=active.filter(f=>f.group_id===group.id);
      const videos=files.filter(f=>f.kind==='视频'&&!f.enrollment_id);
      const notes=[];
      if(!videos.length) notes.push('缺少共享视频');
      if(videos.length>1) notes.push('多份视频，待确认');
      if(!files.some(f=>f.kind==='分工表')) notes.push('未识别到独立分工表');
      const recognized=group.members.filter(m=>files.some(f=>f.enrollment_id===m.enrollment_id&&f.kind==='PDF')).length;
      if(recognized<group.members.length) notes.push(`${group.members.length-recognized} 人缺少已匹配的组内 PDF`);
      if(group.issues.length) notes.push(`${group.issues.length} 条名单待核对`);
      rows.push([group.label,notes.join('；')||'材料类型齐全']);
    }
  }
  for(const file of data.files){
    const issue=fileFlags(file);
    if(isPending(file)) issue.unshift(file.match);
    if(issue.length) rows.push([file.name,issue.join('；')]);
  }
  for(const section of offering().sections){
    if(state.section && state.section!==section.id) continue;
    const members=data.students.filter(s=>s.section_id===section.id);
    const noFile=members.filter(s=>!active.some(f=>f.enrollment_id===s.id)).length;
    const ungrouped=members.filter(s=>!data.groups.some(g=>g.members.some(m=>m.enrollment_id===s.id))).length;
    if(section.expected!==null && members.length!==section.expected) rows.push([section.code,`名单 ${members.length} 人，课表 ${section.expected} 人`]);
    if(noFile) rows.push([section.code,`${noFile} 人暂无关联的个人文件${data.groups.length?`，其中全班 ${ungrouped} 人未分组`:''}。核对该班提交范围后确认。`]);
  }
  return rows;
}
function isPending(file){
  return file.match.includes('待确认') || ['待','学号未匹配','学号与姓名冲突','学生','多个','重名'].some(term=>file.match.startsWith(term));
}
function checksDialog(){
  const rows=organizationChecks();
  showDialog('核对提交',`<div class="callout small">材料提示用于核对。视频是否播放正常，请在预览区确认。</div><div class="table-wrap section-gap"><table><thead><tr><th>对象</th><th>核对结果</th></tr></thead><tbody>${rows.map(([name,info])=>`<tr><td>${safe(name)}</td><td>${safe(info)}</td></tr>`).join('')}</tbody></table></div>${rows.length?'':empty('暂无待核对项目。')}`,true);
}
function filesDialog(filter='pending'){
  const data=state.review;
  const rows=data.files.filter(f=>filter==='all'||(filter==='pending'&&isPending(f))||(filter==='issues'&&fileFlags(f).length));
  showDialog('匹配文件',`<div class="actions match-sources">${btn('选择作品文件','pick-work-files',{className:'primary',glyph:'folder'})}${btn('粘贴文件路径','work-paths')}${btn('扫描作品目录','scan')}</div>
  <div class="toolbar"><label class="label"><span>文件范围</span><select id="file-filter">${[['pending','待匹配'],['issues','技术或重复提示'],['all','全部文件']].map(([v,l])=>option(v,l,filter)).join('')}</select></label><span class="count">${rows.length} 个文件</span></div><div class="table-wrap section-gap"><table><thead><tr><th>文件</th><th>当前关联</th><th>操作</th></tr></thead><tbody>${rows.map(f=>`<tr><td><span class="row-title">${safe(f.name)}</span><span class="row-sub">${safe(f.kind)}${f.available?'':' · 原件不可用'}</span></td><td>${safe(data.students.find(s=>s.id===f.enrollment_id)?.name || data.groups.find(g=>g.id===f.group_id)?.label || '—')}<span class="row-sub">${safe(f.match)}</span></td><td>${btn('编辑关联','file-match',{className:'small',data:`data-id="${f.id}"`})}</td></tr>`).join('')}</tbody></table></div>${rows.length?'':empty('当前范围内没有文件。')}`,true);
}
let workSelection;
async function workSelectionPreview(paths,task,panel){
  const {rows}=await api('work-selection-preview',{task,paths});
  if(!dialog.open||!panel.isConnected||task!==state.task) return;
  workSelection={task,rows};
  showDialog('确认作品匹配',`<form data-form="work-selection-confirm"><div class="field-stack">
    <p class="subtle">可修改小组和学生。两个关联都留空的作品可先保存为待匹配。</p>
    <div class="table-wrap work-selection-table"><table><thead><tr><th>作品</th><th>小组</th><th>学生</th><th>匹配结果</th></tr></thead>
    <tbody>${rows.map((row,i)=>`<tr><td><span class="row-title" title="${safe(row.path)}">${safe(row.name)}</span><span class="row-sub">${safe(row.kind)}${row.baseline?' · 已登记':''}</span></td>
      <td><select name="group-${i}" aria-label="第 ${i+1} 个作品的小组">${option('','无')}${state.review.groups.map(g=>option(g.id,g.label,row.group)).join('')}</select></td>
      <td><select name="student-${i}" aria-label="第 ${i+1} 个作品的学生">${option('','无')}${state.review.students.map(s=>option(s.id,studentLabel(s),row.student)).join('')}</select></td>
      <td>${safe(row.status)}${row.baseline?.[4]?'<span class="row-sub">已有手动关联</span>':''}</td></tr>`).join('')}</tbody></table></div>
    <div class="form-error" role="alert"></div></div><div class="form-actions">${btn('取消','files')}
      <button type="submit" class="button primary">确认保存 ${rows.length} 个作品</button></div></form>`,true);
}
function fileDialog(id){
  const data=state.review;
  const f=data.files.find(item=>item.id===id);
  showDialog('编辑文件关联',form('file-match',`<p class="subtle">${safe(f.name)}</p><input type="hidden" name="file" value="${id}">${select('group','小组',option('','无',f.group_id)+data.groups.map(g=>option(g.id,g.label,f.group_id)).join(''))}${select('student','学生',option('','无',f.enrollment_id)+data.students.map(s=>option(s.id,`${s.name} · ${s.number} · ${s.section_code}`,f.enrollment_id)).join(''))}`,'保存关联'));
}
function applyScoreChanges(target){
  if(!state.draft) return;
  if(target.name==='note'&&target.closest('#score-form')){
    state.draft.note=target.value;state.draft.dirty=true;refreshAppraisal();
  }
  if(target.matches('[data-score-index]')){
    setValue(+target.dataset.scoreIndex,Number(target.value),Number(target.max));
  }
  if(target.matches('[data-overall-choice]')){
    const result=gradeOptions();
    const index=+target.dataset.overallChoice;
    state.draft.overallChoices=result.overall.filter((word,i)=>i===index?target.checked:state.draft.overallChoices.includes(word));
    state.draft.dirty=true;
    refreshAppraisal();
  }
  if(target.matches('[data-choice]')){
    state.draft.choices[+target.dataset.choice]=target.value;
    state.draft.dirty=true;
    refreshAppraisal();
  }
}
function setValue(index,value,max){
  if(!Number.isFinite(value)||value<0||value>max) throw new Error(`请输入 0 至 ${max} 之间的分数。`);
  if(index<0) state.draft.score=value;
  else state.draft.parts[index]=value;
  state.draft.dirty=true;
  const output=$(`#score-value-${index}`);
  if(output) output.textContent=`${natural(value)} / ${natural(max)}`;
  refreshScoreWords();
}
function leaveDraft(){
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
async function downloadGrades(kind){
  if(state.gradeSaving || state.gradeEdits.size) throw new Error('请先保存成绩修改，再导出登记表。');
  return downloadArtifact(`/api/grades/${state.gradeSection}/${kind}`,'成绩登记表.xlsx');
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
  if(coverBusy&&(action==='close'||action.startsWith('cover-copy'))) return message('正在处理材料，请稍候');
  if(materialBatchSaving&&(action.startsWith('material-')||action==='close')) return message('正在生成文件，请稍候');
  if(['navigate','home','courses','review-course','review-section','task-review','select-group','select-student','grade-section','grade-review','grade-assignment-review'].includes(action)&&!leaveDraft()) return;
  if(['plan','roster','attendance-rule','attendance-upload'].includes(action) && (state.gradeSaving || state.gradeEdits.size)) {
    throw new Error('请先保存成绩修改。');
  }
  switch(action){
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
        field('entry_url','平台入口地址',connection.entry_url,'type="url" required')+
        field('account_label','账号备注（可选）',connection.account_label,'maxlength="80"')+
        select('browser_mode','自动化浏览器',option('auto','自动（Chromium → Chrome → Edge）',connection.browser_mode||'auto')+(platformData.browsers||[]).map(b=>option(b.mode,b.name+(b.installed?' · 已检测到':' · 未检测到'),connection.browser_mode||'auto')).join(''))+
        '<p class="subtle">首次运行「安装依赖」会安装并检查 Chromium。自动模式只在浏览器启动失败时尝试本机 Chrome、Edge；平台网络错误不会触发切换。切换后重新连接，密码和验证码仍在独立窗口填写。</p>'+
        '<p class="subtle">密码和验证码在平台浏览器中填写。入口地址保存时去掉临时参数。</p>'));
    }

    case 'navigate': return navigate(page);
    case 'home': return navigate('home');
    case 'courses': return navigate('courses');
    case 'grade-section': {
      const section=sectionBy(number);
      state.term=section.offer.term;
      return navigate('grade-attendance',{course:section.offer.id,gradeSection:number});
    }
    case 'export-grades': return downloadGrades(button.dataset.kind);
    case 'export-quality': return downloadArtifact(`/api/grades/${state.gradeSection}/quality.pdf`,'课程考核质量分析表.pdf');
    case 'edit-quality': return editQuality();
    case 'reset-quality': {
      const paragraph=qualityEdit.editor.find(field=>field.key===id);
      const input=$(`#quality-${id}`,dialog);
      input.value=paragraph.automatic;
      input.dataset.restore='1';
      input.focus();
      return;
    }
    case 'export-appraisals': return exportAppraisals(state.section);
    case 'assignment-import':
      if(state.assignmentSaving||assignmentChangeCount()) throw new Error('请先保存修改，再导入成绩。');
      return showAssignmentUpload();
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
    case 'attendance-upload': return attendanceUpload();
    case 'attendance-rule': return attendanceRuleDialog();
    case 'grade-review': case 'grade-assignment-review': {
      state.task=number;
      state.section=state.gradeSection;
      return navigate(action==='grade-review'?'review-final':'review-assignments');
    }
    case 'academic-portal': return showDialog('设置教务系统网址',form('academic-portal',
      field('url','学校教务系统网址',state.overview.academicPortal,'type="url" placeholder="https://"')));
    case 'schedule': return scheduleDialog();
    case 'close': return dialog.close();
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
    case 'open-project': return api('open-project',{project:+project,number:id});
    case 'material': {
      const material=sectionBy(state.project).materials.find(m=>m.number===id);
      return showDialog('更改材料状态',form('material',`<input type="hidden" name="project" value="${project}"><input type="hidden" name="number" value="${id}"><p>${safe(material.number+' '+material.title)}${material.shared?'（课程共用，状态同步到本课程所有教学班）':''}</p>${select('status','当前状态',state.overview.statusOptions.map(s=>option(s,s,material.effective)).join(''))}${textArea('note','备注',material.note)}`));
    }
    case 'roster': {
      const section=sectionBy(number);
      return showDialog('导入学生名单',form('roster-import',`<input type="hidden" name="section" value="${number}"><p>${safe(section.code+' '+section.name)}</p>${rawInput('students',number)}<p class="subtle">支持正式名单或学习通签到明细。记录按学号合并，签到原始列随来源保留。</p>`,'导入名单'));
    }
    case 'roster-show': {
      const o=offering(), section=sectionBy(number);
      const response=await api(`roster?offering=${o.id}&section=${number}`);
      return showDialog(`${section.code} · 学生名单`,`<p class="subtle">名单 ${response.length} 人${section.expected===null?'':`，课表记录 ${section.expected} 人`}。</p><div class="table-wrap section-gap"><table><thead><tr><th>学号</th><th>姓名</th><th>行政班</th></tr></thead><tbody>${response.map(s=>`<tr><td>${safe(s.number)}</td><td>${safe(s.name)}</td><td>${safe(s.admin_class||'—')}</td></tr>`).join('')}</tbody></table></div>${response.length?'':empty('暂无学生。')}`,true);
    }
    case 'plan': return planDialog();
    case 'task-edit':
      if(isReviewPage(state.page)&&state.draft?.dirty) throw new Error('请先保存当前评分，再编辑评分标准。');
      return taskDialog(number||0);
    case 'task-document': return taskImportDialog(number||0,offering().tasks.find(t=>t.id===number)?.kind || '');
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
    case 'source': return showDialog('登记本地资料',form('source',pathField()+select('kind','用途',['归档模板','正式考核试卷','分组核对图','其他资料'].map(v=>option(v,v)).join(''))+select('offering','使用范围',option('','公共资料')+termOfferings().map(o=>option(o.id,o.name)).join(''))));
    case 'source-preview': {
      const source=state.overview.sources.find(s=>s.id===number);
      return showDialog(source.label,`<div class="preview">${mediaView({id:number,name:source.label},true)}</div>`,true);
    }
    case 'pick': {
      const result=await api('pick',{folder:button.dataset.folder==='1',kind:button.dataset.kind,section:Number(button.dataset.section)||null,
        term:button.closest('form')?.elements.namedItem('term')?.value||button.dataset.term||''});
      if(result.path) button.closest('.inline-field').querySelector('input').value=result.path;
      return;
    }
    case 'scan': return scanDialog();
    case 'groups': return groupDialog();
    case 'group-image-open': return groupImageOpen();
    case 'group-image-zoom': {
      const zoomed=button.closest('figure').classList.toggle('zoomed');
      button.textContent=zoomed?'缩小原图':'放大原图';
      button.title=button.textContent;
      return;
    }
    case 'group-image-add': {
      const form=button.closest('form');
      const rows=editedImageRows(new FormData(form));
      viewGroupImageDraft([...rows,{label:rows.at(-1)?.label||'',identifier:'',student:null,status:'请选择学生'}]);
      $(`[name="group-${rows.length}"]`,dialog).focus();
      return;
    }
    case 'group-image-reparse': {
      const current=groupImageDraft;
      const text=button.closest('form').elements.ocr.value;
      const {rows}=await api('group-image-preview',{task:current.task,text});
      if(!dialog.open||!button.isConnected) return;
      current.text=text;
      return viewGroupImageDraft(rows);
    }
    case 'checks': return checksDialog();
    case 'files': return filesDialog();
    case 'work-paths': return showDialog('粘贴作品文件路径',form('work-paths',
      textArea('paths','每行一个作品文件的完整路径','',6),'预览匹配'));
    case 'pick-work-files': {
      const task=state.task;
      const {paths}=await api('pick-work-files',{});
      if(paths.length&&dialog.open&&button.isConnected) return workSelectionPreview(paths,task,button);
      return;
    }
    case 'file-match': return fileDialog(number);
    case 'select-group': state.group=number;state.student=0;state.file=0;state.draft=null;return draw();
    case 'select-student': state.student=number;state.group=Number(group)||0;state.file=0;state.draft=null;return draw();
    case 'apply-reference': {
      const previous=state.draft, ctx=reviewContext();
      if(ctx.score&&!confirm('将小组参考分填入当前评分表？原成绩会保留在评分历史中。')) return;
      state.draft=createDraft(ctx,true);
      state.draft.note=previous.note;
      if(ctx.data.task.mode==='分项评分') state.draft.parts=state.draft.parts.map((part,i)=>part??previous.parts[i]??null);
      return draw();
    }
    case 'set-number': {
      const input=$(`[data-score-index="${number}"]`);
      if(!input) return;
      return showDialog('输入分数',form('score-number',`<input type="hidden" name="index" value="${number}">${field('value',`${input.getAttribute('aria-label')}（满分 ${input.max}）`,number<0?state.draft.score:state.draft.parts[number],`type="number" min="0" max="${input.max}" step="0.01" required`)}`,'应用分数'));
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
async function submitForm(target, submitter){
  const type=target.dataset.form;
  const values=new FormData(target);
  const value=name=>String(values.get(name)||'').trim();
  const optionalId=name=>Number(value(name))||null;
  let result,status;
  switch(type){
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

    case 'work-paths': return workSelectionPreview(value('paths').split(/\r?\n/).map(path=>path.trim()).filter(Boolean),state.task,target);
    case 'work-selection-confirm': {
      const {task,rows}=workSelection;
      result=await api(type,{task,rows:rows.map((row,i)=>{
        const group=optionalId(`group-${i}`),student=optionalId(`student-${i}`);
        return {path:row.path,baseline:row.baseline,group,student,edited:group!==row.group||student!==row.student};
      })});
      await loadReview();draw();
      if(dialog.open&&target.isConnected) filesDialog('all');
      return message(`已登记 ${result.files} 个作品`);
    }
    case 'group-image-read': {
      const file=values.get('image'),task=state.task;
      const format=/\.(jpe?g|png)$/i.exec(file?.name||'');
      if(!format||!file.size||file.size>16*1024*1024) throw new Error('请选择 16 MB 以内的 JPG、JPEG 或 PNG 图片。');
      const run=new AbortController();
      imageRecognition=run;
      const progress=$('#group-image-progress',target);
      progress.textContent='正在加载本地识别组件…';
      try{
        const {recognizeGroupImage}=await import('/group-image.js');
        const text=await recognizeGroupImage(file,percent=>{
          if(percent!==null) progress.textContent=`正在识别图片… ${percent}%`;
        },run.signal);
        if(!dialog.open||!target.isConnected||task!==state.task) return;
        const {rows}=await api('group-image-preview',{task,text});
        const image=`data:image/${format[1].toLowerCase()==='png'?'png':'jpeg'};base64,${await readUpload(file)}`;
        if(!dialog.open||!target.isConnected||task!==state.task) return;
        groupImageDraft={task,name:file.name,text,image};
        return viewGroupImageDraft(rows);
      }catch(error){
        if(!run.signal.aborted) throw error;
      }finally{
        if(imageRecognition===run) imageRecognition=null;
        progress.textContent='';
      }
      return;
    }
    case 'group-image-review': {
      const confirm=submitter?.name==='confirm';
      const {task}=groupImageDraft;
      if(confirm&&submitter.dataset.imageReady!=='true') throw new Error('请先重新核对名单。');
      const answer=await api(confirm?'group-image-confirm':'group-image-preview',{task,rows:editedImageRows(values)});
      if(!confirm){
        if(dialog.open&&target.isConnected) viewGroupImageDraft(answer.rows);
        return;
      }
      await loadReview();draw();
      if(dialog.open&&target.isConnected) groupDialog();
      return message(`已导入 ${answer.matched} 名组员${answer.skipped?'，已跳过 '+answer.skipped+' 条':''}`);
    }
    case 'export-appraisals': {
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
      break;
    }
    case 'source': await api(type,{path:value('path'),kind:value('kind'),offering:optionalId('offering')});status='已登记本地资料';break;
    case 'scan': result=await api(type,{task:state.task,paths:[value('path'),...value('multiple').split('\n').map(s=>s.trim())].filter(Boolean)});status=`已扫描 ${result.files||0} 个文件、${result.groups} 个小组`;await loadReview(state.task,!state.group&&!state.student);break;
    case 'group': await api(type,{task:state.task,label:value('label')});await loadReview();status='小组已创建';break;
    case 'group-import': result=await api(type,{task:state.task,path:value('path'),text:value('text')});await loadReview();status=`已匹配 ${result.matched||0} 条，待确认 ${(result.unmatched||0)+(result.ambiguous||0)} 条`;break;
    case 'member': await api(type,{task:state.task,group:optionalId('group'),student:optionalId('student')});if(state.student===optionalId('student'))state.group=optionalId('group')||0;await loadReview();status='学生分组已保存';break;
    case 'file-match': await api(type,{task:state.task,file:optionalId('file'),group:optionalId('group'),student:optionalId('student')});await loadReview();status='文件关联已保存';break;
    case 'score-number': {
      const index=Number(value('index')), input=$(`[data-score-index="${index}"]`);
      setValue(index,Number(value('value')),Number(input.max));
      input.value=Number(value('value'));
      dialog.close();return;
    }
    case 'score': {
      const {student,group}=reviewContext();
      const appraisal=gradeOptions();
      if(!appraisal) throw new Error('请先完成评分。');
      if(state.draft.overallChoices.length===0) throw new Error('请至少选择一条总分档评语。');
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
dialog.addEventListener('cancel',event=>{if(materialBatchSaving||coverBusy) event.preventDefault();});
dialog.addEventListener('close',()=>{
  if(dialog.open) return;
  imageRecognition?.abort();
  groupImageDraft=null;
  workSelection=null;
});
document.addEventListener('click',async event=>{
  const button=event.target.closest('[data-action]');
  if(!button) return;
  const busy=['material-batch','material-choose','material-open','material-edit','pick','pick-work-files','group-image-reparse','project-create','open-project','open-archive','restore','export-grades','export-appraisals','export-quality','raw-organize','raw-open'].includes(button.dataset.action);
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
  if(event.submitter && target.dataset.form==='task-document') event.submitter.textContent='正在识别…';
  if(event.submitter && target.dataset.form==='archive-location') event.submitter.textContent='正在更新…';
  try{await submitForm(target,event.submitter);}catch(error){if(errorArea) errorArea.textContent=error.message;else message(error.message,true);}
  finally{submitters.forEach(button=>button.disabled=button.dataset.imageReady==='false');if(event.submitter && label!==undefined) event.submitter.textContent=label;}
});
document.addEventListener('input',event=>{
  const target=event.target;
  if(target.matches('[data-assignment-score]')) return editAssignmentScore(target);
  if(target.matches('[data-assignment-comment]')) return editAssignmentComment(target);
  if(target.closest('[data-image-row]')){
    const confirm=$('[name="confirm"]',target.form);
    confirm.dataset.imageReady='false';
    confirm.disabled=true;
    $('#image-draft-hint').textContent='名单已修改，请重新核对。';
  }
  if(target.matches('[data-grade-field]')) return editGrade(target);
  applyScoreChanges(target);
});
document.addEventListener('change',async event=>{
  const target=event.target;
  const action=target.id, oldValue={term:state.term,'review-course':state.offering,'review-task':state.task,'review-section':state.section,
    'grade-course':state.offering,'grade-section':state.gradeSection}[action];
  if(oldValue!==undefined && !leaveDraft()){target.value=oldValue;return;}
  try{
    if(target.name==='source_section'&&target.closest('[data-form="cover-copy-preview"]')){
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
    }else if(action==='term'){
      state.term=target.value;state.offering=termOfferings()[0]?.id||0;await navigate(state.page);
    }else if(action==='grade-course'){
      state.offering=+target.value;await loadGrades();
    }else if(action==='grade-section'){
      state.gradeSection=+target.value;await loadGrades();
    }else if(action==='review-course'){
      state.offering=+target.value;await loadReview(0,true);draw();
    }else if(action==='review-task'){
      await loadReview(+target.value,true);draw();
    }else if(action==='review-section'){
      state.section=+target.value;state.group=0;state.student=0;state.draft=null;state.file=0;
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
      $('a',target.parentNode).href=`/api/media/${file.id}?download=1`;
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
  if(!leaveDraft()){
    history.replaceState(null,'',`#${state.page}`);
    return;
  }
  try{await navigate(page);}
  catch(error){message(error.message,true);}
});
window.addEventListener('beforeunload',event=>{if(coverBusy||materialBatchSaving||state.gradeSaving||(isReviewPage(state.page)&&state.draft?.dirty)||state.gradeEdits.size||assignmentChangeCount()){event.preventDefault();event.returnValue='';}});
try{
  await reload();
  if(Object.hasOwn(pageAliases,initialHash)) history.replaceState(null,'',`#${state.page}`);
  if(isReviewPage(state.page)) await loadReview(0,true);
  if(state.page==='platforms') await loadPlatforms();
  else if(isGradePage(state.page)) await loadGrades();
  else draw();
}catch(error){main.textContent=`无法连接本地工作台。${error.message}`;}
