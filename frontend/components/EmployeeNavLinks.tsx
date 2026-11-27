"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export interface EmployeeAlerts {
  new_matches: number;
  new_owner_matches: number;
  new_broker_matches: number;
  new_requests: number;
  new_properties: number;
  new_owner_properties: number;
  new_broker_properties: number;
  new_inquiries: number;
  new_customers: number;
  failed_syncs: number;
}

type CountName = Exclude<keyof EmployeeAlerts, "failed_syncs">;

interface NavLink {
  href: string;
  label: string;
  /** The gold badge: how many new things are waiting on this page. */
  badge?: { count: CountName; title: string };
}

const LINKS: readonly NavLink[] = [
  { href: "/employee", label: "لوحة التحكم" },
  {
    href: "/employee/requests",
    label: "الطلبات",
    badge: { count: "new_requests", title: "طلبات جديدة خلال آخر 24 ساعة" },
  },
  {
    href: "/employee/matches",
    label: "التوافقات الذكية",
    badge: { count: "new_matches", title: "توافقات جديدة خلال آخر 24 ساعة" },
  },
  {
    href: "/employee/owner-matches",
    label: "توافقات الملاك",
    badge: { count: "new_owner_matches", title: "توافقات جديدة مع عقارات الملاك خلال آخر 24 ساعة" },
  },
  {
    href: "/employee/broker-matches",
    label: "توافقات الوسطاء",
    badge: { count: "new_broker_matches", title: "توافقات جديدة مع عقارات الوسطاء خلال آخر 24 ساعة" },
  },
  {
    href: "/employee/properties",
    label: "العقارات",
    badge: { count: "new_properties", title: "عقارات جديدة خلال آخر 24 ساعة" },
  },
  {
    href: "/employee/owner-properties",
    label: "عقارات الملاك",
    badge: { count: "new_owner_properties", title: "عقارات ملاك جديدة خلال آخر 24 ساعة" },
  },
  {
    href: "/employee/broker-properties",
    label: "عقارات الوسطاء",
    badge: { count: "new_broker_properties", title: "عقارات وسطاء جديدة خلال آخر 24 ساعة" },
  },
  {
    href: "/employee/inquiries",
    label: "الاستفسارات",
    badge: { count: "new_inquiries", title: "استفسارات جديدة لسه محدش رد عليها" },
  },
  {
    href: "/employee/customers",
    label: "العملاء",
    badge: { count: "new_customers", title: "عملاء جدد خلال آخر 24 ساعة" },
  },
  { href: "/employee/valuation", label: "تقييم العقارات" },
  { href: "/employee/sync", label: "مزامنة البيانات" },
];

export default function EmployeeNavLinks({ alerts }: { alerts: EmployeeAlerts }) {
  const pathname = usePathname();

  return (
    <div className="flex lg:flex-col gap-1 overflow-x-auto lg:overflow-visible">
      {LINKS.map((link) => {
        const active = link.href === "/employee" ? pathname === link.href : pathname.startsWith(link.href);
        const count = link.badge ? alerts[link.badge.count] : 0;
        return (
          <Link
            key={link.href}
            href={link.href}
            aria-current={active ? "page" : undefined}
            className={`flex items-center justify-between gap-2 whitespace-nowrap px-3 py-2.5 rounded-lg text-sm transition ${
              active ? "bg-white/10 text-white font-medium" : "text-slate-300 hover:bg-white/5 hover:text-white"
            }`}
          >
            {link.label}
            {link.badge && count > 0 && (
              <span className="bg-gold text-navy text-xs font-bold rounded-full px-2 py-0.5" title={link.badge.title}>
                {count.toLocaleString("en-US")}
              </span>
            )}
            {link.href === "/employee/sync" && alerts.failed_syncs > 0 && (
              <span
                className="bg-red-600 text-white text-xs font-bold rounded-full px-2 py-0.5"
                title="فيه مهمة سحب فشلت، افتح الصفحة لمعرفة السبب"
              >
                !
              </span>
            )}
          </Link>
        );
      })}
    </div>
  );
}
