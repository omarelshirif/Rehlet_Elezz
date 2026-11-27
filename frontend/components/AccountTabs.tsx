"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/account", label: "المفضلة" },
  { href: "/account/requests", label: "طلباتي" },
  { href: "/account/inquiries", label: "استفساراتي" },
  { href: "/account/password", label: "كلمة المرور" },
];

export default function AccountTabs() {
  const pathname = usePathname();

  return (
    <div className="flex gap-2 flex-wrap mb-8 border-b border-line pb-4">
      {TABS.map((tab) => {
        const active =
          tab.href === "/account" ? pathname === tab.href : pathname.startsWith(tab.href);
        return (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={active ? "page" : undefined}
            className={`tab ${active ? "is-on" : ""}`}
          >
            {tab.label}
          </Link>
        );
      })}
    </div>
  );
}
