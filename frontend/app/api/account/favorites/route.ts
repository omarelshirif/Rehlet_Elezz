import { NextResponse } from "next/server";
import { proxyAccountWrite } from "@/lib/api-server";
import { badRequest, isIdNumber, readJsonObject } from "../../_lib/validate";

export async function POST(req: Request) {
  const body = await readJsonObject(req);
  if (!body || !isIdNumber(body.property)) return badRequest("رقم العقار غير صالح.");
  return proxyAccountWrite(NextResponse, "/me/favorites/", "POST", JSON.stringify({ property: body.property }));
}
