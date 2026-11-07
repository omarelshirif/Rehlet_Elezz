import { NextResponse } from "next/server";
import { apiServerFetch, ApiServerError } from "@/lib/api-server";

export async function PATCH(
  req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  try {
    const data = await apiServerFetch(`/employee/inquiries/${id}/`, {
      method: "PATCH",
      body: await req.text(),
    });
    return NextResponse.json(data);
  } catch (err) {
    if (err instanceof ApiServerError) {
      return NextResponse.json(err.data ?? { detail: err.message }, {
        status: err.status,
      });
    }
    return NextResponse.json({ detail: "خطأ غير متوقع" }, { status: 500 });
  }
}
