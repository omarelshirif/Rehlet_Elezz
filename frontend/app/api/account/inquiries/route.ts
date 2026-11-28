import { NextResponse } from "next/server";
import { proxyAccountWrite } from "@/lib/api-server";
import { badRequest, isIdNumber, isText, readJsonObject } from "../../_lib/validate";

export async function POST(req: Request) {
  const body = await readJsonObject(req);
  if (!body || !isIdNumber(body.property)) return badRequest("رقم العقار غير صالح.");
  if (!isText(body.customer_name) || !isText(body.customer_phone) || !isText(body.message)) {
    return badRequest("أدخل الاسم ورقم الجوال ونص الاستفسار.");
  }
  return proxyAccountWrite(NextResponse, "/me/inquiries/", "POST", JSON.stringify(body));
}
