import Link from "next/link";
import { cookies } from "next/headers";
import BrandLogo from "@/components/BrandLogo";
import LogoutButton from "@/components/LogoutButton";
import { hasSessionCookies, getStoredUsername } from "@/lib/api-server";

const LINK = "text-sm font-medium text-slate-600 hover:text-navy transition";

export default async function Navbar() {
  const loggedIn = await hasSessionCookies();
  const username = await getStoredUsername();
  const cookieStore = await cookies();
  const isStaff = cookieStore.get("is_staff")?.value === "true";

  return (
    <nav className="bg-white border-b border-line md:sticky md:top-0 z-50">
      <div className="container mx-auto px-4 py-3 flex justify-between items-center flex-wrap gap-x-8 gap-y-3">
        <BrandLogo />

        <div className="flex items-center gap-5 flex-wrap">
          <Link href="/" className={LINK}>
            العقارات
          </Link>
          <Link href="/?source=agency" className={LINK}>
            عقاراتنا
          </Link>
          <Link href="/?source=customers" className={LINK}>
            عقارات العملاء
          </Link>
          <Link
            href="/request"
            className="px-4 py-2 rounded-lg text-sm font-bold bg-gold text-navy hover:brightness-95 transition"
          >
            قدّم طلبك
          </Link>

          <span className="hidden md:block w-px h-6 bg-line" aria-hidden="true" />

          {!loggedIn ? (
            <div className="flex items-center gap-4">
              <Link href="/login" className={LINK}>
                تسجيل الدخول
              </Link>
              <Link
                href="/register"
                className="px-4 py-2 rounded-lg text-sm font-medium border border-line text-navy hover:bg-slate-50 transition"
              >
                إنشاء حساب
              </Link>
            </div>
          ) : (
            <div className="flex items-center gap-4 flex-wrap">
              <span className="text-sm text-slate-500">{username}</span>
              <Link href="/account" className={LINK}>
                حسابي
              </Link>
              {isStaff && (
                <Link href="/employee" className={LINK}>
                  لوحة التحكم
                </Link>
              )}
              <LogoutButton />
            </div>
          )}
        </div>
      </div>
    </nav>
  );
}
