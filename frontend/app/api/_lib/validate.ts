// What the visitors' Route Handlers check before passing a request on to Django. Django's
// serializers remain the judge of the values; this only turns away what could never be valid
// (an address that isn't a number, a body that isn't the expected object) with an answer in
// the site's language, instead of forwarding it.
import { NextResponse } from "next/server";

export type JsonObject = Record<string, unknown>;

/** The 400 a handler answers with when what it was sent isn't what it takes. */
export function badRequest(detail = "بيانات غير صالحة."): NextResponse {
  return NextResponse.json({ detail }, { status: 400 });
}

/** A record's id as it comes in an address: digits only. */
export function isId(value: string): boolean {
  return /^\d{1,15}$/.test(value);
}

/** The request's body when it is a JSON object, otherwise null. */
export async function readJsonObject(req: Request): Promise<JsonObject | null> {
  try {
    const body: unknown = await req.json();
    return isObject(body) ? body : null;
  } catch {
    return null;
  }
}

function isObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Text with something in it. */
export function isText(value: unknown): value is string {
  return typeof value === "string" && value.trim() !== "";
}

/** A record's id as it comes in a body. */
export function isIdNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value) && value > 0;
}

/** An amount that may be left out: absent, or a number from zero up. */
export function isOptionalAmount(value: unknown): boolean {
  return value === undefined || value === null || (typeof value === "number" && Number.isFinite(value) && value >= 0);
}

/** Text that may be left out. */
export function isOptionalText(value: unknown): boolean {
  return value === undefined || value === null || typeof value === "string";
}
