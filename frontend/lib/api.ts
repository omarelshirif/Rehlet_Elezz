// Plain client-side fetch wrapper for PUBLIC (AllowAny) Django endpoints.
// These endpoints carry no sensitive token, so it is safe to call Django
// directly from the browser. Employee endpoints go through Next.js Route
// Handlers instead (see lib/api-server.ts) so the JWT never reaches the browser.

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000/api";

export class ApiError extends Error {
  status: number;
  data: unknown;
  constructor(status: number, message: string, data?: unknown) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

async function request<T>(
  path: string,
  init?: RequestInit
): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.body && !(init.body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : {}),
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });

  if (!res.ok) {
    let data: unknown = undefined;
    try {
      data = await res.json();
    } catch {
      // ignore non-JSON error bodies
    }
    throw new ApiError(res.status, `Request failed: ${res.status}`, data);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
}

export function apiGet<T>(path: string): Promise<T> {
  return request<T>(path, { method: "GET" });
}

export function apiPost<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: "POST", body: JSON.stringify(body) });
}

export { API_BASE_URL };

/** DRF reports errors per field, e.g. {customer_phone: ["..."]}: returns the first one. */
export function firstFieldError(data: unknown): string | null {
  if (typeof data !== "object" || data === null) return null;
  const value = Object.values(data)[0];
  return Array.isArray(value) && typeof value[0] === "string" ? value[0] : null;
}
