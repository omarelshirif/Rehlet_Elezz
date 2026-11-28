// What the request form holds, and how it becomes the request that is sent and the line that
// confirms it.
import { groupDigits } from "../_lib/format";

export interface RequestFormState {
  request_type: string;
  property_type: string;
  city: string;
  district: string;
  /** Digits only; shown with their thousands apart. */
  min_price: string;
  max_price: string;
  /** Square metres, digits only. */
  min_area: string;
  max_area: string;
  /** A count, or nothing for "any". */
  min_rooms: string;
  min_bathrooms: string;
  customer_note: string;
  customer_name: string;
  customer_phone: string;
}

/** The fields the form shows Django's refusal beside; a refusal of anything else is said above
 * the send button. The two ends of the area are sent as one text, `area`. */
export const FIELDS_WITH_A_PLACE = [
  "customer_name",
  "customer_phone",
  "district",
  "min_price",
  "max_price",
  "area",
  "min_rooms",
  "min_bathrooms",
  "customer_note",
] as const;

/** A lowest budget above the highest: no listing could suit it. */
export function budgetUpsideDown(form: RequestFormState): boolean {
  return form.min_price !== "" && form.max_price !== "" && Number(form.min_price) > Number(form.max_price);
}

/** "من 500,000 إلى 900,000", or the one end that was given; nothing when neither was. */
function rangeText(min: string, max: string): string | null {
  if (min && max) return `من ${groupDigits(min)} إلى ${groupDigits(max)}`;
  if (min) return `من ${groupDigits(min)}`;
  if (max) return `حتى ${groupDigits(max)}`;
  return null;
}

/** The area as the request keeps it: a text the matcher reads as one figure or as a range,
 * whichever order its two numbers come in. */
function areaText(min: string, max: string): string | undefined {
  return [min, max].filter(Boolean).join(" - ") || undefined;
}

const count = (value: string) => (value ? Number(value) : undefined);

export function requestPayload(
  form: RequestFormState,
  region: string | undefined,
): Record<string, string | number | undefined> {
  return {
    request_type: form.request_type,
    // The form asks for one kind; the request keeps it under both names.
    property_category: form.property_type,
    property_type: form.property_type,
    // The region follows from the city, so the visitor isn't asked for it.
    region: region || undefined,
    city: form.city,
    district: form.district,
    min_price: count(form.min_price),
    max_price: count(form.max_price),
    area: areaText(form.min_area, form.max_area),
    min_rooms: count(form.min_rooms),
    min_bathrooms: count(form.min_bathrooms),
    customer_note: form.customer_note.trim() || undefined,
    customer_name: form.customer_name,
    customer_phone: form.customer_phone,
  };
}

/** What was asked, in one line: "شراء فيلا في الملقا، الرياض · الميزانية من 500,000 إلى 900,000 ريال". */
export function requestSummary(form: RequestFormState): string {
  const budget = rangeText(form.min_price, form.max_price);
  const area = rangeText(form.min_area, form.max_area);
  return [
    `${form.request_type} ${form.property_type} في ${form.district}، ${form.city}`,
    budget && `الميزانية ${budget} ريال`,
    area && `المساحة ${area} م²`,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** The new request's number, from what the service answered; null when it didn't say. */
export function requestNumber(answer: unknown): number | null {
  if (typeof answer !== "object" || answer === null || !("id" in answer)) return null;
  return typeof answer.id === "number" ? answer.id : null;
}
