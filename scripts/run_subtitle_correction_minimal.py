#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_ENV_PATH = ROOT_DIR / ".env"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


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


def write_srt(output_path: Path, subtitles: list[object]) -> None:
    lines: list[str] = []
    for item in subtitles:
        start_ms = item.start_ms
        end_ms = item.end_ms
        text = item.text
        start = format_timestamp(start_ms)
        end = format_timestamp(end_ms)
        lines.extend(
            [
                str(item.index),
                f"{start} --> {end}",
                text,
                "",
            ]
        )
    output_path.write_text("\n".join(lines), encoding="utf-8")


def format_timestamp(value_ms: int) -> str:
    hours = value_ms // 3600000
    minutes = (value_ms % 3600000) // 60000
    seconds = (value_ms % 60000) // 1000
    millis = value_ms % 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def log(message: str) -> None:
    print(message, flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="最小化执行正式项目字幕矫正")
    parser.add_argument("input_srt", help="输入 raw.srt 路径")
    parser.add_argument("output_srt", nargs="?", help="输出 corrected.srt 路径")
    parser.add_argument("--env-file", default=str(DEFAULT_ENV_PATH), help="环境变量文件路径")
    args = parser.parse_args()

    load_dotenv_file(Path(args.env_file))
    os.environ.setdefault("LLM_API_FORMAT", "responses")

    from worker.src.video_platform.pipeline import (
        _chunk_sequence,
        _correct_subtitle_batch,
        parse_srt,
    )

    input_path = Path(args.input_srt).resolve()
    output_path = (
        Path(args.output_srt).resolve()
        if args.output_srt
        else input_path.with_name(f"{input_path.stem}.corrected.srt")
    )

    subtitles = parse_srt(input_path)
    if not subtitles:
        raise SystemExit(f"SRT is empty or invalid: {input_path}")

    batch_size = max(8, int(os.environ.get("LLM_TRANSCRIPT_BATCH_SIZE", "20")))
    batches = _chunk_sequence(subtitles, batch_size)
    corrected = []

    log(f"input_path={input_path}")
    log(f"output_path={output_path}")
    log(f"input_subtitles={len(subtitles)}")
    log(f"batch_size={batch_size}")
    log(f"batch_count={len(batches)}")

    for batch_index, batch in enumerate(batches, start=1):
        started_at = time.time()
        first_index = batch[0].index
        last_index = batch[-1].index
        log(
            f"[batch {batch_index}/{len(batches)}] start subtitle_index={first_index}-{last_index} items={len(batch)}"
        )
        try:
            corrected_batch = _correct_subtitle_batch(batch)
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
