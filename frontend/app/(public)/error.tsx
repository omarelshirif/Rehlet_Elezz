"use client";

import Link from "next/link";
import { BRAND_PHONE } from "@/lib/brand";

/** A visitor's page that failed to load. The bar and the footer stay, and the words are for
 * someone who can do nothing about the platform but try again or call. */
export default function PublicError({ retry }: { error: Error & { digest?: string }; retry: () => void }) {
  return (
    <div className="container mx-auto px-4 py-20 text-center">
      <h1 className="page-title mb-2">تعذّر تحميل الصفحة</h1>
      <p className="text-slate-500 font-normal mb-6">
        حدث خطأ من جهتنا، ونعتذر عنه. حاول مرة أخرى بعد قليل، أو اتصل بنا على{" "}
        <a href={`tel:${BRAND_PHONE}`} dir="ltr" className="font-medium text-navy underline">
          {BRAND_PHONE}
        </a>
        .
      </p>
      <div className="flex flex-wrap items-center justify-center gap-3">
        {/* retry asks the server for the page again; reset would only redraw the same failure. */}
        <button type="button" onClick={() => retry()} className="btn btn-primary">
          إعادة المحاولة
        </button>
        <Link href="/" className="btn btn-outline">
          العودة للرئيسية
        </Link>
      </div>
    </div>
  );
}
