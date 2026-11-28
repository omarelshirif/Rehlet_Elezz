"use client";

// The last resort, for a failure outside the visitors' pages and the staff panel, which have
// their own. Whoever lands here may be a visitor, so it gives no instructions about the platform.
export default function ErrorPage({ retry }: { error: Error & { digest?: string }; retry: () => void }) {
  return (
    <main className="flex-1 flex items-center justify-center px-4 py-20 text-center">
      <div>
        <h1 className="page-title mb-2">حدث خطأ غير متوقع</h1>
        <p className="text-slate-500 font-normal mb-6">
          تعذّر تحميل الصفحة. حاول مرة أخرى بعد قليل.
        </p>
        <button
          type="button"
          // retry asks the server for the page again; reset would only redraw the same failure.
          onClick={() => retry()}
          className="btn btn-primary"
        >
          إعادة المحاولة
        </button>
      </div>
    </main>
  );
}
