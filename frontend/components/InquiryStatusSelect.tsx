"use client";

import { useState } from "react";
import { INQUIRY_STATUS_LABELS, type InquiryStatus } from "@/lib/types";

const STATUSES = Object.keys(INQUIRY_STATUS_LABELS) as InquiryStatus[];

interface Props {
  inquiryId: number;
  initialStatus: InquiryStatus;
}

export default function InquiryStatusSelect({ inquiryId, initialStatus }: Props) {
  const [status, setStatus] = useState(initialStatus);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  const handleChange = async (next: InquiryStatus) => {
    const previous = status;
    setStatus(next);
    setSaving(true);
    setFailed(false);
    try {
      const res = await fetch(`/api/employee/inquiries/${inquiryId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: next }),
      });
      if (!res.ok) throw new Error(`status ${res.status}`);
    } catch {
      setStatus(previous);
      setFailed(true);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <select
        aria-label="حالة الاستفسار"
        value={status}
        disabled={saving}
        onChange={(e) => handleChange(e.target.value as InquiryStatus)}
        className="border border-line rounded-lg px-2 py-1 font-medium bg-white disabled:opacity-50"
      >
        {STATUSES.map((value) => (
          <option key={value} value={value}>
            {INQUIRY_STATUS_LABELS[value]}
          </option>
        ))}
      </select>
      {failed && <p className="text-red-600 text-xs font-medium mt-1">تعذر الحفظ</p>}
    </div>
  );
}
