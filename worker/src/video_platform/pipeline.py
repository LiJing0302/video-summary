from __future__ import annotations

import concurrent.futures
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Sequence

from .ai_client import chat_json, llm_enabled
from .contracts import (
    Chapter,
    GlossaryTerm,
    Highlight,
    KeyQuote,
    ProjectAnalysis,
    ProjectViewModel,
    SuggestedQuestion,
    TopicCluster,
    TranscriptSegment,
)
from .storage import project_file, write_json


SRT_TIMESTAMP = re.compile(
    r"(?P<start>\d{2}:\d{2}:\d{2},\d{3})\s+-->\s+(?P<end>\d{2}:\d{2}:\d{2},\d{3})"
)


@dataclass
class RawSubtitle:
    index: int
    start_ms: int
    end_ms: int
    text: str


def parse_srt_timestamp(value: str) -> int:
    hours, minutes, rest = value.split(":")
    seconds, millis = rest.split(",")
    return (
        int(hours) * 3600 * 1000
        + int(minutes) * 60 * 1000
        + int(seconds) * 1000
        + int(millis)
    )


def parse_srt(path: Path) -> List[RawSubtitle]:
    content = path.read_text(encoding="utf-8").strip()
    if not content:
        return []

    blocks = re.split(r"\n\s*\n", content)
    items: List[RawSubtitle] = []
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


def infer_language(text: str) -> str:
    has_cjk = bool(re.search(r"[\u4e00-\u9fff]", text))
    has_latin = bool(re.search(r"[A-Za-z]", text))
    if has_cjk and has_latin:
        return "mixed"
    if has_latin:
        return "en"
    return "zh"


def build_segments(subtitles: Sequence[RawSubtitle]) -> List[TranscriptSegment]:
    segments: List[TranscriptSegment] = []
    for raw in subtitles:
        normalized = normalize_text(raw.text)
        segments.append(
            TranscriptSegment(
                id=f"seg_{raw.index:03d}",
                index=raw.index,
                startMs=raw.start_ms,
                endMs=raw.end_ms,
                text=raw.text,
                normalizedText=normalized,
                language=infer_language(normalized),
                sourceType="asr",
                confidence=0.86,
                topicIds=[],
            )
        )
    return segments


def _require_llm() -> None:
    if not llm_enabled() or os.environ.get("DISABLE_LLM_ANALYSIS"):
        raise RuntimeError(
            "LLM analysis is not configured. Please set LLM_API_KEY, LLM_MODEL and optional LLM_BASE_URL."
        )


def _chunk_sequence(items: Sequence[Any], size: int) -> List[list[Any]]:
    size = max(1, size)
    return [list(items[index : index + size]) for index in range(0, len(items), size)]


def _subtitle_prompt_lines(subtitles: Sequence[RawSubtitle]) -> str:
    return "\n".join(
        f"{item.index}. [{item.start_ms}-{item.end_ms}] {item.text}" for item in subtitles
    )


def _build_subtitle_correction_messages(batch: Sequence[RawSubtitle]) -> list[dict[str, str]]:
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
                f"{_subtitle_prompt_lines(batch)}"
            ),
        },
    ]


def _correct_subtitle_batch(batch: Sequence[RawSubtitle]) -> List[RawSubtitle]:
    payload = chat_json(_build_subtitle_correction_messages(batch))
    item_map = {
        int(item.get("index", -1)): item
        for item in payload.get("items", [])
        if isinstance(item, dict)
    }

    corrected: List[RawSubtitle] = []
    for raw in batch:
        item = item_map.get(raw.index, {})
        corrected_text = str(item.get("text", "")).strip() or raw.text
        corrected.append(
            RawSubtitle(
                index=raw.index,
                start_ms=raw.start_ms,
                end_ms=raw.end_ms,
                text=corrected_text,
            )
        )
    return corrected


def correct_subtitles_with_llm(subtitles: Sequence[RawSubtitle]) -> List[RawSubtitle]:
    if not subtitles:
        return []

    _require_llm()
    batch_size = max(8, int(os.environ.get("LLM_TRANSCRIPT_BATCH_SIZE", "20")))
    max_workers = max(1, int(os.environ.get("LLM_TRANSCRIPT_MAX_WORKERS", "4")))
    batches = _chunk_sequence(subtitles, batch_size)
    if len(batches) == 1 or max_workers == 1:
        corrected: List[RawSubtitle] = []
        for batch in batches:
            try:
                corrected.extend(_correct_subtitle_batch(batch))
            except Exception as exc:  # noqa: BLE001
                print(
                    f"⚠️ 字幕校正批次失败，已回退为原始字幕: {exc}",
                    file=sys.stderr,
                )
                corrected.extend(batch)
        return corrected

    corrected_batches: list[List[RawSubtitle] | None] = [None] * len(batches)
    with concurrent.futures.ThreadPoolExecutor(
        max_workers=min(max_workers, len(batches))
    ) as executor:
        future_map = {
            executor.submit(_correct_subtitle_batch, batch): batch_index
            for batch_index, batch in enumerate(batches)
        }
        for future in concurrent.futures.as_completed(future_map):
            batch_index = future_map[future]
            try:
                corrected_batches[batch_index] = future.result()
            except Exception as exc:  # noqa: BLE001
                print(
                    f"⚠️ 字幕校正批次 {batch_index} 失败，已回退为原始字幕: {exc}",
                    file=sys.stderr,
                )
                corrected_batches[batch_index] = list(batches[batch_index])

    corrected: List[RawSubtitle] = []
    for batch in corrected_batches:
        corrected.extend(batch or [])
    return corrected


def _analysis_transcript_text(segments: Sequence[TranscriptSegment]) -> str:
    max_chars = max(4000, int(os.environ.get("LLM_ANALYSIS_MAX_CHARS", "60000")))
    parts: List[str] = []
    total_chars = 0
    for segment in segments:
        text = _coerce_text(segment.get("normalizedText"))
        if not text:
            continue
        addition = len(text) + (1 if parts else 0)
        if parts and total_chars + addition > max_chars:
            break
        parts.append(text)
        total_chars += addition
    return " ".join(parts)


def _build_full_analysis_messages(transcript_text: str) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "你是视频分析平台的资深内容分析助手。"
                "请仅基于输入的文字稿输出严格 JSON，不要输出 Markdown，不要套用固定样例，不要编造未出现的事实。"
                "输入内容是从字幕中提取并合并后的连续文字稿。"
                "目标是生成适合视频分析页面展示的结构化结果，包括：全文总结、按主题归纳、按时间线归纳、文字稿联动信息。"
                "章节和主题必须引用文字稿片段范围，startIndex/endIndex 采用 0-based 闭区间索引。"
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
                "4. 所有引文、术语、问题都必须来自当前文字稿内容；"
                "5. 如果视频中英混合，请保留关键英文术语原貌；"
                "6. 不要返回空字符串占位符。\n"
                "文字稿如下：\n"
                f"{transcript_text}"
            ),
        },
    ]


def _build_chunk_analysis_messages(
    chunk_index: int,
    total_chunks: int,
    transcript_text: str,
) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "你是视频分析平台的资深内容分析助手。"
                "请仅基于输入的文字稿输出严格 JSON，不要输出 Markdown，不要套用固定样例，不要编造未出现的事实。"
                "当前只分析整段视频中的一个局部文字稿分块。"
                "目标是生成适合后续聚合的结构化结果，包括：分块总结、按主题归纳、按时间线归纳、文字稿联动信息。"
                "章节和主题必须引用当前分块内的文字稿片段范围，startIndex/endIndex 采用当前分块内的 0-based 闭区间索引。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"这是第 {chunk_index + 1}/{total_chunks} 个文字稿分块。"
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
                "2. 所有引文、术语、问题都必须来自当前文字稿分块内容；"
                "3. 如果视频中英混合，请保留关键英文术语原貌；"
                "4. 不要返回空字符串占位符。\n"
                "文字稿如下：\n"
                f"{transcript_text}"
            ),
        },
    ]


def _request_analysis_payload(messages: list[dict[str, str]]) -> dict[str, Any]:
    return chat_json(messages)


def _request_chunk_analysis(
    chunk_index: int,
    total_chunks: int,
    chunk_subtitles: Sequence[RawSubtitle],
) -> dict[str, Any]:
    transcript_text = _analysis_transcript_text(build_segments(chunk_subtitles))
    if not transcript_text:
        raise RuntimeError(f"analysis chunk {chunk_index} is empty after normalization")
    return _request_analysis_payload(
        _build_chunk_analysis_messages(chunk_index, total_chunks, transcript_text)
    )


def _ensure_unique_label(label: str, used_labels: set[str], chunk_number: int) -> str:
    candidate = label
    suffix = 2
    while candidate in used_labels:
        candidate = f"{label}（片段{chunk_number}）" if suffix == 2 else f"{label}（片段{chunk_number}-{suffix}）"
        suffix += 1
    used_labels.add(candidate)
    return candidate


def _aggregate_summary_fallback(chunk_payloads: Sequence[dict[str, Any]]) -> dict[str, Any]:
    short_parts: List[str] = []
    full_parts: List[str] = []
    intent_parts: List[str] = []
    audiences: List[str] = []
    tags: List[str] = []
    for payload in chunk_payloads:
        summary = payload.get("summary")
        if not isinstance(summary, dict):
            continue
        short = _coerce_text(summary.get("shortAbstract"))
        full = _coerce_text(summary.get("fullAbstract"))
        intent = _coerce_text(summary.get("creatorIntent"))
        if short and short not in short_parts:
            short_parts.append(short)
        if full and full not in full_parts:
            full_parts.append(full)
        if intent and intent not in intent_parts:
            intent_parts.append(intent)
        for audience in _coerce_string_list(summary.get("audience"), 24):
            if audience not in audiences:
                audiences.append(audience)
        for tag in _coerce_string_list(summary.get("tags"), 24):
            if tag not in tags:
                tags.append(tag)
    short_abstract = "；".join(short_parts[:3]) or "视频围绕多个字幕分块展开，请查看时间线与主题归纳。"
    full_abstract = "\n\n".join(full_parts) or short_abstract
    creator_intent = "；".join(intent_parts[:3])
    return {
        "shortAbstract": short_abstract,
        "fullAbstract": full_abstract,
        "creatorIntent": creator_intent,
        "audience": audiences[:12],
        "tags": tags[:12],
    }


def _aggregate_chunk_summaries_with_llm(chunk_payloads: Sequence[dict[str, Any]]) -> dict[str, Any]:
    chunk_summaries = []
    for index, payload in enumerate(chunk_payloads, start=1):
        summary = payload.get("summary")
        if not isinstance(summary, dict):
            continue
        chunk_summaries.append(
            {
                "chunkIndex": index,
                "shortAbstract": _coerce_text(summary.get("shortAbstract")),
                "fullAbstract": _coerce_text(summary.get("fullAbstract")),
                "creatorIntent": _coerce_text(summary.get("creatorIntent")),
                "audience": _coerce_string_list(summary.get("audience"), 12),
                "tags": _coerce_string_list(summary.get("tags"), 12),
            }
        )
    if not chunk_summaries:
        raise RuntimeError("chunk analysis summaries are empty")
    payload = chat_json(
        [
            {
                "role": "system",
                "content": (
                    "你是视频分析聚合助手。"
                    "请仅基于各分块摘要输出严格 JSON。"
                    "不要编造各分块中没有出现的新事实。"
                ),
            },
            {
                "role": "user",
                "content": (
                    "请汇总这些分块摘要，输出 JSON，格式如下："
                    '{"summary":{"shortAbstract":"","fullAbstract":"","creatorIntent":"","audience":[],"tags":[]}}。\n'
                    "要求："
                    "1. `summary.shortAbstract` 保持精炼；"
                    "2. `summary.fullAbstract` 写成完整中文总结；"
                    "3. `summary.creatorIntent` 总结创作者意图；"
                    "4. `summary.audience` 和 `summary.tags` 去重后输出。\n"
                    "分块摘要如下：\n"
                    f"{json.dumps(chunk_summaries, ensure_ascii=False)}"
                ),
            },
        ]
    )
    summary = payload.get("summary")
    if not isinstance(summary, dict):
        raise RuntimeError("summary aggregation returned invalid payload")
    return {
        "shortAbstract": _coerce_text(summary.get("shortAbstract")),
        "fullAbstract": _coerce_text(summary.get("fullAbstract")),
        "creatorIntent": _coerce_text(summary.get("creatorIntent")),
        "audience": _coerce_string_list(summary.get("audience"), 12),
        "tags": _coerce_string_list(summary.get("tags"), 12),
    }


def _merge_chunk_payloads(chunk_payloads: Sequence[dict[str, Any]], offsets: Sequence[int]) -> dict[str, Any]:
    used_topic_labels: set[str] = set()
    merged_topics: List[dict[str, Any]] = []
    merged_chapters: List[dict[str, Any]] = []
    merged_highlights: List[dict[str, Any]] = []
    merged_quotes: List[dict[str, Any]] = []
    merged_glossary: List[dict[str, Any]] = []
    merged_questions: List[dict[str, Any]] = []

    for chunk_order, (payload, offset) in enumerate(zip(chunk_payloads, offsets), start=1):
        topic_label_map: dict[str, str] = {}

        for chapter in payload.get("chapters", []) or []:
            if not isinstance(chapter, dict):
                continue
            chapter_item = dict(chapter)
            chapter_item["startIndex"] = _safe_index(chapter.get("startIndex", 0), 10**9) + offset
            chapter_item["endIndex"] = _safe_index(chapter.get("endIndex", 0), 10**9) + offset
            chapter_item["relatedChapterTitles"] = []
            merged_chapters.append(chapter_item)

        for topic in payload.get("topics", []) or []:
            if not isinstance(topic, dict):
                continue
            topic_item = dict(topic)
            original_label = _coerce_text(topic_item.get("label")) or f"主题 {len(merged_topics) + 1}"
            unique_label = _ensure_unique_label(original_label, used_topic_labels, chunk_order)
            topic_label_map[original_label] = unique_label
            topic_item["label"] = unique_label
            topic_item["startIndex"] = _safe_index(topic.get("startIndex", 0), 10**9) + offset
            topic_item["endIndex"] = _safe_index(topic.get("endIndex", 0), 10**9) + offset
            topic_item["relatedChapterTitles"] = []
            merged_topics.append(topic_item)

        for highlight in payload.get("highlights", []) or []:
            if not isinstance(highlight, dict):
                continue
            highlight_item = dict(highlight)
            highlight_item["startIndex"] = _safe_index(highlight.get("startIndex", 0), 10**9) + offset
            highlight_item["endIndex"] = _safe_index(highlight.get("endIndex", 0), 10**9) + offset
            highlight_item["relatedTopicLabels"] = [
                topic_label_map.get(_coerce_text(label), _coerce_text(label))
                for label in highlight.get("relatedTopicLabels", []) or []
                if _coerce_text(label)
            ]
            merged_highlights.append(highlight_item)

        for quote in payload.get("quotes", []) or []:
            if not isinstance(quote, dict):
                continue
            quote_item = dict(quote)
            quote_item["startIndex"] = _safe_index(quote.get("startIndex", 0), 10**9) + offset
            quote_item["endIndex"] = _safe_index(quote.get("endIndex", 0), 10**9) + offset
            quote_item["relatedTopicLabels"] = [
                topic_label_map.get(_coerce_text(label), _coerce_text(label))
                for label in quote.get("relatedTopicLabels", []) or []
                if _coerce_text(label)
            ]
            merged_quotes.append(quote_item)

        for glossary in payload.get("glossary", []) or []:
            if not isinstance(glossary, dict):
                continue
            glossary_item = dict(glossary)
            glossary_item["relatedSegmentIndexes"] = [
                _safe_index(index_value, 10**9) + offset
                for index_value in glossary.get("relatedSegmentIndexes", []) or []
            ]
            merged_glossary.append(glossary_item)

        for question in payload.get("questions", []) or []:
            if not isinstance(question, dict):
                continue
            question_item = dict(question)
            question_item["relatedTopicLabels"] = [
                topic_label_map.get(_coerce_text(label), _coerce_text(label))
                for label in question.get("relatedTopicLabels", []) or []
                if _coerce_text(label)
            ]
            merged_questions.append(question_item)

    try:
        summary = _aggregate_chunk_summaries_with_llm(chunk_payloads)
    except Exception as exc:  # noqa: BLE001
        print(f"⚠️ 分块摘要聚合失败，已回退为本地合并: {exc}", file=sys.stderr)
        summary = _aggregate_summary_fallback(chunk_payloads)

    return {
        "summary": summary,
        "chapters": merged_chapters,
        "topics": merged_topics,
        "highlights": merged_highlights,
        "quotes": merged_quotes,
        "glossary": merged_glossary,
        "questions": merged_questions,
        "insightBundle": {},
    }


def _safe_index(value: Any, upper_bound: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = 0
    return min(max(parsed, 0), upper_bound)


def _coerce_text(value: Any) -> str:
    return str(value or "").strip()


def _coerce_string_list(values: Any, limit: int) -> List[str]:
    if not isinstance(values, list):
        return []
    return [_coerce_text(value) for value in values if _coerce_text(value)][:limit]


def _segment_group(
    transcript_segments: Sequence[TranscriptSegment],
    start_index: Any,
    end_index: Any,
) -> List[TranscriptSegment]:
    if not transcript_segments:
        return []
    upper_bound = len(transcript_segments) - 1
    start = _safe_index(start_index, upper_bound)
    end = _safe_index(end_index, upper_bound)
    if end < start:
        end = start
    return list(transcript_segments[start : end + 1])


def _overlapping_chapter_ids(group: Sequence[TranscriptSegment], chapters: Sequence[Chapter]) -> List[str]:
    if not group:
        return []
    start_ms = group[0]["startMs"]
    end_ms = group[-1]["endMs"]
    return [
        chapter["id"]
        for chapter in chapters
        if chapter["startMs"] <= end_ms and chapter["endMs"] >= start_ms
    ]


def _topic_ids_from_labels(labels: Any, topic_map: dict[str, str]) -> List[str]:
    ids: List[str] = []
    for label in labels or []:
        topic_id = topic_map.get(_coerce_text(label))
        if topic_id and topic_id not in ids:
            ids.append(topic_id)
    return ids


def _build_insight_bundle(
    project_id: str,
    summary: dict[str, Any],
    chapters: Sequence[Chapter],
    topics: Sequence[TopicCluster],
    quotes: Sequence[KeyQuote],
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = payload if isinstance(payload, dict) else {}
    entities = []
    seen_entities: set[tuple[str, str]] = set()
    for entity in payload.get("entities", [])[:20]:
        if not isinstance(entity, dict):
            continue
        name = _coerce_text(entity.get("name"))
        entity_type = _coerce_text(entity.get("type")) or "concept"
        if not name or entity_type not in {"product", "person", "concept", "tool"}:
            continue
        key = (name, entity_type)
        if key in seen_entities:
            continue
        seen_entities.add(key)
        entities.append({"name": name, "type": entity_type})

    keywords = _coerce_string_list(payload.get("keywords"), 20)
    if not keywords:
        for topic in topics:
            for keyword in topic["keywords"]:
                if keyword not in keywords:
                    keywords.append(keyword)
                if len(keywords) >= 20:
                    break
            if len(keywords) >= 20:
                break

    tags = _coerce_string_list(payload.get("tags"), 12) or _coerce_string_list(summary.get("tags"), 12)
    overview = _coerce_text(payload.get("overview")) or _coerce_text(summary.get("shortAbstract"))
    title = _coerce_text(payload.get("title")) or project_id
    return {
        "projectId": project_id,
        "title": title,
        "overview": overview,
        "tags": tags,
        "keywords": keywords,
        "chapters": [
            {
                "title": chapter["title"],
                "startMs": chapter["startMs"],
                "endMs": chapter["endMs"],
                "summary": chapter["summary"],
            }
            for chapter in chapters
        ],
        "topics": [
            {
                "label": topic["label"],
                "summary": topic["summary"],
                "keywords": topic["keywords"],
            }
            for topic in topics
        ],
        "keyQuotes": [
            {
                "text": quote["text"],
                "startMs": quote["startMs"],
                "endMs": quote["endMs"],
            }
            for quote in quotes
        ],
        "entities": entities,
    }


def build_analysis(project_id: str, srt_path: Path) -> ProjectAnalysis:
    raw_subtitles = parse_srt(srt_path)
    if not raw_subtitles:
        raise RuntimeError(f"subtitle file is empty or invalid: {srt_path}")
    transcript_segments = build_segments(raw_subtitles)
    return ProjectAnalysis(
        projectId=project_id,
        version=1,
        transcript=transcript_segments,
        chapters=[],
        topics=[],
        highlights=[],
        quotes=[],
        glossary=[],
        questions=[],
        summary={
            "shortAbstract": "",
            "fullAbstract": "",
            "creatorIntent": "",
            "audience": [],
            "tags": [],
        },
        insightBundle={
            "projectId": project_id,
            "title": project_id,
            "overview": "",
            "tags": [],
            "keywords": [],
            "chapters": [],
            "topics": [],
            "keyQuotes": [],
            "entities": [],
        },
    )


def _materialize_analysis_payload(
    project_id: str,
    transcript_segments: Sequence[TranscriptSegment],
    payload: dict[str, Any],
) -> ProjectAnalysis:
    summary_payload = payload.get("summary")
    if not isinstance(summary_payload, dict):
        raise RuntimeError("LLM analysis returned invalid summary payload")

    short_abstract = _coerce_text(summary_payload.get("shortAbstract"))
    full_abstract = _coerce_text(summary_payload.get("fullAbstract"))
    if not short_abstract or not full_abstract:
        raise RuntimeError("LLM analysis returned empty summary content")

    chapter_payloads = payload.get("chapters")
    if not isinstance(chapter_payloads, list) or not chapter_payloads:
        raise RuntimeError("LLM analysis returned no chapters")

    chapters: List[Chapter] = []
    chapter_title_to_id: dict[str, str] = {}
    for index, item in enumerate(chapter_payloads[:12], start=1):
        if not isinstance(item, dict):
            continue
        group = _segment_group(
            transcript_segments,
            item.get("startIndex", 0),
            item.get("endIndex", 0),
        )
        if not group:
            continue
        title = _coerce_text(item.get("title")) or f"章节 {index}"
        chapter_id = f"ch_{index:02d}"
        for segment in group:
            segment["chapterId"] = chapter_id
        chapter = Chapter(
            id=chapter_id,
            index=index,
            title=title,
            startMs=group[0]["startMs"],
            endMs=group[-1]["endMs"],
            summary=_coerce_text(item.get("summary")),
            takeaway=_coerce_text(item.get("takeaway")),
            segmentIds=[segment["id"] for segment in group],
            topicIds=[],
            keywords=_coerce_string_list(item.get("keywords"), 12),
        )
        chapters.append(chapter)
        chapter_title_to_id[title] = chapter_id

    if not chapters:
        raise RuntimeError("LLM analysis produced no valid chapters")

    topic_payloads = payload.get("topics")
    if not isinstance(topic_payloads, list) or not topic_payloads:
        raise RuntimeError("LLM analysis returned no topics")

    topics: List[TopicCluster] = []
    topic_label_to_id: dict[str, str] = {}
    for index, item in enumerate(topic_payloads[:16], start=1):
        if not isinstance(item, dict):
            continue
        group = _segment_group(
            transcript_segments,
            item.get("startIndex", 0),
            item.get("endIndex", 0),
        )
        if not group:
            continue
        topic_id = f"topic_{index:02d}"
        label = _coerce_text(item.get("label")) or f"主题 {index}"
        for segment in group:
            segment["topicIds"] = sorted(set(segment["topicIds"] + [topic_id]))
        chapter_ids: List[str] = []
        for chapter_title in item.get("relatedChapterTitles", []) or []:
            chapter_id = chapter_title_to_id.get(_coerce_text(chapter_title))
            if chapter_id and chapter_id not in chapter_ids:
                chapter_ids.append(chapter_id)
        if not chapter_ids:
            chapter_ids = _overlapping_chapter_ids(group, chapters)
        topic = TopicCluster(
            id=topic_id,
            label=label,
            summary=_coerce_text(item.get("summary")),
            chapterIds=chapter_ids,
            segmentIds=[segment["id"] for segment in group],
            keywords=_coerce_string_list(item.get("keywords"), 16),
            evidenceQuotes=_coerce_string_list(item.get("evidenceQuotes"), 8),
            anchorStartMs=group[0]["startMs"],
            anchorEndMs=group[-1]["endMs"],
        )
        topics.append(topic)
        topic_label_to_id[label] = topic_id

    if not topics:
        raise RuntimeError("LLM analysis produced no valid topics")

    chapter_topic_map = {chapter["id"]: [] for chapter in chapters}
    for topic in topics:
        for chapter_id in topic["chapterIds"]:
            if chapter_id in chapter_topic_map and topic["id"] not in chapter_topic_map[chapter_id]:
                chapter_topic_map[chapter_id].append(topic["id"])
    for chapter in chapters:
        chapter["topicIds"] = chapter_topic_map.get(chapter["id"], [])

    highlights: List[Highlight] = []
    for index, item in enumerate(payload.get("highlights", [])[:12], start=1):
        if not isinstance(item, dict):
            continue
        text = _coerce_text(item.get("text"))
        group = _segment_group(
            transcript_segments,
            item.get("startIndex", 0),
            item.get("endIndex", 0),
        )
        if not text or not group:
            continue
        highlights.append(
            Highlight(
                id=f"highlight_{index:02d}",
                text=text,
                icon=_coerce_text(item.get("icon")) or "✨",
                startMs=group[0]["startMs"],
                endMs=group[-1]["endMs"],
                relatedTopicIds=_topic_ids_from_labels(
                    item.get("relatedTopicLabels", []),
                    topic_label_to_id,
                ),
            )
        )

    quotes: List[KeyQuote] = []
    for index, item in enumerate(payload.get("quotes", [])[:16], start=1):
        if not isinstance(item, dict):
            continue
        text = _coerce_text(item.get("text"))
        group = _segment_group(
            transcript_segments,
            item.get("startIndex", 0),
            item.get("endIndex", 0),
        )
        if not text or not group:
            continue
        quote: KeyQuote = KeyQuote(
            id=f"quote_{index:02d}",
            text=text,
            startMs=group[0]["startMs"],
            endMs=group[-1]["endMs"],
            chapterId=group[0].get("chapterId"),
            topicIds=_topic_ids_from_labels(
                item.get("relatedTopicLabels", []),
                topic_label_to_id,
            ),
        )
        speaker = _coerce_text(item.get("speaker"))
        if speaker:
            quote["speaker"] = speaker
        quotes.append(quote)

    glossary: List[GlossaryTerm] = []
    for index, item in enumerate(payload.get("glossary", [])[:24], start=1):
        if not isinstance(item, dict):
            continue
        term = _coerce_text(item.get("term"))
        explanation = _coerce_text(item.get("explanation"))
        if not term or not explanation:
            continue
        related_segment_ids: List[str] = []
        for raw_index in item.get("relatedSegmentIndexes", []) or []:
            segment_index = _safe_index(raw_index, len(transcript_segments) - 1)
            segment_id = transcript_segments[segment_index]["id"]
            if segment_id not in related_segment_ids:
                related_segment_ids.append(segment_id)
        glossary.append(
            GlossaryTerm(
                id=f"term_{index:02d}",
                term=term,
                explanation=explanation,
                relatedSegmentIds=related_segment_ids,
            )
        )

    questions: List[SuggestedQuestion] = []
    for index, item in enumerate(payload.get("questions", [])[:16], start=1):
        if not isinstance(item, dict):
            continue
        question = _coerce_text(item.get("question"))
        answer = _coerce_text(item.get("answer"))
        if not question or not answer:
            continue
        questions.append(
            SuggestedQuestion(
                id=f"question_{index:02d}",
                question=question,
                answer=answer,
                relatedTopicIds=_topic_ids_from_labels(
                    item.get("relatedTopicLabels", []),
                    topic_label_to_id,
                ),
            )
        )

    summary = {
        "shortAbstract": short_abstract,
        "fullAbstract": full_abstract,
        "creatorIntent": _coerce_text(summary_payload.get("creatorIntent")),
        "audience": _coerce_string_list(summary_payload.get("audience"), 12),
        "tags": _coerce_string_list(summary_payload.get("tags"), 12),
    }

    insight_payload = payload.get("insightBundle")
    analysis = ProjectAnalysis(
        projectId=project_id,
        version=1,
        transcript=list(transcript_segments),
        chapters=chapters,
        topics=topics,
        highlights=highlights,
        quotes=quotes,
        glossary=glossary,
        questions=questions,
        summary=summary,
        insightBundle={},
    )
    analysis["insightBundle"] = _build_insight_bundle(
        project_id,
        summary,
        chapters,
        topics,
        quotes,
        insight_payload if isinstance(insight_payload, dict) else None,
    )
    return analysis


def build_analysis_with_llm(project_id: str, raw_subtitles: Sequence[RawSubtitle]) -> ProjectAnalysis:
    transcript_segments = build_segments(raw_subtitles)
    transcript_text = _analysis_transcript_text(transcript_segments)
    if not transcript_text:
        raise RuntimeError("transcript is empty after subtitle normalization")

    analysis_chunk_size = max(1, int(os.environ.get("LLM_ANALYSIS_CHUNK_SIZE", "40")))
    analysis_max_workers = max(1, int(os.environ.get("LLM_ANALYSIS_MAX_WORKERS", "4")))
    subtitle_chunks = _chunk_sequence(raw_subtitles, analysis_chunk_size)

    if len(subtitle_chunks) == 1:
        payload = _request_analysis_payload(_build_full_analysis_messages(transcript_text))
        return _materialize_analysis_payload(project_id, transcript_segments, payload)

    chunk_payloads: list[dict[str, Any] | None] = [None] * len(subtitle_chunks)
    offsets = [0]
    for chunk in subtitle_chunks[:-1]:
        offsets.append(offsets[-1] + len(chunk))

    if analysis_max_workers == 1:
        for chunk_index, chunk in enumerate(subtitle_chunks):
            chunk_payloads[chunk_index] = _request_chunk_analysis(
                chunk_index, len(subtitle_chunks), chunk
            )
    else:
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=min(analysis_max_workers, len(subtitle_chunks))
        ) as executor:
            future_map = {
                executor.submit(
                    _request_chunk_analysis,
                    chunk_index,
                    len(subtitle_chunks),
                    chunk,
                ): chunk_index
                for chunk_index, chunk in enumerate(subtitle_chunks)
            }
            for future in concurrent.futures.as_completed(future_map):
                chunk_index = future_map[future]
                chunk_payloads[chunk_index] = future.result()

    merged_payload = _merge_chunk_payloads(
        [payload for payload in chunk_payloads if isinstance(payload, dict)],
        offsets,
    )
    return _materialize_analysis_payload(project_id, transcript_segments, merged_payload)


def build_view_model(project: dict, analysis: ProjectAnalysis) -> ProjectViewModel:
    return ProjectViewModel(
        project={
            "id": project["id"],
            "title": project["title"],
            "durationMs": project["durationMs"],
            "videoUrl": project["media"]["videoUrl"],
            "posterUrl": project["media"].get("posterUrl"),
            "status": project["status"],
        },
        tabs={
            "fullSummary": {
                "abstract": "",
                "highlights": [],
                "tags": [],
                "questions": [],
                "terms": [],
                "quotes": [],
            },
            "byTopic": [],
            "byTimeline": [],
            "transcript": analysis["transcript"],
        },
        linkage={
            "defaultActiveChapterId": None,
            "defaultActiveTopicId": None,
        },
    )


def persist_project_outputs(project: dict, analysis: ProjectAnalysis, view_model: ProjectViewModel) -> None:
    project_id = project["id"]
    write_json(project_file(project_id, "analysis.json"), analysis)
    write_json(project_file(project_id, "view-model.json"), view_model)
    write_json(project_file(project_id, "insight-bundle.json"), analysis["insightBundle"])
