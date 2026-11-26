---
project: "ADC-current"
file: "src/ai_dev_company/cli.py"
lang: "python"
size: 51346
lines: 811
mtime: "2026-10-29T21:13:00.669Z"
sha256: 9461e605db53626e
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# src/ai_dev_company/cli.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `src/ai_dev_company/cli.py`

```python
import argparse
import getpass
import json
import math
import os
import shutil
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from .agents import AgentRegistry
from .ai_planner import AICEOPlanner, PlanValidationError
from .approvals import decide_approval
from .backup import backup_database, restore_database
from .budget import BudgetController
from .config import Settings
from .db import Database
from .leads import ICP, LeadService, classify_reply
from .opencode import OpenCodeAdapter
from .orchestrator import TaskOrchestrator
from .router import OpenRouterClient
from .service import CompanyService
from .recovery import recover_interrupted_work


def _json(value):
    print(json.dumps(value, ensure_ascii=False, indent=2, default=str))


def _create_runtime(settings):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.workspace_dir.mkdir(parents=True, exist_ok=True)
    db = Database(settings.data_dir / "adc.sqlite3")
    budget = BudgetController(db, settings.monthly_budget_usd, settings.budget_warn_percent,
                              settings.budget_pause_percent, settings.daily_budget_usd)
    service = CompanyService(db, settings.workspace_dir)
    router = OpenRouterClient(enabled=settings.openrouter_enabled, api_key=settings.openrouter_api_key,
                              base_url=settings.openrouter_base_url, routes_json=settings.model_routes_json,
                              budget=budget, max_output_tokens=settings.max_request_tokens,
                              provider=settings.router_provider, free_only=settings.free_only)
    opencode = OpenCodeAdapter(
        settings.opencode_enabled, settings.opencode_command, settings.opencode_timeout_seconds,
        mode=settings.opencode_mode, image=settings.opencode_image,
        api_key=settings.openrouter_api_key, default_model=settings.opencode_model,
        openrouter_base_url=settings.openrouter_base_url,
        router_provider=settings.router_provider, free_only=settings.free_only,
    )
    orchestrator = TaskOrchestrator(db, settings.workspace_dir, settings, budget, opencode, router)
    return db, budget, service, router, orchestrator



def _write_env_settings(path: Path, values: dict[str, str]) -> None:
    """Update selected .env keys without logging secrets or discarding unrelated settings."""
    path = path.expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    pending = dict(values)
    output = []
    for line in existing:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in pending:
                output.append(f"{key}={pending.pop(key)}")
                continue
        output.append(line)
    if output and output[-1].strip():
        output.append("")
    for key, value in pending.items():
        output.append(f"{key}={value}")
    path.write_text("\n".join(output).rstrip() + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _build_executor_image(context: Path) -> dict:
    docker = shutil.which("docker")
    dockerfile = context / "Dockerfile.executor"
    if not docker:
        raise RuntimeError("Docker CLI is not installed")
    if not dockerfile.is_file():
        raise RuntimeError(f"{dockerfile} not found; run this command from the AI Dev Company source directory")
    result = subprocess.run([docker, "build", "--file", str(dockerfile), "--tag",
                             "ai-dev-company-opencode:latest", str(context.resolve())],
                            text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"Docker executor image build failed with exit code {result.returncode}")
    return {"image": "ai-dev-company-opencode:latest", "built": True}


def _eligible_coding_models(values: list[dict]) -> list[dict]:
    """Only allow models with finite non-negative published prices and explicit tool support."""
    eligible = []
    for row in values:
        if not isinstance(row, dict) or not row.get("supports_tools"):
            continue
        try:
            prompt = float(row["prompt_price_per_token"])
            completion = float(row["completion_price_per_token"])
        except (KeyError, TypeError, ValueError):
            continue
        if math.isfinite(prompt) and math.isfinite(completion) and prompt >= 0 and completion >= 0:
            eligible.append(row)
    return eligible


def _setup_role_routes(routes_json: str, coding_model: str, priced_model_ids: set[str]) -> dict[str, list[str]]:
    """Preserve usable role routes while pruning stale IDs and setting safe defaults."""
    try:
        parsed = json.loads(routes_json or "{}")
    except json.JSONDecodeError:
        parsed = {}
    if not isinstance(parsed, dict):
        parsed = {}
    routes: dict[str, list[str]] = {}
    for role, values in parsed.items():
        model_list = [values] if isinstance(values, str) else values
        if (isinstance(role, str) and role and isinstance(model_list, list) and model_list and
                len(model_list) <= 5 and all(isinstance(item, str) and item in priced_model_ids for item in model_list)):
            routes[role] = list(dict.fromkeys(model_list))
    routes["default"] = [coding_model]
    routes.setdefault("ceo", routes["default"][:])
    return routes


def _setup_command(args) -> int:
    env_path = Path(".env").resolve()
    key = getpass.getpass("Вставь OpenRouter API key (ввод скрыт): ").strip()
    if not key or "\n" in key or "\r" in key:
        print("Пустой или некорректный ключ. Настройки не изменены.", file=sys.stderr)
        return 2
    # Validate the key by asking for the authenticated model catalog before writing it to disk.
    settings = Settings.from_env()
    temp_settings = replace(settings, openrouter_enabled=True, openrouter_api_key=key,
                             model_routes_json="{}")
    _, _, _, router, _ = _create_runtime(temp_settings)
    try:
        # /models is a public catalogue; it does not prove that a supplied key is valid.
        # Validate with the authenticated /key endpoint before saving credentials.
        router.validate_api_key()
        values = router.available_models()
    except Exception as exc:
        print(f"OpenRouter не прошёл проверку каталога: {exc}", file=sys.stderr)
        print("Ключ не был записан в .env.", file=sys.stderr)
        return 2
    priced = _eligible_coding_models(values)
    if not priced:
        print("Каталог не вернул модели с опубликованной ценой и явной поддержкой tools. Ключ не был записан. Проверь каталог OpenRouter и повтори setup.", file=sys.stderr)
        return 2
    # OpenCode needs tool-calling for file edits and approved command execution.
    # A priced chat-only model is not safe to silently select as the coding executor.
    priced.sort(key=lambda v: (float(v["prompt_price_per_token"]) * 2000 + float(v["completion_price_per_token"]) * 1000, v["id"]))
    menu = priced[:min(20, len(priced))]
    print("\nМодели с опубликованной ценой и поддержкой tools (ориентировочно, за 1 млн токенов):")
    for index, row in enumerate(menu, 1):
        pin = float(row["prompt_price_per_token"]) * 1_000_000
        pout = float(row["completion_price_per_token"]) * 1_000_000
        print(f"{index:2}. {row['id']} — input ${pin:.4g}/M, output ${pout:.4g}/M")
    choice = input("\nНомер модели из списка или точный OpenRouter model ID: ").strip()
    selected = None
    if choice.isdigit() and 1 <= int(choice) <= len(menu):
        selected = menu[int(choice) - 1]
    else:
        selected = next((v for v in values if v["id"] == choice), None)
    if (selected is None or selected.get("prompt_price_per_token") is None or
            selected.get("completion_price_per_token") is None or not selected.get("supports_tools")):
        print("Модель не найдена, не имеет пригодной цены или не заявляет поддержку tools. Настройки не изменены.", file=sys.stderr)
        return 2
    model_id = selected["id"]
    # Preserve valid role-specific routes. The setup choice configures the coding model
    # and default/CEO routes only; it must not flatten specialist routes.
    priced_ids = {row["id"] for row in values
                  if row.get("prompt_price_per_token") is not None and row.get("completion_price_per_token") is not None}
    routes = _setup_role_routes(settings.model_routes_json, model_id, priced_ids)
    settings_values = {
        "OPENROUTER_API_KEY": key,
        "ADC_OPENROUTER_ENABLED": "true",
        "ADC_OPENROUTER_BASE_URL": "https://openrouter.ai/api/v1",
        "ADC_MODEL_ROUTES_JSON": "'" + json.dumps(routes, separators=(",", ":")) + "'",
        "ADC_OPENCODE_ENABLED": "true",
        "ADC_OPENCODE_MODE": "docker",
        "ADC_OPENCODE_IMAGE": "ai-dev-company-opencode:latest",
        "ADC_OPENCODE_MODEL": "openrouter/" + model_id,
        "ADC_MAX_REQUEST_TOKENS": "3000",
    }
    _write_env_settings(env_path, settings_values)
    print(f"Настройки сохранены в {env_path} (права ограничены текущим пользователем).")
    print(f"Модель маршрутизации: {model_id}; coding model: openrouter/{model_id}.")
    print("API key не выводился и не помещался в аргументы командной строки.")
    if not args.skip_build:
        answer = input("Собрать изоляционный Docker-образ OpenCode сейчас? [Y/n]: ").strip().lower()
        if answer not in {"n", "no", "нет"}:
            try:
                result = _build_executor_image(Path.cwd())
                _json(result)
            except Exception as exc:
                print(f"Не удалось собрать executor image: {exc}", file=sys.stderr)
                print("Ключ сохранён. Исправь Docker/сборку и выполни: adc executor-build", file=sys.stderr)
                return 1
    print("Следующий шаг: adc doctor, затем adc develop --name <project> --brief-file ./idea.md (без --yes, чтобы сначала проверить ТЗ и план)")
    return 0


def _doctor(settings, router, orchestrator, no_network: bool = False) -> int:
    checks = []
    def add(name, ok, detail):
        # None means deliberately skipped (e.g. live API check under --no-network), not failure.
        checks.append({"check": name, "ok": None if ok is None else bool(ok), "detail": detail})
    add("python_version", sys.version_info >= (3, 11), sys.version.split()[0] + " (requires >=3.11)")
    add("workspace_writable", settings.workspace_dir.is_dir() and os.access(settings.workspace_dir, os.W_OK), str(settings.workspace_dir))
    add("openrouter_enabled", settings.openrouter_enabled, "ADC_OPENROUTER_ENABLED")
    add("openrouter_key_present", bool(settings.openrouter_api_key), "key is configured" if settings.openrouter_api_key else "OPENROUTER_API_KEY is missing")
    try:
        routes = json.loads(settings.model_routes_json or "{}")
        add("ceo_model_route", isinstance(routes, dict) and bool(routes.get("ceo") or routes.get("default")), "CEO route configured" if isinstance(routes, dict) and (routes.get("ceo") or routes.get("default")) else "configure ADC_MODEL_ROUTES_JSON / run adc setup")
    except json.JSONDecodeError:
        add("ceo_model_route", False, "ADC_MODEL_ROUTES_JSON is not valid JSON")
    add("opencode_enabled", settings.opencode_enabled, "ADC_OPENCODE_ENABLED")
    add("opencode_model_configured", bool(settings.opencode_model.startswith("openrouter/")),
        settings.opencode_model if settings.opencode_model else "run adc setup to select an OpenCode model")
    add("git_cli", bool(shutil.which("git")), shutil.which("git") or "git CLI not found")
    add("docker_cli", bool(shutil.which("docker")), shutil.which("docker") or "docker CLI not found")
    image_ok = orchestrator.opencode.available()
    add("opencode_executor_image", image_ok, settings.opencode_image if image_ok else "executor image or Docker daemon is not ready")
    if no_network:
        add("openrouter_api_key_valid", None, "skipped (--no-network; key validity was not checked)")
        add("openrouter_api", None, "skipped (--no-network)")
        add("configured_models", None, "skipped (--no-network)")
        add("configured_models_priced", None, "skipped (--no-network)")
        add("opencode_model_tool_support", None, "skipped (--no-network)")
    elif settings.openrouter_enabled and settings.openrouter_api_key:
        try:
            router.validate_api_key()
        except Exception as exc:
            add("openrouter_api_key_valid", False, str(exc))
            add("openrouter_api", False, "catalogue check skipped because authenticated key validation failed")
            add("configured_models", False, "model catalogue could not be checked")
            add("configured_models_priced", False, "model catalogue could not be checked")
            add("opencode_model_tool_support", False, "model catalogue could not be checked")
        else:
            add("openrouter_api_key_valid", True, "authenticated /key endpoint accepted the configured key")
            try:
                models = router.available_models()
                add("openrouter_api", bool(models), f"model catalogue returned {len(models)} models")
                routes = json.loads(settings.model_routes_json or "{}")
                desired = set()
                for value in routes.values():
                    desired.update(value if isinstance(value, list) else [value])
                by_id = {x["id"]: x for x in models}
                missing = sorted(desired - set(by_id))
                add("configured_models", bool(desired) and not missing,
                    "all route models exist in current catalogue" if desired and not missing else
                    ("model route is empty" if not desired else "missing: " + ", ".join(missing[:5])))
                def has_valid_price(model_id):
                    row = by_id.get(model_id) or {}
                    try:
                        prompt_price = float(row["prompt_price_per_token"])
                        completion_price = float(row["completion_price_per_token"])
                    except (KeyError, TypeError, ValueError, OverflowError):
                        return False
                    return (math.isfinite(prompt_price) and math.isfinite(completion_price) and
                            prompt_price >= 0 and completion_price >= 0)
                unpriced = sorted(model_id for model_id in desired if model_id in by_id and not has_valid_price(model_id))
                add("configured_models_priced", bool(desired) and not unpriced,
                    "all route models have published input/output prices" if desired and not unpriced else
                    ("model route is empty" if not desired else "missing prices: " + ", ".join(unpriced[:5])))
                coding_model = settings.opencode_model.removeprefix("openrouter/")
                coding_entry = by_id.get(coding_model)
                tools_ok = bool(coding_entry and coding_entry.get("supports_tools"))
                add("opencode_model_tool_support", tools_ok,
                    f"{coding_model} advertises tools" if tools_ok else
                    "coding model missing or catalogue does not advertise tool-calling support")
            except Exception as exc:
                add("openrouter_api", False, str(exc))
                add("configured_models", False, "model catalogue could not be checked")
                add("configured_models_priced", False, "model catalogue could not be checked")
                add("opencode_model_tool_support", False, "model catalogue could not be checked")
    else:
        detail = "OpenRouter disabled" if not settings.openrouter_enabled else "OPENROUTER_API_KEY is missing"
        add("openrouter_api_key_valid", False, detail)
        add("openrouter_api", False, detail)
        add("configured_models", False, detail)
        add("configured_models_priced", False, detail)
        add("opencode_model_tool_support", False, detail)
    # A deliberately skipped integration check must not be silently treated as ready.
    ready = all(x["ok"] is True for x in checks)
    _json({"ready": ready, "checks": checks})
    return 0 if ready else 1


def _plan_ai_for_existing_project(project_id, max_tasks, db, service, router):
    with db.connect() as conn:
        project = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            raise ValueError(f"Project not found: {project_id}")
        count = conn.execute("SELECT COUNT(*) FROM tasks WHERE project_id=?", (project_id,)).fetchone()[0]
        if count:
            raise ValueError("This project already has tasks; refusing to overwrite task or approval history")
    if not project["spec_path"]:
        raise ValueError("No specification attached; initialize the project with --spec first")
    from .specs import extract_spec_text
    spec_text = extract_spec_text(Path(project["spec_path"]))
    plan = AICEOPlanner(router, max_tasks=max_tasks).plan(
        project_id=project_id, project_name=project["name"], spec_text=spec_text)
    tasks = service.create_plan_from_ai(project_id, plan)
    return {"project_id": project_id, "plan_source": "ai_ceo", "plan_summary": plan.summary,
            "planning_model": plan.model, "planning_cost_usd": plan.cost_usd, "tasks": tasks}


def _generate_spec_for_existing_project(project_id, db, service, router):
    """Turn a saved plain-language brief into a reviewable Markdown specification."""
    with db.connect() as conn:
        project = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            raise ValueError(f"Project not found: {project_id}")
        existing = conn.execute("SELECT id FROM tasks WHERE project_id=? LIMIT 1", (project_id,)).fetchone()
        if existing:
            raise ValueError("A plan already exists; refusing to replace its specification or task history")
    if not project["spec_path"]:
        raise ValueError("No brief is attached to this project")
    workspace = Path(project["workspace"]).expanduser().resolve()
    # Prefer the original user brief on retries, rather than feeding a prior generated
    # specification back into the drafting stage and progressively changing its meaning.
    saved_brief = workspace / "input" / "brief.md"
    source_path = saved_brief if saved_brief.is_file() else Path(project["spec_path"]).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"Saved project brief/specification was not found: {source_path}")
    from .specs import extract_spec_text
    brief_text = extract_spec_text(source_path)
    generated = AICEOPlanner(router).generate_specification(
        project_id=project_id, project_name=project["name"], brief_text=brief_text)
    generated_path = Path(project["workspace"]).resolve() / "input" / "requirements.generated.md"
    generated_path.parent.mkdir(parents=True, exist_ok=True)
    generated_path.write_text(generated.text.rstrip() + "\n", encoding="utf-8")
    with db.connect() as conn:
        conn.execute("UPDATE projects SET spec_path=? WHERE id=?", (str(generated_path), project_id))
    db.event(project_id, "info", "ai_ceo_specification_generated",
             "AI CEO drafted a technical specification from the user brief",
             {"source_path": str(source_path), "output_path": str(generated_path),
              "model": generated.model, "cost_usd": generated.cost_usd,
              "characters": len(generated.text)})
    return {"spec_path": str(generated_path), "specification_model": generated.model,
            "specification_cost_usd": generated.cost_usd, "specification_characters": len(generated.text)}


def _develop_command(args, settings, db, budget, service, router, orchestrator) -> int:
    if not settings.openrouter_enabled or not settings.openrouter_api_key:
        print("OpenRouter не настроен. Сначала выполни adc setup.", file=sys.stderr)
        return 2
    brief_text = None
    brief_source = None
    if args.spec is not None and not args.spec.is_file():
        print(f"Файл ТЗ не найден: {args.spec}", file=sys.stderr)
        return 2
    if args.brief is not None:
        brief_text = args.brief.strip()
        brief_source = "--brief"
    elif args.brief_file is not None:
        if not args.brief_file.is_file():
            print(f"Файл с описанием задачи не найден: {args.brief_file}", file=sys.stderr)
            return 2
        try:
            brief_text = args.brief_file.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError) as exc:
            print(f"Не удалось прочитать описание задачи: {exc}", file=sys.stderr)
            return 2
        brief_source = str(args.brief_file)
    if brief_text is not None and not brief_text:
        print("Описание задачи пустое.", file=sys.stderr)
        return 2
    if args.yes and not orchestrator.opencode.available():
        print("OpenCode executor не готов. Сначала проверь adc doctor и adc executor-build.", file=sys.stderr)
        return 2
    try:
        if args.spec is not None:
            project_id = service.init_project(args.name, args.spec)
            spec_generation = {}
        else:
            project_id = service.init_project(args.name)
            with db.connect() as conn:
                row = conn.execute("SELECT workspace FROM projects WHERE id=?", (project_id,)).fetchone()
            workspace = Path(row["workspace"]).resolve()
            brief_path = workspace / "input" / "brief.md"
            brief_path.parent.mkdir(parents=True, exist_ok=True)
            brief_path.write_text(brief_text.rstrip() + "\n", encoding="utf-8")
            with db.connect() as conn:
                conn.execute("UPDATE projects SET spec_path=? WHERE id=?", (str(brief_path), project_id))
            db.event(project_id, "info", "user_brief_saved", "Saved user brief for AI CEO specification drafting",
                     {"source": brief_source, "path": str(brief_path), "characters": len(brief_text)})
            spec_generation = _generate_spec_for_existing_project(project_id, db, service, router)
        plan_summary = _plan_ai_for_existing_project(project_id, args.max_tasks, db, service, router)
    except Exception as exc:
        print(f"Разработка не запущена: {exc}", file=sys.stderr)
        print("Если проект уже создан, проверь его через adc status <project_id>. Для повторной генерации ТЗ из сохранённого описания используй adc spec-generate <project_id>; для повторного построения плана используй adc plan-ai <project_id>.", file=sys.stderr)
        return 1
    _json({"project_id": project_id, "workspace": str(settings.workspace_dir / project_id),
           **spec_generation, **plan_summary})
    if not args.yes:
        print("План сохранён. Проверь его и запусти разработку командой: adc run-ready " + project_id + " --yes")
        print("Задачи medium/high/critical заблокированы до индивидуального согласования.")
        return 0
    try:
        if args.parallel_workers > 1:
            result = orchestrator.run_parallel_ready(project_id, reserve_usd=args.reserve_usd,
                                                      max_tasks=args.run_limit, max_workers=args.parallel_workers,
                                                      max_retries=args.max_retries)
        else:
            result = orchestrator.run_ready(project_id, reserve_usd=args.reserve_usd,
                                            max_tasks=args.run_limit, max_retries=args.max_retries)
    except Exception as exc:
        print(f"План создан, но запуск задач остановлен: {exc}", file=sys.stderr)
        return 1
    _json({"execution_results": result})
    if not result:
        print("Нет задач, готовых к исполнению. Проверь approvals; задачи medium/high/critical требуют отдельного одобрения.")
    return 0

def main():
    parser = argparse.ArgumentParser(prog="adc", description="AI Dev Company — безопасный Python-оркестратор")
    sub = parser.add_subparsers(dest="command", required=True)
    gui = sub.add_parser("gui", help="Launch the Russian web UI for ADC")
    gui.add_argument("--host", default=None, help="Bind address; defaults to 127.0.0.1")
    gui.add_argument("--port", type=int, default=None, help="TCP port; defaults to 8765")

    init = sub.add_parser("init", help="Create a project without overwriting existing projects")
    init.add_argument("--name", required=True)
    init.add_argument("--spec", type=Path)
    plan = sub.add_parser("plan", help="Create an offline deterministic fallback plan")
    plan.add_argument("project_id")
    plan_ai = sub.add_parser("plan-ai", help="Ask the AI CEO to analyze a saved specification and create a dependency-aware plan")
    plan_ai.add_argument("project_id")
    plan_ai.add_argument("--max-tasks", type=int, default=12)
    spec_generate = sub.add_parser("spec-generate", help="Draft a technical specification from the saved plain-language project brief")
    spec_generate.add_argument("project_id")
    extract = sub.add_parser("extract-spec", help="Extract PDF/TXT/Markdown specification")
    extract.add_argument("project_id")
    status = sub.add_parser("status")
    status.add_argument("project_id")
    approvals = sub.add_parser("approvals")
    approvals.add_argument("project_id")
    approve = sub.add_parser("approve", help="Approve/reject a task or critical operation")
    approve.add_argument("project_id")
    approve.add_argument("approval_id")
    approve.add_argument("--by", required=True)
    approve.add_argument("--reject", action="store_true")

    agents = sub.add_parser("agents", help="Show built-in and dynamically assigned roles")
    agents.add_argument("project_id")
    run_task = sub.add_parser("run-task", help="Run one approved task through the isolated OpenCode executor")
    run_task.add_argument("project_id")
    run_task.add_argument("task_id")
    run_task.add_argument("--reserve-usd", type=float, required=True, help="Conservative estimated cost reserved in local budget")
    run_task.add_argument("--model", help="OpenCode model id provider/model")
    run_task.add_argument("--agent", help="Configured OpenCode agent name")
    review = sub.add_parser("parallel-review", help="Parallel non-editing agent reviews via OpenRouter")
    review.add_argument("project_id")
    review.add_argument("--limit", type=int, default=8)
    models = sub.add_parser("models", help="List current OpenRouter models and their public prices")
    models.add_argument("--filter", default="")
    models.add_argument("--limit", type=int, default=40)

    lead_import = sub.add_parser("leads-import", help="Import an approved-source CSV and score leads")
    lead_import.add_argument("project_id")
    lead_import.add_argument("csv", type=Path)
    lead_import.add_argument("--icp", type=Path, required=True)
    lead_list = sub.add_parser("leads-list", help="List scored leads")
    lead_list.add_argument("project_id")
    lead_list.add_argument("--limit", type=int, default=100)
    lead_export = sub.add_parser("leads-export", help="Export leads and provenance to CSV")
    lead_export.add_argument("project_id")
    lead_export.add_argument("--output", type=Path, required=True)
    lead_status = sub.add_parser("lead-status", help="Record an explicit human change in lead pipeline status")
    lead_status.add_argument("project_id")
    lead_status.add_argument("lead_id", type=int)
    lead_status.add_argument("--status", choices=("new", "verified", "qualified", "draft", "approved", "sent", "response_received", "handed_off", "refused", "excluded", "rejected"), required=True)
    lead_status.add_argument("--by", required=True)
    draft = sub.add_parser("lead-draft", help="Create an unsent outreach draft")
    draft.add_argument("project_id")
    draft.add_argument("lead_id", type=int)
    draft.add_argument("--product-category", required=True)
    draft.add_argument("--language", choices=("en", "ru"), default="en")
    draft.add_argument("--channel", default="manual")
    drafts = sub.add_parser("drafts", help="List drafts; no sending integration exists")
    drafts.add_argument("project_id")
    drafts.add_argument("--status", choices=("pending_review", "approved", "all"), default="all")
    draft_approve = sub.add_parser("draft-approve", help="Record human approval for one draft; does not send it")
    draft_approve.add_argument("project_id")
    draft_approve.add_argument("draft_id")
    draft_approve.add_argument("--by", required=True)
    reply = sub.add_parser("reply-classify", help="Classify an inbound reply using a transparent keyword heuristic")
    reply.add_argument("--text", required=True)
    report = sub.add_parser("report", help="Show lead funnel, draft states, errors and costs")
    report.add_argument("project_id")
    audit = sub.add_parser("audit", help="Show recent audit events")
    audit.add_argument("project_id")
    audit.add_argument("--limit", type=int, default=50)
    budget_cmd = sub.add_parser("budget", help="Show global monthly/daily budget")
    reservations = sub.add_parser("budget-reservations", help="List pending/unknown budget reservations for review")
    reservations.add_argument("--status", choices=("pending", "unknown", "all"), default="unknown")
    reservations.add_argument("--limit", type=int, default=100)
    reconcile = sub.add_parser("budget-reconcile", help="Reconcile an unknown reservation against provider billing after human review")
    reconcile.add_argument("reservation_id")
    reconcile.add_argument("--actual-usd", type=float, required=True, help="Actual cost verified in provider billing; use 0 only after confirming no charge")
    reconcile.add_argument("--by", required=True, help="Human operator who checked billing")
    reconcile.add_argument("--reason", required=True, help="Billing statement/reference and reason for the value")
    recover = sub.add_parser("recover", help="Mark stale in-flight tasks interrupted after a crash (explicit confirmation required)")
    recover.add_argument("project_id")
    recover.add_argument("--older-than-minutes", type=int, default=60)
    recover.add_argument("--by", required=True, help="Human operator who confirmed all ADC workers for this project have stopped")
    recover.add_argument("--confirm", action="store_true", help="Confirm no live ADC worker is still operating on this project")

    backup = sub.add_parser("backup", help="Create and integrity-check a SQLite backup")
    backup.add_argument("--output", type=Path, help="Backup destination; defaults to ./backups/<UTC timestamp>.sqlite3")
    restore = sub.add_parser("restore", help="Restore a database backup (destructive, requires --confirm)")
    restore.add_argument("--backup", type=Path, required=True)
    restore.add_argument("--confirm", action="store_true")

    setup = sub.add_parser("setup", help="Validate OpenRouter key, select a model and configure the executor")
    setup.add_argument("--skip-build", action="store_true", help="Save settings without building the Docker executor")
    doctor = sub.add_parser("doctor", help="Check whether AI CEO, OpenRouter and coding executor are ready")
    doctor.add_argument("--no-network", action="store_true", help="Skip live OpenRouter model-catalog check")
    executor_build = sub.add_parser("executor-build", help="Build the isolated OpenCode Docker image")
    executor_build.add_argument("--context", type=Path, default=Path.cwd())
    develop = sub.add_parser("develop", help="AI CEO plans a project and optionally starts low-risk coding tasks")
    develop.add_argument("--name", required=True)
    input_source = develop.add_mutually_exclusive_group(required=True)
    input_source.add_argument("--spec", type=Path, help="Existing technical specification file (PDF/TXT/Markdown)")
    input_source.add_argument("--brief", help="Plain-language product description; AI CEO first drafts the technical specification")
    input_source.add_argument("--brief-file", type=Path, help="Text/Markdown file containing a plain-language product description")
    develop.add_argument("--max-tasks", type=int, default=12)
    develop.add_argument("--run-limit", type=int, default=8)
    develop.add_argument("--max-retries", type=int, choices=range(0, 4), default=1,
                         help="Bounded retries for non-zero executor exits (0–3, default 1)")
    develop.add_argument("--reserve-usd", type=float)
    develop.add_argument("--parallel-workers", type=int, default=1,
                         help="Run independent low-risk/approved tasks in isolated Git worktrees (default: sequential)")
    develop.add_argument("--yes", action="store_true", help="Explicitly execute eligible low-risk tasks after planning")
    run_ready = sub.add_parser("run-ready", help="Resume a project and run sequential tasks whose dependencies and approvals are ready")
    run_ready.add_argument("project_id")
    run_ready.add_argument("--yes", action="store_true", help="Explicitly start eligible coding tasks")
    run_ready.add_argument("--max-tasks", type=int, default=8)
    run_ready.add_argument("--max-retries", type=int, choices=range(0, 4), default=1,
                           help="Bounded retries for non-zero executor exits (0–3, default 1)")
    run_ready.add_argument("--reserve-usd", type=float)
    run_ready.add_argument("--parallel-workers", type=int, default=1,
                           help="Run independent tasks in isolated Git worktrees; conflicts require human review")
    run_ready.add_argument("--model", help="OpenCode model id in provider/model format")
    task_resolve = sub.add_parser("task-resolve", help="Record a human verification after manually resolving a failed/merge-conflicted task")
    task_resolve.add_argument("project_id")
    task_resolve.add_argument("task_id")
    task_resolve.add_argument("--by", required=True, help="Human operator who reviewed the result")
    task_resolve.add_argument("--reason", required=True, help="What was reviewed or manually merged")

    args = parser.parse_args()
    if args.command == "setup":
        return _setup_command(args)
    if args.command == "gui":
        from .webapp import main as gui_main
        return gui_main(host=args.host, port=args.port)
    settings = Settings.from_env()
    db, budget, service, router, orchestrator = _create_runtime(settings)
    if args.command == "doctor":
        return _doctor(settings, router, orchestrator, args.no_network)
    if args.command == "recover":
        if not args.confirm:
            print("Recovery makes state changes. Ensure all ADC workers for this project have stopped, then repeat with --confirm.", file=sys.stderr)
            return 2
        if args.older_than_minutes < 5:
            print("--older-than-minutes must be at least 5 to reduce the risk of interrupting live work", file=sys.stderr)
            return 2
        try:
            _json(recover_interrupted_work(db, args.project_id,
                                           older_than_minutes=args.older_than_minutes, by=args.by))
            return 0
        except Exception as exc:
            print(f"Recovery failed: {exc}", file=sys.stderr)
            return 1
    if args.command == "executor-build":
        try:
            _json(_build_executor_image(args.context.expanduser().resolve()))
            return 0
        except Exception as exc:
            print(str(exc), file=sys.stderr)
            return 1
    if args.command == "develop":
        if args.reserve_usd is not None and args.reserve_usd <= 0:
            print("--reserve-usd must be positive", file=sys.stderr)
            return 2
        reserve = args.reserve_usd if args.reserve_usd is not None else settings.opencode_reserve_usd
        print(
            "Предупреждение: AI CEO использует оплачиваемые вызовы OpenRouter для подготовки ТЗ (если передан brief) "
            "и плана. Стоимость зависит от выбранной модели и длины текста; перед каждым вызовом оркестратор резервирует "
            "оценку по опубликованным ценам и остановится при достижении дневного/месячного лимита. "
            "Исполнение кода не начнётся без --yes, а задачи medium/high/critical потребуют отдельного одобрения.",
            file=sys.stderr,
        )
        return _develop_command(args, settings, db, budget, service, router, orchestrator)
    if args.command == "spec-generate":
        if not settings.openrouter_enabled or not settings.openrouter_api_key:
            print("OpenRouter не настроен. Сначала выполни adc setup; модель не вызывалась.", file=sys.stderr)
            return 2
        try:
            _json({"project_id": args.project_id, **_generate_spec_for_existing_project(args.project_id, db, service, router)})
            return 0
        except Exception as exc:
            print(f"Specification generation failed: {exc}", file=sys.stderr)
            return 1
    if args.command == "run-ready":
        if not args.yes:
            print("Dry run: add --yes to execute eligible coding tasks. No files were changed by this command.")
            with db.connect() as conn:
                tasks = conn.execute("SELECT id,title,status,risk,depends_on_json FROM tasks WHERE project_id=? ORDER BY created_at", (args.project_id,)).fetchall()
                approvals = conn.execute("SELECT id,task_id,action,reason,status FROM approvals WHERE project_id=? AND status='pending'", (args.project_id,)).fetchall()
            _json({"tasks": [dict(x) for x in tasks], "pending_approvals": [dict(x) for x in approvals]})
            return 0
        reserve = args.reserve_usd if args.reserve_usd is not None else settings.opencode_reserve_usd
        if reserve <= 0:
            print("--reserve-usd must be positive", file=sys.stderr)
            return 2
        try:
            if args.parallel_workers > 1:
                results = orchestrator.run_parallel_ready(args.project_id, reserve_usd=reserve,
                                                          max_tasks=args.max_tasks, max_workers=args.parallel_workers,
                                                          model=args.model, max_retries=args.max_retries)
            else:
                results = orchestrator.run_ready(args.project_id, reserve_usd=reserve,
                                                 max_tasks=args.max_tasks, model=args.model,
                                                 max_retries=args.max_retries)
            _json({"execution_results": results})
            if not results:
                with db.connect() as conn:
                    pending = conn.execute("SELECT id,task_id,reason FROM approvals WHERE project_id=? AND status='pending'", (args.project_id,)).fetchall()
                    tasks = conn.execute("SELECT id,title,status,risk FROM tasks WHERE project_id=? AND status IN ('planned','failed') ORDER BY created_at", (args.project_id,)).fetchall()
                _json({"message": "No eligible task was ready; approvals or unfinished dependencies may block execution.",
                       "pending_approvals": [dict(x) for x in pending], "remaining_tasks": [dict(x) for x in tasks]})
            return 0
        except Exception as exc:
            print(f"Execution stopped: {exc}", file=sys.stderr)
            return 1
    if args.command == "init":
        project_id = service.init_project(args.name, args.spec)
        _json({"project_id": project_id, "workspace": str(settings.workspace_dir / project_id)})
    elif args.command == "plan":
        _json(service.create_plan(args.project_id))
    elif args.command == "plan-ai":
        try:
            _json(_plan_ai_for_existing_project(args.project_id, args.max_tasks, db, service, router))
        except Exception as exc:
            print(f"AI CEO planning failed: {exc}", file=sys.stderr)
            raise SystemExit(1)
    elif args.command == "extract-spec":
        with db.connect() as conn:
            project = conn.execute("SELECT spec_path,workspace FROM projects WHERE id=?", (args.project_id,)).fetchone()
        if not project:
            raise SystemExit(f"Project not found: {args.project_id}")
        if not project["spec_path"]:
            raise SystemExit("No specification attached to this project.")
        from .specs import extract_spec_text
        output = Path(project["workspace"]) / "input" / ".adc" / "spec.extracted.md"
        output.parent.mkdir(parents=True, exist_ok=True)
        spec_text = extract_spec_text(Path(project["spec_path"]))
        output.write_text(spec_text + "\n", encoding="utf-8")
        db.event(args.project_id, "info", "spec_extracted", "Specification text extracted",
                 {"source": project["spec_path"], "output": str(output), "characters": len(spec_text)})
        _json({"output": str(output), "characters": len(spec_text)})
    elif args.command == "status":
        with db.connect() as conn:
            project = conn.execute("SELECT * FROM projects WHERE id=?", (args.project_id,)).fetchone()
            if not project:
                raise SystemExit(f"Project not found: {args.project_id}")
            tasks = conn.execute("SELECT id,title,role,status,risk,depends_on_json,acceptance_criteria_json,plan_source FROM tasks WHERE project_id=? ORDER BY created_at", (args.project_id,)).fetchall()
            pending = conn.execute("SELECT COUNT(*) n FROM approvals WHERE project_id=? AND status='pending'", (args.project_id,)).fetchone()["n"]
        state = budget.status()
        _json({"project": dict(project), "tasks": [dict(x) for x in tasks], "pending_approvals": pending,
               "budget": {"spent_usd": state.spent_usd, "reserved_usd": state.reserved_usd,
                          "monthly_budget_usd": state.budget_usd, "monthly_used_percent_including_reservations": round(state.percent, 2),
                          "daily_spent_usd": state.daily_spent_usd, "daily_budget_usd": state.daily_budget_usd,
                          "can_start_new_task": state.can_start_new_task, "warning": state.warning}})
    elif args.command == "approvals":
        with db.connect() as conn:
            rows = conn.execute("SELECT * FROM approvals WHERE project_id=? ORDER BY created_at", (args.project_id,)).fetchall()
        _json([dict(row) for row in rows])
    elif args.command == "approve":
        decide_approval(db, args.project_id, args.approval_id, not args.reject, args.by)
        print("rejected" if args.reject else "approved")
    elif args.command == "task-resolve":
        reason = args.reason.strip()
        operator = args.by.strip()
        if not operator or not reason:
            raise SystemExit("--by and --reason must be non-empty")
        with db.connect() as conn:
            project = conn.execute("SELECT workspace FROM projects WHERE id=?", (args.project_id,)).fetchone()
            task = conn.execute("SELECT title,status FROM tasks WHERE id=? AND project_id=?",
                                (args.task_id, args.project_id)).fetchone()
        if not project or not task:
            raise SystemExit("Project or task not found")
        if task["status"] not in {"failed", "merge_conflict"}:
            raise SystemExit(f"Task status '{task['status']}' cannot be manually resolved")
        workspace = Path(project["workspace"]).resolve()
        root = settings.workspace_dir.resolve()
        if root not in workspace.parents:
            raise SystemExit("Project workspace is outside configured workspace root")
        # A human may certify completion only after changes have been merged/verified and
        # the primary checkout is clean. This is an attestation, not an automated code review.
        git = shutil.which("git")
        if not git:
            raise SystemExit("Git is required to verify the workspace")
        check = subprocess.run([git, "-C", str(workspace), "status", "--porcelain", "--untracked-files=all"],
                               capture_output=True, text=True, timeout=15, check=False)
        if check.returncode != 0:
            raise SystemExit("Could not verify Git workspace status: " + (check.stderr or "unknown git error")[-500:])
        if check.stdout.strip():
            raise SystemExit("Main workspace is not clean. Review/commit or merge the changes first; task status unchanged.")
        with db.connect() as conn:
            conn.execute("UPDATE tasks SET status='completed' WHERE id=? AND project_id=?",
                         (args.task_id, args.project_id))
        db.event(args.project_id, "warning", "task_human_resolved",
                 "Human operator attested task completion after manual review",
                 {"task_id": args.task_id, "title": task["title"], "by": operator, "reason": reason,
                  "previous_status": task["status"], "verification": "human_attestation_not_automated"})
        _json({"task_id": args.task_id, "status": "completed", "verified_by": operator,
               "reason": reason, "note": "Recorded human attestation; automated acceptance tests were not run by this command."})
    elif args.command == "agents":
        _json(orchestrator.roster(args.project_id))
    elif args.command == "run-task":
        if args.reserve_usd <= 0:
            raise SystemExit("--reserve-usd must be > 0. This amount is an estimate; OpenCode/provider cost is not automatically reported by this MVP.")
        result = orchestrator.run_task(args.project_id, args.task_id, model=args.model, agent=args.agent, reserve_usd=args.reserve_usd)
        _json(result)
    elif args.command == "parallel-review":
        _json(orchestrator.parallel_review(args.project_id, args.limit))
    elif args.command == "models":
        values = router.available_models()
        if args.filter:
            needle = args.filter.casefold()
            values = [v for v in values if needle in v["id"].casefold() or needle in str(v["name"]).casefold()]
        _json(values[:max(1, min(args.limit, 200))])
    elif args.command == "leads-import":
        result = LeadService(db).import_csv(args.project_id, args.csv, ICP.from_file(args.icp))
        _json(result)
    elif args.command == "leads-list":
        _json(LeadService(db).list_leads(args.project_id, args.limit))
    elif args.command == "leads-export":
        _json({"exported": LeadService(db).export_csv(args.project_id, args.output), "output": str(args.output.resolve())})
    elif args.command == "lead-status":
        LeadService(db).set_lead_status(args.project_id, args.lead_id, args.status, args.by)
        print("status updated; this records a human assertion and does not send any message")
    elif args.command == "lead-draft":
        _json(LeadService(db).create_draft(args.project_id, args.lead_id, args.product_category, args.language, args.channel))
    elif args.command == "drafts":
        query = "SELECT * FROM message_drafts WHERE project_id=?"
        params = [args.project_id]
        if args.status != "all":
            query += " AND status=?"
            params.append(args.status)
        query += " ORDER BY created_at DESC"
        with db.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        _json([dict(row) for row in rows])
    elif args.command == "draft-approve":
        LeadService(db).approve_draft(args.project_id, args.draft_id, args.by)
        print("approved; no message was sent (delivery is not implemented)")
    elif args.command == "reply-classify":
        _json(classify_reply(args.text))
    elif args.command == "report":
        result = LeadService(db).report(args.project_id)
        state = budget.status()
        result["global_budget"] = {"month_spent_usd": state.spent_usd, "reserved_usd": state.reserved_usd,
                                   "monthly_budget_usd": state.budget_usd, "daily_spent_usd": state.daily_spent_usd,
                                   "daily_budget_usd": state.daily_budget_usd}
        _json(result)
    elif args.command == "audit":
        limit = max(1, min(args.limit, 500))
        with db.connect() as conn:
            rows = conn.execute("SELECT * FROM events WHERE project_id=? ORDER BY id DESC LIMIT ?", (args.project_id, limit)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            result.append(item)
        _json(result)
    elif args.command == "budget":
        _json(budget.status().__dict__)
    elif args.command == "budget-reservations":
        _json(budget.reservations(status=args.status, limit=args.limit))
    elif args.command == "budget-reconcile":
        try:
            _json(budget.reconcile_unknown(args.reservation_id, args.actual_usd,
                                           by=args.by, reason=args.reason))
        except Exception as exc:
            print(f"Budget reconciliation failed: {exc}", file=sys.stderr)
            return 1
    elif args.command == "backup":
        output = args.output or (Path("backups") / f"adc-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.sqlite3")
        _json({"backup": str(backup_database(settings.data_dir / "adc.sqlite3", output)), "integrity": "ok"})
    elif args.command == "restore":
        target = settings.data_dir / "adc.sqlite3"
        if target.exists() and not args.confirm:
            raise SystemExit("Restore is destructive. Create a backup first, then pass --confirm explicitly.")
        result = restore_database(args.backup, target, confirm=args.confirm)
        _json({"restored": str(result), "integrity": "ok"})


if __name__ == "__main__":
    raise SystemExit(main())
```
