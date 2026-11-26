# Архитектура MVP

Поток: регистрация проекта → создание плана → запросы согласования для задач среднего риска → будущий исполнитель → тестирование и аудит.

Компоненты: CLI, CompanyService, Planner, Approval Manager, Budget Controller, SQLite и opt-in OpenCode Adapter.

Ограничения: CEO/LLM и Model Router ещё не подключены; PDF/DOCX не парсятся; расходы не синхронизированы с провайдером; approval registry не является системной песочницей. Перед production требуются PostgreSQL, аутентификация, миграции, контейнерная изоляция исполнителей и end-to-end проверка разрешений.