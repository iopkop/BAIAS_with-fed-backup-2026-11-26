---
project: "ADC-current"
file: "src/ai_dev_company/web/app.js"
lang: "javascript"
size: 40949
lines: 436
mtime: "2026-10-29T21:46:44.558Z"
sha256: 73e1ffba3e4fac23
tags:
  - project/ADC-current
  - lang/javascript
generated: true
---
# src/ai_dev_company/web/app.js

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `src/ai_dev_company/web/app.js`

```javascript
'use strict';

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const state = { view: 'dashboard', projectId: null, project: null, dashboardTimer: null, detailTimer: null, settings: null, models: [], freeOnly: false };

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}
function fmtDate(value) {
  if (!value) return '—';
  const d = new Date(value.includes('Z') || /[+-]\d\d:\d\d$/.test(value) ? value : value.replace(' ', 'T') + 'Z');
  return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString('ru-RU', { dateStyle: 'short', timeStyle: 'short' });
}
function fmtMoney(value) { return Number.isFinite(Number(value)) ? '$' + Number(value).toFixed(4) : 'Нет данных'; }
function fmtBytes(value) {
  const n = Number(value || 0);
  if (n < 1024) return `${n} Б`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} КБ`;
  return `${(n / (1024 * 1024)).toFixed(1)} МБ`;
}
const labels = {
  created: 'Создан', planned: 'План создан', plan_review: 'План на проверке', not_started: 'Не начат',
  analyzing: 'Анализируется', pending_review: 'Ожидает утверждения', approved: 'План утверждён', requirements_draft: 'ТЗ изменено',
  idle: 'Не запущен', queued: 'В очереди', running: 'Выполняется', waiting_approval: 'Ожидает согласований',
  completed: 'Завершён', failed: 'Ошибка', stopped: 'Остановлен', interrupted: 'Прерван', error: 'Ошибка',
  planned_task: 'Запланирована', failed_task: 'Ошибка', completed_task: 'Завершена', pending: 'Ожидает решения',
  approved_approval: 'Одобрено', rejected: 'Отклонено', not_uploaded: 'Файл не загружен', extracted: 'Текст извлечён',
  extracted_truncated: 'Текст извлечён частично', needs_ocr: 'Требуется OCR',
};
function label(key) { return labels[key] || String(key || 'Нет данных').replaceAll('_', ' '); }
function pill(status, text = null) {
  const cls = ['completed', 'approved', 'extracted'].includes(status) ? 'ok' :
    ['failed', 'error', 'rejected', 'interrupted', 'needs_ocr'].includes(status) ? 'error' :
      ['running', 'queued', 'pending_review', 'waiting_approval', 'analyzing', 'pending', 'stopped', 'requirements_draft'].includes(status) ? 'warn' :
        ['plan_review', 'planned', 'not_started', 'idle', 'created', 'not_checked'].includes(status) ? 'blue' : 'neutral';
  return `<span class="status-pill ${cls}">${esc(text || label(status))}</span>`;
}
function setBusy(on, title = 'Выполняется операция…', message = 'Длительные задачи выполняются в фоне.') {
  $('#busy-title').textContent = title;
  $('#busy-message').textContent = message;
  $('#busy-overlay').classList.toggle('hidden', !on);
}
function notify(message, kind = 'info', timeout = 7000) {
  const area = $('#notice-area');
  const item = document.createElement('div');
  item.className = `alert ${kind}`;
  const icon = kind === 'success' ? '✓' : kind === 'error' ? '!' : 'i';
  const text = document.createElement('span');
  text.textContent = message;
  const close = document.createElement('button');
  close.type = 'button'; close.setAttribute('aria-label', 'Закрыть'); close.textContent = '×'; close.onclick = () => item.remove();
  item.append(document.createTextNode(icon), text, close);
  area.prepend(item);
  if (timeout > 0) setTimeout(() => item.remove(), timeout);
}
async function api(url, options = {}) {
  const init = { ...options, headers: { ...(options.headers || {}) } };
  if (init.body && !(init.body instanceof FormData) && typeof init.body !== 'string') {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(init.body);
  }
  const response = await fetch(url, init);
  const contentType = response.headers.get('content-type') || '';
  const payload = contentType.includes('application/json') ? await response.json() : await response.text();
  if (!response.ok) {
    const message = payload && typeof payload === 'object' ? (payload.detail || payload.message || JSON.stringify(payload)) : payload;
    throw new Error(typeof message === 'string' ? message : JSON.stringify(message));
  }
  return payload;
}
function nav(view) {
  state.view = view;
  $$('.view').forEach(el => el.classList.toggle('active', el.id === `view-${view}` || (view === 'project-detail' && el.id === 'view-project-detail')));
  $$('.nav-item[data-nav]').forEach(el => el.classList.toggle('active', el.dataset.nav === view || (view === 'project-detail' && el.dataset.nav === 'projects')));
  const titles = { dashboard: 'Главная панель', projects: 'Проекты', create: 'Создать проект', settings: 'Настройки', 'project-detail': 'Рабочее пространство проекта' };
  $('#page-title').textContent = titles[view] || 'ADC';
  window.scrollTo({ top: 0, behavior: 'smooth' });
  if (view === 'dashboard') loadDashboard();
  if (view === 'projects') loadProjects();
  if (view === 'settings') loadSettings();
}
function setSidebarStatus(system) {
  const pulse = $('#sidebar-pulse');
  const configured = system?.openrouter?.state === 'connected';
  const broken = system?.openrouter?.state === 'error';
  pulse.className = `pulse ${configured ? 'ok' : broken ? 'error' : ''}`;
  const providerLabel = system?.openrouter?.provider_label || 'AI-шлюз';
  $('#sidebar-state').textContent = configured ? `${providerLabel} проверен` : broken ? `Ошибка ${providerLabel}` : system?.openrouter?.state === 'not_configured' ? 'Нужна настройка' : 'Состояние не проверено';
  $('#sidebar-substate').textContent = system?.opencode?.available ? 'Executor доступен' : 'Executor не подтверждён';
}
function eventMarkup(event) {
  const level = event.level || 'info';
  const mark = level === 'error' ? '!' : level === 'warning' ? '△' : '·';
  return `<div class="event-item"><span class="event-mark ${esc(level)}">${mark}</span><div class="event-copy"><strong>${esc(event.message || event.event_type || 'Событие')}</strong><p>${esc(event.event_type || '')}${event.project_id ? ` · проект ${esc(event.project_id)}` : ''}</p><time>${esc(fmtDate(event.created_at))}</time></div></div>`;
}
function projectMarkup(p) {
  const created = fmtDate(p.created_at);
  const run = p.run_status || p.status || 'created';
  const tasks = `${Number(p.task_counts?.completed || 0)}/${Number(p.task_total || 0)} задач завершено`;
  return `<div class="project-row"><div class="project-glyph">${esc((p.name || 'P').trim().slice(0,1).toUpperCase())}</div><div class="project-row-main"><button data-open-project="${esc(p.id)}">${esc(p.name)}</button><small>${esc(p.id)} · ${esc(tasks)}</small></div><div class="project-row-side">${pill(run)}<small>${esc(created)}</small></div></div>`;
}
async function loadDashboard() {
  try {
    const data = await api('/api/dashboard');
    setSidebarStatus(data.system);
    const conn = data.system.openrouter;
    state.freeOnly = !!conn.free_only;
    const op = data.system.opencode;
    const systemItems = [
      { name: conn.provider_label || 'AI-шлюз', text: conn.label || 'Не проверено', state: conn.state === 'connected' ? 'ok' : conn.state === 'error' ? 'error' : conn.state === 'not_checked' ? 'warn' : 'gray' },
      { name: 'OpenCode', text: op.label || (op.available ? 'Доступен' : 'Не проверен'), state: op.available ? 'ok' : op.enabled ? 'warn' : 'gray' },
      { name: 'Оркестратор', text: 'SQLite и задачи доступны', state: 'ok' },
    ];
    $('#system-status').innerHTML = systemItems.map(i => `<div class="status-strip-item"><span class="status-dot ${i.state}"></span><div><small>${esc(i.name)}</small><strong>${esc(i.text)}</strong></div></div>`).join('');
    const projects = data.projects || [];
    const counts = data.task_counts || {};
    const activeTasks = Number(counts.running || 0) + Number(counts.queued || 0);
    const errors = (data.events || []).filter(e => e.level === 'error').length;
    const budget = data.budget;
    $('#metrics-grid').innerHTML = [
      metric('Проекты', projects.length, 'Из сохранённой базы ADC'),
      metric('Задачи в работе', activeTasks, `${Number(counts.completed || 0)} завершено`),
      metric('Учтённые расходы', budget ? fmtMoney(budget.monthly_spent_usd) : 'Нет данных', budget ? `Лимит ${fmtMoney(budget.monthly_budget_usd)}` : 'Нет достоверных данных'),
      metric('Ошибки', errors, 'В последних событиях')
    ].join('');
    $('#dashboard-projects').innerHTML = projects.length ? projects.slice(0, 6).map(projectMarkup).join('') : empty('Пока нет проектов', 'Создайте первый проект и передайте задачу AI CEO.');
    const events = data.events || [];
    $('#dashboard-events').innerHTML = events.length ? events.slice(0, 8).map(eventMarkup).join('') : empty('Журнал пока пуст', 'Системные события появятся после первых действий.');
    if (!budget) {
      $('#dashboard-budget').innerHTML = `<span class="muted">Нет достоверных данных о бюджете.</span>`;
    } else {
      const monthPercent = Math.min(100, Math.max(0, Number(budget.monthly_percent || 0)));
      const dayPercent = Math.min(100, Math.max(0, Number(budget.daily_percent || 0)));
      $('#dashboard-budget').innerHTML = [
        budgetCell('Учтено за месяц', fmtMoney(budget.monthly_spent_usd), monthPercent),
        budgetCell('Резерв за месяц', fmtMoney(budget.reserved_monthly_usd), null),
        budgetCell('Учтено сегодня', fmtMoney(budget.daily_spent_usd), dayPercent),
        budgetCell('Резерв на сегодня', fmtMoney(budget.reserved_daily_usd), null),
      ].join('');
      applyBudgetBars($('#dashboard-budget'));
    }
  } catch (err) {
    notify(`Не удалось загрузить панель ADC: ${err.message}`, 'error', 0);
    $('#system-status').innerHTML = `<div class="alert error">${esc(err.message)}</div>`;
  }
}
function metric(name, value, note) { return `<article class="metric-card"><div class="metric-label">${esc(name)}</div><div class="metric-number">${esc(value)}</div><div class="metric-note">${esc(note)}</div></article>`; }
function budgetCell(name, value, percent) { return `<div class="budget-cell"><small>${esc(name)}</small><strong>${esc(value)}</strong>${percent === null ? '' : `<div class="budget-bar"><span data-budget-percent="${Math.max(0, Math.min(100, Number(percent) || 0))}" class="${percent >= 70 ? 'warn' : ''}"></span></div>`}</div>`; }
function applyBudgetBars(root) { $$('.budget-bar span[data-budget-percent]', root).forEach(el => { el.style.width = `${el.dataset.budgetPercent}%`; }); }
function empty(title, note) { return `<div class="empty-state"><strong>${esc(title)}</strong>${esc(note)}</div>`; }
async function loadProjects() {
  try {
    const data = await api('/api/projects');
    const projects = data.projects || [];
    $('#projects-list').innerHTML = projects.length ? projects.map(projectMarkup).join('') : empty('Проекты ещё не созданы', 'Начните с нового проекта: опишите идею, приложите ТЗ и запустите анализ AI CEO.');
  } catch (err) { $('#projects-list').innerHTML = empty('Не удалось загрузить проекты', err.message); }
}
async function openProject(projectId, keepTab = false) {
  state.projectId = projectId;
  nav('project-detail');
  await loadProjectDetail();
  if (state.detailTimer) clearInterval(state.detailTimer);
  state.detailTimer = setInterval(() => {
    if (state.view === 'project-detail' && state.projectId === projectId) loadProjectDetail(true);
  }, 3500);
  if (!keepTab) switchDetailTab('requirements');
}
async function loadProjectDetail(silent = false) {
  if (!state.projectId) return;
  try {
    const data = await api(`/api/projects/${encodeURIComponent(state.projectId)}`);
    state.project = data;
    renderProjectDetail(data);
  } catch (err) { if (!silent) notify(`Не удалось загрузить проект: ${err.message}`, 'error'); }
}
function renderProjectDetail(data) {
  const p = data.project, w = data.workflow, tasks = data.tasks || [];
  $('#detail-name').textContent = p.name;
  $('#detail-description').textContent = w.brief_text || 'Описание хранится в материалах проекта.';
  $('#detail-status').outerHTML = `<span class="status-pill ${w.run_status === 'completed' ? 'ok' : ['failed','error','interrupted'].includes(w.run_status) ? 'error' : ['running','queued','waiting_approval','pending_review'].includes(w.run_status) ? 'warn' : 'neutral'}" id="detail-status">${esc(label(w.run_status !== 'idle' ? w.run_status : w.plan_status))}</span>`;
  $('#detail-eyebrow').textContent = `ПРОЕКТ · ${p.id}`;
  const actionHost = $('#detail-actions');
  const taskCount = tasks.length;
  let actionButtons = '';
  if (['not_started', 'error'].includes(w.plan_status) && !taskCount) actionButtons += `<button class="btn btn-primary" data-project-action="analyze">✦ Запустить анализ AI CEO</button>`;
  if (w.plan_status === 'analyzing') actionButtons += `<button class="btn btn-secondary" disabled><span class="spinner spinner-small"></span> Анализируется</button>`;
  if (w.plan_status === 'approved' && taskCount > 0 && !['running','queued'].includes(w.run_status)) actionButtons += `<button class="btn btn-primary" data-project-action="run">▶ Запустить / продолжить</button>`;
  if (['running','queued'].includes(w.run_status)) actionButtons += `<button class="btn btn-secondary" data-project-action="stop">Ⅱ Остановить после задачи</button>`;
  if (w.run_status === 'interrupted') actionButtons += `<button class="btn btn-secondary" data-project-action="recover">↻ Восстановить состояние</button>`;
  actionHost.innerHTML = actionButtons;
  $('#detail-status-grid').innerHTML = [
    statusCard('Этап AI CEO', label(w.plan_status)),
    statusCard('Исполнение', label(w.run_status)),
    statusCard('Задачи', `${tasks.filter(t => t.status === 'completed').length}/${taskCount} завершено`),
    statusCard('Последнее обновление', fmtDate(w.updated_at)),
  ].join('');
  const reqEl = $('#requirements-text');
  if (document.activeElement !== reqEl) reqEl.value = w.requirements_text || '';
  $('#spec-meta').textContent = w.spec_model ? `Модель: ${w.spec_model} · стоимость ${fmtMoney(w.spec_cost_usd)}` : '';
  const upload = w.upload_status || 'not_uploaded';
  $('#upload-status-card').innerHTML = `<div class="notice ${upload === 'error' || upload === 'needs_ocr' ? 'notice-warning' : 'notice-neutral'}"><strong>Исходный материал</strong><span>${w.uploaded_file_name ? `${esc(w.uploaded_file_name)} · ${fmtBytes(w.uploaded_file_size)} · ${esc(label(upload))}` : 'Файл не прикладывался'}</span>${w.upload_error ? `<span>${esc(w.upload_error)}</span>` : ''}${w.extracted_text ? `<span>Извлечено символов: ${w.extracted_text.length.toLocaleString('ru-RU')}. Таблицы, схемы и изображения автоматически визуально не анализировались.</span>` : ''}${w.extracted_text ? `<details><summary>Показать извлечённый текст</summary><pre class="extracted-preview">${esc(w.extracted_text)}</pre></details>` : ''}${w.brief_text ? `<details><summary>Исходное описание</summary><pre class="extracted-preview">${esc(w.brief_text)}</pre></details>` : ''}</div>`;
  if (w.last_error) $('#plan-summary').innerHTML = `<div class="alert error">${esc(w.last_error)}</div>`;
  else if (w.plan_summary) $('#plan-summary').textContent = w.plan_summary;
  else $('#plan-summary').innerHTML = empty('План ещё не построен', 'После анализа здесь появятся резюме AI CEO и задачи с зависимостями.');
  $('#plan-tasks').innerHTML = w.plan?.tasks?.length ? w.plan.tasks.map((task, index) => planTaskMarkup(task, index, w.plan.tasks)).join('') : '';
  if (w.plan_status === 'pending_review' && w.plan?.tasks?.length) {
    $('#plan-actions').innerHTML = `<button class="btn btn-primary" data-project-action="approve-plan">✓ Утвердить план и создать задачи</button><div class="field-hint">До утверждения выполнение не запускается. После создания задач рискованные операции потребуют отдельных согласований.</div>`;
  } else if (w.plan_status === 'approved') {
    $('#plan-actions').innerHTML = `<div class="notice notice-info"><strong>План утверждён</strong><span>Созданные задачи доступны во вкладках «Задачи» и «Согласования». Выполнение требует доступного OpenCode executor.</span></div>`;
  } else $('#plan-actions').innerHTML = '';
  $('#task-counter').textContent = `${tasks.length} задач`;
  $('#task-list').innerHTML = tasks.length ? taskTableMarkup(tasks) : empty('Задачи пока не созданы', 'Сначала AI CEO подготовит план, затем ты утвердишь его.');
  $('#agent-runs').innerHTML = (data.agent_runs || []).length ? data.agent_runs.map(runMarkup).join('') : empty('Запусков агентов ещё не было', 'Результаты появятся здесь после фактического запуска исполнителя.');
  $('#approval-list').innerHTML = (data.approvals || []).length ? data.approvals.map(approvalMarkup).join('') : empty('Нет запросов согласования', 'Утверждение плана не создаёт отдельные разрешения автоматически, если задачи не требуют их по уровню риска.');
  $('#project-events').innerHTML = (data.events || []).length ? data.events.map(eventMarkup).join('') : empty('Журнал проекта пока пуст', 'События будут записываться в базу ADC.');
  $('#project-files').innerHTML = (data.files || []).length ? data.files.map(fileMarkup).join('') : empty('Файлы пока не найдены', 'Показываются только обычные файлы в рабочем каталоге. Исходные загруженные материалы хранятся отдельно.');
}
function statusCard(name, value) { return `<div class="detail-status-card"><small>${esc(name)}</small><strong>${esc(value)}</strong></div>`; }
function planTaskMarkup(task, index, all) {
  const dependencies = (task.depends_on || []).map(i => Number.isInteger(i) ? (all[i]?.title || `Задача ${i + 1}`) : String(i));
  const criteria = (task.acceptance_criteria || []).length ? `<div class="criteria">Критерии приёмки:<ul>${task.acceptance_criteria.map(c => `<li>${esc(c)}</li>`).join('')}</ul></div>` : '';
  const modelChoice = task.model_id ? `<div class="field-hint">Модель: <strong>${esc(task.model_id)}</strong>${task.model_reason ? ` · ${esc(task.model_reason)}` : ''}</div>` : '';
  return `<article class="plan-task"><div class="plan-task-top"><span class="plan-task-title">${index + 1}. ${esc(task.title)}</span>${pill(task.risk, task.risk === 'low' ? 'Низкий риск' : task.risk === 'medium' ? 'Средний риск' : task.risk === 'high' ? 'Высокий риск' : 'Критический')}</div><p>${esc(task.description)}</p><div class="plan-task-meta"><span class="chip">${esc(task.role)}</span>${dependencies.map(d => `<span class="chip">Зависит: ${esc(d)}</span>`).join('')}</div>${modelChoice}${criteria}</article>`;
}
function taskTableMarkup(tasks) {
  const map = Object.fromEntries(tasks.map(t => [t.id, t.title]));
  return `<table class="task-table"><thead><tr><th>Задача</th><th>Роль / риск</th><th>Модель</th><th>Статус</th><th>Зависимости</th></tr></thead><tbody>${tasks.map(t => `<tr><td class="task-title">${esc(t.title)}<span class="task-desc">${esc(t.description || '')}</span></td><td>${esc(t.role)}<br>${pill(t.risk, t.risk)}</td><td>${esc(t.model_id || 'Запасная модель')}${t.model_reason ? `<span class="task-desc">${esc(t.model_reason)}</span>` : ''}</td><td>${pill(t.status)}</td><td>${(t.depends_on || []).map(id => esc(map[id] || id)).join('<br>') || '—'}</td></tr>`).join('')}</tbody></table>`;
}
function runMarkup(r) {
  return `<div class="event-item"><span class="event-mark ${r.status === 'failed' ? 'error' : ''}">${r.status === 'failed' ? '!' : '↗'}</span><div class="event-copy"><strong>${esc(r.role)} · ${esc(label(r.status))}</strong><p>${esc(r.model || 'Модель не указана')} · стоимость ${r.cost_usd == null ? 'Неизвестна' : fmtMoney(r.cost_usd)} · длительность ${r.duration_ms == null ? '—' : `${(r.duration_ms / 1000).toFixed(1)} сек.`}</p>${r.error ? `<p class="text-error">${esc(r.error)}</p>` : ''}${r.review_text ? `<p class="notice notice-info">Ревью: ${esc(r.review_text)}</p>` : ''}<time>${esc(fmtDate(r.created_at))}</time></div></div>`;
}
function approvalMarkup(a) {
  const pending = a.status === 'pending';
  return `<article class="approval-row"><div class="approval-icon">⌑</div><div class="approval-main"><strong>${esc(a.reason || a.action)}</strong><p>Действие: ${esc(a.action)} · задача: ${esc(a.task_id || '—')} · статус ${esc(label(a.status))}</p><p>Запрошено: ${esc(a.requested_by)} · ${esc(fmtDate(a.created_at))}</p>${pending ? `<div class="approval-actions"><button class="btn btn-primary btn-small" data-approval="${esc(a.id)}" data-approve="true">Одобрить</button><button class="btn btn-secondary btn-small" data-approval="${esc(a.id)}" data-approve="false">Отклонить</button></div>` : a.decided_by ? `<p>Решение ${esc(a.decided_by)} · ${esc(fmtDate(a.decided_at))}</p>` : ''}</div>${pill(a.status)}</article>`;
}
function fileMarkup(f) {
  const ext = (f.name.split('.').pop() || 'FILE').slice(0, 4).toUpperCase();
  return `<div class="file-row"><div class="file-type">${esc(ext)}</div><div class="file-main"><a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.path)}</a><small>${esc(fmtBytes(f.size))}</small></div></div>`;
}
function switchDetailTab(tab) {
  $$('.detail-tab').forEach(el => el.classList.toggle('active', el.dataset.detailTab === tab));
  $$('.detail-tab-body').forEach(el => el.classList.toggle('active', el.id === `detail-tab-${tab}`));
}
async function loadSettings() {
  try {
    const s = await api('/api/settings');
    state.settings = s;
    state.freeOnly = !!s.free_only;
    $('#router-provider').value = s.router_provider || 'openrouter';
    $('#gateway-base-url').value = s.openrouter_base_url || (s.router_provider === 'omniroute' ? 'http://127.0.0.1:20128/v1' : 'https://openrouter.ai/api/v1');
    $('#settings-key-badge').className = `status-pill ${s.openrouter_configured ? 'ok' : 'neutral'}`;
    $('#settings-key-badge').textContent = s.openrouter_configured ? 'Ключ сохранён' : 'Не настроено';
    $('#api-key-hint').textContent = s.openrouter_configured ? 'Ключ уже сохранён; оставьте поле пустым, чтобы его не менять. Значение не возвращается браузеру.' : 'Введите ключ выбранного шлюза. При сохранении ADC проверит его и запишет в .env с правами 0600.';
    $('#monthly-budget').value = s.monthly_budget_usd;
    $('#daily-budget').value = s.daily_budget_usd;
    $('#opencode-enabled').checked = !!s.opencode_enabled;
    $('#opencode-mode').value = s.opencode_mode || 'docker';
    $('#opencode-timeout').value = s.opencode_timeout_seconds || 900;
    $('#opencode-command').value = s.opencode_command || 'opencode';
    $('#workspace-dir').value = s.workspace_dir || '';
    $('#parallel-agents').value = s.max_parallel_agents || 3;
    $('#model-routes').value = JSON.stringify(s.model_routes || {}, null, 2);
    $('#model-id').innerHTML = s.selected_model ? `<option value="${esc(s.selected_model)}">${esc(s.selected_model)} (настроена)</option>` : `<option value="">Сначала подключите AI-шлюз</option>`;
    if (s.router_provider === 'omniroute') $('#model-id-hint').textContent = 'CEO выбирает auto/fast для рутины, auto/coding для стандартной разработки, auto/smart для сложных задач. OmniRoute работает только с freeAccessPolicy=strict.';
    else $('#model-id-hint').textContent = 'CEO назначает каждой задаче модель из каталога с ценой и поддержкой tools.';
    const check = s.connection_check;
    $('#connection-result').textContent = !check ? 'Подключение: не проверено' : check.ok === true ? `Последняя проверка успешна · ${check.models_count || 0} моделей · ${fmtDate(check.checked_at)}` : check.ok === false ? `Последняя проверка: ${check.error || 'ошибка'} · ${fmtDate(check.checked_at)}` : 'Настройки изменены; проверьте подключение повторно.';
  } catch (err) { notify(`Не удалось загрузить настройки: ${err.message}`, 'error'); }
}
async function testConnection() {
  const btn = $('#test-connection'); btn.disabled = true; btn.textContent = 'Проверяем…';
  $('#connection-result').textContent = 'Проверяем API-ключ и каталог моделей шлюза…';
  try {
    const result = await api('/api/settings/test', { method: 'POST' });
    $('#connection-result').textContent = result.message + ` Моделей: ${result.models_count}; пригодных для coding: ${result.eligible_coding_models}.`;
    $('#connection-result').classList.add('text-ok'); notify('Подключение к AI-шлюзу проверено. Запроса генерации не выполнялось.', 'success');
  } catch (err) { $('#connection-result').textContent = `Проверка не прошла: ${err.message}`; $('#connection-result').classList.add('text-error'); notify(err.message, 'error'); }
  finally { btn.disabled = false; btn.textContent = 'Проверить подключение'; }
}
async function loadModels() {
  const btn = $('#load-models'); btn.disabled = true; btn.textContent = 'Загружаем…';
  try {
    const result = await api('/api/settings/models');
    state.models = result.models || [];
    const previous = $('#model-id').value || state.settings?.selected_model || '';
    $('#model-id').innerHTML = `<option value="">Выберите модель</option>` + state.models.map(m => `<option value="${esc(m.id)}">${esc(m.name)} · вход $${Number(m.input_per_million).toPrecision(3)}/M · выход $${Number(m.output_per_million).toPrecision(3)}/M</option>`).join('');
    if (state.models.some(m => m.id === previous)) $('#model-id').value = previous;
    notify(`Загружено ${state.models.length} разрешённых моделей шлюза.`, 'success');
  } catch (err) { notify(`Не удалось загрузить модели: ${err.message}`, 'error'); }
  finally { btn.disabled = false; btn.textContent = 'Загрузить модели'; }
}
async function saveSettings(event) {
  event.preventDefault();
  const apiKeyInput = $('#api-key').value.trim();
  const modelSelection = $('#model-id').value || '';
  const modelChanged = Boolean(modelSelection && (modelSelection !== state.settings?.selected_model || apiKeyInput));
  const routesSelection = $('#model-routes').value.trim();
  const routesChanged = routesSelection !== JSON.stringify(state.settings?.model_routes || {}, null, 2);
  const payload = {
    api_key: apiKeyInput || null,
    router_provider: $('#router-provider').value,
    base_url: $('#gateway-base-url').value.trim(),
    free_only: $('#router-provider').value === 'omniroute',
    model_id: modelChanged ? modelSelection : null,
    model_routes_json: routesChanged ? routesSelection : null,
    monthly_budget_usd: Number($('#monthly-budget').value),
    daily_budget_usd: Number($('#daily-budget').value),
    opencode_enabled: $('#opencode-enabled').checked,
    opencode_mode: $('#opencode-mode').value,
    opencode_timeout_seconds: Number($('#opencode-timeout').value),
    opencode_command: $('#opencode-command').value.trim(),
    workspace_dir: $('#workspace-dir').value.trim(),
    max_parallel_agents: Number($('#parallel-agents').value),
  };
  setBusy(true, 'Сохраняем настройки', payload.api_key ? 'ADC проверит ключ у выбранного шлюза, сохранит его без вывода в логи и включит безопасную политику маршрута.' : 'Настройки будут сохранены в .env с ограниченными правами.');
  try {
    const result = await api('/api/settings', { method: 'PUT', body: payload });
    $('#api-key').value = '';
    notify(result.message || 'Настройки сохранены.', 'success');
    await loadSettings(); await loadDashboard();
  } catch (err) { notify(`Не удалось сохранить настройки: ${err.message}`, 'error', 0); }
  finally { setBusy(false); }
}
async function createProject(event) {
  event.preventDefault();
  const name = $('#project-name').value.trim();
  const brief = $('#project-brief').value.trim();
  const file = $('#project-file').files[0];
  if (!brief && !file) { notify('Введите описание или прикрепите документ.', 'error'); return; }
  const data = new FormData();
  data.append('name', name); data.append('brief', brief); data.append('supplemental', $('#project-supplemental').value.trim());
  if (file) data.append('uploaded', file, file.name);
  $('#create-submit').disabled = true; $('#create-submit').textContent = 'Создаём проект…';
  setBusy(true, 'Создаём проект', 'Сохраняем исходные материалы и Git-рабочую директорию. AI-анализ начнётся только после отдельного действия.');
  try {
    const result = await api('/api/projects', { method: 'POST', body: data });
    notify(`Проект «${result.name}» создан. ${result.upload?.error || result.message}`, result.upload?.error ? 'info' : 'success', 10000);
    $('#create-form').reset(); $('#selected-file').classList.add('hidden');
    await openProject(result.project_id);
  } catch (err) { notify(`Не удалось создать проект: ${err.message}`, 'error', 0); }
  finally { setBusy(false); $('#create-submit').disabled = false; $('#create-submit').innerHTML = 'Создать проект <span>→</span>'; }
}
async function projectAction(action) {
  const id = state.projectId;
  if (!id) return;
  try {
    if (action === 'analyze') {
      const proceed = window.confirm(state.freeOnly ? 'AI CEO подберёт профиль задачи (auto/fast, auto/coding или auto/smart). Разрешены только строгие бесплатные маршруты; если квоты нет, запрос завершится ошибкой. Запустить анализ?' : 'AI CEO выполнит минимум два запроса к AI-шлюзу. Это может стоить денег в рамках настроенного бюджета. Запустить анализ?');
      if (!proceed) return;
      await api(`/api/projects/${encodeURIComponent(id)}/analyze`, { method: 'POST', body: {} });
      notify('Анализ AI CEO запущен. Статусы обновляются в фоне.', 'success');
    } else if (action === 'save-requirements') {
      const result = await api(`/api/projects/${encodeURIComponent(id)}/requirements`, { method: 'PUT', body: { requirements_text: $('#requirements-text').value } });
      notify(result.message, 'success');
    } else if (action === 'rebuild-plan') {
      if (!window.confirm(state.freeOnly ? 'Перестроить план с выбором CEO профиля по сложности задачи? Нужен freeAccessPolicy=strict; без бесплатной квоты запрос завершится ошибкой.' : 'Перестроить план на основе сохранённого ТЗ? Это может тарифицироваться провайдером.')) return;
      await api(`/api/projects/${encodeURIComponent(id)}/plan`, { method: 'POST', body: {} });
      notify('Перестроение плана запущено в фоне.', 'success');
    } else if (action === 'approve-plan') {
      if (!window.confirm('Утвердить этот план и создать задачи в базе ADC? После создания задачи и их история не будут перезаписываться изменением ТЗ.')) return;
      const result = await api(`/api/projects/${encodeURIComponent(id)}/approve-plan`, { method: 'POST', body: { by: 'operator', confirm: true } });
      notify(result.message, 'success');
    } else if (action === 'run') {
      if (!window.confirm('Запустить разрешённые задачи через OpenCode? Используется бюджет на модель; задачи со средним и высоким риском без отдельного одобрения останутся заблокированными.')) return;
      const result = await api(`/api/projects/${encodeURIComponent(id)}/run`, { method: 'POST', body: {} });
      notify(result.message, 'success');
    } else if (action === 'stop') {
      if (!window.confirm('Запросить безопасную остановку после текущей задачи? Уже выполняемый вызов OpenCode не будет принудительно убит и может продолжаться до тайм-аута.')) return;
      const result = await api(`/api/projects/${encodeURIComponent(id)}/stop`, { method: 'POST', body: {} });
      notify(result.message, 'info');
    } else if (action === 'recover') {
      const warning = 'Восстановление пометит устаревшие running-задачи как прерванные и сохранит неизвестные бюджетные резервы. Выполняйте только если все процессы ADC этого проекта остановлены. Продолжить?';
      if (!window.confirm(warning)) return;
      const result = await api(`/api/projects/${encodeURIComponent(id)}/recover`, { method: 'POST', body: { confirm: true, by: 'operator', older_than_minutes: 5 } });
      notify(result.message, 'success', 10000);
    }
    await loadProjectDetail();
  } catch (err) { notify(`Операция не выполнена: ${err.message}`, 'error', 0); }
}
async function decideApproval(id, approved) {
  const verb = approved ? 'одобрить' : 'отклонить';
  if (!window.confirm(`Вы уверены, что хотите ${verb} это действие?`)) return;
  try {
    await api(`/api/projects/${encodeURIComponent(state.projectId)}/approvals/${encodeURIComponent(id)}`, { method: 'POST', body: { approve: approved, by: 'operator' } });
    notify(approved ? 'Согласование записано.' : 'Отклонение записано.', 'success');
    await loadProjectDetail();
  } catch (err) { notify(`Не удалось сохранить решение: ${err.message}`, 'error'); }
}

$$('[data-nav]').forEach(el => el.addEventListener('click', () => nav(el.dataset.nav)));
$('#refresh-all').addEventListener('click', async () => {
  if (state.view === 'project-detail') await loadProjectDetail();
  else if (state.view === 'settings') await loadSettings();
  else if (state.view === 'projects') await loadProjects();
  else await loadDashboard();
  notify('Данные обновлены.', 'success', 2500);
});
$('#create-form').addEventListener('submit', createProject);
$('#settings-form').addEventListener('submit', saveSettings);
$('#router-provider').addEventListener('change', () => {
  const provider = $('#router-provider').value;
  const current = $('#gateway-base-url').value.trim();
  if (provider === 'omniroute' && (!current || current === 'https://openrouter.ai/api/v1')) $('#gateway-base-url').value = 'http://127.0.0.1:20128/v1';
  if (provider === 'openrouter' && current === 'http://127.0.0.1:20128/v1') $('#gateway-base-url').value = 'https://openrouter.ai/api/v1';
  $('#api-key').placeholder = provider === 'omniroute' ? 'Вставьте ключ из панели OmniRoute' : 'Вставьте ключ OpenRouter';
  $('#model-id-hint').textContent = provider === 'omniroute' ? 'CEO выбирает безопасный профиль по сложности: auto/fast, auto/coding или auto/smart. В OmniRoute должна быть включена политика freeAccessPolicy=strict.' : 'CEO назначает каждой задаче модель из каталога с ценой и поддержкой tools.';
});
$('#test-connection').addEventListener('click', testConnection);
$('#load-models').addEventListener('click', loadModels);
$('#back-projects').addEventListener('click', () => nav('projects'));
$('#project-file').addEventListener('change', () => {
  const file = $('#project-file').files[0];
  if (!file) { $('#selected-file').classList.add('hidden'); return; }
  $('#selected-file').classList.remove('hidden');
  $('#selected-file').innerHTML = `<span><strong>${esc(file.name)}</strong><small>${fmtBytes(file.size)} · Будет отправлен для безопасной обработки</small></span><button type="button" id="remove-selected-file">Убрать</button>`;
  $('#remove-selected-file').addEventListener('click', () => { $('#project-file').value = ''; $('#selected-file').classList.add('hidden'); });
});
const uploadZone = $('#upload-zone');
['dragenter','dragover'].forEach(ev => uploadZone.addEventListener(ev, e => { e.preventDefault(); uploadZone.classList.add('dragover'); }));
['dragleave','drop'].forEach(ev => uploadZone.addEventListener(ev, e => { e.preventDefault(); uploadZone.classList.remove('dragover'); }));
uploadZone.addEventListener('drop', e => { const file = e.dataTransfer.files?.[0]; if (!file) return; const input = $('#project-file'); const transfer = new DataTransfer(); transfer.items.add(file); input.files = transfer.files; input.dispatchEvent(new Event('change')); });
$('#save-requirements').addEventListener('click', () => projectAction('save-requirements'));
$('#rebuild-plan').addEventListener('click', () => projectAction('rebuild-plan'));
$('#detail-actions').addEventListener('click', e => { const b = e.target.closest('[data-project-action]'); if (b) projectAction(b.dataset.projectAction); });
$('#plan-actions').addEventListener('click', e => { const b = e.target.closest('[data-project-action]'); if (b) projectAction(b.dataset.projectAction); });
$('#approval-list').addEventListener('click', e => { const b = e.target.closest('[data-approval]'); if (b) decideApproval(b.dataset.approval, b.dataset.approve === 'true'); });
$$('.detail-tab').forEach(el => el.addEventListener('click', () => switchDetailTab(el.dataset.detailTab)));
document.body.addEventListener('click', e => {
  const b = e.target.closest('[data-open-project]');
  if (b) openProject(b.dataset.openProject);
});
window.addEventListener('beforeunload', () => { if (state.detailTimer) clearInterval(state.detailTimer); });

nav('dashboard');
```
