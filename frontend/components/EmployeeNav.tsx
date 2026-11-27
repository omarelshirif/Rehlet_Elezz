import Link from "next/link";
import BrandLogo from "@/components/BrandLogo";
import EmployeeNavLinks, { type EmployeeAlerts } from "@/components/EmployeeNavLinks";
import LogoutButton from "@/components/LogoutButton";
import { apiServerFetch, getStoredUsername } from "@/lib/api-server";

const NO_ALERTS: EmployeeAlerts = {
  new_matches: 0,
  new_owner_matches: 0,
  new_broker_matches: 0,
  new_requests: 0,
  new_properties: 0,
  new_owner_properties: 0,
  new_broker_properties: 0,
  new_inquiries: 0,
  new_customers: 0,
  failed_syncs: 0,
};

// The badges are a convenience, so a failure here must not take the page down.
async function getAlerts(): Promise<EmployeeAlerts> {
  try {
    return await apiServerFetch("/employee/alerts/");
  } catch {
    return NO_ALERTS;
  }
}

export default async function EmployeeNav() {
  const [username, alerts] = await Promise.all([getStoredUsername(), getAlerts()]);

  return (
    <aside className="bg-navy text-white lg:w-64 lg:shrink-0 lg:sticky lg:top-0 lg:h-screen flex flex-col gap-4 p-4 z-40">
      <BrandLogo href="/employee" onDark />
      <nav className="lg:flex-1 lg:overflow-y-auto min-w-0">
        <EmployeeNavLinks alerts={alerts} />
      </nav>
      <div className="flex lg:flex-col lg:items-stretch items-center justify-between gap-2 border-t border-white/10 pt-3 text-sm">
        <span className="text-slate-400 px-3 truncate">{username}</span>
        <div className="flex lg:flex-col items-center lg:items-stretch gap-1">
          <Link href="/" className="px-3 py-2 rounded-lg text-slate-300 hover:bg-white/5 hover:text-white transition">
            الموقع العام
          </Link>
          <LogoutButton className="px-3 py-2 rounded-lg text-right text-red-300 hover:bg-white/5 transition" />
        </div>
      </div>
    </aside>
  );
}
