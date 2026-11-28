import type { Metadata } from "next";
import Link from "next/link";
import { employeeListFetch } from "@/lib/api-server";
import { INQUIRY_STATUS_LABELS, type Inquiry, type InquiryStatus, type Paginated } from "@/lib/types";
import InquiryStatusSelect from "@/components/InquiryStatusSelect";
import ListSearch from "@/components/ListSearch";
import Pagination from "@/components/Pagination";
import CustomerLink from "@/components/CustomerLink";
import EmployeePhoneLinks from "@/components/EmployeePhoneLinks";
import { formatDate } from "@/components/SourceDate";
import { hrefWith } from "@/lib/list-params";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "الاستفسارات" };

function isStatus(value: string | undefined): value is InquiryStatus {
  return value !== undefined && value in INQUIRY_STATUS_LABELS;
}

/** The list with how many inquiries have each status, under the search and the listing chosen. */
type InquiriesPage = Paginated<Inquiry> & {
  filter_options?: { statuses?: { value: string; count: number }[] };
};

export default async function EmployeeInquiriesPage({
  searchParams,
}: {
  searchParams: Promise<{ page?: string; q?: string; status?: string; property?: string }>;
}) {
  const sp = await searchParams;
  const q = sp.q || "";
  const status = isStatus(sp.status) ? sp.status : undefined;
  // One listing's inquiries, as its own page links to them.
  const property = sp.property && /^\d+$/.test(sp.property) ? sp.property : undefined;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const keep = { q, status, property };

  const query = new URLSearchParams({ page: String(page) });
  if (q) query.set("q", q);
  if (status) query.set("status", status);
  if (property) query.set("property", property);
  const data = await employeeListFetch<InquiriesPage>(
    `/employee/inquiries/?${query.toString()}`,
    page,
    "/employee/inquiries",
    sp
  );
  const counts = new Map(data.filter_options?.statuses?.map((option) => [option.value, option.count]));
  const statusTabs: { value: InquiryStatus | undefined; label: string }[] = [
    { value: undefined, label: "الكل" },
    ...Object.entries(INQUIRY_STATUS_LABELS).map(([value, label]) => ({ value: value as InquiryStatus, label })),
  ];
  const listHref = (params: Record<string, string | undefined>) =>
    `/employee/inquiries${hrefWith(params).replace(/^\?$/, "")}`;

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6">
        <h1 className="page-title">الاستفسارات</h1>
        <p className="text-slate-500 font-normal">
          {data.count.toLocaleString("en-US")} استفسار من زوار الموقع
          {status && ` بحالة «${INQUIRY_STATUS_LABELS[status]}»`}
        </p>
        {property && (
          <p className="mt-2 text-sm text-slate-600">
            استفسارات عقار واحد:{" "}
            <Link href={`/employee/properties/${property}`} className="font-medium text-navy underline">
              {data.results[0]?.property_title || `عقار رقم ${property}`}
            </Link>
            <Link href={listHref({ q, status })} className="ms-3 font-medium text-navy underline">
              عرض استفسارات كل العقارات
            </Link>
          </p>
        )}
      </div>

      <div className="flex flex-wrap gap-3 mb-6">
        {statusTabs.map((tab) => {
          const count = tab.value ? counts.get(tab.value) : undefined;
          return (
            <Link
              key={tab.label}
              href={listHref({ ...keep, status: tab.value })}
              aria-current={tab.value === status ? "page" : undefined}
              className={`tab ${tab.value === status ? "is-on" : ""}`}
            >
              {tab.label}
              {count !== undefined && ` (${count.toLocaleString("en-US")})`}
            </Link>
          );
        })}
      </div>

      <ListSearch placeholder="ابحث بالعميل أو رقمه أو العقار أو الرسالة..." q={q} keep={{ status, property }} />

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="table-head">
              <th className="p-4">العميل</th>
              <th className="p-4">العقار</th>
              <th className="p-4">الرسالة</th>
              <th className="p-4">التاريخ</th>
              <th className="p-4">الحالة</th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((inquiry) => (
              <tr key={inquiry.id} className="border-t border-line align-top">
                <td className="p-4 font-medium text-slate-800">
                  <CustomerLink customer={{ id: inquiry.customer, name: inquiry.customer_name }} />
                  {inquiry.customer_phone && (
                    <div className="text-xs text-slate-500 font-normal">
                      <EmployeePhoneLinks phone={inquiry.customer_phone} />
                    </div>
                  )}
                </td>
                <td className="p-4">
                  <Link
                    href={`/employee/properties/${inquiry.property}`}
                    className="text-navy font-medium underline"
                  >
                    {inquiry.property_title}
                  </Link>
                </td>
                <td className="p-4 text-slate-700 whitespace-pre-line max-w-md">
                  {inquiry.message}
                </td>
                <td className="p-4 text-slate-500 whitespace-nowrap">
                  <time dateTime={inquiry.created_at}>{formatDate(inquiry.created_at)}</time>
                </td>
                <td className="p-4">
                  <InquiryStatusSelect
                    inquiryId={inquiry.id}
                    initialStatus={inquiry.status}
                  />
                </td>
              </tr>
            ))}
            {data.results.length === 0 && (
              <tr>
                <td colSpan={5} className="p-8 text-center text-slate-500 font-medium">
                  {status ? `لا توجد استفسارات بحالة «${INQUIRY_STATUS_LABELS[status]}»` : "لا توجد استفسارات"}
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
        count={data.count}
        totalPages={data.total_pages}
        pageSize={data.page_size}
        searchParams={keep}
      />
    </div>
  );
}
