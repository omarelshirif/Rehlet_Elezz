"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

interface Props {
  requestId: number;
  /** A request added here by hand is gone for good; a synced one can be brought back. */
  permanent: boolean;
  /** Where to go once it's deleted; the page is refreshed in place when left out. */
  afterDelete?: string;
  className?: string;
  /** The button's words; a table row has room only for the short form. */
  label?: string;
}

/** Deletes a request after asking, from any page that lists or shows it. */
export default function DeleteRequestButton({
  requestId,
  permanent,
  afterDelete,
  // Padded, so the press lands on it and not on the link beside it.
  className = "rounded-lg px-2.5 py-1.5 text-xs font-medium whitespace-nowrap text-red-600 hover:bg-red-50",
  label = "حذف الطلب",
}: Props) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const remove = async () => {
    const question = permanent
      ? "هل تريد حذف هذا الطلب؟ هذا طلب مضاف يدويًا: سيُحذف نهائيًا مع توافقاته وسجل ما أُرسل للعميل، ولا يمكن إرجاعه."
      : "هل تريد حذف هذا الطلب؟ سيُخفى من الطلبات ومن التوافقات، ويمكن إرجاعه من تبويب «المحذوفة» في صفحة الطلبات.";
    if (!window.confirm(question)) return;
    setBusy(true);
    setFailed(false);
    try {
      const res = await fetch(`/api/employee/requests/${requestId}`, { method: "DELETE" });
      if (!res.ok) throw new Error(`status ${res.status}`);
      if (afterDelete) router.push(afterDelete);
      router.refresh();
    } catch {
      setFailed(true);
      setBusy(false);
    }
  };

  return (
    <span className="inline-flex items-center gap-2">
      <button type="button" onClick={remove} disabled={busy} className={`${className} disabled:opacity-50`}>
        {busy ? "جارِ الحذف..." : label}
      </button>
      {failed && <span className="text-red-600 text-xs font-medium">تعذر الحذف</span>}
    </span>
  );
}
