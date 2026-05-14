import { NextResponse } from "next/server";
import { reanalyzeProject, runQueuedJobs } from "@/lib/server-data";

export async function POST(_: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  const job = await reanalyzeProject(id);
  await runQueuedJobs();
  return NextResponse.json({ job }, { status: 202 });
}
