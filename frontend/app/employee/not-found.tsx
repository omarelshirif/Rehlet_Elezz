import Link from "next/link";

/** A request, listing or customer that is gone: the menu stays, and the way back is into the panel. */
export default function EmployeeNotFound() {
  return (
    <div className="container mx-auto px-4 py-20 text-center">
      <h1 className="page-title mb-2">الصفحة غير موجودة</h1>
      <p className="mb-6 text-slate-500">
        ربما حُذف هذا الطلب أو العقار أو العميل، أو تغيّر رابط الصفحة.
      </p>
      <Link href="/employee" className="btn btn-primary">
        العودة للوحة التحكم
      </Link>
    </div>
  );
}
