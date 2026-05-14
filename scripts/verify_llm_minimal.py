#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_ENV_PATH = ROOT_DIR / ".env"


def load_dotenv_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key or key in os.environ:
            continue
        if (value.startswith('"') and value.endswith('"')) or (
            value.startswith("'") and value.endswith("'")
        ):
            value = value[1:-1]
        os.environ[key] = value


def get_config() -> dict[str, str]:
    env_path = Path(os.environ.get("LLM_ENV_FILE", DEFAULT_ENV_PATH))
    load_dotenv_file(env_path)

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
        or "https://api.openai.com/v1"
    ).strip()

    return {
        "api_key": api_key,
        "model": model,
        "base_url": base_url.rstrip("/"),
        "env_path": str(env_path),
    }


def mask_secret(value: str) -> str:
    if len(value) <= 10:
        return "*" * len(value)
    return f"{value[:6]}...{value[-4:]}"


def request_json(
    method: str,
    url: str,
    *,
    api_key: str,
    timeout_seconds: int,
    payload: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any] | list[Any] | str]:
    data = None
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = Request(url, data=data, headers=headers, method=method)
    with urlopen(request, timeout=timeout_seconds) as response:
        status = getattr(response, "status", response.getcode())
        raw_body = response.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw_body)
        except json.JSONDecodeError:
            parsed = raw_body
        return status, parsed


def print_json(label: str, payload: Any) -> None:
    print(f"{label}:")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="最小化验证 LLM 接口是否可用，不走 OCR/分析业务逻辑。"
    )
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--skip-models", action="store_true")
    parser.add_argument("--prompt", default="Reply with exactly OK")
    args = parser.parse_args()

    config = get_config()
    api_key = config["api_key"]
    model = config["model"]
    base_url = config["base_url"]

    print("LLM config")
    print(f"  env file: {config['env_path']}")
    print(f"  base url: {base_url}")
    print(f"  model: {model or '<missing>'}")
    print(f"  api key: {mask_secret(api_key) if api_key else '<missing>'}")

    if not api_key or not model:
        print("缺少 LLM_API_KEY 或 LLM_MODEL，无法继续验证。", file=sys.stderr)
        return 2

    if not args.skip_models:
        print("\n[1/2] GET /models")
        try:
            status, payload = request_json(
                "GET",
                f"{base_url}/models",
                api_key=api_key,
                timeout_seconds=args.timeout,
            )
            print(f"status: {status}")
            if isinstance(payload, dict) and isinstance(payload.get("data"), list):
                print(f"models returned: {len(payload['data'])}")
                first_ids = [
                    item.get("id")
                    for item in payload["data"][:10]
                    if isinstance(item, dict) and item.get("id")
                ]
                print(f"sample model ids: {first_ids}")
            else:
                print_json("payload", payload)
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
            print(f"HTTPError {exc.code}: {detail}", file=sys.stderr)
            return 1
        except URLError as exc:
            print(f"URLError: {exc}", file=sys.stderr)
            return 1
        except Exception as exc:  # noqa: BLE001
            print(f"Unexpected error: {exc}", file=sys.stderr)
            return 1

    print("\n[2/2] POST /chat/completions")
    body = {
        "model": model,
        "messages": [{"role": "user", "content": args.prompt}],
        "stream": False,
        "temperature": 0,
        "max_tokens": 16,
    }
    print_json("request", body)

    failures = 0
    for index in range(args.repeat):
        print(f"\nAttempt {index + 1}/{args.repeat}")
        started_at = time.time()
        try:
            status, payload = request_json(
                "POST",
                f"{base_url}/chat/completions",
                api_key=api_key,
                timeout_seconds=args.timeout,
                payload=body,
            )
            elapsed = time.time() - started_at
            print(f"status: {status}")
            print(f"elapsed_seconds: {elapsed:.2f}")
            print_json("response", payload)
        except HTTPError as exc:
            failures += 1
            elapsed = time.time() - started_at
            detail = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
            print(f"status: {exc.code}")
            print(f"elapsed_seconds: {elapsed:.2f}")
            print(f"error_body: {detail}")
        except URLError as exc:
            failures += 1
            elapsed = time.time() - started_at
            print(f"elapsed_seconds: {elapsed:.2f}")
            print(f"connection_error: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            elapsed = time.time() - started_at
            print(f"elapsed_seconds: {elapsed:.2f}")
            print(f"unexpected_error: {exc}")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
