import { NextResponse } from "next/server";
import { createProjectFromUpload } from "@/lib/server-data";

export async function POST(request: Request) {
  const formData = await request.formData();
  const file = formData.get("file");
  const title = String(formData.get("title") || "").trim();
  if (!(file instanceof File)) {
    return NextResponse.json({ error: "file is required" }, { status: 400 });
  }
  const bytes = new Uint8Array(await file.arrayBuffer());
  const payload = await createProjectFromUpload({
    title: title || undefined,
    fileName: file.name,
    bytes
  });
  return NextResponse.json(payload, { status: 201 });
}
