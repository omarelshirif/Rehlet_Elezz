"use client";

import { useMemo, useState } from "react";

interface Props {
  id: string;
  /** The chosen values as the API stores them: joined with " - ". */
  value: string;
  options: readonly string[];
  onChange: (value: string) => void;
  placeholder?: string;
}

// The same separators the matcher splits a request's districts on.
const SEPARATOR = /\s+-\s+|[،,]/;
const MAX_SHOWN = 60;

export function splitChoices(value: string): string[] {
  return value
    .split(SEPARATOR)
    .map((part) => part.trim())
    .filter(Boolean);
}

/** A menu to choose several values from, with a box to narrow a long list. */
export default function MultiPicker({ id, value, options, onChange, placeholder }: Props) {
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState(false);
  const chosen = useMemo(() => splitChoices(value), [value]);

  const matching = useMemo(() => {
    const wanted = search.trim();
    return options.filter((option) => !chosen.includes(option) && (!wanted || option.includes(wanted)));
  }, [options, chosen, search]);

  const set = (next: string[]) => onChange(next.join(" - "));

  return (
    <div className="relative">
      <div className="flex flex-wrap gap-2 mb-2">
        {chosen.map((name) => (
          <span key={name} className="inline-flex items-center gap-1 bg-navy/10 text-navy rounded-full ps-3 pe-1 py-1 text-sm font-medium">
            {name}
            <button
              type="button"
              aria-label={`إزالة ${name}`}
              onClick={() => set(chosen.filter((item) => item !== name))}
              className="w-5 h-5 rounded-full hover:bg-navy/20 leading-none"
            >
              ×
            </button>
          </span>
        ))}
        {chosen.length === 0 && <span className="text-sm text-slate-500 font-normal">لم يُختر شيء</span>}
      </div>
      <input
        id={id}
        type="text"
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        autoComplete="off"
        value={search}
        placeholder={placeholder ?? "اختر من القائمة أو اكتب للبحث"}
        onChange={(e) => {
          setSearch(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        // Late enough for a press on an option to land first.
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold bg-white"
      />
      {open && (
        <ul
          id={`${id}-list`}
          role="listbox"
          className="absolute z-20 mt-1 w-full max-h-60 overflow-y-auto bg-white border border-line rounded-lg shadow-lg"
        >
          {matching.slice(0, MAX_SHOWN).map((option) => (
            <li key={option} role="option" aria-selected={false}>
              <button
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => {
                  set([...chosen, option]);
                  setSearch("");
                }}
                className="w-full text-right px-3 py-2 hover:bg-slate-50 font-medium text-slate-700"
              >
                {option}
              </button>
            </li>
          ))}
          {matching.length > MAX_SHOWN && (
            <li className="px-3 py-2 text-xs text-slate-500 font-normal">
              {`و${matching.length - MAX_SHOWN} غيرها، اكتب للبحث`}
            </li>
          )}
          {matching.length === 0 && (
            <li className="px-3 py-2 text-sm text-slate-500 font-normal">لا يوجد اختيار بهذا الاسم</li>
          )}
        </ul>
      )}
    </div>
  );
}
