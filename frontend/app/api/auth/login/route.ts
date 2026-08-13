import { NextRequest, NextResponse } from "next/server";
import { setAuthCookies, DjangoAuthPayload } from "@/lib/auth-cookies";

const API_BASE_URL = process.env.API_BASE_URL || "http://127.0.0.1:8000/api";

export async function POST(req: NextRequest) {
  let body: { username?: string; password?: string };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ detail: "بيانات غير صالحة" }, { status: 400 });
  }

  const djangoRes = await fetch(`${API_BASE_URL}/auth/login/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });

  if (!djangoRes.ok) {
    const data = await djangoRes.json().catch(() => ({}));
    return NextResponse.json(
      { detail: data.detail || "اسم المستخدم أو كلمة المرور غير صحيحة" },
      { status: djangoRes.status }
    );
  }

  const data = (await djangoRes.json()) as DjangoAuthPayload;
  const res = NextResponse.json({
    username: data.username,
    is_staff: data.is_staff,
  });
  setAuthCookies(res, data);
  return res;
}
