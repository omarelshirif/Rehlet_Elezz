"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import Link, { useLinkStatus } from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Spinner } from "@/components/PendingMark";
import type { EmployeeAlerts } from "@/lib/api-server";

type CountName = Exclude<keyof EmployeeAlerts, "failed_syncs">;

interface NavLink {
  href: string;
  label: string;
  /** The gold badge: how much work is waiting on this page. It is a link of its own, to the
   * list narrowed to exactly what it counts; the row's name opens the whole list. */
  badge?: { count: CountName; title: string; href: string };
}

// What every waiting count is a count of (listings/api/views.py: EmployeeAlertsAPIView).
const WAITING = "phone=yes&sent=no";
const WAITING_TITLE = "طلبات لعملاء لهم رقم جوال ولم يُرسل لهم أي عقار بعد";

const LINKS: readonly NavLink[] = [
  { href: "/employee", label: "لوحة التحكم" },
  { href: "/employee/requests", label: "الطلبات" },
  {
    href: "/employee/matches",
    label: "التوافقات الذكية",
    badge: { count: "waiting_requests", title: WAITING_TITLE, href: `/employee/matches?${WAITING}` },
  },
  {
    href: "/employee/owner-matches",
    label: "توافقات الملاك",
    badge: {
      count: "waiting_owner_requests",
      title: `${WAITING_TITLE} من عقارات الملاك`,
      href: `/employee/owner-matches?${WAITING}`,
    },
  },
  {
    href: "/employee/broker-matches",
    label: "توافقات الوسطاء",
    badge: {
      count: "waiting_broker_requests",
      title: `${WAITING_TITLE} من عقارات الوسطاء`,
      href: `/employee/broker-matches?${WAITING}`,
    },
  },
  { href: "/employee/properties", label: "العقارات" },
  { href: "/employee/owner-properties", label: "عقارات الملاك" },
  { href: "/employee/broker-properties", label: "عقارات الوسطاء" },
  {
    href: "/employee/inquiries",
    label: "الاستفسارات",
    badge: {
      count: "waiting_inquiries",
      title: "استفسارات من زوار الموقع لم يُرَد عليها بعد",
      href: "/employee/inquiries?status=new",
    },
  },
  { href: "/employee/customers", label: "العملاء" },
  { href: "/employee/valuation", label: "تقييم العقارات" },
  { href: "/employee/sync", label: "مزامنة البيانات" },
];

const ALERTS_REFRESH_MS = 60_000;
// A request's matches open under /employee/matches whichever list they were opened from;
// ?kind= says which, so the list the employee came from stays lit.
const MATCH_LIST_OF_KIND: Readonly<Record<string, string>> = {
  owner: "/employee/owner-matches",
  broker: "/employee/broker-matches",
};

function activeHref(pathname: string, kind: string | null): string {
  if (pathname.startsWith("/employee/matches/") && kind && MATCH_LIST_OF_KIND[kind]) {
    return MATCH_LIST_OF_KIND[kind];
  }
  const match = LINKS.find((link) =>
    link.href === "/employee" ? pathname === link.href : pathname === link.href || pathname.startsWith(`${link.href}/`)
  );
  return match?.href ?? "";
}

/** A spinner on the link that was pressed, until its page arrives. Always there and only
 * faded in, so the row keeps its width. */
function LinkPending() {
  const { pending } = useLinkStatus();
  return (
    <span aria-hidden className={`inline-flex transition-opacity ${pending ? "opacity-100 delay-100" : "opacity-0"}`}>
      <Spinner />
    </span>
  );
}

/** The numbers as the server sent them with the page, read again on every move between pages
 * and once a minute: the layout that holds the menu is not rendered again on navigation. */
function useLiveAlerts(initial: EmployeeAlerts, pathname: string): EmployeeAlerts {
  const [alerts, setAlerts] = useState(initial);
  const arrivedWithPage = useRef(true);

  useEffect(() => {
    let cancelled = false;
    // The first page already carries fresh numbers; every later page asks for them.
    const askNow = !arrivedWithPage.current;
    arrivedWithPage.current = false;
    const load = async () => {
      try {
        const res = await fetch("/api/employee/alerts");
        if (!res.ok) return;
        const data = (await res.json()) as EmployeeAlerts;
        if (!cancelled) setAlerts(data);
      } catch {
        // The badges keep their last numbers until the next read.
      }
    };
    const first = askNow ? setTimeout(load, 0) : undefined;
    const timer = setInterval(load, ALERTS_REFRESH_MS);
    return () => {
      cancelled = true;
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [pathname]);

  return alerts;
}

interface Props {
  alerts: EmployeeAlerts;
  /** The logo, beside the menu button on a phone. */
  brand: ReactNode;
  /** Who is signed in and the way out, under the links. */
  footer: ReactNode;
}

export default function EmployeeNavLinks({ alerts: initialAlerts, brand, footer }: Props) {
  const pathname = usePathname();
  const kind = useSearchParams().get("kind");
  const alerts = useLiveAlerts(initialAlerts, pathname);
  // On a phone the twelve links fold under one button, so the page itself starts on the first screen.
  const [open, setOpen] = useState(false);
  const current = activeHref(pathname, kind);
  const currentLabel = LINKS.find((link) => link.href === current)?.label;

  return (
    <div className="flex flex-col gap-3 p-4 lg:h-full lg:gap-4">
      <div className="flex items-center justify-between gap-3">
        {brand}
        <button
          type="button"
          onClick={() => setOpen((value) => !value)}
          aria-expanded={open}
          aria-controls="employee-menu"
          className="flex min-w-0 items-center gap-2 rounded-lg border border-white/20 px-3 py-2 text-sm font-medium text-white hover:bg-white/5 lg:hidden"
        >
          <span className="truncate">{open ? "إغلاق القائمة" : (currentLabel ?? "القائمة")}</span>
          <svg viewBox="0 0 16 16" aria-hidden className="size-4 shrink-0">
            <path d="M2 4h12M2 8h12M2 12h12" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
        </button>
      </div>

      <div id="employee-menu" className={`${open ? "flex" : "hidden"} min-h-0 flex-col gap-3 lg:flex lg:flex-1 lg:gap-4`}>
        <nav aria-label="أقسام لوحة الموظف" className="min-w-0 lg:flex-1 lg:overflow-y-auto">
          <ul className="flex flex-col gap-1">
            {LINKS.map((link) => {
              const active = link.href === current;
              const count = link.badge ? (alerts[link.badge.count] ?? 0) : 0;
              return (
                <li
                  key={link.href}
                  className={`flex items-center rounded-lg transition ${active ? "bg-white/10" : "hover:bg-white/5"}`}
                >
                  <Link
                    href={link.href}
                    aria-current={active ? "page" : undefined}
                    onClick={() => setOpen(false)}
                    className={`flex min-w-0 flex-1 items-center justify-between gap-2 rounded-lg px-3 py-2.5 text-sm whitespace-nowrap transition lg:py-2 ${
                      active ? "font-medium text-white" : "text-slate-300 hover:text-white"
                    }`}
                  >
                    <span className="flex items-center gap-2">
                      {link.label}
                      <LinkPending />
                    </span>
                    {link.href === "/employee/sync" && alerts.failed_syncs > 0 && (
                      <span className="badge badge-danger-solid" title="فشلت إحدى مهام السحب، افتح الصفحة لمعرفة السبب">
                        !
                      </span>
                    )}
                  </Link>
                  {link.badge && count > 0 && (
                    <Link
                      href={link.badge.href}
                      title={`${link.badge.title}. اضغط الرقم لفتحها وحدها`}
                      aria-label={`${count.toLocaleString("en-US")}: ${link.badge.title}`}
                      onClick={() => setOpen(false)}
                      className="badge badge-gold me-2 shrink-0 hover:opacity-90"
                    >
                      {count.toLocaleString("en-US")}
                    </Link>
                  )}
                </li>
              );
            })}
          </ul>
        </nav>
        {footer}
      </div>
    </div>
  );
}
