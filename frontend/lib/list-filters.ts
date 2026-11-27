/** The filters a short list's address carries, ignoring anything that isn't a single text value.
 * Kept out of the client component: pages call it on the server. */
export function pickListFilters(
  params: Record<string, string | string[] | undefined>,
  names: readonly string[],
): Record<string, string> {
  const values: Record<string, string> = {};
  for (const name of names) {
    const value = params[name];
    if (typeof value === "string" && value.trim()) values[name] = value.trim();
  }
  return values;
}
