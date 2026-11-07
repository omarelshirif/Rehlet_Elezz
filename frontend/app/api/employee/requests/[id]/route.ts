import { NextResponse } from "next/server";
import { proxyEmployeeWrite } from "@/lib/api-server";

type Context = { params: Promise<{ id: string }> };

export async function PATCH(req: Request, { params }: Context) {
  const { id } = await params;
  return proxyEmployeeWrite(NextResponse, `/employee/requests/${id}/`, "PATCH", await req.text());
}

export async function DELETE(_req: Request, { params }: Context) {
  const { id } = await params;
  return proxyEmployeeWrite(NextResponse, `/employee/requests/${id}/`, "DELETE");
}
