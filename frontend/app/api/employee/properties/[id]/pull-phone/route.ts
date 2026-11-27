import { NextResponse } from "next/server";
import { apiServerFetch, ApiServerError } from "@/lib/api-server";

/** Asks Haraj for the listing's advertiser number; the answer carries the number or why not. */
export async function POST(
  _req: Request,
  { params }: { params: Promise<{ id: string }> }
): Promise<Response> {
  const { id } = await params;
  try {
    const data = await apiServerFetch<{ phone: string }>(`/employee/properties/${id}/pull-phone/`, { method: "POST" });
    return NextResponse.json(data);
  } catch (err) {
    if (err instanceof ApiServerError) {
      return NextResponse.json(err.data ?? { detail: err.message }, { status: err.status });
    }
    return NextResponse.json({ detail: "خطأ غير متوقع" }, { status: 500 });
  }
}
