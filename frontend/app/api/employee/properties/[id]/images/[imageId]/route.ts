import { NextResponse } from "next/server";
import { proxyEmployeeWrite } from "@/lib/api-server";

export async function DELETE(
  _req: Request,
  { params }: { params: Promise<{ id: string; imageId: string }> }
) {
  const { id, imageId } = await params;
  return proxyEmployeeWrite(NextResponse, `/employee/properties/${id}/images/${imageId}/`, "DELETE");
}

/** Shows and sends the photo as it came, undoing the check for advertiser details. */
export async function PATCH(
  _req: Request,
  { params }: { params: Promise<{ id: string; imageId: string }> }
) {
  const { id, imageId } = await params;
  return proxyEmployeeWrite(
    NextResponse,
    `/employee/properties/${id}/images/${imageId}/`,
    "PATCH",
    JSON.stringify({ use_original: true })
  );
}
