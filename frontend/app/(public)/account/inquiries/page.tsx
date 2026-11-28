import type { Metadata } from "next";
import Link from "next/link";
import Pagination from "@/components/Pagination";
import { accountListFetch } from "@/lib/api-server";
import type { FilterOption, MyInquiry, Paginated } from "@/lib/types";
import ListFilters from "@/components/ListFilters";
import { pickListFilters } from "@/lib/list-filters";
import { formatDate } from "@/components/SourceDate";

const FILTERS = ["status", "date_from", "date_to"] as const;
type InquiryOptions = { statuses: (FilterOption & { label: string })[] };

export const metadata: Metadata = { title: "استفساراتي" };
export const dynamic = "force-dynamic";

export default async function MyInquiriesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const filters = pickListFilters(sp, FILTERS);
  const data = await accountListFetch<Paginated<MyInquiry> & { filter_options?: InquiryOptions }>(
    `/me/inquiries/?${new URLSearchParams({ ...filters, page: String(page) }).toString()}`,
    page,
    "/account/inquiries",
    filters
  );
  const filtered = Object.keys(filters).length > 0;

  if (data.results.length === 0 && !filtered) {
    return (
      <p className="text-center text-slate-500 font-medium py-16">
        لا توجد استفسارات مرسلة من حسابك. يمكنك إرسال استفسار من صفحة أي عقار.
      </p>
    );
  }

  return (
    <>
      {data.filter_options && (
        <ListFilters
          ariaLabel="تصنيفات استفساراتي"
          menus={[{ name: "status", label: "الحالة", options: data.filter_options.statuses }]}
          dateLabel="تاريخ الاستفسار"
          values={filters}
        />
      )}
      {data.results.length === 0 && <p className="text-center text-slate-500 font-medium py-16">لا توجد نتائج بهذه التصنيفات</p>}
      <div className="flex flex-col gap-4">
        {data.results.map((inquiry) => (
          <div key={inquiry.id} className="card p-5">
            <div className="flex items-start justify-between flex-wrap gap-2 mb-2">
              {inquiry.property_active ? (
                <Link
                  href={`/properties/${inquiry.property}`}
                  className="font-bold text-lg text-navy hover:text-gold-deep transition"
                >
                  {inquiry.property_title}
                </Link>
              ) : (
                <span className="font-bold text-lg text-slate-500">
                  {inquiry.property_title} (انتهى الإعلان)
                </span>
              )}
              <span className="bg-slate-100 text-slate-700 text-sm font-medium rounded-full px-3 py-1">
                {inquiry.status_label}
              </span>
            </div>
            <p className="text-sm text-slate-600 font-normal whitespace-pre-line">{inquiry.message}</p>
            <p className="text-xs text-slate-500 font-normal mt-2">
              <time dateTime={inquiry.created_at}>{formatDate(inquiry.created_at)}</time>
            </p>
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
