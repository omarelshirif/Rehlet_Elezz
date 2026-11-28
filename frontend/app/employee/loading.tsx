import { Spinner } from "@/components/PendingMark";

/** Shown in the page's place, beside the menu, from the press on a link until the page's data arrives. */
export default function EmployeeLoading() {
  return (
    <div className="container mx-auto px-4 py-10" role="status" aria-live="polite">
      <div className="flex items-center gap-3 text-slate-600">
        <Spinner className="text-navy" />
        <span className="font-medium">جارِ التحميل…</span>
      </div>
      <div aria-hidden className="mt-6 space-y-3">
        <div className="h-8 w-56 max-w-full animate-pulse rounded-lg bg-slate-200" />
        <div className="card h-40 animate-pulse" />
        <div className="card h-64 animate-pulse" />
      </div>
    </div>
  );
}
