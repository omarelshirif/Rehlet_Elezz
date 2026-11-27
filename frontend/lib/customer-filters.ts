/** The customers list's filters, as their ?names= in the address. */
export const CUSTOMER_FILTERS = [
  "identity",
  "source",
  "customer_type",
  "phone",
  "count_min",
  "count_max",
  "date_from",
  "date_to",
] as const;

export type CustomerFilterValues = Partial<Record<(typeof CUSTOMER_FILTERS)[number], string>>;

export const CUSTOMER_TYPE_LABELS: Record<string, string> = {
  owner: "مالك",
  buyer: "مشتري محتمل",
  tenant: "مستأجر محتمل",
  agent: "مكتب / مسوق",
};
