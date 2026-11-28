"use client";

import { useState } from "react";
import FieldProblem from "@/components/FieldProblem";
import { digitsOnly, groupDigits } from "../_lib/format";
import type { RequestFormState } from "./request-form";

const LABEL = "block text-sm font-medium text-slate-600 mb-1";
// Past these the listings are too few for the number to help the search.
const LEAST = ["1", "2", "3", "4", "5", "6", "7"] as const;
const NOTE_LENGTH = 2000;

type ExtraField = "min_area" | "max_area" | "min_rooms" | "min_bathrooms" | "customer_note";

interface Props {
  form: RequestFormState;
  /** Django's refusal of a field, by the name it sends the field under. */
  problems: Readonly<Record<string, string>>;
  onChange: (field: ExtraField, value: string) => void;
}

/**
 * What narrows a request further, none of it needed to send one: the form stays as short as it
 * was, and whoever knows the area or the rooms they want opens this and says so.
 */
export default function RequestExtras({ form, problems, onChange }: Props) {
  const [open, setOpen] = useState(false);
  // A refusal inside a closed part would never be seen.
  const refused = ["area", "min_rooms", "min_bathrooms", "customer_note"].some((field) => field in problems);

  const least = (field: "min_rooms" | "min_bathrooms", id: string, label: string) => (
    <div>
      <label htmlFor={id} className={LABEL}>
        {label}
      </label>
      <select
        id={id}
        value={form[field]}
        onChange={(event) => onChange(field, event.target.value)}
        aria-invalid={field in problems || undefined}
        aria-describedby={problems[field] ? `${id}-problem` : undefined}
        className="field w-full"
      >
        <option value="">أي عدد</option>
        {LEAST.map((count) => (
          <option key={count} value={count}>
            {count}
          </option>
        ))}
      </select>
      <FieldProblem id={`${id}-problem`} message={problems[field]} />
    </div>
  );

  return (
    <details
      open={open || refused}
      onToggle={(event) => setOpen(event.currentTarget.open)}
      className="rounded-lg border border-line"
    >
      <summary className="cursor-pointer px-4 py-3 text-sm font-medium text-navy">
        تفاصيل إضافية <span className="font-normal text-slate-500">(اختياري: المساحة، الغرف، ملاحظاتك)</span>
      </summary>
      <div className="flex flex-col gap-4 border-t border-line p-4">
        <div>
          <div className="grid grid-cols-2 gap-4">
            {(
              [
                ["min_area", "request-min-area", "المساحة من (م²)"],
                ["max_area", "request-max-area", "إلى (م²)"],
              ] as const
            ).map(([field, id, label]) => (
              <div key={field}>
                <label htmlFor={id} className={LABEL}>
                  {label}
                </label>
                <input
                  id={id}
                  type="text"
                  inputMode="numeric"
                  dir="ltr"
                  // 7 digits and their commas: more than any plot a request asks for.
                  maxLength={9}
                  aria-invalid={"area" in problems || undefined}
                  aria-describedby={problems.area ? "request-area-problem" : undefined}
                  value={groupDigits(form[field])}
                  onChange={(event) => onChange(field, digitsOnly(event.target.value))}
                  className="field w-full text-end tabular-nums"
                />
              </div>
            ))}
          </div>
          <FieldProblem id="request-area-problem" message={problems.area} />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {least("min_rooms", "request-min-rooms", "أقل عدد للغرف")}
          {least("min_bathrooms", "request-min-bathrooms", "أقل عدد لدورات المياه")}
        </div>

        <div>
          <label htmlFor="request-note" className={LABEL}>
            ملاحظاتك
          </label>
          <textarea
            id="request-note"
            rows={3}
            maxLength={NOTE_LENGTH}
            placeholder="مثال: قريب من مدرسة، دور أرضي، موعد الحاجة..."
            aria-invalid={"customer_note" in problems || undefined}
            aria-describedby={problems.customer_note ? "request-note-problem" : undefined}
            value={form.customer_note}
            onChange={(event) => onChange("customer_note", event.target.value)}
            className="field w-full"
          />
          <FieldProblem id="request-note-problem" message={problems.customer_note} />
        </div>
      </div>
    </details>
  );
}
