import type { Metadata } from "next";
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
import { editRequestHref, hrefWith, pickPageSize, pickSort } from "@/lib/list-params";
import CustomerLink from "@/components/CustomerLink";
import EmployeePhoneLinks from "@/components/EmployeePhoneLinks";
import EmployeeRequestBudget from "@/components/EmployeeRequestBudget";
import EmployeeRequestWork from "@/components/EmployeeRequestWork";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "الطلبات" };

const SORTS = ["date", "customer", "type", "category", "purpose", "district", "price", "assigned"] as const;
const DEFAULT_SORT = "-date";
const PAGE_SIZES = [12, 25, 50, 100] as const;
// On a phone the table scrolls sideways: the customer stays in view, so a row is never anonymous.
const STICKY_FIRST = "max-md:sticky max-md:start-0 max-md:z-10";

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
  // This very view, for the edit page to come back to after saving.
  const here = `/employee/requests${hrefWith({ ...keep, page: page > 1 ? String(page) : undefined }).replace(/^\?$/, "")}`;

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
          <h1 className="page-title">طلبات العملاء</h1>
          <p className="text-slate-500 font-normal">{data.count.toLocaleString("en-US")} طلب</p>
        </div>
        <Link
          href="/employee/requests/new"
          className="btn btn-accent"
        >
          + إضافة طلب جديد
        </Link>
      </div>

      <div className="flex gap-3 mb-6">
        <Link href="/employee/requests" className={`tab ${hidden ? "" : "is-on"}`}>
          الطلبات
        </Link>
        <Link href="/employee/requests?hidden=1" className={`tab ${hidden ? "is-on" : ""}`}>
          المحذوفة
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

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="table-head">
              <SortHeader label="العميل" name="customer" className={`${STICKY_FIRST} bg-slate-100`} {...sortProps} />
              <SortHeader label="النوع" name="type" {...sortProps} />
              <SortHeader label="التصنيف" name="category" {...sortProps} />
              <SortHeader label="الغرض" name="purpose" {...sortProps} />
              <SortHeader label="المدينة / الحي" name="district" {...sortProps} />
              <SortHeader label="الميزانية" name="price" firstDescending {...sortProps} />
              <SortHeader label="تاريخ الطلب" name="date" firstDescending {...sortProps} />
              <SortHeader label="المسؤول" name="assigned" {...sortProps} />
              <th className="p-4">حال العمل</th>
              <th className="p-4"></th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((req) => (
              <tr key={req.id} className="border-t border-line">
                <td className={`p-4 font-medium text-slate-800 min-w-32 bg-white ${STICKY_FIRST}`}>
                  <CustomerLink customer={req.customer} />
                  <div className="text-xs text-slate-500 font-normal">
                    {req.customer?.phone ? <EmployeePhoneLinks phone={req.customer.phone} /> : "الرقم غير متاح"}
                  </div>
                  {!hidden && (
                    // The actions column is a long scroll away on a phone.
                    <Link
                      href={`/employee/matches/${req.id}`}
                      className="mt-1 inline-block text-xs font-semibold text-navy underline md:hidden"
                    >
                      عرض التوافقات
                    </Link>
                  )}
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
                <td className="p-4 font-medium">
                  <EmployeeRequestBudget request={req} />
                </td>
                <td className="p-4 whitespace-nowrap text-slate-600">
                  <SourceDate date={req.requested_at} addedAt={req.created_at} />
                </td>
                <td className="p-4 text-slate-600">{req.assigned_to_name || "—"}</td>
                <td className="p-4">
                  <EmployeeRequestWork request={req} editHref={editRequestHref(req.id, here)} linked={!hidden} />
                </td>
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
                    {/* The lesser actions share one line, so a row stays as tall as its text.
                        Delete stands apart behind a rule: beside "تعديل" it was pressed by mistake. */}
                    <div className="flex items-center gap-3 text-xs font-medium whitespace-nowrap">
                      <Link href={editRequestHref(req.id, here)} className="text-slate-600 underline hover:text-navy">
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
                      <span className="border-s border-line ps-2">
                        <DeleteRequestButton
                          requestId={req.id}
                          permanent={!req.external_id}
                          label="حذف"
                        />
                      </span>
                    </div>
                  </div>
                  )}
                </td>
              </tr>
            ))}
            {data.results.length === 0 && (
              <tr>
                <td colSpan={10} className="p-8 text-center text-slate-500 font-medium">
                  {hidden ? "لا توجد طلبات محذوفة" : "لا توجد طلبات"}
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
