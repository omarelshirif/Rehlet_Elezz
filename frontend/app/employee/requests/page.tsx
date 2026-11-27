import DeleteRequestButton from "@/components/DeleteRequestButton";
import Link from "next/link";
import { employeeListFetch } from "@/lib/api-server";
import type { MatchFilterOptions, Paginated, PropertyRequestItem } from "@/lib/types";
import MatchFilters from "@/components/MatchFilters";
import { pickMatchFilters } from "@/lib/match-filters";
import ListSearch from "@/components/ListSearch";
import Pagination from "@/components/Pagination";
import RestoreButton from "@/components/RestoreButton";
import SortHeader from "@/components/SortHeader";
import SourceDate, { SeriousBadge } from "@/components/SourceDate";
import { pickPageSize, pickSort } from "@/lib/list-params";
import CustomerLink from "@/components/CustomerLink";

export const dynamic = "force-dynamic";

const SORTS = ["date", "customer", "type", "category", "purpose", "district", "price", "assigned"] as const;
const DEFAULT_SORT = "-date";
const PAGE_SIZES = [12, 25, 50, 100] as const;

export default async function EmployeeRequestsPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  const sp = await searchParams;
  const filters = pickMatchFilters(sp);
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const q = sp.q || "";
  const assigned = sp.assigned === "me" || sp.assigned === "none" ? sp.assigned : "";

  const hidden = sp.hidden === "1";
  const sort = pickSort(sp.sort, SORTS, DEFAULT_SORT);
  const pageSize = pickPageSize(sp.page_size, PAGE_SIZES);
  // What every link on the page keeps: the search, filters, sort and page size.
  const keep = {
    ...filters,
    q,
    assigned,
    hidden: hidden ? "1" : undefined,
    sort: sort === DEFAULT_SORT ? undefined : sort,
    page_size: pageSize === PAGE_SIZES[0] ? undefined : String(pageSize),
  };

  const query = new URLSearchParams({ ...filters, page: String(page), sort, page_size: String(pageSize) });
  if (hidden) query.set("hidden", "1");
  if (q) query.set("q", q);
  if (assigned) query.set("assigned", assigned);
  const data = await employeeListFetch<Paginated<PropertyRequestItem> & { filter_options?: MatchFilterOptions }>(
    `/employee/requests/?${query.toString()}`,
    page,
    "/employee/requests",
    sp
  );

  const sortProps = { sort, defaultSort: DEFAULT_SORT, keep };

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="flex items-center justify-between flex-wrap gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold text-navy">طلبات العملاء</h1>
          <p className="text-slate-500 font-normal">{data.count} طلب</p>
        </div>
        <Link
          href="/employee/requests/new"
          className="bg-gold text-navy px-6 py-2.5 rounded-lg font-bold hover:brightness-95 transition"
        >
          + إضافة طلب جديد
        </Link>
      </div>

      <ListSearch
        placeholder="ابحث باسم العميل أو رقمه أو الحي أو النوع..."
        q={q}
        keep={{ ...filters, hidden: keep.hidden, sort: keep.sort, page_size: keep.page_size }}
        assigned={assigned}
      />
      {data.filter_options && (
        <MatchFilters
          options={data.filter_options}
          values={filters}
          keep={{ q, assigned, hidden: keep.hidden, sort: keep.sort, page_size: keep.page_size }}
          matchNumbers={false}
        />
      )}
      <div className="mb-4">
        <Link
          href={hidden ? "/employee/requests" : "/employee/requests?hidden=1"}
          className="text-sm font-medium text-navy underline"
        >
          {hidden ? "رجوع للطلبات" : "عرض الطلبات المحذوفة"}
        </Link>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-line overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="table-head">
              <SortHeader label="العميل" name="customer" {...sortProps} />
              <SortHeader label="النوع" name="type" {...sortProps} />
              <SortHeader label="التصنيف" name="category" {...sortProps} />
              <SortHeader label="الغرض" name="purpose" {...sortProps} />
              <SortHeader label="المدينة / الحي" name="district" {...sortProps} />
              <SortHeader label="السعر" name="price" firstDescending {...sortProps} />
              <SortHeader label="تاريخ الطلب" name="date" firstDescending {...sortProps} />
              <SortHeader label="المسؤول" name="assigned" {...sortProps} />
              <th className="p-4"></th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((req) => (
              <tr key={req.id} className="border-t border-line">
                <td className="p-4 font-medium text-slate-800 min-w-32">
                  <CustomerLink customer={req.customer} />
                  <div className="text-xs text-slate-500 font-normal">
                    <span dir="ltr">{req.customer?.phone || "الرقم غير متاح"}</span>
                  </div>
                </td>
                <td className="p-4">
                  {req.request_type}
                  {req.is_serious && (
                    <div className="mt-1">
                      <SeriousBadge />
                    </div>
                  )}
                  {!req.is_active && (
                    <span className="block text-xs font-medium text-red-600 mt-1">انتهى عند المصدر</span>
                  )}
                </td>
                <td className="p-4">{req.property_category || req.property_type}</td>
                <td className="p-4">{req.purpose}</td>
                <td className="p-4">
                  {[req.district, req.city].filter(Boolean).join(" - ")}
                </td>
                <td className="p-4 font-medium">{req.price_display}</td>
                <td className="p-4 whitespace-nowrap text-slate-600">
                  <SourceDate date={req.requested_at} addedAt={req.created_at} />
                </td>
                <td className="p-4 text-slate-600">{req.assigned_to_name || "—"}</td>
                <td className="py-4 ps-2 pe-4">
                  {hidden ? (
                    <RestoreButton endpoint={`/api/employee/requests/${req.id}/restore`} />
                  ) : (
                  <div className="flex flex-col items-start gap-2">
                    <Link
                      href={`/employee/matches/${req.id}`}
                      className="rounded-lg border border-navy px-3 py-1.5 text-xs font-semibold text-navy whitespace-nowrap hover:bg-navy hover:text-white transition"
                    >
                      عرض التوافقات
                    </Link>
                    {/* The lesser actions share one line, so a row stays as tall as its text. */}
                    <div className="flex items-center gap-3 text-xs font-medium whitespace-nowrap">
                      <Link href={`/employee/requests/${req.id}/edit`} className="text-slate-600 underline hover:text-navy">
                        تعديل
                      </Link>
                      {req.link?.startsWith("http") && (
                        <a
                          href={req.link}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-slate-600 underline hover:text-navy"
                        >
                          {req.link.includes("dealapp.sa") ? "ديل أب" : "المصدر"}
                        </a>
                      )}
                      <DeleteRequestButton
                        requestId={req.id}
                        permanent={!req.external_id}
                        label="حذف"
                      />
                    </div>
                  </div>
                  )}
                </td>
              </tr>
            ))}
            {data.results.length === 0 && (
              <tr>
                <td colSpan={9} className="p-8 text-center text-slate-500 font-medium">
                  لا توجد طلبات
                </td>
              </tr>
            )}
          </tbody>
        </table>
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
