export type ProjectStatus = "draft" | "ingesting" | "processing" | "ready" | "failed";
export type SourceType = "upload" | "bilibili" | "xiaohongshu" | "douyin" | "youtube" | "sample";
export type TranscriptSourceType = "platform" | "embedded" | "ocr" | "asr";
export type JobType = "analyze_project" | "reanalyze_project" | "summarize_collection";
export type JobStatus = "queued" | "running" | "completed" | "failed";

export type MediaAssets = {
  videoUrl: string;
  audioUrl?: string;
  waveformUrl?: string;
  posterUrl?: string;
  thumbnailsVttUrl?: string;
};

export type AssetLinks = {
  rawSubtitleUrl?: string;
  normalizedSubtitleUrl?: string;
  transcriptJsonUrl?: string;
  analysisJsonUrl?: string;
  viewModelJsonUrl?: string;
  sourceDirectory?: string;
};

export type ProjectMetrics = {
  transcriptSource: TranscriptSourceType;
  transcriptConfidence?: number;
  chapterCount: number;
  topicCount: number;
  segmentCount: number;
};

export type Project = {
  id: string;
  title: string;
  sourceType: SourceType;
  sourceUrl?: string;
  coverImageUrl?: string;
  durationMs: number;
  language: string;
  status: ProjectStatus;
  error?: string;
  createdAt: string;
  updatedAt: string;
  media: MediaAssets;
  assets: AssetLinks;
  metrics: ProjectMetrics;
};

export type TranscriptToken = {
  text: string;
  startMs: number;
  endMs: number;
};

export type TranscriptSegment = {
  id: string;
  index: number;
  startMs: number;
  endMs: number;
  text: string;
  normalizedText: string;
  speaker?: string;
  language: "zh" | "en" | "mixed";
  sourceType: TranscriptSourceType;
  confidence?: number;
  chapterId?: string;
  topicIds: string[];
  tokens?: TranscriptToken[];
};

export type Chapter = {
  id: string;
  index: number;
  title: string;
  startMs: number;
  endMs: number;
  summary: string;
  takeaway?: string;
  segmentIds: string[];
  topicIds: string[];
  keywords: string[];
};

export type TopicCluster = {
  id: string;
  label: string;
  summary: string;
  chapterIds: string[];
  segmentIds: string[];
  keywords: string[];
  evidenceQuotes: string[];
  anchorStartMs: number;
  anchorEndMs: number;
};

export type Highlight = {
  id: string;
  text: string;
  icon?: string;
  startMs?: number;
  endMs?: number;
  relatedTopicIds: string[];
};

export type KeyQuote = {
  id: string;
  text: string;
  speaker?: string;
  startMs: number;
  endMs: number;
  chapterId?: string;
  topicIds: string[];
};

export type GlossaryTerm = {
  id: string;
  term: string;
  explanation: string;
  relatedSegmentIds: string[];
};

export type SuggestedQuestion = {
  id: string;
  question: string;
  answer: string;
  relatedTopicIds: string[];
};

export type ProjectInsightBundle = {
  projectId: string;
  title: string;
  overview: string;
  tags: string[];
  keywords: string[];
  chapters: Array<{
    title: string;
    startMs: number;
    endMs: number;
    summary: string;
  }>;
  topics: Array<{
    label: string;
    summary: string;
    keywords: string[];
  }>;
  keyQuotes: Array<{
    text: string;
    startMs: number;
    endMs: number;
  }>;
  entities: Array<{
    name: string;
    type: "product" | "person" | "concept" | "tool";
  }>;
};

export type ProjectSummaryView = {
  overview: string;
  highlights: Highlight[];
  themes: TopicCluster[];
  timeline: Chapter[];
  quotes: KeyQuote[];
  questions: SuggestedQuestion[];
  terms: GlossaryTerm[];
  tags: string[];
};

export type ProjectAnalysis = {
  projectId: string;
  version: number;
  transcript: TranscriptSegment[];
  chapters: Chapter[];
  topics: TopicCluster[];
  highlights: Highlight[];
  quotes: KeyQuote[];
  glossary: GlossaryTerm[];
  questions: SuggestedQuestion[];
  summary: {
    shortAbstract: string;
    fullAbstract: string;
    creatorIntent?: string;
    audience?: string[];
    tags: string[];
  };
  insightBundle: ProjectInsightBundle;
};

export type ProjectViewModel = {
  project: {
    id: string;
    title: string;
    durationMs: number;
    videoUrl: string;
    posterUrl?: string;
    status: ProjectStatus;
  };
  tabs: {
    fullSummary: {
      abstract: string;
      highlights: Highlight[];
      tags: string[];
      questions: SuggestedQuestion[];
      terms: GlossaryTerm[];
      quotes: KeyQuote[];
    };
    byTopic: TopicCluster[];
    byTimeline: Chapter[];
    transcript: TranscriptSegment[];
  };
  linkage: {
    defaultActiveChapterId?: string;
    defaultActiveTopicId?: string;
  };
};

export type Collection = {
  id: string;
  title: string;
  description?: string;
  projectIds: string[];
  createdAt: string;
  updatedAt: string;
};

export type CollectionViewModel = {
  collection: Collection;
  overview: string;
  commonThemes: Array<{
    label: string;
    summary: string;
    projectIds: string[];
    keywords: string[];
  }>;
  differences: Array<{
    label: string;
    summary: string;
    projectIds: string[];
  }>;
  projectComparisons: Array<{
    projectId: string;
    title: string;
    overview: string;
    tags: string[];
  }>;
  crossProjectTimeline: Array<{
    projectId: string;
    title: string;
    chapterTitle: string;
    summary: string;
    startMs: number;
    endMs: number;
  }>;
  recommendedQuotes: Array<{
    projectId: string;
    text: string;
    startMs: number;
    endMs: number;
  }>;
};

export type AnalysisJob = {
  id: string;
  type: JobType;
  status: JobStatus;
  projectId?: string;
  collectionId?: string;
  payload: Record<string, unknown>;
  createdAt: string;
  updatedAt: string;
  error?: string;
};
