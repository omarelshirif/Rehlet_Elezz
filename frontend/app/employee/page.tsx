import type { Metadata } from "next";
import EmployeeDashboard from "@/components/EmployeeDashboard";
import { employeeFetch, getEmployeeAlerts } from "@/lib/api-server";
import type { DashboardStats } from "@/lib/types";

export const dynamic = "force-dynamic";

// The layout's title template covers the pages under this one, not this one.
export const metadata: Metadata = { title: { absolute: "لوحة التحكم | لوحة الموظف" } };

export default async function EmployeeDashboardPage() {
  // The session is checked by the stats; the badge numbers are the menu's own read, shared.
  const [stats, alerts] = await Promise.all([
    employeeFetch<DashboardStats>("/employee/dashboard/"),
    getEmployeeAlerts(),
  ]);

  return <EmployeeDashboard stats={stats} alerts={alerts} />;
}
