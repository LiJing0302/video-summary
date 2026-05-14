from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, TypedDict


ProjectStatus = Literal["draft", "ingesting", "processing", "ready", "failed"]
TranscriptSourceType = Literal["platform", "embedded", "ocr", "asr"]


class TranscriptSegment(TypedDict, total=False):
    id: str
    index: int
    startMs: int
    endMs: int
    text: str
    normalizedText: str
    speaker: str
    language: Literal["zh", "en", "mixed"]
    sourceType: TranscriptSourceType
    confidence: float
    chapterId: str
    topicIds: List[str]
    tokens: List[Dict[str, Any]]


class Chapter(TypedDict):
    id: str
    index: int
    title: str
    startMs: int
    endMs: int
    summary: str
    takeaway: str
    segmentIds: List[str]
    topicIds: List[str]
    keywords: List[str]


class TopicCluster(TypedDict):
    id: str
    label: str
    summary: str
    chapterIds: List[str]
    segmentIds: List[str]
    keywords: List[str]
    evidenceQuotes: List[str]
    anchorStartMs: int
    anchorEndMs: int


class Highlight(TypedDict, total=False):
    id: str
    text: str
    icon: str
    startMs: int
    endMs: int
    relatedTopicIds: List[str]


class KeyQuote(TypedDict, total=False):
    id: str
    text: str
    speaker: str
    startMs: int
    endMs: int
    chapterId: str
    topicIds: List[str]


class GlossaryTerm(TypedDict):
    id: str
    term: str
    explanation: str
    relatedSegmentIds: List[str]


class SuggestedQuestion(TypedDict):
    id: str
    question: str
    answer: str
    relatedTopicIds: List[str]


class ProjectAnalysis(TypedDict):
    projectId: str
    version: int
    transcript: List[TranscriptSegment]
    chapters: List[Chapter]
    topics: List[TopicCluster]
    highlights: List[Highlight]
    quotes: List[KeyQuote]
    glossary: List[GlossaryTerm]
    questions: List[SuggestedQuestion]
    summary: Dict[str, Any]
    insightBundle: Dict[str, Any]


class ProjectViewModel(TypedDict):
    project: Dict[str, Any]
    tabs: Dict[str, Any]
    linkage: Dict[str, Optional[str]]
