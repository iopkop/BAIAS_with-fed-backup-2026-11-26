---
project: "ADC-current"
file: "src/ai_dev_company/web/index.html"
lang: "html"
size: 23892
lines: 134
mtime: "2026-10-29T21:46:44.558Z"
sha256: 0e23fa95e130da82
tags:
  - project/ADC-current
  - lang/html
generated: true
---
# src/ai_dev_company/web/index.html

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `src/ai_dev_company/web/index.html`

```html
<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <title>AI Dev Company — панель управления</title>
  <link rel="stylesheet" href="/static/app.css">
  <script src="/static/app.js" defer></script>
</head>
<body>
  <div class="app-shell">
    <aside class="sidebar">
      <a class="brand" href="#dashboard" aria-label="ADC — главная">
        <span class="brand-mark">A<span>·</span></span>
        <span><strong>ADC</strong><small>AI Dev Company</small></span>
      </a>
      <div class="side-caption">РАБОЧЕЕ ПРОСТРАНСТВО</div>
      <nav class="side-nav" aria-label="Главная навигация">
        <button class="nav-item active" data-nav="dashboard"><span class="nav-icon">▦</span>Главная панель</button>
        <button class="nav-item" data-nav="projects"><span class="nav-icon">▤</span>Проекты</button>
        <button class="nav-item primary-nav" data-nav="create"><span class="nav-icon">＋</span>Новый проект</button>
      </nav>
      <div class="sidebar-bottom">
        <div class="mini-status"><span class="pulse" id="sidebar-pulse"></span><div><strong id="sidebar-state">Состояние не проверено</strong><small id="sidebar-substate">Локальная панель ADC</small></div></div>
        <button class="nav-item" data-nav="settings"><span class="nav-icon">⚙</span>Настройки</button>
        <div class="sidebar-foot">Локальная система управления AI-разработкой</div>
      </div>
    </aside>

    <main class="main-area">
      <header class="topbar">
        <div class="mobile-brand"><span class="brand-mark">A<span>·</span></span><strong>ADC</strong></div>
        <div class="breadcrumb"><span class="crumb-muted">ADC</span><span class="crumb-sep">/</span><span id="page-title">Главная панель</span></div>
        <div class="top-actions"><span class="local-badge"><span class="dot"></span>Локальный режим</span><button id="refresh-all" class="icon-button" title="Обновить данные" aria-label="Обновить данные">↻</button></div>
      </header>

      <div id="notice-area" class="notice-area" aria-live="polite"></div>

      <section class="view active" id="view-dashboard">
        <div class="page-heading"><div><div class="eyebrow">ОБЗОР СИСТЕМЫ</div><h1>Добро пожаловать в ADC</h1><p>Управляйте AI-командой, проверяйте планы и наблюдайте за реальным выполнением задач.</p></div><button class="btn btn-primary" data-nav="create">＋ Создать проект</button></div>
        <div class="status-strip" id="system-status"><div class="status-strip-item"><span class="status-dot gray"></span><div><small>AI-шлюз</small><strong>Проверяем состояние…</strong></div></div><div class="status-strip-item"><span class="status-dot gray"></span><div><small>OpenCode</small><strong>Проверяем состояние…</strong></div></div><div class="status-strip-item"><span class="status-dot gray"></span><div><small>Оркестратор</small><strong>Загрузка…</strong></div></div></div>
        <div class="metric-grid" id="metrics-grid">
          <article class="metric-card"><div class="metric-label">Проекты</div><div class="metric-number">—</div><div class="metric-note">Из сохранённой базы ADC</div></article>
          <article class="metric-card"><div class="metric-label">Задачи в работе</div><div class="metric-number">—</div><div class="metric-note">Текущие статусы оркестратора</div></article>
          <article class="metric-card"><div class="metric-label">Учтённые расходы</div><div class="metric-number">—</div><div class="metric-note">Расходы и резервы из SQLite</div></article>
          <article class="metric-card"><div class="metric-label">Ошибки</div><div class="metric-number">—</div><div class="metric-note">Последние события уровня error</div></article>
        </div>
        <div class="content-grid two-columns">
          <section class="panel"><div class="panel-heading"><div><h2>Проекты</h2><p>Сохранённые проекты ADC</p></div><button class="btn btn-quiet btn-small" data-nav="projects">Все проекты →</button></div><div id="dashboard-projects" class="project-list empty-loading">Загружаем сохранённые проекты…</div></section>
          <section class="panel"><div class="panel-heading"><div><h2>Последние события</h2><p>Фактический журнал оркестратора</p></div></div><div id="dashboard-events" class="event-list empty-loading">Загрузка журнала…</div></section>
        </div>
        <section class="panel budget-panel"><div class="panel-heading"><div><h2>Бюджет AI</h2><p>Учитываются подтверждённые расходы и незакрытые резервы</p></div><button class="btn btn-quiet btn-small" data-nav="settings">Настроить лимиты →</button></div><div id="dashboard-budget" class="budget-content"><span class="muted">Нет данных</span></div></section>
      </section>

      <section class="view" id="view-projects">
        <div class="page-heading"><div><div class="eyebrow">РАБОЧЕЕ ПРОСТРАНСТВО</div><h1>Проекты</h1><p>ТЗ, планы, задачи и результаты, сохранённые в ADC.</p></div><button class="btn btn-primary" data-nav="create">＋ Новый проект</button></div>
        <section class="panel"><div id="projects-list" class="project-list empty-loading">Загрузка проектов…</div></section>
      </section>

      <section class="view" id="view-create">
        <div class="page-heading"><div><div class="eyebrow">НОВАЯ РАЗРАБОТКА</div><h1>Создать проект</h1><p>Опишите продукт обычным языком. ADC сохранит входные материалы и подготовит их к анализу AI CEO.</p></div></div>
        <div class="create-layout">
          <form class="panel create-form" id="create-form">
            <div class="form-section-title"><span class="step-number">01</span><div><h2>Основная информация</h2><p>Название и идея будущего продукта</p></div></div>
            <label class="field-label" for="project-name">Название проекта <span class="required">*</span></label>
            <input id="project-name" name="name" type="text" maxlength="100" required placeholder="Например, inventory-api">
            <label class="field-label" for="project-brief">Опишите, что нужно разработать <span class="required">*</span></label>
            <textarea id="project-brief" name="brief" rows="6" maxlength="60000" placeholder="Какую проблему решает продукт? Кто будет им пользоваться? Какие основные функции нужны?" ></textarea>
            <div class="field-hint">Можно оставить описание пустым, если загружаете документ с извлекаемым текстом. Максимум 60 000 символов.</div>
            <label class="field-label" for="project-supplemental">Дополнительные требования и ограничения</label>
            <textarea id="project-supplemental" name="supplemental" rows="3" maxlength="20000" placeholder="Стек, ограничения, безопасность, критерии приёмки…"></textarea>
            <div class="form-divider"></div>
            <div class="form-section-title"><span class="step-number">02</span><div><h2>Техническое задание</h2><p>PDF с текстовым слоем, TXT или Markdown</p></div></div>
            <label class="upload-zone" for="project-file" id="upload-zone"><span class="upload-symbol">↥</span><strong>Перетащите файл сюда или нажмите для выбора</strong><small>PDF, TXT, MD · до 20 МБ</small><input id="project-file" name="file" type="file" accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown"></label>
            <div id="selected-file" class="selected-file hidden"></div>
            <div class="notice notice-info"><strong>Важно о PDF</strong><span>ADC извлекает текстовый слой. Сканированные страницы требуют OCR, который пока не настроен. Таблицы, схемы и изображения не считаются проанализированными автоматически.</span></div>
            <div class="notice notice-neutral"><strong>Бюджет</strong><span>Проектного отдельного лимита пока нет. Будут действовать общие дневной и месячный лимиты в настройках ADC.</span></div>
            <div class="form-actions"><button type="button" class="btn btn-secondary" data-nav="projects">Отмена</button><button type="submit" class="btn btn-primary" id="create-submit">Создать проект <span>→</span></button></div>
          </form>
          <aside class="create-aside">
            <div class="panel step-panel"><div class="aside-icon">✦</div><h3>Что будет дальше?</h3><ol class="workflow-steps"><li><span>1</span><div><strong>Сохранение материалов</strong><small>ADC создаст изолированную рабочую директорию и Git-репозиторий.</small></div></li><li><span>2</span><div><strong>AI CEO анализирует ТЗ</strong><small>Сформирует структурированные требования и план. Запросы модели могут быть платными.</small></div></li><li><span>3</span><div><strong>Ты проверяешь план</strong><small>До твоего утверждения задачи не передаются на исполнение.</small></div></li><li><span>4</span><div><strong>Команда разрабатывает</strong><small>OpenCode запускается через настроенный executor, статусы и ошибки сохраняются.</small></div></li></ol></div>
            <div class="panel safe-panel"><span class="safe-icon">◈</span><div><strong>Контроль остаётся у тебя</strong><p>Опасные задачи требуют отдельных согласований. Отправка сообщений, платежи и production-публикация не запускаются автоматически этим GUI.</p></div></div>
          </aside>
        </div>
      </section>

      <section class="view" id="view-settings">
        <div class="page-heading"><div><div class="eyebrow">КОНФИГУРАЦИЯ</div><h1>Настройки ADC</h1><p>Настройте модель, бюджет и исполнитель. Секреты не возвращаются браузеру и не отображаются открытым текстом.</p></div></div>
        <form class="settings-layout" id="settings-form">
          <section class="panel settings-panel"><div class="panel-heading"><div><h2>AI-шлюз</h2><p>Подключение AI CEO и специализированных агентов</p></div><span id="settings-key-badge" class="status-pill neutral">Загрузка…</span></div>
            <label class="field-label" for="router-provider">Провайдер</label><select id="router-provider"><option value="omniroute">OmniRoute — только строгие бесплатные квоты</option><option value="openrouter">OpenRouter — модели с тарификацией по API</option></select>
            <label class="field-label" for="gateway-base-url">Адрес API шлюза</label><input id="gateway-base-url" type="url" maxlength="500" placeholder="http://127.0.0.1:20128/v1">
            <div class="field-hint">Для OmniRoute нужен адрес сервера OmniRoute и API-ключ из его панели. CEO выбирает профиль по задаче: auto/fast для рутинной, auto/coding для обычной разработки, auto/smart для сложной. OmniRoute использует только строгие бесплатные квоты (freeAccessPolicy=strict); если бесплатный маршрут или квота недоступны, запрос завершится ошибкой.</div>
            <label class="field-label" for="api-key">API-ключ шлюза</label><input id="api-key" name="api_key" type="password" autocomplete="new-password" placeholder="Вставьте ключ из панели OmniRoute">
            <div class="field-hint" id="api-key-hint">Ключ не показывается после сохранения. Он хранится в .env с правами 0600.</div>
            <div class="inline-actions"><button type="button" class="btn btn-secondary" id="test-connection">Проверить подключение</button><button type="button" class="btn btn-quiet" id="load-models">Загрузить модели</button></div>
            <label class="field-label" for="model-id">Модель по умолчанию для OpenCode</label><select id="model-id" name="model_id"><option value="">Сначала загрузите модели</option></select><div class="field-hint" id="model-id-hint">Это профиль по умолчанию для OpenCode. CEO отдельно выбирает для каждой задачи auto/fast, auto/coding или auto/smart; платные маршруты запрещены.</div>
            <label class="field-label" for="model-routes">Маршруты моделей для ролей (JSON)</label><textarea id="model-routes" name="model_routes_json" rows="7" spellcheck="false" placeholder='{"default":["provider/model-id"],"ceo":["provider/model-id"],"reviewer":["provider/reviewer-model"]}'></textarea><div class="field-hint">Для OmniRoute маршруты CEO и задач ограничены безопасными профилями auto/fast, auto/coding и auto/smart. CEO подбирает профиль каждой задаче; OmniRoute выбирает фактическую бесплатную модель.</div>
            <div id="connection-result" class="inline-result" aria-live="polite">Подключение: не проверено</div>
          </section>
          <section class="panel settings-panel"><div class="panel-heading"><div><h2>Бюджет и исполнение</h2><p>Локальные ограничения — дополнительная защита, не замена лимитам провайдера</p></div></div>
            <div class="field-grid"><div><label class="field-label" for="monthly-budget">Месячный лимит, USD</label><input id="monthly-budget" type="number" min="0.01" step="0.01" required></div><div><label class="field-label" for="daily-budget">Дневной лимит, USD</label><input id="daily-budget" type="number" min="0.01" step="0.01" required></div></div>
            <label class="check-row"><input id="opencode-enabled" type="checkbox"><span><strong>Включить OpenCode executor</strong><small>Фактическая готовность дополнительно зависит от Docker и собранного образа.</small></span></label>
            <div class="field-grid"><div><label class="field-label" for="opencode-mode">Режим исполнения</label><select id="opencode-mode"><option value="docker">Docker (рекомендуется)</option><option value="host">Host (без изоляции, опаснее)</option></select></div><div><label class="field-label" for="opencode-timeout">Тайм-аут задачи, сек.</label><input id="opencode-timeout" type="number" min="30" max="7200" step="30"></div></div>
            <label class="field-label" for="opencode-command">Команда OpenCode</label><input id="opencode-command" type="text" maxlength="300" placeholder="opencode">
            <label class="field-label" for="workspace-dir">Рабочая директория проектов (абсолютный путь)</label><input id="workspace-dir" type="text" required><div class="field-hint">Изменение влияет на новые проекты. Существующие проекты сохраняют прежние пути; проверьте их перед сменой рабочей директории.</div>
            <label class="field-label" for="parallel-agents">Максимум параллельных агентов</label><input id="parallel-agents" type="number" min="1" max="8" step="1">
          </section>
          <div class="settings-footer"><div class="notice notice-neutral"><strong>Секреты</strong><span>Не вставляйте ключи в описание проекта. Для удалённого доступа настройте ADC_GUI_PASSWORD и запускайте сервер с паролем.</span></div><button class="btn btn-primary" id="save-settings" type="submit">Сохранить настройки</button></div>
        </form>
      </section>

      <section class="view" id="view-project-detail">
        <div class="project-detail-heading"><button class="back-link" id="back-projects">← Все проекты</button><div class="project-title-row"><div><div class="eyebrow" id="detail-eyebrow">ПРОЕКТ</div><h1 id="detail-name">Загрузка проекта…</h1><p id="detail-description">Состояние проекта из сохранённой базы ADC.</p></div><span class="status-pill neutral" id="detail-status">Загрузка…</span></div>
          <div class="detail-actions" id="detail-actions"></div>
        </div>
        <div class="detail-status-grid" id="detail-status-grid"></div>
        <div class="detail-tabs" role="tablist"><button class="detail-tab active" data-detail-tab="requirements">Требования и план</button><button class="detail-tab" data-detail-tab="tasks">Задачи</button><button class="detail-tab" data-detail-tab="approvals">Согласования</button><button class="detail-tab" data-detail-tab="events">Журнал</button><button class="detail-tab" data-detail-tab="files">Файлы</button></div>
        <div class="detail-tab-body active" id="detail-tab-requirements"><div class="content-grid two-columns detail-two"><section class="panel"><div class="panel-heading"><div><h2>Техническое задание AI CEO</h2><p>Проверьте и отредактируйте до утверждения плана</p></div><span id="spec-meta" class="muted small-text"></span></div><textarea id="requirements-text" class="requirements-editor" rows="22" placeholder="Здесь появится текст ТЗ после анализа AI CEO. Можно отредактировать его до утверждения плана."></textarea><div class="editor-actions"><button class="btn btn-secondary btn-small" id="save-requirements">Сохранить изменения</button><button class="btn btn-quiet btn-small" id="rebuild-plan">Перестроить план</button></div><div id="upload-status-card"></div></section><section class="panel"><div class="panel-heading"><div><h2>План разработки</h2><p>Задачи, зависимости и критерии приёмки</p></div></div><div id="plan-summary" class="plan-summary muted">План ещё не построен. Запустите анализ AI CEO.</div><div id="plan-tasks" class="plan-task-list"></div><div id="plan-actions" class="plan-actions"></div></section></div><div class="notice notice-neutral detail-note"><strong>Дополнительные указания</strong><span>Диалог с уже запущенной командой и безопасное изменение утверждённого плана пока не реализованы. После создания задач требования не перезаписываются задним числом; для нового объёма работ требуется отдельный change-request workflow.</span></div></div>
        <div class="detail-tab-body" id="detail-tab-tasks"><section class="panel"><div class="panel-heading"><div><h2>Задачи проекта</h2><p>Статусы из Python-оркестратора; обновляются автоматически во время выполнения</p></div><span class="muted small-text" id="task-counter"></span></div><div id="task-list" class="task-table-wrap"></div></section><section class="panel"><div class="panel-heading"><div><h2>Выполнения агентов</h2><p>Фактические запуски и доступные сведения о стоимости</p></div></div><div id="agent-runs" class="event-list"></div></section></div>
        <div class="detail-tab-body" id="detail-tab-approvals"><section class="panel"><div class="panel-heading"><div><h2>Требующие подтверждения действия</h2><p>Утверждение плана не отменяет отдельные согласования рискованных задач</p></div></div><div id="approval-list" class="approval-list"></div></section></div>
        <div class="detail-tab-body" id="detail-tab-events"><section class="panel"><div class="panel-heading"><div><h2>Журнал проекта</h2><p>Сохранённые события и ошибки оркестратора</p></div></div><div id="project-events" class="event-list"></div></section></div>
        <div class="detail-tab-body" id="detail-tab-files"><section class="panel"><div class="panel-heading"><div><h2>Файлы проекта</h2><p>Доступны только обычные файлы внутри рабочей директории; скрытые и секретные пути исключены</p></div></div><div id="project-files" class="file-list"></div></section></div>
      </section>

      <footer class="app-footer"><span>AI Dev Company</span><span>Статусы и расходы отображаются только из сохранённых данных ADC. Неизвестные данные не подменяются фиктивными значениями.</span></footer>
    </main>
  </div>
  <div id="busy-overlay" class="busy-overlay hidden"><div class="busy-card"><span class="spinner"></span><strong id="busy-title">Выполняется операция…</strong><p id="busy-message">Длительные задачи выполняются в фоне.</p></div></div>
  <dialog id="confirm-dialog" class="confirm-dialog"><form method="dialog"><div class="dialog-icon">!</div><h2 id="confirm-title">Подтвердите действие</h2><p id="confirm-message"></p><div class="dialog-actions"><button class="btn btn-secondary" value="cancel">Отмена</button><button class="btn btn-primary" id="confirm-yes" value="confirm">Подтвердить</button></div></form></dialog>
</body>
</html>
```
