"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

export default function CancelRequestButton({ requestId }: { requestId: number }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const cancel = async () => {
    if (!window.confirm("هل تريد إلغاء هذا الطلب؟")) return;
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

  return (
    <>
      <button
        type="button"
        onClick={cancel}
        disabled={busy}
        className="px-4 py-2 rounded-lg font-medium text-sm border border-line text-slate-500 hover:border-red-300 hover:text-red-600 transition disabled:opacity-60"
      >
        إلغاء الطلب
      </button>
      {failed && <span className="text-sm font-medium text-red-600">تعذر إلغاء الطلب</span>}
    </>
  );
}
