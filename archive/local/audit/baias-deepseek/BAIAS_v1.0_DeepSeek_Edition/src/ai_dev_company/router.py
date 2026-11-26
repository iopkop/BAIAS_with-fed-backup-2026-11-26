"""OpenRouter adapter with configurable role routing and budget reservations.

Uses only the standard library. API calls are opt-in and fail closed when model
pricing is unavailable, so an unpriced model is not silently called.
"""
from __future__ import annotations

import json
import math
import sys
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from typing import Any

from .budget import BudgetController, BudgetExceeded
from .deepseek_direct import DEEPSEEK_MODEL_IDS, DEEPSEEK_MODEL_SPECS
from .omniroute_free import OMNIROUTE_FREE_MODEL_IDS, OMNIROUTE_FREE_PROFILES


class ModelRouterError(RuntimeError):
    pass


@dataclass(frozen=True)
class ModelReply:
    text: str
    model: str
    request_id: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    billing_source: str
    duration_ms: int


class OpenRouterClient:
    def __init__(self, *, enabled: bool, api_key: str, base_url: str,
                 routes_json: str, budget: BudgetController, max_output_tokens: int = 1200,
                 timeout_seconds: int = 60, provider: str = "openrouter", free_only: bool = False):
        self.enabled = enabled
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.provider = provider.strip().lower()
        self.free_only = bool(free_only)
        if self.provider not in {"openrouter", "omniroute", "deepseek"}:
            raise ValueError("ADC_ROUTER_PROVIDER must be 'openrouter', 'omniroute', or 'deepseek'")
        if self.free_only and self.provider != "omniroute":
            raise ValueError("ADC_FREE_ONLY requires ADC_ROUTER_PROVIDER=omniroute")
        if self.provider == "omniroute" and not self.free_only:
            raise ValueError("OmniRoute integration is restricted to ADC_FREE_ONLY=true")
        self.budget = budget
        self.max_output_tokens = max(64, min(int(max_output_tokens), 8192))
        self.timeout_seconds = max(1, int(timeout_seconds))
        try:
            parsed = json.loads(routes_json or "{}")
        except json.JSONDecodeError as exc:
            raise ValueError("ADC_MODEL_ROUTES_JSON must be a JSON object") from exc
        if not isinstance(parsed, dict):
            raise ValueError("ADC_MODEL_ROUTES_JSON must be a JSON object")
        self.routes: dict[str, tuple[str, ...]] = {}
        for role, models in parsed.items():
            if isinstance(models, str):
                models = [models]
            if not isinstance(models, list) or not models or any(not isinstance(x, str) or not x.strip() for x in models):
                raise ValueError(f"Route for role {role!r} must be a model string or non-empty list of strings")
            self.routes[str(role)] = tuple(dict.fromkeys(x.strip() for x in models))
        self._catalog: dict[str, dict[str, Any]] | None = None
        self._catalog_time = 0.0

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        if not self.enabled:
            raise ModelRouterError(f"{self.provider} is disabled. Set ADC_OPENROUTER_ENABLED=true to opt in.")
        if not self.api_key:
            raise ModelRouterError("AI gateway API key is not configured; no API request was sent.")
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}{path}", data=data, method=method,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
                     "HTTP-Referer": "https://localhost/ai-dev-company", "X-Title": "AI Dev Company"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as response:
                payload = response.read(12 * 1024 * 1024)
                return json.loads(payload.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # Do not include the request or authorization header in logs/errors.
            raise ModelRouterError(f"AI gateway returned HTTP {exc.code} for {path}") from None
        except urllib.error.URLError as exc:
            raise ModelRouterError(f"AI gateway connection failed ({type(exc.reason).__name__}) for {path}") from None
        except TimeoutError:
            raise ModelRouterError(f"AI gateway request timed out for {path}") from None
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ModelRouterError(f"AI gateway returned invalid JSON for {path}") from None

    def _model_catalog(self, refresh: bool = False) -> dict[str, dict[str, Any]]:
        if self._catalog is not None and not refresh and time.monotonic() - self._catalog_time < 300:
            return self._catalog
        payload = self._request("GET", "/models")
        rows = payload.get("data")
        if not isinstance(rows, list):
            raise ModelRouterError("AI gateway model catalog had an unexpected shape")
        catalog = {str(row.get("id")): dict(row) for row in rows if isinstance(row, dict) and row.get("id")}
        if self.provider == "deepseek":
            for model_id, spec in DEEPSEEK_MODEL_SPECS.items():
                if model_id in catalog:
                    entry = dict(catalog[model_id])
                    entry.setdefault("name", spec["name"])
                    entry.setdefault("context_length", spec["context_length"])
                    if not isinstance(entry.get("pricing"), dict) or "prompt" not in entry["pricing"]:
                        entry["pricing"] = {
                            "prompt": str(spec["prompt_price_per_token"]),
                            "completion": str(spec["completion_price_per_token"]),
                        }
                    if not entry.get("supported_parameters"):
                        entry["supported_parameters"] = ["tools", "temperature", "max_tokens"]
                    catalog[model_id] = entry
        self._catalog, self._catalog_time = catalog, time.monotonic()
        return catalog

    def validate_api_key(self) -> dict[str, Any]:
        """Validate the configured credential using OpenRouter's authenticated key endpoint.

        The model catalogue is public and therefore is not proof that a credential is valid.
        This method returns only a deliberately small, non-secret summary to callers.
        """
        if self.provider == "omniroute":
            catalog = self._model_catalog(refresh=True)
            missing = OMNIROUTE_FREE_MODEL_IDS - catalog.keys()
            if self.free_only and missing:
                raise ModelRouterError("OmniRoute is missing required strict-free routing profiles; refusing to enable a paid route")
            return {"valid": True, "label": "OmniRoute API key", "limit_remaining": None}
        if self.provider == "deepseek":
            catalog = self._model_catalog(refresh=True)
            if not (DEEPSEEK_MODEL_IDS & catalog.keys()):
                raise ModelRouterError("DeepSeek /models response did not expose deepseek-chat or deepseek-reasoner")
            return {"valid": True, "label": "DeepSeek API key", "limit_remaining": None, "is_free_tier": False}
        payload = self._request("GET", "/key")
        metadata = payload.get("data")
        if not isinstance(metadata, dict) or not metadata:
            raise ModelRouterError("OpenRouter key-validation endpoint returned an unexpected response")
        return {
            "valid": True,
            "label": str(metadata.get("label") or "configured API key")[:80],
            "limit_remaining": metadata.get("limit_remaining"),
            "limit_reset": metadata.get("limit_reset"),
            "is_free_tier": metadata.get("is_free_tier"),
        }

    def available_models(self) -> list[dict[str, Any]]:
        """Return only safe-to-display model metadata, never the API key."""
        catalog = self._model_catalog(refresh=True)
        if self.provider == "omniroute":
            if not self.free_only:
                raise ModelRouterError("This ADC integration only permits OmniRoute free-only mode")
            missing = OMNIROUTE_FREE_MODEL_IDS - catalog.keys()
            if missing:
                raise ModelRouterError("OmniRoute did not list all strict-free profiles; refusing to guess a no-bill route")
            return [{**profile, "context_length": None, "prompt_price_per_token": 0.0,
                     "completion_price_per_token": 0.0, "supported_parameters": ["tools"],
                     "supports_tools": True} for profile in OMNIROUTE_FREE_PROFILES]
        result = []
        for model_id, row in sorted(catalog.items()):
            pricing = row.get("pricing") or {}
            supported_parameters = row.get("supported_parameters") or []
            if not isinstance(supported_parameters, list):
                supported_parameters = []
            normalized_parameters = sorted({str(value).strip().lower() for value in supported_parameters})
            result.append({"id": model_id, "name": row.get("name", model_id),
                           "context_length": row.get("context_length"),
                           "prompt_price_per_token": pricing.get("prompt"),
                           "completion_price_per_token": pricing.get("completion"),
                           "supported_parameters": normalized_parameters,
                           "supports_tools": "tools" in normalized_parameters})
        return result

    def coding_model_candidates(self, limit: int = 16) -> list[dict[str, Any]]:
        """Return a bounded, price-ranked set of priced models that advertise tools."""
        if self.provider == "omniroute" and self.free_only:
            return [{**profile, "context_length": None, "input_per_million": 0.0,
                     "output_per_million": 0.0} for profile in OMNIROUTE_FREE_PROFILES]
        eligible = []
        for row in self.available_models():
            if not row.get("supports_tools"):
                continue
            try:
                prompt = float(row["prompt_price_per_token"])
                completion = float(row["completion_price_per_token"])
            except (KeyError, TypeError, ValueError):
                continue
            if not math.isfinite(prompt) or not math.isfinite(completion) or prompt < 0 or completion < 0:
                continue
            eligible.append({"id": row["id"], "name": row.get("name") or row["id"],
                             "context_length": row.get("context_length"),
                             "input_per_million": prompt * 1_000_000,
                             "output_per_million": completion * 1_000_000})
        eligible.sort(key=lambda row: (row["input_per_million"] * 2 + row["output_per_million"], row["id"]))
        cap = max(1, min(int(limit), 32))
        if len(eligible) <= cap:
            return eligible
        # Include inexpensive choices and evenly spaced higher-cost choices so the CEO
        # can trade quality/context for cost without receiving an unbounded catalog.
        indexes = {round(i * (len(eligible) - 1) / (cap - 1)) for i in range(cap)} if cap > 1 else {0}
        return [eligible[i] for i in sorted(indexes)]

    def _routes_for(self, role: str) -> tuple[str, ...]:
        candidates = self.routes.get(role) or self.routes.get("default")
        if not candidates:
            raise ModelRouterError(f"No model route for role {role!r}; configure ADC_MODEL_ROUTES_JSON.")
        return candidates

    def routes_for(self, role: str) -> tuple[str, ...]:
        """Expose the configured role route for validated internal orchestration."""
        return self._routes_for(role)

    @staticmethod
    def _pricing(model: dict[str, Any], model_id: str) -> tuple[float, float]:
        prices = model.get("pricing") or {}
        try:
            prompt, completion = float(prices["prompt"]), float(prices["completion"])
        except (KeyError, TypeError, ValueError):
            raise ModelRouterError(f"Model {model_id!r} has no usable published input/output pricing; refusing unpriced call.") from None
        if not math.isfinite(prompt) or not math.isfinite(completion) or prompt < 0 or completion < 0:
            raise ModelRouterError(f"Model {model_id!r} has invalid pricing; refusing call.")
        return prompt, completion

    def complete(self, *, project_id: str | None, role: str, system_prompt: str,
                 user_prompt: str, max_tokens: int | None = None, purpose: str = "agent completion",
                 models_override: tuple[str, ...] | None = None,
                 max_cost_usd: float | None = None) -> ModelReply:
        if not self.enabled:
            raise ModelRouterError("OpenRouter is disabled; no API request was sent.")
        if not self.api_key:
            raise ModelRouterError("OPENROUTER_API_KEY is not configured; no API request was sent.")
        limit = min(self.max_output_tokens, max(64, int(max_tokens or self.max_output_tokens)))
        routes = tuple(models_override) if models_override is not None else self._routes_for(role)
        if self.provider == "omniroute" and self.free_only:
            if not routes or any(model_id not in OMNIROUTE_FREE_MODEL_IDS for model_id in routes):
                raise ModelRouterError("OmniRoute strict free-only mode accepts only auto/fast, auto/coding, and auto/smart")
        if not routes:
            raise ModelRouterError(f"No eligible model route for role {role!r}.")
        catalog = self._model_catalog()
        errors: list[str] = []
        for model_id in routes:
            model_info = catalog.get(model_id)
            if model_info is None:
                errors.append(f"{model_id}: not listed in current /models catalog")
                continue
            if self.provider == "omniroute" and self.free_only:
                if model_id not in OMNIROUTE_FREE_MODEL_IDS:
                    errors.append(f"{model_id}: blocked by free-only OmniRoute policy")
                    continue
                in_price, out_price = 0.0, 0.0
            else:
                try:
                    in_price, out_price = self._pricing(model_info, model_id)
                except ModelRouterError as exc:
                    errors.append(str(exc))
                    continue
            # UTF-8 byte length is a conservative approximation for text token count.
            prompt_bytes = len((system_prompt + "\n" + user_prompt).encode("utf-8"))
            estimate = (prompt_bytes * in_price + limit * out_price) * 1.25
            if max_cost_usd is not None and estimate > max_cost_usd:
                errors.append(f"{model_id}: estimated call ${estimate:.6f} exceeds the review cap ${max_cost_usd:.6f}")
                continue
            print(
                f"[ADC budget] {purpose}: model={model_id}; estimated reservation=${estimate:.4f}; "
                f"output cap={limit} tokens; monthly limit=${self.budget.budget_usd:.2f}; "
                f"daily limit=${self.budget.daily_budget_usd:.2f}; pause at {self.budget.pause_percent}%.",
                file=sys.stderr,
            )
            try:
                reservation_id = self.budget.reserve(project_id, estimate, self.provider, f"{purpose}; model={model_id}")
            except BudgetExceeded as exc:
                raise ModelRouterError(f"Budget guard stopped the model call: {exc}") from None
            started = time.monotonic()
            request_id = uuid.uuid4().hex
            try:
                request_payload: dict[str, Any] = {
                    "model": model_id,
                    "messages": [{"role": "system", "content": system_prompt},
                                 {"role": "user", "content": user_prompt}],
                    "max_tokens": limit,
                    "temperature": 0.2,
                }
                if self.provider != "deepseek":
                    request_payload["usage"] = {"include": True}
                response = self._request("POST", "/chat/completions", request_payload)
            except ModelRouterError as exc:
                # HTTP errors are explicit failures; network timeouts may have happened after acceptance.
                message = str(exc).lower()
                unknown = ("timed out" in message or "connection failed" in message or
                           "invalid json" in message or
                           any(f"http {status}" in message for status in (500, 502, 503, 504)))
                self.budget.release(reservation_id, unknown=unknown, reason=str(exc))
                errors.append(f"{model_id}: {exc}")
                if unknown:
                    raise ModelRouterError("Call outcome is unknown; budget reservation retained conservatively. " + str(exc)) from None
                continue
            elapsed = int((time.monotonic() - started) * 1000)
            if not isinstance(response, dict):
                self.budget.release(reservation_id, unknown=True, reason="provider response was not a JSON object")
                raise ModelRouterError("OpenRouter returned a malformed response; usage is unknown and the reservation was retained")
            usage = response.get("usage") or {}
            if not isinstance(usage, dict):
                usage = {}
            try:
                input_tokens = max(0, int(usage.get("prompt_tokens") or 0))
                output_tokens = max(0, int(usage.get("completion_tokens") or 0))
                provider_cost_raw = usage.get("cost")
                provider_cost = None if provider_cost_raw is None else float(provider_cost_raw)
            except (TypeError, ValueError, OverflowError):
                input_tokens = output_tokens = 0
                provider_cost = None
            if provider_cost is not None and math.isfinite(provider_cost) and provider_cost >= 0:
                cost, billing_source = provider_cost, "provider_reported"
            elif input_tokens or output_tokens:
                cost = input_tokens * in_price + output_tokens * out_price
                billing_source = "estimated_from_tokens_and_published_pricing"
            else:
                # HTTP 200 does not mean a call was free. Keep the reservation if the
                # provider's response cannot establish whether billable usage occurred.
                self.budget.release(reservation_id, unknown=True, reason="provider omitted or invalid usage/cost")
                raise ModelRouterError("The model responded but usage/cost was omitted or invalid; estimated reservation retained. Check provider billing.")
            if not math.isfinite(cost) or cost < 0:
                self.budget.release(reservation_id, unknown=True, reason="calculated provider cost was invalid")
                raise ModelRouterError("OpenRouter usage contained an invalid cost; estimated reservation retained")
            self.budget.settle(reservation_id, cost, purpose=f"{purpose}; model={response.get('model', model_id)}; request_id={response.get('id', request_id)}",
                               actual_source=billing_source)
            if self.provider == "omniroute" and self.free_only and cost > 1e-12:
                raise ModelRouterError("Free-only OmniRoute route reported a positive usage charge; charge was recorded and further work stopped")
            if max_cost_usd is not None and cost > max_cost_usd + 1e-12:
                raise ModelRouterError("Provider-reported charge exceeded the review call cap; actual spend was recorded")
            choices = response.get("choices") or []
            if not choices or not isinstance(choices[0], dict) or not isinstance(choices[0].get("message"), dict):
                raise ModelRouterError(f"{model_id}: response contained no assistant message; provider usage was recorded")
            content = choices[0]["message"].get("content", "")
            if not isinstance(content, str):
                raise ModelRouterError(f"{model_id}: response content was not text; provider usage was recorded")
            actual_model = str(response.get("model") or model_id)
            return ModelReply(content, actual_model, str(response.get("id") or request_id), input_tokens,
                              output_tokens, cost, billing_source, elapsed)
        raise ModelRouterError("No configured model route succeeded: " + "; ".join(errors[:6]))