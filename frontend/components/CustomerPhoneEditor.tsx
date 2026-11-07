"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

interface Props {
  customerId: number;
  initialPhone: string | null;
}

/** DealApp hides customer numbers, so an employee who gets one there can save it here. */
export default function CustomerPhoneEditor({ customerId, initialPhone }: Props) {
  const router = useRouter();
  const [phone, setPhone] = useState(initialPhone);
  const [draft, setDraft] = useState(initialPhone ?? "");
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      const res = await fetch(`/api/employee/customers/${customerId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone: draft }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        setError(data?.phone?.[0] || "تعذر حفظ الرقم");
        return;
      }
      setPhone(data.phone);
      setDraft(data.phone ?? "");
      setEditing(false);
      // The page's WhatsApp buttons depend on the number.
      router.refresh();
    } catch {
      setError("تعذر الاتصال بالخادم");
    } finally {
      setSaving(false);
    }
  };

  if (!editing) {
    return (
      <span className="inline-flex items-center gap-2">
        <span dir="ltr">{phone || "الرقم غير متاح"}</span>
        <button
          type="button"
          onClick={() => setEditing(true)}
          className="text-xs font-medium text-navy underline"
        >
          {phone ? "تعديل" : "إضافة رقم"}
        </button>
      </span>
    );
  }

  return (
    <form onSubmit={save} className="inline-flex flex-col gap-1">
      <span className="inline-flex items-center gap-2">
        <input
          type="tel"
          dir="ltr"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="05XXXXXXXX"
          className="border border-line rounded-lg px-2 py-1 w-36"
        />
        <button type="submit" disabled={saving} className="text-xs font-bold text-navy underline disabled:opacity-50">
          حفظ
        </button>
        <button type="button" onClick={() => setEditing(false)} className="text-xs font-medium text-slate-500">
          إلغاء
        </button>
      </span>
      {error && <span className="text-red-600 text-xs font-medium">{error}</span>}
    </form>
  );
}
