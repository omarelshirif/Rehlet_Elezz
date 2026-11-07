import { NextResponse } from "next/server";
import { proxyEmployeeWrite } from "@/lib/api-server";

export async function POST(
  _req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  return proxyEmployeeWrite(NextResponse, `/employee/properties/${id}/restore/`, "POST");
}
