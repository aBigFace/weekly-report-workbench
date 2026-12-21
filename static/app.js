const $ = s => document.querySelector(s);
const csrf = $('meta[name="csrf"]').content;
const weekdays = ['周一','周二','周三','周四','周五'];
let selectedProject = null;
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
    return {date:value('.date'),content:value('.content'),hours:value('.hours')};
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
  try {
    dates = weekDates($('#week').value);
    if (!dates.length) return;
    $('#range').textContent = dates[0] + ' 至 ' + dates[4] + ' · 默认生成五个工作日，可删除或添加明细';
    $('#rows').replaceChildren();
    const draft = drafts[$('#week').value];
    if (draft && Array.isArray(draft.rows)) {
      selectedProject = draft.project || null;
      showSelected();
      draft.rows.forEach(saved => {
        addRow(saved.date || dates[0]);
        const row = $('#rows').lastElementChild;
        row.querySelector('.date').value = saved.date || '';
        row.querySelector('.content').value = saved.content || '';
        row.querySelector('.hours').value = saved.hours ?? '8';
        titleRow(row);
      });
      $('#draft-status').textContent = '已恢复本周草稿';
    } else {
      dates.forEach(addRow);
      $('#draft-status').textContent = '自动暂存于后端 JSON';
    }
    dirty();
  } finally { hydrating = false; }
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
    input.disabled = !selectedProject;
    input.oninput = () => {
      if (!selectedProject) return;
      if (key === '项目经理') selectedProject.manager = input.value;
      else if (key === '项目经理GUID') selectedProject.manager_guid = input.value;
      else { selectedProject.fields ||= {}; selectedProject.fields[key] = input.value; }
      dirty();
    };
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
function titleRow(row) {
  const i = dates.indexOf(row.querySelector('.date').value);
  row.querySelector('.day').textContent = i >= 0 ? weekdays[i] : '明细';
  resizeContent(row.querySelector('.content'));
}
function resizeContent(input) {
  input.style.height = 'auto';
  input.style.height = Math.min(input.scrollHeight + 2, 420) + 'px';
}
function addRow(day) {
  const row = $('#row-template').content.firstElementChild.cloneNode(true);
  row.querySelector('.date').value = day || dates[0] || '';
  row.querySelector('.date').addEventListener('change', () => {titleRow(row); dirty();});
  row.querySelector('.content').addEventListener('input', e => resizeContent(e.target));
  row.querySelector('.remove').onclick = () => {row.remove(); dirty();};
  fillProject(row);
  $('#rows').append(row); titleRow(row); dirty();
}
function dirty() {
  $('#payload-preview').hidden = true;
  saveDraft();
}
function changeWeek() { restoreWeek(); }
async function api(path, data) {
  const r = await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(data)});
  const result = await r.json();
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
$('#clear-all').onclick = async () => {
  if (!confirm('清除所有周次的本地草稿和默认项目？此操作无法撤销。')) return;
  const main = document.querySelector('main');
  main.inert = true;
  try {
    flushDraft();
    await writeQueue;
    await api('/api/drafts/clear',{});
    pendingDraft = null;
    location.reload();
  } catch(e) {
    main.inert = false;
    message(e.message,true);
  }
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
  $('#cookie').value = '';
  $('#login-password').type = 'password';
  $('#toggle-password').textContent = '显示';
  $('#toggle-password').setAttribute('aria-pressed', 'false');
  $('#toggle-password').setAttribute('aria-label', '显示密码');
});
function collect() {
  const entries = Array.from(document.querySelectorAll('.row'), row => {
    const get = s => row.querySelector(s).value.trim();
    return {date:get('.date'),project:get('.project'),code:get('.code'),content:get('.content'),
      node:get('.node'), responsible:get('.responsible'), responsible_guid:selectedProject?.responsible_guid || '',
      hours:get('.hours'), fields:{...(selectedProject?.fields || {}), '节点名称':get('.node')},
      manager:selectedProject?.manager || '', manager_guid:selectedProject?.manager_guid || ''};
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
  if (!username || !password) { message('请输入账号和密码',true); return; }
  button.disabled = true;
  try {
    await api('/api/account-login',{username,password});
    if (document.body.classList.contains('auth-locked')) { location.reload(); return; }
    setAccountState(true);
    dirty(); message('登录成功，Cookie 已保存。');
    await loadProfile();
  } catch(e) { message(e.message,true); }
  finally { $('#login-password').value = ''; button.disabled = false; }
};
$('#open-login').onclick = async () => {
  try {
    await api('/api/open-login',{});
    message('已请求系统默认浏览器打开登录页面。登录后请复制该站点 Cookie 并保存。');
  } catch(e) { message(e.message,true); }
};
$('#save').onclick = async () => {
  try {
    const r = await api('/api/config',{cookie:$('#cookie').value});
    if (document.body.classList.contains('auth-locked')) { location.reload(); return; }
    $('#cookie').value = ''; dirty();
    setAccountState(true);
    message('登录设置已保存');
    await loadProfile();
  } catch (e) {message(e.message,true);}
};
$('#clear-cookie').onclick = async () => {
  if (!confirm('确定清除后端保存的 Cookie？')) return;
  try {
    await api('/api/config/clear',{});
    $('#cookie').value = ''; setAccountState(false);
    dirty(); message('Cookie 已清除');
  } catch(e) { message(e.message,true); }
};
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
$('#add').onclick = () => addRow(dates[0]);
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
  row.querySelector('.project').value = selectedProject?.name || '';
  row.querySelector('.code').value = selectedProject?.code || '';
  row.querySelector('.node').value = selectedProject?.node || selectedProject?.fields?.['节点名称'] || '';
  row.querySelector('.responsible').value = selectedProject?.responsible || '';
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
        selectedProject = project;
        showSelected(); dirty(); $('#project-dialog').close();
      };
      result.append(button);
    });
    $('#project-page').textContent = '第 ' + (page+1) + ' 页';
    $('#prev-project').disabled = page === 0;
    $('#next-project').disabled = !data.more;
  } catch(e) { result.textContent = e.message; }
}
$('#choose-project').onclick = () => { $('#project-dialog').showModal(); loadProjects(0); };
$('#close-project').onclick = () => $('#project-dialog').close();
$('#search-project').onclick = () => loadProjects(0);
$('#project-search').onkeydown = e => { if(e.key === 'Enter') loadProjects(0); };
$('#prev-project').onclick = () => loadProjects(Math.max(0,projectPage-1));
$('#next-project').onclick = () => loadProjects(projectPage+1);
showSelected();

let wecomConfigured = false;
let wecomRequest = 0;
$('#wecom-open').onclick = async () => {
  try {
    await api('/api/wecom/open-browser',{});
    $('#wecom-status').textContent = '已请求打开 Chrome，请在窗口中自行登录';
  } catch(e) { $('#wecom-status').textContent = e.message; }
};
async function checkWecom() {
  try {
    const response = await fetch('/api/wecom/status');
    const data = await response.json();
    wecomConfigured = Boolean(data.configured);
    $('#wecom-status').textContent = wecomConfigured
      ? '登录会话已保存' : '请打开 Chrome 登录企微';
  } catch { $('#wecom-status').textContent = '读取配置失败'; }
}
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
    let count = 0;
    for (const [date, contents] of grouped) {
      const rows = Array.from(document.querySelectorAll('.row')).filter(r => r.querySelector('.date').value === date);
      if (rows.some(r => r.querySelector('.content').value.trim())) continue;
      if (!rows.length) { addRow(date); rows.push($('#rows').lastElementChild); }
      const row = rows[0];
      row.querySelector('.content').value = contents.join('\n\n');
      titleRow(row); count++;
    }
    if (count) dirty();
    $('#wecom-status').textContent = count ? '已填充 ' + count + ' 天，已有内容保留' : '本周无可填充的空白日期';
    if (manual) message($('#wecom-status').textContent);
  } catch (e) {
    if (id === wecomRequest) {
      $('#wecom-status').textContent = e.message;
      if (manual) message(e.message,true);
    }
  } finally { if (id === wecomRequest) $('#wecom-import').disabled = false; }
}
$('#wecom-import').onclick = () => {
  if (!wecomConfigured) { $('#wecom-status').textContent = '请先打开 Chrome 登录企微'; return; }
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
    if ($('#status').textContent.trim() === '已登录') loadProfile();
  } catch(e) {
    $('#draft-status').textContent = e.message + '，请刷新重试';
    $('#add').disabled = true;
    $('#submit').disabled = true;
    $('#choose-project').disabled = true;
    $('#week').disabled = true;
  } finally { main.inert = false; }
}
if (document.body.classList.contains('auth-locked')) {
  const dialog = $('#login-dialog');
  dialog.addEventListener('cancel', e => e.preventDefault());
  $('#close-login').hidden = true;
  document.querySelector('.login-dialog-foot').hidden = true;
  dialog.showModal();
} else {
  initializeDrafts();
}
