import { NextResponse } from "next/server";
import { proxyAccountWrite } from "@/lib/api-server";
import { badRequest, isId } from "../../../_lib/validate";

export async function DELETE(
  _req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  // The id becomes part of Django's address: only a number may.
  if (!isId(id)) return badRequest("رقم العقار غير صالح.");
  return proxyAccountWrite(NextResponse, `/me/favorites/${id}/`, "DELETE");
}
