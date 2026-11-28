import Link from "next/link";

/** An address of the visitors' site that leads nowhere. Shown inside the site's bar and footer,
 * with the two things a lost visitor can do next. */
export default function PublicNotFound() {
  return (
    <div className="container mx-auto px-4 py-20 text-center">
      <p className="text-5xl font-bold text-navy mb-3">404</p>
      <h1 className="page-title mb-2">الصفحة غير موجودة</h1>
      <p className="text-slate-500 font-normal mb-6">
        ربما تغيّر رابط الصفحة أو كُتب العنوان بشكل غير صحيح.
      </p>
      <div className="flex flex-wrap items-center justify-center gap-3">
        <Link href="/" className="btn btn-primary">
          تصفّح العقارات
        </Link>
        <Link href="/request" className="btn btn-accent">
          قدّم طلبك العقاري
        </Link>
      </div>
    </div>
  );
}
