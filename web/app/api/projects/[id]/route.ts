import { NextResponse } from "next/server";
import { getProject, getProjectAnalysis } from "@/lib/server-data";

export async function GET(_: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  const [project, analysis] = await Promise.all([getProject(id), getProjectAnalysis(id)]);
  if (!project) {
    return NextResponse.json({ error: "project not found" }, { status: 404 });
  }
  return NextResponse.json({ project, analysis });
}
