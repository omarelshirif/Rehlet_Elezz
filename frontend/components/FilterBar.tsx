import Link from "next/link";
import PropertyFilters from "@/components/PropertyFilters";
import type { PropertyFilterValues } from "@/lib/property-filters";
import type { PropertyFilterChoices } from "@/lib/types";

const FIELD = "w-full bg-white border border-line rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-gold";
const LABEL = "block text-xs font-medium text-slate-500 mb-1.5";

interface Props {
  source: string;
  q: string;
  filters: PropertyFilterValues;
  options: PropertyFilterChoices;
}

/** The public list's search box and source, with the filters every list of listings has. */
export default function FilterBar({ source, q, filters, options }: Props) {
  const filtered = Boolean(q) || source !== "all" || Object.keys(filters).length > 0;
  return (
    <div className="bg-white rounded-xl border border-line shadow-sm p-4 md:p-5">
      <form method="get" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-3 items-end mb-4">
        {/* Searching keeps whatever filters are on. */}
        {Object.entries(filters).map(([name, value]) => (
          <input key={name} type="hidden" name={name} value={value} />
        ))}
        <div className="sm:col-span-2 lg:col-span-7">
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
        <div className="lg:col-span-3">
          <label htmlFor="filter-source" className={LABEL}>
            المصدر
          </label>
          <select id="filter-source" name="source" defaultValue={source} className={FIELD}>
            <option value="all">كل العقارات</option>
            <option value="agency">عقاراتنا</option>
            <option value="customers">عقارات العملاء</option>
          </select>
        </div>
        <button
          type="submit"
          className="lg:col-span-2 px-6 py-2.5 rounded-lg text-sm font-bold bg-navy text-white hover:bg-slate-800 transition"
        >
          بحث
        </button>
      </form>

      <PropertyFilters
        options={options}
        values={filters}
        keep={{ source: source === "all" ? undefined : source, q }}
        anchor="#listings"
      />

      {filtered && (
        <Link href="/" className="inline-block text-sm text-slate-500 underline hover:text-navy">
          مسح البحث والتصنيفات
        </Link>
      )}
    </div>
  );
}
