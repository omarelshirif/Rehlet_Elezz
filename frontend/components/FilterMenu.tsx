"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

interface Props {
  label: string;
  /** What's chosen, shown on the button: a count of values or a short range. */
  summary?: string;
  /** The panel; `close` shuts it after applying. Built only while open, so it starts from what's applied. */
  children: (close: () => void) => ReactNode;
}

/** A filter button that opens a small panel under it, the way shopping sites do. */
export default function FilterMenu({ label, summary, children }: Props) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => {
      if (box.current && !box.current.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  const active = Boolean(summary);

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((now) => !now)}
        className={`flex items-center gap-2 rounded-full border px-4 py-2 text-sm font-medium whitespace-nowrap transition ${
          active
            ? "border-navy bg-navy text-white"
            : "border-line bg-white text-slate-700 hover:border-slate-400"
        }`}
      >
        {label}
        {summary && (
          <span className="rounded-full bg-gold px-2 py-0.5 text-xs font-bold text-navy" dir="ltr">
            {summary}
          </span>
        )}
        <svg viewBox="0 0 12 12" aria-hidden className={`size-3 transition-transform ${open ? "rotate-180" : ""}`}>
          <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      </button>
      {open && (
        <>
          {/* On phones the panel is a sheet from the bottom, over the page and the side menu. */}
          <div aria-hidden onClick={() => setOpen(false)} className="fixed inset-0 z-50 bg-navy/30 sm:hidden" />
          <div
            role="dialog"
            aria-label={label}
            className="z-50 border border-line bg-white p-4 shadow-xl max-sm:fixed max-sm:inset-x-0 max-sm:bottom-0 max-sm:max-h-[80vh] max-sm:overflow-y-auto max-sm:rounded-t-2xl max-sm:pb-6 sm:absolute sm:start-0 sm:top-full sm:mt-2 sm:w-80 sm:rounded-xl"
          >
            <p className="mb-3 text-base font-bold text-navy sm:hidden">{label}</p>
            {children(() => setOpen(false))}
          </div>
        </>
      )}
    </div>
  );
}

/** The panel's footer: clear what's ticked, or apply it. */
export function MenuActions({ onClear, onApply }: { onClear: () => void; onApply: () => void }) {
  return (
    <div className="mt-4 flex items-center justify-between gap-3 border-t border-line pt-3">
      <button type="button" onClick={onClear} className="text-sm font-medium text-slate-500 hover:text-navy">
        مسح
      </button>
      <button
        type="button"
        onClick={onApply}
        className="rounded-lg bg-navy px-5 py-2 text-sm font-bold text-white transition hover:bg-slate-800"
      >
        تطبيق
      </button>
    </div>
  );
}

export function QuickChoice({ label, chosen, onClick }: { label: string; chosen: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={chosen}
      className={`rounded-full border px-3 py-1.5 text-xs font-medium transition ${
        chosen ? "border-navy bg-navy text-white" : "border-line text-slate-600 hover:border-slate-400"
      }`}
    >
      {label}
    </button>
  );
}
