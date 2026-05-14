import { NextResponse } from "next/server";
import { getCollection } from "@/lib/server-data";

export async function GET(_: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  const collection = await getCollection(id);
  if (!collection) {
    return NextResponse.json({ error: "collection not found" }, { status: 404 });
  }
  return NextResponse.json({ collection });
}
