"use client";

import { useState } from "react";
import { digitsOnly, groupDigits } from "@/app/(public)/_lib/format";
import { MenuActions, QuickChoice } from "@/components/FilterMenu";
import type { FilterOption } from "@/lib/types";

const NUMBER = new Intl.NumberFormat("en-US");
const FIELD =
  "field w-full text-sm";

/** Tick any number of values; a request with any one of them is shown. */
export function ChecklistPanel({
  options,
  chosen,
  onApply,
  searchLabel,
}: {
  options: readonly FilterOption[];
  chosen: readonly string[];
  onApply: (values: string[]) => void;
  /** Adds a search box, for long lists. */
  searchLabel?: string;
}) {
  const [ticked, setTicked] = useState(() => new Set(chosen));
  const [search, setSearch] = useState("");
  const shown = search ? options.filter((option) => option.value.includes(search.trim())) : options;

  const toggle = (value: string) =>
    setTicked((now) => {
      const next = new Set(now);
      if (next.has(value)) next.delete(value);
      else next.add(value);
      return next;
    });

  return (
    <>
      {searchLabel && (
        <input
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder={searchLabel}
          aria-label={searchLabel}
          className={`${FIELD} mb-3`}
        />
      )}
      <ul className="max-h-64 overflow-y-auto -mx-1">
        {shown.map((option) => (
          <li key={option.value}>
            <label className="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-2 text-sm hover:bg-slate-50">
              <input
                type="checkbox"
                checked={ticked.has(option.value)}
                onChange={() => toggle(option.value)}
                className="size-4 accent-navy"
              />
              <span className="flex-1 text-slate-800">{option.value}</span>
              <span className="text-xs text-slate-500">{NUMBER.format(option.count)}</span>
            </label>
          </li>
        ))}
        {shown.length === 0 && <li className="px-2 py-4 text-center text-sm text-slate-500">لا توجد نتائج</li>}
      </ul>
      <MenuActions onClear={() => setTicked(new Set())} onApply={() => onApply([...ticked])} />
    </>
  );
}

export interface RangeChoice {
  label: string;
  min?: number;
  max?: number;
}

/** From / to numbers, with common ranges one click away. */
export function RangePanel({
  min,
  max,
  choices,
  unit,
  hint,
  onApply,
}: {
  min?: string;
  max?: string;
  choices: readonly RangeChoice[];
  unit?: string;
  /** A line under the fields, for what the numbers mean when that isn't plain. */
  hint?: string;
  onApply: (min: string, max: string) => void;
}) {
  const [low, setLow] = useState(() => wholeNumber(min ?? ""));
  const [high, setHigh] = useState(() => wholeNumber(max ?? ""));
  const [refused, setRefused] = useState(false);
  // "From" above "to" matches nothing, and the empty list would look like there is nothing to show.
  const upsideDown = low !== "" && high !== "" && Number(low) > Number(high);

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {choices.map((choice) => {
          const choiceLow = choice.min?.toString() ?? "";
          const choiceHigh = choice.max?.toString() ?? "";
          return (
            <QuickChoice
              key={choice.label}
              label={choice.label}
              chosen={low === choiceLow && high === choiceHigh}
              onClick={() => {
                setLow(choiceLow);
                setHigh(choiceHigh);
              }}
            />
          );
        })}
      </div>
      <div className="mt-4 grid grid-cols-2 gap-3">
        <NumberField label={`من${unit ? ` (${unit})` : ""}`} value={low} onChange={setLow} />
        <NumberField label={`إلى${unit ? ` (${unit})` : ""}`} value={high} onChange={setHigh} />
      </div>
      {hint && <p className="mt-2 text-xs text-slate-500">{hint}</p>}
      {/* Said only once applying was tried: while a number is being typed it is often the smaller for a moment. */}
      {refused && upsideDown && (
        <p role="alert" className="mt-2 text-xs font-medium text-danger">
          الحد الأدنى أكبر من الحد الأعلى.
        </p>
      )}
      <MenuActions
        onClear={() => {
          setLow("");
          setHigh("");
        }}
        onApply={() => {
          if (upsideDown) setRefused(true);
          else onApply(low, high);
        }}
      />
    </>
  );
}

/** What was typed as a whole number with no leading zeros, or nothing. */
function wholeNumber(text: string): string {
  const digits = digitsOnly(text);
  return digits ? String(Number(digits)) : "";
}

/** A whole number shown with its thousands apart as it is typed: 1500000 reads as 1,500,000.
 * A text box, because a number box can't show the commas. */
function NumberField({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return (
    <label className="block text-xs font-medium text-slate-500">
      {label}
      <input
        type="text"
        inputMode="numeric"
        dir="ltr"
        // 12 digits and their commas: more than any price, and still a number JavaScript keeps exact.
        maxLength={15}
        value={groupDigits(value)}
        onChange={(event) => onChange(wholeNumber(event.target.value))}
        className={`${FIELD} mt-1 text-center tabular-nums`}
      />
    </label>
  );
}

/** One value or none: a press on a row applies it, since there is nothing more to say. */
export function ChoicePanel({
  label,
  choices,
  chosen,
  onApply,
}: {
  /** What is being chosen, for screen readers. */
  label: string;
  choices: readonly { value: string; label: string }[];
  chosen?: string;
  onApply: (value: string | undefined) => void;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="flex flex-col gap-1">
      {[{ value: undefined, label: "الكل" }, ...choices].map((choice) => {
        const selected = chosen === choice.value;
        return (
          <button
            key={choice.label}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onApply(choice.value)}
            className={`option ${selected ? "is-on" : ""}`}
          >
            {choice.label}
          </button>
        );
      })}
    </div>
  );
}

const DAY_CHOICES = [
  { label: "اليوم", days: 0 },
  { label: "آخر 7 أيام", days: 7 },
  { label: "آخر 30 يوم", days: 30 },
  { label: "آخر 90 يوم", days: 90 },
] as const;

/** YYYY-MM-DD in the viewer's own time, as date inputs use. */
function daysAgo(days: number): string {
  return new Date(Date.now() - days * 86_400_000).toLocaleDateString("en-CA");
}

export function DatePanel({
  from,
  to,
  onApply,
}: {
  from?: string;
  to?: string;
  onApply: (from: string, to: string) => void;
}) {
  const [start, setStart] = useState(from ?? "");
  const [end, setEnd] = useState(to ?? "");

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {DAY_CHOICES.map((choice) => {
          const day = daysAgo(choice.days);
          return (
            <QuickChoice
              key={choice.label}
              label={choice.label}
              chosen={start === day && !end}
              onClick={() => {
                setStart(day);
                setEnd("");
              }}
            />
          );
        })}
      </div>
      <div className="mt-4 grid grid-cols-2 gap-3">
        <label className="block text-xs font-medium text-slate-500">
          من تاريخ
          <input type="date" value={start} max={end || undefined} onChange={(e) => setStart(e.target.value)} className={`${FIELD} mt-1`} />
        </label>
        <label className="block text-xs font-medium text-slate-500">
          إلى تاريخ
          <input type="date" value={end} min={start || undefined} onChange={(e) => setEnd(e.target.value)} className={`${FIELD} mt-1`} />
        </label>
      </div>
      <MenuActions
        onClear={() => {
          setStart("");
          setEnd("");
        }}
        onApply={() => onApply(start, end)}
      />
    </>
  );
}
