"use client";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <main className="flex-1 flex items-center justify-center px-4 py-20 text-center">
      <div>
        <h1 className="text-2xl font-bold text-navy mb-2">حدث خطأ غير متوقع</h1>
        <p className="text-slate-500 font-normal mb-6">
          تأكد أن المنصة تعمل، ثم حاول مرة أخرى.
        </p>
        <button
          type="button"
          onClick={reset}
          className="px-6 py-2.5 rounded-lg font-bold bg-navy text-white hover:bg-slate-800 transition"
        >
          إعادة المحاولة
        </button>
      </div>
    </main>
  );
}
