import EmployeeDashboard from "@/components/EmployeeDashboard";
import type { EmployeeAlerts } from "@/components/EmployeeNavLinks";
import { employeeFetch } from "@/lib/api-server";
import type { DashboardStats } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function EmployeeDashboardPage() {
  const [stats, alerts] = await Promise.all([
    employeeFetch<DashboardStats>("/employee/dashboard/"),
    employeeFetch<EmployeeAlerts>("/employee/alerts/"),
  ]);

  return <EmployeeDashboard stats={stats} alerts={alerts} />;
}
