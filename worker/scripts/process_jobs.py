#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from worker.src.video_platform.jobs import process_job
from worker.src.video_platform.storage import ensure_layout, list_job_files, read_json


def process_once() -> int:
    ensure_layout()
    jobs = list_job_files()
    if not jobs:
        print("No queued jobs found.")
        return 0

    processed = 0
    for job_path in jobs:
        payload = read_json(job_path)
        if not payload or payload.get("status") != "queued":
            continue
        print(f"Processing job {payload.get('id')} ({payload.get('type')})")
        try:
          process_job(payload["id"])
          processed += 1
        except Exception as exc:  # noqa: BLE001
          print(f"Job {payload.get('id')} failed: {exc}")
    print("Queued jobs processed.")
    return processed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true", help="Keep polling for queued jobs")
    parser.add_argument("--interval-seconds", type=int, default=int(os.environ.get("WORKER_INTERVAL_SECONDS", "10")))
    args = parser.parse_args()

    if not args.watch:
        process_once()
        return

    print(f"Worker watching queue every {args.interval_seconds}s...")
    while True:
        process_once()
        time.sleep(args.interval_seconds)


if __name__ == "__main__":
    main()
