import type { Metadata } from "next";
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
import SortHeader from "@/components/SortHeader";
import { formatDate } from "@/components/SourceDate";
import { pickSort } from "@/lib/list-params";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "العملاء" };

const SORTS = ["added", "name", "requests", "last_request"] as const;
// The list's own order when the address names none: the newest customer first.
const DEFAULT_SORT = "-added";

/** Where the customer came from, read off the id their source gave them, as the list's own filter does. */
function sourceOf(externalId: string | null | undefined): string {
  if (!externalId) return "مباشر";
  return externalId.startsWith("haraj") ? "حراج" : "ديل أب";
}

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

  const sort = pickSort(sp.sort, SORTS, DEFAULT_SORT);
  // What every link on the page keeps; the list's own order stays out of the address.
  const keep = { ...filters, q, sort: sort === DEFAULT_SORT ? undefined : sort };
  const sortProps = { sort, defaultSort: DEFAULT_SORT, keep };

  const query = new URLSearchParams({ ...filters, page: String(page) });
  if (q) query.set("q", q);
  if (keep.sort) query.set("sort", keep.sort);
  const data = await employeeListFetch<Paginated<Customer> & { filter_options?: CustomerFilterChoices }>(
    `/employee/customers/?${query.toString()}`,
    page,
    "/employee/customers",
    sp
  );

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6">
        <h1 className="page-title">العملاء</h1>
        <p className="text-slate-500 font-normal">{data.count.toLocaleString("en-US")} عميل</p>
      </div>

      <ListSearch
        placeholder="ابحث بالاسم (الحالي أو السابق) أو الرقم أو البريد..."
        q={q}
        keep={{ ...filters, sort: keep.sort }}
      />
      {data.filter_options && (
        <CustomerFilters options={data.filter_options} values={filters} keep={{ q, sort: keep.sort }} />
      )}

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="table-head">
              <SortHeader label="الاسم" name="name" {...sortProps} />
              <th className="p-4">الجوال</th>
              <th className="p-4">المصدر</th>
              <th className="p-4">نوع العميل</th>
              <SortHeader label="عدد الطلبات" name="requests" firstDescending {...sortProps} />
              <SortHeader label="آخر طلب" name="last_request" firstDescending {...sortProps} />
              <SortHeader label="تاريخ الإضافة" name="added" firstDescending {...sortProps} />
              <th className="p-4"></th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((customer) => (
              <tr key={customer.id} className="border-t border-line">
                <td className="p-4 font-medium text-slate-800">
                  <CustomerLink customer={customer} />
                  {/* Hardly any customer has one, so it has no column of its own. */}
                  {customer.email && (
                    <span className="block text-end text-xs font-normal text-slate-500" dir="ltr">
                      {customer.email}
                    </span>
                  )}
                </td>
                <td className="p-4">
                  <CustomerPhoneEditor customerId={customer.id} initialPhone={customer.phone} />
                </td>
                <td className="p-4 text-slate-600">{sourceOf(customer.external_id)}</td>
                <td className="p-4">
                  {CUSTOMER_TYPE_LABELS[customer.customer_type] ?? customer.customer_type}
                  {customer.identity && (
                    <div className="mt-1">
                      <CustomerIdentityBadge identity={customer.identity} />
                    </div>
                  )}
                </td>
                <td className="p-4 font-medium">{customer.requests_count ?? 0}</td>
                <td className="p-4 whitespace-nowrap text-slate-600">
                  {customer.last_request_at ? formatDate(customer.last_request_at) : "—"}
                </td>
                <td className="p-4 whitespace-nowrap text-slate-600">
                  {/* Customers from before the day of adding was kept have none. */}
                  {customer.created_at ? formatDate(customer.created_at) : "—"}
                </td>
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
                <td colSpan={8} className="p-8 text-center text-slate-500 font-medium">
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
        searchParams={keep}
      />
    </div>
  );
}
