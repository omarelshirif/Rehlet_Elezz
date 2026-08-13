import Link from "next/link";
import LogoutButton from "@/components/LogoutButton";
import { getStoredUsername } from "@/lib/api-server";

const links = [
  { href: "/employee", label: "لوحة التحكم" },
  { href: "/employee/requests", label: "الطلبات" },
  { href: "/employee/customers", label: "العملاء" },
  { href: "/employee/properties", label: "العقارات" },
  { href: "/employee/matches", label: "التوافقات الذكية" },
  { href: "/employee/sync", label: "مزامنة البيانات" },
];

export default async function EmployeeNav() {
  const username = await getStoredUsername();

  return (
    <nav className="bg-navy shadow-xl border-b-2 border-gold sticky top-0 z-50">
      <div className="container mx-auto px-4 py-4 flex justify-between items-center flex-wrap gap-3">
        <Link href="/employee" className="flex items-center gap-2">
          <span className="text-xl font-black text-white tracking-tighter">
            رحلة العز <span className="text-gold">لوحة التحكم</span>
          </span>
        </Link>

        <div className="flex items-center gap-4 md:gap-6 flex-wrap text-sm">
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className="text-white hover:text-gold font-bold transition"
            >
              {link.label}
            </Link>
          ))}
        </div>

        <div className="flex items-center gap-4 text-white">
          <Link
            href="/"
            className="text-slate-300 hover:text-gold font-bold text-sm transition"
          >
            الموقع العام
          </Link>
          <span className="font-bold text-slate-300 text-sm hidden sm:inline">
            مرحباً، {username}
          </span>
          <LogoutButton className="px-4 py-2 bg-red-500/10 text-red-400 rounded-xl font-bold hover:bg-red-500/20 transition text-sm" />
        </div>
      </div>
    </nav>
  );
}
