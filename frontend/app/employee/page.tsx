import { employeeFetch } from "@/lib/api-server";
import type { DashboardStats } from "@/lib/types";
import SyncPanel from "@/components/SyncPanel";

export const dynamic = "force-dynamic";

const cards = (stats: DashboardStats) => [
  { label: "إجمالي العملاء", value: stats.total_customers_count, color: "bg-navy" },
  { label: "عقارات الوكالة", value: stats.agency_properties_count, color: "bg-slate-700" },
  { label: "عقارات العملاء", value: stats.customer_properties_count, color: "bg-slate-600" },
  { label: "التوافقات الذكية", value: stats.smart_matches_count, color: "bg-amber-600" },
  { label: "إجمالي الطلبات", value: stats.total_requests_count, color: "bg-emerald-700" },
];

export default async function EmployeeDashboardPage() {
  const stats = await employeeFetch<DashboardStats>("/employee/dashboard/");

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-8">
        <h1 className="text-3xl font-black text-navy mb-1">لوحة التحكم</h1>
        <p className="text-slate-500 font-medium">{stats.today}</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-5">
        {cards(stats).map((card) => (
          <div
            key={card.label}
            className={`${card.color} rounded-2xl shadow-md p-6 text-white flex flex-col gap-2`}
          >
            <span className="text-4xl font-black">{card.value}</span>
            <span className="font-bold text-slate-100/90">{card.label}</span>
          </div>
        ))}
      </div>

      <SyncPanel />
    </div>
  );
}
