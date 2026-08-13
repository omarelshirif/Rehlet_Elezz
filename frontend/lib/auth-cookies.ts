import "server-only";
import { NextResponse } from "next/server";

export interface DjangoAuthPayload {
  access: string;
  refresh: string;
  username: string;
  is_staff: boolean;
}

const isProd = process.env.NODE_ENV === "production";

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
