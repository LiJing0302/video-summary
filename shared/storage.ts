import path from "node:path";
import { promises as fs } from "node:fs";
import {
  AnalysisJob,
  Collection,
  CollectionViewModel,
  Project,
  ProjectAnalysis,
  ProjectViewModel
} from "./contracts";

const ROOT_DIR = path.resolve(process.cwd(), "..");
const APP_DATA_DIR = process.env.APP_DATA_DIR
  ? path.resolve(process.env.APP_DATA_DIR)
  : path.join(ROOT_DIR, "app_data");
const PROJECTS_DIR = path.join(APP_DATA_DIR, "projects");
const COLLECTIONS_DIR = path.join(APP_DATA_DIR, "collections");
const JOBS_DIR = path.join(APP_DATA_DIR, "jobs");

async function ensureDir(dirPath: string) {
  await fs.mkdir(dirPath, { recursive: true });
}

async function readJson<T>(filePath: string): Promise<T | null> {
  try {
    const raw = await fs.readFile(filePath, "utf-8");
    return JSON.parse(raw) as T;
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") {
      return null;
    }
    throw error;
  }
}

async function writeJson(filePath: string, value: unknown) {
  await ensureDir(path.dirname(filePath));
  await fs.writeFile(filePath, JSON.stringify(value, null, 2), "utf-8");
}

function projectDir(projectId: string) {
  return path.join(PROJECTS_DIR, projectId);
}

function collectionDir(collectionId: string) {
  return path.join(COLLECTIONS_DIR, collectionId);
}

function jobPath(jobId: string) {
  return path.join(JOBS_DIR, `${jobId}.json`);
}

export async function ensureStorageLayout() {
  await Promise.all([
    ensureDir(PROJECTS_DIR),
    ensureDir(COLLECTIONS_DIR),
    ensureDir(JOBS_DIR)
  ]);
}

export async function listProjects(): Promise<Project[]> {
  await ensureStorageLayout();
  const entries = await fs.readdir(PROJECTS_DIR, { withFileTypes: true });
  const projects = await Promise.all(
    entries
      .filter((entry) => entry.isDirectory())
      .map(async (entry) => readJson<Project>(path.join(PROJECTS_DIR, entry.name, "project.json")))
  );
  return projects
    .filter((project): project is Project => Boolean(project) && project!.sourceType !== "sample")
    .sort((a, b) => (b.updatedAt > a.updatedAt ? 1 : -1));
}

export async function readProject(projectId: string) {
  return readJson<Project>(path.join(projectDir(projectId), "project.json"));
}

export async function writeProject(project: Project) {
  await writeJson(path.join(projectDir(project.id), "project.json"), project);
}

export async function readProjectAnalysis(projectId: string) {
  return readJson<ProjectAnalysis>(path.join(projectDir(projectId), "analysis.json"));
}

export async function writeProjectAnalysis(projectId: string, analysis: ProjectAnalysis) {
  await writeJson(path.join(projectDir(projectId), "analysis.json"), analysis);
}

export async function readProjectViewModel(projectId: string) {
  return readJson<ProjectViewModel>(path.join(projectDir(projectId), "view-model.json"));
}

export async function writeProjectViewModel(projectId: string, viewModel: ProjectViewModel) {
  await writeJson(path.join(projectDir(projectId), "view-model.json"), viewModel);
}

export async function listCollections(): Promise<Collection[]> {
  await ensureStorageLayout();
  const entries = await fs.readdir(COLLECTIONS_DIR, { withFileTypes: true });
  const collections = await Promise.all(
    entries
      .filter((entry) => entry.isDirectory())
      .map(async (entry) => readJson<Collection>(path.join(COLLECTIONS_DIR, entry.name, "collection.json")))
  );
  return collections.filter(
    (collection): collection is Collection => Boolean(collection) && collection!.id !== "sample-voice-ai"
  );
}

export async function readCollection(collectionId: string) {
  return readJson<Collection>(path.join(collectionDir(collectionId), "collection.json"));
}

export async function writeCollection(collection: Collection) {
  await writeJson(path.join(collectionDir(collection.id), "collection.json"), collection);
}

export async function readCollectionViewModel(collectionId: string) {
  return readJson<CollectionViewModel>(path.join(collectionDir(collectionId), "view-model.json"));
}

export async function writeCollectionViewModel(collectionId: string, viewModel: CollectionViewModel) {
  await writeJson(path.join(collectionDir(collectionId), "view-model.json"), viewModel);
}

export async function listJobs(): Promise<AnalysisJob[]> {
  await ensureStorageLayout();
  const entries = await fs.readdir(JOBS_DIR, { withFileTypes: true });
  const jobs = await Promise.all(
    entries
      .filter((entry) => entry.isFile() && entry.name.endsWith(".json"))
      .map(async (entry) => readJson<AnalysisJob>(path.join(JOBS_DIR, entry.name)))
  );
  return jobs.filter(Boolean) as AnalysisJob[];
}

export async function readJob(jobId: string) {
  return readJson<AnalysisJob>(jobPath(jobId));
}

export async function writeJob(job: AnalysisJob) {
  await writeJson(jobPath(job.id), job);
}

export function resolveProjectFile(projectId: string, relativePath: string) {
  return path.join(projectDir(projectId), relativePath);
}

export function publicProjectMediaUrl(projectId: string) {
  return `/api/projects/${projectId}/media/video`;
}
