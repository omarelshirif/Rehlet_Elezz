// What signing in and signing up share: asking Django, and answering with the session cookies.
import { NextResponse } from "next/server";
import { API_BASE_URL } from "@/lib/api-server";
import { setAuthCookies, type DjangoAuthPayload } from "@/lib/auth-cookies";

// How long Django's refresh token lives (SIMPLE_JWT.REFRESH_TOKEN_LIFETIME in settings.py).
const SESSION_SECONDS = 7 * 24 * 60 * 60;

/** Posts to one of Django's auth endpoints as the visitor; null when Django can't be reached. */
export async function postToDjango(req: Request, path: string, body: unknown): Promise<Response | null> {
  const clientIp = req.headers.get("x-forwarded-for");
  try {
    return await fetch(`${API_BASE_URL}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        // Django sees this server as the caller, so pass on who's really asking:
        // its rate limit would otherwise count all visitors as one.
        ...(clientIp ? { "X-Forwarded-For": clientIp } : {}),
      },
      body: JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    return null;
  }
}

/** Django is down or failed: said as that, so nobody takes it for a wrong password. */
export function serviceUnavailable(): NextResponse {
  return NextResponse.json({ detail: "الخدمة غير متاحة حاليًا، حاول مرة أخرى بعد قليل." }, { status: 503 });
}

/** The answer to a sign-in or sign-up that worked: who it is, and the session in cookies. */
export function signedInResponse(payload: DjangoAuthPayload, status = 200): NextResponse {
  const res = NextResponse.json({ username: payload.username, is_staff: payload.is_staff }, { status });
  setAuthCookies(res, payload);
  // The cookies live exactly as long as the session they carry. With no lifetime they ended
  // with the browser window, days before the session did; and they never ended at all in a
  // browser left open, so the site went on showing the name of a session long over.
  for (const cookie of res.cookies.getAll()) res.cookies.set({ ...cookie, maxAge: SESSION_SECONDS });
  return res;
}
