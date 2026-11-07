import { NextResponse } from "next/server";
import { apiServerFetch, ApiServerError, proxyEmployeeWrite } from "@/lib/api-server";

export async function GET(
  _req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  try {
    const data = await apiServerFetch(`/employee/properties/${id}/`);
    return NextResponse.json(data);
  } catch (err) {
    if (err instanceof ApiServerError) {
      return NextResponse.json(err.data ?? { detail: err.message }, {
        status: err.status,
      });
    }
    return NextResponse.json({ detail: "خطأ غير متوقع" }, { status: 500 });
  }
}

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
