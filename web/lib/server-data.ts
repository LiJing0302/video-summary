import path from "node:path";
import crypto from "node:crypto";
import {
  AnalysisJob,
  Collection,
  Project
} from "@shared/contracts";
import {
  ensureStorageLayout,
  listCollections,
  listProjects,
  readCollection,
  readCollectionViewModel,
  readProject,
  readProjectAnalysis,
  readProjectViewModel,
  writeCollection,
  writeJob,
  writeProject
} from "@shared/storage";
import { nowIso, slugify } from "@shared/utils";

export async function getProjects() {
  await ensureStorageLayout();
  return listProjects();
}

export async function getCollections() {
  await ensureStorageLayout();
  return listCollections();
}

export async function getProject(projectId: string) {
  return readProject(projectId);
}

export async function getProjectViewModel(projectId: string) {
  return readProjectViewModel(projectId);
}

export async function getProjectAnalysis(projectId: string) {
  return readProjectAnalysis(projectId);
}

export async function getCollection(collectionId: string) {
  return readCollection(collectionId);
}

export async function getCollectionViewModel(collectionId: string) {
  return readCollectionViewModel(collectionId);
}

function inferSourceType(url: string): Project["sourceType"] {
  if (url.includes("bilibili.com") || url.includes("b23.tv")) return "bilibili";
  if (url.includes("xiaohongshu.com") || url.includes("xhslink.com")) return "xiaohongshu";
  if (url.includes("douyin.com") || url.includes("v.douyin.com")) return "douyin";
  if (url.includes("youtube.com") || url.includes("youtu.be")) return "youtube";
  return "upload";
}

export async function createProjectFromImport(input: { sourceUrl: string; title?: string }) {
  await ensureStorageLayout();
  const idBase = slugify(input.title || "video") || "video";
  const projectId = `proj-${idBase}-${crypto.randomUUID().slice(0, 8)}`;
  const timestamp = nowIso();
  const project: Project = {
    id: projectId,
    title: input.title || "待分析视频",
    sourceType: inferSourceType(input.sourceUrl),
    sourceUrl: input.sourceUrl,
    durationMs: 0,
    language: "unknown",
    status: "draft",
    createdAt: timestamp,
    updatedAt: timestamp,
    media: {
      videoUrl: `/api/projects/${projectId}/media/video`
    },
    assets: {
      sourceDirectory: ""
    },
    metrics: {
      transcriptSource: "asr",
      chapterCount: 0,
      topicCount: 0,
      segmentCount: 0
    }
  };
  await writeProject(project);
  const job: AnalysisJob = {
    id: `job-${crypto.randomUUID().slice(0, 10)}`,
    type: "analyze_project",
    status: "queued",
    projectId,
    payload: {
      sourceUrl: input.sourceUrl
    },
    createdAt: timestamp,
    updatedAt: timestamp
  };
  await writeJob(job);
  return { project, job };
}

export async function createProjectFromUpload(input: { title?: string; fileName: string; bytes: Uint8Array }) {
  await ensureStorageLayout();
  const idBase = slugify(input.title || input.fileName.replace(/\.[^.]+$/, "")) || "upload";
  const projectId = `proj-${idBase}-${crypto.randomUUID().slice(0, 8)}`;
  const timestamp = nowIso();
  const { resolveProjectFile } = await import("@shared/storage");
  const uploadFile = resolveProjectFile(projectId, "uploaded.mp4");
  await import("node:fs/promises").then((fs) => fs.mkdir(path.dirname(uploadFile), { recursive: true }).then(() => fs.writeFile(uploadFile, input.bytes)));
  const project: Project = {
    id: projectId,
    title: input.title || input.fileName,
    sourceType: "upload",
    durationMs: 0,
    language: "unknown",
    status: "draft",
    createdAt: timestamp,
    updatedAt: timestamp,
    media: {
      videoUrl: `/api/projects/${projectId}/media/video`
    },
    assets: {
      sourceDirectory: ""
    },
    metrics: {
      transcriptSource: "asr",
      chapterCount: 0,
      topicCount: 0,
      segmentCount: 0
    }
  };
  await writeProject(project);
  const job: AnalysisJob = {
    id: `job-${crypto.randomUUID().slice(0, 10)}`,
    type: "analyze_project",
    status: "queued",
    projectId,
    payload: {
      fileName: input.fileName
    },
    createdAt: timestamp,
    updatedAt: timestamp
  };
  await writeJob(job);
  return { project, job };
}

export async function reanalyzeProject(projectId: string) {
  const timestamp = nowIso();
  const job: AnalysisJob = {
    id: `job-${crypto.randomUUID().slice(0, 10)}`,
    type: "reanalyze_project",
    status: "queued",
    projectId,
    payload: {},
    createdAt: timestamp,
    updatedAt: timestamp
  };
  await writeJob(job);
  return job;
}

export async function createCollection(input: { title: string; description?: string; projectIds?: string[] }) {
  const timestamp = nowIso();
  const idBase = slugify(input.title) || "collection";
  const collection: Collection = {
    id: `col-${idBase}-${crypto.randomUUID().slice(0, 8)}`,
    title: input.title,
    description: input.description,
    projectIds: input.projectIds || [],
    createdAt: timestamp,
    updatedAt: timestamp
  };
  await writeCollection(collection);
  if (collection.projectIds.length > 0) {
    await runCollectionSummary(collection.id);
  }
  return collection;
}

export async function addProjectToCollection(collectionId: string, projectId: string) {
  const collection = await readCollection(collectionId);
  if (!collection) {
    return null;
  }
  if (!collection.projectIds.includes(projectId)) {
    collection.projectIds.push(projectId);
  }
  collection.updatedAt = nowIso();
  await writeCollection(collection);
  await runCollectionSummary(collectionId);
  return collection;
}

export async function runQueuedJobs() {
  return;
}

export async function runCollectionSummary(collectionId: string) {
  const timestamp = nowIso();
  const job: AnalysisJob = {
    id: `job-${crypto.randomUUID().slice(0, 10)}`,
    type: "summarize_collection",
    status: "queued",
    collectionId,
    payload: {},
    createdAt: timestamp,
    updatedAt: timestamp
  };
  await writeJob(job);
}
