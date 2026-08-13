import { employeeFetch } from "@/lib/api-server";
import type { Paginated, Customer } from "@/lib/types";
import Pagination from "@/components/Pagination";

export const dynamic = "force-dynamic";

export default async function EmployeeCustomersPage({
  searchParams,
}: {
  searchParams: Promise<{ page?: string }>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;

  const data = await employeeFetch<Paginated<Customer>>(
    `/employee/customers/?page=${page}`
  );

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6">
        <h1 className="text-3xl font-black text-navy">العملاء</h1>
        <p className="text-slate-500 font-medium">{data.count} عميل</p>
      </div>

      <div className="bg-white rounded-2xl shadow-md border border-slate-100 overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-slate-50 text-slate-500 font-bold text-right">
              <th className="p-4">الاسم</th>
              <th className="p-4">الجوال</th>
              <th className="p-4">البريد الإلكتروني</th>
              <th className="p-4">نوع العميل</th>
              <th className="p-4">عدد الطلبات</th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((customer) => (
              <tr key={customer.id} className="border-t border-slate-100">
                <td className="p-4 font-bold text-slate-800">{customer.name}</td>
                <td className="p-4">{customer.phone}</td>
                <td className="p-4 text-slate-500">{customer.email || "—"}</td>
                <td className="p-4">{customer.customer_type}</td>
                <td className="p-4 font-bold">{customer.requests_count ?? 0}</td>
              </tr>
            ))}
            {data.results.length === 0 && (
              <tr>
                <td colSpan={5} className="p-8 text-center text-slate-400 font-bold">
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
        searchParams={{}}
      />
    </div>
  );
}
