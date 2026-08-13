import { NextRequest, NextResponse } from "next/server";
import { apiServerFetch, ApiServerError } from "@/lib/api-server";

export async function GET(req: NextRequest) {
  const qs = req.nextUrl.search;
  try {
    const data = await apiServerFetch(`/employee/properties/${qs}`);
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

// Multipart create (file uploads) — forward the FormData straight through.
export async function POST(req: NextRequest) {
  const formData = await req.formData();
  try {
    const data = await apiServerFetch("/employee/properties/", {
      method: "POST",
      body: formData,
      isFormData: true,
    });
    return NextResponse.json(data, { status: 201 });
  } catch (err) {
    if (err instanceof ApiServerError) {
      return NextResponse.json(err.data ?? { detail: err.message }, {
        status: err.status,
      });
    }
    return NextResponse.json({ detail: "خطأ غير متوقع" }, { status: 500 });
  }
}
