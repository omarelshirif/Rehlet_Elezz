import { NextResponse } from "next/server";
import { proxyEmployeeWrite } from "@/lib/api-server";

export async function PATCH(
  req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  return proxyEmployeeWrite(NextResponse, `/employee/customers/${id}/`, "PATCH", await req.text());
}
