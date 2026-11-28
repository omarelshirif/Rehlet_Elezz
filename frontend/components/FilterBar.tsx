import Link from "next/link";
import FilterCollapse from "@/components/FilterCollapse";
import PropertyFilters from "@/components/PropertyFilters";
import type { PropertyFilterValues } from "@/lib/property-filters";
import type { PropertyFilterChoices } from "@/lib/types";

const FIELD = "field w-full py-2.5 text-sm";
const LABEL = "block text-xs font-medium text-slate-500 mb-1.5";
// What the sources leave on a listing whose purpose they didn't say: not something to look for.
const UNSAID_PURPOSE = "غير محدد";

interface Props {
  source: string;
  q: string;
  filters: PropertyFilterValues;
  options: PropertyFilterChoices;
  /** The order the list is in when it isn't the site's own; searching and filtering keep it. */
  sort?: string;
}

/** A range (price, area, date) is one filter to the visitor, though the address carries its two ends. */
function filtersOn(source: string, filters: PropertyFilterValues): number {
  const { min_price, max_price, min_area, max_area, date_from, date_to, ...choices } = filters;
  return (
    Object.keys(choices).length +
    (min_price || max_price ? 1 : 0) +
    (min_area || max_area ? 1 : 0) +
    (date_from || date_to ? 1 : 0) +
    (source === "all" ? 0 : 1)
  );
}

/** The public list's search box and source, with the filters every list of listings has. */
export default function FilterBar({ source, q, filters, options, sort }: Props) {
  const filtered = Boolean(q) || source !== "all" || Object.keys(filters).length > 0;
  return (
    <div className="card p-4 md:p-5">
      <FilterCollapse
        count={filtersOn(source, filters)}
        search={
          // On a phone: the box and its button on one line, the source under them once unfolded.
          <form method="get" className="grid grid-cols-[1fr_auto] sm:grid-cols-2 lg:grid-cols-12 gap-3 items-end mb-4">
            {/* Searching keeps whatever filters and order are on. */}
            {Object.entries({ ...filters, sort }).map(
              ([name, value]) => value && <input key={name} type="hidden" name={name} value={value} />,
            )}
            <div className="sm:col-span-2 lg:col-span-7">
              <label htmlFor="filter-q" className={LABEL}>
                بحث
              </label>
              <input
                id="filter-q"
                type="search"
                name="q"
                defaultValue={q}
                placeholder="اسم العقار أو الحي..."
                className={FIELD}
              />
            </div>
            {/* Folds with the filters (see FilterCollapse); a folded menu still sends its value. */}
            <div className="max-sm:order-last max-sm:col-span-2 lg:col-span-3 max-md:group-data-[open=false]:hidden">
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
              className="btn btn-primary lg:col-span-2 text-sm"
            >
              بحث
            </button>
          </form>
        }
      >
        {/* One way to clear, below: it takes the search and the source with the filters. */}
        <PropertyFilters
          options={{ ...options, purposes: options.purposes.filter((purpose) => purpose.value !== UNSAID_PURPOSE) }}
          values={filters}
          keep={{ source: source === "all" ? undefined : source, q, sort }}
          anchor="#listings"
          hideClear
        />
      </FilterCollapse>

      {filtered && (
        <Link href="/" className="inline-block text-sm text-slate-500 underline hover:text-navy">
          مسح البحث والتصنيفات
        </Link>
      )}
    </div>
  );
}
