import Link from "next/link";
import type { PropertyFilterOptions } from "@/lib/types";

const FIELD = "w-full bg-white border border-line rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-gold";
const LABEL = "block text-xs font-medium text-slate-500 mb-1.5";

export default function FilterBar({
  source,
  q,
  purpose,
  minPrice,
  maxPrice,
  district,
  propertyType,
  options,
}: {
  source: string;
  q: string;
  purpose: string;
  minPrice: string;
  maxPrice: string;
  district: string;
  propertyType: string;
  options: PropertyFilterOptions;
}) {
  return (
    <form method="get" className="bg-white rounded-xl border border-line shadow-sm p-4 md:p-5">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-3 items-end">
        <div className="sm:col-span-2 lg:col-span-4">
          <label htmlFor="filter-q" className={LABEL}>
            بحث
          </label>
          <input
            id="filter-q"
            type="text"
            name="q"
            defaultValue={q}
            placeholder="اسم العقار أو الحي..."
            className={FIELD}
          />
        </div>

        <div className="lg:col-span-2">
          <label htmlFor="filter-purpose" className={LABEL}>
            الغرض
          </label>
          <select id="filter-purpose" name="purpose" defaultValue={purpose} className={FIELD}>
            <option value="">بيع وإيجار</option>
            <option value="للبيع">للبيع</option>
            <option value="للإيجار">للإيجار</option>
          </select>
        </div>

        <div className="lg:col-span-2">
          <label htmlFor="filter-type" className={LABEL}>
            نوع العقار
          </label>
          <select id="filter-type" name="property_type" defaultValue={propertyType} className={FIELD}>
            <option value="">كل الأنواع</option>
            {options.property_types.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </div>

        <div className="lg:col-span-2">
          <label htmlFor="filter-district" className={LABEL}>
            الحي
          </label>
          <select id="filter-district" name="district" defaultValue={district} className={FIELD}>
            <option value="">كل الأحياء</option>
            {options.districts.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </div>

        <button
          type="submit"
          className="lg:col-span-2 px-6 py-2.5 rounded-lg text-sm font-bold bg-navy text-white hover:bg-slate-800 transition"
        >
          بحث
        </button>
      </div>

      <details className="mt-3" open={Boolean(minPrice || maxPrice || source !== "all")}>
        <summary className="cursor-pointer text-sm font-medium text-slate-500 hover:text-navy w-fit">
          خيارات أكثر
        </summary>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-3 items-end">
          <div>
            <label htmlFor="filter-source" className={LABEL}>
              المصدر
            </label>
            <select id="filter-source" name="source" defaultValue={source} className={FIELD}>
              <option value="all">كل العقارات</option>
              <option value="agency">عقاراتنا</option>
              <option value="customers">عقارات العملاء</option>
            </select>
          </div>
          <div>
            <label htmlFor="filter-min" className={LABEL}>
              أقل سعر
            </label>
            <input id="filter-min" type="number" name="min_price" defaultValue={minPrice} min={0} className={FIELD} />
          </div>
          <div>
            <label htmlFor="filter-max" className={LABEL}>
              أعلى سعر
            </label>
            <input id="filter-max" type="number" name="max_price" defaultValue={maxPrice} min={0} className={FIELD} />
          </div>
        </div>
        <Link href="/" className="inline-block mt-3 text-sm text-slate-500 underline hover:text-navy">
          مسح الفلاتر
        </Link>
      </details>
    </form>
  );
}
