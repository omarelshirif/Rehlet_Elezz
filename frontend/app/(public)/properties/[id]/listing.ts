import { cache } from "react";
import { apiGet, ApiError } from "@/lib/api";
import type { EndedListing, PublicPropertyDetail } from "@/lib/types";

/** What an address of a listing leads to: the listing, the little that is told of one whose
 * advert ended, or nothing (never existed, or taken down by the staff). */
export type Listing =
  | { state: "live"; property: PublicPropertyDetail }
  | { state: "ended"; ended: EndedListing }
  | { state: "gone" };

const text = (value: unknown): string => (typeof value === "string" ? value.trim() : "");

/** The 410's body as far as it goes: a field the answer leaves out is simply not known. */
function endedFrom(data: unknown): EndedListing {
  const told: Record<string, unknown> = typeof data === "object" && data !== null ? { ...data } : {};
  return {
    ended: true,
    city: text(told.city),
    district: text(told.district),
    property_type: text(told.property_type),
    purpose: text(told.purpose),
  };
}

// Asked for by the tab's title and by the page in the same visit: one request serves both.
export const getListing = cache(async (id: string): Promise<Listing> => {
  // Anything but a number is not a listing, and must not reach the API as part of its address.
  if (!/^\d+$/.test(id)) return { state: "gone" };
  try {
    return { state: "live", property: await apiGet<PublicPropertyDetail>(`/properties/${id}/`) };
  } catch (err) {
    if (err instanceof ApiError && err.status === 410) return { state: "ended", ended: endedFrom(err.data) };
    if (err instanceof ApiError && err.status === 404) return { state: "gone" };
    throw err;
  }
});
