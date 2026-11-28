import { NextResponse } from "next/server";
import { apiServerFetch, ApiServerError } from "@/lib/api-server";
import { badRequest, isOptionalAmount, isOptionalText, isText, readJsonObject } from "../../_lib/validate";

// What a request can't do without. Which fields it may carry beyond these is the serializer's to say.
const REQUIRED_TEXT = ["request_type", "property_type", "city", "district", "customer_name", "customer_phone"] as const;
const OPTIONAL_TEXT = ["region", "property_category", "area", "customer_note"] as const;
const OPTIONAL_COUNTS = ["min_rooms", "min_bathrooms"] as const;

/** The new request's number, the one thing in Django's answer the form doesn't already have. */
function numberOf(created: unknown): number | null {
  if (typeof created !== "object" || created === null || !("id" in created)) return null;
  return typeof created.id === "number" ? created.id : null;
}

export async function POST(req: Request) {
  const body = await readJsonObject(req);
  if (!body || REQUIRED_TEXT.some((name) => !isText(body[name]))) {
    return badRequest("بيانات الطلب ناقصة: نوع الطلب والعقار والمدينة والحي والاسم ورقم الجوال مطلوبة.");
  }
  if (OPTIONAL_TEXT.some((name) => !isOptionalText(body[name]))) return badRequest();
  if (!isOptionalAmount(body.min_price) || !isOptionalAmount(body.max_price)) {
    return badRequest("الميزانية يجب أن تكون رقمًا.");
  }
  if (OPTIONAL_COUNTS.some((name) => !isOptionalAmount(body[name]))) {
    return badRequest("عدد الغرف ودورات المياه يجب أن يكون رقمًا.");
  }

  try {
    const created = await apiServerFetch<unknown>("/me/requests/", { method: "POST", body: JSON.stringify(body) });
    // The number is what the visitor quotes to the office when asking about the request.
    return NextResponse.json({ id: numberOf(created) }, { status: 201 });
  } catch (err) {
    if (err instanceof ApiServerError) {
      // Django's own words, per field: the form shows each beside its field.
      return NextResponse.json(err.data ?? { detail: "تعذر إرسال الطلب." }, { status: err.status });
    }
    return NextResponse.json({ detail: "حدث خطأ غير متوقع، حاول مرة أخرى." }, { status: 500 });
  }
}
