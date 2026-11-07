import { NextResponse } from "next/server";
import { proxyAccountWrite } from "@/lib/api-server";

export async function DELETE(
  _req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  return proxyAccountWrite(NextResponse, `/me/favorites/${id}/`, "DELETE");
}
