import Link from "next/link";
import Image from "next/image";
import { employeeListFetch } from "@/lib/api-server";
import type { Paginated, PropertyFilterChoices, PropertyListItem } from "@/lib/types";
import PropertyFilters from "@/components/PropertyFilters";
import { pickPropertyFilters } from "@/lib/property-filters";
import ListSearch from "@/components/ListSearch";
import Pagination from "@/components/Pagination";
import PropertyPrice from "@/components/PropertyPrice";
import RestoreButton from "@/components/RestoreButton";
import SortSelect from "@/components/SortSelect";
import SourceDate from "@/components/SourceDate";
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
  const sort: string = SORT_OPTIONS.find((option) => option.value === sp.sort)?.value ?? DEFAULT_SORT;
  const pageSize = pickPageSize(sp.page_size, PAGE_SIZES);
  // What every link on the page keeps: the tab, search, filters, sort and page size.
  const keep = {
    ...filters,
    type,
    q,
    assigned,
    hidden: hidden ? "1" : undefined,
    sort: sort === DEFAULT_SORT ? undefined : sort,
    page_size: pageSize === PAGE_SIZES[0] ? undefined : String(pageSize),
  };

  const query = new URLSearchParams({ ...filters, page: String(page), sort, page_size: String(pageSize) });
  if (type) query.set("type", type);
  if (!isAds) query.set("kind", kind);
  if (hidden) query.set("hidden", "1");
  if (q) query.set("q", q);
  if (assigned) query.set("assigned", assigned);
  const data = await employeeListFetch<Paginated<PropertyListItem> & { filter_options?: PropertyFilterChoices }>(
    `/employee/properties/?${query.toString()}`,
    page,
    basePath,
    sp
  );

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="flex items-center justify-between flex-wrap gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold text-navy">{title}</h1>
          <p className="text-slate-500 font-normal">{data.count} عقار</p>
        </div>
        {isAds && (
          <Link
            href="/employee/properties/new"
            className="bg-gold text-navy px-6 py-2.5 rounded-lg font-bold hover:brightness-95 transition"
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
          className={`px-5 py-2 rounded-lg font-medium transition ${
            type === "agency" ? "bg-navy text-white" : "bg-white text-slate-600 border border-line"
          }`}
        >
          عقاراتنا
        </Link>
        <Link
          href="/employee/properties?type=customer"
          className={`px-5 py-2 rounded-lg font-medium transition ${
            type === "customer" ? "bg-navy text-white" : "bg-white text-slate-600 border border-line"
          }`}
        >
          عقارات العملاء
        </Link>
          </>
        ) : (
          <Link
            href={basePath}
            className={`px-5 py-2 rounded-lg font-medium transition ${
              !hidden ? "bg-navy text-white" : "bg-white text-slate-600 border border-line"
            }`}
          >
            المعروضة
          </Link>
        )}
        <Link
          href={`${basePath}?${type ? `type=${type}&` : ""}hidden=1`}
          className={`px-5 py-2 rounded-lg font-medium transition ${
            hidden ? "bg-navy text-white" : "bg-white text-slate-600 border border-line"
          }`}
        >
          المحذوفة
        </Link>
      </div>

      <ListSearch
        placeholder="ابحث بالعنوان أو الحي أو رقم الإعلان أو المعلن..."
        q={q}
        keep={{ ...filters, type, hidden: keep.hidden, sort: keep.sort, page_size: keep.page_size }}
        assigned={assigned}
      />
      {data.filter_options && (
        <PropertyFilters
          options={data.filter_options}
          values={filters}
          keep={{ type, q, assigned, hidden: keep.hidden, sort: keep.sort, page_size: keep.page_size }}
        />
      )}

      {!hidden && data.results.length > 0 && (
        <div className="flex justify-end mb-4">
          <SortSelect options={SORT_OPTIONS} sort={sort} keep={keep} />
        </div>
      )}

      {hidden && data.results.length > 0 && (
        <div className="bg-white rounded-xl shadow-sm border border-line divide-y divide-slate-100 mb-6">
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
        {!hidden && data.results.map((property) => (
          <Link
            key={property.id}
            href={`/employee/properties/${property.id}`}
            className="bg-white rounded-xl shadow-sm border border-line overflow-hidden hover:shadow-md transition"
          >
            <div className="relative w-full aspect-[4/3] bg-slate-200">
              {property.main_image ? (
                <Image
                  src={property.main_image}
                  alt={property.title}
                  fill
                  sizes="(max-width: 768px) 100vw, 25vw"
                  className="object-cover"
                />
              ) : (
                <div className="w-full h-full flex items-center justify-center text-slate-500 font-medium">
                  لا توجد صورة
                </div>
              )}
            </div>
            <div className="p-4">
              <h3 className="font-bold text-slate-900 line-clamp-1">
                {property.title}
                {property.is_active === false && (
                  <span className="bg-red-50 text-red-600 text-xs font-medium rounded-full px-2 py-1 ms-2">
                    انتهى
                  </span>
                )}
              </h3>
              <p className="text-sm text-slate-500 font-normal">
                {[property.district, property.city].filter(Boolean).join(" - ")}
              </p>
              <p className="text-xs text-slate-500 font-normal mt-1">
                تاريخ العرض: <SourceDate date={property.listed_at} addedAt={property.created_at} />
              </p>
              <p className="text-navy font-bold mt-2"><PropertyPrice price={property.price_display} period={property.price_period} /></p>
              {property.listing_kind === "broker" && property.commission_share ? (
                <p className="text-xs font-bold text-gold-deep mt-1">نسبتنا من السعي {property.commission_share}%</p>
              ) : null}
            </div>
          </Link>
        ))}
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
