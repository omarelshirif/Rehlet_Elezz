import { Suspense } from "react";
import Link from "next/link";
import PlatformLogo from "@/components/PlatformLogo";
import EmployeeNavLinks from "@/components/EmployeeNavLinks";
import LogoutButton from "@/components/LogoutButton";
import { getEmployeeAlerts, getStoredUsername } from "@/lib/api-server";

export default async function EmployeeNav() {
  const [username, alerts] = await Promise.all([getStoredUsername(), getEmployeeAlerts()]);

  return (
    <aside className="z-40 bg-navy text-white lg:sticky lg:top-0 lg:h-screen lg:w-64 lg:shrink-0">
      {/* The links read the address to light the current one, which waits for the request. */}
      <Suspense fallback={null}>
        <EmployeeNavLinks
          alerts={alerts}
          brand={<PlatformLogo href="/employee" onDark />}
          footer={
            <div className="flex items-center justify-between gap-2 border-t border-white/10 pt-3 text-sm lg:flex-col lg:items-stretch">
              <span className="truncate px-3 text-slate-400">{username}</span>
              <div className="flex items-center gap-1 lg:flex-col lg:items-stretch">
                <Link href="/" className="rounded-lg px-3 py-2 text-slate-300 transition hover:bg-white/5 hover:text-white">
                  الموقع العام
                </Link>
                <LogoutButton className="rounded-lg px-3 py-2 text-start text-red-300 transition hover:bg-white/5" />
              </div>
            </div>
          }
        />
      </Suspense>
    </aside>
  );
}
