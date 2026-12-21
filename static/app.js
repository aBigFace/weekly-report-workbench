const $ = s => document.querySelector(s);
const csrf = $('meta[name="csrf"]').content;
const layoutObserver = new ResizeObserver(() => {
  for (const [selector, property] of [['.topbar','--header-height'], ['.work-timeline','--timeline-height']]) {
    const height = $(selector)?.getBoundingClientRect().height;
    if (height) document.documentElement.style.setProperty(property, height + 'px');
  }
});
for (const selector of ['.topbar', '.work-timeline']) {
  const element = $(selector);
  if (element) layoutObserver.observe(element);
}
const weekdays = ['周一','周二','周三','周四','周五'];
let selectedProject = null;
let projectTargetRow = null;
let dates = [];
let submitting = false;
let hydrating = false;
let drafts = {};
let pendingDraft = null;
let saveTimer = null;
let writeQueue = Promise.resolve();
let revision = Date.now();
function enqueueDraft(operation) {
  writeQueue = writeQueue.then(async () => {
    await api('/api/drafts',operation);
    if (operation.action === 'save' && operation.week === $('#week').value && !pendingDraft)
      $('#draft-status').textContent = '本周草稿已保存到后端';
  }).catch(() => {
    $('#draft-status').textContent = '后端暂存失败，请检查服务并继续编辑以重试';
  });
}
function flushDraft() {
  clearTimeout(saveTimer);
  if (!pendingDraft) return;
  const operation = pendingDraft;
  pendingDraft = null;
  enqueueDraft(operation);
}
function saveDraft(week = $('#week').value) {
  if (hydrating || !week) return;
  const rows = Array.from(document.querySelectorAll('.row'), row => {
    const value = selector => row.querySelector(selector).value;
    return {date:value('.date'),content:value('.content'),hours:value('.hours'),
      source:row.dataset.source || '', skip_wecom:row.dataset.skipWecom === 'true', project:row._project || null};
  });
  revision = Math.max(Date.now(),revision + 1);
  const draft = {rows,project:selectedProject ? JSON.parse(JSON.stringify(selectedProject)) : null,updated:revision};
  drafts[week] = draft;
  pendingDraft = {action:'save',week,draft,updated:revision};
  $('#draft-status').textContent = '正在暂存…';
  clearTimeout(saveTimer);
  saveTimer = setTimeout(flushDraft,250);
}
window.addEventListener('pagehide', () => {
  if (!pendingDraft) return;
  clearTimeout(saveTimer);
  fetch('/api/drafts',{method:'POST',keepalive:true,headers:{
    'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(pendingDraft)}).catch(() => {});
  pendingDraft = null;
});
function restoreWeek() {
  hydrating = true;
  let added = false;
  try {
    dates = weekDates($('#week').value);
    if (!dates.length) return;
    $('#range').textContent = dates[0] + ' 至 ' + dates[4] + ' · 默认生成五个工作日，可删除或添加明细';
    $('#rows').replaceChildren();
    renderTimeline();
    const draft = drafts[$('#week').value];
    if (draft && Array.isArray(draft.rows)) {
      selectedProject = draft.project || null;
      showSelected();
      draft.rows.forEach(saved => {
        const row = addRow(saved.date || dates[0]);
        row._project = saved.project || null;
        fillProject(row);
        row.querySelector('.date').value = saved.date || '';
        row.querySelector('.content').value = saved.content || '';
        row.querySelector('.hours').value = saved.hours ?? '8';
        setRowSource(row, saved.source);
        if (saved.skip_wecom) row.dataset.skipWecom = 'true';
        titleRow(row);
      });
      const present = new Set([...document.querySelectorAll('#rows .date')].map(input => input.value));
      for (const date of dates) {
        if (!present.has(date)) { addRow(date); added = true; }
      }
      sortWorkRows();
      renderTimeline();
      $('#draft-status').textContent = added ? '已恢复草稿并补齐工作日' : '已恢复本周草稿';
    } else {
      dates.forEach(addRow);
      added = true;
      $('#draft-status').textContent = '自动暂存于后端 JSON';
    }
    dirty();
  } finally {
    hydrating = false;
    if (added) saveDraft();
  }
}
const businessFields = ['项目经理','项目经理GUID','WBSCode','一级节点','二级节点','三级节点',
  '四级节点','五级节点','六级节点','七级节点','八级节点','九级节点','成本工时','工时单价','工时成本'];
function renderBusinessFields() {
  const box = $('#business-fields');
  box.replaceChildren();
  if (selectedProject) {
    selectedProject.fields ||= {};
    // The captured submission used zero for these fields. Keep them editable.
    for (const [key, value] of Object.entries({'工时单价':'0.00', '工时成本':'0'})) {
      if (selectedProject.fields[key] == null || selectedProject.fields[key] === '') {
        selectedProject.fields[key] = value;
      }
    }
  }
  businessFields.forEach(key => {
    const label = document.createElement('label'); label.textContent = key;
    const input = document.createElement('input'); input.value =
      key === '项目经理' ? selectedProject?.manager || '' :
      key === '项目经理GUID' ? selectedProject?.manager_guid || '' :
      selectedProject?.fields?.[key] ?? '';
    input.readOnly = true;
    input.setAttribute('aria-label', key + '，只读');
    label.append(input); box.append(label);
  });
}
const isoDate = d => d.toISOString().slice(0,10);
function currentWeek() {
  const now = new Date();
  const d = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()));
  d.setUTCDate(d.getUTCDate() + 4 - (d.getUTCDay() || 7));
  const year = d.getUTCFullYear();
  const week = Math.ceil(((d - Date.UTC(year,0,1)) / 86400000 + 1) / 7);
  return year + '-W' + String(week).padStart(2,'0');
}
function weekDates(value) {
  const m = /^(\d{4})-W(\d{2})$/.exec(value);
  if (!m) return [];
  const d = new Date(Date.UTC(+m[1],0,4));
  d.setUTCDate(d.getUTCDate() - (d.getUTCDay() || 7) + 1 + (+m[2]-1)*7);
  return Array.from({length:5},(_,i) => {
    const day = new Date(d); day.setUTCDate(day.getUTCDate()+i); return isoDate(day);
  });
}
let rowSequence = 0;
function contentLength(text) {
  return Array.from(text.replace(/\s/g, '')).length;
}
function sortWorkRows() {
  const container = $('#rows');
  const rows = [...container.querySelectorAll('.row')];
  rows.sort((a,b) => (a.querySelector('.date').value || '9999').localeCompare(b.querySelector('.date').value || '9999'));
  for (const row of rows) container.append(row);
}
function nextWorkDate() {
  const values = [...document.querySelectorAll('#rows .date')].map(x => x.value).filter(Boolean).sort();
  if (!values.length) return dates[0] || isoDate(new Date());
  const day = new Date(values[values.length - 1] + 'T00:00:00Z');
  day.setUTCDate(day.getUTCDate() + 1);
  return isoDate(day);
}
function renderTimeline() {
  const container = $('#timeline-days');
  const groups = new Map();
  for (const row of document.querySelectorAll('#rows .row')) {
    const date = row.querySelector('.date').value;
    if (!date) continue;
    if (!groups.has(date)) groups.set(date, []);
    groups.get(date).push(row);
  }
  container.replaceChildren();
  $('#timeline-count').textContent = groups.size + ' 天';
  for (const [date, rows] of [...groups].sort(([a],[b]) => a.localeCompare(b))) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'timeline-day';
    const day = new Date(date + 'T12:00:00');
    const week = document.createElement('span');
    week.className = 'timeline-week';
    week.textContent = ['周日','周一','周二','周三','周四','周五','周六'][day.getDay()];
    const label = document.createElement('strong');
    label.textContent = (day.getMonth() + 1) + '/' + day.getDate();
    const lengths = rows.map(row => contentLength(row.querySelector('.content').value));
    const total = lengths.reduce((a,b) => a+b, 0);
    const filled = lengths.filter(n => n > 0).length;
    const state = filled === 0 ? 'empty' : filled === rows.length ? 'filled' : 'partial';
    button.dataset.state = state;
    const status = document.createElement('small');
    status.className = 'timeline-state';
    status.textContent = state === 'empty' ? '未填写' : state === 'filled' ? '已填写' : '部分填写';
    const count = document.createElement('small');
    count.className = 'timeline-length';
    count.textContent = total + ' 字';
    button.append(week, label, status, count);
    button.setAttribute('aria-label', date + '，' + status.textContent + '，' + count.textContent + '，跳转到日报');
    button.onclick = () => {
      setRowExpanded(rows[0], true);
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      rows[0].scrollIntoView({behavior:reduce ? 'auto' : 'smooth', block:'start'});
      rows[0].querySelector('.row-toggle').focus({preventScroll:true});
      container.querySelectorAll('.timeline-day').forEach(b => b.removeAttribute('aria-current'));
      button.setAttribute('aria-current','date');
    };
    container.append(button);
  }
}
function setRowExpanded(row, expanded) {
  row.classList.toggle('collapsed', !expanded);
  const button = row.querySelector('.row-toggle');
  button.textContent = expanded ? '收起' : '展开';
  button.setAttribute('aria-expanded', String(expanded));
}
function setRowSource(row, source) {
  const imported = source === 'wecom';
  if (imported) row.dataset.source = 'wecom';
  else delete row.dataset.source;
  row.querySelector('.source-badge').hidden = !imported;
}
function titleRow(row) {
  const i = dates.indexOf(row.querySelector('.date').value);
  row.querySelector('.day').textContent = i >= 0 ? weekdays[i] : '明细';
  resizeContent(row.querySelector('.content'));
  renderTimeline();
}
function resizeContent(input) {
  input.style.height = 'auto';
  input.style.height = Math.min(input.scrollHeight + 2, 420) + 'px';
}
function addRow(day) {
  const row = $('#row-template').content.firstElementChild.cloneNode(true);
  row.querySelector('.date').value = day || dates[0] || '';
  row.querySelector('.date').addEventListener('change', () => {sortWorkRows(); titleRow(row); dirty();});
  const content = row.querySelector('.content');
  content.id = 'work-content-' + (++rowSequence);
  const toggle = row.querySelector('.row-toggle');
  toggle.setAttribute('aria-controls', content.id);
  toggle.onclick = () => {
    setRowExpanded(row, row.classList.contains('collapsed'));
    if (!row.classList.contains('collapsed')) resizeContent(content);
  };
  const clear = row.querySelector('.row-clear');
  let undo = null, undoTimer = null;
  function resetClear() {
    clearTimeout(undoTimer);
    undo = null;
    clear.textContent = '清空内容';
    clear.classList.remove('can-undo');
  }
  clear.onclick = () => {
    if (undo) {
      content.value = undo.content;
      setRowSource(row, undo.source);
      if (undo.skip) row.dataset.skipWecom = 'true';
      else delete row.dataset.skipWecom;
      resetClear();
    } else {
      if (!content.value) return;
      undo = {content:content.value, source:row.dataset.source || '', skip_wecom:row.dataset.skipWecom === 'true', project:row._project || null};
      content.value = '';
      setRowSource(row, '');
      clear.textContent = '撤销清空';
      clear.classList.add('can-undo');
      undoTimer = setTimeout(resetClear, 10000);
    }
    resizeContent(content);
    renderTimeline();
    dirty();
  };
  content.addEventListener('input', e => {
    if (undo) resetClear();
    resizeContent(e.target);
    if (!e.target.value.trim()) setRowSource(row, '');
    renderTimeline();
  });
  row.querySelector('.remove').onclick = () => {row.remove(); renderTimeline(); dirty();};
  fillProject(row);
  $('#rows').append(row); sortWorkRows(); titleRow(row); dirty();
  return row;
}
function dirty() {
  $('#payload-preview').hidden = true;
  saveDraft();
}
function updateWecomWeekLabel() {
  const match = /^(\d{4})-W(\d{2})$/.exec($('#week').value);
  if (!match) return;
  $('#wecom-import').textContent = '读取并填充第 ' + Number(match[2]) + ' 周';
  $('#wecom-import').title = match[1] + ' 年第 ' + Number(match[2]) + ' 周';
}
function changeWeek() {
  restoreWeek();
  updateWecomWeekLabel();

}
async function api(path, data) {
  const r = await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(data)});
  let result;
  try { result = await r.json(); }
  catch (_) { throw new Error('工作台服务版本可能过旧，请重启本地服务并刷新页面'); }
  if (!r.ok) throw new Error(result.error || '请求失败');
  return result;
}
function message(text, error=false) {
  const loginDialog = $('#login-dialog');
  if (loginDialog?.open) {
    $('#login-message').textContent = text;
    $('#login-message').classList.toggle('error', error);
    return;
  }
  $('#message').textContent = text;
  $('#message').style.color = error ? '#a13d32' : '#176b67';
}
$('#manage-login').onclick = () => {
  $('#account-menu').open = false;
  $('#login-message').textContent = '';
  $('#login-dialog').showModal();
};
document.addEventListener('click', e => {
  if (!$('#account-menu').contains(e.target)) $('#account-menu').open = false;
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') $('#account-menu').open = false;
});
function setAccountState(loggedIn) {
  $('#status').textContent = loggedIn ? '已登录' : '未登录';
  $('#logout').hidden = !loggedIn;
  if (!loggedIn) {
    $('#profile-card').hidden = true;
    $('#account-label').textContent = '账号';
  }
}
$('#logout').onclick = async () => {
  if (!confirm('退出本机登录？已保存的周报草稿将保留。')) return;
  try {
    flushDraft();
    await writeQueue;
    await api('/api/config/clear',{});
    location.reload();
  } catch(e) { message(e.message,true); }
};
$('#close-login').onclick = () => $('#login-dialog').close();
$('#toggle-password').onclick = () => {
  const input = $('#login-password');
  const visible = input.type === 'password';
  input.type = visible ? 'text' : 'password';
  $('#toggle-password').textContent = visible ? '隐藏' : '显示';
  $('#toggle-password').setAttribute('aria-pressed', String(visible));
  $('#toggle-password').setAttribute('aria-label', visible ? '隐藏密码' : '显示密码');
};
$('#login-dialog').addEventListener('close', () => {
  $('#login-password').value = '';
  $('#login-password').type = 'password';
  $('#toggle-password').textContent = '显示';
  $('#toggle-password').setAttribute('aria-pressed', 'false');
  $('#toggle-password').setAttribute('aria-label', '显示密码');
});
function collect() {
  const entries = Array.from(document.querySelectorAll('.row'), row => {
    const get = s => row.querySelector(s).value.trim();
    const project = row._project || selectedProject;
    return {date:get('.date'),project:get('.project'),code:get('.code'),content:get('.content'),
      node:get('.node'), responsible:get('.responsible'), responsible_guid:project?.responsible_guid || '',
      hours:get('.hours'), fields:{...(project?.fields || {}), '节点名称':get('.node')},
      manager:project?.manager || '', manager_guid:project?.manager_guid || ''};
  });
  if (!entries.length || entries.some(e => !dates.includes(e.date) || !e.project || !e.code || !e.node || !e.responsible || !e.content))
    throw new Error('请填写工作内容，并重新选择包含项目、编码、节点和负责人的记录');
  return {week:$('#week').value,entries};
}
async function loadProfile() {
  try {
    const response = await fetch('/api/profile');
    const p = await response.json();
    if (!response.ok) throw new Error(p.error || '资料读取失败');
    $('#profile-name').textContent = p.name;
    $('#account-label').textContent = p.name || '账号';
    $('#profile-status').textContent = p.status || '';
    $('#profile-gender').textContent = p.gender ? '性别：' + p.gender : '';
    $('#profile-position').textContent = p.position ? '岗位：' + p.position : '';
    const avatar = $('#profile-avatar');
    avatar.hidden = !p.has_avatar;
    if (p.has_avatar) {
      avatar.onerror = () => { avatar.hidden = true; };
      avatar.src = '/api/profile/avatar?t=' + Date.now();
    }
    $('#profile-card').hidden = false;
  } catch(e) {
    $('#profile-card').hidden = true;
    message(e.message,true);
  }
}
$('#refresh-profile').onclick = loadProfile;
$('#account-login').onclick = async () => {
  const button = $('#account-login');
  const username = $('#login-username').value.trim();
  const password = $('#login-password').value;
  if (!username || !password) { message('请输入内管系统账号和密码',true); return; }
  button.disabled = true;
  try {
    await api('/api/account-login',{username,password});
    if (document.body.classList.contains('auth-locked')) { location.reload(); return; }
    setAccountState(true);
    $('#login-dialog').close();
    dirty(); message('内管系统登录成功，会话已保存。');
    await loadProfile();
    checkReportSessions(currentReport());
  } catch(e) { message(e.message,true); }
  finally { $('#login-password').value = ''; button.disabled = false; }
};
$('#preview-report').onclick = () => {
  const dialog = $('#report-preview');
  const rows = [...document.querySelectorAll('#rows .row')].map(row => ({
    date: row.querySelector('.date').value,
    hours: Number(row.querySelector('.hours').value) || 0,
    content: row.querySelector('.content').value.trim(),
    project: row._project || selectedProject,
    source: row.dataset.source
  })).sort((a,b) => a.date.localeCompare(b.date));
  const datesUsed = new Set(rows.map(r => r.date).filter(Boolean));
  const hours = rows.reduce((sum,r) => sum + r.hours,0);
  $('#preview-range').textContent = dates.length ? dates[0] + ' 至 ' + dates[4] : '';
  const stats = $('#preview-stats');
  stats.replaceChildren();
  for (const [label,value] of [['工作日',datesUsed.size + ' 天'],['明细',rows.length + ' 条'],['总工时',Number(hours.toFixed(2)) + ' 小时']]) {
    const item = document.createElement('div');
    const caption = document.createElement('span'); caption.textContent = label;
    const number = document.createElement('strong'); number.textContent = value;
    item.append(caption,number); stats.append(item);
  }
  const body = $('#preview-days'); body.replaceChildren();
  const groups = new Map();
  for (const row of rows) {
    if (!groups.has(row.date)) groups.set(row.date,[]);
    groups.get(row.date).push(row);
  }
  if (!rows.length) body.textContent = '暂无工作明细';
  for (const [date,entries] of groups) {
    const section = document.createElement('section'); section.className = 'preview-day';
    const heading = document.createElement('h3');
    const day = date ? new Date(date + 'T12:00:00') : null;
    heading.textContent = date ? date + ' · ' + ['周日','周一','周二','周三','周四','周五','周六'][day.getDay()] : '未选择日期';
    section.append(heading);
    for (const entry of entries) {
      const article = document.createElement('article'); article.className = 'preview-entry';
      const meta = document.createElement('div'); meta.className = 'preview-meta';
      const project = document.createElement('strong'); project.textContent = entry.project?.name || '未选择项目';
      const time = document.createElement('span'); time.textContent = entry.hours + ' 小时';
      meta.append(project,time);
      if (entry.source === 'wecom') {
        const source = document.createElement('small'); source.textContent = '企业微信'; meta.append(source);
      }
      const content = document.createElement('p'); content.textContent = entry.content || '尚未填写工作内容';
      if (!entry.content) content.className = 'preview-empty';
      article.append(meta,content); section.append(article);
    }
    body.append(section);
  }
  dialog.showModal();
};
$('#close-preview').onclick = $('#edit-preview').onclick = () => $('#report-preview').close();
$('#submit').onclick = async () => {
  if (submitting) return;
  submitting = true;
  const button = $('#submit');
  button.disabled = true;
  let sent = false;
  try {
    flushDraft();
    message('正在检查周报字段…');
    const data = collect();
    const snapshot = JSON.stringify(data);
    const preview = await api('/api/report',data);
    if (JSON.stringify(collect()) !== snapshot) throw new Error('明细已变化，请重新提交');
    $('#payload-fields').textContent = JSON.stringify({下一步骤:preview.step,流程主表:preview.form['流程主表'],
      明细:preview.children},null,2);
    $('#payload-preview').hidden = false;
    message('检查通过，正在提交…');
    sent = true;
    const result = await api('/api/report',{token:preview.token,submit:true});
    if (result.confirmed) message('平台返回成功标记，请在平台核对周报记录。');
    else message('平台未明确确认成功，请到平台核查，勿重复提交。',true);
  } catch(e) {
    message(sent ? '提交结果未确认，请先到平台核查，勿重复提交。' + e.message : e.message,true);
  } finally {
    submitting = false;
    button.disabled = false;
  }
};
$('#week').onchange = () => {
  if (!$('#week').value) return;
  saveDraft(window.lastWeek);
  flushDraft();
  changeWeek(); window.lastWeek = $('#week').value;
  enqueueDraft({action:'select',week:window.lastWeek});
  importWecom(false);
};
$('#add').onclick = () => addRow(nextWorkDate());
$('#rows').addEventListener('input',dirty);
$('#clear-draft').onclick = () => {
  if (!confirm('清空本周填写的内容和暂存？')) return;
  flushDraft();
  const week = $('#week').value;
  delete drafts[week];
  enqueueDraft({action:'delete',week});
  restoreWeek();
};

function fillProject(row) {
  const project = row._project || selectedProject;
  row.querySelector('.project').value = project?.name || '';
  row.querySelector('.code').value = project?.code || '';
  row.querySelector('.node').value = project?.node || project?.fields?.['节点名称'] || '';
  row.querySelector('.responsible').value = project?.responsible || '';
  row.querySelector('.row-project-label').textContent = project
    ? (row._project ? '独立项目 · ' : '默认项目 · ') + project.name : '尚未选择项目';
  row.querySelector('.row-project-label').title = project?.name || '';
  row.querySelector('.row-default-project').hidden = !row._project;
}
function showSelected() {
  $('#selected-project').textContent = selectedProject
    ? [selectedProject.name,selectedProject.code,selectedProject.node || selectedProject.fields?.['节点名称'],
       selectedProject.responsible ? '负责人 ' + selectedProject.responsible : '请重新选择负责人'].filter(Boolean).join(' · ')
    : '尚未选择';
  document.querySelectorAll('.row').forEach(fillProject);
  renderBusinessFields();
}
let projectPage = 0;
async function loadProjects(page) {
  const result = $('#project-results');
  result.textContent = '正在加载项目…';
  $('#prev-project').disabled = true;
  $('#next-project').disabled = true;
  try {
    const data = await api('/api/projects',{page,keyword:$('#project-search').value.trim()});
    projectPage = page;
    result.replaceChildren();
    if (!data.projects.length) result.textContent = '没有查询到项目';
    data.projects.forEach(project => {
      const button = document.createElement('button');
      button.className = 'project-option';
      const values = [project.name, project.code, project.node, project.responsible];
      values.forEach(value => {
        const cell = document.createElement('span');
        cell.textContent = value || '—';
        cell.title = value || '';
        button.append(cell);
      });
      button.onclick = () => {
        if (!project.name || !project.code || !project.node || !project.responsible) {
          result.textContent = '该记录缺少项目名称、编码、节点或负责人，无法选用。'; return;
        }
        if (projectTargetRow) {
          projectTargetRow._project = project;
          fillProject(projectTargetRow);
        } else {
          selectedProject = project;
          showSelected();
        }
        projectTargetRow = null;
        dirty(); $('#project-dialog').close();
      };
      result.append(button);
    });
    $('#project-page').textContent = '第 ' + (page+1) + ' 页';
    $('#prev-project').disabled = page === 0;
    $('#next-project').disabled = !data.more;
  } catch(e) { result.textContent = e.message; }
}
$('#choose-project').onclick = () => { projectTargetRow = null; $('#project-dialog').showModal(); loadProjects(0); };
$('#rows').addEventListener('click', event => {
  const row = event.target.closest('.row');
  if (!row) return;
  if (event.target.closest('.row-choose-project')) {
    projectTargetRow = row;
    $('#project-dialog').showModal();
    loadProjects(0);
  } else if (event.target.closest('.row-default-project')) {
    row._project = null;
    fillProject(row);
    dirty();
  }
});
$('#project-dialog').addEventListener('close', () => { projectTargetRow = null; });
$('#close-project').onclick = () => $('#project-dialog').close();
$('#search-project').onclick = () => loadProjects(0);
$('#project-search').onkeydown = e => { if(e.key === 'Enter') loadProjects(0); };
$('#prev-project').onclick = () => loadProjects(Math.max(0,projectPage-1));
$('#next-project').onclick = () => loadProjects(projectPage+1);
showSelected();

let wecomConfigured = false;
let wecomRequest = 0;
let qrTimer = null;
let qrVersion = -1;
let qrGeneration = 0;
async function pollWecomQr(generation) {
  if (generation !== qrGeneration || !$('#wecom-login-dialog').open) return;
  const status = $('#wecom-login-message');
  try {
    const data = await (await fetch('/api/wecom/qr/status')).json();
    if (generation !== qrGeneration) return;
    status.textContent = data.message;
    if (data.phase === 'scan' && data.version !== qrVersion) {
      qrVersion = data.version;
      const img = $('#wecom-qr-image');
      img.onload = () => { img.hidden = false; $('#wecom-qr-placeholder').hidden = true; };
      img.src = '/api/wecom/qr/image?v=' + qrVersion;
    }
    if (data.phase === 'done') {
      $('#wecom-login-dialog').close();
      await checkWecom();
      if (wecomConfigured) importWecom(false);
      window.dispatchEvent(new Event('wecom-authenticated'));
      return;
    }
    if (['error','expired','stopped'].includes(data.phase)) {
      $('#wecom-qr-retry').hidden = false;
      return;
    }
  } catch(e) { status.textContent = '无法连接登录服务，请重试'; $('#wecom-qr-retry').hidden = false; return; }
  qrTimer = setTimeout(() => pollWecomQr(generation), 1500);
}
async function openWecomQr() {
  const dialog = $('#wecom-login-dialog');
  if (!dialog.open) dialog.showModal();
  const generation = ++qrGeneration;
  clearTimeout(qrTimer);
  qrVersion = -1;
  $('#wecom-qr-image').hidden = true;
  $('#wecom-qr-image').removeAttribute('src');
  $('#wecom-qr-placeholder').hidden = false;
  $('#wecom-qr-retry').hidden = true;
  $('#wecom-login-message').textContent = '正在启动扫码登录…';
  try {
    await api('/api/wecom/qr/start',{});
    pollWecomQr(generation);
  } catch(e) {
    $('#wecom-login-message').textContent = e.message;
    $('#wecom-qr-retry').hidden = false;
  }
}
$('#wecom-open').onclick = () => {
  $('#wecom-account').open = false;
  openWecomQr();
};
$('#wecom-logout').onclick = async () => {
  if (!confirm('确定退出企业微信登录？')) return;
  const button = $('#wecom-logout');
  button.disabled = true;
  try {
    await api('/api/wecom/logout', {});
    wecomConfigured = false;
    $('#wecom-profile').hidden = true;
    setWecomHeader(false);
    $('#wecom-account').open = false;
    $('#wecom-status').textContent = '已退出企业微信';
    window.dispatchEvent(new Event('wecom-logged-out'));
  } catch (e) { message(e.message, true); }
  finally { button.disabled = false; }
};
$('#wecom-account > summary').addEventListener('click', event => {
  if (!$('#wecom-account').classList.contains('connected')) {
    event.preventDefault();
    openWecomQr();
  }
});
$('#wecom-qr-retry').onclick = async () => {
  await api('/api/wecom/qr/stop',{}).catch(() => {});
  setTimeout(openWecomQr, 800);
};
$('#wecom-login-close').onclick = () => $('#wecom-login-dialog').close();
$('#wecom-login-dialog').addEventListener('close', () => {
  ++qrGeneration;
  clearTimeout(qrTimer);
  api('/api/wecom/qr/stop',{}).catch(() => {});
  $('#wecom-qr-image').removeAttribute('src');
});
async function ensureWecomLogin() {
  try {
    const response = await fetch('/api/wecom/qr/check');
    const data = await response.json();
    if (!data.authenticated && !document.body.classList.contains('auth-locked')) openWecomQr();
  } catch { /* The status area reports service connectivity. */ }
}
let sessionCheckGeneration = 0;
async function checkReportSessions(report) {
  const generation = ++sessionCheckGeneration;
  const panel = $('#' + report + '-session-status');
  if (!panel) return;
  panel.hidden = false;
  panel.textContent = '正在验证登录状态…';
  try {
    const response = await fetch('/api/session-check?report=' + report);
    const states = await response.json();
    if (generation !== sessionCheckGeneration) return;
    if (report === 'weekly') {
      setAccountState(states.platform === 'valid');
      if (states.platform === 'valid' && $('#profile-card').hidden) loadProfile();
    }
    if (!response.ok) throw new Error();
    panel.replaceChildren();
    const labels = {wecom:'企业微信', platform:'内管系统'};
    for (const [service, state] of Object.entries(states)) {
      if (state === 'valid') continue;
      const item = document.createElement('div');
      const text = document.createElement('span');
      text.textContent = labels[service] + (state === 'unavailable' ? '连接失败，请稍后重试' :
        state === 'missing' ? '尚未登录' : '登录可能已失效');
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'secondary';
      button.textContent = state === 'unavailable' ? '重新验证' : '重新登录';
      button.onclick = () => {
        if (state === 'unavailable') checkReportSessions(report);
        else if (service === 'wecom') openWecomQr();
        else $('#login-dialog').showModal();
      };
      item.append(text, button);
      panel.append(item);
    }
    panel.hidden = !panel.children.length;
  } catch (_) {
    if (generation === sessionCheckGeneration) panel.textContent = '登录验证服务连接失败，请刷新重试。';
  }
}
function currentReport() { return $('#daily-view').hidden ? 'weekly' : 'daily'; }
window.addEventListener('report-view-changed', e => checkReportSessions(e.detail));
window.addEventListener('wecom-authenticated', () => checkReportSessions(currentReport()));
function setWecomHeader(connected, name = '') {
  $('#wecom-header-name').textContent = name || '企业微信';
  $('#wecom-header-status').textContent = connected ? '已连接' : '未登录';
  $('#wecom-account').classList.toggle('connected', connected);
  $('#wecom-logout').hidden = !connected;
  $('#wecom-open').textContent = connected ? '重新扫码登录' : '扫码登录';
  const avatar = $('#wecom-header-avatar');
  avatar.hidden = true;
  avatar.nextElementSibling.hidden = false;
  if (connected) {
    avatar.onload = () => { avatar.hidden = false; avatar.nextElementSibling.hidden = true; };
    avatar.onerror = () => { avatar.hidden = true; avatar.nextElementSibling.hidden = false; };
    avatar.src = '/api/wecom/profile/avatar';
  } else avatar.removeAttribute('src');
}
async function loadWecomProfile() {
  const card = $('#wecom-profile');
  try {
    const response = await fetch('/api/wecom/profile');
    if (!response.ok) { card.hidden = true; setWecomHeader(false); return; }
    const profile = await response.json();
    $('#wecom-profile-name').textContent = profile.name;
    $('#wecom-profile-company').textContent = profile.company || '';
    $('#wecom-profile-initial').textContent = profile.name.slice(0, 1);
    const image = $('#wecom-profile-image');
    image.hidden = true;
    $('#wecom-profile-initial').hidden = false;
    image.onload = () => { image.hidden = false; $('#wecom-profile-initial').hidden = true; };
    image.onerror = () => { image.hidden = true; $('#wecom-profile-initial').hidden = false; };
    if (profile.has_avatar) image.src = '/api/wecom/profile/avatar?t=' + Date.now();
    card.hidden = false;
    setWecomHeader(true, profile.name);
  } catch { card.hidden = true; setWecomHeader(false); }
}
async function checkWecom() {
  try {
    const response = await fetch('/api/wecom/status');
    const data = await response.json();
    wecomConfigured = Boolean(data.configured);
    if (wecomConfigured) loadWecomProfile();
    else { $('#wecom-profile').hidden = true; setWecomHeader(false); }
    $('#wecom-status').textContent = wecomConfigured
      ? '登录会话已保存' : '请在右上角登录企业微信';
  } catch { $('#wecom-status').textContent = '读取配置失败'; }
}
let logsRequest = 0, logPage = 0, submittedLogs = [];
const logDetails = new Map(), logInFlight = new Map();
const logPageSize = 20;
function renderLogText(container, text) {
  for (const line of text.split('\n')) {
    if (!line.trim()) continue;
    const heading = /^#{1,6}\s+/.test(line);
    const el = document.createElement(heading ? 'h4' : 'p');
    el.textContent = line.replace(/^#{1,6}\s+/, '').replace(/^[-*]\s+/, '• ');
    container.append(el);
  }
}
function renderLogBody(body, id) {
  const detail = logDetails.get(id);
  body.replaceChildren();
  if (!detail) { body.textContent = '等待加载详情…'; return; }
  if (detail.error) {
    body.textContent = detail.error + '，收起后重新展开可重试';
    return;
  }
  for (const row of detail.rows) {
    for (const field of row.fields || []) {
      const h = document.createElement('h4');
      h.textContent = field.title;
      body.append(h);
      renderLogText(body, field.content);
    }
  }
  if (!body.childNodes.length) body.textContent = '该日志没有可展示的文字内容';
}
function updateVisibleLog(id) {
  const detail = logDetails.get(id);
  for (const label of document.querySelectorAll('.submitted-recipients')) {
    if (label.dataset.logId !== id) continue;
    label.textContent = detail?.recipients?.length
      ? '汇报给：' + detail.recipients.map(p => p.name || '成员 ' + p.id).join('、')
      : detail?.error ? '汇报对象读取失败' : '暂无汇报对象';
  }
  for (const body of document.querySelectorAll('.submitted-body')) {
    if (body.dataset.logId === id) renderLogBody(body, id);
  }
}
function fetchLogDetail(id) {
  if (logInFlight.has(id)) return logInFlight.get(id);
  const task = (async () => {
    try {
      const data = await api('/api/wecom/logs/detail', {id});
      logDetails.set(id, {rows:data.rows, recipients:data.recipients || []});
    } catch(e) { logDetails.set(id, {error:e.message}); }
    finally { logInFlight.delete(id); updateVisibleLog(id); }
  })();
  logInFlight.set(id, task);
  return task;
}
function renderSubmittedLogs() {
  const list = $('#wecom-result-list');
  list.replaceChildren();
  const pages = Math.max(1, Math.ceil(submittedLogs.length / logPageSize));
  logPage = Math.max(0, Math.min(logPage, pages - 1));
  const groups = new Map();
  for (const row of submittedLogs.slice(logPage * logPageSize, (logPage + 1) * logPageSize)) {
    if (!groups.has(row.date)) groups.set(row.date, []);
    groups.get(row.date).push(row);
  }
  for (const [date, entries] of groups) {
    const group = document.createElement('details');
    group.className = 'submitted-day';
    const summary = document.createElement('summary');
    const day = new Date(date + 'T12:00:00');
    summary.textContent = (day.getMonth() + 1) + '月' + day.getDate() + '日 ' +
      ['周日','周一','周二','周三','周四','周五','周六'][day.getDay()];
    group.append(summary);
    for (const row of entries) {
      const entry = document.createElement('details');
      entry.className = 'submitted-entry';
      const title = document.createElement('summary');
      const time = document.createElement('span');
      time.textContent = row.time + ' 提交';
      const recipients = document.createElement('small');
      recipients.className = 'submitted-recipients';
      recipients.dataset.logId = row.id;
      const detail = logDetails.get(row.id);
      recipients.textContent = detail?.recipients?.length
        ? '汇报给：' + detail.recipients.map(p => p.name || '成员 ' + p.id).join('、')
        : detail?.error ? '汇报对象读取失败' : detail ? '暂无汇报对象' : '汇报对象加载中…';
      title.append(time, recipients);
      const body = document.createElement('div');
      body.className = 'submitted-body';
      body.dataset.logId = row.id;
      renderLogBody(body, row.id);
      entry.append(title, body);
      entry.addEventListener('toggle', async () => {
        if (!entry.open) return;
        if (logDetails.get(row.id)?.error) {
          logDetails.delete(row.id);
          body.textContent = '正在读取日志详情…';
          await fetchLogDetail(row.id);
        } else renderLogBody(body, row.id);
      });
      group.append(entry);
    }
    list.append(group);
  }
  $('#wecom-page').textContent = '第 ' + (logPage + 1) + ' / ' + pages + ' 页 · 共 ' + submittedLogs.length + ' 条';
  $('#wecom-prev').disabled = logPage === 0;
  $('#wecom-next').disabled = logPage >= pages - 1;
}
async function loadWecomLogs() {
  const request = ++logsRequest;
  const status = $('#wecom-logs-status');
  const active = () => request === logsRequest && $('#wecom-logs-dialog').open;
  $('#wecom-results').hidden = true;
  $('#wecom-logs-retry').hidden = true;
  submittedLogs = []; logPage = 0;
  status.textContent = '正在加载日志列表…';
  try {
    let cursor = 0;
    const cursors = new Set(), ids = new Set();
    while (cursor !== null) {
      if (cursors.has(cursor)) throw new Error('企微分页未推进，请重试');
      cursors.add(cursor);
      const data = await api('/api/wecom/logs', {cursor});
      if (!active()) return;
      for (const row of data.rows) {
        if (!ids.has(row.id)) { ids.add(row.id); submittedLogs.push(row); }
      }
      if (submittedLogs.length) {
        $('#wecom-results').hidden = false;
        renderSubmittedLogs();
      }
      status.textContent = '已加载 ' + submittedLogs.length + ' 条日志列表…';
      cursor = data.next_cursor;
    }
    if (!submittedLogs.length) { status.textContent = '暂无已提交日志'; return; }
    const pending = submittedLogs.filter(row => !logDetails.has(row.id));
    let completed = submittedLogs.length - pending.length;
    status.textContent = '列表已加载 · 正在读取详情 ' + completed + ' / ' + submittedLogs.length;
    for (const row of pending) {
      if (!active()) return;
      await fetchLogDetail(row.id);
      if (!active()) return;
      completed++;
      status.textContent = '列表已加载 · 正在读取详情 ' + completed + ' / ' + submittedLogs.length;
    }
    const errors = submittedLogs.filter(row => logDetails.get(row.id)?.error).length;
    status.textContent = '共 ' + submittedLogs.length + ' 条日志 · ' +
      (errors ? errors + ' 条详情读取失败，可展开重试' : '详情已加载');
  } catch(e) {
    if (!active()) return;
    status.textContent = e.message;
    $('#wecom-logs-retry').hidden = false;
  }
}
$('#wecom-prev').onclick = () => { if (logPage > 0) { logPage--; renderSubmittedLogs(); } };
$('#wecom-next').onclick = () => {
  if ((logPage + 1) * logPageSize < submittedLogs.length) { logPage++; renderSubmittedLogs(); }
};
$('#wecom-view-logs').onclick = () => {
  if (!wecomConfigured) { openWecomQr(); return; }
  $('#wecom-logs-dialog').showModal();
  loadWecomLogs();
};
$('#wecom-logs-close').onclick = () => $('#wecom-logs-dialog').close();
$('#wecom-logs-dialog').addEventListener('close', () => { ++logsRequest; });
$('#wecom-logs-retry').onclick = loadWecomLogs;

async function importWecom(manual) {
  if (!wecomConfigured) return;
  const week = $('#week').value;
  const id = ++wecomRequest;
  $('#wecom-status').textContent = '正在读取企业微信日报…';
  $('#wecom-import').disabled = true;
  try {
    const data = await api('/api/wecom/import',{week});
    if (id !== wecomRequest || week !== $('#week').value) return;
    const grouped = new Map();
    data.rows.forEach(({date,content}) => {
      if (!grouped.has(date)) grouped.set(date,[]);
      if (!grouped.get(date).includes(content)) grouped.get(date).push(content);
    });
    let count = 0, marked = 0;
    for (const [date, contents] of grouped) {
      const rows = Array.from(document.querySelectorAll('.row')).filter(r => r.querySelector('.date').value === date);
      const importedText = contents.join('\n\n');
      const matching = rows.find(r => r.querySelector('.content').value.trim() === importedText.trim());
      if (matching && matching.dataset.source !== 'wecom') {
        setRowSource(matching, 'wecom'); marked++;
      }
      if (rows.some(r => r.querySelector('.content').value.trim())) continue;
      if (!rows.length) rows.push(addRow(date));
      const row = rows[0];
      if (!manual && row.dataset.skipWecom === 'true') continue;
      delete row.dataset.skipWecom;
      row.querySelector('.content').value = contents.join('\n\n');
      setRowSource(row, 'wecom');
      titleRow(row); count++;
    }
    if (count || marked) dirty();
    $('#wecom-status').textContent = count ? '已填充 ' + count + ' 天，已有内容保留' : '所选周无可填充的空白日期';
    if (manual) message($('#wecom-status').textContent);
  } catch (e) {
    if (id === wecomRequest) {
      $('#wecom-status').textContent = e.message;
      if (manual) message(e.message,true);
    }
  } finally { if (id === wecomRequest) $('#wecom-import').disabled = false; }
}
$('#wecom-import').onclick = () => {
  if (!wecomConfigured) { $('#wecom-status').textContent = '请先在右上角登录企业微信'; return; }
  importWecom(true);
};

async function initializeDrafts() {
  const main = document.querySelector('main');
  main.inert = true;
  try {
    const response = await fetch('/api/drafts');
    if (!response.ok) throw new Error('读取后端草稿失败');
    let state = await response.json();
    // Migrate drafts from the previous browser-only version once.
    try {
      const legacy = JSON.parse(localStorage.getItem('weekly-report-drafts-v1') || '{}');
      const last = localStorage.getItem('weekly-report-last-week') || '';
      const oldProject = JSON.parse(localStorage.getItem('weekly-default-project') || 'null');
      if (legacy && typeof legacy === 'object' && !Array.isArray(legacy)) {
        let migrated = false;
        for (const [week,draft] of Object.entries(legacy)) {
          if (/^\d{4}-W\d{2}$/.test(week) && Array.isArray(draft?.rows) && !state.drafts?.[week]) {
            await api('/api/drafts',{action:'save',week,draft,updated:draft.updated || Date.now()});
            migrated = true;
          }
        }
        if (!state.default_project && !migrated && oldProject) {
          const week = /^\d{4}-W\d{2}$/.test(last) ? last : currentWeek();
          if (!state.drafts?.[week]) {
            const rows = weekDates(week).map(date => ({date,content:'',hours:'8'}));
            await api('/api/drafts',{action:'save',week,draft:{rows,project:oldProject},updated:Date.now()});
            migrated = true;
          }
        }
        if (migrated && /^\d{4}-W\d{2}$/.test(last) && !state.last_week)
          await api('/api/drafts',{action:'select',week:last});
        if (migrated) {
          const refreshed = await fetch('/api/drafts');
          if (!refreshed.ok) throw new Error('读取后端草稿失败');
          state = await refreshed.json();
        }
        if (Object.keys(legacy).length) localStorage.removeItem('weekly-report-drafts-v1');
        localStorage.removeItem('weekly-report-last-week');
        localStorage.removeItem('weekly-default-project');
      }
    } catch {
      $('#draft-status').textContent = '旧浏览器草稿迁移未完成，原数据已保留';
    }
    drafts = state.drafts || {};
    selectedProject = state.default_project || null;
    $('#week').value = /^\d{4}-W\d{2}$/.test(state.last_week || '') ? state.last_week : currentWeek();
    if (!$('#week').value) $('#week').value = currentWeek();
    window.lastWeek = $('#week').value;
    changeWeek(); showSelected();
    await checkWecom();
    if (wecomConfigured) importWecom(false);
    checkReportSessions(currentReport());
  } catch(e) {
    $('#draft-status').textContent = e.message + '，请刷新重试';
    $('#add').disabled = true;
    $('#submit').disabled = true;
    $('#choose-project').disabled = true;
    $('#week').disabled = true;
  } finally { main.inert = false; }
}
initializeDrafts();
window.addEventListener('focus', () => checkReportSessions(currentReport()));
