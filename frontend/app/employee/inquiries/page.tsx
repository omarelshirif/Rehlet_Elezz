import Link from "next/link";
import { employeeListFetch } from "@/lib/api-server";
import type { Inquiry, Paginated } from "@/lib/types";
import InquiryStatusSelect from "@/components/InquiryStatusSelect";
import ListSearch from "@/components/ListSearch";
import Pagination from "@/components/Pagination";
import CustomerLink from "@/components/CustomerLink";

export const dynamic = "force-dynamic";

export default async function EmployeeInquiriesPage({
  searchParams,
}: {
  searchParams: Promise<{ page?: string; q?: string }>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const q = sp.q || "";

  const query = new URLSearchParams({ page: String(page) });
  if (q) query.set("q", q);
  const data = await employeeListFetch<Paginated<Inquiry>>(
    `/employee/inquiries/?${query.toString()}`,
    page,
    "/employee/inquiries",
    sp
  );

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-navy">الاستفسارات</h1>
        <p className="text-slate-500 font-normal">
          {data.count} استفسار من زوار الموقع
        </p>
      </div>

      <ListSearch placeholder="ابحث بالعميل أو رقمه أو العقار أو الرسالة..." q={q} />

      <div className="bg-white rounded-xl shadow-sm border border-line overflow-x-auto">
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
                    <a
                      href={`tel:${inquiry.customer_phone}`}
                      className="block text-xs text-slate-500 font-normal hover:text-navy"
                      dir="ltr"
                    >
                      {inquiry.customer_phone}
                    </a>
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
                  {new Date(inquiry.created_at).toLocaleDateString("ar-EG")}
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
                  لا توجد استفسارات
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
        searchParams={{ q }}
      />
    </div>
  );
}
