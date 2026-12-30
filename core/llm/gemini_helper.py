"""Shared Gemini API key and generate_content helper for MAX actions and core."""
from __future__ import annotations

from typing import Any

from memory.config_manager import get_gemini_key

DEFAULT_TEXT_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3.7-flash",
)
DEFAULT_LITE_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-flash-lite-latest",
)


def require_gemini_api_key() -> str:
    """Return the configured Gemini API key from secure storage or environment."""
    key = get_gemini_key()
    if not key or not key.strip():
        raise RuntimeError(
            "Gemini API key is missing from secure storage. Configure it in MAX setup or GEMINI_API_KEY."
        )
    return key.strip()


def make_gemini_client(
    api_key: str | None = None,
    *,
    api_version: str = "v1beta",
    timeout_ms: int = 20_000,
):
    """Build a google.genai.Client configured for current v1beta Gemini models."""
    from google import genai

    resolved = (api_key or "").strip() or require_gemini_api_key()
    return genai.Client(
        api_key=resolved,
        http_options={"api_version": api_version, "timeout": timeout_ms},
    )


def generate_content(
    contents: Any,
    *,
    model: str | None = None,
    models: tuple[str, ...] | None = None,
    config: Any = None,
    api_key: str | None = None,
    api_version: str = "v1beta",
):
    """Run generate_content with model fallback on transient unavailability/404."""
    client = make_gemini_client(api_key=api_key, api_version=api_version)
    candidates = tuple(dict.fromkeys(([model] if model else []) + list(models or DEFAULT_TEXT_MODELS)))
    last_error: Exception | None = None
    for idx, model_name in enumerate(candidates):
        try:
            kwargs: dict[str, Any] = {"model": model_name, "contents": contents}
            if config is not None:
                kwargs["config"] = config
            return client.models.generate_content(**kwargs)
        except Exception as exc:
            last_error = exc
            msg = str(exc).upper()
            retryable = any(
                marker in msg
                for marker in ("404", "NOT_FOUND", "503", "UNAVAILABLE", "504", "DEADLINE_EXCEEDED")
            )
            if retryable and idx + 1 < len(candidates):
                continue
            raise
    if last_error is not None:
        raise last_error
    raise RuntimeError("No Gemini candidate models configured.")
