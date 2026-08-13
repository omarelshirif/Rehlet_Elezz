import { NextResponse } from "next/server";
import { apiServerFetch, ApiServerError } from "@/lib/api-server";
import type { DashboardStats } from "@/lib/types";

export async function GET() {
  try {
    const data = await apiServerFetch<DashboardStats>("/employee/dashboard/");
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
