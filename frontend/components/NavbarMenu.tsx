"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import LogoutButton from "@/components/LogoutButton";

interface Props {
  /** The signed-in user's name, or null for a visitor. */
  username: string | null;
  isStaff: boolean;
}

// A full-width row to tap inside the phone's menu, plain text in the bar from md up.
const ROW = "block rounded-lg px-3 py-2.5 text-sm transition md:p-0";
const OFF = `${ROW} font-medium text-slate-600 hover:text-navy max-md:hover:bg-slate-50`;
const ON = `${ROW} font-semibold text-navy max-md:bg-slate-100 md:underline md:decoration-gold md:decoration-2 md:underline-offset-8`;

/** The site's links. On a phone only the request button and a menu button show, and the links
 * open under the bar; from md up everything sits in the bar in the order it always had. */
export default function NavbarMenu({ username, isStaff }: Props) {
  const pathname = usePathname();
  const source = useSearchParams().get("source");
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  const link = (href: string, label: string, current: boolean) => (
    <Link href={href} aria-current={current ? "page" : undefined} className={current ? ON : OFF}>
      {label}
    </Link>
  );
  const onList = pathname === "/";
  const ownSource = source === "agency" || source === "customers";

  return (
    <div className="flex items-center gap-3 md:gap-5">
      {/* From md up this box draws nothing itself, so its links line up in the bar around the
          request button: the order below is the order on screen. Any click inside is a choice
          made, which closes the phone's menu. */}
      <div
        id="site-menu"
        onClick={() => setOpen(false)}
        className={`${open ? "flex" : "hidden"} absolute inset-x-0 top-full flex-col gap-1 border-b border-line bg-white p-4 shadow-md md:contents`}
      >
        {link("/", "العقارات", onList && !ownSource)}
        {link("/?source=agency", "عقاراتنا", onList && source === "agency")}
        {link("/?source=customers", "عقارات العملاء", onList && source === "customers")}

        <span className="hidden h-6 w-px bg-line md:order-2 md:block" aria-hidden="true" />

        <div className="flex flex-col gap-1 max-md:mt-1 max-md:border-t max-md:border-line max-md:pt-2 md:order-3 md:flex-row md:items-center md:gap-4">
          {username === null ? (
            <>
              {link("/login", "تسجيل الدخول", pathname === "/login")}
              <Link href="/register" className="btn btn-outline btn-sm">
                إنشاء حساب
              </Link>
            </>
          ) : (
            <>
              <span className="px-3 py-1 text-sm text-slate-500 md:p-0">{username}</span>
              {link("/account", "حسابي", pathname.startsWith("/account"))}
              {isStaff && link("/employee", "لوحة التحكم", false)}
              <LogoutButton className={`${ROW} text-start font-medium text-danger hover:text-red-700 disabled:opacity-50 max-md:hover:bg-red-50`} />
            </>
          )}
        </div>
      </div>

      <Link
        href="/request"
        aria-current={pathname === "/request" ? "page" : undefined}
        className="btn btn-accent btn-sm md:order-1"
      >
        قدّم طلبك
      </Link>

      <button
        type="button"
        aria-expanded={open}
        aria-controls="site-menu"
        aria-label={open ? "إغلاق القائمة" : "فتح القائمة"}
        onClick={() => setOpen((now) => !now)}
        className="flex size-10 items-center justify-center rounded-lg border border-line text-navy md:hidden"
      >
        <svg viewBox="0 0 20 20" aria-hidden="true" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
          {open ? <path d="M5 5l10 10M15 5 5 15" /> : <path d="M3 5.5h14M3 10h14M3 14.5h14" />}
        </svg>
      </button>
    </div>
  );
}
