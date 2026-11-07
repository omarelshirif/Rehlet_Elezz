import "server-only";
import { NextResponse } from "next/server";

export interface DjangoAuthPayload {
  access: string;
  refresh: string;
  username: string;
  is_staff: boolean;
}

// COOKIE_SECURE=false is for running on this PC, where the site has no HTTPS.
const isProd = process.env.NODE_ENV === "production" && process.env.COOKIE_SECURE !== "false";

export function setAuthCookies(res: NextResponse, payload: DjangoAuthPayload) {
  const common = {
    httpOnly: true as const,
    sameSite: "lax" as const,
    path: "/",
    secure: isProd,
  };
  res.cookies.set("access", payload.access, common);
  res.cookies.set("refresh", payload.refresh, common);
  res.cookies.set("username", payload.username, common);
  res.cookies.set("is_staff", String(payload.is_staff), common);
}

export function clearAuthCookies(res: NextResponse) {
  for (const name of ["access", "refresh", "username", "is_staff"]) {
    res.cookies.set(name, "", { path: "/", maxAge: 0 });
  }
}
