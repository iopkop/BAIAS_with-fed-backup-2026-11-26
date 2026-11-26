"""Direct DeepSeek API catalog and defaults for initial testing without OpenRouter."""
from __future__ import annotations

import json

DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"
DEEPSEEK_DEFAULT_MODEL = "deepseek-chat"
DEEPSEEK_CEO_MODEL = "deepseek-reasoner"

# Official DeepSeek API standard pricing per token (USD):
# deepseek-chat (DeepSeek-V3): $0.27 / 1M input, $1.10 / 1M output
# deepseek-reasoner (DeepSeek-R1): $0.55 / 1M input, $2.19 / 1M output
DEEPSEEK_MODEL_SPECS: dict[str, dict[str, object]] = {
    "deepseek-chat": {
        "id": "deepseek-chat",
        "name": "DeepSeek V3 (deepseek-chat)",
        "prompt_price_per_token": 0.27 / 1_000_000,
        "completion_price_per_token": 1.10 / 1_000_000,
        "context_length": 65536,
        "supports_tools": True,
    },
    "deepseek-reasoner": {
        "id": "deepseek-reasoner",
        "name": "DeepSeek R1 (deepseek-reasoner)",
        "prompt_price_per_token": 0.55 / 1_000_000,
        "completion_price_per_token": 2.19 / 1_000_000,
        "context_length": 65536,
        "supports_tools": True,
    },
}

DEEPSEEK_MODEL_IDS = frozenset(DEEPSEEK_MODEL_SPECS.keys())


def default_deepseek_routes() -> dict[str, list[str]]:
    return {
        "default": [DEEPSEEK_DEFAULT_MODEL],
        "ceo": [DEEPSEEK_CEO_MODEL, DEEPSEEK_DEFAULT_MODEL],
        "reviewer": [DEEPSEEK_CEO_MODEL, DEEPSEEK_DEFAULT_MODEL],
    }


def default_deepseek_routes_json() -> str:
    return json.dumps(default_deepseek_routes(), separators=(",", ":"))
