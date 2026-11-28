import { NextResponse } from "next/server";
import { proxyEmployeeWrite } from "@/lib/api-server";

export async function PATCH(
  req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  return proxyEmployeeWrite(NextResponse, `/employee/properties/${id}/`, "PATCH", await req.text());
}

export async function DELETE(
  _req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  return proxyEmployeeWrite(NextResponse, `/employee/properties/${id}/`, "DELETE");
}
