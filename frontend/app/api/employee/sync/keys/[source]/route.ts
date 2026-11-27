import { NextResponse } from "next/server";
import { apiServerFetch, ApiServerError } from "@/lib/api-server";

const MAX_KEY_LENGTH = 4000;

function failure(err: unknown): NextResponse {
  if (err instanceof ApiServerError) {
    return NextResponse.json(err.data ?? { detail: err.message }, { status: err.status });
  }
  return NextResponse.json({ detail: "خطأ غير متوقع" }, { status: 500 });
}

/** Django's path for one source's key. The name is checked so it can't reach another endpoint. */
function djangoPath(source: string): string | null {
  return /^[a-z_]{1,20}$/.test(source) ? `/employee/sync/keys/${source}/` : null;
}

/** The pasted key, or null when the body doesn't carry one. It is never logged or echoed. */
function pastedKey(body: unknown): string | null {
  if (typeof body !== "object" || body === null || !("value" in body)) return null;
  const { value } = body;
  return typeof value === "string" && value.trim() !== "" && value.length <= MAX_KEY_LENGTH ? value : null;
}

export async function PUT(
  req: Request,
  { params }: { params: Promise<{ source: string }> }
): Promise<NextResponse> {
  const path = djangoPath((await params).source);
  const value = pastedKey(await req.json().catch(() => null));
  if (!path) return NextResponse.json({ detail: "مصدر غير معروف" }, { status: 404 });
  if (!value) return NextResponse.json({ detail: "الصق المفتاح أولًا" }, { status: 400 });
  try {
    return NextResponse.json(
      await apiServerFetch<unknown>(path, { method: "PUT", body: JSON.stringify({ value }) })
    );
  } catch (err) {
    return failure(err);
  }
}

export async function DELETE(
  _req: Request,
  { params }: { params: Promise<{ source: string }> }
): Promise<NextResponse> {
  const path = djangoPath((await params).source);
  if (!path) return NextResponse.json({ detail: "مصدر غير معروف" }, { status: 404 });
  try {
    return NextResponse.json(await apiServerFetch<unknown>(path, { method: "DELETE" }));
  } catch (err) {
    return failure(err);
  }
}
