import Link from "next/link";

/** A listing that ended or was taken down: most visitors get here from an old link, and what
 * they wanted was a home, so they are shown where to find one. */
export default function PropertyNotFound() {
  return (
    <div className="container mx-auto px-4 py-20 text-center">
      <h1 className="page-title mb-2">هذا العقار لم يعد متاحًا</h1>
      <p className="text-slate-500 font-normal mb-6 max-w-lg mx-auto">
        انتهى هذا الإعلان أو أُزيل. يمكنك تصفّح العقارات المتاحة الآن، أو إخبارنا بما تبحث عنه
        لنرشّح لك ما يناسبك.
      </p>
      <div className="flex flex-wrap items-center justify-center gap-3">
        <Link href="/" className="btn btn-primary">
          تصفّح العقارات المتاحة
        </Link>
        <Link href="/request" className="btn btn-accent">
          قدّم طلبك العقاري
        </Link>
      </div>
    </div>
  );
}
