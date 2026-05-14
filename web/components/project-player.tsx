"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { ProjectViewModel, TranscriptSegment } from "@shared/contracts";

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

export function ProjectPlayer({ viewModel }: ProjectPlayerProps) {
  const [currentTimeMs, setCurrentTimeMs] = useState(0);
  const [activeSegmentId, setActiveSegmentId] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const transcript = viewModel.tabs.transcript;

  useEffect(() => {
    const activeSegment = findActiveSegment(transcript, currentTimeMs);
    setActiveSegmentId(activeSegment?.id || null);
  }, [currentTimeMs, transcript]);

  const activeSegment = useMemo(
    () => transcript.find((segment) => segment.id === activeSegmentId) ?? null,
    [activeSegmentId, transcript]
  );

  function seekTo(startMs: number, segmentId?: string) {
    if (videoRef.current) {
      videoRef.current.currentTime = startMs / 1000;
      videoRef.current.play().catch(() => {});
    }
    setCurrentTimeMs(startMs);
    if (segmentId) {
      setActiveSegmentId(segmentId);
    }
  }

  return (
    <div className="subtitle-workbench">
      <section className="video-stage">
        <div className="video-card">
          <div className="video-header">
            <div>
              <p className="eyebrow">Subtitle Review</p>
              <h1>{viewModel.project.title}</h1>
              <p className="support-copy">当前页面仅保留视频与字幕时间联动，方便先调 OCR 识别和时间对齐。</p>
            </div>
            <div className="meta-chip">
              <span>{formatTimestamp(viewModel.project.durationMs)}</span>
              <span>{viewModel.project.status}</span>
            </div>
          </div>
          <video
            ref={videoRef}
            controls
            preload="metadata"
            className="video-frame"
            src={viewModel.project.videoUrl}
            onTimeUpdate={(event) => {
              setCurrentTimeMs(event.currentTarget.currentTime * 1000);
            }}
          />
        </div>

        <div className="subtitle-side-rail">
          <div className="review-card">
            <div className="panel-header">
              <div>
                <h2>当前定位</h2>
                <p>播放时自动高亮字幕，点击字幕可直接跳播。</p>
              </div>
              <div className="live-indicator">
                <span className="dot" />
                <span>{formatTimestamp(currentTimeMs)}</span>
              </div>
            </div>

            {activeSegment ? (
              <div className="focus-segment">
                <div className="focus-timing">
                  <span>{formatTimestamp(activeSegment.startMs)}</span>
                  <span>{formatTimestamp(activeSegment.endMs)}</span>
                </div>
                <p>{activeSegment.normalizedText || activeSegment.text}</p>
              </div>
            ) : (
              <div className="focus-empty">
                <p>开始播放后，这里会显示当前命中的字幕片段。</p>
              </div>
            )}
          </div>

          <div className="subtitle-list-card">
            <div className="panel-header">
              <div>
                <h2>字幕与时间轴</h2>
                <p>先把这一层调顺，后面的校正和分析能力暂时不参与。</p>
              </div>
              <div className="meta-chip">
                <span>{transcript.length} 段</span>
              </div>
            </div>

            <div className="subtitle-list">
              {transcript.map((segment) => (
                <button
                  type="button"
                  key={segment.id}
                  className={`subtitle-row ${activeSegmentId === segment.id ? "is-active" : ""}`}
                  onClick={() => seekTo(segment.startMs, segment.id)}
                >
                  <div className="subtitle-times">
                    <span>{formatTimestamp(segment.startMs)}</span>
                    <span>{formatTimestamp(segment.endMs)}</span>
                  </div>
                  <div className="subtitle-copy">
                    <strong>#{segment.index}</strong>
                    <p>{segment.normalizedText || segment.text}</p>
                  </div>
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
