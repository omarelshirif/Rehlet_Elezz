import type { Metadata } from "next";
import Link from "next/link";
import CancelRequestButton from "@/components/CancelRequestButton";
import Pagination from "@/components/Pagination";
import { accountListFetch } from "@/lib/api-server";
import type { FilterOption, MyRequest, Paginated } from "@/lib/types";
import ListFilters from "@/components/ListFilters";
import { pickListFilters } from "@/lib/list-filters";
import { formatDate } from "@/components/SourceDate";

const FILTERS = ["type", "category", "district", "date_from", "date_to"] as const;
type RequestOptions = { types: FilterOption[]; categories: FilterOption[]; districts: FilterOption[] };

export const metadata: Metadata = { title: "طلباتي" };
export const dynamic = "force-dynamic";

export default async function MyRequestsPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const filters = pickListFilters(sp, FILTERS);
  const data = await accountListFetch<Paginated<MyRequest> & { filter_options?: RequestOptions }>(
    `/me/requests/?${new URLSearchParams({ ...filters, page: String(page) }).toString()}`,
    page,
    "/account/requests",
    filters
  );
  const filtered = Object.keys(filters).length > 0;

  if (data.results.length === 0 && !filtered) {
    return (
      <div className="text-center py-16">
        <p className="text-slate-500 font-medium mb-4">لا توجد طلبات مرسلة من حسابك</p>
        <Link href="/request" className="btn btn-primary">
          قدم طلبًا عقاريًا
        </Link>
      </div>
    );
  }

  return (
    <>
      {data.filter_options && (
        <ListFilters
          ariaLabel="تصنيفات طلباتي"
          menus={[
            { name: "type", label: "نوع الطلب", options: data.filter_options.types },
            { name: "category", label: "نوع العقار", options: data.filter_options.categories },
            { name: "district", label: "الحي", options: data.filter_options.districts, searchLabel: "ابحث عن حي" },
          ]}
          dateLabel="تاريخ الطلب"
          values={filters}
        />
      )}
      {data.results.length === 0 && <p className="text-center text-slate-500 font-medium py-16">لا توجد نتائج بهذه التصنيفات</p>}
      <div className="flex flex-col gap-4">
        {data.results.map((request) => (
          <div key={request.id} className="card p-5">
            <div className="flex items-start justify-between flex-wrap gap-2 mb-2">
              <h2 className="font-bold text-lg text-navy">
                {request.request_type} - {request.property_type}
              </h2>
              <span className="flex items-center gap-3 text-sm text-slate-500 font-normal">
                {/* All the account is told about a request's progress: whether anything fits it yet. */}
                {request.match_count > 0 ? (
                  <span className="badge badge-success">وُجدت عقارات مناسبة</span>
                ) : (
                  <span className="badge badge-neutral">قيد البحث</span>
                )}
                <time dateTime={request.created_at}>{formatDate(request.created_at)}</time>
              </span>
            </div>
            <p className="text-sm text-slate-500 font-normal">
              {[request.district, request.city].filter(Boolean).join(" - ")}
            </p>
            {request.price_display && (
              <p className="text-sm text-slate-700 font-medium mt-1">{request.price_display}</p>
            )}
            <div className="flex items-center gap-3 flex-wrap mt-4">
              {request.match_count > 0 ? (
                <Link
                  href={`/account/requests/${request.id}`}
                  className="btn btn-accent btn-sm"
                >
                  العقارات المناسبة ({request.match_count})
                </Link>
              ) : (
                <span className="text-sm font-medium text-slate-500">لا توجد عقارات مناسبة حتى الآن</span>
              )}
              <CancelRequestButton requestId={request.id} />
            </div>
          </div>
        ))}
      </div>
      <Pagination
        page={page}
        hasNext={Boolean(data.next)}
        hasPrevious={Boolean(data.previous)}
        count={data.count}
        totalPages={data.total_pages}
        pageSize={data.page_size}
        searchParams={filters}
      />
    </>
  );
}
