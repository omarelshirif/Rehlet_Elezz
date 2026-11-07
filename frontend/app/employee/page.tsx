import { employeeFetch } from "@/lib/api-server";
import type { DashboardStats } from "@/lib/types";
import SyncPanel from "@/components/SyncPanel";

export const dynamic = "force-dynamic";

const cards = (stats: DashboardStats) => [
  { label: "التوافقات الذكية", value: stats.smart_matches_count, accent: true },
  { label: "إجمالي الطلبات", value: stats.total_requests_count },
  { label: "إجمالي العملاء", value: stats.total_customers_count },
  { label: "عقارات العملاء", value: stats.customer_properties_count },
  { label: "عقاراتنا", value: stats.agency_properties_count },
];

export default async function EmployeeDashboardPage() {
  const stats = await employeeFetch<DashboardStats>("/employee/dashboard/");

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-navy mb-1">لوحة التحكم</h1>
        <p className="text-slate-500 font-normal">{stats.today}</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {cards(stats).map((card) => (
          <div
            key={card.label}
            className={`rounded-xl border p-5 flex flex-col gap-1 ${
              card.accent ? "bg-navy border-navy text-white" : "bg-white border-line"
            }`}
          >
            <span className={`text-sm ${card.accent ? "text-gold" : "text-slate-500"}`}>{card.label}</span>
            <span className={`text-3xl font-bold ${card.accent ? "" : "text-navy"}`}>
              {card.value.toLocaleString("en-US")}
            </span>
          </div>
        ))}
      </div>

      <SyncPanel />
    </div>
  );
}
