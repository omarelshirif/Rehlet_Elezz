import type { RangeChoice } from "@/components/FilterPanels";

/** The filters of a list of listings, as their ?names= in the address. */
export const PROPERTY_FILTERS = [
  "purpose",
  "property_type",
  "category",
  "city",
  "district",
  "min_price",
  "max_price",
  "rent_period",
  "min_area",
  "max_area",
  "min_rooms",
  "min_bathrooms",
  "date_from",
  "date_to",
] as const;

export type PropertyFilterValues = Partial<Record<(typeof PROPERTY_FILTERS)[number], string>>;

/** The filters the address carries, ignoring anything that isn't a single text value. */
export function pickPropertyFilters(params: Record<string, string | string[] | undefined>): PropertyFilterValues {
  const values: PropertyFilterValues = {};
  for (const name of PROPERTY_FILTERS) {
    const value = params[name];
    if (typeof value === "string" && value.trim()) values[name] = value.trim();
  }
  return values;
}

/** The values of a filter that takes several, as the address joins them. */
export function listOf(value?: string): string[] {
  return value ? value.split(",").filter(Boolean) : [];
}

export type Deal = "sale" | "rent" | "any";

/** What the chosen purposes have in common: all sales, all rents, or neither (none chosen, or both). */
export function dealOf(purpose?: string): Deal {
  const chosen = listOf(purpose);
  if (chosen.length === 0) return "any";
  // "للإيجار" is also spelled "للايجار"; both end the same way.
  if (chosen.every((value) => value.includes("يجار"))) return "rent";
  if (chosen.every((value) => value.includes("بيع"))) return "sale";
  return "any";
}

export const RENT_PERIOD_LABELS: Readonly<Record<string, string>> = {
  daily: "يومي",
  monthly: "شهري",
  annual: "سنوي",
};

// The ranges follow what the listings ask: a tenth of the sales are under 500 thousand and a
// tenth over 4 million; half the yearly rents are under 55 thousand; a monthly rent is 1 to 5
// thousand. One set for both, as before, put "حتى 50 ألف" beside "أكثر من 3 مليون".
const SALE_PRICES: readonly RangeChoice[] = [
  { label: "حتى 500 ألف", max: 500000 },
  { label: "500 ألف – مليون", min: 500000, max: 1000000 },
  { label: "مليون – 2 مليون", min: 1000000, max: 2000000 },
  { label: "2 – 4 مليون", min: 2000000, max: 4000000 },
  { label: "أكثر من 4 مليون", min: 4000000 },
];

const YEARLY_RENTS: readonly RangeChoice[] = [
  { label: "حتى 30 ألف", max: 30000 },
  { label: "30 – 50 ألف", min: 30000, max: 50000 },
  { label: "50 – 80 ألف", min: 50000, max: 80000 },
  { label: "80 – 150 ألف", min: 80000, max: 150000 },
  { label: "أكثر من 150 ألف", min: 150000 },
];

const MONTHLY_RENTS: readonly RangeChoice[] = [
  { label: "حتى 2,000", max: 2000 },
  { label: "2,000 – 3,000", min: 2000, max: 3000 },
  { label: "3,000 – 5,000", min: 3000, max: 5000 },
  { label: "أكثر من 5,000", min: 5000 },
];

const ANY_PRICES: readonly RangeChoice[] = [
  { label: "حتى 50 ألف", max: 50000 },
  { label: "50 – 100 ألف", min: 50000, max: 100000 },
  { label: "100 – 500 ألف", min: 100000, max: 500000 },
  { label: "500 ألف – مليون", min: 500000, max: 1000000 },
  { label: "مليون – 3 مليون", min: 1000000, max: 3000000 },
  { label: "أكثر من 3 مليون", min: 3000000 },
];

/** The price ranges worth one press for what is being looked at: a sale, a yearly rent or a
 * monthly one. Rents by the day are too few to say what a usual one is, so they get none. */
export function priceChoices(purpose?: string, rentPeriod?: string): readonly RangeChoice[] {
  const deal = dealOf(purpose);
  if (deal === "sale") return SALE_PRICES;
  if (deal === "any") return ANY_PRICES;
  if (rentPeriod === "monthly") return MONTHLY_RENTS;
  return rentPeriod === "daily" ? [] : YEARLY_RENTS;
}

export const AREA_CHOICES: readonly RangeChoice[] = [
  { label: "حتى 150", max: 150 },
  { label: "150 – 300", min: 150, max: 300 },
  { label: "300 – 500", min: 300, max: 500 },
  { label: "500 – 1,000", min: 500, max: 1000 },
  { label: "أكثر من 1,000", min: 1000 },
];

/** "At least this many" for rooms and bathrooms: past five, listings are few. */
export const LEAST_CHOICES = ["1", "2", "3", "4", "5"] as const;
