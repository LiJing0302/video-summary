#!/usr/bin/env python3
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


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


def get_config() -> dict[str, Any]:
    env_path = Path(os.environ.get("LLM_ENV_FILE", DEFAULT_ENV_PATH))
    load_dotenv_file(env_path)
    return {
        "env_path": str(env_path),
        "api_key": (
            os.environ.get("LLM_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
            or os.environ.get("API_KEY")
            or ""
        ).strip(),
        "model": (
            os.environ.get("LLM_MODEL")
            or os.environ.get("OPENAI_MODEL")
            or os.environ.get("MODEL")
            or ""
        ).strip(),
        "base_url": (
            os.environ.get("LLM_BASE_URL")
            or os.environ.get("OPENAI_BASE_URL")
            or os.environ.get("OPENAI_API_BASE")
            or "https://api.openai.com/"
        ).strip().rstrip("/"),
        "temperature": float(os.environ.get("LLM_TEMPERATURE", "0.2")),
        "max_output_tokens": int(os.environ.get("LLM_MAX_OUTPUT_TOKENS", "4000")),
        "batch_size": max(8, int(os.environ.get("LLM_TRANSCRIPT_BATCH_SIZE", "40"))),
        "analysis_max_chars": max(4000, int(os.environ.get("LLM_ANALYSIS_MAX_CHARS", "60000"))),
        "api_format": os.environ.get("LLM_API_FORMAT", "chat_completions").strip() or "chat_completions",
    }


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


def normalize_text(text: str) -> str:
    normalized = re.sub(r"\b([Aa])\s+([Ii])\b", r"\1\2", text)
    return re.sub(r"\s+", " ", normalized).strip()


def chunk_sequence(items: Sequence[Any], size: int) -> list[list[Any]]:
    return [list(items[index : index + size]) for index in range(0, len(items), size)]


def subtitle_prompt_lines(subtitles: Sequence[RawSubtitle]) -> str:
    return "\n".join(
        f"{item.index}. [{item.start_ms}-{item.end_ms}] {item.text}" for item in subtitles
    )


def build_correction_messages(batch: Sequence[RawSubtitle]) -> list[dict[str, str]]:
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


def build_analysis_text(subtitles: Sequence[RawSubtitle], max_chars: int) -> str:
    lines: list[str] = []
    total_chars = 0
    for idx, subtitle in enumerate(subtitles):
        line = f"{idx}. [{subtitle.start_ms / 1000:.3f}-{subtitle.end_ms / 1000:.3f}] {normalize_text(subtitle.text)}"
        if lines and total_chars + len(line) + 1 > max_chars:
            break
        lines.append(line)
        total_chars += len(line) + 1
    return "\n".join(lines)


def build_analysis_messages(subtitles: Sequence[RawSubtitle], max_chars: int) -> list[dict[str, str]]:
    transcript_text = build_analysis_text(subtitles, max_chars)
    return [
        {
            "role": "system",
            "content": (
                "你是视频分析平台的资深内容分析助手。"
                "请仅基于输入字幕输出严格 JSON，不要输出 Markdown，不要套用固定样例，不要编造未出现的事实。"
                "目标是生成适合视频分析页面展示的结构化结果，包括：全文总结、按主题归纳、按时间线归纳、字幕脚本联动信息。"
                "章节和主题必须引用字幕片段范围，startIndex/endIndex 采用 0-based 闭区间索引。"
            ),
        },
        {
            "role": "user",
            "content": (
                "请输出 JSON，格式如下："
                "{"
                '"summary":{"shortAbstract":"","fullAbstract":"","creatorIntent":"","audience":[],"tags":[]},'
                '"chapters":[{"title":"","summary":"","takeaway":"","keywords":[],"startIndex":0,"endIndex":10}],'
                '"topics":[{"label":"","summary":"","keywords":[],"evidenceQuotes":[],"relatedChapterTitles":[],"startIndex":0,"endIndex":10}],'
                '"highlights":[{"text":"","icon":"✨","relatedTopicLabels":[],"startIndex":0,"endIndex":10}],'
                '"quotes":[{"text":"","speaker":"","relatedTopicLabels":[],"startIndex":0,"endIndex":10}],'
                '"glossary":[{"term":"","explanation":"","relatedSegmentIndexes":[0,1]}],'
                '"questions":[{"question":"","answer":"","relatedTopicLabels":[]}],'
                '"insightBundle":{"title":"","overview":"","tags":[],"keywords":[],"entities":[{"name":"","type":"concept"}]}'
                "}。\n"
                "要求："
                "1. `summary.fullAbstract` 写成适合右侧全文总结区域的完整中文总结；"
                "2. `chapters` 用于按时间线归纳；"
                "3. `topics` 用于按主题归纳；"
                "4. 所有引文、术语、问题都必须来自当前字幕内容；"
                "5. 如果视频中英混合，请保留关键英文术语原貌；"
                "6. 不要返回空字符串占位符。\n"
                "字幕如下：\n"
                f"{transcript_text}"
            ),
        },
    ]


def build_summary_only_messages(subtitles: Sequence[RawSubtitle], max_chars: int) -> list[dict[str, str]]:
    transcript_text = build_analysis_text(subtitles, max_chars)
    return [
        {
            "role": "system",
            "content": (
                "你是视频内容总结助手。"
                "请仅基于输入字幕输出严格 JSON，不要输出 Markdown，不要编造未出现的事实。"
            ),
        },
        {
            "role": "user",
            "content": (
                "请输出 JSON，格式如下："
                '{"summary":{"shortAbstract":"","fullAbstract":"","creatorIntent":"","audience":[],"tags":[]}}。\n'
                "要求："
                "1. `summary.shortAbstract` 用一句中文概括；"
                "2. `summary.fullAbstract` 写成完整中文总结；"
                "3. `summary.creatorIntent` 总结创作者意图；"
                "4. `summary.audience` 和 `summary.tags` 输出数组；"
                "5. 不要返回空字符串占位符。\n"
                "字幕如下：\n"
                f"{transcript_text}"
            ),
        },
    ]


def build_analysis_messages_for_chunk(
    subtitles: Sequence[RawSubtitle],
    chunk_index: int,
    total_chunks: int,
    max_chars: int,
) -> list[dict[str, str]]:
    transcript_text = build_analysis_text(subtitles, max_chars)
    return [
        {
            "role": "system",
            "content": (
                "你是视频分析平台的资深内容分析助手。"
                "请仅基于输入字幕输出严格 JSON，不要输出 Markdown，不要套用固定样例，不要编造未出现的事实。"
                "当前只分析整段视频中的一个局部字幕分块。"
                "目标是生成适合后续聚合的结构化结果，包括：分块总结、主题、时间线、字幕证据。"
                "章节和主题必须引用当前分块内的字幕片段范围，startIndex/endIndex 采用当前分块内的 0-based 闭区间索引。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"这是第 {chunk_index + 1}/{total_chunks} 个字幕分块。"
                "请输出 JSON，格式如下："
                "{"
                '"summary":{"shortAbstract":"","fullAbstract":"","creatorIntent":"","audience":[],"tags":[]},'
                '"chapters":[{"title":"","summary":"","takeaway":"","keywords":[],"startIndex":0,"endIndex":10}],'
                '"topics":[{"label":"","summary":"","keywords":[],"evidenceQuotes":[],"relatedChapterTitles":[],"startIndex":0,"endIndex":10}],'
                '"highlights":[{"text":"","icon":"✨","relatedTopicLabels":[],"startIndex":0,"endIndex":10}],'
                '"quotes":[{"text":"","speaker":"","relatedTopicLabels":[],"startIndex":0,"endIndex":10}],'
                '"glossary":[{"term":"","explanation":"","relatedSegmentIndexes":[0,1]}],'
                '"questions":[{"question":"","answer":"","relatedTopicLabels":[]}],'
                '"insightBundle":{"title":"","overview":"","tags":[],"keywords":[],"entities":[{"name":"","type":"concept"}]}'
                "}。\n"
                "要求："
                "1. 只基于当前分块内容分析，不要脑补前后文；"
                "2. 所有引文、术语、问题都必须来自当前分块；"
                "3. 如果某字段确实无法提炼，可以返回空数组，但不要返回空字符串占位符；"
                "4. 如果视频中英混合，请保留关键英文术语原貌。\n"
                "字幕如下：\n"
                f"{transcript_text}"
            ),
        },
    ]


def _extract_output_text_from_responses_payload(payload: dict[str, Any]) -> str:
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


def request_model_response(
    *,
    api_key: str,
    base_url: str,
    model: str,
    temperature: float,
    max_output_tokens: int,
    timeout_seconds: int,
    messages: list[dict[str, str]],
    api_format: str,
) -> tuple[int, dict[str, Any] | str]:
    if api_format == "responses":
        body = {
            "model": model,
            "input": messages,
            "temperature": temperature,
            "text": {
                "format": {
                    "type": "json_object",
                }
            },
        }
        if max_output_tokens > 0:
            body["max_output_tokens"] = max_output_tokens
        endpoint = "/responses"
    else:
        body = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        if max_output_tokens > 0:
            body["max_tokens"] = max_output_tokens
        endpoint = "/chat/completions"

    request = Request(
        f"{base_url}{endpoint}",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urlopen(request, timeout=timeout_seconds) as response:
        status = getattr(response, "status", response.getcode())
        raw_body = response.read().decode("utf-8", errors="replace")
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        return status, raw_body
    if api_format == "responses" and isinstance(payload, dict):
        output_text = _extract_output_text_from_responses_payload(payload)
        if output_text:
            payload = {
                "_responses_raw": payload,
                "choices": [
                    {
                        "message": {
                            "content": output_text,
                        }
                    }
                ],
            }
    return status, payload


def summarize_messages(messages: list[dict[str, str]]) -> dict[str, Any]:
    all_text = "\n".join(message["content"] for message in messages)
    return {
        "message_count": len(messages),
        "char_count": len(all_text),
        "byte_count_utf8": len(all_text.encode("utf-8")),
        "preview": all_text[:400],
    }


def print_payload_summary(label: str, messages: list[dict[str, str]]) -> None:
    summary = summarize_messages(messages)
    print(f"{label} summary")
    for key, value in summary.items():
        if key == "preview":
            print(f"  {key}: {value[:160].replace(chr(10), ' ')}...")
        else:
            print(f"  {key}: {value}")


def run_case(
    *,
    label: str,
    messages: list[dict[str, str]],
    config: dict[str, Any],
    timeout_seconds: int,
) -> bool:
    print(f"\n=== {label} ===")
    print_payload_summary(label, messages)
    started_at = time.time()
    try:
        status, payload = request_model_response(
            api_key=config["api_key"],
            base_url=config["base_url"],
            model=config["model"],
            temperature=config["temperature"],
            max_output_tokens=config["max_output_tokens"],
            timeout_seconds=timeout_seconds,
            messages=messages,
            api_format=config["api_format"],
        )
        elapsed = time.time() - started_at
        print(f"status: {status}")
        print(f"elapsed_seconds: {elapsed:.2f}")
        print(json.dumps(payload, ensure_ascii=False, indent=2)[:6000])
        if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
            return False
        return True
    except HTTPError as exc:
        elapsed = time.time() - started_at
        detail = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        print(f"status: {exc.code}")
        print(f"elapsed_seconds: {elapsed:.2f}")
        print(f"error_body: {detail}")
        return False
    except URLError as exc:
        elapsed = time.time() - started_at
        print(f"elapsed_seconds: {elapsed:.2f}")
        print(f"connection_error: {exc}")
        return False
    except Exception as exc:  # noqa: BLE001
        elapsed = time.time() - started_at
        print(f"elapsed_seconds: {elapsed:.2f}")
        print(f"unexpected_error: {exc}")
        return False


def run_case_result(
    *,
    label: str,
    messages: list[dict[str, str]],
    config: dict[str, Any],
    timeout_seconds: int,
) -> dict[str, Any]:
    summary = summarize_messages(messages)
    started_at = time.time()
    result: dict[str, Any] = {
        "label": label,
        "summary": summary,
        "ok": False,
    }
    try:
        status, payload = request_model_response(
            api_key=config["api_key"],
            base_url=config["base_url"],
            model=config["model"],
            temperature=config["temperature"],
            max_output_tokens=config["max_output_tokens"],
            timeout_seconds=timeout_seconds,
            messages=messages,
            api_format=config["api_format"],
        )
        elapsed = time.time() - started_at
        has_error = isinstance(payload, dict) and isinstance(payload.get("error"), dict)
        result.update(
            {
                "status": status,
                "elapsed_seconds": round(elapsed, 2),
                "payload_preview": json.dumps(payload, ensure_ascii=False)[:1200],
                "ok": not has_error,
            }
        )
        return result
    except HTTPError as exc:
        elapsed = time.time() - started_at
        detail = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        result.update(
            {
                "status": exc.code,
                "elapsed_seconds": round(elapsed, 2),
                "error_body": detail,
            }
        )
        return result
    except URLError as exc:
        elapsed = time.time() - started_at
        result.update(
            {
                "elapsed_seconds": round(elapsed, 2),
                "error_body": f"connection_error: {exc}",
            }
        )
        return result
    except Exception as exc:  # noqa: BLE001
        elapsed = time.time() - started_at
        result.update(
            {
                "elapsed_seconds": round(elapsed, 2),
                "error_body": f"unexpected_error: {exc}",
            }
        )
        return result


def print_case_result(result: dict[str, Any]) -> None:
    print(f"\n=== {result['label']} ===")
    summary = result["summary"]
    print(f"  message_count: {summary['message_count']}")
    print(f"  char_count: {summary['char_count']}")
    print(f"  byte_count_utf8: {summary['byte_count_utf8']}")
    print(f"  ok: {result['ok']}")
    if "status" in result:
        print(f"  status: {result['status']}")
    if "elapsed_seconds" in result:
        print(f"  elapsed_seconds: {result['elapsed_seconds']}")
    if result.get("error_body"):
        print(f"  error_body: {result['error_body'][:2000]}")
    elif result.get("payload_preview"):
        print(f"  payload_preview: {result['payload_preview'][:2000]}")


def run_parallel_cases(
    cases: Sequence[tuple[str, list[dict[str, str]]]],
    *,
    config: dict[str, Any],
    timeout_seconds: int,
    max_workers: int,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(
                run_case_result,
                label=label,
                messages=messages,
                config=config,
                timeout_seconds=timeout_seconds,
            ): label
            for label, messages in cases
        }
        for future in concurrent.futures.as_completed(future_map):
            result = future.result()
            print_case_result(result)
            results.append(result)
    return sorted(results, key=lambda item: item["label"])


def main() -> int:
    parser = argparse.ArgumentParser(description="复现失败项目的真实 LLM 请求")
    parser.add_argument("srt_path", help="项目 raw.srt 的绝对或相对路径")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument(
        "--mode",
        choices=["all", "correction", "analysis", "summary_only"],
        default="all",
    )
    parser.add_argument("--batch-index", type=int, default=-1, help="只跑某个字幕校正批次，0-based")
    parser.add_argument("--parallel-correction", action="store_true", help="字幕校正批次并行请求")
    parser.add_argument("--analysis-chunk-size", type=int, default=0, help="将分析请求按字幕条数拆分")
    parser.add_argument("--parallel-analysis", action="store_true", help="分析分块并行请求")
    parser.add_argument("--max-workers", type=int, default=4)
    parser.add_argument(
        "--api-format",
        choices=["chat_completions", "responses"],
        default="",
        help="切换底层接口格式",
    )
    args = parser.parse_args()

    config = get_config()
    if not config["api_key"] or not config["model"]:
        print("Missing LLM config", file=sys.stderr)
        return 2

    subtitles = parse_srt(Path(args.srt_path))
    if not subtitles:
        print("SRT is empty or invalid", file=sys.stderr)
        return 2

    if args.api_format:
        config["api_format"] = args.api_format

    print("Config")
    print(f"  base_url: {config['base_url']}")
    print(f"  model: {config['model']}")
    print(f"  api_format: {config['api_format']}")
    print(f"  subtitles: {len(subtitles)}")
    print(f"  batch_size: {config['batch_size']}")
    print(f"  analysis_max_chars: {config['analysis_max_chars']}")

    ok = True
    batches = chunk_sequence(subtitles, config["batch_size"])

    if args.mode in {"all", "correction"}:
        if args.batch_index >= 0:
            indexes = [args.batch_index]
        else:
            indexes = list(range(len(batches)))
        correction_cases = [
            (f"correction_batch_{batch_index}", build_correction_messages(batches[batch_index]))
            for batch_index in indexes
        ]
        if args.parallel_correction and len(correction_cases) > 1:
            results = run_parallel_cases(
                correction_cases,
                config=config,
                timeout_seconds=args.timeout,
                max_workers=max(1, min(args.max_workers, len(correction_cases))),
            )
            ok = all(result["ok"] for result in results) and ok
        else:
            for label, messages in correction_cases:
                ok = run_case(
                    label=label,
                    messages=messages,
                    config=config,
                    timeout_seconds=args.timeout,
                ) and ok

    if args.mode in {"all", "analysis"}:
        if args.analysis_chunk_size > 0:
            analysis_batches = chunk_sequence(subtitles, args.analysis_chunk_size)
            analysis_cases = [
                (
                    f"analysis_chunk_{index}",
                    build_analysis_messages_for_chunk(
                        batch,
                        index,
                        len(analysis_batches),
                        config["analysis_max_chars"],
                    ),
                )
                for index, batch in enumerate(analysis_batches)
            ]
            if args.parallel_analysis and len(analysis_cases) > 1:
                results = run_parallel_cases(
                    analysis_cases,
                    config=config,
                    timeout_seconds=args.timeout,
                    max_workers=max(1, min(args.max_workers, len(analysis_cases))),
                )
                ok = all(result["ok"] for result in results) and ok
            else:
                for label, messages in analysis_cases:
                    ok = run_case(
                        label=label,
                        messages=messages,
                        config=config,
                        timeout_seconds=args.timeout,
                    ) and ok
        else:
            ok = run_case(
                label="analysis_full_request",
                messages=build_analysis_messages(subtitles, config["analysis_max_chars"]),
                config=config,
                timeout_seconds=args.timeout,
            ) and ok

    if args.mode == "summary_only":
        ok = run_case(
            label="summary_only_request",
            messages=build_summary_only_messages(subtitles, config["analysis_max_chars"]),
            config=config,
            timeout_seconds=args.timeout,
        ) and ok

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
