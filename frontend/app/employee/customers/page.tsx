import { employeeListFetch } from "@/lib/api-server";
import type { Paginated, Customer } from "@/lib/types";
import CustomerPhoneEditor from "@/components/CustomerPhoneEditor";
import ListSearch from "@/components/ListSearch";
import Pagination from "@/components/Pagination";

export const dynamic = "force-dynamic";

const CUSTOMER_TYPE_LABELS: Record<string, string> = {
  owner: "مالك",
  buyer: "مشتري محتمل",
  tenant: "مستأجر محتمل",
  agent: "مكتب / مسوق",
};

export default async function EmployeeCustomersPage({
  searchParams,
}: {
  searchParams: Promise<{ page?: string; q?: string }>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const q = sp.q || "";

  const query = new URLSearchParams({ page: String(page) });
  if (q) query.set("q", q);
  const data = await employeeListFetch<Paginated<Customer>>(
    `/employee/customers/?${query.toString()}`,
    page,
    "/employee/customers",
    sp
  );

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-navy">العملاء</h1>
        <p className="text-slate-500 font-normal">{data.count} عميل</p>
      </div>

      <ListSearch placeholder="ابحث بالاسم أو الرقم أو البريد..." q={q} />

      <div className="bg-white rounded-xl shadow-sm border border-line overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-slate-50 text-slate-500 font-medium text-right">
              <th className="p-4">الاسم</th>
              <th className="p-4">الجوال</th>
              <th className="p-4">البريد الإلكتروني</th>
              <th className="p-4">نوع العميل</th>
              <th className="p-4">عدد الطلبات</th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((customer) => (
              <tr key={customer.id} className="border-t border-line">
                <td className="p-4 font-medium text-slate-800">{customer.name}</td>
                <td className="p-4">
                  <CustomerPhoneEditor customerId={customer.id} initialPhone={customer.phone} />
                </td>
                <td className="p-4 text-slate-500">{customer.email || "—"}</td>
                <td className="p-4">{CUSTOMER_TYPE_LABELS[customer.customer_type] ?? customer.customer_type}</td>
                <td className="p-4 font-medium">{customer.requests_count ?? 0}</td>
              </tr>
            ))}
            {data.results.length === 0 && (
              <tr>
                <td colSpan={5} className="p-8 text-center text-slate-400 font-medium">
                  لا يوجد عملاء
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
