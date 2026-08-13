import Link from "next/link";
import { hasSessionCookies, getStoredUsername } from "@/lib/api-server";
import { cookies } from "next/headers";
import LogoutButton from "@/components/LogoutButton";

export default async function Navbar() {
  const loggedIn = await hasSessionCookies();
  const username = await getStoredUsername();
  const cookieStore = await cookies();
  const isStaff = cookieStore.get("is_staff")?.value === "true";

  return (
    <nav className="bg-navy shadow-xl border-b-2 border-gold sticky top-0 z-50">
      <div className="container mx-auto px-4 py-4 flex justify-between items-center flex-wrap gap-3">
        <Link href="/" className="flex items-center gap-2">
          <span className="text-2xl font-black text-white tracking-tighter">
            رحلة العز <span className="text-gold">العقارية</span>
          </span>
        </Link>

        <div className="flex items-center gap-3 md:gap-6 flex-wrap">
          <Link href="/" className="text-white hover:text-gold font-bold transition">
            الرئيسية
          </Link>
          <Link
            href="/?source=customers"
            className="text-white hover:text-gold font-bold transition"
          >
            عقارات العملاء
          </Link>
          <Link
            href="/request"
            className="bg-[#eab308] text-[#0f172a] px-6 py-2.5 rounded-xl font-black hover:bg-[#d9a706] transition-all text-center shadow-md shadow-yellow-600/10 border-b-2 border-yellow-600/20"
          >
            قدم طلب عقاري
          </Link>

          <div className="flex items-center gap-4 text-white border-r border-slate-700 pr-6 mr-2">
            {!loggedIn ? (
              <>
                <Link
                  href="/login"
                  className="px-4 py-2 bg-[#eab308] text-[#0f172a] rounded-xl font-bold text-sm"
                >
                  تسجيل الدخول
                </Link>
                <Link
                  href="/register"
                  className="px-4 py-2 border-2 border-[#eab308] text-[#eab308] rounded-xl font-bold text-sm"
                >
                  إنشاء حساب
                </Link>
              </>
            ) : (
              <>
                <span className="font-bold text-slate-300 text-sm">
                  مرحباً، {username}
                </span>
                {isStaff && (
                  <Link
                    href="/employee"
                    className="px-4 py-2 bg-[#eab308] text-[#0f172a] rounded-xl font-black shadow-lg text-sm"
                  >
                    لوحة التحكم
                  </Link>
                )}
                <LogoutButton />
              </>
            )}
          </div>
        </div>
      </div>
    </nav>
  );
}
