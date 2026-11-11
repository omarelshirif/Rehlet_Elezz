/** A list page's address with these query values; empty ones are left out. */
export function hrefWith(params: Record<string, string | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value) query.set(key, value);
  }
  const text = query.toString();
  return text ? `?${text}` : "?";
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
