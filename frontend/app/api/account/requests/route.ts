import { NextResponse } from "next/server";
import { proxyAccountWrite } from "@/lib/api-server";

export async function POST(req: Request) {
  return proxyAccountWrite(NextResponse, "/me/requests/", "POST", await req.text());
}
