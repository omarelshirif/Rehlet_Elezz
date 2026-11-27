import { NextResponse } from "next/server";
import { apiServerFetch, ApiServerError } from "@/lib/api-server";

/** Sends one match's listing to its customer from the platform's own WhatsApp window. */
export async function POST(
  req: Request,
  { params }: { params: Promise<{ id: string }> }
): Promise<Response> {
  const { id } = await params;
  try {
    const data = await apiServerFetch<{ sent: boolean; files: number }>(`/employee/matches/${id}/send-whatsapp/`, {
      method: "POST",
      body: await req.text(),
    });
    return NextResponse.json(data);
  } catch (err) {
    if (err instanceof ApiServerError) {
      return NextResponse.json(err.data ?? { detail: err.message }, { status: err.status });
    }
    return NextResponse.json({ detail: "خطأ غير متوقع" }, { status: 500 });
  }
}
