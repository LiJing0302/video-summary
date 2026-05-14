import { NextResponse } from "next/server";
import { createProjectFromImport } from "@/lib/server-data";

export async function POST(request: Request) {
  const body = await request.json();
  const sourceUrl = String(body.sourceUrl || "").trim();
  const title = String(body.title || "").trim();
  if (!sourceUrl) {
    return NextResponse.json({ error: "sourceUrl is required" }, { status: 400 });
  }
  const payload = await createProjectFromImport({ sourceUrl, title: title || undefined });
  return NextResponse.json(payload, { status: 201 });
}
