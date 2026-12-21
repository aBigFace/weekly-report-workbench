(() => {
  const form = document.querySelector('#daily-schedule-form');
  if (!form) return;
  const find = selector => document.querySelector(selector);
  const status = find('#schedule-status');
  const mode = find('#schedule-mode');
  const confirm = find('#schedule-confirm');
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
    if (s) {
      find('#schedule-time').value = s.time;
      for (const day of form.querySelectorAll('[name="day"]')) day.checked = s.days.includes(Number(day.value));
      mode.value = s.mode;
      find('#schedule-enabled').checked = s.enabled;
    }
    confirm.checked = false;
    updateMode();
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
    } catch (e) { status.textContent = e.message; }
  });
  find('#schedule-delete').addEventListener('click', async () => {
    if (!window.confirm('确定删除日报定时任务？')) return;
    try { show(await call({delete:true})); }
    catch (e) { status.textContent = e.message; }
  });
})();
