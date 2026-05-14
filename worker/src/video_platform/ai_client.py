from __future__ import annotations

import json
import os
import re
import socket
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    api_key: str
    model: str
    api_format: str
    timeout_seconds: int
    temperature: float
    max_output_tokens: int
    retry_attempts: int
    retry_backoff_seconds: float


def get_llm_config() -> LLMConfig | None:
    api_key = (
        os.environ.get("LLM_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("API_KEY")
        or ""
    ).strip()
    model = (
        os.environ.get("LLM_MODEL")
        or os.environ.get("OPENAI_MODEL")
        or os.environ.get("MODEL")
        or ""
    ).strip()
    base_url = (
        os.environ.get("LLM_BASE_URL")
        or os.environ.get("OPENAI_BASE_URL")
        or os.environ.get("OPENAI_API_BASE")
        or ""
    ).strip()
    if not api_key or not model:
        return None
    if not base_url:
        base_url = "https://api.openai.com/"
    api_format = (os.environ.get("LLM_API_FORMAT") or "responses").strip() or "responses"
    if api_format not in {"responses", "chat_completions"}:
        raise RuntimeError(
            "Unsupported LLM_API_FORMAT. Expected 'responses' or 'chat_completions'."
        )

    timeout_seconds = int(os.environ.get("LLM_TIMEOUT_SECONDS", "120"))
    temperature = float(os.environ.get("LLM_TEMPERATURE", "0.2"))
    max_output_tokens = int(os.environ.get("LLM_MAX_OUTPUT_TOKENS", "4000"))
    retry_attempts = max(1, int(os.environ.get("LLM_RETRY_ATTEMPTS", "3")))
    retry_backoff_seconds = max(
        0.0, float(os.environ.get("LLM_RETRY_BACKOFF_SECONDS", "2"))
    )
    return LLMConfig(
        base_url=base_url.rstrip("/"),
        api_key=api_key,
        model=model,
        api_format=api_format,
        timeout_seconds=timeout_seconds,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        retry_attempts=retry_attempts,
        retry_backoff_seconds=retry_backoff_seconds,
    )


def llm_enabled() -> bool:
    return get_llm_config() is not None


def _strip_json_fence(text: str) -> str:
    stripped = text.strip()
    fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, re.DOTALL | re.IGNORECASE)
    if fenced:
        stripped = fenced.group(1).strip()
    if "{" in stripped and "}" in stripped:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start >= 0 and end > start:
            stripped = stripped[start : end + 1]
    return stripped


def parse_json_object(text: str) -> dict[str, Any]:
    payload = _strip_json_fence(text)
    return json.loads(payload)


def _sleep_before_retry(attempt_index: int, base_delay: float) -> None:
    if base_delay <= 0:
        return
    time.sleep(base_delay * (2 ** attempt_index))


def _error_message_indicates_retryable(detail: str) -> bool:
    lowered = detail.lower()
    retryable_markers = (
        "upstream stream ended without a terminal response event",
        "upstream stream ended",
        "stream ended without a terminal response event",
        "connection reset",
        "timeout",
        "temporarily unavailable",
        "server overloaded",
        "bad gateway",
        "gateway timeout",
        "service unavailable",
        "internal server error",
    )
    return any(marker in lowered for marker in retryable_markers)


def _should_retry_http_error(status_code: int, detail: str) -> bool:
    if status_code in {408, 409, 425, 429} or status_code >= 500:
        return True
    return _error_message_indicates_retryable(detail)


def _build_request(config: LLMConfig, body: dict[str, Any]) -> Request:
    endpoint = "/responses" if config.api_format == "responses" else "/chat/completions"
    return Request(
        f"{config.base_url}{endpoint}",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )


def _extract_responses_output_text(payload: dict[str, Any]) -> str:
    chunks: list[str] = []
    for item in payload.get("output", []) or []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for content in item.get("content", []) or []:
            if not isinstance(content, dict):
                continue
            text = content.get("text")
            if content.get("type") == "output_text" and isinstance(text, str):
                chunks.append(text)
    return "".join(chunks).strip()


def chat_completion(messages: list[dict[str, str]], *, temperature: float | None = None) -> str:
    config = get_llm_config()
    if not config:
        raise RuntimeError("LLM is not configured")

    request_temperature = config.temperature if temperature is None else temperature
    if config.api_format == "responses":
        body = {
            "model": config.model,
            "input": messages,
            "temperature": request_temperature,
            "text": {
                "format": {
                    "type": "json_object",
                }
            },
        }
        if config.max_output_tokens > 0:
            body["max_output_tokens"] = config.max_output_tokens
    else:
        body = {
            "model": config.model,
            "messages": messages,
            "temperature": request_temperature,
            "stream": False,
        }
        if config.max_output_tokens > 0:
            body["max_tokens"] = config.max_output_tokens

    last_error: Exception | None = None
    for attempt_index in range(config.retry_attempts):
        request = _build_request(config, body)
        try:
            with urlopen(request, timeout=config.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
            error_payload = payload.get("error")
            if isinstance(error_payload, dict):
                detail = json.dumps(error_payload, ensure_ascii=False)
                if attempt_index + 1 < config.retry_attempts and _error_message_indicates_retryable(detail):
                    _sleep_before_retry(attempt_index, config.retry_backoff_seconds)
                    continue
                raise RuntimeError(f"LLM request failed: {detail}")
            if config.api_format == "responses":
                content = _extract_responses_output_text(payload)
                if not content:
                    raise RuntimeError(f"LLM response missing output text: {payload}")
                return content
            choices = payload.get("choices") or []
            if not choices:
                raise RuntimeError(f"LLM response missing choices: {payload}")
            message = choices[0].get("message") or {}
            content = message.get("content")
            if not isinstance(content, str) or not content.strip():
                raise RuntimeError(f"LLM response missing content: {payload}")
            return content
        except HTTPError as exc:  # pragma: no cover - network dependent
            detail = exc.read().decode("utf-8", errors="ignore") if exc.fp else str(exc)
            last_error = exc
            if attempt_index + 1 < config.retry_attempts and _should_retry_http_error(exc.code, detail):
                _sleep_before_retry(attempt_index, config.retry_backoff_seconds)
                continue
            raise RuntimeError(f"LLM request failed: {detail}") from exc
        except (URLError, TimeoutError, socket.timeout) as exc:  # pragma: no cover - network dependent
            last_error = exc
            if attempt_index + 1 < config.retry_attempts:
                _sleep_before_retry(attempt_index, config.retry_backoff_seconds)
                continue
            raise RuntimeError(f"LLM connection failed: {exc}") from exc
        except RuntimeError as exc:
            last_error = exc
            if attempt_index + 1 < config.retry_attempts and _error_message_indicates_retryable(str(exc)):
                _sleep_before_retry(attempt_index, config.retry_backoff_seconds)
                continue
            raise
    raise RuntimeError(f"LLM request failed after retries: {last_error}")


def chat_json(messages: list[dict[str, str]], *, temperature: float | None = None) -> dict[str, Any]:
    return parse_json_object(chat_completion(messages, temperature=temperature))
