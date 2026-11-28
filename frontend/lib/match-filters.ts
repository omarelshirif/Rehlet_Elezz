/** The smart matches list's filters, as their ?names= in the address. */
export const MATCH_FILTERS = [
  "type",
  "category",
  "city",
  "district",
  "date_from",
  "date_to",
  "sent",
  "phone",
  "active",
  "serious",
  "ours",
  "own",
  "identity",
  "score_min",
  "score_max",
  "count_min",
  "count_max",
] as const;

export type MatchFilterValues = Partial<Record<(typeof MATCH_FILTERS)[number], string>>;

/** The filters the address carries, ignoring anything that isn't a single text value. */
export function pickMatchFilters(params: Record<string, string | string[] | undefined>): MatchFilterValues {
  const values: MatchFilterValues = {};
  for (const name of MATCH_FILTERS) {
    const value = params[name];
    if (typeof value === "string" && value.trim()) values[name] = value.trim();
  }
  return values;
}
