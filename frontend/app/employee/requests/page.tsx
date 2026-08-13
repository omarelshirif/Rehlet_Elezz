import Link from "next/link";
import { employeeFetch } from "@/lib/api-server";
import type { Paginated, PropertyRequestItem } from "@/lib/types";
import Pagination from "@/components/Pagination";

export const dynamic = "force-dynamic";

export default async function EmployeeRequestsPage({
  searchParams,
}: {
  searchParams: Promise<{ page?: string }>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;

  const data = await employeeFetch<Paginated<PropertyRequestItem>>(
    `/employee/requests/?page=${page}`
  );

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="flex items-center justify-between flex-wrap gap-4 mb-6">
        <div>
          <h1 className="text-3xl font-black text-navy">طلبات العملاء</h1>
          <p className="text-slate-500 font-medium">{data.count} طلب</p>
        </div>
        <Link
          href="/employee/requests/new"
          className="bg-[#eab308] text-[#0f172a] px-6 py-2.5 rounded-xl font-black hover:bg-[#d9a706] transition"
        >
          + إضافة طلب جديد
        </Link>
      </div>

      <div className="bg-white rounded-2xl shadow-md border border-slate-100 overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-slate-50 text-slate-500 font-bold text-right">
              <th className="p-4">العميل</th>
              <th className="p-4">النوع</th>
              <th className="p-4">التصنيف</th>
              <th className="p-4">الغرض</th>
              <th className="p-4">المدينة / الحي</th>
              <th className="p-4">السعر</th>
              <th className="p-4">التاريخ</th>
              <th className="p-4"></th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((req) => (
              <tr key={req.id} className="border-t border-slate-100">
                <td className="p-4 font-bold text-slate-800">
                  {req.customer?.name}
                  <div className="text-xs text-slate-400 font-medium">
                    {req.customer?.phone}
                  </div>
                </td>
                <td className="p-4">{req.request_type}</td>
                <td className="p-4">{req.property_category || req.property_type}</td>
                <td className="p-4">{req.purpose}</td>
                <td className="p-4">
                  {[req.district, req.city].filter(Boolean).join(" - ")}
                </td>
                <td className="p-4 font-bold">{req.price_display}</td>
                <td className="p-4 text-slate-400">
                  {new Date(req.created_at).toLocaleDateString("ar-SA")}
                </td>
                <td className="p-4">
                  <Link
                    href={`/employee/matches/${req.id}`}
                    className="text-navy font-bold underline whitespace-nowrap"
                  >
                    عرض التوافقات
                  </Link>
                </td>
              </tr>
            ))}
            {data.results.length === 0 && (
              <tr>
                <td colSpan={8} className="p-8 text-center text-slate-400 font-bold">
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
        searchParams={{}}
      />
    </div>
  );
}
