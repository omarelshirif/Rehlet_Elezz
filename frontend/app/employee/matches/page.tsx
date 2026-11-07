import Link from "next/link";
import { redirect } from "next/navigation";
import { ApiServerError, employeeFetch } from "@/lib/api-server";
import type { EmployeeMatchesResponse } from "@/lib/types";
import Pagination from "@/components/Pagination";

export const dynamic = "force-dynamic";

async function getMatches(page: number): Promise<EmployeeMatchesResponse | null> {
  try {
    return await employeeFetch<EmployeeMatchesResponse>(
      `/employee/matches/?page=${page}`
    );
  } catch (err) {
    // The list shrinks as matches get hidden, so a saved page number can stop existing.
    if (err instanceof ApiServerError && err.status === 404) return null;
    throw err;
  }
}

export default async function EmployeeMatchesPage({
  searchParams,
}: {
  searchParams: Promise<{ page?: string }>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;

  const data = await getMatches(page);
  if (!data) redirect("/employee/matches");

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-navy">التوافقات الذكية</h1>
        <p className="text-slate-500 font-normal">
          {data.total_matches_found} توافق مكتشف عبر {data.count} طلب
        </p>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-line overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-slate-50 text-slate-500 font-medium text-right">
              <th className="p-4">العميل</th>
              <th className="p-4">نوع الطلب</th>
              <th className="p-4">التصنيف</th>
              <th className="p-4">المدينة / الحي</th>
              <th className="p-4 whitespace-nowrap">أعلى تطابق</th>
              <th className="p-4">عدد التوافقات</th>
              <th className="p-4">بانتظار التواصل</th>
              <th className="p-4"></th>
            </tr>
          </thead>
          <tbody>
            {data.matches.map((req) => (
              <tr key={req.id} className="border-t border-line">
                <td className="p-4 font-medium text-slate-800">
                  {req.customer?.name}
                  <div className="text-xs text-slate-400 font-normal">
                    <span dir="ltr">{req.customer?.phone || "الرقم غير متاح"}</span>
                  </div>
                </td>
                <td className="p-4">{req.request_type}</td>
                <td className="p-4">{req.property_category || req.property_type}</td>
                <td className="p-4">
                  {[req.district, req.city].filter(Boolean).join(" - ")}
                </td>
                <td className="p-4 font-bold text-navy">
                  {req.best_match_score > 0 ? <span dir="ltr">{req.best_match_score}%</span> : "—"}
                </td>
                <td className="p-4 font-bold text-navy">
                  {/* Separate boxes: next to each other in one line of text, the browser
                      joins the two numbers, so 9 and "9 جديد" read as "99 جديد". */}
                  <div className="flex items-center gap-2">
                    <span>{req.total_matches}</span>
                    {req.new_matches > 0 && (
                      <span className="bg-gold text-navy text-xs font-bold rounded-full px-2 py-0.5 whitespace-nowrap">
                        {req.new_matches} جديد
                      </span>
                    )}
                  </div>
                </td>
                <td className="p-4 font-medium text-slate-600">{req.pending_matches}</td>
                <td className="p-4">
                  <Link
                    href={`/employee/matches/${req.id}`}
                    className="text-navy font-medium underline whitespace-nowrap"
                  >
                    عرض التفاصيل
                  </Link>
                </td>
              </tr>
            ))}
            {data.matches.length === 0 && (
              <tr>
                <td colSpan={8} className="p-8 text-center text-slate-400 font-medium">
                  لا توجد توافقات حالياً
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
