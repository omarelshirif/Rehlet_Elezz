// For Client Components. The token stays in its httpOnly cookie, so these go through
// the Route Handlers under /api/account rather than to Django directly.
import { ApiError } from "@/lib/api";

export interface Account {
  username: string;
  name: string;
  phone: string;
}

/** The signed-in user, or null for a visitor. */
export async function fetchAccount(): Promise<Account | null> {
  try {
    const res = await fetch("/api/account/me", { cache: "no-store" });
    return res.ok ? ((await res.json()) as Account | null) : null;
  } catch {
    return null;
  }
}

export async function postAsAccount(path: string, body: unknown): Promise<void> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new ApiError(res.status, `Request failed: ${res.status}`, await res.json().catch(() => undefined));
  }
}
