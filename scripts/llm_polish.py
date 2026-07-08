"""Safe OpenAI-compatible chat completion client for report intelligence."""

from __future__ import annotations

import os
from typing import Any

import requests


def call_openai_compatible(messages: list[dict[str, str]], config: dict[str, Any]) -> dict[str, str | None]:
    """Call an OpenAI-compatible chat completion endpoint without raising.

    The returned dict is always shaped as {"content": str | None, "error": str | None}.
    Error strings are intentionally short and never include response bodies or secrets.
    """
    base_url_env = config.get("base_url_env") or "NEWAPI_BASE_URL"
    api_key_env = config.get("api_key_env") or "NEWAPI_API_KEY"
    model_env = config.get("model_env") or "RADAR_LLM_MODEL"

    base_url = (os.getenv(base_url_env) or "").strip()
    api_key = (os.getenv(api_key_env) or "").strip()
    model = (os.getenv(model_env) or "").strip() or str(config.get("model") or "").strip()
    if not base_url:
        return {"content": None, "error": "missing_base_url"}
    if not api_key:
        return {"content": None, "error": "missing_api_key"}
    if not model:
        return {"content": None, "error": "missing_model"}

    payload = {
        "model": model,
        "messages": messages,
        "temperature": float(config.get("temperature", 0.2)),
    }
    if config.get("max_output_tokens"):
        payload["max_tokens"] = int(config["max_output_tokens"])
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        response = requests.post(
            f"{base_url.rstrip('/')}/chat/completions",
            headers=headers,
            json=payload,
            timeout=int(config.get("timeout_seconds") or 10),
        )
    except requests.exceptions.Timeout:
        return {"content": None, "error": "timeout"}
    except requests.exceptions.RequestException:
        return {"content": None, "error": "request_error"}

    if response.status_code >= 400:
        return {"content": None, "error": f"http_{response.status_code}"}

    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        return {"content": None, "error": "invalid_response"}

    content = str(content).strip()
    if not content:
        return {"content": None, "error": "empty_response"}
    return {"content": content, "error": None}
