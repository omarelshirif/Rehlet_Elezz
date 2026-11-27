import Link from "next/link";

interface Props {
  customer: { id: number; name: string } | null | undefined;
  className?: string;
}

/** The customer's name, opening their own page with everything on file about them. */
export default function CustomerLink({ customer, className }: Props) {
  if (!customer) return null;
  return (
    <Link
      href={`/employee/customers/${customer.id}`}
      title="فتح صفحة العميل"
      // A name in Latin letters keeps its own order inside the Arabic row.
      dir="auto"
      className={className ?? "text-navy underline decoration-gold decoration-2 underline-offset-4 hover:text-gold-deep"}
    >
      {customer.name}
    </Link>
  );
}
