import Link from "next/link";

// The fallback for a "not found" raised outside the visitors' pages and the staff panel, which
// have their own inside their layouts.
export default function NotFound() {
  return (
    <main className="flex-1 flex items-center justify-center px-4 py-20 text-center">
      <div>
        <p className="text-5xl font-bold text-navy mb-3">404</p>
        <h1 className="page-title mb-2">الصفحة غير موجودة</h1>
        <p className="text-slate-500 font-normal mb-6">
          ربما تغيّر رابط الصفحة أو كُتب العنوان بشكل غير صحيح.
        </p>
        <Link
          href="/"
          className="btn btn-primary"
        >
          العودة للرئيسية
        </Link>
      </div>
    </main>
  );
}
