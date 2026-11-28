import Link from "next/link";
import type { ReactNode } from "react";
import { formatDate } from "@/components/SourceDate";

// The small pieces a customer's page is built from.

/** One table of the file under its heading, saying so when it shows only its first rows. */
export function Section({
  title,
  count,
  shown,
  allHref,
  children,
}: {
  title: string;
  /** How many rows the section has, and how many of them are on the page now. */
  count: number;
  shown: number;
  /** The same page with every row of every section. */
  allHref: string;
  children: ReactNode;
}) {
  return (
    <section className="mb-8">
      <h2 className="text-xl font-bold text-navy mb-3">
        {title} <span className="text-slate-500 font-medium">({count.toLocaleString("en-US")})</span>
      </h2>
      <div className="card overflow-x-auto">{children}</div>
      {shown < count && (
        <p className="mt-2 text-sm text-slate-500">
          معروض أول {shown} من {count.toLocaleString("en-US")}.{" "}
          <Link href={allHref} scroll={false} className="font-medium text-navy underline">
            عرض الكل
          </Link>
        </p>
      )}
    </section>
  );
}

export function Empty({ text }: { text: string }) {
  return <p className="p-6 text-center text-slate-500 font-medium">{text}</p>;
}

export function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-medium text-slate-500 mb-1">{label}</dt>
      <dd className="font-medium text-slate-800">{children}</dd>
    </div>
  );
}

/** How the customer's number came to be on file. A source can be asked and give nothing (no
 * number came, or it is another customer's): the ask is on record then, with no number. */
export function phoneOriginText(
  customer: { phone: string | null; phone_pulled_at: string | null },
  sourceName: string
): string {
  if (customer.phone_pulled_at) {
    const day = formatDate(customer.phone_pulled_at);
    return customer.phone ? `سُحب من ${sourceName} ${day}` : `سُئل عنه في ${sourceName} ${day} ولم يُعطَ رقم`;
  }
  return customer.phone ? "أُدخل يدويًا أو من العميل نفسه" : "لم يُسحب بعد";
}
