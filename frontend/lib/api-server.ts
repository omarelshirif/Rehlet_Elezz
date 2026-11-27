// Server-only fetch helper for EMPLOYEE (authenticated) Django endpoints.
//
// Reads the httpOnly `access` cookie set by our Next.js auth Route Handlers,
// attaches it as a Bearer token, and on a 401 response transparently calls
// Django's /auth/refresh/ endpoint using the httpOnly `refresh` cookie,
// rotates the `access` cookie, and retries the request once.
//
// Used by:
//  - Route Handlers under app/api/employee/** (cookie mutation always allowed)
//  - Server Components under app/employee/** (cookie mutation is best-effort:
//    Next.js forbids setting cookies during a Server Component render, so the
//    rotation there is wrapped in try/catch and simply won't persist until a
//    Route Handler request comes along — the request itself still succeeds
//    with the freshly-refreshed token).
import "server-only";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";

export const API_BASE_URL =
  process.env.API_BASE_URL || "http://127.0.0.1:8000/api";

export class ApiServerError extends Error {
  status: number;
  data: unknown;
  constructor(status: number, message: string, data?: unknown) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

const ACCESS_COOKIE = "access";
const REFRESH_COOKIE = "refresh";

async function refreshAccessToken(): Promise<string | null> {
  const cookieStore = await cookies();
  const refresh = cookieStore.get(REFRESH_COOKIE)?.value;
  if (!refresh) return null;

  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/auth/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh }),
      cache: "no-store",
    });
  } catch {
    return null;
  }
  if (!res.ok) return null;

  const data = (await res.json()) as { access?: string };
  if (!data.access) return null;

  try {
    cookieStore.set(ACCESS_COOKIE, data.access, {
      httpOnly: true,
      sameSite: "lax",
      path: "/",
      secure: process.env.NODE_ENV === "production" && process.env.COOKIE_SECURE !== "false",
    });
  } catch {
    // Called from a Server Component render — cookie mutation isn't
    // allowed there. The refreshed token is still used for this request.
  }

  return data.access;
}

interface FetchOptions extends RequestInit {
  /** Set true when init.body is FormData so we don't force JSON headers. */
  isFormData?: boolean;
}

async function doFetch(
  path: string,
  init: FetchOptions,
  token?: string
): Promise<Response> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(init.body && !init.isFormData
      ? { "Content-Type": "application/json" }
      : {}),
    ...((init.headers as Record<string, string>) || {}),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  return fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
}

/** Authenticated JSON fetch against Django, with automatic 401 refresh+retry. */
export async function apiServerFetch<T>(
  path: string,
  init: FetchOptions = {}
): Promise<T> {
  const cookieStore = await cookies();
  const access = cookieStore.get(ACCESS_COOKIE)?.value;

  let res = await doFetch(path, init, access);

  if (res.status === 401) {
    const newAccess = await refreshAccessToken();
    if (newAccess) {
      res = await doFetch(path, init, newAccess);
    }
  }

  if (!res.ok) {
    let data: unknown;
    try {
      data = await res.json();
    } catch {
      // non-JSON error body
    }
    throw new ApiServerError(res.status, `Request failed: ${res.status}`, data);
  }

  if (res.status === 204) return undefined as T;
  const contentType = res.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) return undefined as T;
  return (await res.json()) as T;
}

/**
 * Like apiServerFetch, but redirects on 401 (to /login) and 403 (to /) instead of
 * throwing. Intended for Server Components that render employee pages.
 */
export async function employeeFetch<T>(
  path: string,
  init: FetchOptions = {}
): Promise<T> {
  try {
    return await apiServerFetch<T>(path, init);
  } catch (err) {
    if (err instanceof ApiServerError && err.status === 401) redirect("/login");
    // Signed in, but not an employee: the login page would only send them in circles.
    if (err instanceof ApiServerError && err.status === 403) redirect("/");
    throw err;
  }
}

/** Raw (non-JSON) authenticated fetch, for piping the streaming sync endpoint. */
/**
 * employeeFetch for a paged list. Lists shrink as listings end, so a saved page
 * number can stop existing: that goes to the first page instead of an error page.
 */
export async function employeeListFetch<T>(
  path: string,
  page: number,
  listUrl: string,
  searchParams: Record<string, string | undefined>
): Promise<T> {
  try {
    return await employeeFetch<T>(path);
  } catch (err) {
    if (err instanceof ApiServerError && err.status === 404 && page > 1) {
      const params = new URLSearchParams();
      for (const [key, value] of Object.entries(searchParams)) {
        if (value && key !== "page") params.set(key, value);
      }
      redirect(params.size ? `${listUrl}?${params.toString()}` : listUrl);
    }
    throw err;
  }
}

export async function apiServerFetchRaw(
  path: string,
  init: RequestInit = {}
): Promise<Response> {
  const cookieStore = await cookies();
  const access = cookieStore.get(ACCESS_COOKIE)?.value;

  const run = (token?: string) =>
    fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: {
        ...((init.headers as Record<string, string>) || {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      cache: "no-store",
    });

  let res = await run(access);
  if (res.status === 401) {
    const newAccess = await refreshAccessToken();
    if (newAccess) res = await run(newAccess);
  }
  return res;
}

/**
 * Forwards an employee edit or delete to Django, passing its status and errors back.
 * NextResponse is passed in because this module is shared with Server Components.
 */
export async function proxyEmployeeWrite(
  Response: typeof import("next/server").NextResponse,
  path: string,
  method: "PATCH" | "DELETE" | "POST",
  body?: string
): Promise<Response> {
  try {
    const data = await apiServerFetch(path, { method, body });
    if (method !== "PATCH") return new Response(null, { status: 204 });
    return Response.json(data);
  } catch (err) {
    if (err instanceof ApiServerError) {
      return Response.json(err.data ?? { detail: err.message }, { status: err.status });
    }
    return Response.json({ detail: "خطأ غير متوقع" }, { status: 500 });
  }
}

// Account pages need the same handling as employee pages; Django scopes the data to the user.
export const accountFetch = employeeFetch;
export const accountListFetch = employeeListFetch;
export const proxyAccountWrite = proxyEmployeeWrite;

/** Which listings the user saved, or null for a visitor. */
export async function getFavoriteIds(): Promise<number[] | null> {
  if (!(await hasSessionCookies())) return null;
  try {
    const data = await apiServerFetch<{ ids: number[] }>("/me/favorites/ids/");
    return data.ids;
  } catch {
    return null;
  }
}

/** Cheap server-side check for whether any session cookies are present. */
export async function hasSessionCookies(): Promise<boolean> {
  const cookieStore = await cookies();
  return Boolean(
    cookieStore.get(ACCESS_COOKIE)?.value || cookieStore.get(REFRESH_COOKIE)?.value
  );
}

/** Only for choosing what to show: Django still decides who gets staff data. */
export async function isStoredStaff(): Promise<boolean> {
  const cookieStore = await cookies();
  return cookieStore.get("is_staff")?.value === "true";
}

export async function getStoredUsername(): Promise<string | null> {
  const cookieStore = await cookies();
  return cookieStore.get("username")?.value || null;
}

/**
 * Sends someone who is already signed in away from the sign-in and sign-up pages: staff to
 * their panel, anyone else to their account. The session is asked of Django rather than read
 * off the cookies, because cookies outlive a session (after a password change, say) and a
 * redirect on those alone would bounce between the account page and the sign-in page.
 */
export async function sendSignedInHome(): Promise<void> {
  if (!(await hasSessionCookies())) return;
  try {
    await apiServerFetch("/me/");
  } catch {
    return;
  }
  redirect((await isStoredStaff()) ? "/employee" : "/account");
}
