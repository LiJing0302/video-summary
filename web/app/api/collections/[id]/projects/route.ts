import { NextResponse } from "next/server";
import { addProjectToCollection } from "@/lib/server-data";

export async function POST(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  const body = await request.json();
  const projectId = String(body.projectId || "").trim();
  if (!projectId) {
    return NextResponse.json({ error: "projectId is required" }, { status: 400 });
  }
  const collection = await addProjectToCollection(id, projectId);
  if (!collection) {
    return NextResponse.json({ error: "collection not found" }, { status: 404 });
  }
  return NextResponse.json({ collection });
}
