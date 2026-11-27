"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

interface Props {
  customerId: number;
  initialName: string;
}

/** The customer's name on their page; the one it replaces stays listed among their other names. */
export default function CustomerNameEditor({ customerId, initialName }: Props) {
  const router = useRouter();
  const [draft, setDraft] = useState(initialName);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const name = draft.trim();
    if (!name) {
      setError("اكتب اسم العميل");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const res = await fetch(`/api/employee/customers/${customerId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      });
      if (!res.ok) {
        setError("تعذر حفظ الاسم");
        return;
      }
      setEditing(false);
      router.refresh();
    } catch {
      setError("تعذر الاتصال بالخادم");
    } finally {
      setSaving(false);
    }
  };

  if (!editing) {
    return (
      <span className="inline-flex items-baseline gap-3 flex-wrap">
        <span>{initialName}</span>
        <button
          type="button"
          onClick={() => {
            setDraft(initialName);
            setEditing(true);
          }}
          className="text-xs font-medium text-navy underline"
        >
          تعديل الاسم
        </button>
      </span>
    );
  }

  return (
    <form onSubmit={save} className="inline-flex flex-col gap-1">
      <span className="inline-flex items-center gap-2 flex-wrap">
        <input
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          maxLength={200}
          aria-label="اسم العميل"
          className="border border-line rounded-lg px-3 py-1 text-lg font-bold w-64 max-w-full"
        />
        <button type="submit" disabled={saving} className="text-sm font-bold text-navy underline disabled:opacity-50">
          حفظ
        </button>
        <button type="button" onClick={() => setEditing(false)} className="text-sm font-medium text-slate-500">
          إلغاء
        </button>
      </span>
      {error && <span className="text-red-600 text-xs font-medium">{error}</span>}
    </form>
  );
}
