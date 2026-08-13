import Link from "next/link";
import { employeeFetch } from "@/lib/api-server";
import type { EmployeeMatchesResponse } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function EmployeeMatchesPage() {
  const data = await employeeFetch<EmployeeMatchesResponse>(
    "/employee/matches/"
  );

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6">
        <h1 className="text-3xl font-black text-navy">التوافقات الذكية</h1>
        <p className="text-slate-500 font-medium">
          {data.total_matches_found} توافق مكتشف عبر {data.matches.length} طلب
        </p>
      </div>

      <div className="bg-white rounded-2xl shadow-md border border-slate-100 overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-slate-50 text-slate-500 font-bold text-right">
              <th className="p-4">العميل</th>
              <th className="p-4">نوع الطلب</th>
              <th className="p-4">التصنيف</th>
              <th className="p-4">المدينة / الحي</th>
              <th className="p-4">عدد التوافقات</th>
              <th className="p-4"></th>
            </tr>
          </thead>
          <tbody>
            {data.matches.map((req) => (
              <tr key={req.id} className="border-t border-slate-100">
                <td className="p-4 font-bold text-slate-800">
                  {req.customer?.name}
                  <div className="text-xs text-slate-400 font-medium">
                    {req.customer?.phone}
                  </div>
                </td>
                <td className="p-4">{req.request_type}</td>
                <td className="p-4">{req.property_category || req.property_type}</td>
                <td className="p-4">
                  {[req.district, req.city].filter(Boolean).join(" - ")}
                </td>
                <td className="p-4 font-black text-navy">{req.total_matches}</td>
                <td className="p-4">
                  <Link
                    href={`/employee/matches/${req.id}`}
                    className="text-navy font-bold underline whitespace-nowrap"
                  >
                    عرض التفاصيل
                  </Link>
                </td>
              </tr>
            ))}
            {data.matches.length === 0 && (
              <tr>
                <td colSpan={6} className="p-8 text-center text-slate-400 font-bold">
                  لا توجد توافقات حالياً
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
