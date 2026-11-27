import type { CustomerIdentity } from "@/lib/types";

/** What the customer signed up on DealApp as, in the order the filter lists them. */
export const CUSTOMER_IDENTITIES: readonly { value: CustomerIdentity; label: string }[] = [
  { value: "owner", label: "مالك عقار" },
  { value: "seeker", label: "باحث عن عقار" },
  { value: "broker", label: "وسيط عقاري" },
];

export const identityLabel = (value?: string) => CUSTOMER_IDENTITIES.find((choice) => choice.value === value)?.label;

const STYLES: Record<CustomerIdentity, string> = {
  owner: "bg-emerald-50 text-emerald-700",
  seeker: "bg-sky-50 text-sky-700",
  broker: "bg-violet-50 text-violet-700",
};

// Nothing until the source has said; the daily check fills it for older requests.
export default function CustomerIdentityBadge({ identity }: { identity?: CustomerIdentity | "" }) {
  if (!identity || !identityLabel(identity)) return null;
  return (
    <span className={`inline-block text-xs font-bold rounded-full px-2 py-0.5 whitespace-nowrap ${STYLES[identity]}`}>
      {identityLabel(identity)}
    </span>
  );
}
