/** The filters of a list of listings, as their ?names= in the address. */
export const PROPERTY_FILTERS = [
  "purpose",
  "property_type",
  "city",
  "district",
  "min_price",
  "max_price",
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
