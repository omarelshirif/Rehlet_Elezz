import { NextResponse } from "next/server";
import { proxyAccountWrite } from "@/lib/api-server";

export async function POST(req: Request) {
  return proxyAccountWrite(NextResponse, "/me/favorites/", "POST", await req.text());
}
