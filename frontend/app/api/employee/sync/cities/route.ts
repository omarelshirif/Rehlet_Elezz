import { NextResponse } from "next/server";
import { apiServerFetch, ApiServerError } from "@/lib/api-server";

const DJANGO_PATH = "/employee/sync/cities/";

function failure(err: unknown): NextResponse {
  if (err instanceof ApiServerError) {
    return NextResponse.json(err.data ?? { detail: err.message }, { status: err.status });
  }
  return NextResponse.json({ detail: "خطأ غير متوقع" }, { status: 500 });
}

/** The ids of the chosen cities, or null when the body isn't a list of them. */
function selectedIds(body: unknown): number[] | null {
  if (typeof body !== "object" || body === null || !("selected" in body)) return null;
  const { selected } = body;
  if (!Array.isArray(selected) || selected.length === 0 || selected.length > 50) return null;
  const ids: number[] = [];
  for (const id of selected) {
    if (typeof id !== "number" || !Number.isInteger(id) || id <= 0) return null;
    ids.push(id);
  }
  return ids;
}

export async function GET(): Promise<NextResponse> {
  try {
    return NextResponse.json(await apiServerFetch<unknown>(DJANGO_PATH));
  } catch (err) {
    return failure(err);
  }
}

export async function PUT(req: Request): Promise<NextResponse> {
  const ids = selectedIds(await req.json().catch(() => null));
  if (!ids) {
    return NextResponse.json({ detail: "اختر مدينة واحدة على الأقل" }, { status: 400 });
  }
  try {
    const data = await apiServerFetch<unknown>(DJANGO_PATH, {
      method: "PUT",
      body: JSON.stringify({ selected: ids }),
    });
    return NextResponse.json(data);
  } catch (err) {
    return failure(err);
  }
}
