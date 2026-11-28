import Link from "next/link";
import { employeeListFetch } from "@/lib/api-server";
import type { EmployeePropertyRow, Paginated, PropertyFilterChoices } from "@/lib/types";
import EmployeePropertyCard from "@/components/EmployeePropertyCard";
import EmployeePropertyQuality, { pickQuality } from "@/components/EmployeePropertyQuality";
import PropertyFilters from "@/components/PropertyFilters";
import { pickPropertyFilters } from "@/lib/property-filters";
import ListSearch from "@/components/ListSearch";
import Pagination from "@/components/Pagination";
import RestoreButton from "@/components/RestoreButton";
import SortSelect from "@/components/SortSelect";
import { pickPageSize } from "@/lib/list-params";

const SORT_OPTIONS = [
  { value: "-added", label: "الأحدث إضافة" },
  { value: "added", label: "الأقدم إضافة" },
  { value: "-date", label: "تاريخ العرض: الأحدث" },
  { value: "date", label: "تاريخ العرض: الأقدم" },
  { value: "price", label: "السعر: الأقل أولًا" },
  { value: "-price", label: "السعر: الأعلى أولًا" },
  { value: "-area", label: "المساحة: الأكبر أولًا" },
  { value: "area", label: "المساحة: الأصغر أولًا" },
] as const;
const DEFAULT_SORT = "-added";
const PAGE_SIZES = [12, 24, 48, 96] as const;

interface Props {
  /** Public ads (ours and customers'), owners' listings or brokers' listings: each has its own page. */
  kind: "ad" | "owner" | "broker";
  title: string;
  basePath: string;
  searchParams: Promise<Record<string, string | undefined>>;
}

export default async function EmployeePropertiesList({ kind, title, basePath, searchParams }: Props) {
  const sp = await searchParams;
  const filters = pickPropertyFilters(sp);
  const isAds = kind === "ad";
  // Ours and customers' are tabs of the ads page; owners' and brokers' listings are all customers'.
  const type = !isAds ? undefined : sp.type === "agency" ? "agency" : "customer";
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;

  const q = sp.q || "";
  const assigned = sp.assigned === "me" || sp.assigned === "none" ? sp.assigned : "";

  const hidden = sp.hidden === "1";
  // The filters for tidying the data are about listed rows, not about the deleted ones.
  const quality = hidden ? {} : pickQuality(sp);
  const sort: string = SORT_OPTIONS.find((option) => option.value === sp.sort)?.value ?? DEFAULT_SORT;
  const pageSize = pickPageSize(sp.page_size, PAGE_SIZES);
  // What every link on the page keeps: the tab, search, filters, sort and page size.
  const keep = {
    ...filters,
    ...quality,
    type,
    q,
    assigned,
    hidden: hidden ? "1" : undefined,
    sort: sort === DEFAULT_SORT ? undefined : sort,
    page_size: pageSize === PAGE_SIZES[0] ? undefined : String(pageSize),
  };

  const query = new URLSearchParams({ ...filters, ...quality, page: String(page), sort, page_size: String(pageSize) });
  if (type) query.set("type", type);
  if (!isAds) query.set("kind", kind);
  if (hidden) query.set("hidden", "1");
  if (q) query.set("q", q);
  if (assigned) query.set("assigned", assigned);
  const data = await employeeListFetch<Paginated<EmployeePropertyRow> & { filter_options?: PropertyFilterChoices }>(
    `/employee/properties/?${query.toString()}`,
    page,
    basePath,
    sp
  );

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="flex items-center justify-between flex-wrap gap-4 mb-6">
        <div>
          <h1 className="page-title">{title}</h1>
          <p className="text-slate-500 font-normal">{data.count.toLocaleString("en-US")} عقار</p>
        </div>
        {isAds && (
          <Link
            href="/employee/properties/new"
            className="btn btn-accent"
          >
            + إضافة عقار جديد
          </Link>
        )}
      </div>

      <div className="flex gap-3 mb-6">
        {isAds ? (
          <>
        <Link
          href="/employee/properties?type=agency"
          className={`tab ${type === "agency" && !hidden ? "is-on" : ""}`}
        >
          عقاراتنا
        </Link>
        <Link
          href="/employee/properties?type=customer"
          className={`tab ${type === "customer" && !hidden ? "is-on" : ""}`}
        >
          عقارات العملاء
        </Link>
          </>
        ) : (
          <Link
            href={basePath}
            className={`tab ${!hidden ? "is-on" : ""}`}
          >
            المعروضة
          </Link>
        )}
        <Link
          href={`${basePath}?${type ? `type=${type}&` : ""}hidden=1`}
          className={`tab ${hidden ? "is-on" : ""}`}
        >
          {/* Ours and customers' each have their own deleted list, so the tab says whose. */}
          {!isAds ? "المحذوفة" : type === "agency" ? "المحذوفة من عقاراتنا" : "المحذوفة من عقارات العملاء"}
        </Link>
      </div>

      <ListSearch
        placeholder="ابحث بالعنوان أو الحي أو رقم الإعلان أو رقم الترخيص أو المعلن..."
        q={q}
        keep={{ ...filters, ...quality, type, hidden: keep.hidden, sort: keep.sort, page_size: keep.page_size }}
        assigned={assigned}
      />
      {data.filter_options && (
        <PropertyFilters
          options={data.filter_options}
          values={filters}
          keep={{ ...quality, type, q, assigned, hidden: keep.hidden, sort: keep.sort, page_size: keep.page_size }}
        />
      )}
      {!hidden && (
        <EmployeePropertyQuality
          basePath={basePath}
          values={quality}
          keep={{ ...filters, type, q, assigned, sort: keep.sort, page_size: keep.page_size }}
        />
      )}

      {!hidden && data.results.length > 0 && (
        <div className="flex justify-end mb-4">
          <SortSelect options={SORT_OPTIONS} sort={sort} keep={keep} />
        </div>
      )}

      {hidden && data.results.length > 0 && (
        <div className="card divide-y divide-slate-100 mb-6">
          {data.results.map((property) => (
            <div key={property.id} className="flex items-center justify-between gap-3 p-4">
              <span className="font-medium text-slate-800">
                {property.title}
                <span className="block text-xs text-slate-500 font-normal">
                  {[property.district, property.city].filter(Boolean).join(" - ")}
                </span>
              </span>
              <RestoreButton endpoint={`/api/employee/properties/${property.id}/restore`} />
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
        {!hidden && data.results.map((property) => <EmployeePropertyCard key={property.id} property={property} />)}
        {data.results.length === 0 && (
          <div className="col-span-full text-center text-slate-500 font-medium py-16">
            لا توجد عقارات
          </div>
        )}
      </div>

      <Pagination
        page={page}
        hasNext={Boolean(data.next)}
        hasPrevious={Boolean(data.previous)}
        searchParams={keep}
        count={data.count}
        totalPages={data.total_pages}
        pageSize={data.page_size}
        pageSizes={PAGE_SIZES}
      />
    </div>
  );
}
