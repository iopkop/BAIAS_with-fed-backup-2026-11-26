from dataclasses import dataclass
from pathlib import Path
import os


def _load_dotenv(path: Path | None = None) -> None:
    """Read a minimal .env file without overriding variables already set by the caller."""
    target = path or (Path.cwd() / ".env")
    if not target.is_file():
        return
    for line in target.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key or not all(ch.isalnum() or ch == "_" for ch in key):
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key not in os.environ:
            os.environ[key] = value


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    return default if value is None else value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    workspace_dir: Path
    monthly_budget_usd: float = 100.0
    daily_budget_usd: float = 5.0
    budget_warn_percent: int = 70
    budget_pause_percent: int = 90
    opencode_enabled: bool = False
    opencode_command: str = "opencode"
    opencode_mode: str = "docker"
    opencode_image: str = "ai-dev-company-opencode:latest"
    opencode_model: str = ""
    opencode_reserve_usd: float = 0.50
    opencode_timeout_seconds: int = 900
    require_approval_for_external_actions: bool = True
    allowed_commands: tuple[str, ...] = ("pytest", "python", "git")
    openrouter_enabled: bool = False
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    router_provider: str = "openrouter"
    free_only: bool = False
    model_routes_json: str = "{}"
    max_parallel_agents: int = 3
    max_request_tokens: int = 3000

    @classmethod
    def from_env(cls):
        _load_dotenv()
        from .deepseek_direct import DEEPSEEK_BASE_URL, DEEPSEEK_DEFAULT_MODEL, default_deepseek_routes_json
        provider = os.getenv("ADC_ROUTER_PROVIDER", "").strip().lower()
        deepseek_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
        openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
        if not provider:
            provider = "deepseek" if (deepseek_key and not openrouter_key) else "openrouter"
        api_key = (deepseek_key or openrouter_key) if provider == "deepseek" else (openrouter_key or deepseek_key)
        default_base = DEEPSEEK_BASE_URL if provider == "deepseek" else ("http://127.0.0.1:20128/v1" if provider == "omniroute" else "https://openrouter.ai/api/v1")
        default_routes = default_deepseek_routes_json() if provider == "deepseek" else "{}"
        raw_opencode_model = os.getenv("ADC_OPENCODE_MODEL", "").strip()
        if not raw_opencode_model and provider == "deepseek":
            raw_opencode_model = f"openrouter/{DEEPSEEK_DEFAULT_MODEL}"
        elif raw_opencode_model and provider == "deepseek" and not raw_opencode_model.startswith("openrouter/"):
            raw_opencode_model = f"openrouter/{raw_opencode_model}"
        enabled_default = True if (provider == "deepseek" and bool(api_key)) else False
        return cls(
            data_dir=Path(os.getenv("ADC_DATA_DIR", "./.adc-data")).expanduser().resolve(),
            workspace_dir=Path(os.getenv("ADC_WORKSPACE_DIR", "./workspace")).expanduser().resolve(),
            monthly_budget_usd=float(os.getenv("ADC_MONTHLY_BUDGET_USD", "100")),
            daily_budget_usd=float(os.getenv("ADC_DAILY_BUDGET_USD", "5")),
            budget_warn_percent=int(os.getenv("ADC_BUDGET_WARN_PERCENT", "70")),
            budget_pause_percent=int(os.getenv("ADC_BUDGET_PAUSE_PERCENT", "90")),
            opencode_enabled=_bool("ADC_OPENCODE_ENABLED", False),
            opencode_command=os.getenv("ADC_OPENCODE_COMMAND", "opencode"),
            opencode_mode=os.getenv("ADC_OPENCODE_MODE", "docker").strip().lower(),
            opencode_image=os.getenv("ADC_OPENCODE_IMAGE", "ai-dev-company-opencode:latest").strip(),
            opencode_model=raw_opencode_model,
            opencode_reserve_usd=max(0.01, float(os.getenv("ADC_OPENCODE_RESERVE_USD", "0.50"))),
            opencode_timeout_seconds=int(os.getenv("ADC_OPENCODE_TIMEOUT_SECONDS", "900")),
            require_approval_for_external_actions=_bool("ADC_REQUIRE_APPROVAL_FOR_EXTERNAL_ACTIONS", True),
            allowed_commands=tuple(x.strip() for x in os.getenv("ADC_ALLOWED_COMMANDS", "pytest,python,git").split(",") if x.strip()),
            openrouter_enabled=_bool("ADC_OPENROUTER_ENABLED", enabled_default),
            openrouter_api_key=api_key,
            openrouter_base_url=os.getenv("ADC_OPENROUTER_BASE_URL", default_base).rstrip("/"),
            router_provider=provider,
            free_only=_bool("ADC_FREE_ONLY", False),
            model_routes_json=os.getenv("ADC_MODEL_ROUTES_JSON", default_routes),
            max_parallel_agents=max(1, min(16, int(os.getenv("ADC_MAX_PARALLEL_AGENTS", "3")))),
            max_request_tokens=max(64, min(8192, int(os.getenv("ADC_MAX_REQUEST_TOKENS", "3000")))),
        )