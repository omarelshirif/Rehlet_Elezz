/** These query values as "?a=1&b=2", to follow a page's path; empty ones are left out, and with
 * none left it is nothing at all, so the first page's address doesn't end in a bare "?". */
export function queryOf(params: Record<string, string | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value) query.set(key, value);
  }
  const text = query.toString();
  return text ? `?${text}` : "";
}

/** The same as a link's whole address. With no values it is "?", not "": a link to "" keeps
 * the query the page already has, and a sortable heading going back to the default order
 * (SortHeader) needs it dropped. */
export function hrefWith(params: Record<string, string | undefined>): string {
  return queryOf(params) || "?";
}

/**
 * The page a form was opened from, as its ?back= says, so saving returns there with its
 * filters and page number. Only a page inside the staff panel is taken; anything else gets
 * the fallback.
 */
export function backPath(value: string | string[] | undefined, fallback: string): string {
  return typeof value === "string" && /^\/employee(\/|\?|$)/.test(value) ? value : fallback;
}

/** A request's edit page, told where to return to after saving. */
export function editRequestHref(requestId: number, back: string): string {
  return `/employee/requests/${requestId}/edit?back=${encodeURIComponent(back)}`;
}

/** The ?sort= value if the list offers it ("price" or "-price"), otherwise the list's default. */
export function pickSort(value: string | undefined, names: readonly string[], fallback: string): string {
  return value && names.includes(value.replace(/^-/, "")) ? value : fallback;
}

/** The ?page_size= value if it's one the list offers, otherwise its first (the default) size. */
export function pickPageSize(value: string | undefined, sizes: readonly number[]): number {
  const size = Number(value);
  return sizes.includes(size) ? size : (sizes[0] ?? 12);
}
