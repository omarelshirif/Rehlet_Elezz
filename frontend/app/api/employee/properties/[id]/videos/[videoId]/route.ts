import { NextResponse } from "next/server";
import { proxyEmployeeWrite } from "@/lib/api-server";

export async function DELETE(
  _req: Request,
  { params }: { params: Promise<{ id: string; videoId: string }> }
) {
  const { id, videoId } = await params;
  return proxyEmployeeWrite(NextResponse, `/employee/properties/${id}/videos/${videoId}/`, "DELETE");
}
