export type PhoneSource = "dealapp" | "haraj";

/** A request's source that shows a customer's number only on asking, or undefined when it has none.
 * Kept out of the client components: pages call it on the server. */
export function phoneSourceOf(link: string | null | undefined): PhoneSource | undefined {
  if (link?.includes("dealapp.sa")) return "dealapp";
  if (link?.includes("haraj.com.sa")) return "haraj";
  return undefined;
}
