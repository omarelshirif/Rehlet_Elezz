import { NextResponse } from "next/server";
import { apiServerFetch, ApiServerError, hasSessionCookies } from "@/lib/api-server";
import { clearAuthCookies } from "@/lib/auth-cookies";

// A visitor isn't an error: forms ask this on every load to know who is filling them in.
export async function GET() {
  if (!(await hasSessionCookies())) return NextResponse.json(null);
  try {
    return NextResponse.json(await apiServerFetch("/me/"));
  } catch (err) {
    const res = NextResponse.json(null);
    // Django no longer knows this session, and renewing it failed (it ran out, or the password
    // changed). The cookies would only keep the site showing a name that can do nothing.
    if (err instanceof ApiServerError && err.status === 401) clearAuthCookies(res);
    return res;
  }
}
