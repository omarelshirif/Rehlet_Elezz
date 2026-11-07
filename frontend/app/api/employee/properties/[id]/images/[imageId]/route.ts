import { NextResponse } from "next/server";
import { proxyEmployeeWrite } from "@/lib/api-server";

export async function DELETE(
  _req: Request,
  { params }: { params: Promise<{ id: string; imageId: string }> }
) {
  const { id, imageId } = await params;
  return proxyEmployeeWrite(NextResponse, `/employee/properties/${id}/images/${imageId}/`, "DELETE");
}
