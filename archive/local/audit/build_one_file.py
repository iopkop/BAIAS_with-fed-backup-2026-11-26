"""Собирает единый файл оценки из итогового отчёта и четырёх детальных аудитов."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "audit"

HEAD = """# BAIAS v1.0 DeepSeek Edition — ПОЛНАЯ ОЦЕНКА В ОДНОМ ФАЙЛЕ

> **Единый сводный документ.** Собран 5 ноября 2026 из итогового отчёта и четырёх детальных аудитов
> (`CODE_AUDIT.md`, `SECURITY_AUDIT.md`, `TEST_AUDIT.md`, `DOCS_AUDIT.md`), которые лежат рядом в `audit/`.
> Аудит проводила команда AgentTeams `baias-deepseek-audit`: капитан + 4 аудитора.
> Объект: `~/Загрузки/BAIAS_v1.0_DeepSeek_Edition.zip`, sha256 `44af61a5…4475add6c`, `unzip -t` OK.

## Итоговая оценка

| | |
|---|---|
| **Общий балл** | **5,1 / 10** |
| **Вердикт** | Блокеры: публиковать нельзя — технически крепкая библиотека-заготовка, продукт не собран |
| Блокеров (blocker) | **2** |
| High | **5** |
| Medium / Low | 9 / 7 (по безопасности — 9 medium / 7 low / 1 info) |
| Сильные стороны | 188 тестов проходят; 0 `shell=True`/`os.system`/`eval`/`exec`; изоляция ключей; fail-closed бюджета |
| Срок до публикуемого состояния | ≈ 9–12 дней работы одного разработчика (P0+P1) |

### Оценка по шести осям

| # | Ось | Вес | Балл |
|---|---|---:|---:|
| 1 | Архитектура | 20 % | 5 |
| 2 | Корректность | 20 % | 5 |
| 3 | Безопасность | 20 % | 6,5 |
| 4 | Тесты и воспроизводимость | 15 % | 7 |
| 5 | Документация | 10 % | 4 |
| 6 | Готовность к продукту | 15 % | 2,5 |
| | **Итого** | 100 % | **5,1** |

### Как читать этот файл

| Раздел | Что внутри |
|---|---|
| 1 | Что это за сборка и как её проверяли |
| 2 | Вердикт и ТОП-10 находок (все уровни severity) |
| 3 | Что реально работает — с доказательствами запуском |
| 4 | Что заявлено, но не реализовано (сверка с ТЗ v1.3) |
| 5 | План исправлений P0/P1/P2 с оценкой усилий |
| 6 | Детальный аудит кода (полный текст) |
| 7 | Детальный аудит безопасности (полный текст, 19 находок) |
| 8 | Детальный аудит тестов и воспроизводимости (полный текст) |
| 9 | Детальный аудит документации (полный текст) |
| 10 | Ограничения и методика аудита |

---

"""

STUBS = {
    6: ("Детальный аудит кода (полный текст)", "CODE_AUDIT.md", "_raw/code-audit-body.txt"),
    7: ("Детальный аудит безопасности (полный текст)", "SECURITY_AUDIT.md", None),
    8: ("Детальный аудит тестов и воспроизводимости (полный текст)", "TEST_AUDIT.md", None),
    9: ("Детальный аудит документации (полный текст)", "DOCS_AUDIT.md", None),
}


def strip_note(txt: str) -> str:
    lines = txt.splitlines()
    if lines and ("нет write" in lines[0] or "ВАЖНО" in lines[0]):
        lines = lines[1:]
        while lines and not lines[0].strip():
            lines = lines[1:]
    return "\n".join(lines).strip()


def demote(txt: str) -> str:
    """Сдвигает заголовки ## / ### / #### на один уровень вниз, не трогая код."""
    out, in_fence = [], False
    for line in txt.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            out.append(line)
            continue
        m = re.match(r"^(#{2,4}) ", line)
        if not in_fence and m:
            out.append("#" + line)
        else:
            out.append(line)
    return "\n".join(out)


def main() -> None:
    main_txt = (ROOT / "BAIAS_AUDIT_REPORT.md").read_text(encoding="utf-8")

    i = main_txt.find("## 4. ТОП-10 находок")
    j = main_txt.find("## 8. Ограничения самого аудита")
    assert i != -1 and j != -1, "маркеры разделов не найдены"
    mid = main_txt[i:j].rstrip()
    mid = mid.replace("## 4. ТОП-10 находок", "### ТОП-10 находок")
    mid = mid.replace("## 5. Что реально работает", "## 3. Что реально работает")
    mid = mid.replace("## 6. Что заявлено", "## 4. Что заявлено")
    mid = mid.replace("## 7. План исправлений", "## 5. План исправлений")

    tail = main_txt[j:].rstrip()
    tail = tail.replace("## 8. Ограничения самого аудита", "# 10. Ограничения и методика аудита")

    chunks = []
    for num, (title, fname, override) in STUBS.items():
        path = (A / override) if override else (A / fname)
        body = strip_note(path.read_text(encoding="utf-8"))
        body = demote(body)
        # внутренний титул детального отчёта не должен быть H1
        if body.startswith("# "):
            body = "#### " + body[2:]
        chunks.append(f"# {num}. {title}\n\n{body.strip()}")

    details = "\n\n---\n\n".join(chunks)

    artifacts = """

---

## Артефакты

| Путь | Что |
|---|---|
| `BAIAS_AUDIT_REPORT.md` (корень проекта) | исходный сводный отчёт (разделы 1–8) |
| `audit/CODE_AUDIT.md` | аудит кода — в этом файле раздел 6 |
| `audit/SECURITY_AUDIT.md` | аудит безопасности, 19 находок — раздел 7 |
| `audit/TEST_AUDIT.md` | аудит тестов, реальные прогоны — раздел 8 |
| `audit/DOCS_AUDIT.md` | аудит документации — раздел 9 |
| `audit/_raw/` | сырые доказательства: `pytest-run.txt`, `pytest_offline.txt`, `compileall.txt`, `security-evidence.txt`, `env-secrets.txt`, `config-diff.txt`, `wc-lines.txt`, `CAPTAIN-FACTS.md` и др. |
| `audit/baias-deepseek/BAIAS_v1.0_DeepSeek_Edition/` | распакованная сборка, на которой выполнялся аудит |
"""

    text = HEAD + mid + "\n\n---\n\n" + details + "\n\n---\n\n" + tail + artifacts
    (ROOT / "ОЦЕНКА_BAIAS_ONE_FILE.md").write_text(text, encoding="utf-8")
    print("ok:", len(text.splitlines()), "lines")


if __name__ == "__main__":
    main()
