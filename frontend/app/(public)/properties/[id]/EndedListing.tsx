import Link from "next/link";
import type { EndedListing as Ended } from "@/lib/types";

// What the sources leave on a listing whose purpose they didn't say: nothing to look for.
const UNSAID_PURPOSE = "غير محدد";

/** The public list narrowed to what the ended advert was: its district, kind and purpose, as
 * far as they are known. Null when none is, since that would be the whole list. */
function similarHref({ district, property_type: type, purpose }: Ended): string | null {
  const query = new URLSearchParams();
  if (district) query.set("district", district);
  if (type) query.set("property_type", type);
  if (purpose && purpose !== UNSAID_PURPOSE) query.set("purpose", purpose);
  return query.size > 0 ? `/?${query.toString()}#listings` : null;
}

/** "فيلا للبيع في الملقا، الرياض", from whatever of it is known. */
function describe({ city, district, property_type: type, purpose }: Ended): string | null {
  const place = [district, city].filter(Boolean).join("، ");
  const deal = purpose === UNSAID_PURPOSE ? "" : purpose;
  if (!type && !deal && !place) return null;
  const what = [type || "عقار", deal].filter(Boolean).join(" ");
  return place ? `${what} في ${place}` : what;
}

/** An advert that ended. Most visitors get here from an old link or a saved one, and what they
 * wanted was a home like this one: so the page says what happened and where its like are. */
export default function EndedListing({ ended }: { ended: Ended }) {
  const similar = similarHref(ended);
  const was = describe(ended);

  return (
    <div className="container mx-auto px-4 py-20 text-center">
      <h1 className="page-title mb-2">انتهى هذا الإعلان</h1>
      {was && (
        <p className="font-medium text-slate-700 mb-2">
          كان الإعلان عن: {was}
        </p>
      )}
      <p className="text-slate-500 font-normal mb-6 max-w-lg mx-auto">
        لم يعد هذا العقار معروضًا. يمكنك تصفّح العقارات المشابهة المتاحة الآن، أو إخبارنا بما تبحث عنه
        لنرشّح لك ما يناسبك.
      </p>
      <div className="flex flex-wrap items-center justify-center gap-3">
        <Link href={similar ?? "/"} className="btn btn-primary">
          {similar ? "عقارات مشابهة" : "تصفّح العقارات المتاحة"}
        </Link>
        <Link href="/request" className="btn btn-accent">
          قدّم طلبك العقاري
        </Link>
        {similar && (
          <Link href="/" className="btn btn-outline">
            كل العقارات
          </Link>
        )}
      </div>
    </div>
  );
}
