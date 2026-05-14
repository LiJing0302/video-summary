#!/usr/bin/env python3
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from worker.src.video_platform.pipeline import build_analysis, build_view_model, persist_project_outputs
from worker.src.video_platform.storage import ensure_layout, project_dir, write_json

SAMPLE_SOURCE_DIR = Path("/Users/lijing/Documents/Codex/2026-05-13/video-copy-analyzer-users-lijing-codex/output/xhs_5Ef4FhgD9hG")
PROJECT_ID = "sample-ai-diary"


def _generate_demo_media(video_target: Path, subtitle_target: Path) -> None:
    subtitles = """1
00:00:00,000 --> 00:00:04,000
视频分析平台样例

2
00:00:04,000 --> 00:00:10,000
这个示例用于展示项目、合集和时间线联动。

3
00:00:10,000 --> 00:00:16,000
你可以点击右侧章节，左侧视频会跳转。
"""
    subtitle_target.write_text(subtitles, encoding="utf-8")
    drawtext = (
        "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='Video Analysis Platform Demo':fontcolor=white:fontsize=48:x=(w-text_w)/2:y=(h-text_h)/2,"
        "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='Structured summary / timeline / transcript':fontcolor=white:fontsize=28:x=(w-text_w)/2:y=(h-text_h)/2+70"
    )
    command = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=0x1f1c17:s=1280x720:d=16",
        "-vf",
        drawtext,
        "-pix_fmt",
        "yuv420p",
        str(video_target),
    ]
    subprocess.run(command, check=True, capture_output=True, text=True)


def main() -> None:
    ensure_layout()
    output_dir = project_dir(PROJECT_ID)
    output_dir.mkdir(parents=True, exist_ok=True)

    video_target = output_dir / "video.mp4"
    subtitle_target = output_dir / "raw.srt"
    video_source = SAMPLE_SOURCE_DIR / "6932ec0e000000001e00dbad.mp4"
    subtitle_source = SAMPLE_SOURCE_DIR / "6932ec0e000000001e00dbad.srt"

    if video_source.exists() and subtitle_source.exists():
        shutil.copy2(video_source, video_target)
        shutil.copy2(subtitle_source, subtitle_target)
        source_directory = str(SAMPLE_SOURCE_DIR)
    else:
        _generate_demo_media(video_target, subtitle_target)
        source_directory = "generated-demo-media"

    project = {
        "id": PROJECT_ID,
        "title": "我的AI会说话了，还能听懂我的散装英语",
        "sourceType": "sample",
        "sourceUrl": "https://aitodo.co/zh/content/907ac89c-78f3-4599-9b80-04c12370c0dc?t=6.675&forceJump=1778634076536",
        "coverImageUrl": None,
        "durationMs": 323000,
        "language": "mixed",
        "status": "ready",
        "createdAt": "2026-05-13T00:00:00.000Z",
        "updatedAt": "2026-05-13T00:00:00.000Z",
        "media": {
            "videoUrl": f"/api/projects/{PROJECT_ID}/media/video",
            "posterUrl": None,
        },
        "assets": {
            "rawSubtitleUrl": f"/app_data/projects/{PROJECT_ID}/raw.srt",
            "normalizedSubtitleUrl": f"/app_data/projects/{PROJECT_ID}/analysis.json",
            "transcriptJsonUrl": f"/app_data/projects/{PROJECT_ID}/analysis.json",
            "analysisJsonUrl": f"/app_data/projects/{PROJECT_ID}/analysis.json",
            "viewModelJsonUrl": f"/app_data/projects/{PROJECT_ID}/view-model.json",
            "sourceDirectory": source_directory,
        },
        "metrics": {
            "transcriptSource": "asr",
            "transcriptConfidence": 0.86,
            "chapterCount": 3,
            "topicCount": 5,
            "segmentCount": 77,
        },
    }

    analysis = build_analysis(PROJECT_ID, subtitle_target)
    view_model = build_view_model(project, analysis)

    write_json(output_dir / "project.json", project)
    persist_project_outputs(project, analysis, view_model)

    collection_dir = ROOT / "app_data" / "collections" / "sample-voice-ai"
    collection_dir.mkdir(parents=True, exist_ok=True)
    collection = {
        "id": "sample-voice-ai",
        "title": "语音 AI 创作样例合集",
        "description": "围绕 AI 语音交互、成长叙事和数字记忆的样例合集。",
        "projectIds": [PROJECT_ID],
        "createdAt": "2026-05-13T00:00:00.000Z",
        "updatedAt": "2026-05-13T00:00:00.000Z",
    }
    collection_view = {
        "collection": collection,
        "overview": "这个合集用于演示平台的合集级结构。当前只有一个项目，因此重点展示合集数据契约和后续可扩展的跨项目总结能力。",
        "commonThemes": [
            {
                "label": "AI 语音与人格化体验",
                "summary": "项目共同强调 AI 从工具向陪伴关系迁移时，语音和人格设计的重要性。",
                "projectIds": [PROJECT_ID],
                "keywords": ["语音交互", "人格设计", "沉浸感"],
            }
        ],
        "differences": [
            {
                "label": "单样例合集暂无差异对比",
                "summary": "当前合集只有一个项目，差异区用于占位，后续多项目时再输出真正的共性与差异。",
                "projectIds": [PROJECT_ID],
            }
        ],
        "projectComparisons": [
            {
                "projectId": PROJECT_ID,
                "title": project["title"],
                "overview": analysis["summary"]["shortAbstract"],
                "tags": analysis["summary"]["tags"],
            }
        ],
        "crossProjectTimeline": [
            {
                "projectId": PROJECT_ID,
                "title": project["title"],
                "chapterTitle": chapter["title"],
                "summary": chapter["summary"],
                "startMs": chapter["startMs"],
                "endMs": chapter["endMs"],
            }
            for chapter in analysis["chapters"]
        ],
        "recommendedQuotes": [
            {
                "projectId": PROJECT_ID,
                "text": quote["text"],
                "startMs": quote["startMs"],
                "endMs": quote["endMs"],
            }
            for quote in analysis["quotes"]
        ],
    }
    write_json(collection_dir / "collection.json", collection)
    write_json(collection_dir / "view-model.json", collection_view)
    print(f"Sample project bootstrapped at {output_dir}")


if __name__ == "__main__":
    main()
