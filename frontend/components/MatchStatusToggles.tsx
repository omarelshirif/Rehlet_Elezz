"use client";

import { useState } from "react";

const TOGGLES = [
  { field: "is_handled", label: "تم التواصل" },
  { field: "is_sent_to_customer", label: "تم الإرسال للعميل" },
] as const;

type ToggleField = (typeof TOGGLES)[number]["field"];

interface Props {
  matchId: number;
  isHandled: boolean;
  isSentToCustomer: boolean;
  sentAt?: string | null;
  sentByName?: string | null;
}

const SENT_TIME = new Intl.DateTimeFormat("ar-EG-u-nu-latn", {
  day: "numeric",
  month: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

export default function MatchStatusToggles({ matchId, isHandled, isSentToCustomer, sentAt, sentByName }: Props) {
  const [values, setValues] = useState<Record<ToggleField, boolean>>({
    is_handled: isHandled,
    is_sent_to_customer: isSentToCustomer,
  });
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  const toggle = async (field: ToggleField) => {
    const next = !values[field];
    setValues((prev) => ({ ...prev, [field]: next }));
    setSaving(true);
    setFailed(false);
    try {
      const res = await fetch(`/api/employee/matches/${matchId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ [field]: next }),
      });
      if (!res.ok) throw new Error(`status ${res.status}`);
    } catch {
      setValues((prev) => ({ ...prev, [field]: !next }));
      setFailed(true);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex flex-col gap-1">
      <div className="flex flex-wrap gap-2">
        {TOGGLES.map(({ field, label }) => (
          <button
            key={field}
            type="button"
            aria-pressed={values[field]}
            disabled={saving}
            onClick={() => toggle(field)}
            className={`text-xs font-medium rounded-full px-3 py-1 border transition disabled:opacity-50 ${
              values[field]
                ? "bg-emerald-50 border-emerald-200 text-emerald-700"
                : "bg-white border-line text-slate-500 hover:bg-slate-50"
            }`}
          >
            {values[field] ? `✓ ${label}` : label}
          </button>
        ))}
      </div>
      {values.is_sent_to_customer && sentAt && (
        <p className="text-xs font-normal text-slate-500">
          {SENT_TIME.format(new Date(sentAt))}
          {sentByName ? ` · ${sentByName}` : ""}
        </p>
      )}
      {failed && <p className="text-red-600 text-xs font-medium">تعذر الحفظ، حاول مرة أخرى</p>}
    </div>
  );
}
