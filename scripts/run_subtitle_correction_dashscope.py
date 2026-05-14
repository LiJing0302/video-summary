#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
from openai import OpenAI


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_ENV_PATH = ROOT_DIR / ".env"
SRT_TIMESTAMP = re.compile(
    r"(?P<start>\d{2}:\d{2}:\d{2},\d{3})\s+-->\s+(?P<end>\d{2}:\d{2}:\d{2},\d{3})"
)


@dataclass
class RawSubtitle:
    index: int
    start_ms: int
    end_ms: int
    text: str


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


def parse_srt_timestamp(value: str) -> int:
    hours, minutes, rest = value.split(":")
    seconds, millis = rest.split(",")
    return (
        int(hours) * 3600 * 1000
        + int(minutes) * 60 * 1000
        + int(seconds) * 1000
        + int(millis)
    )


def parse_srt(path: Path) -> list[RawSubtitle]:
    content = path.read_text(encoding="utf-8").strip()
    if not content:
        return []
    blocks = re.split(r"\n\s*\n", content)
    items: list[RawSubtitle] = []
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 3:
            continue
        try:
            index = int(lines[0])
        except ValueError:
            continue
        match = SRT_TIMESTAMP.match(lines[1])
        if not match:
            continue
        items.append(
            RawSubtitle(
                index=index,
                start_ms=parse_srt_timestamp(match.group("start")),
                end_ms=parse_srt_timestamp(match.group("end")),
                text=" ".join(lines[2:]).strip(),
            )
        )
    return items


def chunk_sequence(items: list[RawSubtitle], size: int) -> list[list[RawSubtitle]]:
    size = max(1, size)
    return [items[index : index + size] for index in range(0, len(items), size)]


def subtitle_prompt_lines(subtitles: list[RawSubtitle]) -> str:
    return "\n".join(
        f"{item.index}. [{item.start_ms}-{item.end_ms}] {item.text}" for item in subtitles
    )


def build_messages(batch: list[RawSubtitle]) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "你是视频字幕校正助手。请仅基于输入字幕输出严格 JSON。"
                "修正明显同音字、专有名词、英文大小写、断句和标点，但不要改变原意，不要补充原字幕没有的信息。"
                "返回条目数、顺序、index 必须与输入完全一致。"
            ),
        },
        {
            "role": "user",
            "content": (
                "请输出 JSON，格式如下："
                '{"items":[{"index":1,"text":"校正后的字幕文本","language":"zh"}]}。\n'
                "字幕如下：\n"
                f"{subtitle_prompt_lines(batch)}"
            ),
        },
    ]


def format_timestamp(value_ms: int) -> str:
    hours = value_ms // 3600000
    minutes = (value_ms % 3600000) // 60000
    seconds = (value_ms % 60000) // 1000
    millis = value_ms % 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def write_srt(output_path: Path, subtitles: list[RawSubtitle]) -> None:
    lines: list[str] = []
    for item in subtitles:
        lines.extend(
            [
                str(item.index),
                f"{format_timestamp(item.start_ms)} --> {format_timestamp(item.end_ms)}",
                item.text,
                "",
            ]
        )
    output_path.write_text("\n".join(lines), encoding="utf-8")


def log(message: str) -> None:
    print(message, flush=True)


def extract_content(response: object) -> str:
    if not getattr(response, "choices", None):
        raise RuntimeError(f"LLM response missing choices: {response.model_dump()}")
    message = response.choices[0].message
    content = getattr(message, "content", None)
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError(f"LLM response missing content: {response.model_dump()}")
    return content


def main() -> int:
    parser = argparse.ArgumentParser(description="使用阿里百炼 OpenAI SDK 兼容接口执行字幕矫正")
    parser.add_argument("input_srt", help="输入 raw.srt 路径")
    parser.add_argument("output_srt", nargs="?", help="输出 corrected.srt 路径")
    parser.add_argument("--env-file", default=str(DEFAULT_ENV_PATH), help="环境变量文件路径")
    parser.add_argument("--model", default=os.environ.get("LLM_MODEL", "qwen-plus"))
    parser.add_argument("--base-url", default=os.environ.get("LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"))
    parser.add_argument("--api-key", default=os.environ.get("DASHSCOPE_API_KEY") or os.environ.get("LLM_API_KEY") or "")
    parser.add_argument("--batch-size", type=int, default=int(os.environ.get("LLM_TRANSCRIPT_BATCH_SIZE", "20")))
    parser.add_argument("--temperature", type=float, default=float(os.environ.get("LLM_TEMPERATURE", "0.2")))
    parser.add_argument("--max-completion-tokens", type=int, default=int(os.environ.get("LLM_MAX_OUTPUT_TOKENS", "4000")))
    parser.add_argument("--trust-env", action="store_true", help="允许 SDK 读取系统代理等环境变量")
    args = parser.parse_args()

    load_dotenv_file(Path(args.env_file))
    api_key = args.api_key or os.environ.get("DASHSCOPE_API_KEY") or os.environ.get("LLM_API_KEY") or ""
    model = args.model or os.environ.get("LLM_MODEL", "qwen-plus")
    base_url = args.base_url or os.environ.get("LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    if not api_key:
        raise SystemExit("Missing DASHSCOPE_API_KEY or LLM_API_KEY")

    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
        http_client=httpx.Client(trust_env=args.trust_env, timeout=180.0),
    )

    input_path = Path(args.input_srt).resolve()
    output_path = (
        Path(args.output_srt).resolve()
        if args.output_srt
        else input_path.with_name(f"{input_path.stem}.dashscope.corrected.srt")
    )

    subtitles = parse_srt(input_path)
    if not subtitles:
        raise SystemExit(f"SRT is empty or invalid: {input_path}")

    batches = chunk_sequence(subtitles, args.batch_size)
    corrected: list[RawSubtitle] = []

    log(f"input_path={input_path}")
    log(f"output_path={output_path}")
    log(f"base_url={base_url}")
    log(f"model={model}")
    log(f"input_subtitles={len(subtitles)}")
    log(f"batch_size={args.batch_size}")
    log(f"batch_count={len(batches)}")

    for batch_index, batch in enumerate(batches, start=1):
        started_at = time.time()
        first_index = batch[0].index
        last_index = batch[-1].index
        log(
            f"[batch {batch_index}/{len(batches)}] start subtitle_index={first_index}-{last_index} items={len(batch)}"
        )
        try:
            completion = client.chat.completions.create(
                model=model,
                messages=build_messages(batch),
                temperature=args.temperature,
                max_completion_tokens=args.max_completion_tokens,
            )
            content = extract_content(completion)
            payload = json.loads(content)
            item_map = {
                int(item.get("index", -1)): item
                for item in payload.get("items", [])
                if isinstance(item, dict)
            }
            corrected_batch: list[RawSubtitle] = []
            for raw in batch:
                item = item_map.get(raw.index, {})
                corrected_text = str(item.get("text", "")).strip() or raw.text
                corrected_batch.append(
                    RawSubtitle(
                        index=raw.index,
                        start_ms=raw.start_ms,
                        end_ms=raw.end_ms,
                        text=corrected_text,
                    )
                )
            corrected.extend(corrected_batch)
            changed_in_batch = sum(
                1 for before, after in zip(batch, corrected_batch) if before.text != after.text
            )
            elapsed = time.time() - started_at
            log(
                f"[batch {batch_index}/{len(batches)}] ok elapsed={elapsed:.2f}s changed={changed_in_batch}"
            )
        except Exception as exc:  # noqa: BLE001
            corrected.extend(batch)
            elapsed = time.time() - started_at
            log(
                f"[batch {batch_index}/{len(batches)}] fallback elapsed={elapsed:.2f}s error={exc}"
            )

    write_srt(output_path, corrected)
    changed_count = sum(1 for before, after in zip(subtitles, corrected) if before.text != after.text)
    log(f"output_subtitles={len(corrected)}")
    log(f"changed_count={changed_count}")
    log(f"done output_path={output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
