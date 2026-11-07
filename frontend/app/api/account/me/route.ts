import { NextResponse } from "next/server";
import { apiServerFetch, hasSessionCookies } from "@/lib/api-server";

// A visitor isn't an error: forms ask this on every load to know who is filling them in.
export async function GET() {
  if (!(await hasSessionCookies())) return NextResponse.json(null);
  try {
    return NextResponse.json(await apiServerFetch("/me/"));
  } catch {
    return NextResponse.json(null);
  }
}
