import { NextResponse } from "next/server";
import { getCollectionViewModel } from "@/lib/server-data";

export async function GET(_: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  const viewModel = await getCollectionViewModel(id);
  if (!viewModel) {
    return NextResponse.json({ error: "collection view model not found" }, { status: 404 });
  }
  return NextResponse.json(viewModel);
}
