"use client";

import { useMemo, useState, type KeyboardEvent } from "react";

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

/** A menu to choose several values from, with a box to narrow a long list. The keyboard works
 * it whole: the arrows move through the list, Enter takes the marked value and Escape shuts it. */
export default function MultiPicker({ id, value, options, onChange, placeholder }: Props) {
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState(false);
  // The option Enter would take: the first, until the arrows move it.
  const [marked, setMarked] = useState(0);
  const chosen = useMemo(() => splitChoices(value), [value]);

  const shown = useMemo(() => {
    const wanted = search.trim();
    const matching = options.filter((option) => !chosen.includes(option) && (!wanted || option.includes(wanted)));
    return { options: matching.slice(0, MAX_SHOWN), more: Math.max(0, matching.length - MAX_SHOWN) };
  }, [options, chosen, search]);

  // The list can shrink under the mark (a value was taken, the city changed): back to the first.
  const active = marked < shown.options.length ? marked : 0;

  const set = (next: string[]) => onChange(next.join(" - "));
  const choose = (option: string) => {
    set([...chosen, option]);
    setSearch("");
    setMarked(0);
  };
  const optionId = (index: number) => `${id}-option-${index}`;

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      // Never the form's Enter: in this box it means "take this one", and sending a half-filled
      // form (or saving and leaving an edit page) is not what was asked.
      event.preventDefault();
      const option = open ? shown.options[active] : undefined;
      if (option) choose(option);
      else setOpen(true);
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const count = shown.options.length;
      if (!open) setOpen(true);
      else if (count > 0) {
        const next = (active + (event.key === "ArrowDown" ? 1 : -1) + count) % count;
        setMarked(next);
        // The list scrolls after the keyboard only: under a mouse it would slide away from the pointer.
        document.getElementById(optionId(next))?.scrollIntoView({ block: "nearest" });
      }
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  };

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
        aria-autocomplete="list"
        aria-activedescendant={open && shown.options[active] ? optionId(active) : undefined}
        autoComplete="off"
        value={search}
        placeholder={placeholder ?? "اختر من القائمة أو اكتب للبحث"}
        onChange={(e) => {
          setSearch(e.target.value);
          setMarked(0);
          setOpen(true);
        }}
        onKeyDown={onKeyDown}
        onFocus={() => setOpen(true)}
        // Late enough for a press on an option to land first.
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        className="field w-full"
      />
      {open && (
        <ul
          id={`${id}-list`}
          role="listbox"
          className="absolute z-20 mt-1 w-full max-h-60 overflow-y-auto bg-white border border-line rounded-lg shadow-lg"
        >
          {shown.options.map((option, index) => (
            // Not a button: focus stays in the box, which names the marked option to screen readers.
            <li
              key={option}
              id={optionId(index)}
              role="option"
              aria-selected={index === active}
              // Keeps the box focused through the press, so the list is still open for the click.
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => choose(option)}
              onMouseEnter={() => setMarked(index)}
              className={`cursor-pointer px-3 py-2 text-start font-medium text-slate-700 ${index === active ? "bg-slate-100" : ""}`}
            >
              {option}
            </li>
          ))}
          {shown.more > 0 && (
            <li className="px-3 py-2 text-xs text-slate-500 font-normal">
              {`و${shown.more} غيرها، اكتب للبحث`}
            </li>
          )}
          {shown.options.length === 0 && (
            <li className="px-3 py-2 text-sm text-slate-500 font-normal">لا يوجد اختيار بهذا الاسم</li>
          )}
        </ul>
      )}
    </div>
  );
}
