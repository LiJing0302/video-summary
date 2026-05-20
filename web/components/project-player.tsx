"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { Highlight, ProjectViewModel, TranscriptSegment } from "@shared/contracts";

type ProjectPlayerProps = {
  viewModel: ProjectViewModel;
};

function formatTimestamp(ms: number) {
  const totalSeconds = Math.floor(ms / 1000);
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  return hours > 0
    ? `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`
    : `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

function findActiveSegment(segments: TranscriptSegment[], timeMs: number) {
  return segments.find((segment) => timeMs >= segment.startMs && timeMs <= segment.endMs) ?? null;
}

function buildHighlights(transcript: TranscriptSegment[]): Highlight[] {
  return transcript.slice(0, 5).map((segment, index) => ({
    id: `placeholder-${segment.id}`,
    text: segment.normalizedText || segment.text,
    icon: ["✨", "🧠", "🎯", "📝", "🔎"][index] || "•",
    startMs: segment.startMs,
    endMs: segment.endMs,
    relatedTopicIds: []
  }));
}

function centerElementInScrollContainer(container: HTMLElement, element: HTMLElement, behavior: ScrollBehavior) {
  const containerRect = container.getBoundingClientRect();
  const elementRect = element.getBoundingClientRect();
  const currentOffset = elementRect.top - containerRect.top;
  const targetScrollTop =
    container.scrollTop + currentOffset - container.clientHeight / 2 + elementRect.height / 2;

  container.scrollTo({
    top: Math.max(0, targetScrollTop),
    behavior
  });
}

const USER_SCROLL_RESUME_DELAY_MS = 1800;

export function ProjectPlayer({ viewModel }: ProjectPlayerProps) {
  const [currentTimeMs, setCurrentTimeMs] = useState(0);
  const [activeSegmentId, setActiveSegmentId] = useState<string | null>(null);
  const [rightTab, setRightTab] = useState<"summary" | "transcript">("summary");
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const transcriptScrollRef = useRef<HTMLDivElement | null>(null);
  const transcriptRowRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const isAutoScrollingRef = useRef(false);
  const userScrollPauseRef = useRef(false);
  const autoScrollReleaseTimerRef = useRef<number | null>(null);
  const userScrollResumeTimerRef = useRef<number | null>(null);
  const transcript = viewModel.tabs.transcript;
  const normalizedSrtExportUrl = `/api/projects/${viewModel.project.id}/subtitles/export?format=srt`;
  const rawSrtExportUrl = `/api/projects/${viewModel.project.id}/subtitles/export?format=srt&variant=raw`;
  const vttExportUrl = `/api/projects/${viewModel.project.id}/subtitles/export?format=vtt`;
  const textExportUrl = `/api/projects/${viewModel.project.id}/subtitles/export?format=txt`;
  const jsonExportUrl = `/api/projects/${viewModel.project.id}/subtitles/export?format=json`;

  useEffect(() => {
    const activeSegment = findActiveSegment(transcript, currentTimeMs);
    setActiveSegmentId(activeSegment?.id || null);
  }, [currentTimeMs, transcript]);

  const activeSegment = useMemo(
    () => transcript.find((segment) => segment.id === activeSegmentId) ?? null,
    [activeSegmentId, transcript]
  );

  useEffect(() => {
    if (!activeSegmentId || rightTab !== "transcript") {
      return;
    }
    if (userScrollPauseRef.current) {
      return;
    }
    const scrollContainer = transcriptScrollRef.current;
    const activeRow = transcriptRowRefs.current[activeSegmentId];
    if (!scrollContainer || !activeRow) {
      return;
    }

    requestAnimationFrame(() => {
      isAutoScrollingRef.current = true;
      centerElementInScrollContainer(scrollContainer, activeRow, "smooth");
      if (autoScrollReleaseTimerRef.current) {
        window.clearTimeout(autoScrollReleaseTimerRef.current);
      }
      autoScrollReleaseTimerRef.current = window.setTimeout(() => {
        isAutoScrollingRef.current = false;
      }, 500);
    });
  }, [activeSegmentId, rightTab]);

  useEffect(() => {
    return () => {
      if (autoScrollReleaseTimerRef.current) {
        window.clearTimeout(autoScrollReleaseTimerRef.current);
      }
      if (userScrollResumeTimerRef.current) {
        window.clearTimeout(userScrollResumeTimerRef.current);
      }
    };
  }, []);

  const summaryHighlights = useMemo(() => {
    if (viewModel.tabs.fullSummary.highlights.length > 0) {
      return viewModel.tabs.fullSummary.highlights;
    }
    return buildHighlights(transcript);
  }, [transcript, viewModel.tabs.fullSummary.highlights]);

  const abstractText = useMemo(() => {
    if (viewModel.tabs.fullSummary.abstract.trim()) {
      return viewModel.tabs.fullSummary.abstract;
    }
    return transcript
      .slice(0, 4)
      .map((segment) => segment.normalizedText || segment.text)
      .join(" ");
  }, [transcript, viewModel.tabs.fullSummary.abstract]);

  function seekTo(startMs: number, segmentId?: string) {
    if (videoRef.current) {
      videoRef.current.currentTime = startMs / 1000;
      void videoRef.current.play().catch(() => {});
    }
    setCurrentTimeMs(startMs);
    if (segmentId) {
      setActiveSegmentId(segmentId);
      requestAnimationFrame(() => {
        const scrollContainer = transcriptScrollRef.current;
        const activeRow = transcriptRowRefs.current[segmentId];
        if (scrollContainer && activeRow) {
          isAutoScrollingRef.current = true;
          centerElementInScrollContainer(scrollContainer, activeRow, "auto");
          if (autoScrollReleaseTimerRef.current) {
            window.clearTimeout(autoScrollReleaseTimerRef.current);
          }
          autoScrollReleaseTimerRef.current = window.setTimeout(() => {
            isAutoScrollingRef.current = false;
          }, 120);
        }
      });
    }
  }

  function handleTranscriptScroll() {
    if (isAutoScrollingRef.current) {
      return;
    }
    userScrollPauseRef.current = true;
    if (userScrollResumeTimerRef.current) {
      window.clearTimeout(userScrollResumeTimerRef.current);
    }
    userScrollResumeTimerRef.current = window.setTimeout(() => {
      userScrollPauseRef.current = false;
    }, USER_SCROLL_RESUME_DELAY_MS);
  }

  return (
    <div className="workspace-shell">
      <aside className="workspace-sidebar">
        <div className="brand-badge">VS</div>

        <button type="button" className="sidebar-primary">
          <span className="sidebar-primary-icon">✦</span>
          <span>新总结</span>
        </button>

        <div className="sidebar-group">
          <p className="sidebar-label">知识库</p>
          <button type="button" className="sidebar-link is-active">
            <span>当前项目</span>
            <small>{viewModel.project.title}</small>
          </button>
          <button type="button" className="sidebar-link">
            <span>字幕脚本</span>
            <small>{transcript.length} 段</small>
          </button>
        </div>

        <div className="sidebar-group">
          <p className="sidebar-label">探索</p>
          <button type="button" className="sidebar-link">
            <span>动态</span>
            <small>Beta</small>
          </button>
          <button type="button" className="sidebar-link">
            <span>合集</span>
            <small>稍后接入</small>
          </button>
        </div>

        <div className="sidebar-upgrade">
          <strong>布局调试中</strong>
          <p>当前先把工作区排版、信息层级和视觉结构对齐参考图。</p>
        </div>
      </aside>

      <section className="workspace-main">
        <header className="workspace-toolbar">
          <div className="toolbar-group">
            <button type="button" className="toolbar-chip is-active">
              全文总结
            </button>
            <button type="button" className="toolbar-chip">
              原文细读
            </button>
            <button type="button" className="toolbar-chip">
              字幕脚本
            </button>
          </div>
          <div className="toolbar-group is-compact">
            <button type="button" className="toolbar-icon">
              总结设置
            </button>
            <button type="button" className="toolbar-icon">
              自定义总结
            </button>
          </div>
        </header>

        <div className="workspace-columns">
          <section className="content-column">
            <div className="media-column">
              <div className="media-frame-card">
                <div className="media-frame-topbar">
                  <span className="media-frame-dot" />
                  <span className="media-frame-dot" />
                  <span className="media-frame-dot" />
                </div>
                <video
                  ref={videoRef}
                  controls
                  preload="metadata"
                  className="reference-video-frame"
                  src={viewModel.project.videoUrl}
                  onTimeUpdate={(event) => {
                    setCurrentTimeMs(event.currentTarget.currentTime * 1000);
                  }}
                />
              </div>

              <div className="transport-row">
                <div className="transport-group">
                  <button type="button" className="transport-button">
                    «
                  </button>
                  <button type="button" className="transport-button">
                    1x
                  </button>
                  <button type="button" className="transport-button">
                    »
                  </button>
                </div>
                <div className="transport-group">
                  <button type="button" className="transport-button">
                    截图
                  </button>
                  <button type="button" className="transport-button">
                    全屏
                  </button>
                </div>
              </div>
            </div>
          </section>

          <aside className="summary-column">
            <div className="summary-toolbar">
              <button type="button" className="summary-action">
                复制
              </button>
              <a className="summary-action" href={normalizedSrtExportUrl}>
                下载字幕
              </a>
              <button type="button" className="summary-action accent">
                分享
              </button>
            </div>

            <div className="summary-panel-shell">
              <div className="summary-tab-row">
                <button
                  type="button"
                  className={`summary-tab ${rightTab === "summary" ? "is-active" : ""}`}
                  onClick={() => setRightTab("summary")}
                >
                  全文总结
                </button>
                <button
                  type="button"
                  className={`summary-tab ${rightTab === "transcript" ? "is-active" : ""}`}
                  onClick={() => setRightTab("transcript")}
                >
                  字幕脚本
                </button>
              </div>

              {rightTab === "summary" ? (
                <div className="summary-tab-panel">
                  <div className="summary-status-row">
                    <span className="summary-status-dot" />
                    <span>总结完成</span>
                  </div>

                  <section className="summary-section">
                    <h2>摘要</h2>
                    <p>{abstractText || "当前项目还没有摘要内容，后面会逐步接回内容生成与编辑能力。"}</p>
                  </section>

                  <section className="summary-section">
                    <h2>亮点</h2>
                    <ul className="summary-bullets">
                      {summaryHighlights.map((item) => (
                        <li key={item.id}>
                          <span className="bullet-icon">{item.icon || "•"}</span>
                          <button type="button" onClick={() => item.startMs !== undefined && seekTo(item.startMs)}>
                            {item.text}
                          </button>
                        </li>
                      ))}
                    </ul>
                  </section>

                  <section className="summary-section">
                    <h2>当前定位</h2>
                    {activeSegment ? (
                      <div className="active-segment-card">
                        <div className="active-segment-meta">
                          <span>{formatTimestamp(activeSegment.startMs)}</span>
                          <span>{formatTimestamp(activeSegment.endMs)}</span>
                        </div>
                        <p>{activeSegment.normalizedText || activeSegment.text}</p>
                      </div>
                    ) : (
                      <div className="active-segment-card is-empty">
                        <p>播放视频后，这里会同步显示当前高亮字幕。</p>
                      </div>
                    )}
                  </section>
                </div>
              ) : (
                <div className="script-tab-panel">
                  <div className="script-tab-header">
                    <div>
                      <h2>字幕脚本</h2>
                      <p>右侧区域保持满高，仅字幕列表滚动，便于逐段对齐时间轴。</p>
                    </div>
                    <div className="script-tab-tools">
                      <span className="script-tab-count">{transcript.length} 段</span>
                      <div className="subtitle-export-group" aria-label="字幕导出格式">
                        <a href={normalizedSrtExportUrl}>SRT</a>
                        <a href={vttExportUrl}>VTT</a>
                        <a href={textExportUrl}>TXT</a>
                        <a href={jsonExportUrl}>JSON</a>
                        <a href={rawSrtExportUrl}>原始 SRT</a>
                      </div>
                    </div>
                  </div>

                  <div className="summary-transcript-scroll" ref={transcriptScrollRef} onScroll={handleTranscriptScroll}>
                    {transcript.map((segment) => (
                      <button
                        type="button"
                        key={segment.id}
                        ref={(node) => {
                          transcriptRowRefs.current[segment.id] = node;
                        }}
                        className={`summary-transcript-row ${activeSegmentId === segment.id ? "is-active" : ""}`}
                        onClick={() => seekTo(segment.startMs, segment.id)}
                      >
                        <span className="summary-transcript-time">{formatTimestamp(segment.startMs)}</span>
                        <span className="summary-transcript-copy">{segment.normalizedText || segment.text}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </aside>
        </div>
      </section>
    </div>
  );
}
