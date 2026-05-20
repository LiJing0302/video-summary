import { NextResponse } from "next/server";
import type { TranscriptSegment } from "@shared/contracts";
import { getProject, getProjectViewModel } from "@/lib/server-data";

type SubtitleFormat = "srt" | "vtt" | "txt" | "json";
type SubtitleVariant = "normalized" | "raw";

const FORMAT_CONTENT_TYPES: Record<SubtitleFormat, string> = {
  srt: "application/x-subrip; charset=utf-8",
  vtt: "text/vtt; charset=utf-8",
  txt: "text/plain; charset=utf-8",
  json: "application/json; charset=utf-8"
};

function parseFormat(value: string | null): SubtitleFormat {
  if (value === "vtt" || value === "txt" || value === "json") {
    return value;
  }
  return "srt";
}

function parseVariant(value: string | null): SubtitleVariant {
  return value === "raw" ? "raw" : "normalized";
}

function pad(value: number, size = 2) {
  return String(value).padStart(size, "0");
}

function formatSrtTimestamp(ms: number) {
  const normalizedMs = Math.max(0, Math.floor(ms));
  const hours = Math.floor(normalizedMs / 3_600_000);
  const minutes = Math.floor((normalizedMs % 3_600_000) / 60_000);
  const seconds = Math.floor((normalizedMs % 60_000) / 1000);
  const millis = normalizedMs % 1000;
  return `${pad(hours)}:${pad(minutes)}:${pad(seconds)},${pad(millis, 3)}`;
}

function formatVttTimestamp(ms: number) {
  return formatSrtTimestamp(ms).replace(",", ".");
}

function subtitleText(segment: TranscriptSegment, variant: SubtitleVariant) {
  const normalizedText = segment.normalizedText?.trim();
  const rawText = segment.text?.trim();
  return variant === "raw" ? rawText || normalizedText || "" : normalizedText || rawText || "";
}

function sanitizeSubtitleText(text: string) {
  return text.replace(/\r\n/g, "\n").replace(/\r/g, "\n").trim();
}

function buildSrt(segments: TranscriptSegment[], variant: SubtitleVariant) {
  return segments
    .map((segment, index) => {
      const text = sanitizeSubtitleText(subtitleText(segment, variant));
      return [
        String(index + 1),
        `${formatSrtTimestamp(segment.startMs)} --> ${formatSrtTimestamp(segment.endMs)}`,
        text
      ].join("\n");
    })
    .join("\n\n")
    .concat("\n");
}

function buildVtt(segments: TranscriptSegment[], variant: SubtitleVariant) {
  const cues = segments.map((segment) => {
    const text = sanitizeSubtitleText(subtitleText(segment, variant));
    return [
      `${formatVttTimestamp(segment.startMs)} --> ${formatVttTimestamp(segment.endMs)}`,
      text
    ].join("\n");
  });
  return `WEBVTT\n\n${cues.join("\n\n")}\n`;
}

function buildTxt(segments: TranscriptSegment[], variant: SubtitleVariant) {
  return segments
    .map((segment) => subtitleText(segment, variant))
    .filter(Boolean)
    .join("\n")
    .concat("\n");
}

function buildJson(segments: TranscriptSegment[], variant: SubtitleVariant) {
  return JSON.stringify(
    {
      variant,
      segments: segments.map((segment, index) => ({
        index: index + 1,
        id: segment.id,
        startMs: segment.startMs,
        endMs: segment.endMs,
        text: subtitleText(segment, variant),
        rawText: segment.text,
        normalizedText: segment.normalizedText,
        language: segment.language,
        sourceType: segment.sourceType,
        confidence: segment.confidence
      }))
    },
    null,
    2
  ).concat("\n");
}

function buildSubtitleFile(segments: TranscriptSegment[], format: SubtitleFormat, variant: SubtitleVariant) {
  switch (format) {
    case "vtt":
      return buildVtt(segments, variant);
    case "txt":
      return buildTxt(segments, variant);
    case "json":
      return buildJson(segments, variant);
    case "srt":
    default:
      return buildSrt(segments, variant);
  }
}

function safeFilenamePart(value: string) {
  return value
    .trim()
    .replace(/[\\/:*?"<>|]+/g, "-")
    .replace(/\s+/g, "-")
    .slice(0, 80) || "subtitles";
}

function asciiFilenamePart(value: string) {
  const ascii = value
    .normalize("NFKD")
    .replace(/[^\x20-\x7E]+/g, "")
    .replace(/[^A-Za-z0-9._-]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 80);
  return ascii || "subtitles";
}

export async function GET(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  const [project, viewModel] = await Promise.all([getProject(id), getProjectViewModel(id)]);
  if (!project || !viewModel) {
    return NextResponse.json({ error: "project subtitles not found" }, { status: 404 });
  }

  const url = new URL(request.url);
  const format = parseFormat(url.searchParams.get("format"));
  const variant = parseVariant(url.searchParams.get("variant"));
  const transcript = viewModel.tabs.transcript;
  if (!transcript.length) {
    return NextResponse.json({ error: "project has no subtitle segments" }, { status: 404 });
  }

  const body = buildSubtitleFile(transcript, format, variant);
  const title = safeFilenamePart(project.title || project.id);
  const suffix = variant === "raw" ? "raw" : "normalized";
  const filename = `${title}-${suffix}.${format}`;
  const fallbackFilename = `${asciiFilenamePart(project.id)}-${suffix}.${format}`;

  return new Response(body, {
    headers: {
      "Content-Type": FORMAT_CONTENT_TYPES[format],
      "Content-Disposition": `attachment; filename="${fallbackFilename}"; filename*=UTF-8''${encodeURIComponent(filename)}`,
      "Cache-Control": "no-store"
    }
  });
}
