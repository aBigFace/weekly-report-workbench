(() => {
  const form = document.querySelector('#daily-schedule-form');
  if (!form) return;
  const find = selector => document.querySelector(selector);
  const status = find('#schedule-status');
  const mode = find('#schedule-mode');
  const confirm = find('#schedule-confirm');
  const dialog = find('#schedule-dialog');
  const open = find('#schedule-open');
  open.addEventListener('click', () => dialog.showModal());
  find('#schedule-close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', event => {
    if (event.target === dialog) {
      const bounds = dialog.getBoundingClientRect();
      if (event.clientX < bounds.left || event.clientX > bounds.right ||
          event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
    }
  });
  const updateMode = () => {
    find('#schedule-confirm-label').hidden = mode.value !== 'submit';
    confirm.required = mode.value === 'submit' && find('#schedule-enabled').checked;
    if (mode.value !== 'submit') confirm.checked = false;
  };
  mode.addEventListener('change', updateMode);
  find('#schedule-enabled').addEventListener('change', updateMode);
  async function call(data) {
    const response = await fetch('/api/daily-schedule', data ? {
      method:'POST', headers:{'Content-Type':'application/json',
        'X-CSRF-Token':find('meta[name="csrf"]').content}, body:JSON.stringify(data)
    } : {});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || '请求失败');
    return result;
  }
  function show(result) {
    const s = result.schedule;
    find('#schedule-delete').hidden = !s;
    if (s) {
      find('#schedule-time').value = s.time;
      for (const day of form.querySelectorAll('[name="day"]')) day.checked = s.days.includes(Number(day.value));
      mode.value = s.mode;
      find('#schedule-enabled').checked = s.enabled;
    }
    confirm.checked = false;
    updateMode();
    const indicator = find('#schedule-indicator');
    indicator.textContent = s ? (s.enabled ? '运行中' : '已暂停') : '未设置';
    indicator.classList.toggle('is-active', Boolean(s && s.enabled));
    const names = ['一','二','三','四','五','六','日'];
    const days = s ? s.days.map(d => '周' + names[d - 1]).join('、') : '';
    find('#schedule-summary').textContent = s
      ? s.time + ' · ' + days + ' · ' + (s.mode === 'submit' ? '自动提交' : '提醒核对')
      : '设置执行时间，定时提醒或提交日报。';
    open.firstChild.textContent = s ? '管理定时任务 ' : '设置定时任务 ';
    status.textContent = (s ? (s.enabled ? '任务已启用' : '任务已暂停') : '尚未设置任务') +
      (result.last_run ? ' · 最近 ' + result.last_run.date + ' ' + result.last_run.status : '');
  }
  call().then(show).catch(e => { status.textContent = e.message; });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const days = [...form.querySelectorAll('[name="day"]:checked')].map(x => Number(x.value));
    try {
      const result = await call({time:find('#schedule-time').value, days, mode:mode.value,
        enabled:find('#schedule-enabled').checked, confirmed:confirm.checked});
      show(result);
      dialog.close();
    } catch (e) { status.textContent = e.message; }
  });
  find('#schedule-delete').addEventListener('click', async () => {
    if (!window.confirm('确定删除日报定时任务？')) return;
    try { show(await call({delete:true})); dialog.close(); }
    catch (e) { status.textContent = e.message; }
  });
})();
