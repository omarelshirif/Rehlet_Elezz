import Link from "next/link";
import { hrefWith } from "@/lib/list-params";

// The staff listings' filters for tidying the data, as their ?names= in the address; each is
// on with "yes" (Django: EmployeePropertiesAPIView._needing_work and ._tab).
const QUALITY_FILTERS = [
  { name: "no_photos", label: "بلا صور", title: "عقارات ليس لها صورة تُعرض: بلا صور، أو كل صورها مخفية كإعلانات" },
  { name: "no_price", label: "بلا سعر", title: "عقارات سعرها غير مكتوب أو مكتوب بالكلمات" },
  { name: "ended", label: "منتهٍ", title: "عقارات انتهى إعلانها عند المصدر" },
  { name: "repeats", label: "مكرر", title: "نسخ الإعلان الواحد المسحوبة من مصدر آخر، وهي مخفية عن الزوار" },
  { name: "active", label: "السارية فقط", title: "عقارات ما زال إعلانها قائمًا عند المصدر" },
] as const;

type QualityName = (typeof QUALITY_FILTERS)[number]["name"];
export type QualityValues = Partial<Record<QualityName, "yes">>;

// A listing is either still up or ended: turning one of the two on turns the other off.
const OPPOSITE: Partial<Record<QualityName, QualityName>> = { ended: "active", active: "ended" };

/** The quality filters the address carries; anything but "yes" is off. */
export function pickQuality(params: Record<string, string | undefined>): QualityValues {
  const values: QualityValues = {};
  for (const { name } of QUALITY_FILTERS) {
    if (params[name] === "yes") values[name] = "yes";
  }
  if (values.ended) delete values.active;
  return values;
}

interface Props {
  basePath: string;
  values: QualityValues;
  /** The page's tab, search, filters, sort and page size, kept when one of these changes. */
  keep: Record<string, string | undefined>;
}

/** On/off filters above the staff's list of listings, for finding the ones that need work. */
export default function EmployeePropertyQuality({ basePath, values, keep }: Props) {
  return (
    <div className="mb-5 flex flex-wrap items-center gap-2" role="group" aria-label="فلاتر جودة البيانات">
      <span className="text-sm text-slate-500">جودة البيانات:</span>
      {QUALITY_FILTERS.map(({ name, label, title }) => {
        const on = values[name] === "yes";
        const opposite = OPPOSITE[name];
        const next = { ...keep, ...values, [name]: on ? undefined : "yes", ...(opposite ? { [opposite]: undefined } : {}) };
        return (
          <Link
            key={name}
            // Back to page 1: the old page number means different rows now.
            href={`${basePath}${hrefWith({ ...next, page: undefined }).replace(/^\?$/, "")}`}
            scroll={false}
            title={title}
            aria-pressed={on}
            className={`chip ${on ? "is-on" : ""}`}
          >
            {label}
          </Link>
        );
      })}
    </div>
  );
}
