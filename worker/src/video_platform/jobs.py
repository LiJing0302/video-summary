from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .pipeline import build_analysis, build_view_model, persist_project_outputs
from .storage import collection_dir, job_file, project_dir, read_json, write_json


ROOT_DIR = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = ROOT_DIR / "scripts"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from extract_subtitle_funasr import smart_subtitle_extraction  # type: ignore  # noqa: E402


VIDEO_SUFFIXES = {".mp4", ".mkv", ".webm", ".mov"}
YT_DLP_COMMAND = shutil.which("yt-dlp") or str(Path(sys.executable).resolve().parent / "yt-dlp")


def _yt_dlp_base_command() -> list[str]:
    yt_dlp_path = Path(YT_DLP_COMMAND)
    if yt_dlp_path.exists():
        return [str(yt_dlp_path)]
    return [sys.executable, "-m", "yt_dlp"]


def _run_command(command: list[str]) -> None:
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr or result.stdout or f"command failed: {' '.join(command)}")


def _normalize_downloaded_video(output_video: Path) -> None:
    if output_video.exists():
        return
    candidates = [
        candidate
        for candidate in output_video.parent.iterdir()
        if candidate.is_file() and candidate.suffix.lower() in VIDEO_SUFFIXES and candidate.name != output_video.name
    ]
    if not candidates:
        return
    candidates.sort(key=lambda candidate: (candidate.stat().st_mtime, candidate.stat().st_size), reverse=True)
    shutil.move(str(candidates[0]), str(output_video))


def _download_with_yt_dlp(source_url: str, output_template: str) -> None:
    format_candidates = [
        "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "best[height<=1080]",
        "bestvideo+bestaudio/best",
        "best",
    ]

    last_error: Exception | None = None
    for format_selector in format_candidates:
        try:
            command = [
                *_yt_dlp_base_command(),
                "-f",
                format_selector,
                "--merge-output-format",
                "mp4",
                "--no-playlist",
                "--socket-timeout",
                "60",
                "--retries",
                "5",
                "--fragment-retries",
                "5",
                "--extractor-retries",
                "5",
                "--retry-sleep",
                "1",
                "-o",
                output_template,
                source_url,
            ]
            _run_command(command)
            output_path = Path(output_template.replace("%(id)s.%(ext)s", ""))
            if output_path.suffix:
                output_path = output_path.with_suffix(".mp4")
            else:
                output_path = output_path / "video.mp4"
            _normalize_downloaded_video(output_path)
            if output_path.exists():
                return
            raise RuntimeError("download finished but no video file was produced")
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue

    raise RuntimeError(f"yt-dlp download failed: {last_error}") from last_error


def _download_video(project: dict[str, Any], output_video: Path) -> None:
    source_url = project.get("sourceUrl", "")
    if "douyin.com" in source_url or "v.douyin.com" in source_url:
        _run_command(
            [
                sys.executable,
                str(SCRIPTS_DIR / "download_douyin.py"),
                source_url,
                str(output_video),
            ]
        )
        return

    output_template = str(output_video.parent / "%(id)s.%(ext)s")
    _download_with_yt_dlp(source_url, output_template)
    _normalize_downloaded_video(output_video)
    if not output_video.exists():
        raise RuntimeError("download finished but no video file was produced")


def _ensure_video(project: dict[str, Any]) -> Path:
    project_root = project_dir(project["id"])
    video_path = project_root / "video.mp4"
    if video_path.exists():
        return video_path

    upload_path = project_root / "uploaded.mp4"
    if upload_path.exists():
        shutil.copy2(upload_path, video_path)
        return video_path

    source_type = project.get("sourceType")
    if source_type in {"bilibili", "xiaohongshu", "douyin", "youtube"} and project.get("sourceUrl"):
        _download_video(project, video_path)
        return video_path

    raise RuntimeError("no source video available for project")


def _ensure_subtitle(project: dict[str, Any], video_path: Path) -> Path:
    project_root = project_dir(project["id"])
    subtitle_path = project_root / "raw.srt"
    if subtitle_path.exists():
        return subtitle_path

    success, mode = smart_subtitle_extraction(str(video_path), str(subtitle_path), project.get("sourceUrl", ""))
    if not success:
        raise RuntimeError("subtitle extraction failed")
    transcript_source_map = {
        "bilibili_api": "platform",
        "embedded": "embedded",
        "ocr": "ocr",
        "faster_whisper": "asr",
        "funasr": "asr",
    }
    project["metrics"]["transcriptSource"] = transcript_source_map.get(mode, "asr")
    return subtitle_path


def _update_project_status(project: dict[str, Any], status: str, error: str | None = None) -> None:
    project["status"] = status
    project["updatedAt"] = __import__("datetime").datetime.utcnow().isoformat() + "Z"
    if error:
        project["error"] = error
    write_json(project_dir(project["id"]) / "project.json", project)


def analyze_project(project_id: str) -> None:
    project_root = project_dir(project_id)
    project = read_json(project_root / "project.json")
    if not project:
        raise RuntimeError(f"project {project_id} not found")

    _update_project_status(project, "processing")
    try:
        video_path = _ensure_video(project)
        subtitle_path = _ensure_subtitle(project, video_path)
        analysis = build_analysis(project_id, subtitle_path)
        project["metrics"]["chapterCount"] = 0
        project["metrics"]["topicCount"] = 0
        project["metrics"]["segmentCount"] = len(analysis["transcript"])
        project["status"] = "ready"
        view_model = build_view_model(project, analysis)
        persist_project_outputs(project, analysis, view_model)
        _update_project_status(project, "ready")
    except Exception as exc:  # noqa: BLE001
        _update_project_status(project, "failed", str(exc))
        raise


def summarize_collection(collection_id: str) -> None:
    root = collection_dir(collection_id)
    collection = read_json(root / "collection.json")
    if not collection:
        raise RuntimeError(f"collection {collection_id} not found")

    project_ids = collection.get("projectIds", [])
    project_summaries = []
    all_topics: dict[str, dict[str, Any]] = {}
    timeline = []
    quotes = []
    for project_id in project_ids:
        project = read_json(project_dir(project_id) / "project.json")
        analysis = read_json(project_dir(project_id) / "analysis.json")
        if not project or not analysis:
            continue
        project_summaries.append(
            {
                "projectId": project_id,
                "title": project["title"],
                "overview": analysis["summary"]["shortAbstract"],
                "tags": analysis["summary"]["tags"],
            }
        )
        for topic in analysis["topics"]:
            topic_entry = all_topics.setdefault(
                topic["id"],
                {
                    "label": topic["label"],
                    "summary": topic["summary"],
                    "projectIds": [],
                    "keywords": [],
                },
            )
            if project_id not in topic_entry["projectIds"]:
                topic_entry["projectIds"].append(project_id)
            topic_entry["keywords"] = sorted(set(topic_entry["keywords"] + topic["keywords"]))
        for chapter in analysis["chapters"]:
            timeline.append(
                {
                    "projectId": project_id,
                    "title": project["title"],
                    "chapterTitle": chapter["title"],
                    "summary": chapter["summary"],
                    "startMs": chapter["startMs"],
                    "endMs": chapter["endMs"],
                }
            )
        for quote in analysis["quotes"][:2]:
            quotes.append(
                {
                    "projectId": project_id,
                    "text": quote["text"],
                    "startMs": quote["startMs"],
                    "endMs": quote["endMs"],
                }
            )

    common_themes = sorted(all_topics.values(), key=lambda item: (-len(item["projectIds"]), item["label"]))
    overview = (
        f"合集《{collection['title']}》当前包含 {len(project_summaries)} 个项目，"
        "用于汇总同主题视频中的共性主题、代表金句与时间线片段。"
    )
    view_model = {
        "collection": collection,
        "overview": overview,
        "commonThemes": common_themes,
        "differences": [
            {
                "label": "项目视角差异",
                "summary": "随着合集项目增多，这里会对比不同视频在叙事切口、情绪浓度和产品表达上的差异。",
                "projectIds": project_ids,
            }
        ],
        "projectComparisons": project_summaries,
        "crossProjectTimeline": timeline,
        "recommendedQuotes": quotes,
    }
    write_json(root / "view-model.json", view_model)


def process_job(job_id: str) -> None:
    payload = read_json(job_file(job_id))
    if not payload:
        raise RuntimeError(f"job {job_id} not found")

    payload["status"] = "running"
    write_json(job_file(job_id), payload)
    try:
        if payload["type"] in {"analyze_project", "reanalyze_project"}:
            analyze_project(payload["projectId"])
        elif payload["type"] == "summarize_collection":
            summarize_collection(payload["collectionId"])
        else:
            raise RuntimeError(f"unsupported job type: {payload['type']}")
        payload["status"] = "completed"
        payload["error"] = None
    except Exception as exc:  # noqa: BLE001
        payload["status"] = "failed"
        payload["error"] = str(exc)
        raise
    finally:
        payload["updatedAt"] = __import__("datetime").datetime.utcnow().isoformat() + "Z"
        write_json(job_file(job_id), payload)
