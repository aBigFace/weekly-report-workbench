(() => {
  const find = s => document.querySelector(s);
  const nav = document.querySelectorAll('.report-nav button');
  function showToday() {
    const parts = Object.fromEntries(new Intl.DateTimeFormat('en-CA', {
      timeZone:'Asia/Shanghai', year:'numeric', month:'2-digit', day:'2-digit'
    }).formatToParts(new Date()).map(p => [p.type,p.value]));
    const time = find('#daily-today');
    time.dateTime = parts.year + '-' + parts.month + '-' + parts.day;
    time.textContent = parts.year + '年' + parts.month + '月' + parts.day + '日（今天）';
  }
  showToday();
  setInterval(showToday, 30000);
  const fields = find('#daily-fields');
  const recipients = find('#daily-recipients');
  const status = find('#daily-message');
  const submit = find('#daily-submit');
  let loaded = false, busy = false, saveTimer, dirty = false;
  const notice = (text, error = false) => {
    status.textContent = text;
    status.classList.toggle('error', error);
  };
  async function call(url, data) {
    const opts = data === undefined ? {} : {method:'POST',
      headers:{'Content-Type':'application/json','X-CSRF-Token':find('meta[name="csrf"]').content},
      body:JSON.stringify(data)};
    const response = await fetch(url, opts);
    let result;
    try { result = await response.json(); }
    catch (_) { throw new Error('工作台服务版本可能过旧，请重启本地服务并刷新页面'); }
    if (!response.ok) throw new Error(result.error || '请求失败');
    return result;
  }
  function values() {
    return {
      answers:Object.fromEntries([...fields.querySelectorAll('textarea')].map(x => [x.dataset.question,x.value])),
      recipients:[...recipients.querySelectorAll('input:checked')].map(x => x.value)
    };
  }
  let saves = Promise.resolve();
  function scheduleSave() {
    dirty = true;
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
      const draft = values();
      saves = saves.catch(() => {}).then(() => call('/api/daily-draft', draft)).then(() => {
        if (JSON.stringify(values()) === JSON.stringify(draft)) dirty = false;
      }).catch(e => notice('草稿保存失败：' + e.message, true));
    }, 350);
  }
  fields.addEventListener('input', scheduleSave);
  recipients.addEventListener('change', scheduleSave);
  async function restoreDraft() {
    const {draft} = await call('/api/daily-draft');
    if (!draft || dirty) return;
    for (const input of fields.querySelectorAll('textarea')) {
      input.value = draft.answers?.[input.dataset.question] || '';
    }
    if (Array.isArray(draft.recipients)) {
      for (const input of recipients.querySelectorAll('input')) {
        input.checked = draft.recipients.includes(input.value);
      }
    }
    notice('已恢复本机共享日报草稿');
  }
  async function load() {
    if (loaded) return;
    notice('正在读取企微模板…');
    try {
      const data = await call('/api/wecom/daily/template');
      fields.replaceChildren();
      recipients.replaceChildren();
      for (const q of data.questions.filter(q => q.type === 24)) {
        const label = document.createElement('label');
        label.textContent = q.title + (q.required ? ' *' : '');
        const input = document.createElement('textarea');
        input.dataset.question = q.id;
        input.rows = q.title === '今日工作' ? 6 : 4;
        input.placeholder = '填写' + q.title;
        label.append(input);
        fields.append(label);
      }
      for (const p of data.recipients) {
        const label = document.createElement('label');
        const input = document.createElement('input');
        input.type = 'checkbox'; input.value = p.vid; input.checked = true;
        label.append(input, document.createTextNode(p.name || p.vid));
        recipients.append(label);
      }
      loaded = true;
      submit.disabled = !data.recipients.length;
      notice(data.recipients.length ? '模板已载入' : '模板没有可用汇报对象', !data.recipients.length);
      await restoreDraft();
    } catch (e) {
      submit.disabled = true;
      notice(e.message + '，可在右上角登录企业微信', true);

    }
  }
  for (const button of nav) button.onclick = () => {
    const daily = button.dataset.view === 'daily';
    find('#weekly-view').hidden = daily;
    find('#daily-view').hidden = !daily;
    for (const b of nav) {
      if (b === button) b.setAttribute('aria-current','page');
      else b.removeAttribute('aria-current');
    }
    window.dispatchEvent(new CustomEvent('report-view-changed', {detail:daily ? 'daily' : 'weekly'}));
    if (daily) {
      if (loaded) restoreDraft().catch(e => notice(e.message, true));
      else load();
    }
  };
  const initialView = new URLSearchParams(location.search).get('view');
  if (initialView === 'daily') find('[data-view="daily"]').click();
  window.addEventListener('wecom-logged-out', () => {
    loaded = false;
    recipients.replaceChildren();
    submit.disabled = true;
    notice('请在右上角登录企业微信');
  });
  window.addEventListener('wecom-authenticated', () => {
    loaded = false;
    if (!find('#daily-view').hidden) load();
  });
  submit.onclick = async () => {
    if (busy) return;
    const {answers, recipients:selected} = values();
    busy = true; submit.disabled = true;
    let sent = false;
    try {
      notice('正在核对日报字段…');
      const preview = await call('/api/wecom/daily',{answers,recipients:selected});
      notice('正在提交日报…');
      sent = true;
      const result = await call('/api/wecom/daily',{submit:true,token:preview.token});
      if (result.confirmed) {
        notice('企微已确认提交，请在「我提交的」核查。');
      } else {
        notice('提交结果未确认，请先到企微核查，勿重复提交。',true);
      }
    } catch(e) { notice(sent ? '提交结果未确认，请先到企微核查，勿重复提交。' : e.message,true); }
    finally { busy = false; submit.disabled = sent; }
  };
})();
