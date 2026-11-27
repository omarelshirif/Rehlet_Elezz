import Link from "next/link";
import { employeeListFetch } from "@/lib/api-server";
import type { Paginated, Customer, CustomerFilterChoices } from "@/lib/types";
import CustomerFilters from "@/components/CustomerFilters";
import { CUSTOMER_FILTERS, CUSTOMER_TYPE_LABELS, type CustomerFilterValues } from "@/lib/customer-filters";
import CustomerIdentityBadge from "@/components/CustomerIdentity";
import CustomerLink from "@/components/CustomerLink";
import CustomerPhoneEditor from "@/components/CustomerPhoneEditor";
import ListSearch from "@/components/ListSearch";
import Pagination from "@/components/Pagination";

export const dynamic = "force-dynamic";

export default async function EmployeeCustomersPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const q = sp.q || "";
  const filters: CustomerFilterValues = {};
  for (const name of CUSTOMER_FILTERS) {
    const value = sp[name]?.trim();
    if (value) filters[name] = value;
  }

  const query = new URLSearchParams({ ...filters, page: String(page) });
  if (q) query.set("q", q);
  const data = await employeeListFetch<Paginated<Customer> & { filter_options?: CustomerFilterChoices }>(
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

      <ListSearch placeholder="ابحث بالاسم (الحالي أو السابق) أو الرقم أو البريد..." q={q} keep={filters} />
      {data.filter_options && <CustomerFilters options={data.filter_options} values={filters} keep={{ q }} />}

      <div className="bg-white rounded-xl shadow-sm border border-line overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="table-head">
              <th className="p-4">الاسم</th>
              <th className="p-4">الجوال</th>
              <th className="p-4">البريد الإلكتروني</th>
              <th className="p-4">نوع العميل</th>
              <th className="p-4">عدد الطلبات</th>
              <th className="p-4"></th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((customer) => (
              <tr key={customer.id} className="border-t border-line">
                <td className="p-4 font-medium text-slate-800">
                  <CustomerLink customer={customer} />
                </td>
                <td className="p-4">
                  <CustomerPhoneEditor customerId={customer.id} initialPhone={customer.phone} />
                </td>
                <td className="p-4 text-slate-500">{customer.email || "—"}</td>
                <td className="p-4">
                  {CUSTOMER_TYPE_LABELS[customer.customer_type] ?? customer.customer_type}
                  {customer.identity && (
                    <div className="mt-1">
                      <CustomerIdentityBadge identity={customer.identity} />
                    </div>
                  )}
                </td>
                <td className="p-4 font-medium">{customer.requests_count ?? 0}</td>
                <td className="p-4">
                  <Link
                    href={`/employee/customers/${customer.id}`}
                    className="text-navy font-medium underline whitespace-nowrap"
                  >
                    صفحة العميل
                  </Link>
                </td>
              </tr>
            ))}
            {data.results.length === 0 && (
              <tr>
                <td colSpan={6} className="p-8 text-center text-slate-500 font-medium">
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
        searchParams={{ ...filters, q }}
      />
    </div>
  );
}
