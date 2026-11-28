"use client";

import { useState } from "react";
import FieldProblem from "@/components/FieldProblem";
import { digitsOnly, groupDigits } from "../_lib/format";
import { budgetUpsideDown, type RequestFormState } from "./request-form";

const LABEL = "block text-sm font-medium text-slate-600 mb-1";
const FIELDS = [
  ["min_price", "request-min-price", "أقل ميزانية (ريال)"],
  ["max_price", "request-max-price", "أعلى ميزانية (ريال)"],
] as const;

interface Props {
  form: RequestFormState;
  /** Django's refusal of a field, by the name it sends the field under. */
  problems: Readonly<Record<string, string>>;
  onChange: (field: "min_price" | "max_price", value: string) => void;
}

/** The lowest and highest the visitor would pay, with what the figure means for a sale and for
 * a rent. Said to be the wrong way round once a field is left, not while a number is typed. */
export default function RequestBudget({ form, problems, onChange }: Props) {
  const [left, setLeft] = useState(false);
  const renting = form.request_type === "إيجار";

  return (
    <div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {FIELDS.map(([field, id, label]) => (
          <div key={field}>
            <label htmlFor={id} className={LABEL}>
              {label}
            </label>
            <input
              id={id}
              type="text"
              inputMode="numeric"
              dir="ltr"
              // 10 digits and their commas: the most the request's price field holds.
              maxLength={13}
              aria-invalid={Boolean(problems[field]) || undefined}
              aria-describedby={problems[field] ? `${id}-problem` : "request-budget-hint"}
              value={groupDigits(form[field])}
              onChange={(event) => onChange(field, digitsOnly(event.target.value))}
              onBlur={() => setLeft(true)}
              className="field w-full text-end tabular-nums"
            />
            <FieldProblem id={`${id}-problem`} message={problems[field]} />
          </div>
        ))}
      </div>
      <p id="request-budget-hint" className="text-xs text-slate-500 font-normal mt-1">
        {renting
          ? "اختياري. قيمة الإيجار السنوي بالريال، مثال: 60,000"
          : "اختياري. السعر الإجمالي للعقار بالريال، مثال: 1,200,000"}
      </p>
      {left && budgetUpsideDown(form) && (
        <p role="alert" className="text-danger font-medium text-sm mt-1">
          أقل ميزانية أكبر من أعلى ميزانية.
        </p>
      )}
    </div>
  );
}
