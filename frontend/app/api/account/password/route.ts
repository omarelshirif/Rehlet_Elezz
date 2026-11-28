import { NextResponse } from "next/server";
import { proxyAccountWrite } from "@/lib/api-server";
import { badRequest, isText, readJsonObject } from "../../_lib/validate";

export async function POST(req: Request) {
  const body = await readJsonObject(req);
  if (!body || !isText(body.current_password) || !isText(body.new_password)) {
    return badRequest("أدخل كلمة المرور الحالية والجديدة.");
  }
  return proxyAccountWrite(
    NextResponse,
    "/me/password/",
    "POST",
    JSON.stringify({ current_password: body.current_password, new_password: body.new_password })
  );
}
