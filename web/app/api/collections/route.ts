import { NextResponse } from "next/server";
import { createCollection, getCollections } from "@/lib/server-data";

export async function GET() {
  const collections = await getCollections();
  return NextResponse.json({ collections });
}

export async function POST(request: Request) {
  const body = await request.json();
  const title = String(body.title || "").trim();
  const description = String(body.description || "").trim();
  const projectIds = Array.isArray(body.projectIds) ? body.projectIds.map(String) : [];
  if (!title) {
    return NextResponse.json({ error: "title is required" }, { status: 400 });
  }
  const collection = await createCollection({ title, description: description || undefined, projectIds });
  return NextResponse.json({ collection }, { status: 201 });
}
