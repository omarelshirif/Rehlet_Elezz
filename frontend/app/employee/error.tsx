"use client";

import Link from "next/link";

/** A staff page that failed to load: the menu stays, and the page can be asked for again. */
export default function EmployeeError({ retry }: { error: Error & { digest?: string }; retry: () => void }) {
  return (
    <div className="container mx-auto px-4 py-20 text-center">
      <h1 className="page-title mb-2">تعذر تحميل الصفحة</h1>
      <p className="mb-6 text-slate-500">
        تأكد أن نافذة المنصة ما زالت تعمل على هذا الجهاز، ثم أعد المحاولة.
      </p>
      <div className="flex flex-wrap items-center justify-center gap-3">
        <button type="button" onClick={() => retry()} className="btn btn-primary">
          إعادة المحاولة
        </button>
        <Link href="/employee" className="btn btn-outline">
          لوحة التحكم
        </Link>
      </div>
    </div>
  );
}
