"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

/** Asks Haraj for a listing's advertiser number: the platform presses the listing's contact
 * button in its own signed-in Haraj window, so it is one listing per press. */
export default function PullAdvertiserPhoneButton({ propertyId }: { propertyId: number }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [phone, setPhone] = useState("");
  const [error, setError] = useState("");

  const pull = async () => {
    setBusy(true);
    setError("");
    try {
      const res = await fetch(`/api/employee/properties/${propertyId}/pull-phone`, { method: "POST" });
      const data: { phone?: string; detail?: string } = await res.json().catch(() => ({}));
      if (!res.ok || !data.phone) {
        setError(data.detail ?? "تعذر سحب الرقم");
        return;
      }
      setPhone(data.phone);
      router.refresh();
    } catch {
      setError("تعذر الاتصال بالخادم");
    } finally {
      setBusy(false);
    }
  };

  if (phone) {
    return (
      <span className="text-sm font-medium text-green-700">
        جوال المعلن: <span dir="ltr">{phone}</span>
      </span>
    );
  }

  return (
    <span className="inline-flex flex-col gap-1">
      <button
        type="button"
        onClick={pull}
        disabled={busy}
        className="px-4 py-2 rounded-lg font-bold bg-navy text-white hover:bg-slate-800 transition disabled:opacity-50"
      >
        {busy ? "جاري السحب من حراج..." : "اسحب الرقم من حراج"}
      </button>
      {error && <span className="max-w-xs text-xs font-medium text-red-600">{error}</span>}
    </span>
  );
}
