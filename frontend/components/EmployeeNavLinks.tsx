"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/employee", label: "لوحة التحكم" },
  { href: "/employee/requests", label: "الطلبات" },
  { href: "/employee/matches", label: "التوافقات الذكية" },
  { href: "/employee/properties", label: "العقارات" },
  { href: "/employee/inquiries", label: "الاستفسارات" },
  { href: "/employee/customers", label: "العملاء" },
  { href: "/employee/sync", label: "مزامنة البيانات" },
];

export default function EmployeeNavLinks({
  newMatches,
  failedSyncs,
}: {
  newMatches: number;
  failedSyncs: number;
}) {
  const pathname = usePathname();

  return (
    <div className="flex lg:flex-col gap-1 overflow-x-auto lg:overflow-visible">
      {LINKS.map((link) => {
        const active = link.href === "/employee" ? pathname === link.href : pathname.startsWith(link.href);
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
            {link.href === "/employee/matches" && newMatches > 0 && (
              <span
                className="bg-gold text-navy text-xs font-bold rounded-full px-2 py-0.5"
                title="توافقات جديدة خلال آخر 24 ساعة"
              >
                {newMatches.toLocaleString("en-US")}
              </span>
            )}
            {link.href === "/employee/sync" && failedSyncs > 0 && (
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
