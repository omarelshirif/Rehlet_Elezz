import { NextRequest, NextResponse } from "next/server";
import type { DjangoAuthPayload } from "@/lib/auth-cookies";
import { postToDjango, serviceUnavailable, signedInResponse } from "../../_lib/auth";
import { badRequest, isText, readJsonObject } from "../../_lib/validate";

export async function POST(req: NextRequest) {
  const body = await readJsonObject(req);
  if (!body || !isText(body.username) || !isText(body.email) || !isText(body.password)) {
    return badRequest("أدخل اسم المستخدم والبريد الإلكتروني وكلمة المرور.");
  }

  const djangoRes = await postToDjango(req, "/auth/register/", {
    username: body.username,
    email: body.email,
    password: body.password,
  });
  if (!djangoRes || djangoRes.status >= 500) return serviceUnavailable();

  if (!djangoRes.ok) {
    // Which field was refused and why: the form shows it beside what was typed.
    const data: unknown = await djangoRes.json().catch(() => ({}));
    return NextResponse.json(data, { status: djangoRes.status });
  }

  return signedInResponse((await djangoRes.json()) as DjangoAuthPayload, 201);
}
