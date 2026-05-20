"use server";

import { redirect } from "next/navigation";
import { createCollection, createProjectFromImport, createProjectFromUpload } from "@/lib/server-data";

export async function createImportAction(formData: FormData) {
  const sourceUrl = String(formData.get("sourceUrl") || "").trim();
  const title = String(formData.get("title") || "").trim();
  if (!sourceUrl) {
    return;
  }
  const { project } = await createProjectFromImport({ sourceUrl, title: title || undefined });
  redirect(`/projects/${encodeURIComponent(project.id)}`);
}

export async function createUploadAction(formData: FormData) {
  const file = formData.get("file");
  const title = String(formData.get("title") || "").trim();
  if (!(file instanceof File)) {
    return;
  }
  const bytes = new Uint8Array(await file.arrayBuffer());
  const { project } = await createProjectFromUpload({
    title: title || undefined,
    fileName: file.name,
    bytes
  });
  redirect(`/projects/${encodeURIComponent(project.id)}`);
}

export async function createCollectionAction(formData: FormData) {
  const title = String(formData.get("title") || "").trim();
  const description = String(formData.get("description") || "").trim();
  if (!title) {
    return;
  }
  const collection = await createCollection({ title, description: description || undefined, projectIds: [] });
  redirect(`/collections/${encodeURIComponent(collection.id)}`);
}
