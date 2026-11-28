"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

/** Cancelling asks once more in the card itself, in the site's own words and buttons. */
export default function CancelRequestButton({ requestId }: { requestId: number }) {
  const router = useRouter();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const cancel = async () => {
    setBusy(true);
    setFailed(false);
    try {
      const res = await fetch(`/api/account/requests/${requestId}`, { method: "DELETE" });
      if (res.ok) {
        router.refresh();
        return;
      }
      setFailed(true);
    } catch {
      setFailed(true);
    }
    setBusy(false);
  };

  if (!asking) {
    return (
      <button
        type="button"
        onClick={() => setAsking(true)}
        className="px-4 py-2 rounded-lg font-medium text-sm border border-line text-slate-500 hover:border-red-300 hover:text-danger transition"
      >
        إلغاء الطلب
      </button>
    );
  }

  return (
    <div role="group" aria-label="تأكيد إلغاء الطلب" className="flex items-center gap-2 flex-wrap">
      <span className="text-sm text-slate-700">سيُلغى الطلب ولن يظهر في طلباتك. هل تريد إلغاءه؟</span>
      <button type="button" onClick={cancel} disabled={busy} className="btn btn-danger btn-sm">
        {busy ? "جارِ الإلغاء..." : "نعم، ألغِ الطلب"}
      </button>
      <button type="button" onClick={() => setAsking(false)} disabled={busy} className="btn btn-outline btn-sm">
        تراجع
      </button>
      {failed && (
        <span role="alert" className="text-sm font-medium text-danger">
          تعذر إلغاء الطلب، حاول مرة أخرى.
        </span>
      )}
    </div>
  );
}
