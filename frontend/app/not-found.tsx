import Link from "next/link";

export default function NotFound() {
  return (
    <main className="flex-1 flex items-center justify-center px-4 py-20 text-center">
      <div>
        <p className="text-5xl font-bold text-navy mb-3">404</p>
        <h1 className="page-title mb-2">الصفحة غير موجودة</h1>
        <p className="text-slate-500 font-normal mb-6">
          ربما انتهى هذا الإعلان أو تغيّر رابط الصفحة.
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
