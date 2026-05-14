import { promises as fs } from "node:fs";
import { NextResponse } from "next/server";
import { resolveProjectFile } from "@shared/storage";

export const runtime = "nodejs";

export async function GET(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  const filePath = resolveProjectFile(id, "video.mp4");
  try {
    const stat = await fs.stat(filePath);
    const range = request.headers.get("range");
    if (!range) {
      const buffer = await fs.readFile(filePath);
      return new NextResponse(buffer, {
        status: 200,
        headers: {
          "Content-Type": "video/mp4",
          "Content-Length": String(stat.size),
          "Accept-Ranges": "bytes"
        }
      });
    }

    const [startValue, endValue] = range.replace(/bytes=/, "").split("-");
    const start = Number(startValue);
    const end = endValue ? Number(endValue) : stat.size - 1;
    const chunk = await fs.readFile(filePath);
    const sliced = chunk.subarray(start, end + 1);
    return new NextResponse(sliced, {
      status: 206,
      headers: {
        "Content-Type": "video/mp4",
        "Content-Length": String(end - start + 1),
        "Content-Range": `bytes ${start}-${end}/${stat.size}`,
        "Accept-Ranges": "bytes"
      }
    });
  } catch {
    return NextResponse.json({ error: "video not found" }, { status: 404 });
  }
}
