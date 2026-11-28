import { NextRequest, NextResponse } from "next/server";
import type { DjangoAuthPayload } from "@/lib/auth-cookies";
import { postToDjango, serviceUnavailable, signedInResponse } from "../../_lib/auth";
import { badRequest, isText, readJsonObject } from "../../_lib/validate";

export async function POST(req: NextRequest) {
  const body = await readJsonObject(req);
  if (!body || !isText(body.username) || !isText(body.password)) {
    return badRequest("أدخل اسم المستخدم وكلمة المرور.");
  }

  const djangoRes = await postToDjango(req, "/auth/login/", { username: body.username, password: body.password });
  // A failure of the service is not a refusal of the password, and must not read as one.
  if (!djangoRes || djangoRes.status >= 500) return serviceUnavailable();

  if (!djangoRes.ok) {
    // Django words its refusals (wrong password, too many tries) in Arabic.
    const data: { detail?: unknown } = await djangoRes.json().catch(() => ({}));
    return NextResponse.json(
      { detail: typeof data.detail === "string" ? data.detail : "اسم المستخدم أو كلمة المرور غير صحيحة" },
      { status: djangoRes.status }
    );
  }

  return signedInResponse((await djangoRes.json()) as DjangoAuthPayload);
}
