import { NextResponse } from "next/server";
import { apiServerFetch, ApiServerError, type EmployeeAlerts } from "@/lib/api-server";

/** The menu's badge numbers, for the menu to read again while the employee moves around. */
export async function GET(): Promise<Response> {
  try {
    return NextResponse.json(await apiServerFetch<EmployeeAlerts>("/employee/alerts/"));
  } catch (err) {
    if (err instanceof ApiServerError) {
      return NextResponse.json(err.data ?? { detail: err.message }, { status: err.status });
    }
    return NextResponse.json({ detail: "خطأ غير متوقع" }, { status: 500 });
  }
}
