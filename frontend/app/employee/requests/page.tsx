import Link from "next/link";
import { employeeListFetch } from "@/lib/api-server";
import type { Paginated, PropertyRequestItem } from "@/lib/types";
import ListSearch from "@/components/ListSearch";
import Pagination from "@/components/Pagination";
import RestoreButton from "@/components/RestoreButton";

export const dynamic = "force-dynamic";

export default async function EmployeeRequestsPage({
  searchParams,
}: {
  searchParams: Promise<{ page?: string; q?: string; assigned?: string; hidden?: string }>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const q = sp.q || "";
  const assigned = sp.assigned === "me" || sp.assigned === "none" ? sp.assigned : "";

  const hidden = sp.hidden === "1";

  const query = new URLSearchParams({ page: String(page) });
  if (hidden) query.set("hidden", "1");
  if (q) query.set("q", q);
  if (assigned) query.set("assigned", assigned);
  const data = await employeeListFetch<Paginated<PropertyRequestItem>>(
    `/employee/requests/?${query.toString()}`,
    page,
    "/employee/requests",
    sp
  );

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="flex items-center justify-between flex-wrap gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold text-navy">طلبات العملاء</h1>
          <p className="text-slate-500 font-normal">{data.count} طلب</p>
        </div>
        <Link
          href="/employee/requests/new"
          className="bg-gold text-navy px-6 py-2.5 rounded-lg font-bold hover:brightness-95 transition"
        >
          + إضافة طلب جديد
        </Link>
      </div>

      <ListSearch
        placeholder="ابحث باسم العميل أو رقمه أو الحي أو النوع..."
        q={q}
        keep={{ hidden: hidden ? "1" : undefined }}
        assigned={assigned}
      />
      <div className="mb-4">
        <Link
          href={hidden ? "/employee/requests" : "/employee/requests?hidden=1"}
          className="text-sm font-medium text-navy underline"
        >
          {hidden ? "رجوع للطلبات" : "عرض الطلبات المحذوفة"}
        </Link>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-line overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-slate-50 text-slate-500 font-medium text-right">
              <th className="p-4">العميل</th>
              <th className="p-4">النوع</th>
              <th className="p-4">التصنيف</th>
              <th className="p-4">الغرض</th>
              <th className="p-4">المدينة / الحي</th>
              <th className="p-4">السعر</th>
              <th className="p-4">التاريخ</th>
              <th className="p-4">المسؤول</th>
              <th className="p-4"></th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((req) => (
              <tr key={req.id} className="border-t border-line">
                <td className="p-4 font-medium text-slate-800">
                  {req.customer?.name}
                  <div className="text-xs text-slate-400 font-normal">
                    <span dir="ltr">{req.customer?.phone || "الرقم غير متاح"}</span>
                  </div>
                </td>
                <td className="p-4">
                  {req.request_type}
                  {!req.is_active && (
                    <span className="block text-xs font-medium text-red-600 mt-1">انتهى عند المصدر</span>
                  )}
                </td>
                <td className="p-4">{req.property_category || req.property_type}</td>
                <td className="p-4">{req.purpose}</td>
                <td className="p-4">
                  {[req.district, req.city].filter(Boolean).join(" - ")}
                </td>
                <td className="p-4 font-medium">{req.price_display}</td>
                <td className="p-4 text-slate-400">
                  {new Date(req.created_at).toLocaleDateString("ar-SA")}
                </td>
                <td className="p-4 text-slate-600">{req.assigned_to_name || "—"}</td>
                <td className="p-4">
                  {hidden ? (
                    <RestoreButton endpoint={`/api/employee/requests/${req.id}/restore`} />
                  ) : (
                  <>
                  <Link
                    href={`/employee/matches/${req.id}`}
                    className="text-navy font-medium underline whitespace-nowrap block"
                  >
                    عرض التوافقات
                  </Link>
                  <Link
                    href={`/employee/requests/${req.id}/edit`}
                    className="text-slate-500 text-xs font-medium underline whitespace-nowrap"
                  >
                    تعديل
                  </Link>
                  </>
                  )}
                </td>
              </tr>
            ))}
            {data.results.length === 0 && (
              <tr>
                <td colSpan={9} className="p-8 text-center text-slate-400 font-medium">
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
        searchParams={{ q, assigned, hidden: hidden ? "1" : undefined }}
      />
    </div>
  );
}
