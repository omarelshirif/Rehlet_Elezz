"use client";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <main className="flex-1 flex items-center justify-center px-4 py-20 text-center">
      <div>
        <h1 className="page-title mb-2">حدث خطأ غير متوقع</h1>
        <p className="text-slate-500 font-normal mb-6">
          تأكد أن المنصة تعمل، ثم حاول مرة أخرى.
        </p>
        <button
          type="button"
          onClick={reset}
          className="btn btn-primary"
        >
          إعادة المحاولة
        </button>
      </div>
    </main>
  );
}
