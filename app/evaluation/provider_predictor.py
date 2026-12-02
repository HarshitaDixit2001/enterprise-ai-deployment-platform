"""OpenAI-compatible chat-completions predictor for evaluation."""

import json
import math
import os
from time import perf_counter

import httpx

from app.evaluation.dataset import EvaluationCase
from app.evaluation.experiment_config import (
    DEFAULT_CLASSIFICATION_PROMPT,
    ExperimentConfig,
    PromptConfig,
    ProviderConfig,
)
from app.evaluation.runner import Prediction


DEFAULT_PROVIDER_TIMEOUT_SECONDS = 180.0


class ProviderRequestError(RuntimeError):
    """Raised when a provider request cannot be completed safely."""


class ProviderResponseError(RuntimeError):
    """Raised when a provider response is invalid or incomplete."""


def _provider_timeout_seconds() -> float:
    """Return a validated provider HTTP timeout."""

    raw_timeout = os.environ.get(
        "AI_PROVIDER_TIMEOUT_SECONDS",
        str(DEFAULT_PROVIDER_TIMEOUT_SECONDS),
    )

    try:
        timeout_seconds = float(raw_timeout)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(
            "AI_PROVIDER_TIMEOUT_SECONDS must be a positive number."
        ) from exc

    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise RuntimeError(
            "AI_PROVIDER_TIMEOUT_SECONDS must be a positive number."
        )

    return timeout_seconds


def _load_provider_config() -> ProviderConfig:
    try:
        return ProviderConfig(
            provider_name=os.environ.get(
                "AI_PROVIDER_NAME",
                "openai-compatible",
            ),
            base_url=os.environ["AI_PROVIDER_BASE_URL"],
            api_key=os.environ["AI_PROVIDER_API_KEY"],
            model_name=os.environ["AI_PROVIDER_MODEL"],
            input_usd_per_million=os.environ[
                "AI_PROVIDER_INPUT_USD_PER_MILLION"
            ],
            output_usd_per_million=os.environ[
                "AI_PROVIDER_OUTPUT_USD_PER_MILLION"
            ],
        )
    except (KeyError, ValueError) as exc:
        raise RuntimeError(
            "Configure AI_PROVIDER_BASE_URL, AI_PROVIDER_API_KEY, "
            "AI_PROVIDER_MODEL, and provider token-pricing settings."
        ) from exc


def predict_with_provider(
    case: EvaluationCase,
    config: ExperimentConfig | None = None,
) -> Prediction:
    """Predict using explicit experiment configuration or environment defaults."""

    if config is not None:
        provider = config.provider
        prompt = config.prompt
    else:
        provider = _load_provider_config()
        prompt = PromptConfig(
            prompt_version="legacy-default-v1",
            template=DEFAULT_CLASSIFICATION_PROMPT,
        )

    timeout_seconds = _provider_timeout_seconds()
    started = perf_counter()

    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            response = client.post(
                f"{provider.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {provider.api_key}"
                },
                json={
                    "model": provider.model_name,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "system",
                            "content": prompt.template,
                        },
                        {
                            "role": "user",
                            "content": json.dumps(
                                {"feedback": case.input}
                            ),
                        },
                    ],
                },
            )
            response.raise_for_status()
            payload = response.json()

    except httpx.TimeoutException as exc:
        raise ProviderRequestError(
            "Provider request timed out."
        ) from exc

    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderRequestError(
            "Provider request failed or returned invalid JSON."
        ) from exc

    latency_ms = (perf_counter() - started) * 1000

    try:
        message = payload["choices"][0]["message"]["content"]
        result = json.loads(message)
        category = result["category"]
        priority = result["priority"]
        usage = payload["usage"]
        input_tokens = usage["prompt_tokens"]
        output_tokens = usage["completion_tokens"]

    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ProviderResponseError(
            "Provider response is missing classification or token-usage data."
        ) from exc

    if not isinstance(category, str) or not category.strip():
        raise ProviderResponseError(
            "Provider returned an invalid category."
        )

    if not isinstance(priority, str) or not priority.strip():
        raise ProviderResponseError(
            "Provider returned an invalid priority."
        )

    if (
        isinstance(input_tokens, bool)
        or not isinstance(input_tokens, int)
        or input_tokens < 0
        or isinstance(output_tokens, bool)
        or not isinstance(output_tokens, int)
        or output_tokens < 0
    ):
        raise ProviderResponseError(
            "Provider returned invalid token counts."
        )

    input_rate = provider.input_usd_per_million
    output_rate = provider.output_usd_per_million

    cost_usd = (
        input_tokens * input_rate
        + output_tokens * output_rate
    ) / 1_000_000

    return Prediction(
        case_id=case.case_id,
        predicted_category=category.strip(),
        predicted_priority=priority.strip(),
        latency_ms=latency_ms,
        cost_usd=cost_usd,
        safety_score=None,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
