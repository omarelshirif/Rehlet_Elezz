import { NextResponse } from "next/server";
import { apiServerFetchRaw } from "@/lib/api-server";

// Proxies Django's streaming plain-text sync job through to the client so the
// browser never needs to hold the JWT. Pipes the upstream ReadableStream body
// straight through without buffering the whole response.
export async function POST(
  _req: Request,
  { params }: { params: Promise<{ taskType: string }> }
) {
  const { taskType } = await params;

  const upstream = await apiServerFetchRaw(`/employee/sync/${taskType}/`, {
    method: "POST",
  });

  if (!upstream.body) {
    const text = await upstream.text().catch(() => "");
    return NextResponse.json(
      { success: false, error: text || "لا يوجد رد من الخادم" },
      { status: upstream.status }
    );
  }

  const contentType = upstream.headers.get("content-type") || "text/plain";

  return new NextResponse(upstream.body, {
    status: upstream.status,
    headers: {
      "Content-Type": contentType,
      "Cache-Control": "no-cache",
      "X-Accel-Buffering": "no",
    },
  });
}
