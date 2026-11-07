"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

export default function RestoreButton({ endpoint }: { endpoint: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const restore = async () => {
    setBusy(true);
    setFailed(false);
    try {
      const res = await fetch(endpoint, { method: "POST" });
      if (!res.ok) throw new Error(`status ${res.status}`);
      router.refresh();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <span className="inline-flex items-center gap-2">
      <button
        type="button"
        onClick={restore}
        disabled={busy}
        className="px-3 py-1.5 rounded-lg text-sm font-medium bg-navy text-white hover:bg-slate-800 transition disabled:opacity-50"
      >
        {busy ? "جارِ الإرجاع..." : "إرجاع"}
      </button>
      {failed && <span className="text-red-600 text-xs font-medium">تعذر الإرجاع</span>}
    </span>
  );
}
